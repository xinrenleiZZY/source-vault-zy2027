"use client";

import { useEffect, useState } from "react";
import { useBrand } from "@/components/BrandProvider";

const LOCAL_FALLBACK = "/hzx-01-384.webp";
const BRANDING_ENDPOINT = "/api/branding/logo";

let brandingSourcePromise: Promise<string> | null = null;

function resolveBrandingSource(): Promise<string> {
  if (!brandingSourcePromise) {
    brandingSourcePromise = fetch(BRANDING_ENDPOINT, {
      method: "GET",
      redirect: "follow",
      cache: "force-cache",
      credentials: "same-origin",
    })
      .then((response) => response.url || LOCAL_FALLBACK)
      .catch(() => LOCAL_FALLBACK);
  }
  return brandingSourcePromise;
}

export default function BrandLogo({
  src = BRANDING_ENDPOINT,
  fallbackSrc,
  alt,
  className,
  ...props
}: React.ImgHTMLAttributes<HTMLImageElement> & {
  fallbackSrc?: string;
}) {
  const brand = useBrand();
  const resolvedFallback = fallbackSrc || brand.assets.logoFallback || LOCAL_FALLBACK;
  const resolvedAlt = alt || brand.assets.logoAlt;
  const [resolvedSrc, setResolvedSrc] = useState(
    src === BRANDING_ENDPOINT ? LOCAL_FALLBACK : src
  );

  useEffect(() => {
    let alive = true;
    if (src !== BRANDING_ENDPOINT) {
      setResolvedSrc(src);
      return () => {
        alive = false;
      };
    }
    void resolveBrandingSource().then((resolved) => {
      if (alive) setResolvedSrc(resolved);
    });
    return () => {
      alive = false;
    };
  }, [src]);

  return (
    <img
      {...props}
      src={resolvedSrc}
      alt={resolvedAlt}
      className={className}
      onError={() => {
        if (resolvedSrc !== resolvedFallback) setResolvedSrc(resolvedFallback);
      }}
    />
  );
}
