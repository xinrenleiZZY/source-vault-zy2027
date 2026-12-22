<template>
  <div class="docs-page" :class="{ dark, 'menu-open': menuOpen }">
    <header class="docs-header">
      <a class="docs-brand" href="/">
        <span class="docs-logo">HZX</span>
        <span>
          <b>定时任务系统</b>
          <small>DEVELOPER DOCS</small>
        </span>
      </a>
      <label class="search-box">
        <span>⌕</span>
        <input
          v-model="search"
          type="search"
          placeholder="搜索接口、参数或错误码"
          aria-label="搜索 API 文档"
        />
        <kbd>Ctrl K</kbd>
      </label>
      <nav class="header-actions" aria-label="文档操作">
        <a href="/">返回控制台</a>
        <button type="button" @click="toggleTheme">{{ dark ? '浅色' : '深色' }}</button>
        <a href="/swagger" target="_blank" rel="noopener">Swagger</a>
      </nav>
    </header>

    <div class="docs-shell">
      <aside class="docs-sidebar" aria-label="API 导航">
        <p class="side-title">开始使用</p>
        <a href="#overview" @click="closeMenu">文档概览</a>
        <a href="#quickstart" @click="closeMenu">首次调用</a>
        <a href="#authentication" @click="closeMenu">认证与登录</a>
        <p class="side-title">通用约定</p>
        <a href="#conventions" @click="closeMenu">响应与分页</a>
        <a href="#errors" @click="closeMenu">错误码</a>
        <p class="side-title">业务 API</p>
        <a
          v-for="(group, index) in visibleGroups"
          :key="group.name"
          :href="`#group-${index}`"
          @click="closeMenu"
        >
          {{ group.name }}
          <span>{{ group.operations.length }}</span>
        </a>
        <p class="side-title">参考</p>
        <a href="#versions" @click="closeMenu">版本与兼容</a>
      </aside>

      <main class="docs-content">
        <section id="overview" class="hero">
          <p class="kicker">SCHEDULER · API REFERENCE</p>
          <h1>HZX 定时任务系统 API</h1>
          <p class="lead">
            通过统一 REST API 管理定时任务、飞书推送目标、运行审计、备份与系统设置。
            所有业务接口通过企业门户 SSO 会话访问。
          </p>
          <div class="badges">
            <span>REST</span>
            <span>{{ schema?.info?.version || 'V5.4.0' }}</span>
            <span>JSON</span>
            <span>UTC+8 调度</span>
            <span>RS256 JWT</span>
          </div>
          <div class="quick-grid">
            <article>
              <small>服务地址</small>
              <strong>{{ serviceOrigin }}</strong>
              <p>当前部署的同源 API 地址</p>
            </article>
            <article>
              <small>认证方式</small>
              <strong>HttpOnly Cookie</strong>
              <p>企业门户 SSO 成功后自动建立会话</p>
            </article>
            <article>
              <small>数据格式</small>
              <strong>application/json</strong>
              <p>错误使用 HTTP 状态码与 detail 字段</p>
            </article>
          </div>
        </section>

        <section id="quickstart" class="doc-section">
          <p class="kicker">GETTING STARTED</p>
          <h2>首次调用</h2>
          <div class="steps">
            <article><b>01</b><h3>打开系统</h3><p>浏览器进入控制台，由企业门户完成身份认证。</p></article>
            <article><b>02</b><h3>建立会话</h3><p>SSO 回调写入本系统 HttpOnly Cookie，不暴露 JWT。</p></article>
            <article><b>03</b><h3>调用接口</h3><p>同源前端自动携带 Cookie，即可访问业务 API。</p></article>
          </div>
          <div class="notice info">
            <strong>浏览器调用</strong>
            <span>必须使用本系统同源地址。前端 Axios 已启用 withCredentials，不读取 JWT。</span>
          </div>
          <div class="code-card">
            <div class="code-head"><span>cURL 最小请求</span><button @click="copyCode('healthCurl')">复制</button></div>
            <pre><code>{{ codeText('healthCurl') }}</code></pre>
          </div>
        </section>

        <section id="authentication" class="doc-section">
          <p class="kicker">AUTHENTICATION</p>
          <h2>认证与登录</h2>
          <div class="notice warning">
            <strong>JWT 不进入浏览器存储</strong>
            <span>令牌只保存在服务端写入的 HttpOnly Cookie 中，不写入 localStorage、URL 或页面正文。</span>
          </div>
          <div class="table-wrap">
            <table>
              <thead><tr><th>请求头 / Cookie</th><th>必需</th><th>说明</th></tr></thead>
              <tbody>
                <tr><td><code>hzx_app_session</code></td><td><span class="pill required">是</span></td><td>门户 JWT 会话 Cookie，由 SSO 回调设置</td></tr>
                <tr><td><code>Content-Type</code></td><td><span class="pill optional">POST/PUT</span></td><td>写操作使用 <code>application/json</code></td></tr>
              </tbody>
            </table>
          </div>
          <h3>SSO 流程</h3>
          <ol class="flow-list">
            <li>未登录访问业务页面时跳转 <code>/api/auth/sso-redirect</code>。</li>
            <li>后端生成 state 并跳转企业门户登录。</li>
            <li>门户回跳一次性 code，后端调用 SSO exchange。</li>
            <li>使用门户 JWKS 验证 RS256 JWT 的签名、iss、aud、exp 和身份 claims。</li>
            <li>写入本系统 HttpOnly Cookie，并跳回原业务页面。</li>
          </ol>
          <h3>退出语义</h3>
          <div class="table-wrap">
            <table>
              <thead><tr><th>动作</th><th>接口</th><th>影响范围</th></tr></thead>
              <tbody>
                <tr><td>退出本系统</td><td><code>POST /api/auth/logout</code></td><td>只清除本系统 Cookie</td></tr>
                <tr><td>退出企业门户</td><td><code>GET /api/auth/logout/portal</code></td><td>清除本系统 Cookie，并顶层跳转门户退出</td></tr>
              </tbody>
            </table>
          </div>
        </section>

        <section id="conventions" class="doc-section">
          <p class="kicker">API CONVENTIONS</p>
          <h2>通用约定</h2>
          <div class="quick-grid two">
            <article><small>日期时间</small><strong>ISO 8601</strong><p>服务端数据库时间以配置时区为准</p></article>
            <article><small>分页</small><strong>部分列表支持 limit</strong><p>任务管理页面当前由前端分页</p></article>
          </div>
          <h3>成功响应</h3>
          <p>当前业务接口直接返回资源对象或数组；操作类接口通常返回 <code>{ success, message }</code>。</p>
          <h3>错误响应</h3>
          <div class="code-card">
            <div class="code-head"><span>HTTP 错误示例</span><button @click="copyCode('errorCurl')">复制</button></div>
            <pre><code>{{ codeText('errorCurl') }}</code></pre>
          </div>
        </section>

        <section
          v-for="(group, index) in visibleGroups"
          :id="`group-${index}`"
          :key="group.name"
          class="doc-section"
        >
          <p class="kicker">{{ tagKicker(group.name) }}</p>
          <h2>{{ group.name }}</h2>
          <p class="group-intro">{{ tagDescription(group.name) }}</p>
          <article
            v-for="op in group.operations"
            :id="op.anchor"
            :key="op.anchor"
            class="endpoint-card"
          >
            <header>
              <span class="method" :class="op.method">{{ op.method.toUpperCase() }}</span>
              <code>{{ op.path }}</code>
              <h3>{{ op.summary }}</h3>
            </header>
            <p v-if="op.description" class="endpoint-desc">{{ op.description }}</p>
            <div v-if="op.secured" class="auth-line">
              认证：<code>hzx_app_session</code> HttpOnly Cookie
            </div>
            <template v-if="op.parameters.length">
              <h4>请求参数</h4>
              <div class="table-wrap">
                <table>
                  <thead><tr><th>参数</th><th>位置</th><th>必填</th><th>类型</th><th>说明</th></tr></thead>
                  <tbody>
                    <tr v-for="param in op.parameters" :key="`${param.in}-${param.name}`">
                      <td><code>{{ param.name }}</code></td>
                      <td>{{ param.in }}</td>
                      <td><span class="pill" :class="param.required ? 'required' : 'optional'">{{ param.required ? '是' : '否' }}</span></td>
                      <td>{{ param.schema?.type || 'string' }}</td>
                      <td>{{ param.description || '—' }}</td>
                    </tr>
                  </tbody>
                </table>
              </div>
            </template>
            <template v-if="op.bodyFields.length">
              <h4>请求体</h4>
              <div class="table-wrap">
                <table>
                  <thead><tr><th>字段</th><th>必填</th><th>类型</th><th>说明</th></tr></thead>
                  <tbody>
                    <tr v-for="field in op.bodyFields" :key="field.name">
                      <td><code>{{ field.name }}</code></td>
                      <td><span class="pill" :class="field.required ? 'required' : 'optional'">{{ field.required ? '是' : '否' }}</span></td>
                      <td>{{ field.type }}</td>
                      <td>{{ field.description || '—' }}</td>
                    </tr>
                  </tbody>
                </table>
              </div>
            </template>
            <h4>请求示例</h4>
            <div class="code-card">
              <div class="code-head"><span>cURL</span><button @click="copyCode(op.anchor)">复制</button></div>
              <pre><code>{{ codeText(op.anchor) }}</code></pre>
            </div>
            <h4>响应状态</h4>
            <div class="response-grid">
              <div v-for="response in op.responses" :key="response.code">
                <span :class="responseClass(response.code)">{{ response.code }}</span>
                <p>{{ response.description || '—' }}</p>
              </div>
            </div>
          </article>
        </section>

        <section id="errors" class="doc-section">
          <p class="kicker">ERROR HANDLING</p>
          <h2>错误码</h2>
          <div class="table-wrap">
            <table>
              <thead><tr><th>HTTP</th><th>场景</th><th>调用方建议</th></tr></thead>
              <tbody>
                <tr v-for="item in errors" :key="item[0]">
                  <td><code>{{ item[0] }}</code></td><td>{{ item[1] }}</td><td>{{ item[2] }}</td>
                </tr>
              </tbody>
            </table>
          </div>
        </section>

        <section id="versions" class="doc-section">
          <p class="kicker">VERSIONS</p>
          <h2>版本与兼容</h2>
          <p>产品版本：<code>{{ schema?.info?.version || 'V5.4.0' }}</code>。新增响应字段保持兼容；删除字段或改变语义需通过版本记录明确通知。</p>
          <div class="timeline">
            <article><b>当前</b><span>JWT SSO、统一 API 文档和启动动画样式接入。</span></article>
            <article><b>V5.4.0</b><span>企业门户 SSO、独立 API 文档和登录后启动动画。</span></article>
            <article><b>V5.3.0</b><span>任务分类、审计、分页、响应式弹窗和执行机器 IP。</span></article>
          </div>
        </section>
      </main>

      <aside class="docs-toc" aria-label="本页目录">
        <p>本页目录</p>
        <a href="#overview">文档概览</a>
        <a href="#quickstart">首次调用</a>
        <a href="#authentication">认证与登录</a>
        <a href="#conventions">通用约定</a>
        <a v-for="(group, index) in visibleGroups" :key="group.name" :href="`#group-${index}`">{{ group.name }}</a>
        <a href="#errors">错误码</a>
        <a href="#versions">版本记录</a>
      </aside>
    </div>
    <button class="docs-menu" type="button" @click="menuOpen = !menuOpen">目录</button>
    <div v-if="menuOpen" class="menu-mask" @click="menuOpen = false"></div>
  </div>
