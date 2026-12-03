"""
PowerPoint conversion service for PDF Tool.
Handles PDF → PowerPoint (.pptx) conversion with editable and exact modes.
"""
import io
import logging

import pymupdf as fitz
from PIL import Image
from pptx import Presentation
from pptx.util import Inches, Pt
from pptx.dml.color import RGBColor

from app.config import RENDER_DPI_STANDARD, RENDER_DPI_HIGH
from app.services.word_service import _map_font_name, _normalize_image_bytes

logger = logging.getLogger("pdf-tool.powerpoint-service")


def _get_slide_dimensions(pdf_page_width: float, pdf_page_height: float):
    """Convert PDF page dimensions (in points) to PowerPoint slide dimensions (EMU)."""
    return int(pdf_page_width * 12700), int(pdf_page_height * 12700)


def _add_editable_slide(prs: Presentation, doc: fitz.Document, page_idx: int):
    """Add a slide with editable text boxes (span-level formatting) and positioned images."""
    page = doc[page_idx]
    rect = page.rect

    blank_layout = prs.slide_layouts[6]
    slide = prs.slides.add_slide(blank_layout)

    slide_width = prs.slide_width
    slide_height = prs.slide_height
    scale_x = slide_width / max(rect.width * 12700, 1)
    scale_y = slide_height / max(rect.height * 12700, 1)
    scale = min(scale_x, scale_y)

    # Center offset if page aspect ratio differs from slide aspect ratio
    offset_x = int((slide_width - rect.width * 12700 * scale) / 2)
    offset_y = int((slide_height - rect.height * 12700 * scale) / 2)

    blocks = page.get_text("dict", flags=fitz.TEXT_PRESERVE_WHITESPACE)["blocks"]

    for block in blocks:
        if block.get("type") != 0:
            continue
        x0, y0, x1, y1 = block["bbox"]

        left = max(0, offset_x + int(x0 * 12700 * scale))
        top = max(0, offset_y + int(y0 * 12700 * scale))
        width = max(int((x1 - x0) * 12700 * scale), Inches(0.4))
        height = max(int((y1 - y0) * 12700 * scale), Inches(0.2))

        if left + width > slide_width:
            width = max(slide_width - left, Inches(0.2))
        if top + height > slide_height:
            height = max(slide_height - top, Inches(0.2))

        try:
            txBox = slide.shapes.add_textbox(left, top, width, height)
            tf = txBox.text_frame
            tf.word_wrap = True

            first_para = True
            for line in block.get("lines", []):
                spans = [s for s in line.get("spans", []) if s.get("text", "")]
                if not spans or not any(s["text"].strip() for s in spans):
                    continue

                if first_para:
                    para = tf.paragraphs[0]
                    first_para = False
                else:
                    para = tf.add_paragraph()

                for span in spans:
                    run = para.add_run()
                    run.text = span["text"]
                    font_name, inf_bold, inf_italic = _map_font_name(span.get("font", ""))
                    flags = span.get("flags", 0)
                    run.font.name = font_name
                    run.font.size = Pt(min(max(span.get("size", 12) * scale, 4), 72))
                    run.font.bold = bool(flags & (1 << 4)) or inf_bold
                    run.font.italic = bool(flags & (1 << 1)) or inf_italic
                    color_int = span.get("color", 0)
                    r = (color_int >> 16) & 0xFF
                    g = (color_int >> 8) & 0xFF
                    b = color_int & 0xFF
                    run.font.color.rgb = RGBColor(r, g, b)
        except Exception as e:
            logger.warning(f"Could not add text box on slide {page_idx + 1}: {e}")

    # Extract and place images using get_image_info for accurate coordinates
    seen_xrefs = set()
    for info in page.get_image_info(xrefs=True):
        xref = info.get("xref", 0)
        if not xref or xref in seen_xrefs:
            continue
        seen_xrefs.add(xref)
        try:
            base_image = doc.extract_image(xref)
            if not base_image or not base_image.get("image"):
                continue
            img_stream = _normalize_image_bytes(base_image["image"])
            if not img_stream:
                continue

            img_bbox = info.get("bbox")
            if img_bbox:
                ix0, iy0, ix1, iy1 = img_bbox
                left = max(0, offset_x + int(ix0 * 12700 * scale))
                top = max(0, offset_y + int(iy0 * 12700 * scale))
                width = max(int((ix1 - ix0) * 12700 * scale), Inches(0.2))
                height = max(int((iy1 - iy0) * 12700 * scale), Inches(0.2))
            else:
                left, top, width, height = Inches(1), Inches(1), Inches(4), Inches(3)

            slide.shapes.add_picture(img_stream, left, top, width, height)
        except Exception as e:
            logger.warning(f"Could not add image {xref} to slide {page_idx + 1}: {e}")


def _add_exact_slide(prs: Presentation, doc: fitz.Document, page_idx: int, dpi: int):
    """Add a slide with the PDF page rendered as a high-DPI image preserving aspect ratio."""
    page = doc[page_idx]
    rect = page.rect

    zoom = dpi / 72.0
    pix = page.get_pixmap(matrix=fitz.Matrix(zoom, zoom))
    img_bytes = pix.tobytes("png")

    blank_layout = prs.slide_layouts[6]
    slide = prs.slides.add_slide(blank_layout)

    slide_w = prs.slide_width
    slide_h = prs.slide_height
    page_w_emu = rect.width * 12700
    page_h_emu = rect.height * 12700
    scale = min(slide_w / max(page_w_emu, 1), slide_h / max(page_h_emu, 1))

    draw_w = int(page_w_emu * scale)
    draw_h = int(page_h_emu * scale)
    left = int((slide_w - draw_w) / 2)
    top = int((slide_h - draw_h) / 2)

    img_stream = io.BytesIO(img_bytes)
    slide.shapes.add_picture(img_stream, left, top, draw_w, draw_h)


def pdf_to_powerpoint(
    pdf_bytes: bytes,
    mode: str = "exact",
    pages: list[int] = None,
    resolution: str = "standard",
) -> bytes:
    """
    Convert PDF to PowerPoint (.pptx).
    """
    doc = fitz.open(stream=pdf_bytes, filetype="pdf")
    try:
        total = len(doc)
        target_pages = pages if pages else list(range(1, total + 1))
        target_pages = [p for p in target_pages if 1 <= p <= total]
        if not target_pages:
            raise ValueError("No valid pages selected for PowerPoint conversion.")

        dpi = RENDER_DPI_HIGH if resolution == "high" else RENDER_DPI_STANDARD
        prs = Presentation()

        first_page = doc[target_pages[0] - 1]
        prs.slide_width, prs.slide_height = _get_slide_dimensions(
            first_page.rect.width, first_page.rect.height
        )

        for p in target_pages:
            page_idx = p - 1
            if mode == "editable":
                _add_editable_slide(prs, doc, page_idx)
            else:
                _add_exact_slide(prs, doc, page_idx, dpi)

        output = io.BytesIO()
        prs.save(output)
        result = output.getvalue()
        logger.info(
            f"PDF → PowerPoint: {len(target_pages)} slides, mode={mode}, "
            f"resolution={resolution}, {len(result)} bytes"
        )
        return result
    finally:
        doc.close()
