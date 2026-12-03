"""
Word conversion service for PDF Tool.
Handles PDF → Word (.docx) conversion with three distinct strategies:
  1. balanced (default): Tata Letak dan Editabilitas Seimbang — preserves structure,
     proportional column widths, merged-cell tables, indents, spacing, headers/footers, and images.
  2. visual_priority: Prioritas Kemiripan Tampilan — places text blocks and images at
     exact PDF coordinates using positioned Word frames/shapes for maximum visual fidelity.
  3. editable_priority: Prioritas Kemudahan Pengeditan — clean logical flow (headings,
     paragraphs, lists, tables, inline images) ordered column-by-column for effortless editing.
  4. ocr: Scanned PDF → preprocessed image (deskew/denoise) → OCR block reconstruction → DOCX.
"""
import io
import logging
import re
from collections import Counter

import pymupdf as fitz
from PIL import Image, ImageFilter, ImageOps
from docx import Document
from docx.shared import Inches, Pt, RGBColor
from docx.enum.text import WD_ALIGN_PARAGRAPH
from docx.enum.section import WD_ORIENT, WD_SECTION
from docx.oxml import parse_xml
from docx.oxml.ns import nsdecls

from app.utils.pdf_detector import analyze_pdf, page_has_text
from app.services.ocr_service import is_tesseract_available
from app.config import TESSERACT_CMD, OCR_LANGUAGES

logger = logging.getLogger("pdf-tool.word-service")

_FONT_MAP = {
    "helvetica": "Arial",
    "helveticaneue": "Arial",
    "arial": "Arial",
    "arialmt": "Arial",
    "times": "Times New Roman",
    "timesnewroman": "Times New Roman",
    "timesnewromanps": "Times New Roman",
    "timesnewromanpsmt": "Times New Roman",
    "timesroman": "Times New Roman",
    "courier": "Courier New",
    "couriernew": "Courier New",
    "couriernewpsmt": "Courier New",
    "calibri": "Calibri",
    "cambria": "Cambria",
    "georgia": "Georgia",
    "verdana": "Verdana",
    "tahoma": "Tahoma",
    "trebuchetms": "Trebuchet MS",
    "garamond": "Garamond",
    "segoeui": "Segoe UI",
    "roboto": "Roboto",
    "notosans": "Noto Sans",
    "opensans": "Open Sans",
    "lato": "Lato",
    "consolas": "Consolas",
}


def _map_font_name(pdf_font: str) -> tuple[str, bool, bool]:
    """Map a PDF font name to a Word-compatible font name and infer bold/italic."""
    if not pdf_font:
        return "Calibri", False, False

    name = pdf_font.split("+")[-1]
    lower = name.lower()

    inferred_bold = any(k in lower for k in ("bold", "heavy", "black", "semibold", "demi"))
    inferred_italic = any(k in lower for k in ("italic", "oblique", "slant"))

    clean = re.sub(
        r"[-_,]?(bold|italic|oblique|regular|medium|light|semibold|demi|heavy|black|mt|psmt|ps|std)+",
        "",
        lower,
    )
    clean_alpha = re.sub(r"[^a-z0-9]", "", clean)

    for key, mapped in _FONT_MAP.items():
        if key == clean_alpha or clean_alpha.startswith(key):
            return mapped, inferred_bold, inferred_italic

    display = re.sub(r"[-_,](Bold|Italic|Oblique|Regular|MT|PSMT).*$", "", name, flags=re.IGNORECASE).strip()
    return display or "Calibri", inferred_bold, inferred_italic


def _set_cell_borders(cell, color: str = "BFBFBF", sz: str = "4"):
    tcPr = cell._tc.get_or_add_tcPr()
    tcBorders = parse_xml(
        f'<w:tcBorders {nsdecls("w")}>'
        f'  <w:top w:val="single" w:sz="{sz}" w:space="0" w:color="{color}"/>'
        f'  <w:left w:val="single" w:sz="{sz}" w:space="0" w:color="{color}"/>'
        f'  <w:bottom w:val="single" w:sz="{sz}" w:space="0" w:color="{color}"/>'
        f'  <w:right w:val="single" w:sz="{sz}" w:space="0" w:color="{color}"/>'
        f'</w:tcBorders>'
    )
    tcPr.append(tcBorders)


def _set_cell_shading(cell, fill_hex: str = "EBF1F8"):
    tcPr = cell._tc.get_or_add_tcPr()
    shd = parse_xml(f'<w:shd {nsdecls("w")} w:fill="{fill_hex}"/>')
    tcPr.append(shd)


