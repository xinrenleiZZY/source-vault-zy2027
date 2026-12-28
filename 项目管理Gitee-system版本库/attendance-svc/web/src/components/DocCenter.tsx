"use client";

import Link from "next/link";
import { useEffect, useMemo, useRef, useState } from "react";
import {
  DOC_HEADINGS,
  HELP_HEADINGS,
  HELP_SIDEBAR,
  type DocHeading,
} from "@/lib/doc-content";
import {
  buildOpenApiGroups,
  resolveSchema,
  schemaRefName,
  type OpenApiDocument,
  type OpenApiEndpoint,
  type OpenApiGroup,
  type OpenApiSchema,
} from "@/lib/openapi-reference";

type DocKind = "docs" | "help";
type Theme = "light" | "dark";

interface SearchEntry {
  id: string;
  title: string;
  context: string;
  method?: string;
}

function readTheme(): Theme {
  try {
    return localStorage.getItem("attendance-theme") === "dark" ? "dark" : "light";
  } catch {
    return "light";
  }
}

function SearchIcon() {
  return (
    <svg viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="1.8">
      <circle cx="11" cy="11" r="7" />
      <path d="m16.5 16.5 4 4" />
    </svg>
  );
}

function ThemeIcon({ theme }: { theme: Theme }) {
  return theme === "dark" ? (
    <svg viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="1.8">
      <circle cx="12" cy="12" r="4" />
      <path d="M12 2.5v2M12 19.5v2M2.5 12h2M19.5 12h2M5.3 5.3l1.4 1.4M17.3 17.3l1.4 1.4M18.7 5.3l-1.4 1.4M6.7 17.3l-1.4 1.4" />
    </svg>
  ) : (
    <svg viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="1.8">
      <path d="M20 15.3A8.5 8.5 0 0 1 8.7 4a8.5 8.5 0 1 0 11.3 11.3Z" />
    </svg>
  );
}

function Method({ value }: { value: string }) {
  return (
    <span className={`docs-method is-${value.toLowerCase()}`}>{value}</span>
  );
}

function CodeBlock({
  code,
  language = "SHELL",
  onCopy,
}: {
  code: string;
  language?: string;
  onCopy: (code: string) => void;
}) {
  return (
    <div className="docs-code">
      <div className="docs-code-head">
        <span>{language}</span>
        <button type="button" onClick={() => onCopy(code)}>
          复制
        </button>
      </div>
      <pre>
        <code>{code}</code>
      </pre>
    </div>
  );
}

function schemaTypeLabel(schema?: OpenApiSchema): string {
  if (!schema) return "未声明";
  const reference = schemaRefName(schema);
  if (reference) return reference;
  if (schema.anyOf?.length) {
    return schema.anyOf.map((item) => schemaTypeLabel(item)).join(" | ");
  }
  if (schema.oneOf?.length) {
    return schema.oneOf.map((item) => schemaTypeLabel(item)).join(" | ");
  }
  if (schema.type === "array") return `array<${schemaTypeLabel(schema.items)}>`;
  if (schema.enum?.length) return schema.enum.map(String).join(" | ");
  return [schema.type || "object", schema.format].filter(Boolean).join(" · ");
}

