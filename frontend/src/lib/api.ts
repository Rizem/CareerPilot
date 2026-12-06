export interface Status {
  mode: string; dry_run: boolean; paused: boolean; timezone: string;
  vacancies: number; favorites: number; external_writes_enabled: boolean;
  hh_provider: string; llm_provider: string;
}
export interface Vacancy {
  id: number; external_id: string; title: string; employer: string; area: string;
  remote: boolean; salary_from_net: number | null; salary_to_net: number | null;
  remote_known?: boolean; salary_visibility?: string; salary_raw?: Record<string,unknown>|null;
  description: string; provenance: string; fit_score: number | null;
  explanation: string | null; favorite: boolean;
}
export interface Capability {
  feature: string; status: string; enabled: boolean; fallback: string;
  endpoint: string | null; method: string | null; verified_at: string | null;
}
export interface AuditEvent { id: number; action: string; decision: string; reason: string; created_at: string }

export async function api<T>(path: string, method = 'GET', body?: unknown): Promise<T> {
  const headers: Record<string, string> = { 'X-CareerPilot-Client': 'local' }
  if (body !== undefined) headers['Content-Type'] = 'application/json'
  const response = await fetch(`/api/v1${path}`, { method, headers, ...(body !== undefined ? {body:JSON.stringify(body)} : {}) })
  if (!response.ok) throw new Error(`Ошибка локального API (${response.status})`)
  return response.json() as Promise<T>
}
