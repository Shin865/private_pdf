/**
 * API Service for PDF Tool.
 * Handles all HTTP communication with the FastAPI backend.
 */
import type {
  PdfInfo,
  PdfAnalysis,
  ThumbnailsResponse,
  FileResult,
  SplitResult,
  CompressResult,
  ConvertResult,
  OfficeConvertResult,
  OfficeToPdfResult,
  OcrPdfResult,
  OcrImageResult,
  OcrStatus,
} from '../types';

const API_BASE = '/api';

/* ===== Helper Functions ===== */

async function handleResponse<T>(response: Response): Promise<T> {
  if (!response.ok) {
    const error = await response.json().catch(() => ({ detail: 'Unknown error' }));
    throw new Error(error.detail || `HTTP ${response.status}`);
  }
  return response.json();
}


/* ===== PDF Operations ===== */

export async function getPdfInfo(file: File): Promise<PdfInfo> {
  const form = new FormData();
  form.append('file', file);
  const res = await fetch(`${API_BASE}/pdf/info`, { method: 'POST', body: form });
  return handleResponse<PdfInfo>(res);
}

export async function getThumbnails(file: File, width = 200): Promise<ThumbnailsResponse> {
  const form = new FormData();
  form.append('file', file);
  form.append('width', String(width));
  const res = await fetch(`${API_BASE}/pdf/thumbnails`, { method: 'POST', body: form });
  return handleResponse<ThumbnailsResponse>(res);
}

export async function mergePdfs(files: File[]): Promise<FileResult> {
  const form = new FormData();
  files.forEach((f) => form.append('files', f));
  const res = await fetch(`${API_BASE}/pdf/merge`, { method: 'POST', body: form });
  return handleResponse<FileResult>(res);
}

export async function splitPdf(file: File, ranges: [number, number][]): Promise<SplitResult> {
  const form = new FormData();
  form.append('file', file);
  form.append('ranges', JSON.stringify(ranges));
  const res = await fetch(`${API_BASE}/pdf/split`, { method: 'POST', body: form });
  return handleResponse<SplitResult>(res);
}

export async function extractPages(file: File, pages: number[]): Promise<FileResult> {
  const form = new FormData();
  form.append('file', file);
  form.append('pages', JSON.stringify(pages));
  const res = await fetch(`${API_BASE}/pdf/extract`, { method: 'POST', body: form });
  return handleResponse<FileResult>(res);
}

export async function deletePages(file: File, pages: number[]): Promise<FileResult> {
  const form = new FormData();
  form.append('file', file);
  form.append('pages', JSON.stringify(pages));
  const res = await fetch(`${API_BASE}/pdf/delete-pages`, { method: 'POST', body: form });
  return handleResponse<FileResult>(res);
}

export async function reorderPages(file: File, order: number[]): Promise<FileResult> {
  const form = new FormData();
  form.append('file', file);
  form.append('order', JSON.stringify(order));
  const res = await fetch(`${API_BASE}/pdf/reorder`, { method: 'POST', body: form });
  return handleResponse<FileResult>(res);
}

export async function rotatePages(file: File, pages: number[] | 'all', angle: number): Promise<FileResult> {
  const form = new FormData();
  form.append('file', file);
  form.append('pages', typeof pages === 'string' ? pages : JSON.stringify(pages));
  form.append('angle', String(angle));
  const res = await fetch(`${API_BASE}/pdf/rotate`, { method: 'POST', body: form });
  return handleResponse<FileResult>(res);
}

export async function compressPdf(file: File, quality: string): Promise<CompressResult> {
  const form = new FormData();
  form.append('file', file);
  form.append('quality', quality);
  const res = await fetch(`${API_BASE}/pdf/compress`, { method: 'POST', body: form });
  return handleResponse<CompressResult>(res);
}

export async function addWatermark(
  file: File,
  text: string,
  options: { opacity?: number; fontSize?: number; rotation?: number; position?: string; pages?: number[] } = {}
): Promise<FileResult> {
  const form = new FormData();
  form.append('file', file);
  form.append('text', text);
  if (options.opacity !== undefined) form.append('opacity', String(options.opacity));
  if (options.fontSize !== undefined) form.append('font_size', String(options.fontSize));
  if (options.rotation !== undefined) form.append('rotation', String(options.rotation));
  if (options.position) form.append('position', options.position);
  if (options.pages) form.append('pages', JSON.stringify(options.pages));
  const res = await fetch(`${API_BASE}/pdf/watermark`, { method: 'POST', body: form });
  return handleResponse<FileResult>(res);
}

