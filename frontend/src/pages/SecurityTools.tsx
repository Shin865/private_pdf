import { useState } from 'react';
import FileUpload from '../components/FileUpload';
import ProgressBar from '../components/ProgressBar';
import { protectPdf, unlockPdf, removePdfMetadata, downloadFile, formatFileSize } from '../services/api';
import { addHistoryItem } from '../services/history';
import type { FileResult } from '../types';

type SecurityTab = 'protect' | 'unlock' | 'metadata';

export default function SecurityTools() {
  const [tab, setTab] = useState<SecurityTab>('protect');
  const [file, setFile] = useState<File | null>(null);
  const [password, setPassword] = useState('');
  const [allowPrint, setAllowPrint] = useState(true);
  const [allowCopy, setAllowCopy] = useState(false);
  const [allowModify, setAllowModify] = useState(false);
  const [loading, setLoading] = useState(false);
  const [result, setResult] = useState<FileResult | null>(null);
  const [error, setError] = useState('');

  const handleReset = () => {
    setFile(null);
    setPassword('');
    setResult(null);
    setError('');
  };

  const handleSubmit = async () => {
    if (!file) return;
    if ((tab === 'protect' || tab === 'unlock') && !password) {
      setError('Silakan masukkan kata sandi terlebih dahulu.');
      return;
    }
    setLoading(true);
    setError('');
    setResult(null);
    try {
      let res: FileResult;
      const opLabel = tab === 'protect' ? 'Lindungi PDF' : tab === 'unlock' ? 'Buka Kunci PDF' : 'Hapus Metadata';
      if (tab === 'protect') {
        res = await protectPdf(file, password, { allowPrint, allowCopy, allowModify });
      } else if (tab === 'unlock') {
        res = await unlockPdf(file, password);
      } else {
        res = await removePdfMetadata(file);
      }
      setResult(res);
      addHistoryItem({
        operation: opLabel,
        inputName: file.name,
        outputName: res.filename,
        outputSize: res.size,
        fileId: res.file_id,
        status: 'berhasil',
      });
    } catch (e: any) {
      setError(e.message || 'Operasi gagal dijalankan.');
    } finally {
      setLoading(false);
    }
  };

  return (
    <div className="animate-fade-in">
      <div className="mb-8">
        <div className="flex items-center gap-3 mb-2">
          <div className="w-10 h-10 rounded-xl flex items-center justify-center text-xl bg-amber-500/20">
            🔒
          </div>
          <div>
            <h1 className="text-2xl font-bold text-white m-0">Keamanan & Metadata</h1>
            <p className="text-sm text-[var(--color-dark-300)] m-0">
              Lindungi PDF dengan kata sandi, buka kunci PDF terenkripsi, atau hapus metadata
            </p>
          </div>
        </div>
      </div>

      <div className="glass rounded-2xl p-2 mb-6 inline-flex gap-1">
        {[
          { id: 'protect' as SecurityTab, label: '🔒 Lindungi PDF' },
          { id: 'unlock' as SecurityTab, label: '🔓 Buka Kunci PDF' },
          { id: 'metadata' as SecurityTab, label: '🧹 Hapus Metadata' },
        ].map((t) => (
          <button
            key={t.id}
            onClick={() => { setTab(t.id); handleReset(); }}
            className={`px-5 py-2.5 rounded-xl text-sm font-medium transition-all ${
              tab === t.id
                ? 'bg-[var(--color-accent-cyan)]/20 text-[var(--color-accent-cyan)] border border-[var(--color-accent-cyan)]/20'
                : 'text-[var(--color-dark-300)] hover:text-white border border-transparent'
            }`}
          >
            {t.label}
          </button>
        ))}
      </div>

      {!file && !result && (
        <FileUpload
          onFilesSelected={(files) => { setFile(files[0]); setError(''); setResult(null); }}
          accept=".pdf"
          multiple={false}
          label="Seret dan letakkan berkas PDF di sini"
          description="Diproses secara lokal di komputer Anda"
        />
      )}

      {file && !result && (
        <div className="space-y-6">
          <div className="glass rounded-2xl p-4 flex items-center justify-between">
            <div>
              <p className="text-sm font-medium text-white m-0">{file.name}</p>
              <p className="text-xs text-[var(--color-dark-400)] m-0">{formatFileSize(file.size)}</p>
            </div>
            <button onClick={handleReset} className="text-xs text-[var(--color-dark-300)] hover:text-white">
              Ganti berkas
            </button>
          </div>

          {tab !== 'metadata' && (
            <div className="glass rounded-2xl p-6 space-y-4">
              <div>
                <label className="block text-xs text-[var(--color-dark-300)] mb-2">
                  {tab === 'protect' ? 'Atur Kata Sandi' : 'Masukkan Kata Sandi PDF'}
                </label>
                <input
                  type="password"
                  value={password}
                  onChange={(e) => setPassword(e.target.value)}
                  placeholder="Masukkan kata sandi..."
                  className="w-full px-3 py-2.5 rounded-xl bg-[var(--color-dark-700)] border border-[var(--color-dark-600)] text-sm text-white"
                />
              </div>

              {tab === 'protect' && (
                <div className="flex flex-wrap gap-5 pt-2">
                  <label className="flex items-center gap-2 text-xs text-[var(--color-dark-200)] cursor-pointer">
                    <input type="checkbox" checked={allowPrint} onChange={(e) => setAllowPrint(e.target.checked)} />
                    Izinkan Mencetak
                  </label>
                  <label className="flex items-center gap-2 text-xs text-[var(--color-dark-200)] cursor-pointer">
                    <input type="checkbox" checked={allowCopy} onChange={(e) => setAllowCopy(e.target.checked)} />
                    Izinkan Menyalin Teks
                  </label>
                  <label className="flex items-center gap-2 text-xs text-[var(--color-dark-200)] cursor-pointer">
                    <input type="checkbox" checked={allowModify} onChange={(e) => setAllowModify(e.target.checked)} />
                    Izinkan Pengubahan
                  </label>
                </div>
              )}
            </div>
          )}

          <div className="glass rounded-2xl p-6">
            {error && (
              <div className="mb-3 p-3 rounded-xl bg-red-500/10 border border-red-500/20 text-sm text-red-400">
                {error}
              </div>
            )}
            {loading && <ProgressBar progress={60} label="Sedang memproses..." />}
            <button onClick={handleSubmit} disabled={loading} className="btn-primary w-full mt-2">
              {loading
                ? 'Sedang memproses...'
                : tab === 'protect'
                ? 'Lindungi PDF'
                : tab === 'unlock'
                ? 'Buka Kunci PDF'
                : 'Hapus Metadata'}
            </button>
          </div>
        </div>
      )}

      {result && (
        <div className="mt-6 glass rounded-2xl p-8 text-center animate-slide-up">
          <h3 className="text-lg font-semibold text-white mb-2">Selesai!</h3>
          <p className="text-sm text-[var(--color-dark-300)] mb-6">{formatFileSize(result.size)}</p>
          <div className="flex gap-3 justify-center">
            <button onClick={() => downloadFile(result.file_id, result.filename)} className="btn-primary">
              ⬇ Unduh {result.filename}
            </button>
            <button onClick={handleReset} className="btn-secondary">
              Proses Berkas Lain
            </button>
          </div>
        </div>
      )}
    </div>
  );
}
