import { Link } from 'react-router-dom';
import type { ToolInfo } from '../types';

const toolSections: { title: string; tools: ToolInfo[] }[] = [
  {
    title: 'Pengolah PDF',
    tools: [
      {
        id: 'merge',
        name: 'Gabungkan PDF',
        description: 'Satukan beberapa berkas PDF menjadi satu dokumen',
        icon: '📄',
        path: '/merge',
        color: 'var(--color-accent-cyan)',
        gradient: 'from-cyan-500/20 to-blue-500/20',
      },
      {
        id: 'split',
        name: 'Pisahkan PDF',
        description: 'Pecah PDF menjadi beberapa berkas berdasarkan rentang halaman',
        icon: '✂️',
        path: '/split',
        color: 'var(--color-accent-violet)',
        gradient: 'from-violet-500/20 to-purple-500/20',
      },
      {
        id: 'compress',
        name: 'Kompres PDF',
        description: 'Perkecil ukuran berkas PDF dengan kualitas tetap terjaga',
        icon: '🗜️',
        path: '/compress',
        color: 'var(--color-accent-emerald)',
        gradient: 'from-emerald-500/20 to-green-500/20',
      },
      {
        id: 'rotate',
        name: 'Putar PDF',
        description: 'Putar halaman PDF 90°, 180°, atau 270°',
        icon: '🔄',
        path: '/rotate',
        color: 'var(--color-accent-amber)',
        gradient: 'from-amber-500/20 to-yellow-500/20',
      },
      {
        id: 'pages',
        name: 'Editor Halaman',
        description: 'Hapus, ekstrak, dan atur ulang urutan halaman',
        icon: '📑',
        path: '/pages',
        color: 'var(--color-accent-pink)',
        gradient: 'from-pink-500/20 to-rose-500/20',
      },
      {
        id: 'watermark',
        name: 'Tanda Air',
        description: 'Tambahkan teks tanda air ke halaman PDF',
        icon: '💧',
        path: '/watermark',
        color: 'var(--color-accent-rose)',
        gradient: 'from-rose-500/20 to-red-500/20',
      },
      {
        id: 'security',
        name: 'Keamanan & Metadata',
        description: 'Lindungi kata sandi, buka kunci, atau hapus metadata PDF',
        icon: '🔒',
        path: '/security',
        color: 'var(--color-accent-amber)',
        gradient: 'from-amber-500/20 to-orange-500/20',
      },
    ],
  },
  {
    title: 'Konversi Dokumen',
    tools: [
      {
        id: 'pdf-to-image',
        name: 'PDF ke Gambar',
        description: 'Ubah halaman PDF menjadi gambar PNG, JPG, atau WebP',
        icon: '🖼️',
        path: '/convert',
        color: 'var(--color-accent-cyan)',
        gradient: 'from-cyan-500/20 to-teal-500/20',
      },
      {
        id: 'image-to-pdf',
        name: 'Gambar ke PDF & Office ke PDF',
        description: 'Gabungkan gambar atau dokumen Office (DOCX/XLSX/PPTX) ke PDF',
        icon: '📷',
        path: '/convert',
        color: 'var(--color-accent-violet)',
        gradient: 'from-violet-500/20 to-indigo-500/20',
      },
      {
        id: 'pdf-to-office',
        name: 'PDF ke Office',
        description: 'Konversi PDF ke Word (.docx), Excel (.xlsx), PowerPoint (.pptx), atau Teks',
        icon: '📋',
        path: '/pdf-to-office',
        color: 'var(--color-accent-emerald)',
        gradient: 'from-emerald-500/20 to-cyan-500/20',
      },
    ],
  },
  {
    title: 'Pengenalan Teks (OCR)',
    tools: [
      {
        id: 'ocr',
        name: 'Alat OCR',
        description: 'Ekstrak teks dari PDF hasil scan dan gambar secara offline',
        icon: '🔍',
        path: '/ocr',
        color: 'var(--color-accent-rose)',
        gradient: 'from-rose-500/20 to-pink-500/20',
      },
    ],
  },
];

export default function Home() {
  return (
    <div className="animate-fade-in">
      {/* Hero Section */}
      <div className="text-center mb-12 pt-8">
        <h1 className="text-5xl font-extrabold mb-4 leading-tight">
          <span className="gradient-text">PDF Tool Lokal</span>
        </h1>
        <p className="text-lg text-[var(--color-dark-200)] max-w-2xl mx-auto leading-relaxed">
          Semua kebutuhan pengolahan dan konversi PDF Anda dalam satu tempat, 100% lokal dan privat.
        </p>
      </div>

      {/* Tool Sections */}
      {toolSections.map((section) => (
        <div key={section.title} className="mb-10">
          <div className="flex items-center gap-3 mb-5">
            <h2 className="text-sm font-semibold text-[var(--color-dark-300)] uppercase tracking-wider m-0">
              {section.title}
            </h2>
            <div className="flex-1 h-px bg-[var(--color-dark-600)]" />
          </div>

          <div className="grid grid-cols-1 sm:grid-cols-2 lg:grid-cols-3 xl:grid-cols-4 gap-5">
            {section.tools.map((tool, i) => (
              <Link
                key={tool.id}
                to={tool.path}
                className="tool-card glass glass-hover rounded-2xl p-6 no-underline group"
                style={{ animationDelay: `${i * 0.05}s` }}
              >
                {/* Icon */}
                <div
                  className="w-14 h-14 rounded-xl flex items-center justify-center text-2xl mb-4 transition-transform duration-300 group-hover:scale-110"
                  style={{
                    background: `linear-gradient(135deg, ${tool.color}15, ${tool.color}30)`,
                    border: `1px solid ${tool.color}20`,
                  }}
                >
                  {tool.icon}
                </div>

                {/* Content */}
                <h3 className="text-base font-semibold text-white mb-1.5 group-hover:text-[var(--color-accent-cyan)] transition-colors">
                  {tool.name}
                </h3>
                <p className="text-xs text-[var(--color-dark-300)] leading-relaxed m-0">
                  {tool.description}
                </p>

                {/* Arrow */}
                <div className="mt-4 flex items-center gap-1 text-xs font-medium text-[var(--color-dark-400)] group-hover:text-[var(--color-accent-cyan)] transition-all">
                  <span>Buka alat</span>
                  <svg
                    className="w-3.5 h-3.5 transform group-hover:translate-x-1 transition-transform"
                    fill="none"
                    viewBox="0 0 24 24"
                    stroke="currentColor"
                    strokeWidth={2}
                  >
                    <path strokeLinecap="round" strokeLinejoin="round" d="M13.5 4.5L21 12m0 0l-7.5 7.5M21 12H3" />
                  </svg>
                </div>
              </Link>
            ))}
          </div>
        </div>
      ))}
    </div>
  );
}