</template>

<script setup>
import { computed, onMounted, ref } from 'vue'

const schema = ref(null)
const search = ref('')
const dark = ref(localStorage.getItem('hzx-docs-theme') === 'dark')
const menuOpen = ref(false)
const serviceOrigin = window.location.origin
const operations = ref([])
const codeSnippets = new Map()

const errors = [
  ['400', '请求参数或 JSON 格式错误', '修正输入后重试'],
  ['401', '未登录、会话过期或 JWT 无效', '重新进入系统完成门户登录'],
  ['403', '当前账号或请求来源无权访问', '联系管理员核对角色与来源白名单'],
  ['404', '资源不存在或备份文件丢失', '刷新列表并确认资源 ID'],
  ['422', '请求模型校验失败', '根据响应字段修正参数类型和必填项'],
  ['500', '服务端未处理异常', '记录时间并联系维护方，避免高频重试']
]

const groups = computed(() => {
  if (!schema.value) return []
  const map = new Map()
  for (const [path, methods] of Object.entries(schema.value.paths || {})) {
    for (const [method, operation] of Object.entries(methods)) {
      if (!['get', 'post', 'put', 'delete', 'patch'].includes(method)) continue
      const tag = operation.tags?.[0] || '其他接口'
      if (!map.has(tag)) map.set(tag, [])
      const anchor = `${method}-${path.replace(/[^a-zA-Z0-9]+/g, '-').replace(/^-|-$/g, '')}`
      const op = normalizeOperation(method, path, operation, anchor)
      map.get(tag).push(op)
      buildSnippet(op)
    }
  }
  return [...map.entries()].map(([name, items]) => ({ name, operations: items }))
})

