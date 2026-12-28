"use client";

import { useEffect, useState } from "react";
import {
  Archive,
  BellRing,
  Check,
  CheckCircle2,
  Eye,
  FileText,
  FolderOpen,
  Loader2,
  Megaphone,
  RotateCcw,
  Save,
  Search,
  Send,
  Users,
  X,
  XCircle,
} from "lucide-react";

import { usePortalAuth } from "@/components/PortalAuthProvider";
import { api, HttpError } from "@/lib/api";
import { formatDateTime } from "@/lib/types";

import styles from "./announcements.module.css";

type AnnouncementType = "info" | "success" | "warning" | "error";
type AudienceType = "tenant_members" | "users";
type TypeFilter = "all" | AnnouncementType;

interface UserOption {
  /** Compatibility legacy ID. Announcement delivery must use uid. */
  id: number;
  uid: number;
  username: string;
  display_name?: string | null;
}

interface SentAnnouncement {
  id: number;
  title: string;
  content?: string | null;
  type: AnnouncementType;
  href?: string | null;
  audience_type: AudienceType;
  user_uids?: number[];
  status: string;
  recipient_count: number;
  sync_feishu: boolean;
  feishu_sent_count: number;
  feishu_unbound_count: number;
  feishu_failed_count: number;
  created_by?: number | null;
  created_at: string;
  sent_at?: string | null;
}

interface AnnouncementDraft {
  id: number;
  title: string;
  content?: string | null;
  type: AnnouncementType;
  href?: string | null;
  audience_type: AudienceType;
  user_uids: number[];
  sync_feishu: boolean;
  status: string;
  created_at: string;
  updated_at: string;
}

const TYPE_LABELS: Record<AnnouncementType, string> = {
  info: "信息",
  success: "成功",
  warning: "警告",
  error: "紧急",
};

function validateHref(value: string): string | null {
  const href = value.trim();
  if (!href) return null;
  if (href.startsWith("/") && !href.startsWith("//")) return null;
  if (/^https?:\/\/\S+$/i.test(href)) return null;
  return "请输入站内相对路径（/xxx）或以 http://、https:// 开头的链接";
}

function relativeTime(value: string): string {
  const date = new Date(value);
  if (Number.isNaN(date.getTime())) return value;
  const diffMs = Date.now() - date.getTime();
  if (diffMs >= 0 && diffMs < 60_000) return "刚刚";
  if (diffMs >= 0 && diffMs < 3_600_000) {
    return `${Math.max(1, Math.floor(diffMs / 60_000))} 分钟前`;
  }
  if (diffMs >= 0 && diffMs < 86_400_000) {
    return `${Math.floor(diffMs / 3_600_000)} 小时前`;
  }
  if (diffMs >= 0 && diffMs < 172_800_000) {
    return `昨天 ${date.toLocaleTimeString("zh-CN", {
      hour: "2-digit",
      minute: "2-digit",
      hour12: false,
    })}`;
  }
  return date.toLocaleDateString("zh-CN", {
    month: "2-digit",
    day: "2-digit",
  });
}

