"""
PDF type detector and document analyzer utility.
Detects whether a PDF contains text layers, is scanned (image-only), or mixed,
and performs structural analysis for conversion strategy selection.
"""
import logging
from collections import Counter
import pymupdf as fitz

logger = logging.getLogger("pdf-tool.pdf-detector")


def get_page_text_ratio(pdf_bytes: bytes, page_num: int) -> float:
    """
    Calculate the ratio of text content on a specific page.
    Returns a value between 0.0 (no text) and 1.0 (full text).
    page_num is 1-indexed.
    """
    doc = fitz.open(stream=pdf_bytes, filetype="pdf")
    try:
        if page_num < 1 or page_num > len(doc):
            return 0.0
        page = doc[page_num - 1]
        text = page.get_text("text").strip()
        return 1.0 if len(text) > 10 else 0.0
    finally:
        doc.close()


def detect_pdf_type(pdf_bytes: bytes) -> str:
    """
    Detect the type of PDF content.
    Returns:
        "text"    — most pages have extractable text
        "scanned" — most pages are image-only (no text layer)
        "mixed"   — some pages have text, some don't
    """
    doc = fitz.open(stream=pdf_bytes, filetype="pdf")
    try:
        total = len(doc)
        if total == 0:
            return "text"

        text_pages = 0
        for i in range(total):
            text = doc[i].get_text("text").strip()
            if len(text) > 10:
                text_pages += 1

        ratio = text_pages / total
        if ratio >= 0.8:
            result = "text"
        elif ratio <= 0.2:
            result = "scanned"
        else:
            result = "mixed"

        logger.info(f"PDF type: {result} ({text_pages}/{total} pages have text)")
        return result
    finally:
        doc.close()


def page_has_text(pdf_bytes: bytes, page_num: int) -> bool:
    """
    Check if a specific page has extractable text.
    page_num is 0-indexed.
    """
    doc = fitz.open(stream=pdf_bytes, filetype="pdf")
    try:
        if page_num < 0 or page_num >= len(doc):
            return False
        text = doc[page_num].get_text("text").strip()
        return len(text) > 10
    finally:
        doc.close()


def _detect_multi_column_on_page(page: fitz.Page) -> bool:
    """Heuristic to detect if a page has a 2+ column text layout."""
    blocks = page.get_text("blocks")
    # block tuple: (x0, y0, x1, y1, text, block_no, block_type)
    text_blocks = [
        b for b in blocks
        if b[6] == 0 and len(b[4].strip()) > 20 and (b[2] - b[0]) < page.rect.width * 0.55
    ]
    if len(text_blocks) < 2:
        return False

    page_mid = page.rect.width / 2
    left_blocks = [b for b in text_blocks if b[2] < page_mid + 20]
    right_blocks = [b for b in text_blocks if b[0] > page_mid - 20]

    if not left_blocks or not right_blocks:
        return False

    # Check vertical overlap between at least one left and one right block
    for lb in left_blocks:
        for rb in right_blocks:
            y_overlap = min(lb[3], rb[3]) - max(lb[1], rb[1])
            if y_overlap > 10:
                return True
    return False


