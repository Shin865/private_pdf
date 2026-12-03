"""
Excel conversion service for PDF Tool.
Handles PDF → Excel (.xlsx) conversion with table detection,
accurate number/date parsing, and multi-sheet formatting.
"""
import io
import re
import logging
from datetime import datetime

import pymupdf as fitz
import pdfplumber
from openpyxl import Workbook
from openpyxl.styles import Font, PatternFill, Alignment, Border, Side
from openpyxl.utils import get_column_letter

logger = logging.getLogger("pdf-tool.excel-service")

_THIN_BORDER = Border(
    left=Side(style="thin", color="D0D7DE"),
    right=Side(style="thin", color="D0D7DE"),
    top=Side(style="thin", color="D0D7DE"),
    bottom=Side(style="thin", color="D0D7DE"),
)


def _extract_tables_from_page(pdf_bytes: bytes, page_idx: int) -> list[list[list[str]]]:
    """
    Extract tables from a specific PDF page using pdfplumber,
    falling back to PyMuPDF find_tables() if pdfplumber finds none.
    page_idx is 0-indexed.
    """
    cleaned_tables: list[list[list[str]]] = []
    try:
        with pdfplumber.open(io.BytesIO(pdf_bytes)) as pdf:
            if page_idx >= len(pdf.pages):
                return []
            page = pdf.pages[page_idx]
            tables = page.extract_tables() or []
            for table in tables:
                cleaned_table = []
                for row in table:
                    cleaned_row = [(cell.strip() if cell else "") for cell in row]
                    if any(c for c in cleaned_row):
                        cleaned_table.append(cleaned_row)
                if cleaned_table:
                    cleaned_tables.append(cleaned_table)
    except Exception as e:
        logger.warning(f"pdfplumber table extraction failed for page {page_idx + 1}: {e}")

    if not cleaned_tables:
        # Fallback to PyMuPDF find_tables
        doc = fitz.open(stream=pdf_bytes, filetype="pdf")
        try:
            if page_idx < len(doc):
                tf = doc[page_idx].find_tables()
                for tbl in tf.tables:
                    rows = tbl.extract() or []
                    cleaned_table = [
                        [(c.strip() if c else "") for c in row]
                        for row in rows
                        if any(c and c.strip() for c in row)
                    ]
                    if cleaned_table:
                        cleaned_tables.append(cleaned_table)
        except Exception as e:
            logger.warning(f"PyMuPDF table extraction failed for page {page_idx + 1}: {e}")
        finally:
            doc.close()

    return cleaned_tables


def _extract_text_lines(pdf_bytes: bytes, page_idx: int) -> list[str]:
    """Extract non-empty text lines from a PDF page (0-indexed)."""
    doc = fitz.open(stream=pdf_bytes, filetype="pdf")
    try:
        page = doc[page_idx]
        text = page.get_text("text")
        return [line.strip() for line in text.split("\n") if line.strip()]
    finally:
        doc.close()


def _style_header_row(ws, row_num: int, max_col: int):
    """Apply header styling to a table's header row."""
    header_fill = PatternFill(start_color="2B579A", end_color="2B579A", fill_type="solid")
    header_font = Font(name="Calibri", size=11, bold=True, color="FFFFFF")

    for col in range(1, max_col + 1):
        cell = ws.cell(row=row_num, column=col)
        cell.fill = header_fill
        cell.font = header_font
        cell.alignment = Alignment(horizontal="center", vertical="center", wrap_text=True)
        cell.border = _THIN_BORDER


def _auto_fit_columns(ws):
    """Auto-fit column widths based on cell content."""
    for col in ws.columns:
        max_length = 0
        col_letter = get_column_letter(col[0].column)
        for cell in col:
            if cell.value is not None:
                # Handle multi-line values
                lines = str(cell.value).split("\n")
                max_length = max(max_length, *(len(l) for l in lines))
        ws.column_dimensions[col_letter].width = min(max(max_length + 3, 10), 50)


def _parse_cell_value(raw: str):
    """
    Parse a string cell into int, float, date, or keep as string.
    Correctly handles both English (1,234.56 / 12.34) and Indonesian/EU (1.234,56 / 12,34) formats.
    Returns (parsed_value, number_format_or_None).
    """
    if not raw:
        return "", None
    s = raw.strip()
    if not s:
        return "", None

    # Percentage
    if s.endswith("%"):
        inner = s[:-1].strip()
        num, _ = _parse_cell_value(inner)
        if isinstance(num, (int, float)):
            return num / 100.0, "0.00%"

    # Dates: YYYY-MM-DD or DD/MM/YYYY or DD-MM-YYYY
    for fmt in ("%Y-%m-%d", "%d/%m/%Y", "%d-%m-%Y"):
        if re.fullmatch(r"\d{2,4}[-/]\d{2}[-/]\d{2,4}", s):
            try:
                dt = datetime.strptime(s, fmt).date()
                return dt, "yyyy-mm-dd"
            except ValueError:
                pass

    # Plain integer (with optional leading minus)
    if re.fullmatch(r"-?\d+", s):
        # Preserve leading zeros (e.g. ZIP codes, IDs) as strings
        if len(s) > 1 and s.startswith("0") and not s.startswith("0."):
            return s, None
        return int(s), None

    # Standard US/EN decimal: e.g. 12.34 or -1,234.56
    if re.fullmatch(r"-?\d{1,3}(,\d{3})+(\.\d+)?", s):
        cleaned = s.replace(",", "")
        return (float(cleaned) if "." in cleaned else int(cleaned)), "#,##0.00" if "." in cleaned else "#,##0"

    if re.fullmatch(r"-?\d+\.\d+", s):
        return float(s), None

    # Indonesian / EU format: e.g. 1.234,56 or 1.234.567 or 12,34
    if re.fullmatch(r"-?\d{1,3}(\.\d{3})+(,\d+)?", s):
        cleaned = s.replace(".", "").replace(",", ".")
        return (float(cleaned) if "." in cleaned else int(cleaned)), "#,##0.00" if "." in cleaned else "#,##0"

    if re.fullmatch(r"-?\d+,\d{1,2}", s):
        return float(s.replace(",", ".")), None

    return s, None


