export interface BrandProfile {
  schemaVersion: number;
  group: {
    legalName: string;
    shortName: string;
    abbreviation: string;
    englishName: string;
  };
  portal: {
    displayName: string;
    shellName: string;
    productName: string;
    englishName: string;
    editionLabel: string;
    nodeLabel: string;
    buildLabel: string;
    browserTitle: string;
    description: string;
    apiTitle: string;
    apiDocTitle: string;
    copyright: string;
    developerCredit: string;
    developerWatermark: string;
  };
  messaging: {
    emailSenderName: string;
    emailSubjectPrefix: string;
    notificationPrefix: string;
  };
  assets: {
    logoObject: string;
    logoFallback: string;
    logoAlt: string;
  };
  meta?: {
    source?: "oss" | "repo" | "default" | string;
  };
}

export const DEFAULT_BRAND: BrandProfile = {
  schemaVersion: 1,
  group: {
    legalName: "汇挚鑫集团",
    shortName: "汇挚鑫",
    abbreviation: "HZX",
    englishName: "HZX Group",
  },
  portal: {
    displayName: "汇挚鑫企业应用门户",
    shellName: "汇挚鑫企业门户",
    productName: "企业应用门户",
    englishName: "UNIFIED APPLICATION PORTAL",
    editionLabel: "Zenyth · Portal V1.0",
    nodeLabel: "HZX-01",
    buildLabel: "BUILD 2026.11",
    browserTitle: "汇挚鑫企业应用门户 · Portal",
    description: "企业内部应用统一入口门户",
    apiTitle: "汇挚鑫企业应用门户 API",
    apiDocTitle: "企业应用门户 API 文档",
    copyright: "© IT · 汇挚鑫企业应用门户",
    developerCredit: "</> IT · HZX-钟元",
    developerWatermark: "HZX_DEVELOPER",
  },
  messaging: {
    emailSenderName: "企业应用门户",
    emailSubjectPrefix: "企业应用门户",
    notificationPrefix: "企业应用门户",
  },
  assets: {
    logoObject: "portal/branding/hzx-01-384.webp",
    logoFallback: "/hzx-01-384.webp",
    logoAlt: "汇挚鑫企业门户 Logo",
  },
  meta: { source: "default" },
};

function text(value: unknown, fallback: string): string {
  return typeof value === "string" && value.trim() ? value.trim() : fallback;
}

export function normalizeBrandProfile(raw: unknown): BrandProfile {
  if (!raw || typeof raw !== "object") return DEFAULT_BRAND;
  const input = raw as Record<string, unknown>;
  const group = (input.group || {}) as Record<string, unknown>;
  const portal = (input.portal || {}) as Record<string, unknown>;
  const messaging = (input.messaging || {}) as Record<string, unknown>;
  const assets = (input.assets || {}) as Record<string, unknown>;
  const meta = (input.meta || {}) as Record<string, unknown>;

  return {
    schemaVersion: Number(input.schemaVersion) || DEFAULT_BRAND.schemaVersion,
    group: {
      legalName: text(group.legalName, DEFAULT_BRAND.group.legalName),
      shortName: text(group.shortName, DEFAULT_BRAND.group.shortName),
      abbreviation: text(group.abbreviation, DEFAULT_BRAND.group.abbreviation),
      englishName: text(group.englishName, DEFAULT_BRAND.group.englishName),
    },
    portal: {
      displayName: text(portal.displayName, DEFAULT_BRAND.portal.displayName),
      shellName: text(portal.shellName, DEFAULT_BRAND.portal.shellName),
      productName: text(portal.productName, DEFAULT_BRAND.portal.productName),
      englishName: text(portal.englishName, DEFAULT_BRAND.portal.englishName),
      editionLabel: text(portal.editionLabel, DEFAULT_BRAND.portal.editionLabel),
      nodeLabel: text(portal.nodeLabel, DEFAULT_BRAND.portal.nodeLabel),
      buildLabel: text(portal.buildLabel, DEFAULT_BRAND.portal.buildLabel),
      browserTitle: text(portal.browserTitle, DEFAULT_BRAND.portal.browserTitle),
      description: text(portal.description, DEFAULT_BRAND.portal.description),
      apiTitle: text(portal.apiTitle, DEFAULT_BRAND.portal.apiTitle),
      apiDocTitle: text(portal.apiDocTitle, DEFAULT_BRAND.portal.apiDocTitle),
      copyright: text(portal.copyright, DEFAULT_BRAND.portal.copyright),
      developerCredit: text(
        portal.developerCredit,
        DEFAULT_BRAND.portal.developerCredit,
      ),
      developerWatermark: text(
        portal.developerWatermark,
        DEFAULT_BRAND.portal.developerWatermark,
      ),
    },
    messaging: {
      emailSenderName: text(
        messaging.emailSenderName,
        DEFAULT_BRAND.messaging.emailSenderName,
      ),
      emailSubjectPrefix: text(
        messaging.emailSubjectPrefix,
        DEFAULT_BRAND.messaging.emailSubjectPrefix,
      ),
      notificationPrefix: text(
        messaging.notificationPrefix,
        DEFAULT_BRAND.messaging.notificationPrefix,
      ),
    },
    assets: {
      logoObject: text(assets.logoObject, DEFAULT_BRAND.assets.logoObject),
      logoFallback: text(assets.logoFallback, DEFAULT_BRAND.assets.logoFallback),
      logoAlt: text(assets.logoAlt, DEFAULT_BRAND.assets.logoAlt),
    },
    meta: {
      source: text(meta.source, DEFAULT_BRAND.meta?.source || "default"),
    },
  };
}
