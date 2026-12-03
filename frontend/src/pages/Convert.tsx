import { useRef, useState } from 'react';
import FileUpload from '../components/FileUpload';
import ProgressBar from '../components/ProgressBar';
import { pdfToImage, imageToPdf, officeToPdf, downloadFile, formatFileSize } from '../services/api';
import { addHistoryItem } from '../services/history';
import { ID_TEXT } from '../i18n/id';
import type { FileResult, ConvertResult, OfficeToPdfResult } from '../types';

type ConvertMode = 'pdf-to-image' | 'image-to-pdf' | 'office-to-pdf';

function parsePageRange(input: string): number[] | undefined {
  const trimmed = input.trim();
  if (!trimmed) return undefined;
  const pages = new Set<number>();
  for (const part of trimmed.split(',')) {
    const p = part.trim();
    if (!p) continue;
    if (p.includes('-')) {
      const [aStr, bStr] = p.split('-');
      const a = parseInt(aStr, 10);
      const b = parseInt(bStr, 10);
      if (!isNaN(a) && !isNaN(b) && a <= b) {
        for (let i = a; i <= b; i++) pages.add(i);
      }
    } else {
      const n = parseInt(p, 10);
      if (!isNaN(n)) pages.add(n);
    }
  }
  return pages.size > 0 ? Array.from(pages).sort((x, y) => x - y) : undefined;
}

