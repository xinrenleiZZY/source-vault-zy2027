"use client";

import { useEffect, useState } from "react";
import {
  BellRing,
  CheckCircle2,
  Loader2,
  Megaphone,
  Send,
  Users,
  XCircle,
} from "lucide-react";

import { api, HttpError } from "@/lib/api";
import { formatDateTime } from "@/lib/types";

type AnnouncementType = "info" | "success" | "warning" | "error";
type AudienceType = "tenant_members" | "users";

interface UserOption {
  id: number;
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
  status: string;
  recipient_count: number;
  created_by?: number | null;
  created_at: string;
  sent_at?: string | null;
}

export default function AnnouncementsPage() {
  const [title, setTitle] = useState("");
  const [content, setContent] = useState("");
  const [type, setType] = useState<AnnouncementType>("info");
  const [href, setHref] = useState("");
  const [audienceType, setAudienceType] =
    useState<AudienceType>("tenant_members");
  const [userIds, setUserIds] = useState<Set<number>>(new Set());
  const [users, setUsers] = useState<UserOption[]>([]);
  const [items, setItems] = useState<SentAnnouncement[]>([]);
  const [loading, setLoading] = useState(true);
  const [sending, setSending] = useState(false);
  const [message, setMessage] = useState<{
    kind: "ok" | "error";
    text: string;
  } | null>(null);

  const load = async () => {
    setLoading(true);
    try {
      const [sent, userList] = await Promise.all([
        api.get<{ items: SentAnnouncement[] }>(
          "/api/v1/iam/notifications/sent"
        ),
        api.get<{ items: UserOption[] }>("/api/v1/iam/users?page_size=200"),
      ]);
      setItems(sent.items || []);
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

  const submit = async (event: React.FormEvent) => {
    event.preventDefault();
    if (!title.trim()) return;
    if (audienceType === "users" && userIds.size === 0) {
      setMessage({ kind: "error", text: "请至少选择一个接收账号" });
      return;
    }
    setSending(true);
    setMessage(null);
    try {
      const result = await api.post<{ recipient_count: number }>(
        "/api/v1/iam/notifications/send",
        {
          title: title.trim(),
          content: content.trim() || null,
          type,
          href: href.trim() || null,
          audience_type: audienceType,
          user_ids: Array.from(userIds),
        }
      );
      setTitle("");
      setContent("");
      setHref("");
      setUserIds(new Set());
      setMessage({
        kind: "ok",
        text: `公告已发送到 ${result.recipient_count} 个账号`,
      });
      await load();
    } catch (error) {
      setMessage({
        kind: "error",
        text: error instanceof HttpError ? error.message : "公告发送失败",
      });
    } finally {
      setSending(false);
    }
  };

  return (
    <div className="space-y-5 animate-fade-in">
      <div>
        <h1 className="page-title">通知公告</h1>
        <div className="page-subtitle">
          向当前租户成员或指定账号发送站内公告。访客可在通知中心查看被发送的公告。
        </div>
      </div>

      {message ? (
        <div
          className="panel p-4 text-sm"
          style={{
            color:
              message.kind === "ok"
                ? "var(--accent-success)"
                : "var(--accent-danger)",
          }}
        >
          {message.kind === "ok" ? (
            <CheckCircle2 className="w-4 h-4 inline mr-1.5" />
          ) : (
            <XCircle className="w-4 h-4 inline mr-1.5" />
          )}
          {message.text}
        </div>
      ) : null}

      <div className="grid grid-cols-1 xl:grid-cols-5 gap-5">
        <section className="panel hud p-6 xl:col-span-3">
          <div className="flex items-center gap-2 mb-4">
            <Megaphone className="w-5 h-5" style={{ color: "var(--accent-primary)" }} />
            <h2 className="font-semibold">发送公告</h2>
          </div>
          <form onSubmit={submit} className="space-y-4">
            <div>
              <label className="label">公告标题 *</label>
              <input
                className="input"
                required
                maxLength={300}
                value={title}
                onChange={(event) => setTitle(event.target.value)}
                placeholder="例如：门户停机维护通知"
              />
            </div>
            <div>
              <label className="label">公告内容</label>
              <textarea
                className="textarea"
                rows={5}
                maxLength={4000}
                value={content}
                onChange={(event) => setContent(event.target.value)}
                placeholder="填写公告正文"
              />
            </div>
            <div className="grid grid-cols-1 md:grid-cols-2 gap-4">
              <div>
                <label className="label">通知类型</label>
                <select
                  className="input"
                  value={type}
                  onChange={(event) =>
                    setType(event.target.value as AnnouncementType)
                  }
                >
                  <option value="info">信息</option>
                  <option value="success">成功</option>
                  <option value="warning">警告</option>
                  <option value="error">错误</option>
                </select>
              </div>
              <div>
                <label className="label">详情链接</label>
                <input
                  className="input"
                  maxLength={1000}
                  value={href}
                  onChange={(event) => setHref(event.target.value)}
                  placeholder="/dashboard 或 https://..."
                />
              </div>
            </div>
            <div>
              <label className="label">接收范围</label>
              <div className="grid grid-cols-1 md:grid-cols-2 gap-3">
                <button
                  type="button"
                  className="rounded-xl border p-4 text-left"
                  style={{
                    borderColor:
                      audienceType === "tenant_members"
                        ? "var(--accent-primary)"
                        : "var(--border-color)",
                  }}
                  onClick={() => setAudienceType("tenant_members")}
                >
                  <div className="flex items-center gap-2 font-medium">
                    <Users className="w-4 h-4" />
                    当前租户人员
                  </div>
                  <div className="text-xs mt-1" style={{ color: "var(--text-muted)" }}>
                    员工、访客、供应商；系统账号不接收
                  </div>
                </button>
                <button
                  type="button"
                  className="rounded-xl border p-4 text-left"
                  style={{
                    borderColor:
                      audienceType === "users"
                        ? "var(--accent-primary)"
                        : "var(--border-color)",
                  }}
                  onClick={() => setAudienceType("users")}
                >
                  <div className="flex items-center gap-2 font-medium">
                    <BellRing className="w-4 h-4" />
                    指定账号
                  </div>
                  <div className="text-xs mt-1" style={{ color: "var(--text-muted)" }}>
                    只发送给勾选的账号
                  </div>
                </button>
              </div>
            </div>

            {audienceType === "users" ? (
              <div className="max-h-64 overflow-auto rounded-xl border p-3" style={{ borderColor: "var(--border-color)" }}>
                {users.map((user) => (
                  <label key={user.id} className="flex items-center gap-2 px-2 py-1.5 text-sm">
                    <input
                      type="checkbox"
                      checked={userIds.has(user.id)}
                      onChange={(event) =>
                        setUserIds((current) => {
                          const next = new Set(current);
                          if (event.target.checked) next.add(user.id);
                          else next.delete(user.id);
                          return next;
                        })
                      }
                    />
                    <span>{user.display_name || user.username}</span>
                    <span className="ml-auto text-xs" style={{ color: "var(--text-muted)" }}>
                      @{user.username}
                    </span>
                  </label>
                ))}
              </div>
            ) : null}

            <button className="btn-primary" type="submit" disabled={sending}>
              {sending ? (
                <Loader2 className="w-4 h-4 animate-spin" />
              ) : (
                <Send className="w-4 h-4" />
              )}
              发送公告
            </button>
          </form>
        </section>

        <section className="panel hud overflow-hidden xl:col-span-2">
          <div className="px-5 py-4 border-b font-semibold" style={{ borderColor: "var(--border-color)" }}>
            最近发送记录
          </div>
          <div className="divide-y max-h-[68vh] overflow-auto">
            {loading ? (
              <div className="p-8 text-center" style={{ color: "var(--text-muted)" }}>
                <Loader2 className="w-5 h-5 inline mr-2 animate-spin" />
                正在读取…
              </div>
            ) : items.length === 0 ? (
              <div className="p-8 text-center text-sm" style={{ color: "var(--text-muted)" }}>
                暂无公告发送记录
              </div>
            ) : (
              items.map((item) => (
                <article key={item.id} className="p-4 text-sm">
                  <div className="flex items-start justify-between gap-3">
                    <strong>{item.title}</strong>
                    <span className="badge primary">{item.recipient_count} 人</span>
                  </div>
                  {item.content ? (
                    <p className="mt-2 line-clamp-2" style={{ color: "var(--text-secondary)" }}>
                      {item.content}
                    </p>
                  ) : null}
                  <div className="text-xs mt-2" style={{ color: "var(--text-muted)" }}>
                    {item.audience_type === "tenant_members" ? "租户人员" : "指定账号"}
                    {" · "}
                    {formatDateTime(item.sent_at || item.created_at)}
                  </div>
                </article>
              ))
            )}
          </div>
        </section>
      </div>
    </div>
  );
}
