"""
Office → PDF conversion service for PDF Tool.
Supports DOCX, XLSX, and PPTX → PDF.
Uses LibreOffice headless (isolated profile) when available for full fidelity,
and falls back to a built-in PyMuPDF/Pillow structural renderer when LibreOffice is not installed.
"""
import io
import os
import shutil
import subprocess
import tempfile
import logging
from pathlib import Path

import pymupdf as fitz
from PIL import Image
from docx import Document as DocxDocument
from openpyxl import load_workbook
from pptx import Presentation

logger = logging.getLogger("pdf-tool.office-to-pdf")


def find_libreoffice() -> str | None:
    """Locate LibreOffice soffice executable if installed."""
    cmd = shutil.which("soffice") or shutil.which("libreoffice")
    if cmd:
        return cmd
    if os.name == "nt":
        candidates = [
            r"C:\Program Files\LibreOffice\program\soffice.exe",
            r"C:\Program Files (x86)\LibreOffice\program\soffice.exe",
        ]
        for c in candidates:
            if os.path.isfile(c):
                return c
    return None


def is_libreoffice_available() -> bool:
    return find_libreoffice() is not None


def _convert_with_libreoffice(input_bytes: bytes, ext: str, soffice_path: str) -> bytes:
    """Convert Office file to PDF using an isolated headless LibreOffice process."""
    with tempfile.TemporaryDirectory(prefix="pdf_tool_lo_") as tmpdir:
        tmp_path = Path(tmpdir)
        in_file = tmp_path / f"input{ext}"
        in_file.write_bytes(input_bytes)
        profile_dir = tmp_path / "lo_profile"
        profile_uri = profile_dir.as_uri()

        cmd = [
            soffice_path,
            f"-env:UserInstallation={profile_uri}",
            "--headless",
            "--norestore",
            "--nolockcheck",
            "--convert-to",
            "pdf",
            "--outdir",
            str(tmp_path),
            str(in_file),
        ]
        proc = subprocess.run(
            cmd,
            capture_output=True,
            text=True,
            timeout=120,
        )
        out_file = tmp_path / "input.pdf"
        if proc.returncode != 0 or not out_file.exists():
            raise RuntimeError(
                f"LibreOffice conversion failed (code {proc.returncode}): {proc.stderr.strip() or proc.stdout.strip()}"
            )
        return out_file.read_bytes()


