"use client";

import { useEffect, useState } from "react";
import { api, type Company } from "@/lib/attendance-api";
import {
  COMPANY_PREFERENCE_EVENT,
  loadCompanyPreference,
  type CompanyPreference,
} from "@/lib/company-preference";

export function useCompanies() {
  const [companies, setCompanies] = useState<Company[]>([]);
  const [companyId, setCompanyId] = useState("");
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState("");

  const reload = async () => {
    setLoading(true);
    setError("");
    try {
      const [items, preference] = await Promise.all([
        api.companies(),
        loadCompanyPreference().catch(() => ({ company_id: null })),
      ]);
      setCompanies(items);
      setCompanyId((current) => {
        if (items.some((item) => item.company_id === current)) return current;
        if (
          preference.company_id &&
          items.some((item) => item.company_id === preference.company_id)
        ) {
          return preference.company_id;
        }
        return items[0]?.company_id || "";
      });
    } catch (exc) {
      setError(exc instanceof Error ? exc.message : "公司列表加载失败");
    } finally {
      setLoading(false);
    }
  };

  useEffect(() => {
    void reload();
  }, []);

  useEffect(() => {
    const handlePreference = (event: Event) => {
      const preference = (event as CustomEvent<CompanyPreference>).detail;
      setCompanyId((current) => {
        if (
          preference?.company_id &&
          companies.some((item) => item.company_id === preference.company_id)
        ) {
          return preference.company_id;
        }
        if (!preference?.company_id) {
          return companies.some((item) => item.company_id === current)
            ? companies[0]?.company_id || ""
            : companies[0]?.company_id || "";
        }
        return current;
      });
    };
    window.addEventListener(COMPANY_PREFERENCE_EVENT, handlePreference);
    return () =>
      window.removeEventListener(COMPANY_PREFERENCE_EVENT, handlePreference);
  }, [companies]);

  return {
    companies,
    companyId,
    setCompanyId,
    loading,
    error,
    setError,
    reload,
  };
}