def _write_table_to_sheet(ws, table: list[list[str]], start_row: int) -> int:
    """Write a 2D table to worksheet starting at `start_row`. Returns next available row."""
    if not table:
        return start_row

    max_cols = max(len(r) for r in table)
    for r_offset, row in enumerate(table):
        excel_row = start_row + r_offset
        for c_idx in range(max_cols):
            raw_val = row[c_idx] if c_idx < len(row) else ""
            val, num_fmt = _parse_cell_value(raw_val)
            cell = ws.cell(row=excel_row, column=c_idx + 1, value=val)
            cell.border = _THIN_BORDER
            cell.font = Font(name="Calibri", size=11)
            cell.alignment = Alignment(vertical="center", wrap_text=True)
            if num_fmt:
                cell.number_format = num_fmt

    _style_header_row(ws, start_row, max_cols)
    return start_row + len(table)


def _safe_sheet_title(title: str, existing: set[str]) -> str:
    """Ensure worksheet title complies with Excel's 31-char limit and uniqueness."""
    clean = re.sub(r"[\[\]:*?/\\]", "_", title)[:31]
    candidate = clean
    idx = 2
    while candidate in existing:
        suffix = f" ({idx})"
        candidate = f"{clean[:31 - len(suffix)]}{suffix}"
        idx += 1
    existing.add(candidate)
    return candidate


def pdf_to_excel(
    pdf_bytes: bytes,
    mode: str = "automatic",
    pages: list[int] = None,
) -> bytes:
    """
    Convert PDF to Excel (.xlsx).

    Args:
        pdf_bytes: PDF file content
        mode: "automatic", "detect_tables", "one_page_one_sheet", "all_pages_one_sheet"
        pages: optional list of page numbers (1-indexed). None = all pages
    """
    doc = fitz.open(stream=pdf_bytes, filetype="pdf")
    total = len(doc)
    doc.close()

    target_pages = pages if pages else list(range(1, total + 1))
    target_pages = [p for p in target_pages if 1 <= p <= total]
    if not target_pages:
        raise ValueError("No valid pages selected for Excel conversion.")

    # Cache extracted tables per page so automatic mode doesn't parse twice
    tables_by_page: dict[int, list[list[list[str]]]] = {
        p: _extract_tables_from_page(pdf_bytes, p - 1) for p in target_pages
    }

    wb = Workbook()
    wb.remove(wb.active)
    used_titles: set[str] = set()

    effective_mode = mode
    if mode == "automatic":
        has_any_table = any(tables_by_page[p] for p in target_pages)
        effective_mode = "detect_tables" if has_any_table else "one_page_one_sheet"

    if effective_mode == "detect_tables":
        table_num = 0
        for p in target_pages:
            for table in tables_by_page[p]:
                table_num += 1
                title = _safe_sheet_title(f"P{p}_Table_{table_num}", used_titles)
                ws = wb.create_sheet(title=title)
                _write_table_to_sheet(ws, table, 1)
                _auto_fit_columns(ws)

        if table_num == 0:
            ws = wb.create_sheet(title=_safe_sheet_title("Info", used_titles))
            ws.cell(row=1, column=1, value="No tables detected in the PDF")
            ws.cell(row=2, column=1, value="Try 'One Page = One Sheet' mode instead")

    elif effective_mode == "one_page_one_sheet":
        for p in target_pages:
            ws = wb.create_sheet(title=_safe_sheet_title(f"Page {p}", used_titles))
            row_offset = 1
            tables = tables_by_page[p]
            if tables:
                for table in tables:
                    row_offset = _write_table_to_sheet(ws, table, row_offset) + 2
            else:
                lines = _extract_text_lines(pdf_bytes, p - 1)
                for i, line in enumerate(lines, 1):
                    val, num_fmt = _parse_cell_value(line)
                    cell = ws.cell(row=i, column=1, value=val)
                    cell.font = Font(name="Calibri", size=11)
                    if num_fmt:
                        cell.number_format = num_fmt
            _auto_fit_columns(ws)

    elif effective_mode == "all_pages_one_sheet":
        ws = wb.create_sheet(title=_safe_sheet_title("All Pages", used_titles))
        row_offset = 1
        for p in target_pages:
            hdr = ws.cell(row=row_offset, column=1, value=f"--- Page {p} ---")
            hdr.font = Font(name="Calibri", size=12, bold=True, color="2B579A")
            row_offset += 1

            tables = tables_by_page[p]
            if tables:
                for table in tables:
                    row_offset = _write_table_to_sheet(ws, table, row_offset) + 1
            else:
                lines = _extract_text_lines(pdf_bytes, p - 1)
                for line in lines:
                    val, num_fmt = _parse_cell_value(line)
                    cell = ws.cell(row=row_offset, column=1, value=val)
                    cell.font = Font(name="Calibri", size=11)
                    if num_fmt:
                        cell.number_format = num_fmt
                    row_offset += 1
            row_offset += 1
        _auto_fit_columns(ws)

    if len(wb.sheetnames) == 0:
        ws = wb.create_sheet(title="Sheet1")
        ws.cell(row=1, column=1, value="No content extracted from PDF")

    output = io.BytesIO()
    wb.save(output)
    result = output.getvalue()
    logger.info(f"PDF → Excel: {len(target_pages)} pages, mode={effective_mode}, {len(result)} bytes")
    return result
