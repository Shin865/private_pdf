import { useState } from 'react';
import { getHistory, clearHistory, type HistoryItem } from '../services/history';
import { downloadFile, formatFileSize } from '../services/api';

export default function HistoryPage() {
  const [items, setItems] = useState<HistoryItem[]>(() => getHistory());

  const handleClear = () => {
    clearHistory();
    setItems([]);
  };

  return (
    <div className="animate-fade-in space-y-6">
      <div className="flex items-center justify-between">
        <div className="flex items-center gap-3">
          <div className="w-10 h-10 rounded-xl flex items-center justify-center text-xl bg-[var(--color-accent-cyan)]/20">
            🕒
          </div>
          <div>
            <h1 className="text-2xl font-bold text-white m-0">Riwayat & Bantuan</h1>
            <p className="text-sm text-[var(--color-dark-300)] m-0">
              Daftar proses terbaru, panduan penggunaan, dan informasi aplikasi lokal
            </p>
          </div>
        </div>
        {items.length > 0 && (
          <button onClick={handleClear} className="btn-secondary text-xs">
            Hapus Riwayat
          </button>
        )}
      </div>

      {/* Riwayat Proses */}
      <div className="glass rounded-2xl overflow-hidden">
        <div className="p-4 border-b border-[var(--color-dark-600)]">
          <h2 className="text-sm font-semibold text-white m-0">Riwayat Konversi & Pengolahan</h2>
        </div>
        {items.length === 0 ? (
          <div className="p-8 text-center text-sm text-[var(--color-dark-400)]">
            Belum ada riwayat proses di sesi ini. Riwayat akan tersimpan otomatis saat Anda mengonversi atau mengolah berkas.
          </div>
        ) : (
          <div className="divide-y divide-[var(--color-dark-600)]">
            {items.map((item) => (
              <div key={item.id} className="p-4 flex items-center justify-between gap-4">
                <div className="min-w-0">
                  <div className="flex items-center gap-2">
                    <span className="text-xs px-2 py-0.5 rounded-full bg-[var(--color-accent-cyan)]/15 text-[var(--color-accent-cyan)]">
                      {item.operation}
                    </span>
                    <span className="text-sm font-medium text-white truncate">{item.outputName}</span>
                  </div>
                  <p className="text-xs text-[var(--color-dark-400)] m-0 mt-1">
                    Sumber: {item.inputName} • {formatFileSize(item.outputSize)} • {item.timestamp}
                  </p>
                </div>
                {item.fileId && (
                  <button
                    onClick={() => downloadFile(item.fileId, item.outputName)}
                    className="btn-secondary text-xs flex-shrink-0"
                  >
                    ⬇ Unduh Ulang
                  </button>
                )}
              </div>
            ))}
          </div>
        )}
      </div>

      {/* Panduan Singkat & Tentang */}
      <div className="grid grid-cols-1 md:grid-cols-2 gap-4">
        <div className="glass rounded-2xl p-6 space-y-2">
          <h3 className="text-sm font-semibold text-white m-0">📖 Panduan Mode PDF ke Word</h3>
          <ul className="text-xs text-[var(--color-dark-300)] space-y-1.5 pl-4 m-0">
            <li><strong className="text-white">Seimbang (Bawaan):</strong> Menjaga struktur kolom, tabel Word yang bisa diedit, gambar, dan margin.</li>
            <li><strong className="text-white">Prioritas Kemiripan Tampilan:</strong> Menempatkan teks pada koordinat persis PDF menggunakan kotak teks terposisi.</li>
            <li><strong className="text-white">Prioritas Kemudahan Pengeditan:</strong> Mengutamakan aliran paragraf bersih yang paling mudah disunting.</li>
            <li><strong className="text-white">OCR:</strong> Khusus PDF hasil pemindaian (scan); memerlukan Tesseract OCR terpasang di komputer.</li>
          </ul>
        </div>

        <div className="glass rounded-2xl p-6 space-y-2">
          <h3 className="text-sm font-semibold text-white m-0">🔒 Privasi & Penyimpanan Sementara</h3>
          <p className="text-xs text-[var(--color-dark-300)] leading-relaxed m-0">
            PDF Tool berjalan 100% secara lokal di komputer Anda. Berkas tidak pernah diunggah ke internet.
            Berkas sementara pada folder penyimpanan lokal akan dibersihkan otomatis setelah 30 menit.
            Hasil unduhan disimpan di folder unduhan browser Anda.
          </p>
        </div>
      </div>
    </div>
  );
}
