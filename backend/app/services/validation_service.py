"""
Output Validation Service for PDF Tool.
Validates generated DOCX, XLSX, PPTX, and PDF files to ensure they are
not corrupt, empty, or missing expected structure before returning to users.
"""
import io
import zipfile
import logging

import pymupdf as fitz
from docx import Document
from openpyxl import load_workbook
from pptx import Presentation

logger = logging.getLogger("pdf-tool.validation")


def validate_docx(docx_bytes: bytes, expected_pages: int | None = None) -> dict:
    """Validate a generated DOCX file."""
    if not docx_bytes or len(docx_bytes) < 100:
        return {"valid": False, "error": "Generated DOCX is empty or too small."}

    try:
        buf = io.BytesIO(docx_bytes)
        with zipfile.ZipFile(buf, "r") as zf:
            names = set(zf.namelist())
            if "word/document.xml" not in names or "[Content_Types].xml" not in names:
                return {"valid": False, "error": "DOCX archive is missing required XML parts."}
            # Test CRC of all entries
            bad = zf.testzip()
            if bad is not None:
                return {"valid": False, "error": f"DOCX archive has corrupt entry: {bad}"}

        buf.seek(0)
        doc = Document(buf)
        para_count = len(doc.paragraphs)
        table_count = len(doc.tables)
        image_count = len(doc.inline_shapes)
        section_count = len(doc.sections)

        # Count non-empty text across paragraphs and tables
        text_chars = sum(len(p.text.strip()) for p in doc.paragraphs)
        for tbl in doc.tables:
            for row in tbl.rows:
                for cell in row.cells:
                    text_chars += len(cell.text.strip())

        warnings: list[str] = []
        if text_chars == 0 and image_count == 0:
            warnings.append("Generated DOCX contains no text or images.")

        return {
            "valid": True,
            "paragraphs": para_count,
            "tables": table_count,
            "images": image_count,
            "sections": section_count,
            "text_chars": text_chars,
            "expected_pages": expected_pages,
            "warnings": warnings,
            "error": None,
        }
    except Exception as e:
        logger.error(f"DOCX validation failed: {e}")
        return {"valid": False, "error": f"Validasi DOCX gagal: {e}"}


def compare_pdf_and_docx(pdf_bytes: bytes, docx_bytes: bytes) -> dict:
    """
    Compare source PDF against generated DOCX for text retention and visual similarity.
    Renders DOCX via office_to_pdf_service to compare page thumbnails.
    """
    try:
        pdf_doc = fitz.open(stream=pdf_bytes, filetype="pdf")
        src_pages = len(pdf_doc)
        src_words: set[str] = set()
        for page in pdf_doc:
            for w in page.get_text("text").split():
                clean = w.strip(".,;:!?()[]{}\"'").lower()
                if len(clean) >= 2:
                    src_words.add(clean)

        docx_doc = Document(io.BytesIO(docx_bytes))
        dst_text_parts = [p.text for p in docx_doc.paragraphs]
        for sec in docx_doc.sections:
            for p in sec.header.paragraphs:
                dst_text_parts.append(p.text)
            for p in sec.footer.paragraphs:
                dst_text_parts.append(p.text)
        for tbl in docx_doc.tables:
            for row in tbl.rows:
                for cell in row.cells:
                    dst_text_parts.append(cell.text)
        # Also read VML textbox paragraphs if visual_priority was used
        for txbx in docx_doc.element.body.findall(".//{http://schemas.openxmlformats.org/wordprocessingml/2006/main}txbxContent"):
            for t_el in txbx.findall(".//{http://schemas.openxmlformats.org/wordprocessingml/2006/main}t"):
                if t_el.text:
                    dst_text_parts.append(t_el.text)

        dst_words: set[str] = set()
        for w in " ".join(dst_text_parts).split():
            clean = w.strip(".,;:!?()[]{}\"'").lower()
            if len(clean) >= 2:
                dst_words.add(clean)

        if src_words:
            text_retention = round(len(src_words & dst_words) / len(src_words) * 100, 1)
        else:
            text_retention = 100.0

        visual_similarity = None
        try:
            from app.services.office_to_pdf_service import office_to_pdf
            from PIL import Image
            import numpy as np  # optional

            rendered_pdf, _ = office_to_pdf(docx_bytes, ".docx")
            ren_doc = fitz.open(stream=rendered_pdf, filetype="pdf")
            if len(ren_doc) > 0 and src_pages > 0:
                p_src = pdf_doc[0].get_pixmap(matrix=fitz.Matrix(1.0, 1.0))
                p_dst = ren_doc[0].get_pixmap(matrix=fitz.Matrix(1.0, 1.0))
                im1 = Image.open(io.BytesIO(p_src.tobytes("png"))).convert("L").resize((200, 280))
                im2 = Image.open(io.BytesIO(p_dst.tobytes("png"))).convert("L").resize((200, 280))
                b1 = list(im1.getdata())
                b2 = list(im2.getdata())
                mad = sum(abs(a - b) for a, b in zip(b1, b2)) / (len(b1) * 255.0)
                visual_similarity = round((1.0 - mad) * 100, 1)
            ren_doc.close()
        except Exception:
            # Fallback without numpy or if rendering unavailable
            try:
                from app.services.office_to_pdf_service import office_to_pdf
                from PIL import Image
                rendered_pdf, _ = office_to_pdf(docx_bytes, ".docx")
                ren_doc = fitz.open(stream=rendered_pdf, filetype="pdf")
                if len(ren_doc) > 0 and src_pages > 0:
                    p_src = pdf_doc[0].get_pixmap(matrix=fitz.Matrix(1.0, 1.0))
                    p_dst = ren_doc[0].get_pixmap(matrix=fitz.Matrix(1.0, 1.0))
                    im1 = Image.open(io.BytesIO(p_src.tobytes("png"))).convert("L").resize((150, 210))
                    im2 = Image.open(io.BytesIO(p_dst.tobytes("png"))).convert("L").resize((150, 210))
                    b1 = list(im1.getdata())
                    b2 = list(im2.getdata())
                    mad = sum(abs(a - b) for a, b in zip(b1, b2)) / (len(b1) * 255.0)
                    visual_similarity = round((1.0 - mad) * 100, 1)
                ren_doc.close()
            except Exception:
                pass

        pdf_doc.close()
        return {
            "source_pages": src_pages,
            "text_retention_percent": text_retention,
            "visual_similarity_percent": visual_similarity,
        }
    except Exception as e:
        logger.warning(f"PDF-DOCX comparison skipped: {e}")
        return {}


