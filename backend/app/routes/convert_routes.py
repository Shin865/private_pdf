"""
Conversion API routes.
Handles PDF ↔ Image, PDF → Office, Office → PDF, and pre-conversion analysis.
"""
import asyncio
import io
import json
import zipfile
from pathlib import Path
from fastapi import APIRouter, UploadFile, File, Form, HTTPException
from app.services import image_service
from app.services import word_service
from app.services import excel_service
from app.services import powerpoint_service
from app.services import text_service
from app.services import office_to_pdf_service
from app.services import validation_service
from app.services.file_manager import FileManager
from app.utils.validators import validate_upload_file, validate_pdf_content
from app.utils.pdf_detector import analyze_pdf
from app.config import ALLOWED_IMAGE_EXTENSIONS, DEFAULT_JPEG_QUALITY

router = APIRouter()


@router.post("/analyze")
async def analyze_document(file: UploadFile = File(...)):
    """Analyze a PDF document before conversion to recommend mode and surface warnings."""
    content = await validate_upload_file(file, {".pdf"})
    validate_pdf_content(content, allow_encrypted=True)
    try:
        analysis = await asyncio.to_thread(analyze_pdf, content)
        return analysis
    except Exception as e:
        raise HTTPException(status_code=400, detail=f"Failed to analyze PDF: {str(e)}")


@router.post("/pdf-to-image")
async def pdf_to_image(
    file: UploadFile = File(...),
    format: str = Form("jpg"),
    dpi: int = Form(150),
    pages: str = Form(None),
    quality: int = Form(DEFAULT_JPEG_QUALITY),
    transparent: bool = Form(False),
    as_zip: bool = Form(True),
):
    """
    Convert PDF pages to images (jpg, png, webp).
    Returns a single image if 1 page, or a ZIP (or individual file list if as_zip=False) for multiple pages.
    """
    content = await validate_upload_file(file, {".pdf"})
    validate_pdf_content(content)

    fmt = format.lower().strip()
    if fmt == "jpeg":
        fmt = "jpg"
    if fmt not in ("jpg", "png", "webp"):
        raise HTTPException(status_code=400, detail="Format must be: jpg, png, or webp")

    if dpi < 72 or dpi > 600:
        raise HTTPException(status_code=400, detail="DPI must be between 72 and 600")

    page_list = None
    if pages:
        try:
            page_list = json.loads(pages)
        except json.JSONDecodeError:
            raise HTTPException(status_code=400, detail="Invalid pages format")

    prefix = Path(file.filename or "document").stem
    try:
        results = await asyncio.to_thread(
            image_service.pdf_to_images,
            content,
            format=fmt,
            dpi=dpi,
            pages=page_list,
            quality=quality,
            transparent=transparent,
            filename_prefix=prefix,
        )
    except ValueError as e:
        raise HTTPException(status_code=400, detail=str(e))
    except Exception as e:
        raise HTTPException(status_code=500, detail=f"Image conversion failed: {str(e)}")

    if len(results) == 1:
        filename, img_bytes = results[0]
        file_id, _ = FileManager.save_output(img_bytes, f".{fmt}")
        return {
            "type": "single",
            "file_id": file_id,
            "filename": filename,
            "size": len(img_bytes),
            "image_count": 1,
            "download_url": f"/api/files/download/{file_id}",
        }

    if not as_zip:
        items = []
        total_size = 0
        for filename, img_bytes in results:
            fid, _ = FileManager.save_output(img_bytes, f".{fmt}")
            total_size += len(img_bytes)
            items.append({
                "file_id": fid,
                "filename": filename,
                "size": len(img_bytes),
                "download_url": f"/api/files/download/{fid}",
            })
        return {
            "type": "multiple",
            "file_id": items[0]["file_id"],
            "filename": items[0]["filename"],
            "size": total_size,
            "image_count": len(items),
            "files": items,
            "download_url": items[0]["download_url"],
        }

    zip_buffer = io.BytesIO()
    with zipfile.ZipFile(zip_buffer, "w", zipfile.ZIP_DEFLATED) as zf:
        for filename, img_bytes in results:
            zf.writestr(filename, img_bytes)

    zip_bytes = zip_buffer.getvalue()
    file_id, _ = FileManager.save_output(zip_bytes, ".zip")

    return {
        "type": "zip",
        "file_id": file_id,
        "filename": f"{prefix}_images.zip",
        "size": len(zip_bytes),
        "image_count": len(results),
        "download_url": f"/api/files/download/{file_id}",
    }


