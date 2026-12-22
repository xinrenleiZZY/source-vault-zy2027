"use client";

import {
  CalendarDays,
  Cpu,
  Globe2,
  HardDrive,
  MemoryStick,
  Server,
  ShieldCheck,
} from "lucide-react";

import { SITE_PROFILE } from "@/lib/site-profile";
import BrandLogo from "@/components/BrandLogo";
import { useBrand } from "@/components/BrandProvider";

export default function SiteDetailCard({ canViewSpecs = false }: { canViewSpecs?: boolean }) {
  const brand = useBrand();
  return (
    <section className="site-profile-card panel hud" aria-label="站点详情">
      <div className="site-profile-summary">
        <div className="site-profile-logo-wrap">
          <BrandLogo
            className="site-profile-logo"
          />
          <span className="site-profile-online" title="站点运行正常" />
        </div>

        <div className="min-w-0">
          <div className="flex flex-wrap items-center gap-2">
            <h2 className="site-profile-title">{brand.portal.displayName}</h2>
            <span className="badge success">
              <i className="live-dot !h-1.5 !w-1.5" />
              运行中
            </span>
          </div>

          <div className="site-profile-meta">
            <span>
              当前版本
              <strong>{brand.portal.editionLabel}</strong>
            </span>
            <span>
              <CalendarDays className="w-3.5 h-3.5" />
              最近更新日期
              <strong>{SITE_PROFILE.updatedAt}</strong>
            </span>
            <span>
              <Globe2 className="w-3.5 h-3.5" />
              {SITE_PROFILE.address}
            </span>
          </div>
        </div>
      </div>

      {canViewSpecs ? (
        <div className="site-profile-resources">
          <ResourceSpec
            icon={<Cpu className="w-4 h-4" />}
            label="CPU"
            value={SITE_PROFILE.resources.cpu}
            detail="Xeon Platinum 8280"
          />
          <ResourceSpec
            icon={<MemoryStick className="w-4 h-4" />}
            label="内存"
            value={SITE_PROFILE.resources.memory}
            detail="物理内存"
          />
          <ResourceSpec
            icon={<HardDrive className="w-4 h-4" />}
            label="磁盘"
            value={SITE_PROFILE.resources.disk}
            detail="本地存储合计"
          />
        </div>
      ) : (
        <div className="site-resource-locked">
          <ShieldCheck className="h-5 w-5" />
          <div>
            <strong>资源规格未授权</strong>
            <span>需分配“站点资源规格查看”权限后显示</span>
          </div>
        </div>
      )}
    </section>
  );
}

function ResourceSpec({
  icon,
  label,
  value,
  detail,
}: {
  icon: React.ReactNode;
  label: string;
  value: string;
  detail: string;
}) {
  return (
    <div className="site-resource-item">
      <div className="site-resource-icon">{icon}</div>
      <div className="min-w-0">
        <div className="site-resource-label">
          <Server className="w-3 h-3" />
          {label}
        </div>
        <div className="site-resource-value">{value}</div>
        <div className="site-resource-detail" title={detail}>{detail}</div>
      </div>
    </div>
  );
}
