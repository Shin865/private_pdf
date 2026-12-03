/**
 * Layanan Riwayat Proses Lokal (disimpan di localStorage).
 */
export interface HistoryItem {
  id: string;
  timestamp: string;
  operation: string;
  inputName: string;
  outputName: string;
  outputSize: number;
  fileId: string;
  status: 'berhasil' | 'gagal';
  detail?: string;
}

const STORAGE_KEY = 'pdf_tool_history_v1';
const MAX_ITEMS = 50;

export function getHistory(): HistoryItem[] {
  try {
    const raw = localStorage.getItem(STORAGE_KEY);
    if (!raw) return [];
    const parsed = JSON.parse(raw);
    return Array.isArray(parsed) ? parsed : [];
  } catch {
    return [];
  }
}

export function addHistoryItem(item: Omit<HistoryItem, 'id' | 'timestamp'>): void {
  try {
    const current = getHistory();
    const entry: HistoryItem = {
      ...item,
      id: crypto.randomUUID ? crypto.randomUUID() : String(Date.now()),
      timestamp: new Date().toLocaleString('id-ID'),
    };
    const next = [entry, ...current].slice(0, MAX_ITEMS);
    localStorage.setItem(STORAGE_KEY, JSON.stringify(next));
  } catch {
    // Abaikan jika penyimpanan penuh
  }
}

export function clearHistory(): void {
  try {
    localStorage.removeItem(STORAGE_KEY);
  } catch {
    // Abaikan
  }
}