@router.post("/image-to-pdf")
async def image_to_pdf(
    files: list[UploadFile] = File(...),
    page_size: str = Form("a4"),
    orientation: str = Form("auto"),
    margin_pt: float = Form(20.0),
    image_fit: str = Form("fit_to_page"),
    custom_width_pt: float = Form(None),
    custom_height_pt: float = Form(None),
    rotations: str = Form(None),
):
    """Convert one or more images to a single PDF with layout options."""
    if not files:
        raise HTTPException(status_code=400, detail="At least one image is required")

    rot_list = None
    if rotations:
        try:
            rot_list = json.loads(rotations)
        except json.JSONDecodeError:
            raise HTTPException(status_code=400, detail="Invalid rotations format")

    image_data_list = []
    for f in files:
        content = await validate_upload_file(f, ALLOWED_IMAGE_EXTENSIONS)
        image_data_list.append((f.filename, content))

    try:
        result = await asyncio.to_thread(
            image_service.images_to_pdf,
            image_data_list,
            page_size=page_size,
            orientation=orientation,
            margin_pt=margin_pt,
            image_fit=image_fit,
            custom_width_pt=custom_width_pt,
            custom_height_pt=custom_height_pt,
            rotations=rot_list,
        )
    except ValueError as e:
        raise HTTPException(status_code=400, detail=str(e))
    except Exception as e:
        raise HTTPException(status_code=500, detail=f"Image to PDF conversion failed: {str(e)}")

    val = await asyncio.to_thread(validation_service.validate_pdf_output, result, len(image_data_list))
    if not val["valid"]:
        raise HTTPException(status_code=500, detail=val["error"])

    file_id, _ = FileManager.save_output(result, ".pdf")
    return {
        "file_id": file_id,
        "filename": "images_converted.pdf",
        "size": len(result),
        "image_count": len(image_data_list),
        "validation": val,
        "download_url": f"/api/files/download/{file_id}",
    }


# ===== PDF → Office Conversion Endpoints =====


@router.post("/pdf-to-word")
async def pdf_to_word(
    file: UploadFile = File(...),
    mode: str = Form("balanced"),
    extract_images: bool = Form(True),
    detect_tables: bool = Form(True),
    ocr_languages: str = Form("eng+ind"),
):
    """
    Konversi PDF ke Word (.docx).
    Mode: balanced (bawaan), visual_priority, editable_priority, ocr
    """
    content = await validate_upload_file(file, {".pdf"})
    validate_pdf_content(content)

    valid_modes = (
        "balanced", "visual_priority", "editable_priority",
        "auto", "automatic", "editable", "flowing_text", "layout_preserved", "preserve_layout", "ocr",
    )
    if mode not in valid_modes:
        raise HTTPException(
            status_code=400,
            detail=f"Mode konversi tidak valid. Pilihan: {', '.join(valid_modes)}"
        )

    try:
        result = await asyncio.to_thread(
            word_service.pdf_to_word,
            content,
            mode=mode,
            extract_images=extract_images,
            detect_tables=detect_tables,
            ocr_languages=ocr_languages,
        )
    except RuntimeError as e:
        raise HTTPException(status_code=503, detail=str(e))
    except ValueError as e:
        raise HTTPException(status_code=400, detail=str(e))
    except Exception as e:
        raise HTTPException(status_code=500, detail=f"Konversi PDF ke Word gagal: {str(e)}")

    val = await asyncio.to_thread(validation_service.validate_docx, result)
    if not val["valid"]:
        raise HTTPException(status_code=500, detail=f"Hasil DOCX gagal validasi: {val['error']}")

    comp = await asyncio.to_thread(validation_service.compare_pdf_and_docx, content, result)
    val.update(comp)

    stem = Path(file.filename or "document").stem
    file_id, _ = FileManager.save_output(result, ".docx")

    return {
        "file_id": file_id,
        "filename": f"{stem}.docx",
        "size": len(result),
        "mode": mode,
        "validation": val,
        "download_url": f"/api/files/download/{file_id}",
    }


@router.post("/pdf-to-excel")
async def pdf_to_excel(
    file: UploadFile = File(...),
    mode: str = Form("automatic"),
    pages: str = Form(None),
):
    """Convert PDF to Excel (.xlsx)."""
    content = await validate_upload_file(file, {".pdf"})
    validate_pdf_content(content)

    valid_modes = ("automatic", "detect_tables", "one_page_one_sheet", "all_pages_one_sheet")
    if mode not in valid_modes:
        raise HTTPException(status_code=400, detail=f"Mode must be one of: {', '.join(valid_modes)}")

    page_list = None
    if pages:
        try:
            page_list = json.loads(pages)
        except json.JSONDecodeError:
            raise HTTPException(status_code=400, detail="Invalid pages format")

    try:
        result = await asyncio.to_thread(excel_service.pdf_to_excel, content, mode=mode, pages=page_list)
    except ValueError as e:
        raise HTTPException(status_code=400, detail=str(e))
    except Exception as e:
        raise HTTPException(status_code=500, detail=f"PDF to Excel conversion failed: {str(e)}")

    val = await asyncio.to_thread(validation_service.validate_xlsx, result)
    if not val["valid"]:
        raise HTTPException(status_code=500, detail=f"Generated XLSX failed validation: {val['error']}")

    stem = Path(file.filename or "document").stem
    file_id, _ = FileManager.save_output(result, ".xlsx")
    return {
        "file_id": file_id,
        "filename": f"{stem}.xlsx",
        "size": len(result),
        "mode": mode,
        "validation": val,
        "download_url": f"/api/files/download/{file_id}",
    }


