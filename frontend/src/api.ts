export type Queue = 'all' | 'commercial' | 'support' | 'billing';

export interface Summary {
  period: { start: string; end: string; queue: Queue };
  totals: {
    tickets: number;
    open: number;
    resolved: number;
    cancelled: number;
    missing_response: number;
    unassigned: number;
    within_sla: number;
    eligible_sla: number;
    sla_percent: number | null;
    avg_first_response_minutes: number | null;
  };
  daily: { day: string; opened: number; resolved: number }[];
  by_queue: { queue: string; tickets: number; resolved: number; no_response: number }[];
  quality: { missing_response: number; unassigned: number; rejected_on_ingest: number; duplicates_on_ingest: number };
  source: { source: string; updated_at: string; accepted_count: number; rejected_count: number; duplicate_count: number } | null;
}

export interface ImportRecord {
  id: number;
  source: string;
  updated_at: string;
  sha256: string;
  accepted_count: number;
  rejected_count: number;
  duplicate_count: number;
}
export interface ImportHistory { items: ImportRecord[] }

export interface SnapshotRecord {
  id: number;
  recorded_at: string;
  period_start: string;
  period_end: string;
  queue: string;
  ingestion_id: number;
  payload_sha256: string;
}
export interface SnapshotHistory { items: SnapshotRecord[] }

export interface Ticket {
  id: string;
  opened_at: string;
  first_response_at: string | null;
  due_at: string | null;
  status: string;
  queue: string;
  assignee: string | null;
}
export interface TicketPage { total: number; items: Ticket[]; limit: number; offset: number }

export interface Filters { start: string; end: string; queue: Queue }

export async function getJson<T>(path: string, filters: Filters, extra: Record<string, string> = {}, signal?: AbortSignal): Promise<T> {
  const params = new URLSearchParams({ start: filters.start, end: filters.end, ...extra });
  if (filters.queue !== 'all') params.set('queue', filters.queue);
  const response = await fetch(`${path}?${params}`, { signal, headers: { Accept: 'application/json' } });
  if (!response.ok) throw new Error(`Unable to load data (HTTP ${response.status}).`);
  return response.json() as Promise<T>;
}
