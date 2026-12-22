"use client";

import Link from "next/link";
import { Suspense, useEffect, useMemo, useState } from "react";
import {
  ArrowUpRight,
  Building2,
  CheckCircle2,
  Loader2,
  Play,
  Sparkles,
  TerminalSquare,
} from "lucide-react";
import { useSearchParams } from "next/navigation";

import { api } from "@/lib/api";
import { hasPermission } from "@/lib/auth";
import { usePortalAuth } from "@/components/PortalAuthProvider";
import {
  skillCenterApi,
  skillDeveloper,
  type LaunchResponse,
  type SkillCenterDepartment,
  type SkillCenterRunProfile,
  type SkillCenterSkill,
} from "@/lib/skill-center";
import type { MeResponse } from "@/lib/types";
import SearchInput from "@/components/SearchInput";

export default function SkillLaunchPage() {
  return (
    <Suspense
      fallback={
        <div className="skill-center-page">
          <div className="skill-center-empty">
            <span className="inline-flex items-center gap-2">
              <Loader2 className="h-4 w-4 animate-spin" />
              正在加载快捷启动…
            </span>
          </div>
        </div>
      }
    >
      <SkillLaunchContent />
    </Suspense>
  );
}

function SkillLaunchContent() {
  const { me } = usePortalAuth();
  const searchParams = useSearchParams();
  const requestedSkill = searchParams.get("skill") || "";
  const [skills, setSkills] = useState<SkillCenterSkill[]>([]);
  const [departments, setDepartments] = useState<SkillCenterDepartment[]>([]);
  const [profiles, setProfiles] = useState<SkillCenterRunProfile[]>([]);
  const [selectedId, setSelectedId] = useState("");
  const [query, setQuery] = useState("");
  const [departmentFilter, setDepartmentFilter] = useState("all");
  const [loading, setLoading] = useState(true);
  const [profileLoading, setProfileLoading] = useState(false);
  const [launching, setLaunching] = useState("");
  const [error, setError] = useState<string | null>(null);
  const [success, setSuccess] = useState<LaunchResponse | null>(null);

  useEffect(() => {
    let alive = true;
    void (async () => {
      try {
        const [skillResult, departmentResult] = await Promise.all([
          skillCenterApi.skills(),
          skillCenterApi.departments().catch(() => []),
        ]);
        if (!alive) return;
        setSkills(skillResult);
        setDepartments(departmentResult);
        const matched = skillResult.find(
          (skill) => String(skill.instance_id || skill.id) === requestedSkill
        );
        setSelectedId(
          String(matched?.instance_id || matched?.id || skillResult[0]?.instance_id || skillResult[0]?.id || "")
        );
      } catch (reason) {
        if (alive) {
          setError(reason instanceof Error ? reason.message : "快捷启动加载失败");
        }
      } finally {
        if (alive) setLoading(false);
      }
    })();
    return () => {
      alive = false;
    };
  }, [requestedSkill]);

  const selected = useMemo(
    () =>
      skills.find(
        (skill) => String(skill.instance_id || skill.id) === selectedId
      ) || null,
    [selectedId, skills]
  );

  useEffect(() => {
    if (!selected) {
      setProfiles([]);
      return;
    }
    let alive = true;
    setProfileLoading(true);
    setSuccess(null);
    void (async () => {
      try {
        const result = await skillCenterApi.profiles(selected);
        if (alive) {
          setProfiles(result);
          setError(null);
        }
      } catch (reason) {
        if (alive) {
          setProfiles([]);
          setError(reason instanceof Error ? reason.message : "启动方案加载失败");
        }
      } finally {
        if (alive) setProfileLoading(false);
      }
    })();
    return () => {
      alive = false;
    };
  }, [selected]);

  const departmentName = (skill: SkillCenterSkill): string => {
    const departmentId = Number(skill.department_id || 0);
    const matched = departments.find(
      (department) => Number(department.id) === departmentId
    );
    return (
      matched?.department_name ||
      matched?.name ||
      skill.department_name ||
      "未分配部门"
    );
  };

  const departmentKey = (skill: SkillCenterSkill): string => {
    if (skill.department_id) return `id:${skill.department_id}`;
    const name = departmentName(skill);
    return name === "未分配部门" ? "unassigned" : `name:${name}`;
  };

  const departmentOptions = useMemo(() => {
    const options = new Map<string, { value: string; label: string }>();
    for (const skill of skills) {
      const value = departmentKey(skill);
      if (!options.has(value)) {
        options.set(value, { value, label: departmentName(skill) });
      }
    }
    return Array.from(options.values()).sort((left, right) => {
      if (left.value === "unassigned") return 1;
      if (right.value === "unassigned") return -1;
      return left.label.localeCompare(right.label, "zh-CN");
    });
  }, [departments, skills]);

  const filteredSkills = useMemo(() => {
    const keyword = query.trim().toLowerCase();
    return skills.filter((skill) => {
      if (
        departmentFilter !== "all" &&
        departmentKey(skill) !== departmentFilter
      ) {
        return false;
      }
      if (!keyword) return true;
      return [
        skill.instance_name,
        skill.skill_name,
        skill.instance_code,
        skill.skill_code,
        skill.developer_name,
        skill.developer_username,
        skill.department_name,
        skill.endpoint_name,
      ]
        .filter(Boolean)
        .join(" ")
        .toLowerCase()
        .includes(keyword);
    });
  }, [departmentFilter, departments, query, skills]);

  const groupedSkills = useMemo(() => {
    const groups = new Map<
      string,
      { key: string; name: string; skills: SkillCenterSkill[] }
    >();
    for (const skill of filteredSkills) {
      const key = departmentKey(skill);
      const group = groups.get(key) || {
        key,
        name: departmentName(skill),
        skills: [],
      };
      group.skills.push(skill);
      groups.set(key, group);
    }
    return Array.from(groups.values()).sort((left, right) => {
      if (left.key === "unassigned") return 1;
      if (right.key === "unassigned") return -1;
      return left.name.localeCompare(right.name, "zh-CN");
    });
  }, [departments, filteredSkills]);

  const canLaunch = hasPermission(me?.permissions, "hzx_skill:skill:execute");

  const launch = async (profile: SkillCenterRunProfile) => {
    if (!selected || !canLaunch) return;
    const key = String(profile.id);
    setLaunching(key);
    setSuccess(null);
    setError(null);
    try {
      const result = await skillCenterApi.launch(selected, profile);
      setSuccess(result);
    } catch (reason) {
      setError(reason instanceof Error ? reason.message : "加入运行队列失败");
    } finally {
      setLaunching("");
    }
  };

  const selectedRunNo =
    success?.run_no ||
    success?.run?.run_no ||
    (success?.run_id ? String(success.run_id) : "");

  return (
    <div className="skill-center-page">
      <div className="skill-center-heading">
        <div>
          <div className="skill-center-eyebrow">Quick Launch</div>
          <h1>快捷启动</h1>
          <p>选择 Skill 和已有参数方案，将任务加入 Skill 管理中心运行队列。</p>
        </div>
        <Link href="/app-center/skill-center/logs?tab=runs" className="btn-ghost">
          查看运行记录
          <ArrowUpRight className="h-4 w-4" />
        </Link>
      </div>

      {error ? <div className="skill-center-alert">{error}</div> : null}

      {success ? (
        <div
          className="skill-center-card p-4"
          style={{
            borderColor:
              "color-mix(in srgb, var(--accent-success) 34%, var(--border-color))",
            background:
              "color-mix(in srgb, var(--accent-success) 7%, var(--bg-surface))",
          }}
        >
          <div className="flex flex-wrap items-center justify-between gap-3">
            <div className="flex items-center gap-2 text-sm font-semibold text-[color:var(--text-primary)]">
              <CheckCircle2 className="h-5 w-5 text-[color:var(--accent-success)]" />
              已加入运行队列
              {selectedRunNo ? (
                <span className="font-mono text-xs text-[color:var(--text-muted)]">
                  {selectedRunNo}
                </span>
              ) : null}
            </div>
            <Link
              href="/app-center/skill-center/logs?tab=runs"
              className="btn-primary !px-3 !py-2 text-xs"
            >
              查看运行记录
            </Link>
          </div>
        </div>
      ) : null}

      {loading ? (
        <div className="skill-center-card">
          <div className="skill-center-empty">
            <span className="inline-flex items-center gap-2">
              <Loader2 className="h-4 w-4 animate-spin" />
              正在读取 Skill 与启动方案…
            </span>
          </div>
        </div>
      ) : skills.length === 0 ? (
        <div className="skill-center-card">
          <div className="skill-center-empty">
            当前没有可启动的 Skill。
          </div>
        </div>
      ) : (
        <div className="grid gap-4 xl:grid-cols-[330px_minmax(0,1fr)]">
          <aside className="skill-center-card">
            <div className="skill-center-card-head">
              <div>
                <h2>选择 Skill</h2>
                <p>共 {skills.length} 个已登记 Skill</p>
              </div>
            </div>
            <div className="space-y-2 p-3 pb-0">
              <label className="relative block">
                <Building2 className="pointer-events-none absolute left-3 top-1/2 h-4 w-4 -translate-y-1/2 text-[color:var(--text-muted)]" />
                <select
                  className="select pl-9"
                  value={departmentFilter}
                  onChange={(event) => setDepartmentFilter(event.target.value)}
                >
                  <option value="all">全部部门</option>
                  {departmentOptions.map((department) => (
                    <option value={department.value} key={department.value}>
                      {department.label}
                    </option>
                  ))}
                </select>
              </label>
              <SearchInput
                value={query}
                onValueChange={setQuery}
                placeholder="搜索 Skill"
                aria-label="搜索 Skill"
              />
            </div>
            <div className="skill-center-picker">
              {groupedSkills.map((group) => (
                <section key={group.key} className="mb-3">
                  <div className="mb-1 flex items-center justify-between px-2 py-1">
                    <span className="text-[11px] font-semibold text-[color:var(--text-secondary)]">
                      {group.name}
                    </span>
                    <span className="skill-center-chip">
                      {group.skills.length} 个
                    </span>
                  </div>
                  {group.skills.map((skill) => {
                    const id = String(skill.instance_id || skill.id);
                    return (
                      <button
                        type="button"
                        key={id}
                        className={`skill-center-picker-button ${
                          id === selectedId ? "active" : ""
                        }`}
                        onClick={() => setSelectedId(id)}
                      >
                        <span className="skill-center-picker-mark">
                          <Sparkles className="h-4 w-4" />
                        </span>
                        <span className="min-w-0">
                          <strong>
                            {skill.instance_name ||
                              skill.skill_name ||
                              "未命名 Skill"}
                          </strong>
                          <small>
                            {group.name} ·{" "}
                            {skill.endpoint_name || "终端已移除"}
                          </small>
                          <small>
                            开发人 {skillDeveloper(skill).label}
                          </small>
                        </span>
                        <TerminalSquare className="h-4 w-4 text-[color:var(--text-muted)]" />
                      </button>
                    );
                  })}
                </section>
              ))}
              {!filteredSkills.length ? (
                <div className="skill-center-empty !min-h-32">
                  没有匹配的 Skill
                </div>
              ) : null}
            </div>
          </aside>

          <section className="skill-center-card">
            <div className="skill-center-card-head">
              <div>
                <h2>{selected?.instance_name || selected?.skill_name || "启动方案"}</h2>
                <p>
                  {selected?.description ||
                    "请选择已有参数方案。门户只负责将任务加入运行队列，不提交额外参数。"}
                </p>
              </div>
              <div className="text-right">
                <span className="skill-center-status-pill">
                  v{selected?.version_code || "—"}
                </span>
                <div className="skill-center-muted mt-1">
                  {selected ? departmentName(selected) : "未分配部门"} ·{" "}
                  {selected?.endpoint_name || "终端已移除"}
                </div>
                {selected ? (
                  <div className="skill-center-muted mt-1">
                    开发人 {skillDeveloper(selected).label}
                  </div>
                ) : null}
              </div>
            </div>

            {profileLoading ? (
              <div className="skill-center-empty">
                <span className="inline-flex items-center gap-2">
                  <Loader2 className="h-4 w-4 animate-spin" />
                  正在加载启动方案…
                </span>
              </div>
            ) : profiles.length === 0 ? (
              <div className="skill-center-empty">
                该 Skill 暂无可用参数方案。
              </div>
            ) : (
              <div className="skill-center-profile-grid">
                {profiles.map((profile) => (
                  <article
                    className="skill-center-profile"
                    key={String(profile.id)}
                  >
                    <div>
                      <div className="flex flex-wrap items-center gap-2">
                        <h3>{profile.name || "未命名方案"}</h3>
                        {profile.is_default ? (
                          <span className="skill-center-status-pill primary">
                            默认方案
                          </span>
                        ) : null}
                      </div>
                      <p>
                        方案 ID{" "}
                        <span className="font-mono">{String(profile.id)}</span>
                      </p>
                    </div>
                    <button
                      type="button"
                      className="btn-primary w-full"
                      disabled={!canLaunch || launching === String(profile.id)}
                      onClick={() => void launch(profile)}
                    >
                      {launching === String(profile.id) ? (
                        <Loader2 className="h-4 w-4 animate-spin" />
                      ) : (
                        <Play className="h-4 w-4" />
                      )}
                      {launching === String(profile.id)
                        ? "正在加入队列…"
                        : canLaunch
                        ? "加入运行队列"
                        : "无启动权限"}
                    </button>
                  </article>
                ))}
              </div>
            )}
          </section>
        </div>
      )}
    </div>
  );
}
