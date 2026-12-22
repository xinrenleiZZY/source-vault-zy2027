"use client";

import { useEffect, useMemo, useState } from "react";
import { Blocks, Loader2, Search } from "lucide-react";

import AppCard from "@/components/AppCard";
import SearchInput from "@/components/SearchInput";
import { api } from "@/lib/api";
import type { AppInfo, FavoriteIds } from "@/lib/types";

type AppFilter = "all" | "favorites" | "recent" | `category:${string}`;

const PREFERRED_CATEGORIES = ["办公", "数据", "AI", "运维"];

export default function AppListPage() {
  const [apps, setApps] = useState<AppInfo[]>([]);
  const [favoriteIds, setFavoriteIds] = useState<Set<number>>(new Set());
  const [loading, setLoading] = useState(true);
  const [q, setQ] = useState("");
  const [activeFilter, setActiveFilter] = useState<AppFilter>("all");

  useEffect(() => {
    let alive = true;
    const load = async (silent = false) => {
      if (!silent) setLoading(true);
      try {
        const [items, favorites] = await Promise.all([
          api.get<AppInfo[]>("/api/apps"),
          api.get<FavoriteIds>("/api/favorites"),
        ]);
        if (!alive) return;
        setApps(items);
        setFavoriteIds(new Set(favorites.app_ids));
      } finally {
        if (alive) setLoading(false);
      }
    };
    void load();
    const timer = window.setInterval(() => void load(true), 60_000);
    return () => {
      alive = false;
      window.clearInterval(timer);
    };
  }, []);

  const categories = useMemo(() => {
    const values = Array.from(
      new Set(
        apps
          .map((app) => (app.category || "").trim())
          .filter(Boolean)
      )
    );
    return values.sort((left, right) => {
      const leftIndex = PREFERRED_CATEGORIES.indexOf(left);
      const rightIndex = PREFERRED_CATEGORIES.indexOf(right);
      if (leftIndex !== -1 || rightIndex !== -1) {
        return (
          (leftIndex === -1 ? PREFERRED_CATEGORIES.length : leftIndex) -
          (rightIndex === -1 ? PREFERRED_CATEGORIES.length : rightIndex)
        );
      }
      return left.localeCompare(right, "zh-CN");
    });
  }, [apps]);

  const categoryCounts = useMemo(() => {
    const counts = new Map<string, number>();
    for (const app of apps) {
      const category = (app.category || "").trim();
      if (category) counts.set(category, (counts.get(category) || 0) + 1);
    }
    return counts;
  }, [apps]);

  const filteredApps = useMemo(() => {
    const keyword = q.trim().toLowerCase();
    let result = apps.filter((app) => {
      const matchesSearch =
        !keyword ||
        app.name.toLowerCase().includes(keyword) ||
        (app.description || "").toLowerCase().includes(keyword) ||
        (app.category || "").toLowerCase().includes(keyword) ||
        (app.app_code || "").toLowerCase().includes(keyword);
      if (!matchesSearch) return false;
      if (activeFilter === "favorites") return favoriteIds.has(app.id);
      if (activeFilter === "recent") return Boolean(app.last_accessed_at);
      if (activeFilter.startsWith("category:")) {
        return app.category === activeFilter.slice("category:".length);
      }
      return true;
    });
    if (activeFilter === "recent") {
      result = result.slice().sort((left, right) => {
        const leftTime = left.last_accessed_at
          ? Date.parse(left.last_accessed_at)
          : 0;
        const rightTime = right.last_accessed_at
          ? Date.parse(right.last_accessed_at)
          : 0;
        return rightTime - leftTime;
      });
    }
    return result;
  }, [activeFilter, apps, favoriteIds, q]);

  const filterButton = (
    key: AppFilter,
    label: string,
    count?: number
  ) => (
    <button
      key={key}
      type="button"
      className={`app-filter-chip ${activeFilter === key ? "is-active" : ""}`}
      aria-pressed={activeFilter === key}
      onClick={() => setActiveFilter(key)}
    >
      {label}
      {count != null ? <span>{count}</span> : null}
    </button>
  );

  return (
    <div className="space-y-4 animate-fade-in">
      <div className="app-list-header">
        <div>
          <h1 className="page-title">应用列表</h1>
          <div className="page-subtitle">
            快速进入已授权应用，收藏应用会同步展示在仪表盘。共{" "}
            <b>{apps.length}</b> 个。
          </div>
        </div>
        <SearchInput
          value={q}
          onValueChange={setQ}
          containerClassName="app-list-search"
          placeholder="搜索应用名称 / 分类 / 描述"
          aria-label="搜索应用"
        />
      </div>

      <div className="app-filter-bar">
        <div className="app-filter-scroll">
          {filterButton("all", "全部", apps.length)}
          {filterButton("favorites", "收藏", favoriteIds.size)}
          {filterButton(
            "recent",
            "最近使用",
            apps.filter((app) => Boolean(app.last_accessed_at)).length
          )}
          {categories.map((category) =>
            filterButton(
              `category:${category}`,
              category,
              categoryCounts.get(category) || 0
            )
          )}
        </div>
      </div>

      {loading ? (
        <div className="panel p-10 hud flex flex-col items-center gap-2" style={{ color: "var(--text-muted)" }}>
          <Loader2 className="w-5 h-5 animate-spin" /> 正在加载…
        </div>
      ) : apps.length === 0 ? (
        <div className="panel p-10 hud text-center" style={{ color: "var(--text-muted)" }}>
          <Blocks className="w-9 h-9 mx-auto mb-2 opacity-50" />
          <div>暂无可用应用</div>
        </div>
      ) : filteredApps.length === 0 ? (
        <div className="panel p-10 hud text-center" style={{ color: "var(--text-muted)" }}>
          <Search className="w-9 h-9 mx-auto mb-2 opacity-50" />
          <div>没有匹配的应用</div>
        </div>
      ) : (
        <div className="app-launcher-grid">
          {filteredApps.map((app) => (
            <AppCard
              key={app.id}
              app={app}
              isFavorite={favoriteIds.has(app.id)}
              onFavoriteChange={(favorite) => {
                setFavoriteIds((current) => {
                  const next = new Set(current);
                  if (favorite) next.add(app.id);
                  else next.delete(app.id);
                  return next;
                });
              }}
            />
          ))}
        </div>
      )}
    </div>
  );
}