const visibleGroups = computed(() => {
  const text = search.value.trim().toLowerCase()
  if (!text) return groups.value
  return groups.value
    .map((group) => ({
      ...group,
      operations: group.operations.filter((op) =>
        [group.name, op.path, op.summary, op.method, ...op.parameters.map((item) => item.name)]
          .join(' ')
          .toLowerCase()
          .includes(text)
      )
    }))
    .filter((group) => group.operations.length)
})

function normalizeOperation(method, path, operation, anchor) {
  const parameters = [...(operation.parameters || [])]
  return {
    method,
    path,
    anchor,
    summary: operation.summary || path,
    description: operation.description || '',
    parameters,
    bodyFields: bodyFields(operation),
    responses: Object.entries(operation.responses || {}).map(([code, response]) => ({
      code,
      description: response.description
    })),
    secured: Boolean(operation.security?.length)
  }
}

function resolveSchema(value) {
  if (!value) return {}
  if (value.$ref) {
    const name = value.$ref.split('/').pop()
    return schema.value?.components?.schemas?.[name] || value
  }
  return value
}

function bodyFields(operation) {
  const body = operation.requestBody?.content?.['application/json']?.schema
  const resolved = resolveSchema(body)
  const required = new Set(resolved.required || [])
  return Object.entries(resolved.properties || {}).map(([name, field]) => {
    const normalized = resolveSchema(field)
    return {
      name,
      required: required.has(name),
      type: normalized.type || (normalized.anyOf ? 'optional' : 'object'),
      description: normalized.description || ''
    }
  })
}

