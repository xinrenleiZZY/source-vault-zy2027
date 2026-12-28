"use client";

import { useEffect, useRef, useState } from "react";
import { ShieldCheck } from "lucide-react";

type RoleTag = {
  id: number;
  name: string;
  role_code?: string | null;
};

const ROLE_TAG_GAP = 6;

function roleTagClass(role: Pick<RoleTag, "role_code">) {
  return `badge max-w-[150px] truncate shrink-0 ${
    role.role_code === "admin" ? "danger" : "primary"
  }`;
}

export default function ResponsiveRoleTags({
  roles,
  emptyLabel = "无角色",
  maxVisible,
}: {
  roles: RoleTag[];
  emptyLabel?: string;
  maxVisible?: number;
}) {
  const hostRef = useRef<HTMLDivElement>(null);
  const measureRef = useRef<HTMLDivElement>(null);
  const [visibleCount, setVisibleCount] = useState(roles.length);
  const fixedVisibleCount =
    maxVisible == null
      ? null
      : Math.min(roles.length, Math.max(1, Math.floor(maxVisible)));

  useEffect(() => {
    const host = hostRef.current;
    const measure = measureRef.current;
    if (!host || !measure) return;
    if (fixedVisibleCount !== null) {
      setVisibleCount(fixedVisibleCount);
      return;
    }

    const recalculate = () => {
      const available = host.clientWidth;
      const tags = Array.from(
        measure.querySelectorAll<HTMLElement>("[data-role-measure]")
      );
      const moreBadge =
        measure.querySelector<HTMLElement>("[data-more-measure]");
      const moreWidth = moreBadge?.offsetWidth || 0;
      let used = 0;
      let count = 0;

      for (let index = 0; index < tags.length; index += 1) {
        const nextUsed =
          used + (count > 0 ? ROLE_TAG_GAP : 0) + tags[index].offsetWidth;
        const remaining = roles.length - index - 1;
        const reserve = remaining > 0 ? ROLE_TAG_GAP + moreWidth : 0;
        if (nextUsed + reserve > available) break;
        used = nextUsed;
        count += 1;
      }

      setVisibleCount(
        roles.length > 0 ? Math.max(1, Math.min(count, roles.length)) : 0
      );
    };

    recalculate();
    if (typeof ResizeObserver === "undefined") return;
    const observer = new ResizeObserver(recalculate);
    observer.observe(host);
    return () => observer.disconnect();
  }, [fixedVisibleCount, roles]);

  if (roles.length === 0) {
    return <span className="badge warn">{emptyLabel}</span>;
  }

  const displayedCount = fixedVisibleCount ?? visibleCount;
  const hiddenRoles = roles.slice(displayedCount);

  return (
    <div ref={hostRef} className="relative w-full min-w-0 overflow-hidden">
      <div
        ref={measureRef}
        aria-hidden
        className="pointer-events-none invisible absolute left-0 top-0 flex w-max items-center"
        style={{ gap: ROLE_TAG_GAP }}
      >
        {roles.map((role) => (
          <span
            key={role.id}
            data-role-measure
            className={roleTagClass(role)}
          >
            <ShieldCheck className="w-3 h-3 inline mr-0.5 shrink-0" />
            {role.name}
          </span>
        ))}
        <span data-more-measure className="badge shrink-0">
          +{roles.length}
        </span>
      </div>
      <div
        className="flex min-w-0 items-center overflow-hidden"
        style={{ gap: ROLE_TAG_GAP }}
      >
        {roles.slice(0, displayedCount).map((role) => (
          <span key={role.id} className={roleTagClass(role)}>
            <ShieldCheck className="w-3 h-3 inline mr-0.5 shrink-0" />
            {role.name}
          </span>
        ))}
        {hiddenRoles.length > 0 ? (
          <span
            className="badge shrink-0"
            title={hiddenRoles
              .map((role) => `${role.name}（${role.role_code}）`)
              .join("、")}
          >
            +{hiddenRoles.length}
          </span>
        ) : null}
      </div>
    </div>
  );
}
