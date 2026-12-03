"""
Image conversion service for PDF Tool.
Handles PDF ↔ Image conversions using PyMuPDF and Pillow.
"""
import io
import logging
import re
from pathlib import Path

import pymupdf as fitz  # PyMuPDF
from PIL import Image, ImageOps

from app.config import DEFAULT_DPI, DEFAULT_JPEG_QUALITY

logger = logging.getLogger("pdf-tool.image-service")

_PAGE_SIZES_PT = {
    "a4": (595.0, 842.0),
    "letter": (612.0, 792.0),
    "legal": (612.0, 1008.0),
    "a3": (842.0, 1191.0),
}


def _sanitize_prefix(name: str) -> str:
    stem = Path(name).stem if name else "document"
    clean = re.sub(r"[^a-zA-Z0-9_\-]+", "_", stem).strip("_")
    return clean or "document"


def pdf_to_images(
    pdf_bytes: bytes,
    format: str = "jpg",
    dpi: int = DEFAULT_DPI,
    pages: list[int] = None,
    quality: int = DEFAULT_JPEG_QUALITY,
    transparent: bool = False,
    filename_prefix: str = "document",
) -> list[tuple[str, bytes]]:
    """
    Convert PDF pages to images (jpg, png, webp).
    Returns list of (filename, image_bytes) tuples with structured zero-padded names.
    """
    fmt = format.lower().strip()
    if fmt == "jpeg":
        fmt = "jpg"
    if fmt not in ("jpg", "png", "webp"):
        raise ValueError(f"Unsupported image format: {format}. Use jpg, png, or webp.")

    quality = max(10, min(100, int(quality)))
    prefix = _sanitize_prefix(filename_prefix)

    doc = fitz.open(stream=pdf_bytes, filetype="pdf")
    try:
        total = len(doc)
        if total == 0:
            raise ValueError("PDF has 0 pages.")

        target_pages = pages if pages else list(range(1, total + 1))
        results: list[tuple[str, bytes]] = []

        use_alpha = transparent and fmt in ("png", "webp")
        zoom = dpi / 72.0
        mat = fitz.Matrix(zoom, zoom)

        for p in target_pages:
            if p < 1 or p > total:
                continue

            page = doc[p - 1]
            pix = page.get_pixmap(matrix=mat, alpha=use_alpha)
            if pix.width <= 0 or pix.height <= 0:
                raise ValueError(f"Rendered page {p} has invalid dimensions.")

            if fmt == "jpg":
                img = Image.open(io.BytesIO(pix.tobytes("png")))
                if img.mode in ("RGBA", "LA", "P"):
                    bg = Image.new("RGB", img.size, (255, 255, 255))
                    if img.mode in ("RGBA", "LA"):
                        bg.paste(img, mask=img.split()[-1])
                    else:
                        bg.paste(img)
                    img = bg
                elif img.mode != "RGB":
                    img = img.convert("RGB")
                buf = io.BytesIO()
                img.save(buf, format="JPEG", quality=quality, optimize=True)
                img_bytes = buf.getvalue()
            elif fmt == "webp":
                img = Image.open(io.BytesIO(pix.tobytes("png")))
                if not use_alpha and img.mode != "RGB":
                    img = img.convert("RGB")
                buf = io.BytesIO()
                img.save(buf, format="WEBP", quality=quality, method=4)
                img_bytes = buf.getvalue()
            else:
                img_bytes = pix.tobytes("png")

            filename = f"{prefix}_page_{p:03d}.{fmt}"
            results.append((filename, img_bytes))
            logger.info(f"Converted page {p} to {fmt} ({len(img_bytes)} bytes)")

        if not results:
            raise ValueError("No valid pages were selected for conversion.")
        return results
    finally:
        doc.close()