function requestBody(operation) {
  const body = operation.requestBody?.content?.['application/json']?.schema
  const resolved = resolveSchema(body)
  if (!resolved.properties) return null
  return Object.fromEntries(
    Object.entries(resolved.properties).map(([name, field]) => [name, exampleValue(resolveSchema(field))])
  )
}

function exampleValue(field) {
  if (field.example !== undefined) return field.example
  if (field.default !== undefined) return field.default
  if (field.type === 'boolean') return false
  if (field.type === 'integer' || field.type === 'number') return 0
  if (field.type === 'array') return []
  return ''
}

function buildSnippet(op) {
  const body = requestBody(op)
  const lines = [
    `curl -X ${op.method.toUpperCase()} \\`,
    `  "${serviceOrigin}${op.path}" \\`,
    '  -H "Cookie: hzx_app_session=<SSO会话>"'
  ]
  if (body) {
    lines[2] += ' \\'
    lines.push('  -H "Content-Type: application/json" \\')
    lines.push(`  -d '${JSON.stringify(body, null, 2)}'`)
  }
  codeSnippets.set(op.anchor, lines.join('\n'))
}

codeSnippets.set(
  'healthCurl',
  `curl "${serviceOrigin}/api/health"`
)
codeSnippets.set(
  'errorCurl',
  `HTTP/1.1 401 Unauthorized\nContent-Type: application/json\n\n{"detail":"未登录"}`
)

function codeText(key) {
  return codeSnippets.get(key) || ''
}

async function copyCode(key) {
  await navigator.clipboard.writeText(codeText(key))
}

function closeMenu() {
  menuOpen.value = false
}

function toggleTheme() {
  dark.value = !dark.value
  localStorage.setItem('hzx-docs-theme', dark.value ? 'dark' : 'light')
}

function tagDescription(name) {
  const tag = schema.value?.tags?.find((item) => item.name === name)
  return tag?.description || ''
}

function tagKicker(name) {
  return String(name).toUpperCase()
}

function responseClass(code) {
  if (String(code).startsWith('2')) return 'status ok'
  if (String(code).startsWith('4')) return 'status warn'
  return 'status danger'
}

onMounted(async () => {
  schema.value = await fetch('/openapi.json', { credentials: 'same-origin' }).then((response) => response.json())
  operations.value = groups.value.flatMap((group) => group.operations)
  if (dark.value) document.documentElement.classList.add('dark')
})
</script>