@router.post("/pdf-to-powerpoint")
async def pdf_to_powerpoint(
    file: UploadFile = File(...),
    mode: str = Form("exact"),
    pages: str = Form(None),
    resolution: str = Form("standard"),
):
    """Convert PDF to PowerPoint (.pptx)."""
    content = await validate_upload_file(file, {".pdf"})
    validate_pdf_content(content)

    if mode not in ("editable", "exact"):
        raise HTTPException(status_code=400, detail="Mode must be: editable or exact")
    if resolution not in ("standard", "high"):
        raise HTTPException(status_code=400, detail="Resolution must be: standard or high")

    page_list = None
    if pages:
        try:
            page_list = json.loads(pages)
        except json.JSONDecodeError:
            raise HTTPException(status_code=400, detail="Invalid pages format")

    try:
        result = await asyncio.to_thread(
            powerpoint_service.pdf_to_powerpoint,
            content, mode=mode, pages=page_list, resolution=resolution,
        )
    except ValueError as e:
        raise HTTPException(status_code=400, detail=str(e))
    except Exception as e:
        raise HTTPException(status_code=500, detail=f"PDF to PowerPoint conversion failed: {str(e)}")

    val = await asyncio.to_thread(validation_service.validate_pptx, result)
    if not val["valid"]:
        raise HTTPException(status_code=500, detail=f"Generated PPTX failed validation: {val['error']}")

    stem = Path(file.filename or "presentation").stem
    file_id, _ = FileManager.save_output(result, ".pptx")
    return {
        "file_id": file_id,
        "filename": f"{stem}.pptx",
        "size": len(result),
        "mode": mode,
        "validation": val,
        "download_url": f"/api/files/download/{file_id}",
    }


@router.post("/pdf-to-text")
async def pdf_to_text(
    file: UploadFile = File(...),
    pages: str = Form(None),
    use_ocr: bool = Form(False),
):
    """Convert PDF to plain text (.txt)."""
    content = await validate_upload_file(file, {".pdf"})
    validate_pdf_content(content)

    page_list = None
    if pages:
        try:
            page_list = json.loads(pages)
        except json.JSONDecodeError:
            raise HTTPException(status_code=400, detail="Invalid pages format")

    try:
        result = await asyncio.to_thread(text_service.pdf_to_text, content, pages=page_list, use_ocr=use_ocr)
    except Exception as e:
        raise HTTPException(status_code=500, detail=f"Conversion failed: {str(e)}")

    stem = Path(file.filename or "document").stem
    file_id, _ = FileManager.save_output(result, ".txt")
    return {
        "file_id": file_id,
        "filename": f"{stem}.txt",
        "size": len(result),
        "download_url": f"/api/files/download/{file_id}",
    }


# ===== Office → PDF Conversion Endpoints =====


@router.get("/office-to-pdf/status")
async def office_to_pdf_status():
    """Check whether LibreOffice is available for Office → PDF conversion."""
    lo_available = office_to_pdf_service.is_libreoffice_available()
    return {
        "libreoffice_available": lo_available,
        "engine": "libreoffice" if lo_available else "builtin_fallback",
        "supported_formats": [".docx", ".xlsx", ".pptx"],
    }


@router.post("/office-to-pdf")
async def office_to_pdf(file: UploadFile = File(...)):
    """Convert Office document (.docx, .xlsx, .pptx) to PDF."""
    content = await validate_upload_file(file, {".docx", ".xlsx", ".pptx"})
    ext = Path(file.filename or "").suffix.lower()
    stem = Path(file.filename or "document").stem

    try:
        pdf_bytes, engine_used = await asyncio.to_thread(
            office_to_pdf_service.office_to_pdf, content, ext
        )
    except ValueError as e:
        raise HTTPException(status_code=400, detail=str(e))
    except Exception as e:
        raise HTTPException(status_code=500, detail=f"Office to PDF conversion failed: {str(e)}")

    val = await asyncio.to_thread(validation_service.validate_pdf_output, pdf_bytes)
    if not val["valid"]:
        raise HTTPException(status_code=500, detail=f"Generated PDF failed validation: {val['error']}")

    file_id, _ = FileManager.save_output(pdf_bytes, ".pdf")
    return {
        "file_id": file_id,
        "filename": f"{stem}.pdf",
        "size": len(pdf_bytes),
        "engine": engine_used,
        "validation": val,
        "download_url": f"/api/files/download/{file_id}",
    }