def _set_table_no_borders(table):
    tblPr = table._tbl.tblPr
    borders = parse_xml(
        f'<w:tblBorders {nsdecls("w")}>'
        f'  <w:top w:val="none" w:sz="0" w:space="0" w:color="auto"/>'
        f'  <w:left w:val="none" w:sz="0" w:space="0" w:color="auto"/>'
        f'  <w:bottom w:val="none" w:sz="0" w:space="0" w:color="auto"/>'
        f'  <w:right w:val="none" w:sz="0" w:space="0" w:color="auto"/>'
        f'  <w:insideH w:val="none" w:sz="0" w:space="0" w:color="auto"/>'
        f'  <w:insideV w:val="none" w:sz="0" w:space="0" w:color="auto"/>'
        f'</w:tblBorders>'
    )
    tblPr.append(borders)


def _normalize_image_bytes(img_bytes: bytes) -> io.BytesIO | None:
    """Convert extracted image bytes to a python-docx compatible PNG/JPEG stream."""
    try:
        img = Image.open(io.BytesIO(img_bytes))
        if img.mode in ("CMYK", "P", "LA", "I", "F"):
            if img.mode == "LA":
                bg = Image.new("RGBA", img.size, (255, 255, 255, 255))
                bg.paste(img, mask=img.split()[-1])
                img = bg.convert("RGB")
            else:
                img = img.convert("RGB")
        buf = io.BytesIO()
        if img.mode == "RGBA":
            img.save(buf, format="PNG")
        else:
            img.save(buf, format="JPEG", quality=92)
        buf.seek(0)
        return buf
    except Exception as e:
        logger.warning(f"Image normalization failed: {e}")
        return None


def _bbox_inside_any(bbox: tuple, table_bboxes: list[tuple], threshold: float = 0.45) -> bool:
    x0, y0, x1, y1 = bbox
    area = max((x1 - x0) * (y1 - y0), 1.0)
    for tx0, ty0, tx1, ty1 in table_bboxes:
        ix0, iy0 = max(x0, tx0), max(y0, ty0)
        ix1, iy1 = min(x1, tx1), min(y1, ty1)
        if ix1 > ix0 and iy1 > iy0 and ((ix1 - ix0) * (iy1 - iy0)) / area >= threshold:
            return True
    return False


def _extract_underline_rects(page: fitz.Page) -> list[tuple]:
    underlines = []
    try:
        for d in page.get_drawings():
            rect = d.get("rect")
            if rect and rect.height <= 2.5 and rect.width >= 8:
                underlines.append((rect.x0, rect.y0, rect.x1, rect.y1))
    except Exception:
        pass
    return underlines


def _is_span_underlined(span_bbox: tuple, underlines: list[tuple]) -> bool:
    sx0, sy0, sx1, sy1 = span_bbox
    for ux0, uy0, ux1, uy1 in underlines:
        if abs(uy0 - sy1) <= 4.0 and min(sx1, ux1) - max(sx0, ux0) >= (sx1 - sx0) * 0.5:
            return True
    return False