def validate_xlsx(xlsx_bytes: bytes) -> dict:
    """Validate a generated XLSX file."""
    if not xlsx_bytes or len(xlsx_bytes) < 100:
        return {"valid": False, "error": "Generated XLSX is empty or too small."}

    try:
        buf = io.BytesIO(xlsx_bytes)
        wb = load_workbook(buf, data_only=False)
        sheet_names = wb.sheetnames
        if not sheet_names:
            return {"valid": False, "error": "XLSX workbook contains no worksheets."}

        total_rows = 0
        total_cells = 0
        numeric_cells = 0
        formula_cells = 0

        for name in sheet_names:
            ws = wb[name]
            total_rows += ws.max_row or 0
            for row in ws.iter_rows(values_only=True):
                for val in row:
                    if val is not None and val != "":
                        total_cells += 1
                        if isinstance(val, (int, float)):
                            numeric_cells += 1
                        elif isinstance(val, str) and val.startswith("="):
                            formula_cells += 1

        wb.close()
        return {
            "valid": True,
            "sheets": len(sheet_names),
            "sheet_names": sheet_names,
            "total_rows": total_rows,
            "non_empty_cells": total_cells,
            "numeric_cells": numeric_cells,
            "formula_cells": formula_cells,
            "error": None,
        }
    except Exception as e:
        logger.error(f"XLSX validation failed: {e}")
        return {"valid": False, "error": f"XLSX validation failed: {e}"}


def validate_pptx(pptx_bytes: bytes, expected_slides: int | None = None) -> dict:
    """Validate a generated PPTX file."""
    if not pptx_bytes or len(pptx_bytes) < 100:
        return {"valid": False, "error": "Generated PPTX is empty or too small."}

    try:
        buf = io.BytesIO(pptx_bytes)
        prs = Presentation(buf)
        slide_count = len(prs.slides)
        if slide_count == 0:
            return {"valid": False, "error": "PPTX presentation contains 0 slides."}

        text_boxes = 0
        pictures = 0
        for slide in prs.slides:
            for shape in slide.shapes:
                if shape.has_text_frame:
                    text_boxes += 1
                if shape.shape_type == 13:  # MSO_SHAPE_TYPE.PICTURE
                    pictures += 1

        warnings: list[str] = []
        if expected_slides is not None and slide_count != expected_slides:
            warnings.append(f"Expected {expected_slides} slides, got {slide_count}.")

        return {
            "valid": True,
            "slides": slide_count,
            "text_boxes": text_boxes,
            "pictures": pictures,
            "warnings": warnings,
            "error": None,
        }
    except Exception as e:
        logger.error(f"PPTX validation failed: {e}")
        return {"valid": False, "error": f"PPTX validation failed: {e}"}


def validate_pdf_output(pdf_bytes: bytes, expected_pages: int | None = None) -> dict:
    """Validate a generated PDF file."""
    if not pdf_bytes or len(pdf_bytes) < 50:
        return {"valid": False, "error": "Generated PDF is empty or too small."}

    try:
        doc = fitz.open(stream=pdf_bytes, filetype="pdf")
        try:
            page_count = len(doc)
            if page_count == 0:
                return {"valid": False, "error": "Generated PDF has 0 pages."}

            # Verify first page can be rendered
            first_rect = doc[0].rect
            pix = doc[0].get_pixmap(matrix=fitz.Matrix(0.5, 0.5))
            if pix.width <= 0 or pix.height <= 0:
                return {"valid": False, "error": "Generated PDF page rendered with 0 dimensions."}

            warnings: list[str] = []
            if expected_pages is not None and page_count != expected_pages:
                warnings.append(f"Expected {expected_pages} pages, got {page_count}.")

            return {
                "valid": True,
                "page_count": page_count,
                "first_page_size": {"width": round(first_rect.width, 1), "height": round(first_rect.height, 1)},
                "warnings": warnings,
                "error": None,
            }
        finally:
            doc.close()
    except Exception as e:
        logger.error(f"PDF validation failed: {e}")
        return {"valid": False, "error": f"PDF validation failed: {e}"}