export default function Convert() {
  const [mode, setMode] = useState<ConvertMode>('pdf-to-image');
  const [files, setFiles] = useState<File[]>([]);
  const [rotations, setRotations] = useState<number[]>([]);

  const [format, setFormat] = useState<'jpg' | 'png' | 'webp'>('jpg');
  const [dpi, setDpi] = useState(150);
  const [quality, setQuality] = useState(85);
  const [transparent, setTransparent] = useState(false);
  const [pageRangeStr, setPageRangeStr] = useState('');
  const [asZip, setAsZip] = useState(true);

  const [pageSize, setPageSize] = useState('a4');
  const [orientation, setOrientation] = useState('auto');
  const [marginPt, setMarginPt] = useState(20);

  const [loading, setLoading] = useState(false);
  const [pdfResult, setPdfResult] = useState<ConvertResult | null>(null);
  const [imgResult, setImgResult] = useState<FileResult | null>(null);
  const [officeResult, setOfficeResult] = useState<OfficeToPdfResult | null>(null);
  const [error, setError] = useState('');
  const abortRef = useRef<AbortController | null>(null);

  const handleFilesSelected = (newFiles: File[]) => {
    setFiles(newFiles);
    setRotations(newFiles.map(() => 0));
    setPdfResult(null);
    setImgResult(null);
    setOfficeResult(null);
    setError('');
  };

  const handleCancel = () => {
    abortRef.current?.abort();
    abortRef.current = null;
    setLoading(false);
    setError(ID_TEXT.common.cancelledByUser);
  };

  const handleConvert = async () => {
    if (files.length === 0) return;
    setLoading(true);
    setError('');
    const controller = new AbortController();
    abortRef.current = controller;

    try {
      if (mode === 'pdf-to-image') {
        const pages = parsePageRange(pageRangeStr);
        const res = await pdfToImage(files[0], format, dpi, pages, {
          quality,
          transparent,
          asZip,
          signal: controller.signal,
        });
        setPdfResult(res);
        addHistoryItem({
          operation: 'PDF ke Gambar',
          inputName: files[0].name,
          outputName: res.filename,
          outputSize: res.size,
          fileId: res.file_id,
          status: 'berhasil',
        });
      } else if (mode === 'image-to-pdf') {
        const res = await imageToPdf(files, {
          pageSize,
          orientation,
          marginPt,
          imageFit: pageSize === 'original' ? 'original' : 'fit_to_page',
          rotations,
          signal: controller.signal,
        });
        setImgResult(res);
        addHistoryItem({
          operation: 'Gambar ke PDF',
          inputName: files.map((f) => f.name).join(', '),
          outputName: res.filename,
          outputSize: res.size,
          fileId: res.file_id,
          status: 'berhasil',
        });
      } else {
        const res = await officeToPdf(files[0], controller.signal);
        setOfficeResult(res);
        addHistoryItem({
          operation: 'Office ke PDF',
          inputName: files[0].name,
          outputName: res.filename,
          outputSize: res.size,
          fileId: res.file_id,
          status: 'berhasil',
        });
      }
    } catch (e: any) {
      if (e?.name === 'AbortError') return;
      setError(e.message || 'Konversi gagal dijalankan.');
    } finally {
      abortRef.current = null;
      setLoading(false);
    }
  };

  const handleReset = () => {
    abortRef.current?.abort();
    setFiles([]);
    setRotations([]);
    setPdfResult(null);
    setImgResult(null);
    setOfficeResult(null);
    setError('');
  };

  const removeFile = (index: number) => {
    setFiles((prev) => prev.filter((_, i) => i !== index));
    setRotations((prev) => prev.filter((_, i) => i !== index));
  };

  const moveFile = (index: number, dir: -1 | 1) => {
    const targetIdx = index + dir;
    if (targetIdx < 0 || targetIdx >= files.length) return;
    const nextFiles = [...files];
    const nextRots = [...rotations];
    [nextFiles[index], nextFiles[targetIdx]] = [nextFiles[targetIdx], nextFiles[index]];
    [nextRots[index], nextRots[targetIdx]] = [nextRots[targetIdx], nextRots[index]];
    setFiles(nextFiles);
    setRotations(nextRots);
  };

  const rotateFile = (index: number) => {
    setRotations((prev) => prev.map((r, i) => (i === index ? (r + 90) % 360 : r)));
  };

  const result = pdfResult || imgResult || officeResult;

  return (
    <div className="animate-fade-in">
      <div className="mb-8">
        <div className="flex items-center gap-3 mb-2">
          <div
            className="w-10 h-10 rounded-xl flex items-center justify-center text-xl"
            style={{ background: 'linear-gradient(135deg, rgba(0,212,255,0.15), rgba(0,212,255,0.3))' }}
          >
            🖼️
          </div>
          <div>
            <h1 className="text-2xl font-bold text-white m-0">{ID_TEXT.convert.title}</h1>
            <p className="text-sm text-[var(--color-dark-300)] m-0">{ID_TEXT.convert.subtitle}</p>
          </div>
        </div>
      </div>

      {/* Pilihan Tab */}
      <div className="glass rounded-2xl p-2 mb-6 inline-flex flex-wrap gap-1">
        <button
          onClick={() => { setMode('pdf-to-image'); handleReset(); }}
          className={`px-5 py-2.5 rounded-xl text-sm font-medium transition-all ${
            mode === 'pdf-to-image'
              ? 'bg-[var(--color-accent-cyan)]/20 text-[var(--color-accent-cyan)] border border-[var(--color-accent-cyan)]/20'
              : 'text-[var(--color-dark-300)] hover:text-white border border-transparent'
          }`}
        >
          📄 {ID_TEXT.convert.tabs.pdfToImage}
        </button>
        <button
          onClick={() => { setMode('image-to-pdf'); handleReset(); }}
          className={`px-5 py-2.5 rounded-xl text-sm font-medium transition-all ${
            mode === 'image-to-pdf'
              ? 'bg-[var(--color-accent-violet)]/20 text-[var(--color-accent-violet)] border border-[var(--color-accent-violet)]/20'
              : 'text-[var(--color-dark-300)] hover:text-white border border-transparent'
          }`}
        >
          🖼️ {ID_TEXT.convert.tabs.imageToPdf}
        </button>
        <button
          onClick={() => { setMode('office-to-pdf'); handleReset(); }}
          className={`px-5 py-2.5 rounded-xl text-sm font-medium transition-all ${
            mode === 'office-to-pdf'
              ? 'bg-[var(--color-accent-emerald)]/20 text-[var(--color-accent-emerald)] border border-[var(--color-accent-emerald)]/20'
              : 'text-[var(--color-dark-300)] hover:text-white border border-transparent'
          }`}
        >
          📋 {ID_TEXT.convert.tabs.officeToPdf}
        </button>
      </div>

      {/* Unggah */}
      {files.length === 0 && !result && (
        <FileUpload
          onFilesSelected={handleFilesSelected}
          accept={
            mode === 'pdf-to-image'
              ? '.pdf'
              : mode === 'image-to-pdf'
              ? '.jpg,.jpeg,.png,.bmp,.webp,.tiff'
              : '.docx,.xlsx,.pptx'
          }
          multiple={mode === 'image-to-pdf'}
          maxFiles={30}
          label={
            mode === 'pdf-to-image'
              ? 'Seret dan letakkan berkas PDF di sini'
              : mode === 'image-to-pdf'
              ? 'Seret dan letakkan berkas gambar di sini'
              : 'Seret dan letakkan berkas Office (.docx, .xlsx, .pptx)'
          }
          description={
            mode === 'pdf-to-image'
              ? 'Ubah halaman PDF menjadi gambar PNG, JPG, atau WebP'
              : mode === 'image-to-pdf'
              ? 'Gabungkan dan atur urutan gambar menjadi satu PDF'
              : 'Konversi dokumen Word, Excel, atau PowerPoint ke PDF'
          }
        />
      )}

      {/* Daftar Berkas + Pengaturan */}
      {files.length > 0 && !result && (
        <div className="space-y-6">
          <div className="glass rounded-2xl overflow-hidden">
            <div className="p-4 border-b border-[var(--color-dark-600)] flex items-center justify-between">
              <h3 className="text-sm font-semibold text-white m-0">
                {files.length} berkas dipilih
              </h3>
              <button onClick={handleReset} className="text-xs text-[var(--color-dark-300)] hover:text-white transition-colors">
                {ID_TEXT.common.clear}
              </button>
            </div>
            <div className="divide-y divide-[var(--color-dark-600)]">
              {files.map((file, index) => (
                <div key={`${file.name}-${index}`} className="flex items-center gap-3 p-4">
                  <div className="w-8 h-8 rounded-lg bg-blue-500/10 flex items-center justify-center flex-shrink-0">
                    {mode === 'pdf-to-image' ? '📄' : mode === 'image-to-pdf' ? '🖼️' : '📋'}
                  </div>
                  <div className="flex-1 min-w-0">
                    <p className="text-sm font-medium text-white truncate m-0">{file.name}</p>
                    <p className="text-xs text-[var(--color-dark-400)] m-0">
                      {formatFileSize(file.size)}
                      {mode === 'image-to-pdf' && rotations[index] ? ` • Diputar ${rotations[index]}°` : ''}
                    </p>
                  </div>
                  {mode === 'image-to-pdf' && (
                    <div className="flex items-center gap-1">
                      <button
                        onClick={() => rotateFile(index)}
                        title={ID_TEXT.convert.rotate90}
                        className="px-2 py-1 rounded-lg bg-[var(--color-dark-700)] text-xs text-[var(--color-dark-200)] hover:text-white"
                      >
                        ↻ 90°
                      </button>
                      <button
                        onClick={() => moveFile(index, -1)}
                        disabled={index === 0}
                        className="px-2 py-1 rounded-lg bg-[var(--color-dark-700)] text-xs text-[var(--color-dark-200)] disabled:opacity-30"
                      >
                        ↑
                      </button>
                      <button
                        onClick={() => moveFile(index, 1)}
                        disabled={index === files.length - 1}
                        className="px-2 py-1 rounded-lg bg-[var(--color-dark-700)] text-xs text-[var(--color-dark-200)] disabled:opacity-30"
                      >
                        ↓
                      </button>
                    </div>
                  )}
                  <button
                    onClick={() => removeFile(index)}
                    className="p-1.5 rounded-lg hover:bg-red-500/20 text-[var(--color-dark-400)] hover:text-red-400 transition-colors"
                  >
                    ✕
                  </button>
                </div>
              ))}
            </div>
          </div>

          {mode === 'pdf-to-image' && (
            <div className="glass rounded-2xl p-6 space-y-5">
              <h3 className="text-sm font-semibold text-white m-0">{ID_TEXT.convert.outputSettings}</h3>

              <div>
                <label className="block text-xs text-[var(--color-dark-300)] mb-2">{ID_TEXT.convert.format}</label>
                <div className="flex gap-3">
                  {(['jpg', 'png', 'webp'] as const).map((f) => (
                    <button
                      key={f}
                      onClick={() => setFormat(f)}
                      className={`flex-1 p-3 rounded-xl text-sm font-medium transition-all ${
                        format === f
                          ? 'bg-[var(--color-accent-cyan)]/20 text-[var(--color-accent-cyan)] border border-[var(--color-accent-cyan)]/30'
                          : 'bg-[var(--color-dark-700)] text-[var(--color-dark-300)] border border-transparent'
                      }`}
                    >
                      {f.toUpperCase()}
                    </button>
                  ))}
                </div>
              </div>

              <div>
                <label className="block text-xs text-[var(--color-dark-300)] mb-2">
                  {ID_TEXT.convert.dpi}: {dpi}
                </label>
                <input
                  type="range"
                  min={72}
                  max={600}
                  step={1}
                  value={dpi}
                  onChange={(e) => setDpi(parseInt(e.target.value, 10))}
                  className="w-full accent-[var(--color-accent-cyan)]"
                />
                <div className="flex justify-between text-xs text-[var(--color-dark-400)] mt-1">
                  <span>72 (Draf)</span>
                  <span>150 (Standar)</span>
                  <span>300 (Tinggi)</span>
                  <span>600 (Maksimal)</span>
                </div>
              </div>

              {(format === 'jpg' || format === 'webp') && (
                <div>
                  <label className="block text-xs text-[var(--color-dark-300)] mb-2">
                    {ID_TEXT.convert.quality}: {quality}%
                  </label>
                  <input
                    type="range"
                    min={10}
                    max={100}
                    step={5}
                    value={quality}
                    onChange={(e) => setQuality(parseInt(e.target.value, 10))}
                    className="w-full accent-[var(--color-accent-cyan)]"
                  />
                </div>
              )}

              <div className="grid grid-cols-1 sm:grid-cols-2 gap-4">
                <div>
                  <label className="block text-xs text-[var(--color-dark-300)] mb-1.5">
                    {ID_TEXT.common.pageRange} (opsional)
                  </label>
                  <input
                    type="text"
                    value={pageRangeStr}
                    onChange={(e) => setPageRangeStr(e.target.value)}
                    placeholder={ID_TEXT.convert.pageRangePlaceholder}
                    className="w-full px-3 py-2 rounded-xl bg-[var(--color-dark-700)] border border-[var(--color-dark-600)] text-sm text-white"
                  />
                </div>
                <div className="flex flex-col justify-end gap-2">
                  {(format === 'png' || format === 'webp') && (
                    <label className="flex items-center gap-2 cursor-pointer text-xs text-[var(--color-dark-200)]">
                      <input
                        type="checkbox"
                        checked={transparent}
                        onChange={(e) => setTransparent(e.target.checked)}
                        className="accent-[var(--color-accent-cyan)]"
                      />
                      {ID_TEXT.convert.transparentBg}
                    </label>
                  )}
                  <label className="flex items-center gap-2 cursor-pointer text-xs text-[var(--color-dark-200)]">
                    <input
                      type="checkbox"
                      checked={asZip}
                      onChange={(e) => setAsZip(e.target.checked)}
                      className="accent-[var(--color-accent-cyan)]"
                    />
                    {ID_TEXT.convert.bundleZip}
                  </label>
                </div>
              </div>
            </div>
          )}

          {mode === 'image-to-pdf' && (
            <div className="glass rounded-2xl p-6 space-y-4">
              <h3 className="text-sm font-semibold text-white m-0">{ID_TEXT.convert.pageLayoutSettings}</h3>
              <div className="grid grid-cols-1 sm:grid-cols-3 gap-4">
                <div>
                  <label className="block text-xs text-[var(--color-dark-300)] mb-1.5">{ID_TEXT.convert.pageSize}</label>
                  <select
                    value={pageSize}
                    onChange={(e) => setPageSize(e.target.value)}
                    className="w-full px-3 py-2 rounded-xl bg-[var(--color-dark-700)] border border-[var(--color-dark-600)] text-sm text-white"
                  >
                    <option value="a4">A4</option>
                    <option value="letter">US Letter</option>
                    <option value="legal">US Legal</option>
                    <option value="a3">A3</option>
                    <option value="original">Ukuran Asli Gambar</option>
                  </select>
                </div>
                <div>
                  <label className="block text-xs text-[var(--color-dark-300)] mb-1.5">{ID_TEXT.convert.orientation}</label>
                  <select
                    value={orientation}
                    onChange={(e) => setOrientation(e.target.value)}
                    className="w-full px-3 py-2 rounded-xl bg-[var(--color-dark-700)] border border-[var(--color-dark-600)] text-sm text-white"
                  >
                    <option value="auto">Otomatis (Ikuti Gambar)</option>
                    <option value="portrait">Potret (Portrait)</option>
                    <option value="landscape">Lanskap (Landscape)</option>
                  </select>
                </div>
                <div>
                  <label className="block text-xs text-[var(--color-dark-300)] mb-1.5">{ID_TEXT.convert.margin}</label>
                  <select
                    value={marginPt}
                    onChange={(e) => setMarginPt(Number(e.target.value))}
                    className="w-full px-3 py-2 rounded-xl bg-[var(--color-dark-700)] border border-[var(--color-dark-600)] text-sm text-white"
                  >
                    <option value={0}>Tanpa Margin (0 pt)</option>
                    <option value={20}>Kecil (20 pt)</option>
                    <option value={40}>Sedang (40 pt)</option>
                    <option value={72}>Lebar (72 pt)</option>
                  </select>
                </div>
              </div>
            </div>
          )}

          {/* Tombol Konversi */}
          <div className="glass rounded-2xl p-6">
            {error && (
              <div className="mb-3 p-4 rounded-xl bg-red-500/10 border border-red-500/20 text-sm text-red-300">
                <div className="font-semibold text-red-400 mb-1">{ID_TEXT.common.failed}</div>
                <div>{error}</div>
                <div className="text-xs text-[var(--color-dark-300)] mt-1">{ID_TEXT.common.sourceSafeNote}</div>
              </div>
            )}
            {loading && <ProgressBar progress={55} label={ID_TEXT.common.processing} />}
            <div className="flex gap-3 mt-2">
              <button onClick={handleConvert} disabled={loading} className="btn-primary flex-1">
                {loading
                  ? ID_TEXT.common.processing
                  : mode === 'pdf-to-image'
                  ? ID_TEXT.convert.convertToImg(format)
                  : ID_TEXT.convert.convertToPdf}
              </button>
              {loading && (
                <button onClick={handleCancel} className="btn-secondary">
                  {ID_TEXT.common.cancel}
                </button>
              )}
            </div>
          </div>
        </div>
      )}

      {/* Hasil */}
      {result && (
        <div className="mt-6 glass rounded-2xl p-8 text-center animate-slide-up">
          <div className="w-16 h-16 mx-auto rounded-2xl bg-[var(--color-accent-emerald)]/20 flex items-center justify-center mb-4">
            <svg className="w-8 h-8 text-[var(--color-accent-emerald)]" fill="none" viewBox="0 0 24 24" stroke="currentColor" strokeWidth={2}>
              <path strokeLinecap="round" strokeLinejoin="round" d="M5 13l4 4L19 7" />
            </svg>
          </div>
          <h3 className="text-lg font-semibold text-white mb-1">Konversi Selesai!</h3>
          <p className="text-sm text-[var(--color-dark-300)] mb-4">
            {formatFileSize(result.size)}
            {pdfResult?.image_count && ` • ${pdfResult.image_count} gambar`}
            {officeResult?.engine && ` • Mesin: ${officeResult.engine === 'libreoffice' ? 'LibreOffice' : 'Perender Bawaan'}`}
          </p>
          {pdfResult?.type === 'multiple' && pdfResult.files ? (
            <div className="flex flex-wrap gap-2 justify-center mb-4">
              {pdfResult.files.map((f) => (
                <button
                  key={f.file_id}
                  onClick={() => downloadFile(f.file_id, f.filename)}
                  className="btn-secondary text-xs"
                >
                  ⬇ {f.filename}
                </button>
              ))}
            </div>
          ) : (
            <div className="flex gap-3 justify-center">
              <button
                onClick={() => downloadFile(result.file_id, result.filename)}
                className="btn-primary"
              >
                ⬇ {ID_TEXT.common.download} {result.filename}
              </button>
              <button onClick={handleReset} className="btn-secondary">
                {ID_TEXT.common.processAgain}
              </button>
            </div>
          )}
          {pdfResult?.type === 'multiple' && (
            <button onClick={handleReset} className="btn-secondary mt-2">
              {ID_TEXT.common.processAgain}
            </button>
          )}
        </div>
      )}
    </div>
  );
}