export default function AnnouncementsPage() {
  const { refresh: refreshPortalContext } = usePortalAuth();
  const [title, setTitle] = useState("");
  const [content, setContent] = useState("");
  const [type, setType] = useState<AnnouncementType>("info");
  const [href, setHref] = useState("");
  const [audienceType, setAudienceType] =
    useState<AudienceType>("tenant_members");
  const [userUids, setUserUids] = useState<Set<number>>(new Set());
  const [userSearch, setUserSearch] = useState("");
  const [syncFeishu, setSyncFeishu] = useState(false);
  const [draftId, setDraftId] = useState<number | null>(null);
  const [users, setUsers] = useState<UserOption[]>([]);
  const [items, setItems] = useState<SentAnnouncement[]>([]);
  const [drafts, setDrafts] = useState<AnnouncementDraft[]>([]);
  const [recordSearch, setRecordSearch] = useState("");
  const [typeFilter, setTypeFilter] = useState<TypeFilter>("all");
  const [loading, setLoading] = useState(true);
  const [sending, setSending] = useState(false);
  const [savingDraft, setSavingDraft] = useState(false);
  const [archivingId, setArchivingId] = useState<number | null>(null);
  const [draftBoxOpen, setDraftBoxOpen] = useState(false);
  const [previewOpen, setPreviewOpen] = useState(false);
  const [viewing, setViewing] = useState<SentAnnouncement | null>(null);
  const [message, setMessage] = useState<{
    kind: "ok" | "error";
    text: string;
  } | null>(null);

  const hrefError = validateHref(href);
  const selectedUsers = users.filter((user) => userUids.has(user.uid));
  const visibleUsers = users.filter((user) => {
    const keyword = userSearch.trim().toLowerCase();
    if (!keyword) return true;
    return (
      user.username.toLowerCase().includes(keyword) ||
      (user.display_name || "").toLowerCase().includes(keyword)
    );
  });
  const filteredItems = items.filter((item) => {
    const matchesTitle =
      !recordSearch.trim() ||
      item.title.toLowerCase().includes(recordSearch.trim().toLowerCase());
    const matchesType = typeFilter === "all" || item.type === typeFilter;
    return matchesTitle && matchesType;
  });

  const load = async () => {
    setLoading(true);
    try {
      const [sent, draftResult, userList] = await Promise.all([
        api.get<{ items: SentAnnouncement[] }>(
          "/api/v1/iam/notifications/sent"
        ),
        api.get<{ items: AnnouncementDraft[] }>(
          "/api/v1/iam/notifications/drafts"
        ),
        api.get<{ items: UserOption[] }>("/api/v1/iam/users?page_size=200"),
      ]);
      setItems(sent.items || []);
      setDrafts(draftResult.items || []);
      setUsers(userList.items || []);
    } catch (error) {
      setMessage({
        kind: "error",
        text:
          error instanceof HttpError ? error.message : "读取公告记录失败",
      });
    } finally {
      setLoading(false);
    }
  };

  useEffect(() => {
    void load();
  }, []);

  useEffect(() => {
    if (!message) return;
    const timer = window.setTimeout(
      () => setMessage(null),
      message.kind === "error" ? 6000 : 3600
    );
    return () => window.clearTimeout(timer);
  }, [message]);

  const resetForm = () => {
    setTitle("");
    setContent("");
    setType("info");
    setHref("");
    setAudienceType("tenant_members");
    setUserUids(new Set());
    setUserSearch("");
    setSyncFeishu(false);
    setDraftId(null);
  };

  const validateTarget = () => {
    if (audienceType === "users" && userUids.size === 0) {
      setMessage({ kind: "error", text: "请至少选择一个接收账号" });
      return false;
    }
    return true;
  };

  const payload = () => ({
    title: title.trim(),
    content: content.trim() || null,
    type,
    href: href.trim() || null,
    audience_type: audienceType,
    user_uids: audienceType === "users" ? Array.from(userUids) : [],
    sync_feishu: syncFeishu,
  });

  const submit = async (event: React.FormEvent) => {
    event.preventDefault();
    if (!title.trim()) {
      setMessage({ kind: "error", text: "请填写公告标题" });
      return;
    }
    if (hrefError) {
      setMessage({ kind: "error", text: hrefError });
      return;
    }
    if (!validateTarget()) return;
    setSending(true);
    setMessage(null);
    try {
      const result = await api.post<{
        recipient_count: number;
        sync_feishu: boolean;
        feishu_sent_count: number;
        feishu_unbound_count: number;
        feishu_failed_count: number;
        already_sent: boolean;
      }>("/api/v1/iam/notifications/send", {
        ...payload(),
        draft_id: draftId,
      });
      resetForm();
      const feishuSummary =
        result.sync_feishu && !result.already_sent
          ? `；飞书成功 ${result.feishu_sent_count}，无可用通道跳过 ${result.feishu_unbound_count}，失败 ${result.feishu_failed_count}`
          : "";
      setMessage({
        kind: "ok",
        text: result.already_sent
          ? "该草稿此前已成功发送，本次未重复发送"
          : `公告已发送到 ${result.recipient_count} 个站内账号${feishuSummary}`,
      });
      await Promise.all([load(), refreshPortalContext()]);
    } catch (error) {
      setMessage({
        kind: "error",
        text: error instanceof HttpError ? error.message : "公告发送失败",
      });
    } finally {
      setSending(false);
    }
  };

  const saveDraft = async () => {
    if (
      !title.trim() &&
      !content.trim() &&
      !href.trim() &&
      userUids.size === 0
    ) {
      setMessage({ kind: "error", text: "请先填写公告内容再保存草稿" });
      return;
    }
    if (hrefError) {
      setMessage({ kind: "error", text: hrefError });
      return;
    }
    setSavingDraft(true);
    setMessage(null);
    try {
      const result =
        draftId === null
          ? await api.post<AnnouncementDraft>(
              "/api/v1/iam/notifications/drafts",
              payload()
            )
          : await api.put<AnnouncementDraft>(
              `/api/v1/iam/notifications/drafts/${draftId}`,
              payload()
            );
      setDraftId(result.id);
      setMessage({
        kind: "ok",
        text: title.trim() ? "草稿已保存" : "未命名草稿已保存",
      });
      await load();
    } catch (error) {
      setMessage({
        kind: "error",
        text: error instanceof HttpError ? error.message : "草稿保存失败",
      });
    } finally {
      setSavingDraft(false);
    }
  };

  const applyDraft = (draft: AnnouncementDraft) => {
    setTitle(draft.title || "");
    setContent(draft.content || "");
    setType(draft.type);
    setHref(draft.href || "");
    setAudienceType(draft.audience_type);
    setUserUids(new Set(draft.user_uids || []));
    setSyncFeishu(Boolean(draft.sync_feishu));
    setDraftId(draft.id);
    setDraftBoxOpen(false);
    setMessage({
      kind: "ok",
      text: `已套用草稿${draft.title ? `「${draft.title}」` : ""}`,
    });
    window.scrollTo({ top: 0, behavior: "smooth" });
  };

  const reuseSent = (item: SentAnnouncement) => {
    setTitle(item.title);
    setContent(item.content || "");
    setType(item.type);
    setHref(item.href || "");
    setAudienceType(item.audience_type);
    setUserUids(new Set(item.user_uids || []));
    setSyncFeishu(Boolean(item.sync_feishu));
    setDraftId(null);
    setViewing(null);
    setMessage({
      kind: "ok",
      text: `已将「${item.title}」载入编辑区，请确认后发送`,
    });
    window.scrollTo({ top: 0, behavior: "smooth" });
  };

  const archiveSent = async (item: SentAnnouncement) => {
    setArchivingId(item.id);
    setMessage(null);
    try {
      await api.post(
        `/api/v1/iam/notifications/sent/${item.id}/archive`
      );
      setMessage({ kind: "ok", text: "公告已归档" });
      await load();
    } catch (error) {
      setMessage({
        kind: "error",
        text: error instanceof HttpError ? error.message : "公告归档失败",
      });
    } finally {
      setArchivingId(null);
    }
  };

  const creatorName = (uid?: number | null) => {
    if (!uid) return "系统";
    const user = users.find((item) => item.uid === uid);
    return user?.display_name || user?.username || `用户 #${uid}`;
  };

  const targetDescription = (item: SentAnnouncement) => {
    if (item.audience_type === "tenant_members") return "当前租户人员";
    const names = (item.user_uids || [])
      .map((uid) => {
        const user = users.find((option) => option.uid === uid);
        return user?.display_name || user?.username;
      })
      .filter(Boolean) as string[];
    if (!names.length) return "指定账号";
    const preview = names.slice(0, 2).join("、");
    return `指定账号 · ${preview}${names.length > 2 ? ` +${names.length - 2}` : ""}`;
  };

  const toggleUser = (uid: number) => {
    setUserUids((current) => {
      const next = new Set(current);
      if (next.has(uid)) next.delete(uid);
      else next.add(uid);
      return next;
    });
  };

  return (
    <div className={`${styles.page} space-y-0 animate-fade-in`}>
      <header className={styles.pageHead}>
        <div>
          <h1>通知公告</h1>
          <p>统一管理公告发布、飞书同步与历史投递记录。</p>
        </div>
      </header>

      <div className={styles.layout}>
        <section className={styles.card}>
          <div className={styles.composerHead}>
            <div className={styles.composerTitle}>
              <Megaphone size={19} />
              <span>发送公告</span>
              {draftId !== null ? (
                <span className={styles.countBadge}>草稿</span>
              ) : null}
            </div>
            <button
              type="button"
              className={styles.draftButton}
              onClick={() => setDraftBoxOpen(true)}
            >
              <FolderOpen size={15} />
              草稿箱
              <span className={styles.countBadge}>{drafts.length}</span>
            </button>
          </div>

          <form className={styles.form} onSubmit={submit}>
            <div className={styles.formBody}>
              <div className={styles.group}>
                <div className={styles.groupTitle}>基础信息</div>
                <div className={styles.field}>
                  <div className={styles.labelRow}>
                    <label className={styles.label} htmlFor="announcement-title">
                      公告标题<span className={styles.required}>*</span>
                    </label>
                    <span className={styles.counter}>{title.length}/50</span>
                  </div>
                  <input
                    id="announcement-title"
                    className={styles.input}
                    maxLength={50}
                    value={title}
                    onChange={(event) => setTitle(event.target.value)}
                    placeholder="输入清晰、简短的公告标题"
                  />
                </div>

                <div className={`${styles.field} ${styles.twoColumns}`}>
                  <div>
                    <div className={styles.labelRow}>
                      <label className={styles.label} htmlFor="announcement-type">
                        通知类型<span className={styles.required}>*</span>
                      </label>
                    </div>
                    <select
                      id="announcement-type"
                      className={styles.input}
                      value={type}
                      onChange={(event) =>
                        setType(event.target.value as AnnouncementType)
                      }
                    >
                      <option value="info">信息</option>
                      <option value="success">成功</option>
                      <option value="warning">警告</option>
                      <option value="error">紧急</option>
                    </select>
                  </div>
                  <div>
                    <div className={styles.labelRow}>
                      <label className={styles.label} htmlFor="announcement-href">
                        详情链接
                        <span className={styles.optional}>可选</span>
                      </label>
                    </div>
                    <input
                      id="announcement-href"
                      className={`${styles.input} ${
                        hrefError ? styles.isInvalid : ""
                      }`}
                      maxLength={1000}
                      value={href}
                      onChange={(event) => setHref(event.target.value)}
                      placeholder="/dashboard、http://... 或 https://..."
                    />
                    {hrefError ? (
                      <div className={styles.errorText}>{hrefError}</div>
                    ) : (
                      <div className={styles.hint}>
                        支持站内相对路径、HTTP 或 HTTPS 链接
                      </div>
                    )}
                  </div>
                </div>

                <div className={styles.field}>
                  <div className={styles.labelRow}>
                    <label className={styles.label} htmlFor="announcement-content">
                      公告内容<span className={styles.optional}>可选</span>
                    </label>
                    <span className={styles.counter}>{content.length}/1000</span>
                  </div>
                  <textarea
                    id="announcement-content"
                    className={styles.textarea}
                    rows={4}
                    maxLength={1000}
                    value={content}
                    onChange={(event) => setContent(event.target.value)}
                    placeholder="填写公告正文，可使用换行分段"
                  />
                  <div className={styles.hint}>
                    公告会进入站内通知中心；勾选“同步飞书”后可同步私聊提醒。
                  </div>
                </div>
              </div>

              <div className={styles.group}>
                <div className={styles.groupTitle}>投递范围</div>
                <div className={styles.audienceGrid}>
                  <button
                    type="button"
                    className={`${styles.audienceChoice} ${
                      audienceType === "tenant_members" ? styles.isSelected : ""
                    }`}
                    onClick={() => setAudienceType("tenant_members")}
                  >
                    <span className={styles.choiceIcon}>
                      <Users size={17} />
                    </span>
                    <span>
                      <span className={styles.choiceTitle}>当前租户人员</span>
                      <span className={styles.choiceDesc}>
                        员工、访客、供应商；系统账号不接收
                      </span>
                    </span>
                    <span className={styles.choiceCheck}>
                      <Check size={11} strokeWidth={3} />
                    </span>
                  </button>
                  <button
                    type="button"
                    className={`${styles.audienceChoice} ${
                      audienceType === "users" ? styles.isSelected : ""
                    }`}
                    onClick={() => setAudienceType("users")}
                  >
                    <span className={styles.choiceIcon}>
                      <BellRing size={17} />
                    </span>
                    <span>
                      <span className={styles.choiceTitle}>指定账号</span>
                      <span className={styles.choiceDesc}>
                        只发送给下方勾选的门户账号
                      </span>
                    </span>
                    <span className={styles.choiceCheck}>
                      <Check size={11} strokeWidth={3} />
                    </span>
                  </button>
                </div>

                {audienceType === "users" ? (
                  <div className={styles.userPicker}>
                    <div className={styles.chips}>
                      {selectedUsers.length ? (
                        selectedUsers.map((user) => (
                          <span key={user.uid} className={styles.chip}>
                            {user.display_name || user.username}
                            <button
                              type="button"
                              aria-label={`移除 ${user.username}`}
                              onClick={() => toggleUser(user.uid)}
                            >
                              <X size={11} />
                            </button>
                          </span>
                        ))
                      ) : (
                        <span className={styles.chipPlaceholder}>
                          请从下方选择至少一个接收账号
                        </span>
                      )}
                    </div>
                    <div className={styles.userSearch}>
                      <Search size={14} />
                      <input
                        value={userSearch}
                        onChange={(event) => setUserSearch(event.target.value)}
                        placeholder="搜索姓名或账号"
                      />
                    </div>
                    <div className={styles.userOptions}>
                      {visibleUsers.map((user) => (
                        <label key={user.uid} className={styles.userOption}>
                          <input
                            type="checkbox"
                            checked={userUids.has(user.uid)}
                            onChange={() => toggleUser(user.uid)}
                          />
                          <span>{user.display_name || user.username}</span>
                          <small>@{user.username}</small>
                        </label>
                      ))}
                    </div>
                  </div>
                ) : null}
              </div>

              <div className={styles.group}>
                <div className={styles.groupTitle}>同步渠道</div>
                <label
                  className={`${styles.syncRow} ${
                    syncFeishu ? styles.isSelected : ""
                  }`}
                >
                  <input
                    type="checkbox"
                    checked={syncFeishu}
                    onChange={(event) => setSyncFeishu(event.target.checked)}
                  />
                  <span>
                    <strong>同步飞书</strong>
                    <small>
                      优先使用飞书通知绑定，缺失时回退到员工信息对应的公司考勤机器人；两者都没有才跳过。
                    </small>
                  </span>
                </label>
              </div>
            </div>

            <div className={styles.stickyActions}>
              <button
                type="button"
                className={styles.previewButton}
                onClick={() => setPreviewOpen(true)}
              >
                <Eye size={15} />
                预览
              </button>
              <div className={styles.actionGroup}>
                <button
                  type="button"
                  className={styles.draftSaveButton}
                  disabled={savingDraft || sending}
                  onClick={() => void saveDraft()}
                >
                  {savingDraft ? (
                    <Loader2 size={15} className="animate-spin" />
                  ) : (
                    <Save size={15} />
                  )}
                  {savingDraft ? "保存中…" : "保存草稿"}
                </button>
                <button
                  type="submit"
                  className={styles.sendButton}
                  disabled={sending || savingDraft}
                >
                  {sending ? (
                    <Loader2 size={15} className="animate-spin" />
                  ) : (
                    <Send size={15} />
                  )}
                  {sending ? "发送中…" : "发送公告"}
                </button>
              </div>
            </div>
          </form>
        </section>

        <section className={styles.card}>
          <div className={styles.recordsHead}>
            <div className={styles.composerTitle}>
              <FileText size={18} />
              <span>最近发送记录</span>
            </div>
            <span className={styles.counter}>{filteredItems.length} 条</span>
          </div>
          <div className={styles.recordsToolbar}>
            <label className={styles.searchBox}>
              <Search size={14} />
              <input
                value={recordSearch}
                onChange={(event) => setRecordSearch(event.target.value)}
                placeholder="搜索公告标题"
              />
            </label>
            <select
              className={styles.toolbarSelect}
              value={typeFilter}
              onChange={(event) =>
                setTypeFilter(event.target.value as TypeFilter)
              }
              aria-label="按公告类型筛选"
            >
              <option value="all">全部类型</option>
              <option value="info">信息</option>
              <option value="success">成功</option>
              <option value="warning">警告</option>
              <option value="error">紧急</option>
            </select>
          </div>

          <div className={styles.recordList}>
            {loading ? (
              <div className={styles.emptyState}>
                <Loader2 size={24} className="animate-spin" />
                <strong>正在读取发送记录</strong>
              </div>
            ) : items.length === 0 ? (
              <div className={styles.emptyState}>
                <span className={styles.emptyIcon}>
                  <Megaphone size={23} />
                </span>
                <strong>还没有发送记录</strong>
                <span>完成第一条公告发布后，可通过标题、类型快速检索历史内容。</span>
              </div>
            ) : filteredItems.length === 0 ? (
              <div className={styles.emptyState}>
                <span className={styles.emptyIcon}>
                  <Search size={22} />
                </span>
                <strong>没有匹配的公告</strong>
                <span>请调整搜索关键词或通知类型筛选条件。</span>
              </div>
            ) : (
              filteredItems.map((item) => {
                const sentAt = item.sent_at || item.created_at;
                return (
                  <article
                    key={item.id}
                    className={`${styles.recordRow} ${styles[`type-${item.type}`]}`}
                  >
                    <div className={styles.recordBody}>
                      <div className={styles.recordTop}>
                        <span className={styles.typeTag}>
                          {TYPE_LABELS[item.type]}
                        </span>
                        <button
                          type="button"
                          className={styles.recordTitle}
                          onClick={() => setViewing(item)}
                          title={item.title}
                        >
                          {item.title}
                        </button>
                        <span className={styles.recipientPill}>
                          {item.recipient_count} 人
                        </span>
                      </div>
                      <div className={styles.recordMeta}>
                        <span className={styles.metaDot} />
                        <span>{targetDescription(item)}</span>
                        <span>·</span>
                        <span>{creatorName(item.created_by)}</span>
                        <span>·</span>
                        <time title={formatDateTime(sentAt)}>
                          {relativeTime(sentAt)}
                        </time>
                        {item.sync_feishu ? (
                          <>
                            <span>·</span>
                            <span
                              className={`${styles.feishuMeta} ${
                                item.feishu_failed_count > 0
                                  ? styles.hasFailure
                                  : ""
                              }`}
                            >
                              飞书 {item.feishu_sent_count}
                              {item.feishu_unbound_count > 0
                                ? ` / 跳过 ${item.feishu_unbound_count}`
                                : ""}
                              {item.feishu_failed_count > 0
                                ? ` / 失败 ${item.feishu_failed_count}`
                                : ""}
                            </span>
                          </>
                        ) : null}
                      </div>
                    </div>
                    <div className={styles.recordActions}>
                      <button
                        type="button"
                        className={styles.iconAction}
                        title="查看"
                        aria-label={`查看 ${item.title}`}
                        onClick={() => setViewing(item)}
                      >
                        <Eye size={15} />
                      </button>
                      <button
                        type="button"
                        className={styles.iconAction}
                        title="再次使用"
                        aria-label={`再次使用 ${item.title}`}
                        onClick={() => reuseSent(item)}
                      >
                        <RotateCcw size={15} />
                      </button>
                      <button
                        type="button"
                        className={`${styles.iconAction} ${styles.danger}`}
                        title="归档"
                        aria-label={`归档 ${item.title}`}
                        disabled={archivingId === item.id}
                        onClick={() => void archiveSent(item)}
                      >
                        {archivingId === item.id ? (
                          <Loader2 size={15} className="animate-spin" />
                        ) : (
                          <Archive size={15} />
                        )}
                      </button>
                    </div>
                  </article>
                );
              })
            )}
          </div>
        </section>
      </div>

      {draftBoxOpen ? (
        <div
          className={styles.modalBackdrop}
          onMouseDown={(event) => {
            if (event.target === event.currentTarget) setDraftBoxOpen(false);
          }}
        >
          <div
            role="dialog"
            aria-modal="true"
            aria-label="公告草稿箱"
            className={styles.modal}
          >
            <div className={styles.modalHead}>
              <h3>公告草稿箱</h3>
              <button
                type="button"
                className={styles.modalClose}
                aria-label="关闭草稿箱"
                onClick={() => setDraftBoxOpen(false)}
              >
                <X size={17} />
              </button>
            </div>
            <div className={styles.modalBody}>
              {drafts.length === 0 ? (
                <div className={styles.emptyState}>
                  <span className={styles.emptyIcon}>
                    <FolderOpen size={22} />
                  </span>
                  <strong>暂无草稿</strong>
                  <span>在编辑区点击“保存草稿”后，可在这里继续编辑。</span>
                </div>
              ) : (
                drafts.map((draft) => (
                  <article key={draft.id} className={styles.draftItem}>
                    <div className={styles.draftItemMain}>
                      <div className={styles.draftItemTitle}>
                        {draft.title || "未命名草稿"}
                      </div>
                      {draft.content ? (
                        <div className={styles.draftItemContent}>
                          {draft.content}
                        </div>
                      ) : null}
                      <div className={styles.draftItemMeta}>
                        {draft.audience_type === "tenant_members"
                          ? "当前租户人员"
                          : `指定账号 ${draft.user_uids.length} 人`}
                        {draft.sync_feishu ? " · 同步飞书" : ""}
                        {" · "}
                        {formatDateTime(draft.updated_at)}
                      </div>
                    </div>
                    <button
                      type="button"
                      className={styles.applyButton}
                      onClick={() => applyDraft(draft)}
                    >
                      套用
                    </button>
                  </article>
                ))
              )}
            </div>
          </div>
        </div>
      ) : null}

      {previewOpen ? (
        <div
          className={styles.modalBackdrop}
          onMouseDown={(event) => {
            if (event.target === event.currentTarget) setPreviewOpen(false);
          }}
        >
          <div
            role="dialog"
            aria-modal="true"
            aria-label="公告预览"
            className={styles.modal}
          >
            <div className={styles.modalHead}>
              <h3>公告预览</h3>
              <button
                type="button"
                className={styles.modalClose}
                aria-label="关闭预览"
                onClick={() => setPreviewOpen(false)}
              >
                <X size={17} />
              </button>
            </div>
            <div className={styles.modalBody}>
              <div
                className={`${styles.previewSheet} ${styles[`type-${type}`]}`}
              >
                <span className={styles.previewType}>{TYPE_LABELS[type]}</span>
                <h4>{title.trim() || "未填写公告标题"}</h4>
                <p>{content.trim() || "暂无公告正文"}</p>
              </div>
              <div className={styles.detailGrid}>
                <div className={styles.detailCell}>
                  <span>投递范围</span>
                  {audienceType === "tenant_members"
                    ? "当前租户人员"
                    : `指定账号 ${userUids.size} 人`}
                </div>
                <div className={styles.detailCell}>
                  <span>飞书同步</span>
                  {syncFeishu ? "已开启，未绑定账号自动跳过" : "未开启"}
                </div>
                <div className={styles.detailCell}>
                  <span>详情链接</span>
                  {href.trim() || "未设置"}
                </div>
                <div className={styles.detailCell}>
                  <span>内容长度</span>
                  {content.length} 字
                </div>
              </div>
            </div>
          </div>
        </div>
      ) : null}

      {viewing ? (
        <div
          className={styles.modalBackdrop}
          onMouseDown={(event) => {
            if (event.target === event.currentTarget) setViewing(null);
          }}
        >
          <div
            role="dialog"
            aria-modal="true"
            aria-label="查看公告发送记录"
            className={styles.modal}
          >
            <div className={styles.modalHead}>
              <h3>发送记录详情</h3>
              <button
                type="button"
                className={styles.modalClose}
                aria-label="关闭详情"
                onClick={() => setViewing(null)}
              >
                <X size={17} />
              </button>
            </div>
            <div className={styles.modalBody}>
              <div
                className={`${styles.previewSheet} ${styles[`type-${viewing.type}`]}`}
              >
                <span className={styles.previewType}>
                  {TYPE_LABELS[viewing.type]}
                </span>
                <h4>{viewing.title}</h4>
                <p>{viewing.content || "无正文"}</p>
              </div>
              <div className={styles.detailGrid}>
                <div className={styles.detailCell}>
                  <span>投递范围</span>
                  {targetDescription(viewing)}
                </div>
                <div className={styles.detailCell}>
                  <span>接收账号</span>
                  {viewing.recipient_count} 人
                </div>
                <div className={styles.detailCell}>
                  <span>发送人</span>
                  {creatorName(viewing.created_by)}
                </div>
                <div className={styles.detailCell}>
                  <span>发送时间</span>
                  {formatDateTime(viewing.sent_at || viewing.created_at)}
                </div>
                <div className={styles.detailCell}>
                  <span>同步飞书</span>
                  {viewing.sync_feishu ? "已开启" : "未开启"}
                </div>
                {viewing.sync_feishu ? (
                  <div className={styles.detailCell}>
                    <span>飞书投递结果</span>
                    成功 {viewing.feishu_sent_count} · 跳过{" "}
                    {viewing.feishu_unbound_count} · 失败{" "}
                    {viewing.feishu_failed_count}
                  </div>
                ) : null}
                {viewing.href ? (
                  <div className={styles.detailCell}>
                    <span>详情链接</span>
                    <div className="break-all">{viewing.href}</div>
                  </div>
                ) : null}
              </div>
              <div className="mt-4 flex justify-end gap-2">
                <button
                  type="button"
                  className={styles.draftSaveButton}
                  onClick={() => setViewing(null)}
                >
                  关闭
                </button>
                <button
                  type="button"
                  className={styles.sendButton}
                  onClick={() => reuseSent(viewing)}
                >
                  <RotateCcw size={14} />
                  再次使用
                </button>
              </div>
            </div>
          </div>
        </div>
      ) : null}

      {message ? (
        <div className={styles.toastWrap} aria-live="polite">
          <div
            className={`${styles.toast} ${
              message.kind === "ok" ? styles.toastOk : styles.toastError
            }`}
            role="status"
          >
            {message.kind === "ok" ? (
              <CheckCircle2 size={17} />
            ) : (
              <XCircle size={17} />
            )}
            <span>{message.text}</span>
            <button
              type="button"
              aria-label="关闭通知"
              onClick={() => setMessage(null)}
            >
              <X size={14} />
            </button>
          </div>
        </div>
      ) : null}
    </div>
  );
}