def _docx_to_pdf_builtin(docx_bytes: bytes) -> bytes:
    """Built-in structural DOCX → PDF renderer using python-docx + PyMuPDF."""
    doc_in = DocxDocument(io.BytesIO(docx_bytes))
    sec = doc_in.sections[0] if doc_in.sections else None
    pw = float(sec.page_width.pt) if sec and sec.page_width else 595.0
    ph = float(sec.page_height.pt) if sec and sec.page_height else 842.0
    ml = float(sec.left_margin.pt) if sec and sec.left_margin else 50.0
    mr = float(sec.right_margin.pt) if sec and sec.right_margin else 50.0
    mt = float(sec.top_margin.pt) if sec and sec.top_margin else 50.0
    mb = float(sec.bottom_margin.pt) if sec and sec.bottom_margin else 50.0

    pdf = fitz.open()
    page = pdf.new_page(width=pw, height=ph)
    y = mt
    content_w = max(pw - ml - mr, 100.0)

    def _new_page():
        nonlocal page, y
        page = pdf.new_page(width=pw, height=ph)
        y = mt

    # Iterate body elements in document order (paragraphs and tables)
    from docx.oxml.text.paragraph import CT_P
    from docx.oxml.table import CT_Tbl
    from docx.text.paragraph import Paragraph
    from docx.table import Table

    for child in doc_in.element.body.iterchildren():
        if isinstance(child, CT_P):
            para = Paragraph(child, doc_in)
            text = para.text.strip()
            # Check for explicit page break in runs
            has_br = any(
                br.get("{http://schemas.openxmlformats.org/wordprocessingml/2006/main}type") == "page"
                for br in child.findall(".//{http://schemas.openxmlformats.org/wordprocessingml/2006/main}br")
            )
            if has_br and y > mt:
                _new_page()

            if not text:
                y += 10
                if y > ph - mb:
                    _new_page()
                continue

            # Determine font size and style from first non-empty run or style
            fsize = 11.0
            color = (0.0, 0.0, 0.0)
            is_bold = False
            for r in para.runs:
                if r.text.strip():
                    if r.font.size:
                        fsize = float(r.font.size.pt)
                    if r.font.bold:
                        is_bold = True
                    if r.font.color and r.font.color.rgb:
                        rgb = r.font.color.rgb
                        color = (rgb[0] / 255.0, rgb[1] / 255.0, rgb[2] / 255.0)
                    break

            if para.style and para.style.name.startswith("Heading"):
                is_bold = True
                if "1" in para.style.name:
                    fsize = max(fsize, 18.0)
                elif "2" in para.style.name:
                    fsize = max(fsize, 14.0)

            fontname = "hebo" if is_bold else "helv"
            line_h = fsize * 1.35
            # Estimate lines needed
            chars_per_line = max(int(content_w / (fsize * 0.52)), 10)
            est_lines = max(1, (len(text) + chars_per_line - 1) // chars_per_line + text.count("\n"))
            box_h = est_lines * line_h + 6

            if y + box_h > ph - mb and y > mt:
                _new_page()

            align_map = {1: fitz.TEXT_ALIGN_CENTER, 2: fitz.TEXT_ALIGN_RIGHT, 3: fitz.TEXT_ALIGN_JUSTIFY}
            align = align_map.get(para.alignment, fitz.TEXT_ALIGN_LEFT)

            rect = fitz.Rect(ml, y, pw - mr, min(y + box_h + 20, ph - mb))
            page.insert_textbox(rect, text, fontsize=fsize, fontname=fontname, color=color, align=align)
            y += box_h + 4

        elif isinstance(child, CT_Tbl):
            tbl = Table(child, doc_in)
            rows = tbl.rows
            if not rows:
                continue
            num_cols = max(len(r.cells) for r in rows)
            if num_cols == 0:
                continue
            col_w = content_w / num_cols
            for r_idx, row in enumerate(rows):
                row_h = 22.0
                if y + row_h > ph - mb:
                    _new_page()
                for c_idx in range(num_cols):
                    cell_txt = row.cells[c_idx].text.strip() if c_idx < len(row.cells) else ""
                    cx0 = ml + c_idx * col_w
                    cell_rect = fitz.Rect(cx0, y, cx0 + col_w, y + row_h)
                    if r_idx == 0:
                        page.draw_rect(cell_rect, color=(0.75, 0.78, 0.82), fill=(0.92, 0.94, 0.97), width=0.5)
                    else:
                        page.draw_rect(cell_rect, color=(0.75, 0.78, 0.82), width=0.5)
                    inner = fitz.Rect(cx0 + 4, y + 3, cx0 + col_w - 4, y + row_h - 2)
                    page.insert_textbox(
                        inner, cell_txt,
                        fontsize=9.5,
                        fontname="hebo" if r_idx == 0 else "helv",
                        color=(0, 0, 0),
                    )
                y += row_h
            y += 8

    out = pdf.tobytes(deflate=True, garbage=4)
    pdf.close()
    return out


def _xlsx_to_pdf_builtin(xlsx_bytes: bytes) -> bytes:
    """Built-in structural XLSX → PDF renderer using openpyxl + PyMuPDF."""
    wb = load_workbook(io.BytesIO(xlsx_bytes), data_only=True)
    pdf = fitz.open()
    pw, ph = 842.0, 595.0  # Landscape A4 for spreadsheets
    ml, mr, mt, mb = 36.0, 36.0, 40.0, 36.0
    content_w = pw - ml - mr

    for sheet_name in wb.sheetnames:
        ws = wb[sheet_name]
        rows = list(ws.iter_rows(values_only=True))
        # Trim completely empty trailing rows
        while rows and all(v is None or v == "" for v in rows[-1]):
            rows.pop()

        page = pdf.new_page(width=pw, height=ph)
        page.insert_text(fitz.Point(ml, mt - 12), f"Sheet: {sheet_name}", fontsize=12, fontname="hebo", color=(0.17, 0.34, 0.6))
        y = mt + 4

        if not rows:
            page.insert_text(fitz.Point(ml, y + 14), "(Empty sheet)", fontsize=10, fontname="helv", color=(0.5, 0.5, 0.5))
            continue

        max_cols = max(len(r) for r in rows)
        max_cols = max(min(max_cols, 16), 1)
        col_w = content_w / max_cols
        row_h = 20.0

        for r_idx, row in enumerate(rows):
            if y + row_h > ph - mb:
                page = pdf.new_page(width=pw, height=ph)
                y = mt
            for c_idx in range(max_cols):
                val = row[c_idx] if c_idx < len(row) else ""
                txt = "" if val is None else str(val)
                cx0 = ml + c_idx * col_w
                rect = fitz.Rect(cx0, y, cx0 + col_w, y + row_h)
                if r_idx == 0:
                    page.draw_rect(rect, color=(0.75, 0.78, 0.82), fill=(0.17, 0.34, 0.6), width=0.5)
                    txt_color = (1, 1, 1)
                    fname = "hebo"
                else:
                    page.draw_rect(rect, color=(0.8, 0.82, 0.85), width=0.5)
                    txt_color = (0, 0, 0)
                    fname = "helv"
                inner = fitz.Rect(cx0 + 3, y + 3, cx0 + col_w - 3, y + row_h - 2)
                page.insert_textbox(inner, txt, fontsize=8.5, fontname=fname, color=txt_color)
            y += row_h

    wb.close()
    out = pdf.tobytes(deflate=True, garbage=4)
    pdf.close()
    return out


def _pptx_to_pdf_builtin(pptx_bytes: bytes) -> bytes:
    """Built-in structural PPTX → PDF renderer using python-pptx + PyMuPDF."""
    prs = Presentation(io.BytesIO(pptx_bytes))
    pw = prs.slide_width / 12700.0
    ph = prs.slide_height / 12700.0

    pdf = fitz.open()
    for slide in prs.slides:
        page = pdf.new_page(width=pw, height=ph)
        for shape in slide.shapes:
            left = shape.left / 12700.0
            top = shape.top / 12700.0
            width = shape.width / 12700.0
            height = shape.height / 12700.0
            rect = fitz.Rect(left, top, left + width, top + height)

            if shape.shape_type == 13:  # Picture
                try:
                    img = Image.open(io.BytesIO(shape.image.blob))
                    if img.mode != "RGB":
                        img = img.convert("RGB")
                    buf = io.BytesIO()
                    img.save(buf, format="JPEG", quality=92)
                    page.insert_image(rect, stream=buf.getvalue())
                except Exception as e:
                    logger.warning(f"Could not render PPTX picture: {e}")
            elif shape.has_text_frame:
                text = shape.text_frame.text.strip()
                if text:
                    fsize = 14.0
                    color = (0, 0, 0)
                    is_bold = False
                    for para in shape.text_frame.paragraphs:
                        for run in para.runs:
                            if run.font.size:
                                fsize = float(run.font.size.pt)
                            if run.font.bold:
                                is_bold = True
                            try:
                                if run.font.color and run.font.color.type == 1 and run.font.color.rgb:
                                    rgb = run.font.color.rgb
                                    color = (rgb[0] / 255.0, rgb[1] / 255.0, rgb[2] / 255.0)
                            except AttributeError:
                                pass
                            break
                        break
                    page.insert_textbox(
                        rect, text,
                        fontsize=min(max(fsize, 6.0), 60.0),
                        fontname="hebo" if is_bold else "helv",
                        color=color,
                    )

    if len(pdf) == 0:
        pdf.new_page(width=pw, height=ph)
    out = pdf.tobytes(deflate=True, garbage=4)
    pdf.close()
    return out


def office_to_pdf(office_bytes: bytes, extension: str) -> tuple[bytes, str]:
    """
    Convert an Office document (.docx, .xlsx, .pptx) to PDF.
    Returns (pdf_bytes, engine_used) where engine_used is "libreoffice" or "builtin_fallback".
    """
    ext = extension.lower()
    if not ext.startswith("."):
        ext = f".{ext}"
    if ext not in (".docx", ".xlsx", ".pptx"):
        raise ValueError(f"Unsupported Office format: {ext}. Supported: .docx, .xlsx, .pptx")

    soffice = find_libreoffice()
    if soffice:
        try:
            pdf_bytes = _convert_with_libreoffice(office_bytes, ext, soffice)
            logger.info(f"Office → PDF ({ext}) via LibreOffice: {len(pdf_bytes)} bytes")
            return pdf_bytes, "libreoffice"
        except Exception as e:
            logger.warning(f"LibreOffice failed, falling back to built-in renderer: {e}")

    if ext == ".docx":
        pdf_bytes = _docx_to_pdf_builtin(office_bytes)
    elif ext == ".xlsx":
        pdf_bytes = _xlsx_to_pdf_builtin(office_bytes)
    else:
        pdf_bytes = _pptx_to_pdf_builtin(office_bytes)

    logger.info(f"Office → PDF ({ext}) via builtin_fallback: {len(pdf_bytes)} bytes")
    return pdf_bytes, "builtin_fallback"