def analyze_pdf(pdf_bytes: bytes, max_sample_pages: int = 10) -> dict:
    """
    Perform comprehensive document analysis on a PDF to guide conversion strategy
    and provide pre-conversion warnings to the user.
    """
    try:
        doc = fitz.open(stream=pdf_bytes, filetype="pdf")
    except Exception as e:
        raise ValueError(f"Cannot open PDF file (may be corrupted): {e}")

    try:
        is_encrypted = doc.is_encrypted or doc.needs_pass
        total_pages = len(doc)
        if is_encrypted:
            return {
                "page_count": total_pages,
                "is_encrypted": True,
                "pdf_type": "encrypted",
                "has_selectable_text": False,
                "has_tables": False,
                "image_count": 0,
                "is_multi_column": False,
                "has_header_footer": False,
                "orientation": "unknown",
                "fonts": [],
                "has_complex_graphics": False,
                "recommended_mode": "unlock_required",
                "warnings": ["PDF dilindungi kata sandi. Buka kunci PDF terlebih dahulu sebelum mengonversi."],
            }

        sample_count = min(total_pages, max_sample_pages)
        text_pages = 0
        scanned_pages = 0
        total_images = 0
        has_tables = False
        is_multi_column = False
        has_complex_graphics = False
        orientations = set()
        font_counter: Counter = Counter()
        top_texts: list[str] = []
        bottom_texts: list[str] = []

        for i in range(total_pages):
            page = doc[i]
            rect = page.rect
            orientations.add("landscape" if rect.width > rect.height else "portrait")

            text = page.get_text("text").strip()
            if len(text) > 10:
                text_pages += 1
            else:
                scanned_pages += 1

            # Detailed inspection on sample pages for speed on huge docs
            if i < sample_count:
                total_images += len(page.get_images(full=False))

                # Fonts
                for f in page.get_fonts(full=False):
                    fname = f[3] if len(f) > 3 else ""
                    if fname:
                        # Strip subset prefix like ABCDEF+
                        clean_name = fname.split("+")[-1]
                        font_counter[clean_name] += 1

                # Tables
                if not has_tables:
                    try:
                        tf = page.find_tables()
                        if tf and len(tf.tables) > 0:
                            has_tables = True
                    except Exception:
                        pass

                # Multi-column
                if not is_multi_column and len(text) > 50:
                    if _detect_multi_column_on_page(page):
                        is_multi_column = True

                # Vector graphics
                if not has_complex_graphics:
                    try:
                        drawings = page.get_drawings()
                        if len(drawings) > 80:
                            has_complex_graphics = True
                    except Exception:
                        pass

                # Header / footer heuristic
                blocks = page.get_text("blocks")
                for b in blocks:
                    if b[6] == 0 and b[4].strip():
                        if b[1] < rect.height * 0.10:
                            top_texts.append(b[4].strip()[:40])
                        elif b[3] > rect.height * 0.90:
                            bottom_texts.append(b[4].strip()[:40])

        ratio = text_pages / total_pages if total_pages > 0 else 1.0
        if ratio >= 0.8:
            pdf_type = "text"
        elif ratio <= 0.2:
            pdf_type = "scanned"
        else:
            pdf_type = "mixed"

        has_header_footer = False
        if total_pages >= 2:
            if len(top_texts) >= 2 and len(set(top_texts)) < len(top_texts):
                has_header_footer = True
            if len(bottom_texts) >= 2 and len(set(bottom_texts)) < len(bottom_texts):
                has_header_footer = True

        orientation = (
            "mixed" if len(orientations) > 1
            else (next(iter(orientations)) if orientations else "portrait")
        )

        # Recommend mode
        if pdf_type == "scanned":
            recommended_mode = "ocr"
        elif is_multi_column or has_complex_graphics or total_images > sample_count * 2:
            recommended_mode = "layout_preserved"
        else:
            recommended_mode = "editable"

        warnings: list[str] = []
        if pdf_type == "scanned":
            warnings.append(
                "PDF ini tampak berupa hasil scan (tanpa teks yang dapat dipilih). Mode OCR disarankan."
            )
        elif pdf_type == "mixed":
            warnings.append(
                "Sebagian halaman tidak memiliki lapisan teks dan mungkin memerlukan OCR."
            )
        if is_multi_column:
            warnings.append(
                "Tata letak multi-kolom terdeteksi. Mode Tata Letak Seimbang atau Prioritas Tampilan disarankan."
            )
        if has_complex_graphics:
            warnings.append(
                "Grafik vektor kompleks terdeteksi; beberapa elemen dekoratif mungkin tidak dapat diubah menjadi objek Word yang bisa diedit."
            )
        if font_counter:
            non_standard = [
                f for f in font_counter
                if not any(
                    std in f.lower()
                    for std in ("arial", "times", "calibri", "cambria", "helvetica", "courier", "georgia", "verdana", "tahoma", "segoe", "roboto", "noto")
                )
            ]
            if non_standard:
                warnings.append(
                    f"Dokumen menggunakan font khusus/tertanam ({', '.join(non_standard[:3])}) yang mungkin diganti oleh Word jika tidak terpasang."
                )

        first_rect = doc[0].rect if total_pages > 0 else fitz.Rect(0, 0, 595, 842)
        return {
            "page_count": total_pages,
            "is_encrypted": False,
            "pdf_type": pdf_type,
            "has_selectable_text": text_pages > 0,
            "text_pages": text_pages,
            "scanned_pages": scanned_pages,
            "has_tables": has_tables,
            "image_count": total_images,
            "is_multi_column": is_multi_column,
            "has_header_footer": has_header_footer,
            "orientation": orientation,
            "page_size_pt": {
                "width": round(first_rect.width, 1),
                "height": round(first_rect.height, 1),
            },
            "fonts": [f for f, _ in font_counter.most_common(10)],
            "has_complex_graphics": has_complex_graphics,
            "recommended_mode": recommended_mode,
            "warnings": warnings,
        }
    finally:
        doc.close()