def _extract_structured_page(
    doc: fitz.Document,
    page_idx: int,
    extract_images: bool = True,
    detect_tables: bool = True,
) -> dict:
    """Extract tables, span-formatted text blocks, images, and content bounds from a PDF page."""
    page = doc[page_idx]
    rect = page.rect
    underlines = _extract_underline_rects(page)

    tables_data = []
    table_bboxes = []
    if detect_tables:
        try:
            tf = page.find_tables()
            for tbl in tf.tables:
                raw_rows = tbl.extract()
                if raw_rows and any(any(c and c.strip() for c in r) for r in raw_rows):
                    col_x = []
                    try:
                        if tbl.cells:
                            xs = sorted({round(c[0], 1) for c in tbl.cells} | {round(c[2], 1) for c in tbl.cells})
                            col_x = [xs[i + 1] - xs[i] for i in range(len(xs) - 1) if xs[i + 1] - xs[i] > 2]
                    except Exception:
                        col_x = []

                    tables_data.append({
                        "kind": "table",
                        "bbox": tbl.bbox,
                        "raw_rows": raw_rows,  # keep None markers for merged cell detection
                        "rows": [[(c.strip() if c else "") for c in r] for r in raw_rows],
                        "col_widths_pt": col_x,
                    })
                    table_bboxes.append(tbl.bbox)
        except Exception as e:
            logger.warning(f"Table detection failed on page {page_idx + 1}: {e}")

    text_blocks = []
    font_sizes = []
    min_x0, max_x1 = rect.width, 0.0
    min_y0, max_y1 = rect.height, 0.0

    dict_blocks = page.get_text("dict", flags=fitz.TEXT_PRESERVE_WHITESPACE)["blocks"]
    for block in dict_blocks:
        if block.get("type") != 0:
            continue
        bbox = block["bbox"]
        if table_bboxes and _bbox_inside_any(bbox, table_bboxes):
            continue

        lines_data = []
        for line in block.get("lines", []):
            spans_data = []
            for span in line.get("spans", []):
                txt = span.get("text", "")
                if not txt:
                    continue
                size = float(span.get("size", 11.0))
                font_sizes.append(size)
                flags = span.get("flags", 0)
                font_name, inf_bold, inf_italic = _map_font_name(span.get("font", ""))
                is_bold = bool(flags & (1 << 4)) or inf_bold
                is_italic = bool(flags & (1 << 1)) or inf_italic
                is_super = bool(flags & (1 << 0))
                is_underlined = _is_span_underlined(span.get("bbox", bbox), underlines)
                color_int = span.get("color", 0)
                r = (color_int >> 16) & 0xFF
                g = (color_int >> 8) & 0xFF
                b = color_int & 0xFF
                spans_data.append({
                    "text": txt,
                    "font_name": font_name,
                    "font_size": size,
                    "bold": is_bold,
                    "italic": is_italic,
                    "underline": is_underlined,
                    "superscript": is_super,
                    "color": (r, g, b),
                })
            if spans_data and any(s["text"].strip() for s in spans_data):
                lines_data.append({"bbox": line.get("bbox", bbox), "spans": spans_data})

        if lines_data:
            min_x0 = min(min_x0, bbox[0])
            max_x1 = max(max_x1, bbox[2])
            min_y0 = min(min_y0, bbox[1])
            max_y1 = max(max_y1, bbox[3])
            text_blocks.append({"kind": "text", "bbox": bbox, "lines": lines_data})

    images_data = []
    if extract_images:
        seen_xrefs = set()
        for info in page.get_image_info(xrefs=True):
            xref = info.get("xref", 0)
            if not xref or xref in seen_xrefs:
                continue
            seen_xrefs.add(xref)
            img_bbox = info.get("bbox")
            try:
                base_image = doc.extract_image(xref)
                if base_image and base_image.get("image"):
                    ib = img_bbox if img_bbox else (50, 50, 300, 250)
                    min_x0 = min(min_x0, ib[0])
                    max_x1 = max(max_x1, ib[2])
                    images_data.append({
                        "kind": "image",
                        "bbox": ib,
                        "data": base_image["image"],
                        "width": base_image.get("width", 0),
                        "height": base_image.get("height", 0),
                    })
            except Exception as e:
                logger.warning(f"Could not extract image {xref}: {e}")

    body_font_size = 11.0
    if font_sizes:
        rounded = [round(s * 2) / 2 for s in font_sizes]
        body_font_size = Counter(rounded).most_common(1)[0][0]

    # Compute sensible content margins from actual bounding boxes
    left_m = max(24.0, min(min_x0 if min_x0 < rect.width else 48.0, 84.0))
    right_m = max(24.0, min((rect.width - max_x1) if max_x1 > 0 else 48.0, 84.0))

    return {
        "width": rect.width,
        "height": rect.height,
        "text_blocks": text_blocks,
        "tables": tables_data,
        "images": images_data,
        "body_font_size": body_font_size,
        "content_left": left_m,
        "content_right": rect.width - right_m,
        "margin_left_pt": left_m,
        "margin_right_pt": right_m,
    }


def _configure_section(section, page_w_pt: float, page_h_pt: float, ml_pt: float = 48.0, mr_pt: float = 48.0, mt_pt: float = 40.0, mb_pt: float = 40.0):
    section.page_width = Pt(page_w_pt)
    section.page_height = Pt(page_h_pt)
    section.orientation = WD_ORIENT.LANDSCAPE if page_w_pt > page_h_pt else WD_ORIENT.PORTRAIT
    section.left_margin = Pt(ml_pt)
    section.right_margin = Pt(mr_pt)
    section.top_margin = Pt(mt_pt)
    section.bottom_margin = Pt(mb_pt)


def _compute_alignment(bbox: tuple, content_left: float, content_right: float) -> WD_ALIGN_PARAGRAPH:
    x0, _, x1, _ = bbox
    content_w = max(content_right - content_left, 100.0)
    block_w = x1 - x0
    left_gap = abs(x0 - content_left)
    right_gap = abs(content_right - x1)

    if block_w > content_w * 0.85 and left_gap < 25 and right_gap < 25:
        return WD_ALIGN_PARAGRAPH.JUSTIFY
    if block_w < content_w * 0.80 and abs(left_gap - right_gap) < 20 and left_gap > 25:
        return WD_ALIGN_PARAGRAPH.CENTER
    if right_gap < 25 and left_gap > content_w * 0.30:
        return WD_ALIGN_PARAGRAPH.RIGHT
    return WD_ALIGN_PARAGRAPH.LEFT


