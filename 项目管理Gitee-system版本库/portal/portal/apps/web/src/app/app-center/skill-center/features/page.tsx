"use client";

import Link from "next/link";
import { useEffect, useMemo, useState } from "react";
import {
  ArrowUpRight,
  Blocks,
  ExternalLink,
  Loader2,
  Play,
  Server,
  Sparkles,
} from "lucide-react";

import {
  skillCenterApi,
  runStatus,
  skillDeveloper,
  type SkillCenterSkill,
} from "@/lib/skill-center";
import { hasPermission } from "@/lib/auth";
import { usePortalAuth } from "@/components/PortalAuthProvider";
import { api } from "@/lib/api";
import { formatDateTime, type MeResponse } from "@/lib/types";
import SkillCenterModal from "@/components/skill-center/SkillCenterModal";
import SearchInput from "@/components/SearchInput";

export default function SkillFeaturesPage() {
  const { me } = usePortalAuth();
  const [skills, setSkills] = useState<SkillCenterSkill[]>([]);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState<string | null>(null);
  const [query, setQuery] = useState("");
  const [status, setStatus] = useState("all");
  const [selectedSkill, setSelectedSkill] = useState<SkillCenterSkill | null>(
    null
  );

  useEffect(() => {
    let alive = true;
    void (async () => {
      try {
        const skillResult = await skillCenterApi.skills();
        if (!alive) return;
        setSkills(skillResult);
        setError(null);
      } catch (reason) {
        if (alive) {
          setError(reason instanceof Error ? reason.message : "Skill 列表加载失败");
        }
      } finally {
        if (alive) setLoading(false);
      }
    })();
    return () => {
      alive = false;
    };
  }, []);

  const canLaunch = hasPermission(me?.permissions, "hzx_skill:skill:execute");
  const filtered = useMemo(() => {
    const keyword = query.trim().toLowerCase();
    return skills.filter((skill) => {
      if (status === "enabled" && skill.enabled === false) return false;
      if (status === "disabled" && skill.enabled !== false) return false;
      if (!keyword) return true;
      return [
        skill.instance_name,
        skill.skill_name,
        skill.instance_code,
        skill.skill_code,
        skill.description,
        skill.developer_name,
        skill.developer_username,
        skill.department_name,
        skill.endpoint_name,
        skill.version_code,
        ...(skill.capability_tags || []),
        ...(skill.platforms || []),
      ]
        .filter(Boolean)
        .join(" ")
        .toLowerCase()
        .includes(keyword);
    });
  }, [query, skills, status]);

  const enabledCount = skills.filter((skill) => skill.enabled !== false).length;

  return (
    <div className="skill-center-page">
      <div className="skill-center-heading">
        <div>
          <div className="skill-center-eyebrow">Skill Directory</div>
          <h1>功能列表</h1>
          <p>
            展示全部 {skills.length} 个 Skill，可查看基础信息并进入快捷启动。
          </p>
        </div>
        <Link href="/app-center/skill-center/launch" className="btn-primary">
          <Play className="h-4 w-4" />
          快捷启动
        </Link>
      </div>

      {error ? <div className="skill-center-alert">{error}</div> : null}

      <div className="skill-center-kpi-grid">
        <article className="skill-center-kpi">
          <div>
            <div className="skill-center-kpi-label">Skill 总数</div>
            <div className="skill-center-kpi-value">{skills.length}</div>
            <div className="skill-center-kpi-note">平台已登记的 Skill</div>
          </div>
          <div className="skill-center-kpi-icon">
            <Blocks className="h-5 w-5" />
          </div>
        </article>
        <article className="skill-center-kpi tone-green">
          <div>
            <div className="skill-center-kpi-label">启用中</div>
            <div className="skill-center-kpi-value">{enabledCount}</div>
            <div className="skill-center-kpi-note">当前可运行或可配置的方案</div>
          </div>
          <div className="skill-center-kpi-icon">
            <Sparkles className="h-5 w-5" />
          </div>
        </article>
        <article className="skill-center-kpi tone-violet">
          <div>
            <div className="skill-center-kpi-label">执行终端</div>
            <div className="skill-center-kpi-value">
              {
                new Set(
                  skills
                    .map((skill) => skill.endpoint_name)
                    .filter((value): value is string => Boolean(value))
                ).size
              }
            </div>
            <div className="skill-center-kpi-note">承载 Skill 的终端数量</div>
          </div>
          <div className="skill-center-kpi-icon">
            <Server className="h-5 w-5" />
          </div>
        </article>
        <article className="skill-center-kpi tone-amber">
          <div>
            <div className="skill-center-kpi-label">启动权限</div>
            <div className="skill-center-kpi-value">{canLaunch ? "可用" : "只读"}</div>
            <div className="skill-center-kpi-note">由 Skill 管理中心权限点控制</div>
          </div>
          <div className="skill-center-kpi-icon">
            <Play className="h-5 w-5" />
          </div>
        </article>
      </div>

      <div className="skill-center-toolbar">
        <label className="skill-center-field grow">
          <span>搜索</span>
          <SearchInput
            value={query}
            onValueChange={setQuery}
            placeholder="Skill 名称、编码、部门、终端或标签"
            aria-label="搜索 Skill 功能"
          />
        </label>
        <label className="skill-center-field">
          <span>状态</span>
          <select
            className="select"
            value={status}
            onChange={(event) => setStatus(event.target.value)}
          >
            <option value="all">全部</option>
            <option value="enabled">启用中</option>
            <option value="disabled">已停用</option>
          </select>
        </label>
      </div>

      <div className="skill-center-table-wrap">
        <table className="skill-center-table">
          <thead>
            <tr>
              <th>Skill</th>
              <th>部门 / 终端</th>
              <th>开发人</th>
              <th>版本</th>
              <th>状态</th>
              <th>最近运行</th>
              <th>能力标签</th>
              <th className="text-right">操作</th>
            </tr>
          </thead>
          <tbody>
            {loading ? (
              <tr>
                <td colSpan={8}>
                  <div className="skill-center-empty">
                    <span className="inline-flex items-center gap-2">
                      <Loader2 className="h-4 w-4 animate-spin" />
                      正在加载 Skill 信息…
                    </span>
                  </div>
                </td>
              </tr>
            ) : filtered.length === 0 ? (
              <tr>
                <td colSpan={8}>
                  <div className="skill-center-empty">
                    {query || status !== "all"
                      ? "没有匹配的 Skill"
                      : "暂无已登记的 Skill"}
                  </div>
                </td>
              </tr>
            ) : (
              filtered.map((skill) => {
                const statusMeta = runStatus(skill.last_status);
                const developer = skillDeveloper(skill);
                return (
                  <tr
                    key={skill.instance_id || skill.id}
                    className="cursor-pointer"
                    onClick={() => setSelectedSkill(skill)}
                  >
                    <td>
                      <div className="skill-center-primary-cell">
                        {skill.instance_name || skill.skill_name || "未命名 Skill"}
                      </div>
                      <div className="skill-center-muted mt-1 font-mono">
                        {skill.instance_code ||
                          skill.skill_code ||
                          `ID ${skill.instance_id || skill.id}`}
                      </div>
                      {skill.description ? (
                        <div
                          className="skill-center-muted mt-1 max-w-[360px] truncate"
                          title={skill.description}
                        >
                          {skill.description}
                        </div>
                      ) : null}
                    </td>
                    <td>
                      <div>{skill.department_name || "未分配部门"}</div>
                      <div className="skill-center-muted mt-1">
                        {skill.endpoint_name || "终端已移除"}
                      </div>
                    </td>
                    <td>
                      <div className="skill-center-primary-cell">
                        {developer.name || developer.username || "—"}
                      </div>
                      {developer.name &&
                      developer.username &&
                      developer.name !== developer.username ? (
                        <div className="skill-center-muted mt-1 font-mono">
                          {developer.username}
                        </div>
                      ) : null}
                    </td>
                    <td className="font-mono">{skill.version_code || "—"}</td>
                    <td>
                      <span
                        className={`skill-center-status-pill ${
                          skill.enabled === false ? "" : "success"
                        }`}
                      >
                        {skill.enabled === false ? "已停用" : "启用中"}
                      </span>
                    </td>
                    <td>
                      <span
                        className={`skill-center-status-pill ${statusMeta.className}`}
                      >
                        {statusMeta.label}
                      </span>
                      <div className="skill-center-muted mt-1">
                        {skill.last_run_at
                          ? formatDateTime(skill.last_run_at)
                          : "尚未运行"}
                      </div>
                    </td>
                    <td>
                      <div className="skill-center-chip-row">
                        {(skill.capability_tags || [])
                          .slice(0, 3)
                          .map((tag) => (
                            <span className="skill-center-chip" key={tag}>
                              {tag}
                            </span>
                          ))}
                        {!(skill.capability_tags || []).length ? (
                          <span className="skill-center-muted">—</span>
                        ) : null}
                      </div>
                    </td>
                    <td className="text-right">
                      <Link
                        href={`/app-center/skill-center/launch?skill=${
                          skill.instance_id || skill.id
                        }`}
                        className="btn-ghost !inline-flex !px-3 !py-1.5 text-xs"
                        onClick={(event) => event.stopPropagation()}
                      >
                        {canLaunch ? "去启动" : "查看"}
                        <ArrowUpRight className="h-3.5 w-3.5" />
                      </Link>
                    </td>
                  </tr>
                );
              })
            )}
          </tbody>
        </table>
      </div>
      {selectedSkill ? (
        <SkillDetailModal
          skill={selectedSkill}
          canLaunch={canLaunch}
          onClose={() => setSelectedSkill(null)}
        />
      ) : null}
    </div>
  );
}