function EndpointCard({
  endpoint,
  document,
  onCopy,
}: {
  endpoint: OpenApiEndpoint;
  document: OpenApiDocument;
  onCopy: (code: string) => void;
}) {
  const requestContent = endpoint.requestBody?.content
    ? Object.values(endpoint.requestBody.content)[0]
    : undefined;
  const requestSchema = requestContent?.schema;
  const resolvedRequest = resolveSchema(document, requestSchema);
  const responseEntries = Object.entries(endpoint.responses);
  const bodyLine = requestSchema
    ? `,\n  body: JSON.stringify({ /* ${schemaTypeLabel(requestSchema)} */ })`
    : "";
  const example = `const response = await fetch("${endpoint.path}", {
  method: "${endpoint.method}",
  credentials: "same-origin",
  headers: { "content-type": "application/json" }${bodyLine}
});

if (!response.ok) {
  const error = await response.json();
  throw new Error(error.detail);
}`;
  return (
    <article className="docs-endpoint" id={endpoint.id}>
      <div className="docs-endpoint-head">
        <Method value={endpoint.method} />
        <div>
          <code>{endpoint.path}</code>
          <p>{endpoint.summary}</p>
        </div>
      </div>
      <div className="docs-endpoint-body">
        <dl className="docs-inline-meta">
          <div>
            <dt>来源</dt>
            <dd>后端实时 OpenAPI</dd>
          </div>
          {endpoint.operationId && (
            <div>
              <dt>操作 ID</dt>
              <dd><code>{endpoint.operationId}</code></dd>
            </div>
          )}
        </dl>
        {endpoint.description && (
          <p className="docs-endpoint-note">{endpoint.description}</p>
        )}
        {endpoint.parameters.length > 0 && (
          <div className="docs-openapi-block">
            <h4>参数</h4>
            <div className="docs-param-list">
              {endpoint.parameters.map((parameter) => (
                <div key={`${parameter.in}-${parameter.name}`}>
                  <code>{parameter.name}</code>
                  <span>{parameter.in}</span>
                  <span>{schemaTypeLabel(parameter.schema)}</span>
                  <span>{parameter.required ? "必填" : "可选"}</span>
                </div>
              ))}
            </div>
          </div>
        )}
        {requestSchema && (
          <div className="docs-openapi-block">
            <h4>
              请求体
              <span>
                {schemaTypeLabel(requestSchema)}
                {endpoint.requestBody?.required ? " · 必填" : " · 可选"}
              </span>
            </h4>
            {resolvedRequest && (
              <details className="docs-schema-details">
                <summary>查看字段定义</summary>
                <pre><code>{JSON.stringify(resolvedRequest, null, 2)}</code></pre>
              </details>
            )}
          </div>
        )}
        {responseEntries.length > 0 && (
          <div className="docs-openapi-block">
            <h4>响应</h4>
            <div className="docs-response-list">
              {responseEntries.map(([status, response]) => {
                const content = response.content
                  ? Object.values(response.content)[0]
                  : undefined;
                return (
                  <div key={status}>
                    <code>{status}</code>
                    <span>{response.description || "响应"}</span>
                    {content?.schema && (
                      <span>{schemaTypeLabel(content.schema)}</span>
                    )}
                  </div>
                );
              })}
            </div>
          </div>
        )}
        <CodeBlock code={example} language="JAVASCRIPT" onCopy={onCopy} />
      </div>
    </article>
  );
}