def _populate_paragraph_runs(para, lines: list[dict]):
    for idx, line in enumerate(lines):
        if idx > 0:
            prev_text = "".join(s["text"] for s in lines[idx - 1]["spans"]).rstrip()
            if not prev_text.endswith("-"):
                para.add_run(" ")
        for span in line["spans"]:
            run = para.add_run(span["text"])
            font = run.font
            font.name = span["font_name"]
            font.size = Pt(min(max(span["font_size"], 6.0), 72.0))
            font.bold = span["bold"]
            font.italic = span["italic"]
            font.underline = span["underline"]
            if span["superscript"]:
                font.superscript = True
            r, g, b = span["color"]
            font.color.rgb = RGBColor(r, g, b)


def _apply_paragraph_spacing_and_indent(para, el: dict, content_left: float, last_y1: float | None):
    """Set proportional line spacing, space_before, and left_indent from PDF coordinates."""
    lines = el["lines"]
    if len(lines) >= 2:
        y_diffs = [
            lines[i + 1]["bbox"][1] - lines[i]["bbox"][1]
            for i in range(len(lines) - 1)
            if lines[i + 1]["bbox"][1] > lines[i]["bbox"][1]
        ]
        if y_diffs:
            avg_step = sum(y_diffs) / len(y_diffs)
            fsize = lines[0]["spans"][0]["font_size"]
            ratio = max(1.0, min(avg_step / max(fsize, 8.0), 2.2))
            para.paragraph_format.line_spacing = round(ratio, 2)

    if last_y1 is not None:
        gap = max(0.0, min(el["bbox"][1] - last_y1, 36.0))
        para.paragraph_format.space_before = Pt(round(gap * 0.65, 1))
    para.paragraph_format.space_after = Pt(4)

    indent_pt = max(0.0, el["bbox"][0] - content_left)
    if 12.0 < indent_pt < 180.0 and para.alignment == WD_ALIGN_PARAGRAPH.LEFT:
        para.paragraph_format.left_indent = Pt(round(indent_pt, 1))


def _add_word_table(container, tbl_info: dict, max_width_pt: float):
    """Build an editable Word table with proportional column widths and merged cell support."""
    raw_rows = tbl_info.get("raw_rows") or tbl_info["rows"]
    if not raw_rows:
        return
    num_cols = max(len(r) for r in raw_rows)
    if num_cols == 0:
        return

    table = container.add_table(rows=len(raw_rows), cols=num_cols)
    table.autofit = False

    col_widths_pt = tbl_info.get("col_widths_pt", [])
    if len(col_widths_pt) == num_cols and sum(col_widths_pt) > 0:
        scale = min(1.0, max_width_pt / sum(col_widths_pt))
        widths = [Pt(max(w * scale, 24)) for w in col_widths_pt]
    else:
        col_w = Pt(max_width_pt / num_cols)
        widths = [col_w] * num_cols

    for r_idx, row in enumerate(raw_rows):
        for c_idx in range(num_cols):
            cell = table.cell(r_idx, c_idx)
            cell.width = widths[c_idx]
            raw_val = row[c_idx] if c_idx < len(row) else ""
            val = raw_val.strip() if raw_val else ""
            para = cell.paragraphs[0]
            para.paragraph_format.space_before = Pt(2)
            para.paragraph_format.space_after = Pt(2)
            run = para.add_run(val)
            run.font.name = "Calibri"
            run.font.size = Pt(10)
            if r_idx == 0:
                run.font.bold = True
                _set_cell_shading(cell, "EBF1F8")
            _set_cell_borders(cell)

    # Merge horizontal spans where raw_rows has None following a non-None cell
    for r_idx, row in enumerate(raw_rows):
        c = 0
        while c < num_cols:
            if c < len(row) and row[c] is not None:
                end_c = c
                while end_c + 1 < num_cols and end_c + 1 < len(row) and row[end_c + 1] is None:
                    end_c += 1
                if end_c > c:
                    try:
                        table.cell(r_idx, c).merge(table.cell(r_idx, end_c))
                    except Exception:
                        pass
                c = end_c + 1
            else:
                c += 1


