import { useRef, useState } from 'react';
import FileUpload from '../components/FileUpload';
import ProgressBar from '../components/ProgressBar';
import {
  pdfToWord,
  pdfToExcel,
  pdfToPowerpoint,
  pdfToText,
  getPdfInfo,
  analyzePdf,
  downloadFile,
  formatFileSize,
} from '../services/api';
import { addHistoryItem } from '../services/history';
import { ID_TEXT } from '../i18n/id';
import type {
  OfficeTarget,
  WordMode,
  ExcelMode,
  PptMode,
  PptResolution,
  OfficeConvertResult,
  PdfInfo,
  PdfAnalysis,
} from '../types';

const targetFormats: { id: OfficeTarget; label: string; ext: string; icon: string; color: string }[] = [
  { id: 'word', label: 'Word', ext: '.docx', icon: '📝', color: 'var(--color-accent-cyan)' },
  { id: 'excel', label: 'Excel', ext: '.xlsx', icon: '📊', color: 'var(--color-accent-emerald)' },
  { id: 'powerpoint', label: 'PowerPoint', ext: '.pptx', icon: '📽️', color: 'var(--color-accent-amber)' },
  { id: 'text', label: 'Teks', ext: '.txt', icon: '📄', color: 'var(--color-accent-violet)' },
];