function DocsContent({
  onCopy,
  openApi,
  groups,
  loading,
  error,
  onRefresh,
}: {
  onCopy: (code: string) => void;
  openApi: OpenApiDocument | null;
  groups: OpenApiGroup[];
  loading: boolean;
  error: string;
  onRefresh: () => void;
}) {
  const fetchExample = `curl --cookie "<portal-session-cookie>" \\
  "https://<attendance-host>/api/hr-attendance/companies"`;
  const endpointCount = groups.reduce(
    (total, group) => total + group.endpoints.length,
    0,
  );
  return (
    <>
      <section className="docs-hero" id="overview">
        <span className="docs-kicker">HR SYSTEM · LIVE API REFERENCE</span>
        <h1>人事系统 API</h1>
        <p className="docs-lead">
          文档直接读取后端 FastAPI 生成的 OpenAPI 契约，覆盖员工资料、考勤、排班、工时、
          飞书只读同步、审计与人事系统公共接口。
        </p>
        <div className="docs-badges">
          <span><i />REST API</span>
          <span><strong>v1</strong> API 版本</span>
          <span><strong>OpenAPI</strong> 实时契约</span>
          <span><strong>UTC+8</strong> 业务时区</span>
        </div>
      </section>

      <div className="docs-quick-grid">
        <article>
          <span>服务入口</span>
          <strong>/api/hr-attendance</strong>
          <small>通过人事考勤 Web 同源代理访问</small>
        </article>
        <article>
          <span>身份认证</span>
          <strong>企业门户 SSO</strong>
          <small>HttpOnly 会话，不向前端暴露服务 Token</small>
        </article>
        <article>
          <span>权限边界</span>
          <strong>RBAC + 公司范围</strong>
          <small>每次请求由 Web 服务端注入可信身份头</small>
        </article>
      </div>

      <section className="docs-section" id="quickstart">
        <span className="docs-kicker">GETTING STARTED</span>
        <h2>快速开始</h2>
        <p>
          本系统的业务 API 面向已完成企业门户登录的同源 Web 页面。不要从外部浏览器直接调用内部
          <code>attendance-api</code> 容器地址。
        </p>
        <div className="docs-steps">
          <article>
            <b>01</b>
            <strong>确认门户会话</strong>
            <span>访问系统并由企业门户完成 SSO，浏览器会获得 HttpOnly 会话 Cookie。</span>
          </article>
          <article>
            <b>02</b>
            <strong>确认公司和权限</strong>
            <span>先调用公司列表，使用返回的 <code>company_id</code>，不要猜测数据范围。</span>
          </article>
          <article>
            <b>03</b>
            <strong>调用同源接口</strong>
            <span>所有请求以 <code>/api/hr-attendance/</code> 开头，并携带同源 Cookie。</span>
          </article>
        </div>

        <div className="docs-notice is-info">
          <b>i</b>
          <div>
            <strong>当前没有公开的第三方 API Token</strong>
            <span>外部系统接入前，需要先设计独立的网关、凭证和限流策略。</span>
          </div>
        </div>
        <CodeBlock code={fetchExample} onCopy={onCopy} />
      </section>

      <section className="docs-section" id="authentication">
        <span className="docs-kicker">AUTHENTICATION</span>
        <h2>认证与权限</h2>
        <p>
          浏览器只访问同源 Next.js 代理。代理验签门户会话后，服务端添加内部身份头和 Service Token，
          再转发给考勤服务。浏览器请求中不应出现这些内部请求头或 Token。
        </p>
        <div className="docs-table-wrap">
          <table>
            <thead>
              <tr><th>层级</th><th>凭证</th><th>处理方式</th></tr>
            </thead>
            <tbody>
              <tr><td>浏览器到 Web</td><td><code>attendance_portal_token</code></td><td>HttpOnly Cookie，SameSite=Lax</td></tr>
              <tr><td>Web 到业务服务</td><td>Service Token</td><td>仅由服务端环境变量读取</td></tr>
              <tr><td>业务权限</td><td><code>attendance:*</code></td><td>RBAC 权限点和公司数据范围同时校验</td></tr>
            </tbody>
          </table>
        </div>
      </section>

      <section className="docs-section" id="conventions">
        <span className="docs-kicker">API CONVENTIONS</span>
        <h2>通用约定</h2>
        <p>
          业务响应沿用当前实现：查询接口返回对象或数组，失败响应为 <code>{"{\"detail\": \"...\"}"}</code>。
          系统当前没有统一的 <code>code/data/meta</code> 信封，文档不会虚构不存在的字段。
        </p>
        <div className="docs-two-col">
          <article className="docs-mini-card">
            <h3>日期与月份</h3>
            <p>日期使用 <code>YYYY-MM-DD</code>，月份使用 <code>YYYY-MM</code>，业务时区为 <code>Asia/Shanghai</code>。</p>
          </article>
          <article className="docs-mini-card">
            <h3>错误与重试</h3>
            <p>输入错误修正后重试；<code>401</code> 需要重新完成门户登录；<code>403</code> 不应重试；服务端 <code>5xx</code> 才考虑有限退避。</p>
          </article>
          <article className="docs-mini-card">
            <h3>导出响应</h3>
            <p>导出接口返回文件流，并通过 <code>Content-Disposition</code> 提供文件名，不是 JSON。</p>
          </article>
          <article className="docs-mini-card">
            <h3>幂等与边界</h3>
            <p>批量快照接口按业务主键更新；排班生成以任务记录返回结果，重复提交前应先确认当前月份状态。</p>
          </article>
        </div>
      </section>

      <section className="docs-section" id="api-reference">
        <span className="docs-kicker">API REFERENCE</span>
        <h2>API 参考</h2>
        <p>
          以下接口清单在打开页面时从 <code>/openapi.json</code> 实时读取，与后端当前路由和模型保持一致。
        </p>
        <div className="docs-api-live-bar">
          <div>
            <strong>
              {openApi?.info?.title || "等待后端 OpenAPI"}
            </strong>
            <span>
              {openApi
                ? `版本 ${openApi.info?.version || "未声明"} · ${groups.length} 个业务域 · ${endpointCount} 个操作`
                : loading
                  ? "正在读取当前接口契约…"
                  : "当前接口契约未加载"}
            </span>
          </div>
          <div className="docs-api-live-actions">
            <button type="button" onClick={onRefresh} disabled={loading}>
              {loading ? "读取中" : "刷新契约"}
            </button>
            <a href="/openapi.json" target="_blank" rel="noreferrer">
              原始 JSON
            </a>
          </div>
        </div>
        {error && (
          <div className="docs-notice is-warning">
            <b>!</b>
            <div>
              <strong>接口契约读取失败</strong>
              <span>{error} 请确认后端服务可用后重新刷新。</span>
            </div>
          </div>
        )}
        {!loading && openApi && groups.map((group) => (
          <section className="docs-api-group" id={group.id} key={group.id}>
            <div className="docs-group-head">
              <div>
                <span className="docs-kicker">{group.kicker}</span>
                <h2>{group.title}</h2>
                <p>{group.description}</p>
              </div>
              <span>{group.endpoints.length} 个端点</span>
            </div>
            {group.endpoints.map((endpoint) => (
              <EndpointCard
                endpoint={endpoint}
                document={openApi}
                onCopy={onCopy}
                key={endpoint.id}
              />
            ))}
          </section>
        ))}
      </section>

      <section className="docs-section" id="errors">
        <span className="docs-kicker">ERROR HANDLING</span>
        <h2>错误码</h2>
        <div className="docs-table-wrap">
          <table>
            <thead>
              <tr><th>HTTP</th><th>detail 示例</th><th>触发场景</th><th>调用方动作</th></tr>
            </thead>
            <tbody>
              <tr><td><code>400</code></td><td>请求字段校验失败</td><td>日期格式、枚举或必填字段不合法</td><td>修正请求后重试</td></tr>
              <tr><td><code>401</code></td><td>未登录或登录已过期</td><td>门户会话缺失或失效</td><td>跳转门户重新登录</td></tr>
              <tr><td><code>403</code></td><td>missing permission</td><td>缺少权限或超出公司数据范围</td><td>联系管理员授权，不要重试</td></tr>
              <tr><td><code>404</code></td><td>资源不存在</td><td>任务、规则或公司不存在</td><td>重新读取资源列表核对 ID</td></tr>
              <tr><td><code>409</code></td><td>业务冲突</td><td>重复主键、有效绑定冲突或状态不允许</td><td>读取当前状态后决定修改或取消</td></tr>
              <tr><td><code>422</code></td><td>Pydantic 校验详情</td><td>FastAPI 请求模型校验失败</td><td>按字段错误修正请求</td></tr>
              <tr><td><code>503</code></td><td>考勤服务鉴权未配置</td><td>Web 未配置内部 Service Token</td><td>联系运维检查部署配置</td></tr>
            </tbody>
          </table>
        </div>
      </section>

      <section className="docs-section" id="versions">
        <span className="docs-kicker">VERSIONS</span>
        <h2>版本记录</h2>
        <div className="docs-timeline">
          <article>
            <span>当前</span>
            <div>
              <strong>v0.1.0</strong>
              <p>已实现公司隔离、规则绑定、月排班、人工调整、导出和门户 SSO。</p>
            </div>
          </article>
          <article>
            <span>接口版本</span>
            <div>
              <strong>v1</strong>
              <p>路径当前未包含版本段；新增字段保持兼容，破坏性变更需要新的路径版本。</p>
            </div>
          </article>
        </div>
      </section>
    </>
  );
}

