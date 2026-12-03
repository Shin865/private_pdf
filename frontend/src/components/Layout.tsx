import { Link, useLocation } from 'react-router-dom';
import { ID_TEXT } from '../i18n/id';

const navSections = [
  {
    title: ID_TEXT.nav.sections.organizer,
    items: [
      { path: '/', label: ID_TEXT.nav.items.home, icon: '🏠' },
      { path: '/merge', label: ID_TEXT.nav.items.merge, icon: '📄' },
      { path: '/split', label: ID_TEXT.nav.items.split, icon: '✂️' },
      { path: '/compress', label: ID_TEXT.nav.items.compress, icon: '🗜️' },
      { path: '/rotate', label: ID_TEXT.nav.items.rotate, icon: '🔄' },
      { path: '/pages', label: ID_TEXT.nav.items.pages, icon: '📑' },
      { path: '/watermark', label: ID_TEXT.nav.items.watermark, icon: '💧' },
      { path: '/security', label: ID_TEXT.nav.items.security, icon: '🔒' },
    ],
  },
  {
    title: ID_TEXT.nav.sections.converter,
    items: [
      { path: '/convert', label: ID_TEXT.nav.items.convert, icon: '🖼️' },
      { path: '/pdf-to-office', label: ID_TEXT.nav.items.pdfToOffice, icon: '📋' },
    ],
  },
  {
    title: ID_TEXT.nav.sections.ocr,
    items: [
      { path: '/ocr', label: ID_TEXT.nav.items.ocr, icon: '🔍' },
    ],
  },
  {
    title: ID_TEXT.nav.sections.info,
    items: [
      { path: '/riwayat', label: ID_TEXT.nav.items.history, icon: '🕒' },
    ],
  },
];

export default function Layout({ children }: { children: React.ReactNode }) {
  const location = useLocation();

  return (
    <div className="min-h-screen flex">
      {/* Bilah Sisi */}
      <aside className="w-64 bg-[var(--color-dark-800)] border-r border-[var(--color-dark-600)] flex flex-col fixed h-full z-20">
        <div className="p-6 border-b border-[var(--color-dark-600)]">
          <Link to="/" className="flex items-center gap-3 no-underline">
            <div
              className="w-10 h-10 rounded-xl flex items-center justify-center text-lg"
              style={{ background: 'linear-gradient(135deg, var(--color-accent-cyan), var(--color-accent-violet))' }}
            >
              📄
            </div>
            <div>
              <h1 className="text-base font-bold text-white m-0">{ID_TEXT.app.name}</h1>
              <p className="text-[10px] text-[var(--color-dark-300)] m-0 tracking-wider uppercase">
                {ID_TEXT.app.tagline}
              </p>
            </div>
          </Link>
        </div>

        {/* Navigasi */}
        <nav className="flex-1 py-4 px-3 overflow-y-auto">
          {navSections.map((section, sectionIdx) => (
            <div key={section.title} className={sectionIdx > 0 ? 'mt-5' : ''}>
              {section.title !== ID_TEXT.nav.sections.organizer && (
                <div className="px-4 mb-2">
                  <span className="text-[10px] font-semibold text-[var(--color-dark-400)] uppercase tracking-widest">
                    {section.title}
                  </span>
                </div>
              )}
              <div className="space-y-1">
                {section.items.map((item) => {
                  const isActive = location.pathname === item.path;
                  return (
                    <Link
                      key={item.path}
                      to={item.path}
                      className={`flex items-center gap-3 px-4 py-2.5 rounded-xl text-sm font-medium transition-all duration-200 no-underline ${
                        isActive
                          ? 'bg-[var(--color-accent-violet)]/15 text-[var(--color-accent-cyan)] border border-[var(--color-accent-violet)]/20'
                          : 'text-[var(--color-dark-200)] hover:bg-[var(--color-dark-700)] hover:text-white border border-transparent'
                      }`}
                    >
                      <span className="text-base">{item.icon}</span>
                      <span>{item.label}</span>
                    </Link>
                  );
                })}
              </div>
            </div>
          ))}
        </nav>

        <div className="p-4 border-t border-[var(--color-dark-600)]">
          <p className="text-[10px] text-[var(--color-dark-400)] text-center m-0">
            {ID_TEXT.app.version}
          </p>
        </div>
      </aside>

      {/* Konten Utama */}
      <main className="flex-1 ml-64">
        <div className="max-w-6xl mx-auto p-8">{children}</div>
      </main>
    </div>
  );
}
