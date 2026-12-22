export const COMPANY_PREFERENCE_EVENT = "attendance-company-preference-change";

export interface CompanyPreference {
  company_id: string | null;
}

function notifyCompanyPreference(companyId: string | null) {
  window.dispatchEvent(
    new CustomEvent<CompanyPreference>(COMPANY_PREFERENCE_EVENT, {
      detail: { company_id: companyId },
    }),
  );
}

export async function loadCompanyPreference(): Promise<CompanyPreference> {
  const response = await fetch("/api/user-preferences/company", {
    cache: "no-store",
  });
  const payload = await response.json().catch(() => null);
  if (!response.ok) {
    throw new Error(payload?.detail || `读取公司绑定失败：HTTP ${response.status}`);
  }
  return {
    company_id:
      typeof payload?.company_id === "string" ? payload.company_id : null,
  };
}

export async function saveCompanyPreference(companyId: string) {
  const response = await fetch("/api/user-preferences/company", {
    method: "POST",
    headers: { "content-type": "application/json" },
    body: JSON.stringify({ company_id: companyId }),
  });
  const payload = await response.json().catch(() => null);
  if (!response.ok) {
    throw new Error(payload?.detail || `保存公司绑定失败：HTTP ${response.status}`);
  }
  notifyCompanyPreference(payload?.company_id || companyId);
}

export async function clearCompanyPreference() {
  const response = await fetch("/api/user-preferences/company", {
    method: "DELETE",
  });
  const payload = await response.json().catch(() => null);
  if (!response.ok) {
    throw new Error(payload?.detail || `解除公司绑定失败：HTTP ${response.status}`);
  }
  notifyCompanyPreference(null);
}