function HelpContent() {
  return (
    <>
      <section className="docs-hero" id="overview">
        <span className="docs-kicker">HR ATTENDANCE · USER GUIDE</span>
        <h1>人事考勤使用帮助</h1>
        <p className="docs-lead">
          从企业门户进入系统，维护排班规则，生成月度排班，并处理人工调整与异常。
        </p>
        <div className="docs-badges">
          <span><i />企业门户统一登录</span>
          <span><strong>多公司</strong> 数据隔离</span>
          <span><strong>只读</strong> 飞书来源快照</span>
          <span><strong>本地</strong> 排班结果</span>
        </div>
      </section>

      <div className="docs-quick-grid">
        <article>
          <span>先选择公司</span>
          <strong>公司决定数据范围</strong>
          <small>所有人员、规则、班次和排班都以当前公司为边界。</small>
        </article>
        <article>
          <span>先核对规则</span>
          <strong>绑定决定排班结果</strong>
          <small>考勤组、班次、规则分组和规则必须存在有效绑定。</small>
        </article>
        <article>
          <span>生成后再调整</span>
          <strong>人工调整优先</strong>
          <small>规则结果生成后，再创建并审批指定人员的人工调整。</small>
        </article>
      </div>

      <section className="docs-section" id="first-login">
        <span className="docs-kicker">FIRST LOGIN</span>
        <h2>首次进入</h2>
        <div className="docs-steps">
          <article>
            <b>01</b>
            <strong>从门户进入</strong>
            <span>本系统没有独立账号密码页，统一使用 40.194 企业应用门户登录。</span>
          </article>
          <article>
            <b>02</b>
            <strong>等待身份授权</strong>
            <span>系统会核验门户身份、角色权限和可访问公司范围。</span>
          </article>
          <article>
            <b>03</b>
            <strong>进入排班总览</strong>
            <span>如启动动画已启用，会在首屏播放对应模式后进入工作台。</span>
          </article>
        </div>
        <div className="docs-notice is-info">
          <b>i</b>
          <div>
            <strong>看不到公司或菜单</strong>
            <span>通常是门户角色或公司数据范围未授权，请联系系统管理员。</span>
          </div>
        </div>
      </section>

      <section className="docs-section" id="navigation">
        <span className="docs-kicker">NAVIGATION</span>
        <h2>导航与页面</h2>
        <div className="docs-table-wrap">
          <table>
            <thead><tr><th>页面</th><th>主要用途</th><th>写操作</th></tr></thead>
            <tbody>
              <tr><td>排班总览</td><td>查看覆盖月份、公司、规则和最近任务</td><td>无</td></tr>
              <tr><td>月度排班</td><td>查看人员日期矩阵并导出当前月份</td><td>生成或重新计算</td></tr>
              <tr><td>自动排班</td><td>选择公司后执行月度排班生成</td><td>生成排班</td></tr>
              <tr><td>人工调整</td><td>创建、审批和查看指定人员调整</td><td>创建、审批</td></tr>
              <tr><td>规则与日历</td><td>维护规则、绑定和特殊日期</td><td>新增或覆盖</td></tr>
              <tr><td>组织与考勤</td><td>查看公司、飞书连接、人员和班次快照</td><td>受控同步或规则分组修改</td></tr>
              <tr><td>设置</td><td>管理本地主题和服务端启动动画</td><td>仅管理员</td></tr>
            </tbody>
          </table>
        </div>
      </section>

      <section className="docs-section" id="schedule-workflow">
        <span className="docs-kicker">SCHEDULING WORKFLOW</span>
        <h2>排班流程</h2>
        <div className="docs-flow">
          <span>选择公司和月份</span>
          <i>→</i>
          <span>核对快照与规则</span>
          <i>→</i>
          <span>生成排班</span>
          <i>→</i>
          <span>检查异常</span>
          <i>→</i>
          <span>人工调整与导出</span>
        </div>
        <p>
          建议先生成小范围月份并检查异常，再扩展到未来月份。系统同时保留生成任务、异常数量和审计信息。
        </p>
      </section>

      <section className="docs-section" id="rules">
        <span className="docs-kicker">RULES & BINDINGS</span>
        <h2>规则与绑定</h2>
        <div className="docs-two-col">
          <article className="docs-mini-card">
            <h3>周模式</h3>
            <p><code>WEEKLY_PATTERN</code> 用于固定双休、单休或多个指定休息日。</p>
          </article>
          <article className="docs-mini-card">
            <h3>周期模式</h3>
            <p><code>CYCLE_PATTERN</code> 用于任意 N 天工作/休息循环。</p>
          </article>
          <article className="docs-mini-card">
            <h3>显式日期</h3>
            <p><code>EXPLICIT_DATES</code> 直接指定工作日和休息日。</p>
          </article>
          <article className="docs-mini-card">
            <h3>默认工作日</h3>
            <p><code>DEFAULT_WORKDAY</code> 默认每天工作，再由节假日和特殊日期覆盖。</p>
          </article>
        </div>
        <div className="docs-notice is-warning">
          <b>!</b>
          <div>
            <strong>每日结果优先级</strong>
            <span>人工调整 &gt; 公司特殊日期 &gt; 法定节假日/补班 &gt; 周期规则 &gt; 默认工作日。</span>
          </div>
        </div>
      </section>

      <section className="docs-section" id="adjustments">
        <span className="docs-kicker">MANUAL OVERRIDES</span>
        <h2>人工调整</h2>
        <p>
          用于指定人员在日期范围内切换目标班次。填写原因后保存，审批通过的调整会覆盖同日期的规则结果。
          如果涉及法定节假日工作，需要显式确认。
        </p>
      </section>

      <section className="docs-section" id="connectors">
        <span className="docs-kicker">FEISHU SYNC</span>
        <h2>飞书同步</h2>
        <p>
          飞书连接用于读取组织、人员、考勤组、班次和排班来源数据。页面中的同步按钮执行受控只读同步，
          Secret 通过服务端环境变量读取，不会返回给浏览器。
        </p>
        <div className="docs-notice is-warning">
          <b>!</b>
          <div>
            <strong>飞书写入当前关闭</strong>
            <span>系统只生成和导出本地排班，不会自动改写飞书排班。</span>
          </div>
        </div>
      </section>

      <section className="docs-section" id="settings">
        <span className="docs-kicker">PREFERENCES</span>
        <h2>系统设置</h2>
        <p>
          主题只保存在当前浏览器。启动动画配置保存到服务端，可设置启用状态、显示模式、完整/轻量样式和是否允许跳过。
          “保存并预览”会先保存配置，再打开一次强制预览。
        </p>
      </section>

      <section className="docs-section" id="faq">
        <span className="docs-kicker">FAQ</span>
        <h2>常见问题</h2>
        <div className="docs-faq">
          <details>
            <summary>为什么当前公司没有人员？</summary>
            <p>先确认公司数据范围，再从飞书连接执行一次同步。同步完成后返回组织页面刷新。</p>
          </details>
          <details>
            <summary>为什么生成排班提示规则缺失？</summary>
            <p>检查该人员对应的考勤组、班次和规则分组是否已有有效规则绑定。</p>
          </details>
          <details>
            <summary>为什么启动动画没有出现？</summary>
            <p>检查设置中的启用状态和显示模式，或使用设置页的“保存并预览”。</p>
          </details>
          <details>
            <summary>为什么导出的是 XLSX 文件而不是 JSON？</summary>
            <p>导出接口返回文件流，文件下载名由 <code>Content-Disposition</code> 提供。</p>
          </details>
        </div>
      </section>
    </>
  );
}