export default function PdfToOffice() {
  const [file, setFile] = useState<File | null>(null);
  const [pdfInfo, setPdfInfo] = useState<PdfInfo | null>(null);
  const [analysis, setAnalysis] = useState<PdfAnalysis | null>(null);
  const [target, setTarget] = useState<OfficeTarget>('word');

  // Pilihan Word — default mode Seimbang ('balanced')
  const [wordMode, setWordMode] = useState<WordMode>('balanced');
  const [extractImages, setExtractImages] = useState(true);
  const [detectTables, setDetectTables] = useState(true);
  const [ocrLanguages, setOcrLanguages] = useState('eng+ind');

  // Pilihan Excel
  const [excelMode, setExcelMode] = useState<ExcelMode>('automatic');

  // Pilihan PowerPoint
  const [pptMode, setPptMode] = useState<PptMode>('exact');
  const [pptResolution, setPptResolution] = useState<PptResolution>('standard');

  // Pilihan Teks
  const [useOcr, setUseOcr] = useState(false);

  // Status
  const [loading, setLoading] = useState(false);
  const [loadingInfo, setLoadingInfo] = useState(false);
  const [result, setResult] = useState<OfficeConvertResult | null>(null);
  const [error, setError] = useState('');
  const abortRef = useRef<AbortController | null>(null);

  const handleFileSelected = async (files: File[]) => {
    const f = files[0];
    setFile(f);
    setResult(null);
    setError('');
    setAnalysis(null);
    setLoadingInfo(true);
    try {
      const [info, docAnalysis] = await Promise.all([
        getPdfInfo(f).catch(() => null),
        analyzePdf(f).catch(() => null),
      ]);
      setPdfInfo(info);
      setAnalysis(docAnalysis);
      if (docAnalysis?.pdf_type === 'scanned') {
        setWordMode('ocr');
      }
    } finally {
      setLoadingInfo(false);
    }
  };

  const handleCancel = () => {
    abortRef.current?.abort();
    abortRef.current = null;
    setLoading(false);
    setError(ID_TEXT.common.cancelledByUser);
  };

  const handleConvert = async () => {
    if (!file) return;
    setLoading(true);
    setError('');
    setResult(null);
    const controller = new AbortController();
    abortRef.current = controller;

    try {
      let res: OfficeConvertResult;
      switch (target) {
        case 'word':
          res = await pdfToWord(file, {
            mode: wordMode,
            extractImages,
            detectTables,
            ocrLanguages,
            signal: controller.signal,
          });
          break;
        case 'excel':
          res = await pdfToExcel(file, { mode: excelMode });
          break;
        case 'powerpoint':
          res = await pdfToPowerpoint(file, {
            mode: pptMode,
            resolution: pptResolution,
          });
          break;
        case 'text':
          res = await pdfToText(file, { useOcr });
          break;
        default:
          throw new Error('Target konversi tidak valid');
      }
      setResult(res);
      addHistoryItem({
        operation: `PDF ke ${currentTarget.label}`,
        inputName: file.name,
        outputName: res.filename,
        outputSize: res.size,
        fileId: res.file_id,
        status: 'berhasil',
      });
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
    setFile(null);
    setPdfInfo(null);
    setAnalysis(null);
    setResult(null);
    setError('');
  };

  const currentTarget = targetFormats.find((t) => t.id === target)!;

  const translatePdfType = (t: string) =>
    t === 'text' ? 'Berbasis Teks' : t === 'scanned' ? 'Hasil Scan' : t === 'mixed' ? 'Campuran' : 'Terenkripsi';

  const translateOrientation = (o: string) =>
    o === 'portrait' ? 'Potret' : o === 'landscape' ? 'Lanskap' : o === 'mixed' ? 'Campuran' : 'Tidak Diketahui';

  return (
    <div className="animate-fade-in">
      {/* Header */}
      <div className="mb-8">
        <div className="flex items-center gap-3 mb-2">
          <div
            className="w-10 h-10 rounded-xl flex items-center justify-center text-xl"
            style={{
              background: 'linear-gradient(135deg, rgba(124,58,237,0.15), rgba(0,212,255,0.3))',
            }}
          >
            📋
          </div>
          <div>
            <h1 className="text-2xl font-bold text-white m-0">{ID_TEXT.pdfToOffice.title}</h1>
            <p className="text-sm text-[var(--color-dark-300)] m-0">{ID_TEXT.pdfToOffice.subtitle}</p>
          </div>
        </div>
      </div>

      {/* Unggah */}
      {!file && !result && (
        <FileUpload
          onFilesSelected={handleFileSelected}
          accept=".pdf"
          multiple={false}
          label={ID_TEXT.pdfToOffice.dropLabel}
          description={ID_TEXT.pdfToOffice.dropDesc}
        />
      )}

      {/* Info Berkas + Analisis + Pengaturan */}
      {file && !result && (
        <div className="space-y-6">
          <div className="glass rounded-2xl overflow-hidden">
            <div className="p-4 border-b border-[var(--color-dark-600)] flex items-center justify-between">
              <div className="flex items-center gap-3">
                <div className="w-10 h-10 rounded-xl bg-blue-500/10 flex items-center justify-center">
                  📄
                </div>
                <div>
                  <p className="text-sm font-medium text-white m-0">{file.name}</p>
                  <p className="text-xs text-[var(--color-dark-400)] m-0">
                    {formatFileSize(file.size)}
                    {pdfInfo && ` • ${pdfInfo.page_count} ${ID_TEXT.common.pages}`}
                    {loadingInfo && ` • ${ID_TEXT.common.loading}`}
                  </p>
                </div>
              </div>
              <button
                onClick={handleReset}
                className="text-xs text-[var(--color-dark-300)] hover:text-white transition-colors"
              >
                {ID_TEXT.common.changeFile}
              </button>
            </div>
          </div>

          {/* Pratinjau Analisis Dokumen */}
          {analysis && (
            <div className="glass rounded-2xl p-5 border border-[var(--color-dark-600)]">
              <div className="flex items-center justify-between mb-3">
                <h3 className="text-sm font-semibold text-white m-0">{ID_TEXT.pdfToOffice.analysisTitle}</h3>
                <span className="text-xs px-2.5 py-1 rounded-full bg-[var(--color-accent-cyan)]/15 text-[var(--color-accent-cyan)]">
                  {ID_TEXT.pdfToOffice.recommended}:{' '}
                  {analysis.recommended_mode === 'ocr'
                    ? 'Mode OCR'
                    : analysis.recommended_mode === 'editable'
                    ? 'Kemudahan Edit'
                    : 'Tata Letak Seimbang'}
                </span>
              </div>
              <div className="grid grid-cols-2 sm:grid-cols-4 gap-3 text-xs mb-3">
                <div className="p-2.5 rounded-xl bg-[var(--color-dark-700)]">
                  <div className="text-[var(--color-dark-400)]">{ID_TEXT.pdfToOffice.docType}</div>
                  <div className="text-white font-medium mt-0.5">{translatePdfType(analysis.pdf_type)}</div>
                </div>
                <div className="p-2.5 rounded-xl bg-[var(--color-dark-700)]">
                  <div className="text-[var(--color-dark-400)]">{ID_TEXT.pdfToOffice.orientation}</div>
                  <div className="text-white font-medium mt-0.5">{translateOrientation(analysis.orientation)}</div>
                </div>
                <div className="p-2.5 rounded-xl bg-[var(--color-dark-700)]">
                  <div className="text-[var(--color-dark-400)]">{ID_TEXT.pdfToOffice.tablesAndImages}</div>
                  <div className="text-white font-medium mt-0.5">
                    {analysis.has_tables ? ID_TEXT.pdfToOffice.tablesFound : ID_TEXT.pdfToOffice.noTables} • {analysis.image_count} gambar
                  </div>
                </div>
                <div className="p-2.5 rounded-xl bg-[var(--color-dark-700)]">
                  <div className="text-[var(--color-dark-400)]">{ID_TEXT.pdfToOffice.layout}</div>
                  <div className="text-white font-medium mt-0.5">
                    {analysis.is_multi_column ? ID_TEXT.pdfToOffice.multiColumn : ID_TEXT.pdfToOffice.singleColumn}
                  </div>
                </div>
              </div>
              {analysis.warnings.length > 0 && (
                <div className="space-y-1.5">
                  {analysis.warnings.map((w, i) => (
                    <div key={i} className="text-xs text-amber-300 bg-amber-500/10 border border-amber-500/20 rounded-lg px-3 py-2">
                      ⚠️ {w}
                    </div>
                  ))}
                </div>
              )}
            </div>
          )}

          {/* Pilihan Format Tujuan */}
          <div className="glass rounded-2xl p-6">
            <h3 className="text-sm font-semibold text-white mb-4">{ID_TEXT.pdfToOffice.convertTo}</h3>
            <div className="grid grid-cols-2 md:grid-cols-4 gap-3">
              {targetFormats.map((fmt) => (
                <button
                  key={fmt.id}
                  onClick={() => setTarget(fmt.id)}
                  className={`p-4 rounded-xl text-center transition-all duration-200 border ${
                    target === fmt.id
                      ? 'border-[var(--color-accent-cyan)]/40 bg-[var(--color-accent-cyan)]/10'
                      : 'border-transparent bg-[var(--color-dark-700)] hover:bg-[var(--color-dark-600)]'
                  }`}
                >
                  <div className="text-2xl mb-2">{fmt.icon}</div>
                  <div
                    className={`text-sm font-medium ${
                      target === fmt.id ? 'text-[var(--color-accent-cyan)]' : 'text-[var(--color-dark-200)]'
                    }`}
                  >
                    {fmt.label}
                  </div>
                  <div className="text-xs text-[var(--color-dark-400)] mt-0.5">{fmt.ext}</div>
                </button>
              ))}
            </div>
          </div>

          {/* Opsi Format */}
          <div className="glass rounded-2xl p-6">
            <h3 className="text-sm font-semibold text-white mb-4">
              {currentTarget.icon} Pengaturan {currentTarget.label}
            </h3>

            {/* Opsi Word */}
            {target === 'word' && (
              <div className="space-y-5">
                <div>
                  <label className="block text-xs text-[var(--color-dark-300)] mb-3">
                    {ID_TEXT.pdfToOffice.wordModeLabel}
                  </label>
                  <div className="space-y-2">
                    {([
                      {
                        value: 'balanced' as WordMode,
                        label: ID_TEXT.pdfToOffice.wordModes.balanced.label,
                        desc: ID_TEXT.pdfToOffice.wordModes.balanced.desc,
                      },
                      {
                        value: 'visual_priority' as WordMode,
                        label: ID_TEXT.pdfToOffice.wordModes.visual_priority.label,
                        desc: ID_TEXT.pdfToOffice.wordModes.visual_priority.desc,
                      },
                      {
                        value: 'editable_priority' as WordMode,
                        label: ID_TEXT.pdfToOffice.wordModes.editable_priority.label,
                        desc: ID_TEXT.pdfToOffice.wordModes.editable_priority.desc,
                      },
                      {
                        value: 'ocr' as WordMode,
                        label: ID_TEXT.pdfToOffice.wordModes.ocr.label,
                        desc: ID_TEXT.pdfToOffice.wordModes.ocr.desc,
                      },
                    ] as const).map((opt) => (
                      <label
                        key={opt.value}
                        className={`flex items-start gap-3 p-3 rounded-xl cursor-pointer transition-all border ${
                          wordMode === opt.value
                            ? 'border-[var(--color-accent-cyan)]/30 bg-[var(--color-accent-cyan)]/5'
                            : 'border-transparent hover:bg-[var(--color-dark-700)]'
                        }`}
                      >
                        <input
                          type="radio"
                          name="wordMode"
                          value={opt.value}
                          checked={wordMode === opt.value}
                          onChange={() => setWordMode(opt.value)}
                          className="mt-0.5 accent-[var(--color-accent-cyan)]"
                        />
                        <div>
                          <div className="text-sm font-medium text-white">{opt.label}</div>
                          <div className="text-xs text-[var(--color-dark-400)]">{opt.desc}</div>
                        </div>
                      </label>
                    ))}
                  </div>
                </div>

                {wordMode === 'visual_priority' && (
                  <div className="text-xs text-amber-300 bg-amber-500/10 border border-amber-500/20 rounded-xl px-3 py-2">
                    ℹ️ {ID_TEXT.pdfToOffice.visualPriorityWarning}
                  </div>
                )}

                <div className="flex flex-wrap gap-6 items-center">
                  <label className="flex items-center gap-2 cursor-pointer">
                    <input
                      type="checkbox"
                      checked={extractImages}
                      onChange={(e) => setExtractImages(e.target.checked)}
                      className="accent-[var(--color-accent-cyan)]"
                    />
                    <span className="text-sm text-[var(--color-dark-200)]">{ID_TEXT.pdfToOffice.extractImages}</span>
                  </label>
                  <label className="flex items-center gap-2 cursor-pointer">
                    <input
                      type="checkbox"
                      checked={detectTables}
                      onChange={(e) => setDetectTables(e.target.checked)}
                      className="accent-[var(--color-accent-cyan)]"
                    />
                    <span className="text-sm text-[var(--color-dark-200)]">{ID_TEXT.pdfToOffice.detectTables}</span>
                  </label>
                  {(wordMode === 'ocr' || wordMode === 'balanced') && (
                    <div className="flex items-center gap-2">
                      <span className="text-xs text-[var(--color-dark-300)]">{ID_TEXT.pdfToOffice.ocrLanguage}:</span>
                      <select
                        value={ocrLanguages}
                        onChange={(e) => setOcrLanguages(e.target.value)}
                        className="bg-[var(--color-dark-700)] text-white text-xs rounded-lg px-2.5 py-1.5 border border-[var(--color-dark-600)]"
                      >
                        <option value="eng+ind">{ID_TEXT.pdfToOffice.ocrLangOptions.both}</option>
                        <option value="ind">{ID_TEXT.pdfToOffice.ocrLangOptions.ind}</option>
                        <option value="eng">{ID_TEXT.pdfToOffice.ocrLangOptions.eng}</option>
                      </select>
                    </div>
                  )}
                </div>
              </div>
            )}

            {/* Opsi Excel */}
            {target === 'excel' && (
              <div>
                <label className="block text-xs text-[var(--color-dark-300)] mb-3">Mode Ekstraksi</label>
                <div className="space-y-2">
                  {([
                    {
                      value: 'automatic' as ExcelMode,
                      label: 'Otomatis',
                      desc: 'Deteksi tabel terlebih dahulu, atau buat satu sheet per halaman',
                    },
                    {
                      value: 'detect_tables' as ExcelMode,
                      label: 'Hanya Tabel Terdeteksi',
                      desc: 'Ekstrak tabel yang terdeteksi ke masing-masing sheet',
                    },
                    {
                      value: 'one_page_one_sheet' as ExcelMode,
                      label: 'Satu Halaman = Satu Sheet',
                      desc: 'Setiap halaman PDF menjadi satu sheet terpisah',
                    },
                    {
                      value: 'all_pages_one_sheet' as ExcelMode,
                      label: 'Semua Halaman = Satu Sheet',
                      desc: 'Gabungkan seluruh konten ke dalam satu sheet',
                    },
                  ] as const).map((opt) => (
                    <label
                      key={opt.value}
                      className={`flex items-start gap-3 p-3 rounded-xl cursor-pointer transition-all border ${
                        excelMode === opt.value
                          ? 'border-[var(--color-accent-emerald)]/30 bg-[var(--color-accent-emerald)]/5'
                          : 'border-transparent hover:bg-[var(--color-dark-700)]'
                      }`}
                    >
                      <input
                        type="radio"
                        name="excelMode"
                        value={opt.value}
                        checked={excelMode === opt.value}
                        onChange={() => setExcelMode(opt.value)}
                        className="mt-0.5 accent-[var(--color-accent-emerald)]"
                      />
                      <div>
                        <div className="text-sm font-medium text-white">{opt.label}</div>
                        <div className="text-xs text-[var(--color-dark-400)]">{opt.desc}</div>
                      </div>
                    </label>
                  ))}
                </div>
              </div>
            )}

            {/* Opsi PowerPoint */}
            {target === 'powerpoint' && (
              <div className="space-y-5">
                <div>
                  <label className="block text-xs text-[var(--color-dark-300)] mb-3">Mode Slide</label>
                  <div className="space-y-2">
                    {([
                      {
                        value: 'editable' as PptMode,
                        label: 'Dapat Diedit',
                        desc: 'Teks dan gambar diubah menjadi kotak teks & gambar PowerPoint',
                      },
                      {
                        value: 'exact' as PptMode,
                        label: 'Tata Letak Persis',
                        desc: 'Setiap halaman dirender sebagai gambar slide beresolusi tinggi',
                      },
                    ] as const).map((opt) => (
                      <label
                        key={opt.value}
                        className={`flex items-start gap-3 p-3 rounded-xl cursor-pointer transition-all border ${
                          pptMode === opt.value
                            ? 'border-[var(--color-accent-amber)]/30 bg-[var(--color-accent-amber)]/5'
                            : 'border-transparent hover:bg-[var(--color-dark-700)]'
                        }`}
                      >
                        <input
                          type="radio"
                          name="pptMode"
                          value={opt.value}
                          checked={pptMode === opt.value}
                          onChange={() => setPptMode(opt.value)}
                          className="mt-0.5 accent-[var(--color-accent-amber)]"
                        />
                        <div>
                          <div className="text-sm font-medium text-white">{opt.label}</div>
                          <div className="text-xs text-[var(--color-dark-400)]">{opt.desc}</div>
                        </div>
                      </label>
                    ))}
                  </div>
                </div>
                <div>
                  <label className="block text-xs text-[var(--color-dark-300)] mb-3">Resolusi Gambar</label>
                  <div className="flex gap-3">
                    {(['standard', 'high'] as PptResolution[]).map((res) => (
                      <button
                        key={res}
                        onClick={() => setPptResolution(res)}
                        className={`flex-1 p-3 rounded-xl text-sm font-medium transition-all ${
                          pptResolution === res
                            ? 'bg-[var(--color-accent-amber)]/20 text-[var(--color-accent-amber)] border border-[var(--color-accent-amber)]/30'
                            : 'bg-[var(--color-dark-700)] text-[var(--color-dark-300)] border border-transparent'
                        }`}
                      >
                        {res === 'standard' ? 'Standar (150 DPI)' : 'Tinggi (300 DPI)'}
                      </button>
                    ))}
                  </div>
                </div>
              </div>
            )}

            {/* Opsi Teks */}
            {target === 'text' && (
              <div>
                <label className="flex items-center gap-3 cursor-pointer p-3 rounded-xl hover:bg-[var(--color-dark-700)] transition-all">
                  <input
                    type="checkbox"
                    checked={useOcr}
                    onChange={(e) => setUseOcr(e.target.checked)}
                    className="accent-[var(--color-accent-violet)]"
                  />
                  <div>
                    <div className="text-sm font-medium text-white">Gunakan OCR jika diperlukan</div>
                    <div className="text-xs text-[var(--color-dark-400)]">
                      Terapkan OCR pada halaman tanpa lapisan teks (memerlukan Tesseract)
                    </div>
                  </div>
                </label>
              </div>
            )}
          </div>

          {/* Info Rekonstruksi */}
          <div className="glass rounded-2xl p-4 border-l-4 border-[var(--color-accent-amber)]">
            <div className="flex items-start gap-3">
              <span className="text-lg">⚠️</span>
              <p className="text-xs text-[var(--color-dark-200)] m-0 leading-relaxed">
                {ID_TEXT.pdfToOffice.reconstructionNote}
              </p>
            </div>
          </div>

          {/* Tombol Konversi */}
          <div className="glass rounded-2xl p-6">
            {error && (
              <div className="mb-4 p-4 rounded-xl bg-red-500/10 border border-red-500/20 text-sm text-red-300">
                <div className="font-semibold text-red-400 mb-1">{ID_TEXT.common.failed}</div>
                <div>{error}</div>
                <div className="text-xs text-[var(--color-dark-300)] mt-2">
                  {ID_TEXT.common.sourceSafeNote} Coba pilih mode konversi lain jika diperlukan.
                </div>
              </div>
            )}
            {loading && <ProgressBar progress={55} label={ID_TEXT.pdfToOffice.validating} />}
            <div className="flex gap-3 mt-2">
              <button
                onClick={handleConvert}
                disabled={loading}
                className="btn-primary flex-1"
                style={{
                  background: loading
                    ? undefined
                    : `linear-gradient(135deg, ${currentTarget.color}, var(--color-accent-violet))`,
                }}
              >
                {loading
                  ? ID_TEXT.common.processing
                  : ID_TEXT.pdfToOffice.convertBtn(currentTarget.label, currentTarget.ext)}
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
            <svg
              className="w-8 h-8 text-[var(--color-accent-emerald)]"
              fill="none"
              viewBox="0 0 24 24"
              stroke="currentColor"
              strokeWidth={2}
            >
              <path strokeLinecap="round" strokeLinejoin="round" d="M5 13l4 4L19 7" />
            </svg>
          </div>
          <h3 className="text-lg font-semibold text-white mb-1">Konversi Selesai!</h3>
          <p className="text-sm text-[var(--color-dark-300)] mb-1">
            {currentTarget.icon} {currentTarget.label} ({currentTarget.ext})
          </p>
          <p className="text-sm text-[var(--color-dark-300)] mb-3">{formatFileSize(result.size)}</p>
          {result.validation && (
            <div className="inline-flex flex-wrap gap-3 justify-center text-xs text-[var(--color-dark-200)] bg-[var(--color-dark-700)] px-4 py-2 rounded-xl mb-6">
              <span>✅ {ID_TEXT.pdfToOffice.validatedBadge}</span>
              {result.validation.paragraphs !== undefined && <span>• {result.validation.paragraphs} paragraf</span>}
              {result.validation.tables !== undefined && <span>• {result.validation.tables} tabel</span>}
              {result.validation.images !== undefined && <span>• {result.validation.images} gambar</span>}
              {result.validation.sheets !== undefined && <span>• {result.validation.sheets} sheet</span>}
              {result.validation.slides !== undefined && <span>• {result.validation.slides} slide</span>}
              {result.validation.text_retention_percent !== undefined && (
                <span>• {ID_TEXT.pdfToOffice.retentionLabel}: {result.validation.text_retention_percent}%</span>
              )}
              {result.validation.visual_similarity_percent !== undefined && result.validation.visual_similarity_percent !== null && (
                <span>• {ID_TEXT.pdfToOffice.similarityLabel}: {result.validation.visual_similarity_percent}%</span>
              )}
            </div>
          )}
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
        </div>
      )}
    </div>
  );
}
