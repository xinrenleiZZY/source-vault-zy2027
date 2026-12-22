"use client";

import {
  createContext,
  useContext,
  useEffect,
  useState,
} from "react";
import { usePathname } from "next/navigation";
import {
  DEFAULT_BRAND,
  normalizeBrandProfile,
  type BrandProfile,
} from "@/lib/brand";

const BrandContext = createContext<BrandProfile>(DEFAULT_BRAND);

export function BrandProvider({ children }: { children: React.ReactNode }) {
  const pathname = usePathname();
  const [brand, setBrand] = useState<BrandProfile>(DEFAULT_BRAND);

  useEffect(() => {
    let alive = true;
    void fetch("/api/branding/profile", {
      method: "GET",
      cache: "no-store",
      credentials: "same-origin",
      headers: { Accept: "application/json" },
    })
      .then((response) => (response.ok ? response.json() : null))
      .then((payload) => {
        if (alive && payload) setBrand(normalizeBrandProfile(payload));
      })
      .catch(() => undefined);
    return () => {
      alive = false;
    };
  }, []);

  useEffect(() => {
    document.title = pathname.startsWith("/system/api-docs")
      ? `${brand.portal.apiDocTitle} · ${brand.portal.displayName}`
      : brand.portal.browserTitle;
    const description = document.querySelector<HTMLMetaElement>(
      'meta[name="description"]',
    );
    if (description) description.content = brand.portal.description;
  }, [brand, pathname]);

  return <BrandContext.Provider value={brand}>{children}</BrandContext.Provider>;
}

export function useBrand(): BrandProfile {
  return useContext(BrandContext);
}