export async function addPageNumbers(
  file: File,
  options: { position?: string; formatStr?: string; fontSize?: number; startNumber?: number } = {}
): Promise<FileResult> {
  const form = new FormData();
  form.append('file', file);
  if (options.position) form.append('position', options.position);
  if (options.formatStr) form.append('format_str', options.formatStr);
  if (options.fontSize !== undefined) form.append('font_size', String(options.fontSize));
  if (options.startNumber !== undefined) form.append('start_number', String(options.startNumber));
  const res = await fetch(`${API_BASE}/pdf/page-numbers`, { method: 'POST', body: form });
  return handleResponse<FileResult>(res);
}

/* ===== Conversion Operations ===== */

export async function pdfToImage(
  file: File,
  format = 'jpg',
  dpi = 150,
  pages?: number[],
  options: { quality?: number; transparent?: boolean; asZip?: boolean; signal?: AbortSignal } = {}
): Promise<ConvertResult> {
  const form = new FormData();
  form.append('file', file);
  form.append('format', format);
  form.append('dpi', String(dpi));
  if (pages) form.append('pages', JSON.stringify(pages));
  if (options.quality !== undefined) form.append('quality', String(options.quality));
  if (options.transparent !== undefined) form.append('transparent', String(options.transparent));
  if (options.asZip !== undefined) form.append('as_zip', String(options.asZip));
  const res = await fetch(`${API_BASE}/convert/pdf-to-image`, {
    method: 'POST',
    body: form,
    signal: options.signal,
  });
  return handleResponse<ConvertResult>(res);
}

export async function imageToPdf(
  files: File[],
  options: {
    pageSize?: string;
    orientation?: string;
    marginPt?: number;
    imageFit?: string;
    rotations?: number[];
    signal?: AbortSignal;
  } = {}
): Promise<FileResult> {
  const form = new FormData();
  files.forEach((f) => form.append('files', f));
  if (options.pageSize) form.append('page_size', options.pageSize);
  if (options.orientation) form.append('orientation', options.orientation);
  if (options.marginPt !== undefined) form.append('margin_pt', String(options.marginPt));
  if (options.imageFit) form.append('image_fit', options.imageFit);
  if (options.rotations) form.append('rotations', JSON.stringify(options.rotations));
  const res = await fetch(`${API_BASE}/convert/image-to-pdf`, {
    method: 'POST',
    body: form,
    signal: options.signal,
  });
  return handleResponse<FileResult>(res);
}

/* ===== PDF → Office & Analysis Conversions ===== */

export async function analyzePdf(file: File, signal?: AbortSignal): Promise<PdfAnalysis> {
  const form = new FormData();
  form.append('file', file);
  const res = await fetch(`${API_BASE}/convert/analyze`, { method: 'POST', body: form, signal });
  return handleResponse<PdfAnalysis>(res);
}

export async function pdfToWord(
  file: File,
  options: {
    mode?: string;
    extractImages?: boolean;
    detectTables?: boolean;
    ocrLanguages?: string;
    signal?: AbortSignal;
  } = {}
): Promise<OfficeConvertResult> {
  const form = new FormData();
  form.append('file', file);
  form.append('mode', options.mode || 'auto');
  form.append('extract_images', String(options.extractImages ?? true));
  form.append('detect_tables', String(options.detectTables ?? true));
  if (options.ocrLanguages) form.append('ocr_languages', options.ocrLanguages);
  const res = await fetch(`${API_BASE}/convert/pdf-to-word`, {
    method: 'POST',
    body: form,
    signal: options.signal,
  });
  return handleResponse<OfficeConvertResult>(res);
}

export async function officeToPdf(file: File, signal?: AbortSignal): Promise<OfficeToPdfResult> {
  const form = new FormData();
  form.append('file', file);
  const res = await fetch(`${API_BASE}/convert/office-to-pdf`, { method: 'POST', body: form, signal });
  return handleResponse<OfficeToPdfResult>(res);
}

export async function protectPdf(
  file: File,
  password: string,
  options: { allowPrint?: boolean; allowCopy?: boolean; allowModify?: boolean } = {}
): Promise<FileResult> {
  const form = new FormData();
  form.append('file', file);
  form.append('password', password);
  form.append('allow_print', String(options.allowPrint ?? true));
  form.append('allow_copy', String(options.allowCopy ?? false));
  form.append('allow_modify', String(options.allowModify ?? false));
  const res = await fetch(`${API_BASE}/pdf/protect`, { method: 'POST', body: form });
  return handleResponse<FileResult>(res);
}