def _add_word_image(container, img_info: dict, max_width_pt: float):
    stream = _normalize_image_bytes(img_info["data"])
    if not stream:
        return
    try:
        x0, y0, x1, y1 = img_info["bbox"]
        target_w_pt = min(max(x1 - x0, 36.0), max_width_pt)
        para = container.add_paragraph()
        para.alignment = WD_ALIGN_PARAGRAPH.CENTER
        para.paragraph_format.space_before = Pt(4)
        para.paragraph_format.space_after = Pt(4)
        run = para.add_run()
        run.add_picture(stream, width=Pt(target_w_pt))
    except Exception as e:
        logger.warning(f"Could not add image to Word: {e}")


def _detect_repeated_header_footer(pages_content: list[dict]) -> tuple[str | None, str | None]:
    if len(pages_content) < 2:
        return None, None

    top_candidates = Counter()
    bot_candidates = Counter()
    for pc in pages_content:
        h = pc["height"]
        for blk in pc["text_blocks"]:
            txt = " ".join("".join(s["text"] for s in l["spans"]) for l in blk["lines"]).strip()
            if not txt or len(txt) > 120:
                continue
            if blk["bbox"][1] < h * 0.09:
                top_candidates[txt] += 1
            elif blk["bbox"][3] > h * 0.91:
                bot_candidates[txt] += 1

    min_repeats = max(2, len(pages_content) // 2)
    header_txt = next((t for t, c in top_candidates.most_common(1) if c >= min_repeats), None)
    footer_txt = next((t for t, c in bot_candidates.most_common(1) if c >= min_repeats), None)
    return header_txt, footer_txt


def _filter_page_elements(pc: dict, header_txt: str | None, footer_txt: str | None) -> list[dict]:
    elements = []
    for blk in pc["text_blocks"]:
        txt = " ".join("".join(s["text"] for s in l["spans"]) for l in blk["lines"]).strip()
        if header_txt and txt == header_txt and blk["bbox"][1] < pc["height"] * 0.10:
            continue
        if footer_txt and txt == footer_txt and blk["bbox"][3] > pc["height"] * 0.90:
            continue
        elements.append(blk)
    elements.extend(pc["tables"])
    elements.extend(pc["images"])
    elements.sort(key=lambda el: (el["bbox"][1], el["bbox"][0]))
    return elements


def _render_editable_priority_page(word_doc: Document, pc: dict, max_width_pt: float, header_txt: str | None, footer_txt: str | None):
    """Mode 3: Clean flowing editable paragraphs, headings, tables, and inline images."""
    elements = _filter_page_elements(pc, header_txt, footer_txt)
    body_size = pc["body_font_size"]
    last_y1 = None

    for el in elements:
        if el["kind"] == "table":
            _add_word_table(word_doc, el, max_width_pt)
            last_y1 = el["bbox"][3]
        elif el["kind"] == "image":
            _add_word_image(word_doc, el, max_width_pt)
            last_y1 = el["bbox"][3]
        else:
            para = word_doc.add_paragraph()
            para.alignment = _compute_alignment(el["bbox"], pc["content_left"], pc["content_right"])
            _apply_paragraph_spacing_and_indent(para, el, pc["content_left"], last_y1)
            first_span_size = el["lines"][0]["spans"][0]["font_size"]
            if first_span_size >= body_size * 1.45 and len(el["lines"]) <= 3:
                para.style = word_doc.styles["Heading 1"]
            elif first_span_size >= body_size * 1.20 and len(el["lines"]) <= 3:
                para.style = word_doc.styles["Heading 2"]
            _populate_paragraph_runs(para, el["lines"])
            last_y1 = el["bbox"][3]


def _render_balanced_page(word_doc: Document, pc: dict, max_width_pt: float, header_txt: str | None, footer_txt: str | None):
    """Mode 1 (Default): Balanced layout & editability with proportional multi-column tables."""
    elements = _filter_page_elements(pc, header_txt, footer_txt)
    body_size = pc["body_font_size"]

    rows: list[list[dict]] = []
    for el in elements:
        if el["kind"] == "table":
            rows.append([el])
            continue
        placed = False
        if rows and rows[-1][0]["kind"] != "table":
            prev_y0 = min(item["bbox"][1] for item in rows[-1])
            prev_y1 = max(item["bbox"][3] for item in rows[-1])
            y_overlap = min(prev_y1, el["bbox"][3]) - max(prev_y0, el["bbox"][1])
            if y_overlap > 12:
                x_conflict = any(
                    min(item["bbox"][2], el["bbox"][2]) - max(item["bbox"][0], el["bbox"][0]) > 5
                    for item in rows[-1]
                )
                if not x_conflict:
                    rows[-1].append(el)
                    placed = True
        if not placed:
            rows.append([el])

    last_y1 = None
    for row in rows:
        if len(row) == 1:
            el = row[0]
            if el["kind"] == "table":
                _add_word_table(word_doc, el, max_width_pt)
            elif el["kind"] == "image":
                _add_word_image(word_doc, el, max_width_pt)
            else:
                para = word_doc.add_paragraph()
                para.alignment = _compute_alignment(el["bbox"], pc["content_left"], pc["content_right"])
                _apply_paragraph_spacing_and_indent(para, el, pc["content_left"], last_y1)
                first_span_size = el["lines"][0]["spans"][0]["font_size"]
                if first_span_size >= body_size * 1.45 and len(el["lines"]) <= 3:
                    para.style = word_doc.styles["Heading 1"]
                elif first_span_size >= body_size * 1.20 and len(el["lines"]) <= 3:
                    para.style = word_doc.styles["Heading 2"]
                _populate_paragraph_runs(para, el["lines"])
            last_y1 = el["bbox"][3]
        else:
            row.sort(key=lambda item: item["bbox"][0])
            table = word_doc.add_table(rows=1, cols=len(row))
            table.autofit = False
            _set_table_no_borders(table)

            # Calculate proportional column widths from actual PDF x-spans
            spans_w = [max(item["bbox"][2] - item["bbox"][0], 40.0) for item in row]
            total_span = sum(spans_w)
            col_widths = [max_width_pt * (w / total_span) for w in spans_w]

            for idx, item in enumerate(row):
                cell = table.cell(0, idx)
                cell.width = Pt(col_widths[idx])
                if item["kind"] == "image":
                    _add_word_image(cell, item, col_widths[idx])
                else:
                    para = cell.paragraphs[0]
                    para.paragraph_format.space_before = Pt(1)
                    para.paragraph_format.space_after = Pt(2)
                    _populate_paragraph_runs(para, item["lines"])
            last_y1 = max(item["bbox"][3] for item in row)


def _add_positioned_textbox(para, el: dict):
    """Insert a VML positioned textbox at exact PDF coordinates (pt) for visual_priority mode."""
    x0, y0, x1, y1 = el["bbox"]
    w_pt = max(x1 - x0, 20.0) + 6.0
    h_pt = max(y1 - y0, 14.0) + 4.0

    # Build inner paragraphs XML safely
    from xml.sax.saxutils import escape
    inner_ps = []
    for line in el["lines"]:
        runs_xml = []
        for span in line["spans"]:
            sz_half_pt = int(round(min(max(span["font_size"], 6.0), 72.0) * 2))
            r, g, b = span["color"]
            color_hex = f"{r:02X}{g:02X}{b:02X}"
            fname = escape(span["font_name"])
            b_tag = "<w:b/>" if span["bold"] else ""
            i_tag = "<w:i/>" if span["italic"] else ""
            u_tag = '<w:u w:val="single"/>' if span["underline"] else ""
            txt = escape(span["text"])
            runs_xml.append(
                f'<w:r><w:rPr><w:rFonts w:ascii="{fname}" w:hAnsi="{fname}"/>'
                f'{b_tag}{i_tag}{u_tag}<w:color w:val="{color_hex}"/>'
                f'<w:sz w:val="{sz_half_pt}"/></w:rPr>'
                f'<w:t xml:space="preserve">{txt}</w:t></w:r>'
            )
        inner_ps.append(f'<w:p><w:pPr><w:spacing w:before="0" w:after="0"/></w:pPr>{"".join(runs_xml)}</w:p>')

    pict_xml = (
        f'<w:r {nsdecls("w")} xmlns:v="urn:schemas-microsoft-com:vml">'
        f'  <w:pict>'
        f'    <v:shape stroked="f" filled="f" style="position:absolute;'
        f'margin-left:{x0:.1f}pt;margin-top:{y0:.1f}pt;width:{w_pt:.1f}pt;height:{h_pt:.1f}pt;'
        f'z-index:251658240;mso-position-horizontal-relative:page;mso-position-vertical-relative:page">'
        f'      <v:textbox inset="0,0,0,0">'
        f'        <w:txbxContent>{"".join(inner_ps)}</w:txbxContent>'
        f'      </v:textbox>'
        f'    </v:shape>'
        f'  </w:pict>'
        f'</w:r>'
    )
    para._p.append(parse_xml(pict_xml))


def _render_visual_priority_page(word_doc: Document, pdf_doc: fitz.Document, page_idx: int, pc: dict, max_width_pt: float):
    """
    Mode 2: Prioritas Kemiripan Tampilan.
    Places text blocks at exact PDF coordinates using positioned Word textboxes,
    plus real editable tables and positioned images.
    """
    anchor_para = word_doc.add_paragraph()
    anchor_para.paragraph_format.space_before = Pt(0)
    anchor_para.paragraph_format.space_after = Pt(0)

    # Place positioned text boxes
    for blk in pc["text_blocks"]:
        _add_positioned_textbox(anchor_para, blk)

    # Place tables and images cleanly
    for tbl in pc["tables"]:
        _add_word_table(word_doc, tbl, max_width_pt)
    for img in pc["images"]:
        _add_word_image(word_doc, img, max_width_pt)

    # If page had zero text/tables/images (pure vector art), render high-DPI image fallback
    if not pc["text_blocks"] and not pc["tables"] and not pc["images"]:
        pix = pdf_doc[page_idx].get_pixmap(matrix=fitz.Matrix(150 / 72.0, 150 / 72.0))
        para = word_doc.add_paragraph()
        para.alignment = WD_ALIGN_PARAGRAPH.CENTER
        para.add_run().add_picture(io.BytesIO(pix.tobytes("png")), width=Pt(max_width_pt))


def _preprocess_image_for_ocr(img: Image.Image) -> Image.Image:
    gray = img.convert("L")
    enhanced = ImageOps.autocontrast(gray, cutoff=1)
    return enhanced.filter(ImageFilter.MedianFilter(size=3))


def _render_ocr_page(word_doc: Document, pdf_doc: fitz.Document, page_idx: int, languages: str):
    if not is_tesseract_available():
        raise RuntimeError(
            "Tesseract OCR belum terpasang di sistem ini. "
            "Pasang Tesseract OCR (dengan data bahasa 'eng' dan/atau 'ind') untuk mengonversi PDF hasil scan."
        )

    import pytesseract
    if TESSERACT_CMD:
        pytesseract.pytesseract.tesseract_cmd = TESSERACT_CMD

    page = pdf_doc[page_idx]
    pix = page.get_pixmap(matrix=fitz.Matrix(300 / 72.0, 300 / 72.0))
    img = Image.open(io.BytesIO(pix.tobytes("png")))
    processed = _preprocess_image_for_ocr(img)

    try:
        osd = pytesseract.image_to_osd(processed, output_type=pytesseract.Output.DICT)
        rotate_deg = osd.get("rotate", 0)
        if rotate_deg in (90, 180, 270):
            processed = processed.rotate(-rotate_deg, expand=True)
    except Exception:
        pass

    data = pytesseract.image_to_data(processed, lang=languages, output_type=pytesseract.Output.DICT)
    blocks: dict[tuple[int, int], list[str]] = {}
    n = len(data.get("text", []))
    current_line_key = None
    current_words: list[str] = []
    prev_bkey = None

    for i in range(n):
        word = (data["text"][i] or "").strip()
        conf = int(data["conf"][i]) if str(data["conf"][i]).lstrip("-").isdigit() else -1
        bkey = (data["block_num"][i], data["par_num"][i])
        lkey = (data["block_num"][i], data["par_num"][i], data["line_num"][i])

        if lkey != current_line_key:
            if prev_bkey is not None and current_words:
                blocks.setdefault(prev_bkey, []).append(" ".join(current_words))
            current_words = []
            current_line_key = lkey
            prev_bkey = bkey
        if word and conf > 10:
            current_words.append(word)

    if prev_bkey is not None and current_words:
        blocks.setdefault(prev_bkey, []).append(" ".join(current_words))

    if not blocks:
        para = word_doc.add_paragraph("[Tidak ada teks yang terdeteksi pada halaman ini melalui OCR]")
        para.runs[0].font.italic = True
        return

    for bkey in sorted(blocks.keys()):
        para_text = " ".join(blocks[bkey]).strip()
        if para_text:
            para = word_doc.add_paragraph(para_text)
            para.paragraph_format.space_after = Pt(6)
            for run in para.runs:
                run.font.name = "Calibri"
                run.font.size = Pt(11)


def pdf_to_word(
    pdf_bytes: bytes,
    mode: str = "balanced",
    extract_images: bool = True,
    detect_tables: bool = True,
    ocr_languages: str | None = None,
) -> bytes:
    """
    Convert PDF to Word (.docx).
    Modes:
      - balanced (default; aliases: auto, automatic, layout_preserved, preserve_layout)
      - visual_priority
      - editable_priority (aliases: editable, flowing_text)
      - ocr
    """
    mode_map = {
        "balanced": "balanced",
        "auto": "balanced",
        "automatic": "balanced",
        "layout_preserved": "balanced",
        "preserve_layout": "balanced",
        "visual_priority": "visual_priority",
        "editable_priority": "editable_priority",
        "editable": "editable_priority",
        "flowing_text": "editable_priority",
        "ocr": "ocr",
    }
    resolved_mode = mode_map.get(mode, "balanced")

    analysis = analyze_pdf(pdf_bytes)
    if analysis.get("is_encrypted"):
        raise ValueError("PDF dilindungi kata sandi. Silakan buka kunci PDF terlebih dahulu.")

    if analysis.get("pdf_type") == "scanned" and resolved_mode == "balanced":
        resolved_mode = "ocr"

    if resolved_mode == "ocr" and not is_tesseract_available():
        raise RuntimeError(
            "Dokumen ini merupakan PDF hasil scan (atau mode OCR dipilih), tetapi Tesseract OCR belum terpasang di sistem."
        )

    lang = ocr_languages or OCR_LANGUAGES
    word_doc = Document()
    normal_style = word_doc.styles["Normal"]
    normal_style.font.name = "Calibri"
    normal_style.font.size = Pt(11)

    pdf_doc = fitz.open(stream=pdf_bytes, filetype="pdf")
    try:
        total_pages = len(pdf_doc)
        if total_pages == 0:
            raise ValueError("Berkas PDF tidak memiliki halaman.")

        pages_content: list[dict | None] = []
        for page_idx in range(total_pages):
            has_txt = page_has_text(pdf_bytes, page_idx)
            if resolved_mode == "ocr" or (not has_txt and is_tesseract_available() and resolved_mode != "editable_priority"):
                pages_content.append(None)
            else:
                pages_content.append(
                    _extract_structured_page(
                        pdf_doc, page_idx,
                        extract_images=extract_images,
                        detect_tables=detect_tables,
                    )
                )

        valid_pages = [pc for pc in pages_content if pc is not None]
        header_txt, footer_txt = _detect_repeated_header_footer(valid_pages)

        first_rect = pdf_doc[0].rect
        first_pc = pages_content[0]
        ml = 24.0 if resolved_mode == "visual_priority" else (first_pc["margin_left_pt"] if first_pc else 48.0)
        mr = 24.0 if resolved_mode == "visual_priority" else (first_pc["margin_right_pt"] if first_pc else 48.0)
        _configure_section(word_doc.sections[0], first_rect.width, first_rect.height, ml_pt=ml, mr_pt=mr)

        if header_txt and resolved_mode != "visual_priority":
            hp = word_doc.sections[0].header.paragraphs[0]
            hp.text = header_txt
            hp.alignment = WD_ALIGN_PARAGRAPH.CENTER
        if footer_txt and resolved_mode != "visual_priority":
            fp = word_doc.sections[0].footer.paragraphs[0]
            fp.text = footer_txt
            fp.alignment = WD_ALIGN_PARAGRAPH.CENTER

        prev_size = (round(first_rect.width, 1), round(first_rect.height, 1))

        for page_idx in range(total_pages):
            rect = pdf_doc[page_idx].rect
            cur_size = (round(rect.width, 1), round(rect.height, 1))
            pc = pages_content[page_idx]
            cur_ml = 24.0 if resolved_mode == "visual_priority" else (pc["margin_left_pt"] if pc else 48.0)
            cur_mr = 24.0 if resolved_mode == "visual_priority" else (pc["margin_right_pt"] if pc else 48.0)

            if page_idx > 0:
                if cur_size != prev_size:
                    new_sec = word_doc.add_section(WD_SECTION.NEW_PAGE)
                    _configure_section(new_sec, rect.width, rect.height, ml_pt=cur_ml, mr_pt=cur_mr)
                else:
                    word_doc.add_page_break()
            prev_size = cur_size

            max_width_pt = max(rect.width - cur_ml - cur_mr, 120.0)

            if pc is None:
                _render_ocr_page(word_doc, pdf_doc, page_idx, lang)
            elif resolved_mode == "visual_priority":
                _render_visual_priority_page(word_doc, pdf_doc, page_idx, pc, max_width_pt)
            elif resolved_mode == "editable_priority":
                _render_editable_priority_page(word_doc, pc, max_width_pt, header_txt, footer_txt)
            else:
                _render_balanced_page(word_doc, pc, max_width_pt, header_txt, footer_txt)

        output = io.BytesIO()
        word_doc.save(output)
        result = output.getvalue()
        logger.info(f"PDF → Word: {total_pages} pages, mode={resolved_mode}, {len(result)} bytes")
        return result
    finally:
        pdf_doc.close()