function SkillDetailModal({
  skill,
  canLaunch,
  onClose,
}: {
  skill: SkillCenterSkill;
  canLaunch: boolean;
  onClose: () => void;
}) {
  const developer = skillDeveloper(skill);
  const statusMeta = runStatus(skill.last_status);
  const instanceId = skill.instance_id || skill.id;
  return (
    <SkillCenterModal
      title={`Skill 详情 · ${skill.instance_name || skill.skill_name || "未命名 Skill"}`}
      onClose={onClose}
      wide
    >
      <div className="skill-center-detail-grid">
        <DetailItem
          label="Skill 编码"
          value={skill.instance_code || skill.skill_code || "—"}
        />
        <DetailItem label="开发人" value={developer.label} />
        <DetailItem
          label="所属部门"
          value={skill.department_name || "未分配部门"}
        />
        <DetailItem label="执行终端" value={skill.endpoint_name || "终端已移除"} />
        <DetailItem label="当前版本" value={skill.version_code || "—"} />
        <DetailItem
          label="启用状态"
          value={skill.enabled === false ? "已停用" : "启用中"}
        />
        <DetailItem label="最近状态" value={statusMeta.label} />
        <DetailItem
          label="最近运行"
          value={
            skill.last_run_at ? formatDateTime(skill.last_run_at, { seconds: true }) : "尚未运行"
          }
        />
      </div>
      <div className="grid gap-4 px-5 pb-5">
        <section>
          <h3 className="mb-2 text-xs font-semibold text-[color:var(--text-secondary)]">
            功能说明
          </h3>
          <p className="rounded-xl border border-[color:var(--border-color)] bg-[color:var(--bg-surface-2)] px-4 py-3 text-sm leading-6 text-[color:var(--text-secondary)]">
            {skill.description || "暂无功能说明"}
          </p>
        </section>
        <div className="grid gap-3 sm:grid-cols-2">
          <TagGroup title="能力标签" values={skill.capability_tags || []} />
          <TagGroup title="平台" values={skill.platforms || []} />
        </div>
        <div className="flex flex-wrap justify-end gap-2 border-t border-[color:var(--border-color)] pt-4">
          {skill.last_run_id ? (
            <Link
              href={`/app-center/skill-center/logs?tab=runs&run=${skill.last_run_id}`}
              className="btn-ghost"
              onClick={onClose}
            >
              查看最近日志
            </Link>
          ) : null}
          <Link
            href={`/app-center/skill-center/launch?skill=${instanceId}`}
            className="btn-primary"
            onClick={onClose}
          >
            {canLaunch ? "快捷启动" : "查看启动方案"}
            <ExternalLink className="h-4 w-4" />
          </Link>
        </div>
      </div>
    </SkillCenterModal>
  );
}

function TagGroup({ title, values }: { title: string; values: string[] }) {
  return (
    <section>
      <h3 className="mb-2 text-xs font-semibold text-[color:var(--text-secondary)]">
        {title}
      </h3>
      <div className="skill-center-chip-row">
        {values.length ? (
          values.map((value) => (
            <span className="skill-center-chip" key={value}>
              {value}
            </span>
          ))
        ) : (
          <span className="skill-center-muted">—</span>
        )}
      </div>
    </section>
  );
}

function DetailItem({ label, value }: { label: string; value: string }) {
  return (
    <div className="skill-center-detail-item">
      <span>{label}</span>
      <strong>{value}</strong>
    </div>
  );
}