export async function unlockPdf(file: File, password: string): Promise<FileResult> {
  const form = new FormData();
  form.append('file', file);
  form.append('password', password);
  const res = await fetch(`${API_BASE}/pdf/unlock`, { method: 'POST', body: form });
  return handleResponse<FileResult>(res);
}

export async function removePdfMetadata(file: File): Promise<FileResult> {
  const form = new FormData();
  form.append('file', file);
  const res = await fetch(`${API_BASE}/pdf/remove-metadata`, { method: 'POST', body: form });
  return handleResponse<FileResult>(res);
}

export async function pdfToExcel(
  file: File,
  options: { mode?: string; pages?: number[] } = {}
): Promise<OfficeConvertResult> {
  const form = new FormData();
  form.append('file', file);
  form.append('mode', options.mode || 'automatic');
  if (options.pages) form.append('pages', JSON.stringify(options.pages));
  const res = await fetch(`${API_BASE}/convert/pdf-to-excel`, { method: 'POST', body: form });
  return handleResponse<OfficeConvertResult>(res);
}

export async function pdfToPowerpoint(
  file: File,
  options: { mode?: string; pages?: number[]; resolution?: string } = {}
): Promise<OfficeConvertResult> {
  const form = new FormData();
  form.append('file', file);
  form.append('mode', options.mode || 'exact');
  if (options.pages) form.append('pages', JSON.stringify(options.pages));
  form.append('resolution', options.resolution || 'standard');
  const res = await fetch(`${API_BASE}/convert/pdf-to-powerpoint`, { method: 'POST', body: form });
  return handleResponse<OfficeConvertResult>(res);
}

export async function pdfToText(
  file: File,
  options: { pages?: number[]; useOcr?: boolean } = {}
): Promise<OfficeConvertResult> {
  const form = new FormData();
  form.append('file', file);
  if (options.pages) form.append('pages', JSON.stringify(options.pages));
  form.append('use_ocr', String(options.useOcr ?? false));
  const res = await fetch(`${API_BASE}/convert/pdf-to-text`, { method: 'POST', body: form });
  return handleResponse<OfficeConvertResult>(res);
}

/* ===== OCR Operations ===== */

export async function ocrPdf(file: File, languages?: string): Promise<OcrPdfResult> {
  const form = new FormData();
  form.append('file', file);
  if (languages) form.append('languages', languages);
  const res = await fetch(`${API_BASE}/ocr/pdf`, { method: 'POST', body: form });
  return handleResponse<OcrPdfResult>(res);
}

export async function ocrImage(file: File, languages?: string): Promise<OcrImageResult> {
  const form = new FormData();
  form.append('file', file);
  if (languages) form.append('languages', languages);
  const res = await fetch(`${API_BASE}/ocr/image`, { method: 'POST', body: form });
  return handleResponse<OcrImageResult>(res);
}

export async function getOcrStatus(): Promise<OcrStatus> {
  const res = await fetch(`${API_BASE}/ocr/status`);
  return handleResponse<OcrStatus>(res);
}

/* ===== File Operations ===== */

export function getDownloadUrl(fileId: string): string {
  return `${API_BASE}/files/download/${fileId}`;
}

export async function getPreviewThumbnails(
  fileId: string,
  width = 200,
  maxPages = 6
): Promise<ThumbnailsResponse> {
  const res = await fetch(
    `${API_BASE}/files/preview/${fileId}?width=${width}&max_pages=${maxPages}`
  );
  return handleResponse<ThumbnailsResponse>(res);
}

export async function downloadFile(fileId: string, filename: string): Promise<void> {
  const url = getDownloadUrl(fileId);
  const res = await fetch(url);
  if (!res.ok) throw new Error('Download failed');
  const blob = await res.blob();
  const a = document.createElement('a');
  a.href = URL.createObjectURL(blob);
  a.download = filename;
  document.body.appendChild(a);
  a.click();
  document.body.removeChild(a);
  URL.revokeObjectURL(a.href);
}

/* ===== Utility ===== */

export function formatFileSize(bytes: number): string {
  if (bytes === 0) return '0 B';
  const k = 1024;
  const sizes = ['B', 'KB', 'MB', 'GB'];
  const i = Math.floor(Math.log(bytes) / Math.log(k));
  return `${parseFloat((bytes / Math.pow(k, i)).toFixed(1))} ${sizes[i]}`;
}
