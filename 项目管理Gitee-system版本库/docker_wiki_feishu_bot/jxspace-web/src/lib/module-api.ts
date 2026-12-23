const API_BASE = typeof window !== "undefined"
  ? ""
  : (process.env.API_BASE_URL || "http://localhost:7501");

export type ModuleStatus = "ok" | "degraded" | "down" | "legacy" | "checking";

export interface ModuleMenuItem {
  id?: string;
  path: string;
  label: string;
  icon?: string;
  description?: string;
  keywords?: string[];
}

export interface ModuleTask {
  id: string;
  name: string;
  trigger_type: string;
  cron?: string;
  description?: string;
  page_path?: string;
}

export interface ModuleUi {
  mode: "platform" | "iframe" | "external";
  entry?: string;
  external_url?: string;
}

export interface ModuleActor {
  portal_uid?: string;
  username?: string;
  display_name?: string;
  tenant_id?: string;
  tenant_code?: string;
}

export interface ModuleInfo {
  id: string;
  name: string;
  department: string;
  description?: string;
  backend: string;
  status: ModuleStatus;
  version: string | null;
  api_version: string | null;
  menu: ModuleMenuItem[];
  pages?: ModuleMenuItem[];
  tasks?: ModuleTask[];
  ui?: ModuleUi;
  kind?: string;
  plugin_type?: "service" | "task";
  owner?: string;
  created_by?: ModuleActor;
  updated_by?: ModuleActor;
  updated_at?: string;
  release_id?: string;
  artifact_digest?: string;
  external?: boolean;
  health: Record<string, unknown> | null;
  error: string | null;
}

export interface ModulesResponse {
  modules: ModuleInfo[];
  summary: {
    total: number;
    ok: number;
    degraded: number;
    down: number;
    legacy: number;
  };
  checked_at: string;
}

export async function getModules(): Promise<ModulesResponse> {
  const res = await fetch(`${API_BASE}/api/modules`, {
    next: { revalidate: 5 },
  });
  if (!res.ok) {
    throw new Error(`API error: ${res.status} ${res.statusText}`);
  }
  return res.json();
}

export interface DepartmentCatalog {
  name: string;
  modules: ModuleInfo[];
}

export interface CatalogResponse {
  departments: DepartmentCatalog[];
  total: number;
}

export interface SearchResult {
  type: "module" | "page" | "task";
  title: string;
  subtitle: string;
  department: string;
  module_id: string;
  path: string;
  icon: string;
  score: number;
}

export async function getCatalog(): Promise<CatalogResponse> {
  const res = await fetch(`${API_BASE}/api/catalog`, {
    next: { revalidate: 10 },
  });
  if (!res.ok) throw new Error(`API error: ${res.status} ${res.statusText}`);
  return res.json();
}

export async function searchCatalog(query: string, limit = 30): Promise<{
  query: string;
  results: SearchResult[];
}> {
  const params = new URLSearchParams({ q: query, limit: String(limit) });
  const res = await fetch(`${API_BASE}/api/search?${params}`, {
    cache: "no-store",
  });
  if (!res.ok) throw new Error(`API error: ${res.status} ${res.statusText}`);
  return res.json();
}