def images_to_pdf(
    image_data_list: list[tuple[str, bytes]],
    page_size: str = "a4",
    orientation: str = "auto",
    margin_pt: float = 20.0,
    image_fit: str = "fit_to_page",
    custom_width_pt: float | None = None,
    custom_height_pt: float | None = None,
    rotations: list[int] | None = None,
) -> bytes:
    """
    Convert one or more images to a single PDF.
    Supports page_size (a4, letter, legal, a3, original, custom),
    orientation (auto, portrait, landscape), margin_pt, image_fit (fit_to_page, original, fill),
    and per-image rotations.
    """
    if not image_data_list:
        raise ValueError("At least one image is required")

    doc = fitz.open()
    try:
        for idx, (filename, img_bytes) in enumerate(image_data_list):
            try:
                img = Image.open(io.BytesIO(img_bytes))
                img = ImageOps.exif_transpose(img)

                # Apply user rotation if specified
                rot = rotations[idx] if rotations and idx < len(rotations) else 0
                rot = int(rot) % 360
                if rot in (90, 180, 270):
                    # PIL rotate is counter-clockwise, so negate for clockwise
                    img = img.rotate(-rot, expand=True)

                # Flatten transparency onto white background for clean PDF embedding
                if img.mode in ("RGBA", "P", "LA"):
                    bg = Image.new("RGB", img.size, (255, 255, 255))
                    if img.mode in ("RGBA", "LA"):
                        bg.paste(img, mask=img.split()[-1])
                    else:
                        bg.paste(img.convert("RGBA"), mask=img.convert("RGBA").split()[-1])
                    img = bg
                elif img.mode != "RGB":
                    img = img.convert("RGB")

                img_buf = io.BytesIO()
                img.save(img_buf, format="JPEG", quality=95)
                img_data = img_buf.getvalue()

                img_w_px, img_h_px = img.size
                # Convert pixels to points (assume 96 DPI if no DPI info, or 72 DPI for original)
                dpi_x, dpi_y = img.info.get("dpi", (96, 96))
                dpi_x = dpi_x if dpi_x and dpi_x > 0 else 96
                dpi_y = dpi_y if dpi_y and dpi_y > 0 else 96
                img_w_pt = img_w_px * 72.0 / dpi_x
                img_h_pt = img_h_px * 72.0 / dpi_y

                ps_key = (page_size or "a4").lower()
                if ps_key == "original" or image_fit == "original":
                    pw = img_w_pt + margin_pt * 2
                    ph = img_h_pt + margin_pt * 2
                    target_rect = fitz.Rect(margin_pt, margin_pt, pw - margin_pt, ph - margin_pt)
                else:
                    if ps_key == "custom" and custom_width_pt and custom_height_pt:
                        pw, ph = float(custom_width_pt), float(custom_height_pt)
                    else:
                        pw, ph = _PAGE_SIZES_PT.get(ps_key, _PAGE_SIZES_PT["a4"])

                    # Orientation handling
                    if orientation == "landscape" and pw < ph:
                        pw, ph = ph, pw
                    elif orientation == "portrait" and pw > ph:
                        pw, ph = ph, pw
                    elif orientation == "auto":
                        if img_w_px > img_h_px and pw < ph:
                            pw, ph = ph, pw
                        elif img_h_px > img_w_px and pw > ph:
                            pw, ph = ph, pw

                    avail_w = max(pw - 2 * margin_pt, 10.0)
                    avail_h = max(ph - 2 * margin_pt, 10.0)
                    scale = min(avail_w / img_w_px, avail_h / img_h_px)
                    draw_w = img_w_px * scale
                    draw_h = img_h_px * scale
                    x0 = (pw - draw_w) / 2.0
                    y0 = (ph - draw_h) / 2.0
                    target_rect = fitz.Rect(x0, y0, x0 + draw_w, y0 + draw_h)

                page = doc.new_page(width=pw, height=ph)
                page.insert_image(target_rect, stream=img_data)
                logger.info(f"Added image: {filename} ({img_w_px}x{img_h_px}) -> page {pw:.0f}x{ph:.0f}pt")

            except Exception as e:
                logger.error(f"Failed to process image {filename}: {e}")
                raise ValueError(f"Error processing image '{filename}': {str(e)}")

        output = doc.tobytes(deflate=True, garbage=4)
        logger.info(f"Created PDF from {len(image_data_list)} images ({len(output)} bytes)")
        return output
    finally:
        doc.close()