export default function DocCenter({ kind }: { kind: DocKind }) {
  const headings: DocHeading[] =
    kind === "docs" ? DOC_HEADINGS : HELP_HEADINGS;
  const [theme, setTheme] = useState<Theme>("light");
  const [query, setQuery] = useState("");
  const [searchOpen, setSearchOpen] = useState(false);
  const [mobileNav, setMobileNav] = useState(false);
  const [activeId, setActiveId] = useState(headings[0]?.id || "");
  const [toast, setToast] = useState("");
  const [openApi, setOpenApi] = useState<OpenApiDocument | null>(null);
  const [openApiLoading, setOpenApiLoading] = useState(kind === "docs");
  const [openApiError, setOpenApiError] = useState("");
  const [openApiRefreshKey, setOpenApiRefreshKey] = useState(0);
  const searchRef = useRef<HTMLInputElement>(null);
  const searchBoxRef = useRef<HTMLDivElement>(null);

  const apiGroups = useMemo(() => buildOpenApiGroups(openApi), [openApi]);
  const sidebar = useMemo(() => {
    if (kind === "help") return HELP_SIDEBAR;
    return [
      {
        title: "开始使用",
        items: DOC_HEADINGS.slice(0, 3),
      },
      {
        title: "接口约定",
        items: DOC_HEADINGS.slice(3, 4),
      },
      {
        title: "实时 API",
        items: apiGroups.length
          ? apiGroups.map((group) => ({
              id: group.id,
              label: `${group.title} (${group.endpoints.length})`,
            }))
          : [{ id: "api-reference", label: "接口清单" }],
      },
      {
        title: "其他参考",
        items: DOC_HEADINGS.slice(5),
      },
    ];
  }, [apiGroups, kind]);

  const searchItems = useMemo<SearchEntry[]>(() => {
    const pageHeadings = headings.map((item) => ({
      id: item.id,
      title: item.label,
      context: kind === "docs" ? "文档章节" : "帮助章节",
    }));
    if (kind === "help") {
      return [
        ...pageHeadings,
        { id: "schedule-workflow", title: "选择公司和月份", context: "排班流程" },
        { id: "schedule-workflow", title: "生成排班", context: "排班流程" },
        { id: "rules", title: "WEEKLY_PATTERN", context: "周模式规则" },
        { id: "rules", title: "CYCLE_PATTERN", context: "周期模式规则" },
        { id: "rules", title: "EXPLICIT_DATES", context: "显式日期规则" },
        { id: "adjustments", title: "审批人工调整", context: "人工调整" },
        { id: "settings", title: "启动动画", context: "系统设置" },
      ];
    }
    const endpointItems = apiGroups.flatMap((group) =>
      group.endpoints.map((endpoint) => ({
        id: endpoint.id,
        title: endpoint.path,
        context: [
          group.title,
          endpoint.summary,
          endpoint.operationId,
          ...endpoint.parameters.map((parameter) => parameter.name),
        ]
          .filter(Boolean)
          .join(" · "),
        method: endpoint.method,
      })),
    );
    return [...pageHeadings, ...endpointItems];
  }, [apiGroups, headings, kind]);

  const results = useMemo(() => {
    const needle = query.trim().toLowerCase();
    if (!needle) return [];
    return searchItems
      .filter(
        (item) =>
          item.title.toLowerCase().includes(needle) ||
          item.context.toLowerCase().includes(needle),
      )
      .slice(0, 8);
  }, [query, searchItems]);

  useEffect(() => {
    const current = readTheme();
    setTheme(current);
    document.documentElement.dataset.theme = current;
  }, []);

  useEffect(() => {
    if (kind !== "docs") return;
    const controller = new AbortController();
    setOpenApiLoading(true);
    setOpenApiError("");
    fetch("/openapi.json", {
      cache: "no-store",
      signal: controller.signal,
      headers: { accept: "application/json" },
    })
      .then(async (response) => {
        if (!response.ok) {
          let detail = `接口契约读取失败（HTTP ${response.status}）`;
          try {
            const body = (await response.json()) as { detail?: string };
            if (body.detail) detail = body.detail;
          } catch {
            // 保留 HTTP 状态错误。
          }
          throw new Error(detail);
        }
        return (await response.json()) as OpenApiDocument;
      })
      .then((document) => {
        if (!controller.signal.aborted) {
          setOpenApi(document);
          setOpenApiLoading(false);
        }
      })
      .catch((error: unknown) => {
        if (controller.signal.aborted) return;
        setOpenApiError(
          error instanceof Error ? error.message : "接口契约读取失败",
        );
        setOpenApiLoading(false);
      });
    return () => controller.abort();
  }, [kind, openApiRefreshKey]);

  useEffect(() => {
    const onKeyDown = (event: KeyboardEvent) => {
      if ((event.ctrlKey || event.metaKey) && event.key.toLowerCase() === "k") {
        event.preventDefault();
        searchRef.current?.focus();
        setSearchOpen(true);
      }
      if (event.key === "Escape") {
        setSearchOpen(false);
        setMobileNav(false);
      }
    };
    const onPointerDown = (event: PointerEvent) => {
      if (
        searchBoxRef.current &&
        !searchBoxRef.current.contains(event.target as Node)
      ) {
        setSearchOpen(false);
      }
    };
    document.addEventListener("keydown", onKeyDown);
    document.addEventListener("pointerdown", onPointerDown);
    return () => {
      document.removeEventListener("keydown", onKeyDown);
      document.removeEventListener("pointerdown", onPointerDown);
    };
  }, []);

  useEffect(() => {
    const observed = [
      ...headings.map((item) => document.getElementById(item.id)),
      ...(kind === "docs"
        ? apiGroups.map((group) => document.getElementById(group.id))
        : []),
    ].filter((item): item is HTMLElement => Boolean(item));
    const observer = new IntersectionObserver(
      (entries) => {
        const visible = entries
          .filter((entry) => entry.isIntersecting)
          .sort((a, b) => a.boundingClientRect.top - b.boundingClientRect.top);
        if (visible[0]?.target.id) setActiveId(visible[0].target.id);
      },
      { rootMargin: "-110px 0px -65% 0px", threshold: [0, 1] },
    );
    observed.forEach((item) => observer.observe(item));
    return () => observer.disconnect();
  }, [apiGroups, headings, kind]);

  const toggleTheme = () => {
    const next: Theme = theme === "light" ? "dark" : "light";
    setTheme(next);
    document.documentElement.dataset.theme = next;
    try {
      localStorage.setItem("attendance-theme", next);
    } catch {
      // 当前页面仍然立即生效。
    }
  };

  const navigateTo = (id: string) => {
    setSearchOpen(false);
    setMobileNav(false);
    window.history.replaceState(null, "", `#${id}`);
    document.getElementById(id)?.scrollIntoView({ behavior: "smooth", block: "start" });
  };

  const copyCode = async (code: string) => {
    try {
      await navigator.clipboard.writeText(code);
      setToast("代码已复制");
    } catch {
      setToast("复制失败，请手动选择代码");
    }
    window.setTimeout(() => setToast(""), 1800);
  };

  const mainNav =
    kind === "docs"
      ? [
          ["quickstart", "快速开始"],
          ["conventions", "API 指南"],
          ["api-reference", "API 文档"],
          ["errors", "错误码"],
          ["versions", "版本记录"],
        ]
      : [
          ["first-login", "首次进入"],
          ["schedule-workflow", "排班流程"],
          ["rules", "规则说明"],
          ["settings", "系统设置"],
          ["faq", "常见问题"],
        ];

  return (
    <div className={`docs-app ${theme === "dark" ? "is-dark" : ""}`}>
      <header className="docs-topbar">
        <button
          className="docs-mobile-menu"
          type="button"
          aria-label="打开文档导航"
          aria-expanded={mobileNav}
          onClick={() => setMobileNav((current) => !current)}
        >
          ☰
        </button>
        <Link href="/" className="docs-brand">
          <span className="docs-brand-mark">A</span>
          <span>
            <strong>人事系统</strong>
            <small>{kind === "docs" ? "DEVELOPER DOCS" : "USER GUIDE"}</small>
          </span>
        </Link>
        <div className="docs-search-wrap" ref={searchBoxRef}>
          <SearchIcon />
          <input
            ref={searchRef}
            type="search"
            value={query}
            placeholder="搜索接口、参数或错误码"
            aria-label="搜索文档"
            aria-expanded={searchOpen && Boolean(query)}
            onFocus={() => setSearchOpen(true)}
            onChange={(event) => {
              setQuery(event.target.value);
              setSearchOpen(true);
            }}
            onKeyDown={(event) => {
              if (event.key === "Enter" && results[0]) {
                event.preventDefault();
                navigateTo(results[0].id);
              }
            }}
          />
          <kbd>Ctrl K</kbd>
          {searchOpen && query && (
            <div className="docs-search-results" role="listbox">
              {results.length ? (
                results.map((item, index) => (
                  <button
                    type="button"
                    key={`${item.id}-${index}`}
                    onClick={() => navigateTo(item.id)}
                  >
                    {item.method && <Method value={item.method} />}
                    <span>
                      <strong>{item.title}</strong>
                      <small>{item.context}</small>
                    </span>
                  </button>
                ))
              ) : (
                <div className="docs-search-empty">
                  没有匹配结果，可尝试“排班”“company_id”或“403”。
                </div>
              )}
            </div>
          )}
        </div>
        <div className="docs-top-actions">
          <span className="docs-top-status"><i />SSO 已连接</span>
          <a
            href="/openapi.json"
            className="docs-back docs-openapi-link"
            target="_blank"
            rel="noreferrer"
          >
            OpenAPI
          </a>
          <button type="button" onClick={toggleTheme} aria-label="切换文档主题">
            <ThemeIcon theme={theme} />
          </button>
          <Link href="/" className="docs-back">返回控制台</Link>
        </div>
      </header>

      <nav className="docs-mainnav" aria-label="文档主导航">
        {mainNav.map(([id, label]) => (
          <button
            type="button"
            className={activeId === id ? "active" : ""}
            onClick={() => navigateTo(id)}
            key={id}
          >
            {label}
          </button>
        ))}
      </nav>

      <div className="docs-layout">
        <button
          type="button"
          className={`docs-sidebar-mask ${mobileNav ? "is-open" : ""}`}
          aria-label="关闭文档导航"
          onClick={() => setMobileNav(false)}
        />
        <aside className={`docs-sidebar ${mobileNav ? "is-open" : ""}`}>
          {sidebar.map((group) => (
            <section key={group.title}>
              <h2>{group.title}</h2>
              {group.items.map((item) => (
                <button
                  type="button"
                  className={activeId === item.id ? "active" : ""}
                  onClick={() => navigateTo(item.id)}
                  key={`${group.title}-${item.id}`}
                >
                  {item.label}
                </button>
              ))}
            </section>
          ))}
        </aside>

        <main className="docs-main">
          {kind === "docs" ? (
            <DocsContent
              onCopy={copyCode}
              openApi={openApi}
              groups={apiGroups}
              loading={openApiLoading}
              error={openApiError}
              onRefresh={() => setOpenApiRefreshKey((current) => current + 1)}
            />
          ) : (
            <HelpContent />
          )}
          <footer className="docs-footer">
            <span>人事系统 · 实时契约 · 文档更新于 2026-12-24</span>
            <Link href="/">返回控制台</Link>
          </footer>
        </main>

        <aside className="docs-toc" aria-label="本页目录">
          <h2>本页内容</h2>
          {headings.map((item) => (
            <button
              type="button"
              className={activeId === item.id ? "active" : ""}
              onClick={() => navigateTo(item.id)}
              key={item.id}
            >
              {item.label}
            </button>
          ))}
        </aside>
      </div>

      {toast && <div className="docs-toast">{toast}</div>}
    </div>
  );
}
