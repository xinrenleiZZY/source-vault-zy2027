const state = {
  user: null,
  portalUrl: "",
  view: "overview",
  machines: [],
  overview: null,
  partsPart: "",
  partsItems: [],
  partsEmployees: [],
  partsEmployeeId: "",
  partsEmployeeOpen: false,
  partsEmployeeActive: 0,
  partsEmployeeQuery: "",
  partsDateRange: {
    open: false,
    appliedFrom: "",
    appliedTo: "",
    draftFrom: "",
    draftTo: "",
    viewMonth: "",
  },
  partNoteEditing: null,
  departments: [],
  departmentsLoaded: false,
  departmentsEditing: null,
  employeeData: { employees: [], machines: [] },
  timeline: { fingerprint: "", hostname: "" },
  hardwareReports: { listContext: null, reportId: null, detail: null },
  assetHistory: { employeeId: null, name: "" },
  hardwareReportPage: {
    loading: false,
    loaded: false,
    error: "",
    employees: [],
    items: [],
    searchTimer: 0,
    queued: false,
  },
  report: {
    data: null,
    loading: false,
    error: "",
    month: "",
    tab: "summary",
    search: "",
    pageSize: 20,
    page: 1,
    dept: "",
  },
};

// 企业门户偶发不可达（重启/网络抖动）时自动重连，页面无需手动刷新。
let reconnectTimer = null;
let reconnectAttempts = 0;
const RECONNECT_DELAY = 5000;
const RECONNECT_MAX = 24;

const titles = {
  overview: "运行概览",
  machines: "机器档案",
  employees: "人员配对",
  "hardware-reports": "硬件差异报告",
  departments: "部门配置",
  parts: "配件更换",
  reports: "月度报表",
  deploy: "安装部署",
  settings: "设置",
};

const $ = (selector, root = document) => root.querySelector(selector);
const $$ = (selector, root = document) => Array.from(root.querySelectorAll(selector));

function escapeHtml(value) {
  return String(value ?? "")
    .replaceAll("&", "&amp;").replaceAll("<", "&lt;").replaceAll(">", "&gt;")
    .replaceAll('"', "&quot;").replaceAll("'", "&#39;");
}

async function copyText(value) {
  if (navigator.clipboard && window.isSecureContext) {
    try {
      await navigator.clipboard.writeText(value);
      return true;
    } catch (_) {
      // HTTP intranet pages and some managed browsers reject the modern API.
    }
  }

  const textarea = document.createElement("textarea");
  textarea.value = value;
  textarea.setAttribute("readonly", "");
  textarea.style.position = "fixed";
  textarea.style.left = "-9999px";
  textarea.style.top = "0";
  textarea.style.opacity = "0";
  document.body.appendChild(textarea);
  textarea.focus();
  textarea.select();
  textarea.setSelectionRange(0, textarea.value.length);
  let copied = false;
  try {
    copied = document.execCommand("copy");
  } catch (_) {
    copied = false;
  } finally {
    textarea.remove();
  }
  return copied;
}

function formatTime(value) {
  if (!value) return "从未";
  return String(value).replace("T", " ").slice(0, 19);
}

function shortTime(value) {
  if (!value) return "—";
  const text = formatTime(value);
  return text.length >= 16 ? text.slice(5, 16) : text;
}

async function api(path, options = {}) {
  const headers = new Headers(options.headers || {});
  if (options.body && typeof options.body === "string" && !headers.has("Content-Type")) {
    headers.set("Content-Type", "application/json");
  }
  const response = await fetch(path, { ...options, headers, credentials: "include" });
  if (response.status === 401) {
    redirectToPortal();
    throw new Error("UNAUTHORIZED");
  }
  if (response.status === 403) {
    const data = await response.json().catch(() => ({}));
    showPermissionDenied(data.detail || "当前门户角色无权访问主机资产中心");
    throw new Error("FORBIDDEN");
  }
  const data = await response.json().catch(() => ({}));
  if (!response.ok) {
    const error = new Error(data.detail || `请求失败 (${response.status})`);
    error.status = response.status;
    throw error;
  }
  return data;
}

function redirectToPortal() {
  const back = window.location.pathname + window.location.search;
  window.location.replace("/api/auth/sso-redirect?path=" + encodeURIComponent(back));
}

function showPermissionDenied(message) {
  $("#permissionText").textContent = message;
  $("#permissionLayer").classList.remove("hidden");
  if (!state.portalUrl) {
    fetch("/api/auth/portal", { credentials: "include" })
      .then(response => response.json())
      .then(data => { state.portalUrl = data.web_url || ""; })
      .catch(() => {});
  }
}

function renderCurrentUser(user) {
  state.user = user;
  state.portalUrl = user.portal_url || state.portalUrl;
  const name = user.display_name || user.username || "门户用户";
  $("#portalName").textContent = name;
  $("#portalRoles").textContent = (user.roles || []).join(" · ") || "未分配角色";
  $("#portalAvatar").textContent = name.slice(0, 1).toUpperCase();
}

async function connect() {
  let me = null;
  try {
    me = await api("/api/auth/me");
    renderCurrentUser(me);
  } catch (error) {
    // me 失败：401 随即跳门户，403 走权限层；动画不进（层保持隐藏）
    if (error.message !== "UNAUTHORIZED") setServerState(false);
    if (error.message !== "UNAUTHORIZED" && error.message !== "FORBIDDEN") scheduleReconnect();
    if (window.HCCBoot) window.HCCBoot.reveal("error");
    return false;
  }
  if (window.HCCBoot) {
    try {
      window.HCCBoot.start(me);
    } catch (error) {
      console.warn("[hcc-boot] start failed", error);
    }
  }
  try {
    await loadOverview();
  } catch (error) {
    if (error.message !== "UNAUTHORIZED") setServerState(false);
    if (error.message === "UNAUTHORIZED" || error.message === "FORBIDDEN") {
      if (window.HCCBoot) window.HCCBoot.reveal("error");
      return false;
    }
    scheduleReconnect();
    if (window.HCCBoot) window.HCCBoot.dataFailed();
    return false;
  }
  $("#permissionLayer").classList.add("hidden");
  setServerState(true);
  resetReconnect();
  setupDeployCommands();
  return true;
}

function setServerState(ok) {
  $("#serverDot").classList.toggle("online", ok);
  $("#serverText").textContent = ok ? "服务在线" : "服务离线";
}

function resetReconnect() {
  reconnectAttempts = 0;
  if (reconnectTimer) {
    clearTimeout(reconnectTimer);
    reconnectTimer = null;
  }
}

function scheduleReconnect() {
  if (reconnectTimer || reconnectAttempts >= RECONNECT_MAX) return;
  reconnectAttempts += 1;
  reconnectTimer = setTimeout(async () => {
    reconnectTimer = null;
    try {
      const me = await api("/api/auth/me");
      renderCurrentUser(me);
      await refreshCurrent();
      setServerState(true);
      reconnectAttempts = 0;
    } catch (error) {
      if (error.message === "UNAUTHORIZED" || error.message === "FORBIDDEN") return;
      scheduleReconnect();
    }
  }, RECONNECT_DELAY);
}

async function loadVersion() {
  try {
    const response = await fetch("/api/version?target=web");
    const data = await response.json();
    if (response.ok) $("#appVersion").textContent = "V" + data.version;
  } catch (_) {}
}

// 部署页展示托盘当前发布版本；接口免认证，读取失败静默（保持占位符）
async function loadReleaseVersion() {
  const target = $("#releaseVersion");
  if (!target) return;
  try {
    const response = await fetch("/api/source/version?target=agent", { credentials: "include" });
    if (!response.ok) return;
    const data = await response.json();
    if (!data || !data.version) return;
    const date = data.date ? `（${data.date}）` : "";
    target.textContent = `V${data.version}${date}`;
  } catch (_) {
    // 静默失败：部署页其他内容与首次安装入口不受影响
  }
}

async function loadOverview() {
  const data = await api("/api/overview");
  state.overview = data;
  $("#metricTotal").textContent = data.total;
  $("#metricOnline").textContent = data.online;
  $("#metricToday").textContent = data.today_collected;
  $("#metricAbnormal").textContent = data.abnormal;
  $("#metricUnmatched").textContent = data.unmatched;
  $("#metricPendingReturns").textContent = data.pending_returns ?? 0;
  $("#changes7d").textContent = data.changes_7d;
  const percent = data.total ? Math.round(data.today_collected / data.total * 100) : 0;
  $("#todayPercent").textContent = `完成率 ${percent}%`;
  $("#syncTime").textContent = `更新于 ${formatTime(data.server_time).slice(11)}`;
  renderRecent(data.recent);
  renderTrend(data.trend);
  loadRecentRecords();
  if (window.HCCBoot) {
    try {
      window.HCCBoot.data(data);
    } catch (error) {
      console.warn("[hcc-boot] data failed", error);
    }
  }
}

function renderRecent(items) {
  if (!items.length) {
    $("#recentMachines").innerHTML = '<div class="empty-state">还没有机器接入，请到「安装部署」下载客户端。</div>';
    return;
  }
  $("#recentMachines").innerHTML = items.map(item => `
    <div class="machine-row">
      <div class="machine-ident">
        <strong>${escapeHtml(item.hostname || "未命名设备")}</strong>
        <small>${escapeHtml(item.os || "操作系统待采集")}</small>
      </div>
      <div class="person-cell">
        ${escapeHtml(item.employee_name || "未配对")}
        <small>${escapeHtml(item.department || "请补充人员资料")}</small>
      </div>
      <div class="ip-text">${escapeHtml(item.last_ip || "无 IP")}</div>
      <span class="status-pill ${statusClass(item)}">${statusText(item)}</span>
    </div>
  `).join("");
}

function renderTrend(items) {
  const byDay = new Map(items.map(item => [item.day, item.count]));
  const days = [];
  for (let i = 6; i >= 0; i--) {
    const d = new Date();
    d.setDate(d.getDate() - i);
    const key = `${d.getFullYear()}-${String(d.getMonth()+1).padStart(2,"0")}-${String(d.getDate()).padStart(2,"0")}`;
    days.push({ key, count: byDay.get(key) || 0 });
  }
  const max = Math.max(1, ...days.map(d => d.count));
  $("#trendChart").innerHTML = days.map(day => `
    <div class="bar-column">
      <b>${day.count || ""}</b>
      <div class="bar" style="height:${Math.max(4, day.count / max * 155)}px"></div>
      <small>${day.key.slice(5)}</small>
    </div>
  `).join("");
}

async function loadRecentRecords() {
  try {
    const data = await api("/api/records");
    const items = data.items.slice(0, 7);
    $("#recentRecords").innerHTML = items.length ? items.map(item => `
      <tr>
        <td><strong>${escapeHtml(item.hostname || item.fingerprint.slice(0, 12))}</strong></td>
        <td>${escapeHtml(item.employee_name || "未配对")}</td>
        <td>${escapeHtml(item.department || "—")}</td>
        <td><span class="tag">${kindText(item.kind)}</span></td>
        <td>${escapeHtml(item.result)}</td>
        <td>${formatTime(item.received_at)}</td>
      </tr>
    `).join("") : '<tr><td colspan="6" class="empty-cell">暂无上报流水</td></tr>';
  } catch (_) {}
}

function statusClass(item) {
  if (item.last_status === "异常") return "abnormal";
  return item.online ? "online" : "offline";
}
function statusText(item) {
  if (item.last_status === "异常") return "异常";
  return item.online ? "在线" : "离线";
}
function kindText(kind) {
  return ({ snapshot: "每日采集", heartbeat: "心跳", register: "注册" })[kind] || kind;
}

// 绑定/归还状态徽标：契约 3.1 的 binding_status、return_state、租约状态都走这里
const BINDING_PILL_CLASS = {
  "已绑定": "bound",
  "使用中": "bound",
  "未绑定": "unbound",
  "待验收": "pending",
  "设备回收": "recycled",
  "离职设备回收": "recycled",
  "已回收": "recycled",
  "离职回收": "recycled",
  "设备正常归还": "returned",
  "已归还": "returned",
};

function bindingPill(status) {
  const value = String(status || "").trim();
  if (!value) return '<span class="status-pill unbound">未绑定</span>';
  const cls = BINDING_PILL_CLASS[value] || "unbound";
  return `<span class="status-pill ${cls}">${escapeHtml(value)}</span>`;
}

// 兼容后端字段尚未下发 binding_status 的过渡期：有员工即视为已绑定
function machineBindingStatus(item) {
  if (item && item.binding_status) return item.binding_status;
  return item && item.employee_name ? "已绑定" : "未绑定";
}

function employeePill(status) {
  const value = String(status || "在职").trim() || "在职";
  let cls = "unbound";
  if (value === "在职") cls = "bound";
  else if (value === "离职") cls = "recycled";
  return `<span class="status-pill ${cls}">${escapeHtml(value)}</span>`;
}

async function loadMachines() {
  const q = encodeURIComponent($("#machineSearch").value.trim());
  const selected = encodeURIComponent($("#machineState").value);
  const department = encodeURIComponent($("#departmentFilter").value);
  const data = await api(`/api/machines?q=${q}&state=${selected}&department=${department}`);
  state.machines = data.items;
  $("#machineCount").textContent = data.items.length;
  $("#machineRows").innerHTML = data.items.length ? data.items.map(item => {
    const pending = item.pending_return;
    const bindingStatus = machineBindingStatus(item);
    const canUnbind = bindingStatus === "已绑定";
    const returnState = pending ? String(pending.status || item.return_state || "") : "";
    const canAccept = Boolean(pending) && returnState === "待验收";
    const hostname = escapeHtml(item.hostname || "该设备");
    return `
    <tr>
      <td><span class="status-pill ${statusClass(item)}">${statusText(item)}</span></td>
      <td><strong>${escapeHtml(item.hostname || "未命名")}</strong><br><small>${escapeHtml(item.os || "")}</small></td>
      <td>${escapeHtml(item.employee_name || "未配对")}</td>
      <td>${escapeHtml(item.department || "—")}<br><small>${escapeHtml(item.position || "")}</small></td>
      <td class="ip-text">${escapeHtml(item.last_ip || "—")}</td>
      <td>${escapeHtml(item.config?.处理器 || "—")}<br><small>${escapeHtml(item.config?.内存 || "")}</small></td>
      <td class="serial-text" title="${escapeHtml(item.device_serial || "")}">${escapeHtml(item.device_serial || "—")}</td>
      <td>${escapeHtml(item.onboard_date || "—")}</td>
      <td>${bindingPill(bindingStatus)}</td>
      <td>${formatTime(item.last_push_at)}</td>
      <td class="row-actions">
        <button class="link-button" data-detail="${encodeURIComponent(item.fingerprint)}">查看</button>
        <button class="link-button" data-timeline="${encodeURIComponent(item.fingerprint)}"
          data-hostname="${hostname}">历史轨迹</button>
        <button class="link-button" data-hardware-machine-reports="${encodeURIComponent(item.fingerprint)}"
          data-hostname="${hostname}">差异报告</button>
        ${canUnbind
          ? `<button class="link-button danger" data-unbind="${encodeURIComponent(item.fingerprint)}"
              data-hostname="${hostname}">解除绑定</button>`
          : `<button class="link-button" disabled
              title="当前绑定状态：${escapeHtml(bindingStatus)}，无法解除绑定">解除绑定</button>`}
        ${pending
          ? (canAccept
              ? `<button class="link-button success" data-accept-return="${escapeHtml(pending.id)}"
                  data-hostname="${hostname}">确认验收</button>`
              : `<button class="link-button" disabled
                  title="当前归还状态：${escapeHtml(returnState || "非待验收")}，无法确认验收">确认验收</button>`)
          : ""}
      </td>
    </tr>`;
  }).join("") : '<tr><td colspan="11" class="empty-cell">没有符合条件的机器</td></tr>';
  await ensureDepartments();
  renderDepartmentSelects();
  await loadPendingReturns();
}

/* ---------------------------------------------------------------- 部门主数据（全局缓存 + 下拉） */
async function fetchDepartments() {
  const data = await api("/api/departments");
  state.departments = Array.isArray(data.items) ? data.items : [];
  state.departmentsLoaded = true;
  return state.departments;
}

async function ensureDepartments() {
  if (state.departmentsLoaded) return state.departments;
  try {
    return await fetchDepartments();
  } catch (_) {
    // 部门接口失败不阻塞页面，下拉暂只保留「全部部门」，下次切换页面会重试
    return state.departments;
  }
}

function departmentNames() {
  return state.departments.map(item => item.name).filter(Boolean);
}

// 机器档案 / 人员配对的部门筛选统一取自 /api/departments
function renderDepartmentSelects() {
  const names = departmentNames();
  ["#departmentFilter", "#employeeDepartmentFilter"].forEach(selector => {
    const select = $(selector);
    if (!select) return;
    const current = select.value;
    select.innerHTML = '<option value="">全部部门</option>' +
      names.map(name => `<option value="${escapeHtml(name)}">${escapeHtml(name)}</option>`).join("");
    select.value = names.includes(current) ? current : "";
  });
}

// 机器档案页顶部「待验收归还」面板
async function loadPendingReturns() {
  const container = $("#pendingReturns");
  if (!container) return;
  try {
    const data = await api(`/api/return-requests?status=${encodeURIComponent("待验收")}&limit=100`);
    const items = data.items || [];
    $("#pendingReturnCount").textContent = items.length;
    if (!items.length) {
      container.innerHTML = '<div class="empty-state">暂无待验收归还申请，员工端提交后在「机器档案」这里确认验收。</div>';
      return;
    }
    container.innerHTML = items.map(item => `
      <div class="return-row">
        <div class="machine-ident">
          <strong>${escapeHtml(item.hostname || "未命名设备")}</strong>
          <small>${escapeHtml(item.device_serial || item.fingerprint || "")}</small>
        </div>
        <div class="person-cell">
          ${escapeHtml(item.employee_name || "未配对")}
          <small>${escapeHtml(item.department || "—")}</small>
        </div>
        <div><span class="tag amber">${escapeHtml(item.kind || "设备归还")}</span></div>
        <div class="return-time">提交于 ${formatTime(item.submitted_at)}</div>
        <div class="return-action">
          <button class="primary-button small" data-accept-return="${escapeHtml(item.id)}"
            data-hostname="${escapeHtml(item.hostname || "该设备")}">确认验收</button>
        </div>
      </div>
    `).join("");
  } catch (error) {
    container.innerHTML = `<div class="empty-state">待验收归还读取失败：${escapeHtml(error.message)}</div>`;
  }
}

async function loadEmployees() {
  const [employees, machines] = await Promise.all([
    api("/api/employees"),
    api("/api/machines"),
  ]);
  state.employeeData = {
    employees: Array.isArray(employees.items) ? employees.items : [],
    machines: Array.isArray(machines.items) ? machines.items : [],
  };
  await ensureDepartments();
  renderDepartmentSelects();
  renderEmployeesPage();
}

function employeeDepartmentFilter() {
  const select = $("#employeeDepartmentFilter");
  return select ? select.value : "";
}

function renderEmployeesPage() {
  const department = employeeDepartmentFilter();
  const employees = state.employeeData.employees
    .filter(item => !department || item.department === department);
  const machines = state.employeeData.machines
    .filter(item => !department || item.department === department);

  $("#employeeRows").innerHTML = employees.length ? employees.map(item => `
    <tr>
      <td><strong>${escapeHtml(item.employee_name)}</strong></td>
      <td>${escapeHtml(item.department || "—")}</td>
      <td>${escapeHtml(item.position || "—")}</td>
      <td>${escapeHtml(item.onboard_date || "—")}</td>
      <td>${formatTime(item.first_login_at)}</td>
      <td>${employeePill(item.status)}</td>
      <td>${escapeHtml(item.machine_count)}</td>
      <td>${escapeHtml(item.online_count)}</td>
      <td>${formatTime(item.last_push_at)}</td>
      <td class="row-actions">
        ${item.id !== undefined && item.id !== null
          ? `<button class="link-button" data-asset-history="${escapeHtml(item.id)}"
              data-employee-name="${escapeHtml(item.employee_name)}">设备资产查询</button>
            <button class="link-button" data-hardware-employee-reports="${escapeHtml(item.id)}"
              data-employee-name="${escapeHtml(item.employee_name)}">差异报告</button>
            <button class="link-button warn" data-employee-resign="${escapeHtml(item.id)}"
              data-employee-name="${escapeHtml(item.employee_name)}"
              data-employee-machines="${escapeHtml(item.machine_count ?? 0)}"
              ${item.status === "离职" ? 'disabled title="该人员已离职"' : ""}>离职确认</button>
            <button class="link-button danger" data-employee-delete="${escapeHtml(item.id)}"
              data-employee-name="${escapeHtml(item.employee_name)}">删除</button>`
          : '<span class="panel-note">—</span>'}
      </td>
    </tr>
  `).join("") : '<tr><td colspan="10" class="empty-cell">还没有员工配对数据</td></tr>';

  $("#bindingRows").innerHTML = machines.length ? machines.map(item => `
    <tr>
      <td><span class="status-pill ${
        item.enabled === false ? "disabled" : statusClass(item)
      }">${item.enabled === false ? "已禁用" : statusText(item)}</span></td>
      <td><strong>${escapeHtml(item.hostname || "未命名设备")}</strong></td>
      <td>${escapeHtml(item.employee_name || "未配对")}</td>
      <td>${escapeHtml(item.department || "—")}<br><small>${escapeHtml(item.position || "")}</small></td>
      <td class="ip-text">${escapeHtml(item.last_ip || "—")}</td>
      <td class="serial-text">${escapeHtml(item.device_serial || "—")}</td>
      <td>${bindingPill(machineBindingStatus(item))}</td>
      <td>V${escapeHtml(item.agent_version || "—")}</td>
      <td>${formatTime(item.last_push_at)}</td>
      <td class="row-actions">
        <button class="link-button" data-machine-toggle="${encodeURIComponent(item.fingerprint)}"
          data-machine-enabled="${item.enabled !== false}">
          ${item.enabled === false ? "启用" : "禁用"}
        </button>
        <button class="link-button danger" data-machine-delete="${encodeURIComponent(item.fingerprint)}"
          data-machine-name="${escapeHtml(item.hostname || item.fingerprint)}">删除</button>
      </td>
    </tr>
  `).join("") : '<tr><td colspan="10" class="empty-cell">还没有已绑定设备</td></tr>';
}

/* ---------------------------------------------------------------- 部门配置页 */
function hideDeptError() {
  const box = $("#deptError");
  if (box) box.classList.add("hidden");
}

function showDeptError(message) {
  const box = $("#deptError");
  const text = $("#deptErrorText");
  if (text) text.textContent = message || "部门读取失败";
  if (box) box.classList.remove("hidden");
}

function renderDeptRows() {
  const tbody = $("#deptRows");
  if (!tbody) return;
  const count = $("#deptCount");
  if (count) count.textContent = state.departments.length;
  if (!state.departments.length) {
    tbody.innerHTML = '<tr><td colspan="6" class="empty-cell">还没有部门，点击右上角「新增部门」创建。</td></tr>';
    return;
  }
  tbody.innerHTML = state.departments.map((item, index) => `
    <tr>
      <td>${index + 1}</td>
      <td><strong>${escapeHtml(item.name)}</strong></td>
      <td>${escapeHtml(item.employee_count ?? 0)}</td>
      <td>${escapeHtml(item.machine_count ?? 0)}</td>
      <td>${escapeHtml(item.sort_order ?? 0)}</td>
      <td class="row-actions">
        <button class="link-button" data-dept-edit="${escapeHtml(item.id)}">编辑</button>
        <button class="link-button danger" data-dept-delete="${escapeHtml(item.id)}"
          data-dept-name="${escapeHtml(item.name)}">删除</button>
      </td>
    </tr>
  `).join("");
}

async function loadDepartmentPage() {
  const tbody = $("#deptRows");
  hideDeptError();
  if (tbody) tbody.innerHTML = '<tr><td colspan="6" class="empty-cell">正在读取部门…</td></tr>';
  const count = $("#deptCount");
  if (count) count.textContent = "—";
  try {
    await fetchDepartments();
    renderDeptRows();
    renderDepartmentSelects();
  } catch (error) {
    if (error.message === "UNAUTHORIZED" || error.message === "FORBIDDEN") return;
    if (tbody) tbody.innerHTML = '<tr><td colspan="6" class="empty-cell">部门读取失败，请重试。</td></tr>';
    if (count) count.textContent = "0";
    showDeptError(error.message);
  }
}

function showDeptFormError(message) {
  const box = $("#deptFormError");
  if (!box) return;
  box.textContent = message || "";
  box.classList.toggle("hidden", !message);
}

function openDeptModal(item) {
  state.departmentsEditing = item && item.id !== undefined ? item.id : null;
  const title = $("#deptModalTitle");
  const sub = $("#deptModalSub");
  const nameInput = $("#deptNameInput");
  const sortInput = $("#deptSortInput");
  if (title) title.textContent = state.departmentsEditing === null ? "新增部门" : "编辑部门";
  if (sub) sub.textContent = state.departmentsEditing === null
    ? "部门名称将用于人员配对、设备筛选与报表分组"
    : "修改名称会同步更新该部门下人员与设备的部门字段";
  if (nameInput) nameInput.value = item ? String(item.name || "") : "";
  if (sortInput) sortInput.value = item && item.sort_order !== undefined ? String(item.sort_order) : "";
  showDeptFormError("");
  const modal = $("#deptModal");
  if (modal) modal.classList.add("open");
  if (nameInput) setTimeout(() => nameInput.focus(), 30);
}

function closeDeptModal() {
  const modal = $("#deptModal");
  if (modal) modal.classList.remove("open");
  state.departmentsEditing = null;
  showDeptFormError("");
}

async function refreshDepartmentsAfterMutation() {
  await fetchDepartments();
  renderDeptRows();
  renderDepartmentSelects();
}

async function saveDepartment() {
  const nameInput = $("#deptNameInput");
  const sortInput = $("#deptSortInput");
  const name = nameInput ? nameInput.value.trim() : "";
  const sortRaw = sortInput ? sortInput.value.trim() : "";
  if (!name) {
    showDeptFormError("请填写部门名称");
    return;
  }
  if (name.length > 32) {
    showDeptFormError("部门名称不能超过 32 字");
    return;
  }
  let sortOrder = null;
  if (sortRaw !== "") {
    const parsed = Number(sortRaw);
    if (!Number.isInteger(parsed) || parsed < 0) {
      showDeptFormError("排序号需填写非负整数");
      return;
    }
    sortOrder = parsed;
  }
  const editingId = state.departmentsEditing;
  const payload = { name };
  if (sortOrder !== null) payload.sort_order = sortOrder;
  const button = $("#deptSaveBtn");
  const originalText = button ? button.textContent : "保存";
  if (button) {
    button.disabled = true;
    button.textContent = "保存中…";
  }
  try {
    if (editingId === null) {
      await api("/api/departments", { method: "POST", body: JSON.stringify(payload) });
    } else {
      await api(`/api/departments/${encodeURIComponent(editingId)}`, {
        method: "PATCH",
        body: JSON.stringify(payload),
      });
    }
    closeDeptModal();
    await refreshDepartmentsAfterMutation();
    alert(editingId === null ? "部门已新增" : "部门已保存");
  } catch (error) {
    if (error.message === "UNAUTHORIZED" || error.message === "FORBIDDEN") return;
    showDeptFormError(error.message);
  } finally {
    if (button) {
      button.disabled = false;
      button.textContent = originalText;
    }
  }
}

async function deleteDepartment(encodedId, name) {
  if (!confirm(`确定删除部门「${name}」吗？\n\n有人员或设备引用时后端会拒绝删除。`)) {
    return;
  }
  try {
    await api(`/api/departments/${encodedId}`, { method: "DELETE" });
    await refreshDepartmentsAfterMutation();
    alert("部门已删除");
  } catch (error) {
    if (error.message === "UNAUTHORIZED" || error.message === "FORBIDDEN") return;
    alert("删除失败：" + error.message);
  }
}

// 配件更换页：类别 + 使用人 + 日期区间选择器（快捷项 + 双月日历）筛选 /api/parts-changes
function padDatePart(value) {
  return String(value).padStart(2, "0");
}

function dateKeyOf(date) {
  return `${date.getFullYear()}-${padDatePart(date.getMonth() + 1)}-${padDatePart(date.getDate())}`;
}

function parseDateKey(key) {
  const match = /^(\d{4})-(\d{2})-(\d{2})$/.exec(String(key || ""));
  if (!match) return null;
  const date = new Date(Number(match[1]), Number(match[2]) - 1, Number(match[3]));
  return Number.isNaN(date.getTime()) ? null : date;
}

function addDaysToDate(date, days) {
  const next = new Date(date.getFullYear(), date.getMonth(), date.getDate());
  next.setDate(next.getDate() + days);
  return next;
}

function addMonthsToDate(date, months) {
  return new Date(date.getFullYear(), date.getMonth() + months, 1);
}

function monthLabelOf(date) {
  return `${date.getFullYear()}年${date.getMonth() + 1}月`;
}

function renderPartCalendar(monthDate) {
  const year = monthDate.getFullYear();
  const month = monthDate.getMonth();
  const first = new Date(year, month, 1);
  const offset = (first.getDay() + 6) % 7;
  const days = new Date(year, month + 1, 0).getDate();
  const range = state.partsDateRange;
  const today = dateKeyOf(new Date());
  const cells = [];
  for (let i = 0; i < offset; i += 1) cells.push('<span class="part-cal-empty"></span>');
  for (let day = 1; day <= days; day += 1) {
    const key = dateKeyOf(new Date(year, month, day));
    const classes = ["part-cal-day"];
    if (key === range.draftFrom || key === range.draftTo) classes.push("is-edge");
    else if (range.draftFrom && range.draftTo && key > range.draftFrom && key < range.draftTo) {
      classes.push("in-range");
    }
    if (key === today) classes.push("is-today");
    cells.push(`<button type="button" class="${classes.join(" ")}" data-part-date="${key}" aria-label="${key}">${day}</button>`);
  }
  return `
    <div class="part-calendar">
      <div class="part-calendar-head">${monthLabelOf(monthDate)}</div>
      <div class="part-calendar-week">
        ${["一", "二", "三", "四", "五", "六", "日"].map(day => `<span>${day}</span>`).join("")}
      </div>
      <div class="part-calendar-grid">${cells.join("")}</div>
    </div>`;
}

function renderPartDateRange() {
  const range = state.partsDateRange;
  const triggerText = $("#partDateRangeText");
  if (triggerText) {
    triggerText.textContent = range.appliedFrom && range.appliedTo
      ? `${range.appliedFrom} ~ ${range.appliedTo}`
      : "选择日期";
  }
  const trigger = $("#partDateRangeTrigger");
  if (trigger) trigger.setAttribute("aria-expanded", range.open ? "true" : "false");
  const pop = $("#partDateRangePop");
  if (pop) pop.classList.toggle("hidden", !range.open);
  if (!range.open) return;
  const view = parseDateKey(range.viewMonth)
    || new Date(new Date().getFullYear(), new Date().getMonth(), 1);
  const next = addMonthsToDate(view, 1);
  const title = $("#partDateRangeTitle");
  if (title) title.textContent = `${monthLabelOf(view)} - ${monthLabelOf(next)}`;
  const calendars = $("#partDateRangeCalendars");
  if (calendars) calendars.innerHTML = renderPartCalendar(view) + renderPartCalendar(next);
  const status = $("#partDateRangeStatus");
  if (status) {
    status.textContent = range.draftFrom && range.draftTo
      ? `${range.draftFrom} ~ ${range.draftTo}`
      : (range.draftFrom ? `${range.draftFrom} ~ 选择结束日期` : "全部日期");
  }
}

function openPartDateRange() {
  const range = state.partsDateRange;
  range.open = true;
  range.draftFrom = range.appliedFrom;
  range.draftTo = range.appliedTo;
  const base = parseDateKey(range.appliedFrom) || new Date();
  range.viewMonth = dateKeyOf(new Date(base.getFullYear(), base.getMonth(), 1));
  renderPartDateRange();
}

function closePartDateRange(restore) {
  const range = state.partsDateRange;
  if (restore) {
    range.draftFrom = range.appliedFrom;
    range.draftTo = range.appliedTo;
  }
  range.open = false;
  renderPartDateRange();
}

function applyPartDateRange() {
  const range = state.partsDateRange;
  range.appliedFrom = range.draftFrom;
  range.appliedTo = range.draftTo;
  range.open = false;
  renderPartDateRange();
  loadParts();
}

function clearPartDateRangeDraft() {
  const range = state.partsDateRange;
  range.draftFrom = "";
  range.draftTo = "";
  renderPartDateRange();
}

function selectPartRangeShortcut(kind) {
  const range = state.partsDateRange;
  const today = new Date();
  let fromDate = today;
  let toDate = today;
  if (kind === "yesterday") {
    fromDate = addDaysToDate(today, -1);
    toDate = fromDate;
  } else if (kind === "last3") {
    fromDate = addDaysToDate(today, -2);
  } else if (kind === "last7") {
    fromDate = addDaysToDate(today, -6);
  } else if (kind === "last45") {
    fromDate = addDaysToDate(today, -44);
  }
  range.draftFrom = dateKeyOf(fromDate);
  range.draftTo = dateKeyOf(toDate);
  range.viewMonth = dateKeyOf(new Date(fromDate.getFullYear(), fromDate.getMonth(), 1));
  renderPartDateRange();
}

function selectPartCalendarDate(key) {
  if (!parseDateKey(key)) return;
  const range = state.partsDateRange;
  if (!range.draftFrom || (range.draftFrom && range.draftTo)) {
    range.draftFrom = key;
    range.draftTo = "";
  } else if (key < range.draftFrom) {
    range.draftTo = range.draftFrom;
    range.draftFrom = key;
  } else {
    range.draftTo = key;
  }
  renderPartDateRange();
}

function shiftPartCalendar(kind) {
  const range = state.partsDateRange;
  const view = parseDateKey(range.viewMonth) || new Date();
  let next = view;
  if (kind === "prev-year") next = addMonthsToDate(view, -12);
  else if (kind === "prev-month") next = addMonthsToDate(view, -1);
  else if (kind === "next-month") next = addMonthsToDate(view, 1);
  else if (kind === "next-year") next = addMonthsToDate(view, 12);
  range.viewMonth = dateKeyOf(next);
  renderPartDateRange();
}

function partEmployeeDisplayName(item) {
  if (!item) return "";
  const name = item.employee_name || item.name || `员工 ${item.id}`;
  return item.department ? `${name} · ${item.department}` : name;
}

function partEmployeeFilteredItems() {
  const query = String(state.partsEmployeeQuery || "").trim().toLowerCase();
  const items = Array.isArray(state.partsEmployees) ? state.partsEmployees : [];
  if (!query) return items;
  return items.filter(item => {
    const text = `${item.employee_name || item.name || ""} ${item.department || ""}`.toLowerCase();
    return text.includes(query);
  });
}

function partEmployeeOptionCount() {
  return 1 + Math.min(8, partEmployeeFilteredItems().length);
}

function renderPartEmployeeList() {
  const picker = $("#partEmployeePicker");
  const input = $("#partEmployeeInput");
  const list = $("#partEmployeeList");
  const pop = $("#partEmployeePop");
  const clear = $("#partEmployeeClear");
  const hint = $("#partEmployeeHint");
  if (!picker || !input || !list || !pop) return;
  const selected = (state.partsEmployees || []).find(item => String(item.id) === String(state.partsEmployeeId));
  if (document.activeElement !== input) input.value = selected ? partEmployeeDisplayName(selected) : "";
  input.setAttribute("aria-expanded", state.partsEmployeeOpen ? "true" : "false");
  if (clear) clear.classList.toggle("hidden", !state.partsEmployeeId);
  pop.classList.toggle("hidden", !state.partsEmployeeOpen);
  if (!state.partsEmployeeOpen) {
    if (hint) hint.classList.add("hidden");
    return;
  }
  const items = partEmployeeFilteredItems();
  const limit = 8;
  const shown = items.slice(0, limit);
  const totalOptions = 1 + shown.length;
  const active = Math.min(Math.max(0, state.partsEmployeeActive || 0), totalOptions - 1);
  state.partsEmployeeActive = active;
  list.innerHTML = `
    <button type="button" class="part-employee-option${active === 0 ? " active" : ""}" data-employee-id="" role="option">全部使用人</button>
    ${shown.map((item, index) => {
      const rowActive = active === index + 1;
      const rowSelected = String(item.id) === String(state.partsEmployeeId);
      return `<button type="button" class="part-employee-option${rowActive ? " active" : ""}${rowSelected ? " is-selected" : ""}"
        data-employee-id="${escapeHtml(item.id)}" role="option" aria-selected="${rowSelected ? "true" : "false"}">
        <span>${escapeHtml(item.employee_name || item.name || `员工 ${item.id}`)}</span>
        <small>${escapeHtml(item.department || "—")}</small>
      </button>`;
    }).join("")}
  `;
  if (hint) {
    if (!items.length) {
      hint.textContent = "未找到匹配的使用人";
      hint.classList.remove("hidden");
    } else if (items.length > limit) {
      hint.textContent = `共 ${items.length} 人，仅显示前 ${limit} 人，请继续输入缩小范围`;
      hint.classList.remove("hidden");
    } else {
      hint.textContent = "";
      hint.classList.add("hidden");
    }
  }
  const activeOption = list.querySelector(".part-employee-option.active");
  if (activeOption) activeOption.scrollIntoView({ block: "nearest" });
}

function openPartEmployeePicker() {
  state.partsEmployeeOpen = true;
  state.partsEmployeeQuery = "";
  state.partsEmployeeActive = 0;
  const input = $("#partEmployeeInput");
  if (input) {
    const selected = (state.partsEmployees || []).find(item => String(item.id) === String(state.partsEmployeeId));
    input.value = selected ? partEmployeeDisplayName(selected) : "";
    setTimeout(() => { input.focus(); input.select(); }, 0);
  }
  renderPartEmployeeList();
}

function closePartEmployeePicker(restore) {
  state.partsEmployeeOpen = false;
  state.partsEmployeeQuery = "";
  if (restore) {
    const input = $("#partEmployeeInput");
    const selected = (state.partsEmployees || []).find(item => String(item.id) === String(state.partsEmployeeId));
    if (input) input.value = selected ? partEmployeeDisplayName(selected) : "";
  }
  renderPartEmployeeList();
}

function selectPartEmployee(employeeId) {
  const value = employeeId === undefined || employeeId === null ? "" : String(employeeId);
  const item = (state.partsEmployees || []).find(entry => String(entry.id) === value) || null;
  state.partsEmployeeId = item ? String(item.id) : "";
  state.partsEmployeeOpen = false;
  state.partsEmployeeQuery = "";
  state.partsEmployeeActive = 0;
  const input = $("#partEmployeeInput");
  if (input) input.value = item ? partEmployeeDisplayName(item) : "";
  renderPartEmployeeList();
  loadParts();
}

function handlePartEmployeeKeydown(event) {
  const count = partEmployeeOptionCount();
  if (event.key === "ArrowDown") {
    event.preventDefault();
    state.partsEmployeeOpen = true;
    state.partsEmployeeActive = Math.min(count - 1, (state.partsEmployeeActive || 0) + 1);
    renderPartEmployeeList();
    return;
  }
  if (event.key === "ArrowUp") {
    event.preventDefault();
    state.partsEmployeeOpen = true;
    state.partsEmployeeActive = Math.max(0, (state.partsEmployeeActive || 0) - 1);
    renderPartEmployeeList();
    return;
  }
  if (event.key === "Enter") {
    event.preventDefault();
    if (!state.partsEmployeeOpen) {
      openPartEmployeePicker();
      return;
    }
    const index = state.partsEmployeeActive || 0;
    if (index === 0) {
      selectPartEmployee("");
      return;
    }
    const items = partEmployeeFilteredItems();
    const item = items[index - 1];
    if (item) selectPartEmployee(item.id);
    return;
  }
  if (event.key === "Escape") {
    event.preventDefault();
    event.stopPropagation();
    closePartEmployeePicker(true);
    return;
  }
  if (event.key === "Tab") {
    closePartEmployeePicker(true);
  }
}

async function ensurePartsEmployees() {
  if (state.partsEmployees.length) {
    renderPartEmployeeList();
    return;
  }
  try {
    const data = await api("/api/employees");
    state.partsEmployees = Array.isArray(data.items) ? data.items : [];
    renderPartEmployeeList();
  } catch (_) { /* 使用人筛选加载失败时保留「全部使用人」 */ }
}

function partFiltersQuery(includeLimit) {
  const params = new URLSearchParams();
  const part = state.partsPart || "";
  const employeeId = state.partsEmployeeId || "";
  const range = state.partsDateRange;
  const from = range.appliedFrom || "";
  const to = range.appliedTo || "";
  if (part) params.set("part", part);
  if (employeeId) params.set("employee_id", employeeId);
  if (from) params.set("from", from);
  if (to) params.set("to", to);
  if (includeLimit) params.set("limit", "200");
  return { params, from, to, employeeId };
}

function setPartLoading(on) {
  const loading = $("#partLoading");
  if (loading) loading.classList.toggle("hidden", !on);
}

function hidePartError() {
  const box = $("#partError");
  if (box) box.classList.add("hidden");
}

function showPartError(message) {
  const box = $("#partError");
  const text = $("#partErrorText");
  if (text) text.textContent = message || "配件更换记录读取失败";
  if (box) box.classList.remove("hidden");
}

function truncatePartNote(value, max) {
  const text = String(value || "");
  return text.length > max ? `${text.slice(0, max)}…` : text;
}

function renderPartsRows() {
  const items = Array.isArray(state.partsItems) ? state.partsItems : [];
  const count = $("#partsCount");
  if (count) count.textContent = `共 ${items.length} 条`;
  const tbody = $("#partRows");
  if (!tbody) return;
  tbody.innerHTML = items.length ? items.map(item => {
    const note = String(item.note || "").trim();
    const operator = String(item.note_operator || "").trim();
    return `
      <tr>
        <td>${escapeHtml(formatTime(item.detected_at))}</td>
        <td><strong>${escapeHtml(item.hostname || "未命名设备")}</strong><br><small class="serial-text">${escapeHtml((item.fingerprint || "").slice(0, 16))}</small></td>
        <td>${escapeHtml(item.employee_name || "未配对")}</td>
        <td>${escapeHtml(item.department || "—")}</td>
        <td><span class="tag amber">${escapeHtml(item.part || item.field || "—")}</span><br><small>${escapeHtml(item.field || "")}</small></td>
        <td>${escapeHtml(item.old_value || "—")}</td>
        <td>${escapeHtml(item.new_value || "—")}</td>
        <td class="part-note-cell">
          ${note
            ? `<span class="part-note-text" title="${escapeHtml(note)}">${escapeHtml(truncatePartNote(note, 24))}</span>
               ${operator ? `<small class="part-note-operator">${escapeHtml(operator)}</small>` : ""}`
            : '<span class="panel-note">—</span>'}
        </td>
        <td class="row-actions">
          <button class="link-button" data-part-note="${escapeHtml(item.id)}">备注</button>
        </td>
      </tr>`;
  }).join("") : '<tr><td colspan="9" class="empty-cell">暂无配件更换记录</td></tr>';
}

async function loadParts() {
  const { params } = partFiltersQuery(true);
  hidePartError();
  setPartLoading(true);
  ensurePartsEmployees();
  renderPartDateRange();
  try {
    const data = await api(`/api/parts-changes?${params.toString()}`);
    state.partsItems = Array.isArray(data.items) ? data.items : [];
    setPartLoading(false);
    renderPartsRows();
  } catch (error) {
    setPartLoading(false);
    if (error.message === "UNAUTHORIZED" || error.message === "FORBIDDEN") return;
    showPartError(error.message);
  }
}

/* ---------------------------------------------------------------- 配件变更备注 */
function findPartChange(id) {
  return (state.partsItems || []).find(item => String(item.id) === String(id)) || null;
}

function closePartNoteModal() {
  const modal = $("#partNoteModal");
  if (modal) modal.classList.remove("open");
  state.partNoteEditing = null;
}

function openPartNoteModal(id) {
  const item = findPartChange(id);
  if (!item) {
    alert("未找到该配件变更记录，请刷新后重试");
    return;
  }
  state.partNoteEditing = item;
  const sub = $("#partNoteSub");
  if (sub) {
    const meta = [
      item.hostname || "未命名设备",
      item.employee_name || "未配对",
      item.part || item.field || "—",
      formatTime(item.detected_at),
    ];
    sub.textContent = meta.join(" · ");
  }
  const input = $("#partNoteInput");
  if (input) input.value = String(item.note || "");
  const metaBox = $("#partNoteMeta");
  if (metaBox) {
    metaBox.textContent = item.note_operator
      ? `上次由 ${item.note_operator} 修改${item.note_updated_at ? " · " + formatTime(item.note_updated_at) : ""}`
      : "暂无备注";
  }
  const modal = $("#partNoteModal");
  if (modal) modal.classList.add("open");
  if (input) setTimeout(() => input.focus(), 30);
}

async function savePartNote(noteOverride) {
  const item = state.partNoteEditing;
  if (!item) return;
  const input = $("#partNoteInput");
  const note = noteOverride !== undefined
    ? String(noteOverride)
    : (input ? String(input.value || "") : "");
  const trimmed = note.trim();
  if (trimmed.length > 500) {
    alert("备注不能超过 500 字");
    return;
  }
  const button = $("#partNoteSaveBtn");
  const originalText = button ? button.textContent : "保存";
  if (button) {
    button.disabled = true;
    button.textContent = "保存中…";
  }
  try {
    await api(`/api/parts-changes/${encodeURIComponent(item.id)}/note`, {
      method: "PUT",
      body: JSON.stringify({ note: trimmed }),
    });
    closePartNoteModal();
    alert(trimmed ? "备注已保存" : "备注已清空");
    await loadParts();
  } catch (error) {
    if (error.message === "UNAUTHORIZED" || error.message === "FORBIDDEN") return;
    alert("保存备注失败：" + error.message);
  } finally {
    const nextButton = $("#partNoteSaveBtn");
    if (nextButton) {
      nextButton.disabled = false;
      nextButton.textContent = originalText;
    }
  }
}

async function exportPartChanges() {
  const { params, from, to } = partFiltersQuery(false);
  if (from && to && from > to) {
    alert("开始日期不能晚于结束日期");
    return;
  }
  const button = $("#partExportBtn");
  const originalText = button ? button.textContent : "导出 Excel";
  if (button) {
    button.disabled = true;
    button.textContent = "导出中…";
  }
  try {
    const query = params.toString();
    const response = await fetch(`/api/parts-changes/export.xlsx${query ? "?" + query : ""}`, {
      credentials: "include",
    });
    if (response.status === 401) return redirectToPortal();
    if (response.status === 403) {
      const data = await response.json().catch(() => ({}));
      return showPermissionDenied(data.detail || "当前角色无权导出配件更换记录");
    }
    if (!response.ok) {
      const data = await response.json().catch(() => ({}));
      throw new Error(data.detail || "配件更换记录导出失败");
    }
    const blob = await response.blob();
    const url = URL.createObjectURL(blob);
    const anchor = document.createElement("a");
    anchor.href = url;
    anchor.download = `配件更换记录_${from || "全部"}_${to || "全部"}.xlsx`;
    anchor.click();
    URL.revokeObjectURL(url);
  } catch (error) {
    alert(error.message);
  } finally {
    if (button) {
      button.disabled = false;
      button.textContent = originalText;
    }
  }
}

async function toggleMachineBinding(encodedFingerprint, enabled) {
  try {
    await api(`/api/machines/${encodedFingerprint}/enabled`, {
      method: "PATCH",
      body: JSON.stringify({ enabled: !enabled }),
    });
    await loadEmployees();
  } catch (error) {
    alert("操作失败：" + error.message);
  }
}

async function deleteMachineBinding(encodedFingerprint, hostname) {
  if (!confirm(`确定删除设备“${hostname}”吗？\n\n删除后设备将从列表移除，机器端会在下一次心跳时自动卸载托盘。`)) {
    return;
  }
  try {
    const result = await api(`/api/machines/${encodedFingerprint}`, { method: "DELETE" });
    alert(result.tray_removal || "设备已删除");
    await loadEmployees();
  } catch (error) {
    alert("删除失败：" + error.message);
  }
}

// 解除绑定：设备标记为「设备回收」，托盘下次上报收到 409 后要求重新登录
async function unbindMachine(encodedFingerprint, hostname) {
  if (!confirm("解除后该设备标记为设备回收，员工端需重新登录资料才能继续采集\n\n" +
    `确定解除设备“${hostname}”的绑定吗？`)) {
    return;
  }
  try {
    const result = await api(`/api/machines/${encodedFingerprint}/unbind`, { method: "POST" });
    const status = (result && result.binding_status) || "设备回收";
    alert(`已解除绑定，设备已标记为「${status}」。`);
    await loadMachines();
  } catch (error) {
    alert("解除绑定失败：" + error.message);
  }
}

// 确认验收：POST /api/return-requests/{id}/accept
async function acceptReturn(requestId, hostname) {
  if (!confirm(`确认验收设备“${hostname}”的归还申请吗？\n\n验收后设备将解除绑定并标记归还状态。`)) {
    return;
  }
  try {
    const result = await api(`/api/return-requests/${encodeURIComponent(requestId)}/accept`, {
      method: "POST",
    });
    const status = (result && result.machine && result.machine.binding_status) || "已验收";
    alert(`已确认验收，设备已标记为「${status}」。`);
    await loadMachines();
  } catch (error) {
    alert("确认验收失败：" + error.message);
  }
}

async function showMachineDetail(encodedFingerprint) {
  const item = await api(`/api/machines/${encodedFingerprint}`);
  const config = item.config || {};
  const fields = [
    ["计算机名", item.hostname], ["使用人", item.employee_name || "未配对"],
    ["部门 / 职务", [item.department, item.position].filter(Boolean).join(" / ")],
    ["设备序列号", item.device_serial], ["入职时间", item.onboard_date],
    ["首次登录（激活）时间", item.first_login_at],
    ["绑定状态", bindingPill(machineBindingStatus(item)), true],
    ["归还状态", [item.return_kind, item.return_state].filter(Boolean).join(" / ")],
    ["解绑时间", item.unbound_at],
    ["IP 地址", item.last_ip], ["操作系统", item.os || config.操作系统],
    ["采集源", config.采集源], ["处理器", config.处理器], ["主板", config.主板],
    ["内存", config.内存], ["核显", config.核显], ["独显", config.独显],
    ["显示器", config.显示器], ["磁盘 1", config.磁盘1], ["磁盘 2", config.磁盘2],
    ["最后在线", item.last_seen], ["最近采集", item.last_push_at],
  ];
  const history = (item.history || []).slice(0, 8).map(row => `
    <div class="history-row"><span>${escapeHtml(row.day)} · ${escapeHtml(row.source || "")}</span><b>${escapeHtml(row.status)}</b></div>
  `).join("");
  const leases = (item.leases || []).map(lease => `
    <div class="detail-record">
      <div class="detail-record-main">
        <b>${escapeHtml(lease.employee_name || "未配对")}</b>
        <span>${escapeHtml([lease.department, lease.position].filter(Boolean).join(" / ") || "—")} · 领用 ${formatTime(lease.assigned_at)}${lease.released_at ? ` · 归还 ${formatTime(lease.released_at)}${lease.release_kind ? " · " + escapeHtml(lease.release_kind) : ""}` : ""}</span>
      </div>
      ${bindingPill(lease.status)}
    </div>
  `).join("");
  const returns = (item.return_requests || []).map(row => `
    <div class="detail-record">
      <div class="detail-record-main">
        <b>${escapeHtml(row.kind || "归还申请")}</b>
        <span>提交 ${formatTime(row.submitted_at)}${row.accepted_at ? ` · 验收 ${formatTime(row.accepted_at)}${row.accepted_by ? "（" + escapeHtml(row.accepted_by) + "）" : ""}` : ""}</span>
      </div>
      ${bindingPill(row.status)}
    </div>
  `).join("");
  $("#detailContent").innerHTML = `
    <h2 class="detail-title">${escapeHtml(item.hostname || "机器详情")}</h2>
    <p class="detail-sub">机器指纹 ${escapeHtml(item.fingerprint)}</p>
    <div class="detail-grid">${fields.map(([label, value, raw]) => `
      <div class="detail-field"><span>${escapeHtml(label)}</span><b>${raw ? value : escapeHtml(value || "—")}</b></div>
    `).join("")}</div>
    <div class="detail-actions">
      <button class="ghost-button" data-timeline="${encodeURIComponent(item.fingerprint)}"
        data-hostname="${escapeHtml(item.hostname || "该设备")}">查看历史轨迹</button>
      <button class="ghost-button" data-hardware-machine-reports="${encodeURIComponent(item.fingerprint)}"
        data-hostname="${escapeHtml(item.hostname || "该设备")}">硬件差异报告</button>
    </div>
    <div class="detail-section"><h4>领用档案</h4>${leases || '<div class="empty-state">暂无领用档案</div>'}</div>
    <div class="detail-section"><h4>归还记录</h4>${returns || '<div class="empty-state">暂无归还记录</div>'}</div>
    <div class="detail-section"><h4>最近采集记录</h4>${history || '<div class="empty-state">暂无历史</div>'}</div>
  `;
  $("#detailModal").classList.add("open");
}

/* ---------------------------------------------------------------- 机器历史轨迹 */
const TIMELINE_TONES = ["accent", "warn", "danger", "muted", "info"];

function decodeFingerprint(value) {
  try {
    return decodeURIComponent(String(value || ""));
  } catch (_) {
    return String(value || "");
  }
}

function timelineTone(tone) {
  const value = String(tone || "").trim();
  return TIMELINE_TONES.includes(value) ? value : "muted";
}

// 轨迹事件 type → 中文小标签；未知 type 保留原文，便于后端扩展时不丢信息
const TIMELINE_TYPE_LABELS = {
  first_seen: "首次接入",
  first_login: "首次登录",
  lease_in: "人员绑定",
  lease_out: "解除绑定",
  return_submit: "提交归还",
  return_accept: "确认验收",
  return_cancel: "申请取消",
};

function timelineTypeLabel(type) {
  const value = String(type || "").trim();
  if (!value) return "事件";
  return TIMELINE_TYPE_LABELS[value] || value;
}

function closeTimelineModal() {
  const modal = $("#timelineModal");
  if (modal) modal.classList.remove("open");
}

function renderMachineTimeline(item) {
  const content = $("#timelineContent");
  if (!content) return;
  const events = Array.isArray(item.timeline) ? item.timeline : [];
  const fingerprint = item.fingerprint || decodeFingerprint(state.timeline.fingerprint);
  const header = `
    <h2 class="detail-title">${escapeHtml(item.hostname || state.timeline.hostname || "机器历史轨迹")}</h2>
    <p class="detail-sub">机器指纹 ${escapeHtml(fingerprint)}</p>
    <div class="timeline-meta">
      <span class="timeline-meta-item">设备序列号 <b class="serial-text">${escapeHtml(item.device_serial || "—")}</b></span>
      <span class="timeline-meta-item">首次登录（激活） <b>${escapeHtml(item.first_login_at || "—")}</b></span>
      <span class="timeline-meta-item">当前绑定状态 ${bindingPill(machineBindingStatus(item))}</span>
      <span class="timeline-meta-item">共 <b>${events.length}</b> 条事件</span>
    </div>`;
  const body = events.length ? `
    <ol class="timeline-list">
      ${events.map(event => `
        <li class="timeline-item timeline-${timelineTone(event.tone)}">
          <span class="timeline-dot" aria-hidden="true"></span>
          <div class="timeline-card">
            <div class="timeline-row">
              <time class="timeline-time">${escapeHtml(event.time || "—")}</time>
              <span class="timeline-badge">${escapeHtml(timelineTypeLabel(event.type))}</span>
            </div>
            <strong class="timeline-title">${escapeHtml(event.title || "事件")}</strong>
            ${event.detail ? `<p class="timeline-detail">${escapeHtml(event.detail)}</p>` : ""}
          </div>
        </li>
      `).join("")}
    </ol>`
    : '<div class="empty-state timeline-empty">暂无历史轨迹，设备首次登录、人员绑定、解除绑定或归还验收后会记录在这里。</div>';
  const help = '<p class="timeline-help">口径说明：设备「首次登录（激活）」= 该设备第一次有人登录的时间；人员「首次登录（激活）」= 该员工第一次登录设备的时间；每次人员绑定的领用/激活时间见上方「人员绑定」事件。</p>';
  content.innerHTML = header + body + help;
}

async function showMachineTimeline(encodedFingerprint, hostname) {
  state.timeline = {
    fingerprint: encodedFingerprint || "",
    hostname: hostname || "",
  };
  const content = $("#timelineContent");
  if (content) {
    content.innerHTML = `
      <h2 class="detail-title">${escapeHtml(state.timeline.hostname || "机器历史轨迹")}</h2>
      <p class="detail-sub">机器指纹 ${escapeHtml(decodeFingerprint(state.timeline.fingerprint))}</p>
      <div class="timeline-loading">正在读取历史轨迹…</div>
    `;
  }
  const modal = $("#timelineModal");
  if (modal) modal.classList.add("open");
  try {
    const item = await api(`/api/machines/${state.timeline.fingerprint}`);
    renderMachineTimeline(item);
  } catch (error) {
    if (error.message === "UNAUTHORIZED" || error.message === "FORBIDDEN") return;
    if (content) {
      content.innerHTML = `
        <h2 class="detail-title">机器历史轨迹</h2>
        <p class="detail-sub">机器指纹 ${escapeHtml(decodeFingerprint(state.timeline.fingerprint))}</p>
        <div class="timeline-error">
          <span>${escapeHtml(error.message || "历史轨迹读取失败")}</span>
          <button class="ghost-button" data-timeline-retry>重试</button>
        </div>
      `;
    }
  }
}

async function deleteEmployee(encodedId, employeeName) {
  const name = decodeFingerprint(employeeName);
  if (!confirm(`确定删除人员「${name}」吗？\n\n删除后该人员会从人员配对列表移除；若仍有在绑设备，需先在机器档案解除绑定。`)) {
    return;
  }
  try {
    await api(`/api/employees/${encodeURIComponent(encodedId)}`, { method: "DELETE" });
    await loadEmployees();
    alert(`人员「${name}」已删除`);
  } catch (error) {
    if (error.message === "UNAUTHORIZED" || error.message === "FORBIDDEN") return;
    alert("删除失败：" + error.message);
  }
}

/* ---------------------------------------------------------------- 离职确认 */
async function resignEmployee(encodedId, employeeName, machineCount) {
  const name = decodeFingerprint(employeeName);
  const count = Number(machineCount) || 0;
  if (!confirm(`确定对人员「${name}」执行离职确认吗？\n\n将回收该人员当前在绑的 ${count} 台设备（等效批量解除绑定），员工端会在 10 秒内进入重新登录。`)) {
    return;
  }
  try {
    const result = await api(`/api/employees/${encodeURIComponent(encodedId)}/resign`, {
      method: "POST",
    });
    const unboundRaw = result && (result.unbound_count ?? result.unboundCount);
    const unbound = Number.isFinite(Number(unboundRaw)) ? Number(unboundRaw) : 0;
    const reportsRaw = result && (result.reports_created ?? result.reportsCreated
      ?? (Array.isArray(result.report_ids) ? result.report_ids.length : undefined));
    const reportsCreated = Number.isFinite(Number(reportsRaw)) ? Number(reportsRaw) : null;
    await loadEmployees();
    if (reportsCreated === null) {
      alert(`已回收 ${unbound} 台设备`);
    } else {
      alert(`已回收 ${unbound} 台设备，并生成 ${reportsCreated} 份硬件差异报告`);
    }
  } catch (error) {
    if (error.message === "UNAUTHORIZED" || error.message === "FORBIDDEN") return;
    alert("离职确认失败：" + error.message);
  }
}

/* ---------------------------------------------------------------- 硬件差异报告 */
const HARDWARE_FIELD_DEFS = [
  { label: "CPU", keys: ["CPU", "cpu", "处理器"] },
  { label: "内存", keys: ["内存", "memory", "Memory", "mem"] },
  { label: "硬盘", keys: ["硬盘", "磁盘", "disks", "Disks", "disk", "Disk"] },
  { label: "显卡", keys: ["显卡", "GPU", "gpu", "gpus", "GPUs", "独显", "核显"] },
];

const HARDWARE_DIFF_GROUPS = [
  { change: "配件缺失", cls: "missing" },
  { change: "配件更换", cls: "changed" },
  { change: "新增硬件", cls: "added" },
];

function formatHardwareValue(value) {
  if (value === undefined || value === null || value === "") return "—";
  if (Array.isArray(value)) {
    const parts = value.map(item => {
      if (item === null || item === undefined) return "";
      if (typeof item === "object") return String(item.name || item.model || item.label || "").trim();
      return String(item).trim();
    }).filter(Boolean);
    return parts.length ? parts.join(" / ") : "—";
  }
  if (typeof value === "object") {
    return String(value.name || value.model || value.summary || "").trim() || "—";
  }
  return String(value);
}

function hardwareFieldValue(hardware, field) {
  if (!hardware || typeof hardware !== "object") return "—";
  for (const key of field.keys) {
    if (Object.prototype.hasOwnProperty.call(hardware, key)) {
      const formatted = formatHardwareValue(hardware[key]);
      if (formatted && formatted !== "—") return formatted;
    }
  }
  return "—";
}

const HARDWARE_REPORTS_EMPTY_TEXT = "暂无硬件差异报告。员工提交「离职设备归还」或管理员执行「离职确认」后，系统会自动生成入职基线与离职快照的对比报告。";

function hardwareReportIncomplete(item) {
  if (!item) return false;
  return String(item.status || "").trim() === "资料不完整"
    || item.incomplete === true
    || item.data_complete === false
    || item.dataComplete === false;
}

function hardwareIncompleteBadge(item) {
  if (!hardwareReportIncomplete(item)) return "";
  if (String((item && item.status) || "").trim() === "资料不完整") return "";
  return '<span class="tag hw-incomplete-tag">资料不完整</span>';
}

function hardwareStatusPill(status) {
  const value = String(status || "一致").trim() || "一致";
  let cls = "recycled";
  if (value === "一致") cls = "bound";
  else if (value === "资料不完整") cls = "pending";
  return `<span class="status-pill ${cls}">${escapeHtml(value)}</span>`;
}

function renderHardwareCard(title, collectedAt, hardware, tone) {
  return `
    <div class="hw-card hw-card-${tone}">
      <div class="hw-card-head">
        <span class="hw-card-title">${escapeHtml(title)}</span>
        <time class="hw-card-time">${escapeHtml(collectedAt ? formatTime(collectedAt) : "—")}</time>
      </div>
      ${HARDWARE_FIELD_DEFS.map(field => `
        <div class="hw-row">
          <span>${escapeHtml(field.label)}</span>
          <b>${escapeHtml(hardwareFieldValue(hardware, field))}</b>
        </div>
      `).join("")}
    </div>`;
}

function renderHardwareDiff(diff) {
  const status = String((diff && diff.status) || "").trim();
  const items = Array.isArray(diff && diff.items) ? diff.items : [];
  if (status === "一致" || !items.length) {
    return `
      <div class="hw-consistent">
        <span class="hw-consistent-icon">✓</span>
        <div><b>硬件一致</b><small>入职基线与离职当前硬件无差异。</small></div>
      </div>`;
  }
  const groups = new Map();
  items.forEach((item, index) => {
    const raw = item || {};
    const change = String(raw.change || "其他").trim() || "其他";
    if (!groups.has(change)) groups.set(change, []);
    groups.get(change).push({ item: raw, index });
  });
  const known = HARDWARE_DIFF_GROUPS.map(group => group.change);
  const order = known.filter(change => groups.has(change))
    .concat(Array.from(groups.keys()).filter(change => !known.includes(change)));
  return `
    <div class="hw-diff">
      <div class="hw-diff-summary">
        <span class="status-pill pending">发现 ${items.length} 处差异</span>
      </div>
      ${order.map(change => {
        const meta = HARDWARE_DIFF_GROUPS.find(group => group.change === change) || { cls: "other" };
        const rows = groups.get(change) || [];
        return `
          <section class="hw-diff-group hw-diff-${meta.cls}">
            <header class="hw-diff-head">
              <b>${escapeHtml(change)}</b>
              <span>${rows.length} 项</span>
            </header>
            ${rows.map(({ item, index }) => {
              const hasNote = Boolean(item.note && String(item.note).trim());
              return `
                <div class="hw-diff-item${hasNote ? " has-note" : ""}">
                  <div class="hw-diff-cat">
                    ${escapeHtml(item.category || "—")}
                    ${hasNote ? '<span class="hw-note-flag">已备注</span>' : ""}
                  </div>
                  <div class="hw-diff-values">
                    <span class="hw-diff-before">${escapeHtml(item.baseline || "—")}</span>
                    <i class="hw-diff-arrow">→</i>
                    <span class="hw-diff-after">${escapeHtml(item.current || "—")}</span>
                  </div>
                  ${item.detail ? `<p class="hw-diff-detail">${escapeHtml(item.detail)}</p>` : ""}
                  <label class="hw-note-field">
                    <span>备注</span>
                    <input class="hw-note-input" data-note-index="${index}" maxlength="500"
                      value="${escapeHtml(item.note || "")}" placeholder="可填写人工备注，如：正常更换 / 已报修 / 公司允许">
                  </label>
                </div>`;
            }).join("")}
          </section>`;
      }).join("")}
    </div>`;
}

function hardwareReportEmployeeMeta(employeeId, employeeName) {
  const pools = [
    ...(state.hardwareReportPage.employees || []),
    ...(state.employeeData.employees || []),
  ];
  return pools.find(item => item && (
    (employeeId !== undefined && employeeId !== null && String(item.id) === String(employeeId))
    || (!employeeId && item.employee_name === employeeName)
  )) || {};
}

function renderHardwareReportDetail(data) {
  const employee = data.employee || {};
  const machine = data.machine || {};
  const baseline = data.baseline || {};
  const current = data.current || {};
  const diff = data.diff || {};
  const rawStatus = String(data.status || diff.status || "").trim();
  const status = rawStatus || (Array.isArray(diff.items) && diff.items.length ? "有差异" : "一致");
  const incomplete = status === "资料不完整" || hardwareReportIncomplete(data);
  const employeeId = employee.id !== undefined && employee.id !== null
    ? employee.id
    : (data.employee_id !== undefined && data.employee_id !== null ? data.employee_id : "—");
  const exportHref = data.export_xlsx
    || `/api/hardware-reports/${encodeURIComponent(data.id)}/export.xlsx`;
  const content = $("#hardwareReportContent");
  if (!content) return;
  state.hardwareReports.detail = data;
  content.innerHTML = `
    <h2 class="detail-title">硬件差异报告</h2>
    <p class="detail-sub">报告编号 ${escapeHtml(data.id ?? "—")} · ${escapeHtml(formatTime(data.created_at))}</p>
    <div class="hw-report-head">
      <div class="hw-head-item"><span>员工姓名</span><b>${escapeHtml(employee.name || data.employee_name || "—")}</b></div>
      <div class="hw-head-item"><span>工号</span><b>${escapeHtml(employeeId)}</b></div>
      <div class="hw-head-item"><span>设备序列号</span><b class="serial-text">${escapeHtml(machine.device_serial || data.device_serial || "—")}</b></div>
      <div class="hw-head-item"><span>主机名</span><b>${escapeHtml(machine.hostname || data.hostname || "—")}</b></div>
      <div class="hw-head-item"><span>报告时间</span><b>${escapeHtml(formatTime(data.created_at))}</b></div>
      <div class="hw-head-item"><span>报告状态</span>${hardwareStatusPill(status)}</div>
    </div>
    ${incomplete ? '<div class="hw-incomplete-note">资料不完整：缺少入职基线或离职快照，无法完成完整比对，本报告仅作归档参考。</div>' : ""}
    <div class="hw-remark">
      <label class="hw-remark-label">管理员备注</label>
      <textarea class="hw-remark-input" maxlength="500"
        placeholder="可填写整份报告的说明，如：差异均为正常损耗，已按公司规定处理">${escapeHtml(data.remark || "")}</textarea>
      <p class="hw-remark-hint">备注用于说明正常变更 / 丢失 / 报修情况，保存后会写入报告并同步到导出的 Excel。</p>
    </div>
    <div class="hw-compare">
      ${renderHardwareCard("入职基线", baseline.collected_at, baseline.hardware, "baseline")}
      ${renderHardwareCard("离职当前", current.collected_at, current.hardware, "current")}
    </div>
    <div class="detail-section"><h4>差异清单</h4>${incomplete && !(Array.isArray(diff.items) && diff.items.length)
      ? '<div class="hw-incomplete-note">资料不完整：缺少入职基线或离职快照，无法生成差异清单。</div>'
      : renderHardwareDiff(diff)}</div>
    <div class="hw-note-actions">
      <button class="primary-button small" data-save-hardware-notes>保存备注</button>
      <span class="hw-note-status"></span>
    </div>
    <div class="hw-report-actions">
      <a class="primary-button small" href="${escapeHtml(exportHref)}" download>导出 Excel</a>
      <button class="ghost-button" data-print-hardware-report>打印 / 导出 PDF</button>
      <button class="ghost-button" data-print-signoff>打印签收单</button>
    </div>
    <p class="hw-archive-hint">基线 / 差异报告归档保留，不随设备删除。</p>
    <p class="hw-report-foot">提示：点击「打印 / 导出 PDF」按当前报告版式打印；点击「打印签收单」输出 A4 离职资产签收单（含签字栏），可在打印对话框选择「另存为 PDF」。</p>
  `;
  const modal = $("#hardwareReportModal");
  if (modal) modal.classList.add("open");
}

function closeHardwareReportModal() {
  const modal = $("#hardwareReportModal");
  if (modal) modal.classList.remove("open");
}

function closeReportListModal() {
  const modal = $("#reportListModal");
  if (modal) modal.classList.remove("open");
}

function renderHardwareReportList(data, context) {
  const items = Array.isArray(data.items) ? data.items : [];
  const content = $("#reportListContent");
  if (!content) return;
  const who = context && context.title ? String(context.title) : "";
  content.innerHTML = `
    <h2 class="detail-title">硬件差异报告</h2>
    <p class="detail-sub">${escapeHtml(who)}${who ? " · " : ""}共 ${items.length} 份报告</p>
    ${items.length ? `
      <div class="hw-report-list">
        ${items.map(item => `
          <button type="button" class="hw-report-row" data-hardware-report-id="${escapeHtml(item.id)}">
            <div class="hw-report-row-main">
              <strong>${escapeHtml(item.hostname || "未命名设备")}</strong>
              <small>${escapeHtml(item.device_serial || "—")} · ${escapeHtml(formatTime(item.created_at))}</small>
              <p>${escapeHtml(item.summary || "—")}</p>
            </div>
            ${hardwareStatusPill(item.status || "一致")}
            ${hardwareIncompleteBadge(item)}
            ${item.remark ? '<span class="tag amber">有备注</span>' : ""}
            <span class="hw-report-row-arrow">查看报告 →</span>
          </button>
        `).join("")}
      </div>`
    : `<div class="empty-state hw-report-empty">${escapeHtml(HARDWARE_REPORTS_EMPTY_TEXT)}</div>`}
  `;
  const modal = $("#reportListModal");
  if (modal) modal.classList.add("open");
}

async function openHardwareReportList(kind, key, title) {
  state.hardwareReports.listContext = { kind, key, title };
  const content = $("#reportListContent");
  if (content) {
    content.innerHTML = `
      <h2 class="detail-title">硬件差异报告</h2>
      <p class="detail-sub">${escapeHtml(title || "")}</p>
      <div class="timeline-loading">正在读取报告列表…</div>
    `;
  }
  const modal = $("#reportListModal");
  if (modal) modal.classList.add("open");
  const path = kind === "employee"
    ? `/api/employees/${encodeURIComponent(key)}/hardware-reports`
    : `/api/machines/${encodeURIComponent(key)}/hardware-reports`;
  try {
    const data = await api(path);
    renderHardwareReportList(data, state.hardwareReports.listContext);
  } catch (error) {
    if (error.message === "UNAUTHORIZED" || error.message === "FORBIDDEN") return;
    if (content) {
      content.innerHTML = `
        <h2 class="detail-title">硬件差异报告</h2>
        <p class="detail-sub">${escapeHtml(title || "")}</p>
        <div class="timeline-error">
          <span>${escapeHtml(error.message || "报告列表读取失败")}</span>
          <button class="ghost-button" data-hardware-report-retry>重试</button>
        </div>
      `;
    }
  }
}

async function openHardwareReportDetail(encodedReportId) {
  state.hardwareReports.reportId = encodedReportId;
  closeReportListModal();
  const content = $("#hardwareReportContent");
  if (content) {
    content.innerHTML = '<h2 class="detail-title">硬件差异报告</h2><div class="timeline-loading">正在读取报告详情…</div>';
  }
  const modal = $("#hardwareReportModal");
  if (modal) modal.classList.add("open");
  try {
    const data = await api(`/api/hardware-reports/${encodeURIComponent(encodedReportId)}`);
    renderHardwareReportDetail(data);
  } catch (error) {
    if (error.message === "UNAUTHORIZED" || error.message === "FORBIDDEN") return;
    if (content) {
      content.innerHTML = `
        <h2 class="detail-title">硬件差异报告</h2>
        <div class="timeline-error">
          <span>${escapeHtml(error.message || "报告详情读取失败")}</span>
          <button class="ghost-button" data-hardware-report-detail-retry>重试</button>
        </div>
      `;
    }
  }
}

function printHardwareReport() {
  const modal = $("#hardwareReportModal");
  if (!modal || !modal.classList.contains("open")) return;
  document.body.classList.add("printing-report");
  window.print();
}

/* ---------------------------------------------------------------- 差异项备注保存 */
function collectHardwareReportNotes() {
  const items = [];
  $$("#hardwareReportContent .hw-note-input").forEach(input => {
    const index = Number(input.dataset.noteIndex);
    if (!Number.isInteger(index) || index < 0) return;
    items.push({ index, note: String(input.value || "").trim() });
  });
  return items;
}

async function saveHardwareReportNotes() {
  const data = state.hardwareReports.detail;
  if (!data || data.id === undefined || data.id === null) {
    alert("报告尚未加载完成");
    return;
  }
  const remarkInput = $("#hardwareReportContent .hw-remark-input");
  const remark = remarkInput ? String(remarkInput.value || "").trim() : "";
  const items = collectHardwareReportNotes();
  const button = $("[data-save-hardware-notes]");
  const originalText = button ? button.textContent : "保存备注";
  const status = $("#hardwareReportContent .hw-note-status");
  if (button) {
    button.disabled = true;
    button.textContent = "保存中…";
  }
  if (status) status.textContent = "";
  try {
    const result = await api(`/api/hardware-reports/${encodeURIComponent(data.id)}/notes`, {
      method: "PUT",
      body: JSON.stringify({ remark, items }),
    });
    const updated = (result && result.diff) ? result : data;
    renderHardwareReportDetail(updated);
    const nextStatus = $("#hardwareReportContent .hw-note-status");
    if (nextStatus) nextStatus.textContent = "备注已保存";
    alert("备注已保存");
  } catch (error) {
    if (error.message === "UNAUTHORIZED" || error.message === "FORBIDDEN") return;
    alert("保存备注失败：" + error.message);
  } finally {
    const nextButton = $("[data-save-hardware-notes]");
    if (nextButton) {
      nextButton.disabled = false;
      nextButton.textContent = originalText;
    }
  }
}

/* ---------------------------------------------------------------- A4 离职资产签收单 */
function formatPrintTime() {
  const now = new Date();
  const pad = value => String(value).padStart(2, "0");
  return `${now.getFullYear()}-${pad(now.getMonth() + 1)}-${pad(now.getDate())} `
    + `${pad(now.getHours())}:${pad(now.getMinutes())}:${pad(now.getSeconds())}`;
}

function renderHardwareSignoff(data, remark, notes) {
  const sheet = $("#hardwareSignoffSheet");
  if (!sheet) return;
  const employee = data.employee || {};
  const machine = data.machine || {};
  const baseline = data.baseline || {};
  const current = data.current || {};
  const diff = data.diff || {};
  const items = Array.isArray(diff.items) ? diff.items : [];
  const status = String(data.status || diff.status || (items.length ? "有差异" : "一致")).trim() || "一致";
  const incomplete = status === "资料不完整";
  const employeeId = employee.id !== undefined && employee.id !== null
    ? employee.id
    : (data.employee_id !== undefined && data.employee_id !== null ? data.employee_id : "—");
  const meta = hardwareReportEmployeeMeta(employeeId, employee.name || data.employee_name);
  const department = employee.department || meta.department || "—";
  const position = employee.position || meta.position || "—";
  const hardwareRows = HARDWARE_FIELD_DEFS.map(field => `
    <tr>
      <th>${escapeHtml(field.label)}</th>
      <td>${escapeHtml(hardwareFieldValue(baseline.hardware, field))}</td>
      <td>${escapeHtml(hardwareFieldValue(current.hardware, field))}</td>
    </tr>`).join("");
  const diffRows = items.length ? items.map((item, index) => `
    <tr>
      <td>${escapeHtml(item.category || "—")}</td>
      <td>${escapeHtml(item.change || "—")}</td>
      <td>${escapeHtml(item.baseline || "—")}</td>
      <td>${escapeHtml(item.current || "—")}</td>
      <td>${escapeHtml(notes.get(index) || item.note || "")}</td>
    </tr>`).join("")
    : (incomplete
      ? '<tr><td colspan="5" class="signoff-consistent">资料不完整，无差异清单</td></tr>'
      : '<tr><td colspan="5" class="signoff-consistent">硬件一致，无差异项</td></tr>');
  sheet.innerHTML = `
    <div class="signoff-page">
      <header class="signoff-head">
        <div class="signoff-brand">
          <b>HCC 主机资产中心</b>
          <span>HOST CONFIGURATION CENTER</span>
        </div>
        <div class="signoff-meta">
          报告编号：${escapeHtml(data.id ?? "—")}<br>
          打印时间：${escapeHtml(formatPrintTime())}
        </div>
      </header>
      <h1 class="signoff-title">离职资产签收单</h1>
      <p class="signoff-subtitle">硬件差异报告（入职基线 vs 离职当前）</p>
      <section class="signoff-basic">
        <div><b>员工姓名：</b>${escapeHtml(employee.name || data.employee_name || "—")}</div>
        <div><b>工号：</b>${escapeHtml(employeeId)}</div>
        <div><b>部门：</b>${escapeHtml(department)}</div>
        <div><b>职务：</b>${escapeHtml(position)}</div>
        <div><b>设备序列号：</b>${escapeHtml(machine.device_serial || data.device_serial || "—")}</div>
        <div><b>主机名：</b>${escapeHtml(machine.hostname || data.hostname || "—")}</div>
        <div><b>入职基线采集时间：</b>${escapeHtml(baseline.collected_at ? formatTime(baseline.collected_at) : "—")}</div>
        <div><b>离职快照采集时间：</b>${escapeHtml(current.collected_at ? formatTime(current.collected_at) : "—")}</div>
        <div><b>报告状态：</b>${escapeHtml(status)}</div>
      </section>
      <div class="signoff-remark"><b>管理员备注：</b>${escapeHtml(remark || "—")}</div>
      <h2 class="signoff-section-title">一、硬件对比</h2>
      <table class="signoff-table">
        <thead><tr><th>项目</th><th>入职基线</th><th>离职当前</th></tr></thead>
        <tbody>${hardwareRows}</tbody>
      </table>
      <h2 class="signoff-section-title">二、差异清单</h2>
      <table class="signoff-table">
        <thead><tr><th>类别</th><th>变更类型</th><th>基线</th><th>当前</th><th>备注</th></tr></thead>
        <tbody>${diffRows}</tbody>
      </table>
      <section class="signoff-sign">
        <div>员工签字：<span class="signoff-line"></span></div>
        <div>管理员签字：<span class="signoff-line"></span></div>
        <div>日期：<span class="signoff-line"></span></div>
      </section>
      <footer class="signoff-foot">基线 / 差异报告归档保留，不随设备删除。本单一式两份，员工与管理员各执一份。</footer>
    </div>`;
}

function printHardwareSignoff() {
  const data = state.hardwareReports.detail;
  if (!data) {
    alert("报告尚未加载完成");
    return;
  }
  const remarkInput = $("#hardwareReportContent .hw-remark-input");
  const remark = remarkInput ? String(remarkInput.value || "").trim() : String(data.remark || "");
  const notes = new Map();
  $$("#hardwareReportContent .hw-note-input").forEach(input => {
    notes.set(Number(input.dataset.noteIndex), String(input.value || "").trim());
  });
  renderHardwareSignoff(data, remark, notes);
  document.body.classList.add("printing-signoff");
  window.print();
}

/* ---------------------------------------------------------------- 人员设备资产查询 */
function assetStatusPill(status) {
  const value = String(status || "使用中").trim() || "使用中";
  const cls = value === "使用中" ? "bound" : (value === "已归还" ? "returned" : "unbound");
  return `<span class="status-pill ${cls}">${escapeHtml(value)}</span>`;
}

function closeAssetHistory() {
  const modal = $("#assetHistoryModal");
  if (modal) modal.classList.remove("open");
}

function toggleAssetLease(button) {
  const index = String(button.dataset.assetLeaseToggle || "");
  const row = document.querySelector(`#assetHistoryContent [data-asset-lease-detail="${index}"]`);
  if (!row) return;
  const collapsed = row.classList.toggle("hidden");
  const count = button.dataset.assetChangesCount || "0";
  button.textContent = collapsed ? `展开 ${count} 项` : "收起";
}

function renderAssetHistory(data) {
  const content = $("#assetHistoryContent");
  if (!content) return;
  const employee = data.employee || {};
  const active = Array.isArray(data.active) ? data.active : [];
  const leases = Array.isArray(data.leases) ? data.leases : [];
  const employeeId = employee.id !== undefined && employee.id !== null
    ? employee.id
    : (state.assetHistory.employeeId ?? "—");
  const header = `
    <h2 class="detail-title">设备资产查询 · ${escapeHtml(employee.name || state.assetHistory.name || "—")}</h2>
    <p class="detail-sub">工号 ${escapeHtml(employeeId)} · 入职时间 ${escapeHtml(employee.onboard_date || "—")}</p>
    <div class="asset-meta">
      <div class="asset-meta-item"><span>员工姓名</span><b>${escapeHtml(employee.name || "—")}</b></div>
      <div class="asset-meta-item"><span>工号</span><b>${escapeHtml(employeeId)}</b></div>
      <div class="asset-meta-item"><span>部门</span><b>${escapeHtml(employee.department || "—")}</b></div>
      <div class="asset-meta-item"><span>职务</span><b>${escapeHtml(employee.position || "—")}</b></div>
      <div class="asset-meta-item"><span>状态</span>${employeePill(employee.status || "在职")}</div>
      <div class="asset-meta-item"><span>首次登录（激活）</span><b>${escapeHtml(formatTime(employee.first_login_at))}</b></div>
    </div>`;
  if (!active.length && !leases.length) {
    content.innerHTML = `${header}<div class="empty-state asset-empty">暂无该人员的设备资产记录。</div>`;
    return;
  }
  const activeHtml = `
    <div class="detail-section">
      <h4>正在使用 <span class="asset-count">${active.length} 台</span></h4>
      ${active.length ? `
        <div class="asset-active-grid">
          ${active.map(machine => `
            <div class="asset-active-card">
              <div class="asset-active-head">
                <b>${escapeHtml(machine.hostname || "未命名设备")}</b>
                <span class="serial-text">${escapeHtml(machine.device_serial || "—")}</span>
              </div>
              <div class="asset-kv"><span>领用时间</span><b>${escapeHtml(formatTime(machine.assigned_at))}</b></div>
              <div class="asset-kv"><span>最近在线</span><b>${escapeHtml(formatTime(machine.last_seen))}</b></div>
              <div class="asset-hardware">
                ${HARDWARE_FIELD_DEFS.map(field => `
                  <div><span>${escapeHtml(field.label)}</span><b>${escapeHtml(hardwareFieldValue(machine.hardware, field))}</b></div>
                `).join("")}
              </div>
              <div class="asset-change-count">配件变更 <b>${escapeHtml(machine.changes_count ?? 0)}</b> 次</div>
            </div>
          `).join("")}
        </div>`
        : '<div class="empty-state asset-empty-inline">当前没有正在使用的设备。</div>'}
    </div>`;
  const leaseHtml = `
    <div class="detail-section">
      <h4>领用 / 归还历史 <span class="asset-count">${leases.length} 条</span></h4>
      ${leases.length ? `
        <div class="table-wrap asset-table-wrap">
          <table class="asset-table">
            <thead>
              <tr><th>设备</th><th>序列号</th><th>领用时间</th><th>归还时间</th><th>归还类型</th><th>状态</th><th>配件变更</th></tr>
            </thead>
            <tbody>
              ${leases.map((lease, index) => {
                const changes = Array.isArray(lease.changes) ? lease.changes : [];
                const status = lease.released_at ? "已归还" : (lease.status || "使用中");
                return `
                  <tr class="asset-lease-row">
                    <td><strong>${escapeHtml(lease.hostname || "—")}</strong></td>
                    <td class="serial-text">${escapeHtml(lease.device_serial || "—")}</td>
                    <td>${escapeHtml(formatTime(lease.assigned_at))}</td>
                    <td>${lease.released_at ? escapeHtml(formatTime(lease.released_at)) : "—"}</td>
                    <td>${escapeHtml(lease.release_kind || "—")}</td>
                    <td>${assetStatusPill(status)}</td>
                    <td>${changes.length
                      ? `<button class="link-button" data-asset-lease-toggle="${index}"
                          data-asset-changes-count="${changes.length}">展开 ${changes.length} 项</button>`
                      : '<span class="panel-note">无</span>'}</td>
                  </tr>
                  <tr class="asset-lease-detail hidden" data-asset-lease-detail="${index}">
                    <td colspan="7">
                      ${changes.length ? `
                        <div class="asset-change-inline">
                          ${changes.map(change => `
                            <div class="asset-change-line">
                              <time>${escapeHtml(formatTime(change.detected_at))}</time>
                              <span class="tag amber">${escapeHtml(change.part || "—")}</span>
                              <span class="asset-change-field">${escapeHtml(change.field || "")}</span>
                              <small>${escapeHtml(change.old_value || "—")} → ${escapeHtml(change.new_value || "—")}</small>
                            </div>
                          `).join("")}
                        </div>`
                        : '<span class="panel-note">该次领用期间未检测到配件变更。</span>'}
                    </td>
                  </tr>`;
              }).join("")}
            </tbody>
          </table>
        </div>`
        : '<div class="empty-state asset-empty-inline">暂无领用 / 归还记录。</div>'}
    </div>`;
  const groups = leases.filter(lease => Array.isArray(lease.changes) && lease.changes.length);
  const changesHtml = `
    <div class="detail-section">
      <h4>配件变更记录 <span class="asset-count">${groups.reduce((sum, lease) => sum + lease.changes.length, 0)} 条</span></h4>
      ${groups.length ? groups.map(lease => `
        <div class="asset-change-group">
          <header class="asset-change-group-head">
            <b>${escapeHtml(lease.hostname || "未命名设备")}</b>
            <span class="serial-text">${escapeHtml(lease.device_serial || "—")}</span>
            <span class="asset-change-group-period">${escapeHtml(formatTime(lease.assigned_at))} ~ ${lease.released_at ? escapeHtml(formatTime(lease.released_at)) : "使用中"}</span>
            <span class="asset-count">${lease.changes.length} 项</span>
          </header>
          <div class="table-wrap asset-table-wrap">
            <table class="asset-table asset-change-table">
              <thead><tr><th>时间</th><th>设备</th><th>配件</th><th>字段</th><th>变更前</th><th>变更后</th></tr></thead>
              <tbody>
                ${lease.changes.map(change => `
                  <tr>
                    <td>${escapeHtml(formatTime(change.detected_at))}</td>
                    <td>${escapeHtml(lease.hostname || "—")}</td>
                    <td><span class="tag amber">${escapeHtml(change.part || "—")}</span></td>
                    <td>${escapeHtml(change.field || "—")}</td>
                    <td>${escapeHtml(change.old_value || "—")}</td>
                    <td>${escapeHtml(change.new_value || "—")}</td>
                  </tr>
                `).join("")}
              </tbody>
            </table>
          </div>
        </div>
      `).join("") : '<div class="empty-state asset-empty-inline">在岗期间未检测到配件变更。</div>'}
    </div>`;
  content.innerHTML = header + activeHtml + leaseHtml + changesHtml;
}

async function openAssetHistory(encodedId, employeeName) {
  state.assetHistory = { employeeId: encodedId, name: employeeName || "" };
  const content = $("#assetHistoryContent");
  if (content) {
    content.innerHTML = `
      <h2 class="detail-title">设备资产查询</h2>
      <p class="detail-sub">${escapeHtml(employeeName || "")}</p>
      <div class="timeline-loading">正在读取设备资产记录…</div>
    `;
  }
  const modal = $("#assetHistoryModal");
  if (modal) modal.classList.add("open");
  try {
    const data = await api(`/api/employees/${encodeURIComponent(encodedId)}/asset-history`);
    renderAssetHistory(data);
  } catch (error) {
    if (error.message === "UNAUTHORIZED" || error.message === "FORBIDDEN") return;
    if (content) {
      content.innerHTML = `
        <h2 class="detail-title">设备资产查询</h2>
        <p class="detail-sub">${escapeHtml(employeeName || "")}</p>
        <div class="timeline-error">
          <span>${escapeHtml(error.message || "设备资产记录读取失败")}</span>
          <button class="ghost-button" data-asset-history-retry>重试</button>
        </div>
      `;
    }
  }
}

/* ---------------------------------------------------------------- 硬件差异报告独立页面 */
function hardwareReportPageFilters() {
  const employee = $("#hwReportEmployee");
  const status = $("#hwReportStatus");
  const search = $("#hwReportSearch");
  return {
    employeeId: employee ? employee.value : "",
    status: status ? status.value : "",
    q: search ? search.value.trim() : "",
  };
}

function renderHardwareReportEmployeeOptions(employees) {
  const select = $("#hwReportEmployee");
  if (!select) return;
  const current = select.value;
  const rows = (Array.isArray(employees) ? employees : []).filter(item =>
    item && item.id !== undefined && item.id !== null && item.employee_name);
  select.innerHTML = '<option value="">全部人员</option>' + rows.map(item => `
    <option value="${escapeHtml(item.id)}">${escapeHtml(item.employee_name)}${item.department ? "（" + escapeHtml(item.department) + "）" : ""}</option>
  `).join("");
  select.value = rows.some(item => String(item.id) === current) ? current : "";
}

async function ensureHardwareReportEmployees(force) {
  const page = state.hardwareReportPage;
  if (!force && Array.isArray(page.employees) && page.employees.length) {
    return page.employees;
  }
  try {
    const data = await api("/api/employees");
    page.employees = Array.isArray(data.items) ? data.items : [];
  } catch (error) {
    if (error.message === "UNAUTHORIZED" || error.message === "FORBIDDEN") throw error;
    page.employees = [];
  }
  return page.employees;
}

function renderHardwareReportsError(message) {
  const box = $("#hwReportsError");
  const text = $("#hwReportsErrorText");
  const summary = $("#hwReportSummary");
  const list = $("#hwReportsList");
  if (text) text.textContent = message || "硬件差异报告读取失败";
  if (box) box.classList.remove("hidden");
  if (summary) summary.textContent = "加载失败";
  if (list) list.innerHTML = "";
}

async function loadHardwareReportsPage(options = {}) {
  const page = state.hardwareReportPage;
  if (page.loading) {
    page.queued = true;
    return;
  }
  page.loading = true;
  page.error = "";
  const loading = $("#hwReportsLoading");
  const errorBox = $("#hwReportsError");
  const list = $("#hwReportsList");
  const summary = $("#hwReportSummary");
  if (loading) loading.classList.remove("hidden");
  if (errorBox) errorBox.classList.add("hidden");
  if (list) list.innerHTML = "";
  if (summary) summary.textContent = "正在加载…";
  try {
    const employees = await ensureHardwareReportEmployees(Boolean(options.force));
    renderHardwareReportEmployeeOptions(employees);
    const filters = hardwareReportPageFilters();
    const params = new URLSearchParams();
    if (filters.employeeId) params.set("employee_id", filters.employeeId);
    if (filters.status) params.set("status", filters.status);
    if (filters.q) params.set("q", filters.q);
    const query = params.toString();
    const data = await api(`/api/hardware-reports${query ? "?" + query : ""}`);
    page.items = Array.isArray(data.items) ? data.items : [];
    page.loaded = true;
    page.loading = false;
    if (loading) loading.classList.add("hidden");
    renderHardwareReportsPage();
  } catch (error) {
    page.loading = false;
    if (loading) loading.classList.add("hidden");
    if (error.message === "UNAUTHORIZED" || error.message === "FORBIDDEN") return;
    page.error = error.message || "硬件差异报告读取失败";
    renderHardwareReportsError(page.error);
  }
  if (page.queued) {
    page.queued = false;
    window.setTimeout(() => loadHardwareReportsPage(), 80);
  }
}

function renderHardwareReportsPage() {
  const page = state.hardwareReportPage;
  const list = $("#hwReportsList");
  if (!list) return;
  const items = Array.isArray(page.items) ? page.items : [];
  const employeeMap = new Map((page.employees || []).map(item => [String(item.id), item]));
  const groups = new Map();
  items.forEach(item => {
    const hasId = item.employee_id !== undefined && item.employee_id !== null;
    const key = hasId ? String(item.employee_id) : String(item.employee_name || "未知人员");
    if (!groups.has(key)) {
      groups.set(key, {
        key,
        employeeId: hasId ? item.employee_id : null,
        employeeName: item.employee_name || "",
        items: [],
      });
    }
    groups.get(key).items.push(item);
  });
  const groupList = Array.from(groups.values());
  const summary = $("#hwReportSummary");
  if (summary) {
    summary.textContent = items.length
      ? `共 ${items.length} 份报告 · ${groupList.length} 名人员`
      : "暂无报告";
  }
  if (!items.length) {
    list.innerHTML = `<div class="empty-state hw-reports-empty">${escapeHtml(HARDWARE_REPORTS_EMPTY_TEXT)}</div>`;
    return;
  }
  const colhead = `
    <div class="hw-report-colhead" aria-hidden="true">
      <span>设备</span>
      <span>设备序列号</span>
      <span>状态</span>
      <span>摘要</span>
      <span>报告时间</span>
      <span class="hw-col-actions">操作</span>
    </div>`;
  list.innerHTML = colhead + groupList.map(group => {
    const employee = employeeMap.get(group.key) || {};
    const name = group.employeeName || employee.employee_name || "未知人员";
    const department = employee.department || "—";
    const exportAll = group.employeeId !== null
      ? `/api/employees/${encodeURIComponent(group.employeeId)}/hardware-reports/export.xlsx`
      : "";
    return `
      <section class="hw-group">
        <header class="hw-group-head">
          <div class="hw-group-title">
            <b>${escapeHtml(name)}</b>
            <span class="hw-group-meta">工号 ${escapeHtml(group.employeeId ?? "—")}</span>
            <span class="hw-group-meta">部门 ${escapeHtml(department)}</span>
            <span class="hw-group-count">${group.items.length} 份报告</span>
          </div>
          ${exportAll ? `<a class="ghost-button hw-group-export" href="${escapeHtml(exportAll)}" download>下载全部机器</a>` : ""}
        </header>
        <div class="hw-group-rows">
          ${group.items.map(item => {
            const serial = item.device_serial || "—";
            return `
              <div class="hw-report-item">
                <div class="hw-report-host">
                  <b>${escapeHtml(item.hostname || "未命名设备")}</b>
                  <small>${escapeHtml(item.fingerprint || "")}</small>
                </div>
                <div class="serial-text hw-report-serial" title="${escapeHtml(serial)}">${escapeHtml(serial)}</div>
                <div class="hw-report-status">
                  ${hardwareStatusPill(item.status || "一致")}
                  ${hardwareIncompleteBadge(item)}
                  ${item.remark ? '<span class="tag amber hw-remark-tag">有备注</span>' : ""}
                </div>
                <p class="hw-report-summary">${escapeHtml(item.summary || "—")}</p>
                <time class="hw-report-time">${escapeHtml(formatTime(item.created_at))}</time>
                <div class="hw-report-item-actions">
                  <button class="link-button" data-hardware-report-id="${escapeHtml(item.id)}">查看</button>
                  <a class="link-button" href="${escapeHtml(`/api/hardware-reports/${encodeURIComponent(item.id)}/export.xlsx`)}" download>下载 Excel</a>
                </div>
              </div>`;
          }).join("")}
        </div>
      </section>`;
  }).join("");
}

async function exportReport() {
  const button = $("#exportBtn");
  button.disabled = true;
  button.textContent = "正在生成…";
  try {
    const month = currentReportMonth();
    const response = await fetch(`/api/export/xlsx?month=${encodeURIComponent(month)}`, {
      credentials: "include",
    });
    if (response.status === 401) return redirectToPortal();
    if (response.status === 403) {
      const data = await response.json().catch(() => ({}));
      return showPermissionDenied(data.detail || "当前角色无权导出报表");
    }
    if (!response.ok) {
      const data = await response.json().catch(() => ({}));
      throw new Error(data.detail || "报表生成失败");
    }
    const blob = await response.blob();
    const url = URL.createObjectURL(blob);
    const anchor = document.createElement("a");
    anchor.href = url;
    anchor.download = `主机资产报表_${month}.xlsx`;
    anchor.click();
    URL.revokeObjectURL(url);
  } catch (error) {
    alert(error.message);
  } finally {
    button.disabled = false;
    button.textContent = "下载 Excel";
  }
}

/* ---------------------------------------------------------------- 月度报表在线预览 */
const REPORT_TABS = ["summary", "departments", "master", "missing", "abnormal", "extra"];

function reportSection(key) {
  const data = state.report.data;
  const sections = (data && Array.isArray(data.sections)) ? data.sections : [];
  return sections.find(section => section && section.key === key) || null;
}

function currentReportMonth() {
  const input = $("#reportMonth");
  const value = input ? input.value : "";
  if (/^\d{4}-\d{2}$/.test(value)) return value;
  const now = new Date();
  const fallback = `${now.getFullYear()}-${String(now.getMonth() + 1).padStart(2, "0")}`;
  if (input && !value) input.value = fallback;
  return fallback;
}

function setReportLoading(on) {
  state.report.loading = Boolean(on);
  const loading = $("#reportLoading");
  if (loading) loading.classList.toggle("hidden", !on);
  if (on) {
    $("#reportError").classList.add("hidden");
    $("#reportNote").classList.add("hidden");
    $("#reportSection").classList.add("hidden");
  }
}

function clearReportError() {
  state.report.error = "";
  const box = $("#reportError");
  if (box) box.classList.add("hidden");
}

function showReportError(message) {
  state.report.error = message || "报表预览加载失败";
  const loading = $("#reportLoading");
  if (loading) loading.classList.add("hidden");
  $("#reportSection").classList.add("hidden");
  $("#reportNote").classList.add("hidden");
  const errorText = $("#reportErrorText");
  if (errorText) errorText.textContent = state.report.error;
  const box = $("#reportError");
  if (box) box.classList.remove("hidden");
}

async function loadReportPreview() {
  if (state.report.loading) return;
  const month = currentReportMonth();
  state.report.month = month;
  clearReportError();
  setReportLoading(true);
  try {
    const data = await api(`/api/report/preview?month=${encodeURIComponent(month)}`);
    state.report.data = data;
    state.report.page = 1;
    state.report.search = "";
    state.report.dept = "";
    state.report.loading = false;
    const loading = $("#reportLoading");
    if (loading) loading.classList.add("hidden");
    renderReport();
  } catch (error) {
    state.report.loading = false;
    if (error.message === "UNAUTHORIZED" || error.message === "FORBIDDEN") {
      const loading = $("#reportLoading");
      if (loading) loading.classList.add("hidden");
      return;
    }
    showReportError(error.message);
  }
}

function setReportKpi(id, value) {
  const element = $(id);
  if (!element) return;
  element.textContent = (value === undefined || value === null || value === "") ? "—" : String(value);
}

function renderReport() {
  const data = state.report.data || {};
  const stats = data.stats || {};
  setReportKpi("#reportKpiDepartments", stats.departments);
  setReportKpi("#reportKpiDevices", stats.devices);
  setReportKpi("#reportKpiMissing", stats.missing);
  setReportKpi("#reportKpiAbnormal", stats.abnormal);
  setReportKpi("#reportKpiExtra", stats.extra);

  const ledger = data.ledger || {};
  const metaParts = [`生成时间 ${data.generated_at || "—"}`];
  if (ledger.configured) {
    metaParts.push(`台账：已配置${ledger.source ? "（" + ledger.source + "）" : ""}`);
  } else {
    metaParts.push("台账：未配置");
  }
  if (ledger.include_probation) metaParts.push("试用期计入未采集");
  const meta = $("#reportMeta");
  if (meta) meta.textContent = metaParts.join(" · ");

  renderReportMonths(data.months);
  if (!REPORT_TABS.includes(state.report.tab)) state.report.tab = "summary";
  renderReportTabs();
  renderReportSection();
  const sectionBox = $("#reportSection");
  if (sectionBox) sectionBox.classList.remove("hidden");
  const errorBox = $("#reportError");
  if (errorBox) errorBox.classList.add("hidden");
}

function renderReportMonths(months) {
  const container = $("#reportMonths");
  if (!container) return;
  const list = (Array.isArray(months) ? months : []).filter(month => /^\d{4}-\d{2}$/.test(String(month || "")));
  if (!list.length) {
    container.innerHTML = "";
    return;
  }
  const current = state.report.month || currentReportMonth();
  container.innerHTML = list.map(month => `
    <button class="month-chip${month === current ? " active" : ""}" data-report-month="${escapeHtml(month)}">${escapeHtml(month)}</button>
  `).join("");
}

function renderReportTabs() {
  $$(".report-tab").forEach(button => {
    button.classList.toggle("active", button.dataset.reportTab === state.report.tab);
  });
}

function reportCurrentNote(section) {
  if (!section) return "";
  const note = section.note ? String(section.note) : "";
  if (note) return note;
  const ledger = (state.report.data && state.report.data.ledger) || {};
  if ((section.key === "missing" || section.key === "extra") && ledger.note) {
    return String(ledger.note);
  }
  return "";
}

function renderReportNote() {
  const box = $("#reportNote");
  if (!box) return;
  const note = reportCurrentNote(reportSection(state.report.tab));
  if (!note) {
    box.classList.add("hidden");
    box.innerHTML = "";
    return;
  }
  box.innerHTML = `<i class="report-note-icon">!</i><span>${escapeHtml(note)}</span>`;
  box.classList.remove("hidden");
}

function reportControlsHtml(withDepartment, departmentOptions) {
  const sizes = [20, 50, 100].map(size =>
    `<option value="${size}"${size === state.report.pageSize ? " selected" : ""}>${size} 条/页</option>`
  ).join("");
  return `
    <div class="report-controls">
      <div class="search-box report-search">
        <span>⌕</span>
        <input id="reportSearch" placeholder="搜索姓名、部门、计算机名、硬件信息…" value="${escapeHtml(state.report.search)}">
      </div>
      ${withDepartment ? `<label class="report-inline-filter">部门<select id="reportDeptFilter">${departmentOptions}</select></label>` : ""}
      <label class="report-inline-filter">每页<select id="reportPageSize">${sizes}</select></label>
      <span class="report-count">共 0 条</span>
    </div>
  `;
}

function renderListReportSection(container, section) {
  const headers = Array.isArray(section.headers) ? section.headers : [];
  const searchable = section.key === "master";
  container.innerHTML = `
    ${searchable ? reportControlsHtml(false, "") : ""}
    <div class="table-wrap report-table-wrap">
      <table class="report-table report-table-${escapeHtml(section.key)}">
        <thead><tr>${headers.map(header => `<th>${escapeHtml(header)}</th>`).join("")}</tr></thead>
        <tbody class="report-tbody"></tbody>
      </table>
    </div>
    ${searchable ? '<div class="report-pagination"></div>' : ""}
  `;
}

function renderDepartmentReportSection(container, section) {
  const groups = (Array.isArray(section.groups) ? section.groups : [])
    .filter(group => group && group.dept);
  if (!groups.length) {
    container.innerHTML = `<div class="empty-state">${escapeHtml(section.empty_message || "本月暂无部门明细")}</div>`;
    return;
  }
  if (!groups.some(group => group.dept === state.report.dept)) {
    state.report.dept = groups[0].dept;
  }
  const headers = Array.isArray(groups[0].headers) ? groups[0].headers : [];
  const options = groups.map(group => `
    <option value="${escapeHtml(group.dept)}"${group.dept === state.report.dept ? " selected" : ""}>${escapeHtml(group.dept)}</option>
  `).join("");
  container.innerHTML = `
    ${reportControlsHtml(true, options)}
    <div class="table-wrap report-table-wrap">
      <table class="report-table report-table-departments">
        <thead><tr>${headers.map(header => `<th>${escapeHtml(header)}</th>`).join("")}</tr></thead>
        <tbody class="report-tbody"></tbody>
      </table>
    </div>
    <div class="report-pagination"></div>
  `;
}

function renderReportSection() {
  const container = $("#reportSection");
  if (!container) return;
  renderReportNote();
  const section = reportSection(state.report.tab);
  if (!section) {
    container.innerHTML = '<div class="empty-state">该月份暂无报表数据</div>';
    return;
  }
  if (section.key === "departments") {
    renderDepartmentReportSection(container, section);
  } else {
    renderListReportSection(container, section);
  }
  updateReportTable();
}

function reportCurrentRows() {
  const section = reportSection(state.report.tab);
  if (!section) return { headers: [], rows: [], paginatable: false, emptyMessage: "暂无数据" };
  let headers = Array.isArray(section.headers) ? section.headers : [];
  let rows = [];
  let paginatable = false;
  if (section.key === "departments") {
    const groups = Array.isArray(section.groups) ? section.groups : [];
    const group = groups.find(item => item.dept === state.report.dept) || groups[0] || null;
    headers = group && Array.isArray(group.headers) ? group.headers : headers;
    rows = group && Array.isArray(group.rows) ? group.rows : [];
    paginatable = true;
  } else {
    rows = Array.isArray(section.rows) ? section.rows : [];
    paginatable = section.key === "master";
  }
  const query = state.report.search.trim().toLowerCase();
  if (query && (section.key === "master" || section.key === "departments")) {
    rows = rows.filter(row => (Array.isArray(row) ? row : [])
      .some(cell => String(cell ?? "").toLowerCase().includes(query)));
  }
  return { headers, rows, paginatable, emptyMessage: section.empty_message || "暂无数据" };
}

function renderReportPagination(pageCount) {
  const container = $("#reportSection .report-pagination");
  if (!container) return;
  const section = reportSection(state.report.tab);
  const paginatable = section && (section.key === "master" || section.key === "departments");
  if (!paginatable) {
    container.innerHTML = "";
    return;
  }
  const pages = Math.max(1, pageCount);
  const page = Math.min(Math.max(1, state.report.page), pages);
  container.innerHTML = `
    <button class="report-page-btn" data-report-page="${page - 1}"${page <= 1 ? " disabled" : ""}>上一页</button>
    <span class="report-page-info">第 ${page} / ${pages} 页</span>
    <button class="report-page-btn" data-report-page="${page + 1}"${page >= pages ? " disabled" : ""}>下一页</button>
  `;
}

function updateReportTable() {
  const tbody = $("#reportSection .report-tbody");
  if (!tbody) return;
  const context = reportCurrentRows();
  const total = context.rows.length;
  const count = $("#reportSection .report-count");
  if (count) count.textContent = `共 ${total} 条`;
  if (!total) {
    tbody.innerHTML = `<tr><td colspan="${Math.max(1, context.headers.length)}" class="empty-cell">${escapeHtml(context.emptyMessage)}</td></tr>`;
    renderReportPagination(0);
    return;
  }
  const pageSize = context.paginatable ? state.report.pageSize : total;
  const pages = Math.max(1, Math.ceil(total / pageSize));
  if (state.report.page > pages) state.report.page = pages;
  if (state.report.page < 1) state.report.page = 1;
  const start = (state.report.page - 1) * pageSize;
  const rows = context.rows.slice(start, start + pageSize);
  tbody.innerHTML = rows.map(row => `<tr>${(Array.isArray(row) ? row : []).map((cell, index) => {
    const header = String(context.headers[index] || "");
    let className = "";
    if (header === "主机信息") className = " cell-preline";
    else if (header === "备注" || header === "异常说明") className = " cell-wrap";
    return `<td${className ? ` class="${className.trim()}"` : ""}>${escapeHtml(cell ?? "")}</td>`;
  }).join("")}</tr>`).join("");
  renderReportPagination(pages);
}

function switchReportTab(tab) {
  if (!REPORT_TABS.includes(tab)) return;
  if (state.report.loading) return;
  state.report.tab = tab;
  state.report.search = "";
  state.report.page = 1;
  state.report.dept = "";
  renderReportTabs();
  renderReportSection();
}


function setupDeployCommands() {
  const base = window.location.origin;
  $("#agentCommand").innerHTML = `powershell -NoProfile -ExecutionPolicy Bypass -Command "irm '${escapeHtml(base)}/api/source/install?target=agent' | iex"`;
  $("#adminCommand").innerHTML = `powershell -NoProfile -ExecutionPolicy Bypass -Command "irm '${escapeHtml(base)}/api/source/install?target=admin' | iex"`;
  // 一键安装 .cmd / 完整安装包下载：与命令使用同一 base URL，保证反向代理/自定义域名下一致
  const deployLinks = {
    agentInstallerCmd: `${base}/api/source/installer.cmd?target=agent`,
    adminInstallerCmd: `${base}/api/source/installer.cmd?target=admin`,
    agentInstallerZip: `${base}/api/source/download?target=agent`,
    adminInstallerZip: `${base}/api/source/download?target=admin`,
  };
  Object.entries(deployLinks).forEach(([id, url]) => {
    const node = document.getElementById(id);
    if (!node) return;
    node.setAttribute("href", url);
    node.setAttribute("download", "");
  });
}

function switchView(view) {
  state.view = view;
  $$(".nav-item").forEach(button => button.classList.toggle("active", button.dataset.view === view));
  $$(".view").forEach(section => section.classList.toggle("active", section.id === `view-${view}`));
  $("#pageTitle").textContent = titles[view];
  if (view === "machines") loadMachines();
  if (view === "employees") loadEmployees();
  if (view === "hardware-reports") loadHardwareReportsPage();
  if (view === "departments") loadDepartmentPage();
  if (view === "parts") loadParts();
  if (view === "deploy") loadReleaseVersion();
  if (view === "reports") loadReportPreview();
  if (view === "settings") loadBootConfig();
}

function setupEvents() {
  $("#logoutBtn").addEventListener("click", async () => {
    try {
      const result = await api("/api/auth/logout", { method: "POST" });
      window.location.replace(result.portal_logout_url || "/api/auth/sso-redirect");
    } catch (_) {
      window.location.replace("/api/auth/sso-redirect");
    }
  });
  $("#backPortalBtn").addEventListener("click", () => {
    window.location.replace(
      (state.user && state.user.portal_url)
      || state.portalUrl
      || "http://192.168.40.194:6680/dashboard"
    );
  });
  $$(".nav-item").forEach(button => button.addEventListener("click", () => switchView(button.dataset.view)));
  $$("[data-jump]").forEach(button => button.addEventListener("click", () => switchView(button.dataset.jump)));
  $$("[data-part]").forEach(button => button.addEventListener("click", () => {
    state.partsPart = button.dataset.part || "";
    $$("[data-part]").forEach(other => other.classList.toggle("active", other === button));
    loadParts().catch(error => alert("配件更换记录读取失败：" + error.message));
  }));
  const partEmployeePicker = $("#partEmployeePicker");
  const partEmployeeInput = $("#partEmployeeInput");
  if (partEmployeePicker) {
    // 选择器内部点击不触发「点击外部关闭」（重渲染会让 event.target 脱离 DOM）
    partEmployeePicker.addEventListener("click", event => event.stopPropagation());
  }
  if (partEmployeeInput) {
    partEmployeeInput.addEventListener("focus", () => {
      if (!state.partsEmployeeOpen) openPartEmployeePicker();
    });
    partEmployeeInput.addEventListener("click", () => {
      if (!state.partsEmployeeOpen) openPartEmployeePicker();
    });
    partEmployeeInput.addEventListener("input", () => {
      state.partsEmployeeOpen = true;
      state.partsEmployeeQuery = partEmployeeInput.value || "";
      // 有输入时默认聚焦第一条匹配员工，回车可直接选择；无输入时默认「全部使用人」
      state.partsEmployeeActive = partEmployeeFilteredItems().length ? 1 : 0;
      renderPartEmployeeList();
    });
    partEmployeeInput.addEventListener("keydown", handlePartEmployeeKeydown);
  }
  const partEmployeeList = $("#partEmployeeList");
  if (partEmployeeList) partEmployeeList.addEventListener("click", event => {
    const option = event.target.closest("[data-employee-id]");
    if (option) selectPartEmployee(option.dataset.employeeId);
  });
  const partEmployeeClear = $("#partEmployeeClear");
  if (partEmployeeClear) partEmployeeClear.addEventListener("click", () => selectPartEmployee(""));
  document.addEventListener("click", event => {
    if (!state.partsEmployeeOpen) return;
    const picker = $("#partEmployeePicker");
    if (picker && !picker.contains(event.target)) closePartEmployeePicker(true);
  });
  const partDateRangeTrigger = $("#partDateRangeTrigger");
  if (partDateRangeTrigger) partDateRangeTrigger.addEventListener("click", () => {
    if (state.partsDateRange.open) closePartDateRange(true);
    else openPartDateRange();
  });
  const partDateRangeShortcuts = $("#partDateRangeShortcuts");
  if (partDateRangeShortcuts) partDateRangeShortcuts.addEventListener("click", event => {
    const button = event.target.closest("[data-range-shortcut]");
    if (button) selectPartRangeShortcut(button.dataset.rangeShortcut);
  });
  const partDateRangeCalendars = $("#partDateRangeCalendars");
  if (partDateRangeCalendars) partDateRangeCalendars.addEventListener("click", event => {
    const button = event.target.closest("[data-part-date]");
    if (button) selectPartCalendarDate(button.dataset.partDate);
  });
  const partDateRangePop = $("#partDateRangePop");
  if (partDateRangePop) partDateRangePop.addEventListener("click", event => {
    const button = event.target.closest("[data-range-nav]");
    if (button) shiftPartCalendar(button.dataset.rangeNav);
  });
  const partDateRangeClear = $("#partDateRangeClear");
  if (partDateRangeClear) partDateRangeClear.addEventListener("click", clearPartDateRangeDraft);
  const partDateRangeCancel = $("#partDateRangeCancel");
  if (partDateRangeCancel) partDateRangeCancel.addEventListener("click", () => closePartDateRange(true));
  const partDateRangeApply = $("#partDateRangeApply");
  if (partDateRangeApply) partDateRangeApply.addEventListener("click", applyPartDateRange);
  const partDateRangeRoot = $("#partDateRange");
  if (partDateRangeRoot) {
    // 弹层内部点击不要触发「点击外部关闭」（日历重渲染会让 event.target 脱离 DOM）
    partDateRangeRoot.addEventListener("click", event => event.stopPropagation());
  }
  document.addEventListener("click", event => {
    const range = state.partsDateRange;
    if (!range.open) return;
    const root = $("#partDateRange");
    if (root && !root.contains(event.target)) closePartDateRange(true);
  });
  const partExportBtn = $("#partExportBtn");
  if (partExportBtn) partExportBtn.addEventListener("click", exportPartChanges);
  const partRefreshBtn = $("#partRefreshBtn");
  if (partRefreshBtn) partRefreshBtn.addEventListener("click", () => { loadParts(); });
  const partRetryBtn = $("#partRetryBtn");
  if (partRetryBtn) partRetryBtn.addEventListener("click", () => { loadParts(); });
  const partNoteSaveBtn = $("#partNoteSaveBtn");
  if (partNoteSaveBtn) partNoteSaveBtn.addEventListener("click", () => savePartNote());
  const partNoteClearBtn = $("#partNoteClearBtn");
  if (partNoteClearBtn) partNoteClearBtn.addEventListener("click", () => savePartNote(""));
  $("#refreshBtn").addEventListener("click", () => refreshCurrent());
  $("#machineSearchBtn").addEventListener("click", loadMachines);
  $("#machineSearch").addEventListener("keydown", event => { if (event.key === "Enter") loadMachines(); });
  $("#machineState").addEventListener("change", loadMachines);
  $("#departmentFilter").addEventListener("change", loadMachines);
  $("#employeeDepartmentFilter").addEventListener("change", renderEmployeesPage);
  $("#hwReportEmployee").addEventListener("change", () => loadHardwareReportsPage());
  $("#hwReportStatus").addEventListener("change", () => loadHardwareReportsPage());
  $("#hwReportRefreshBtn").addEventListener("click", () => loadHardwareReportsPage({ force: true }));
  $("#hwReportsRetryBtn").addEventListener("click", () => loadHardwareReportsPage({ force: true }));
  $("#hwReportSearch").addEventListener("input", () => {
    const page = state.hardwareReportPage;
    if (page.searchTimer) window.clearTimeout(page.searchTimer);
    page.searchTimer = window.setTimeout(() => loadHardwareReportsPage(), 250);
  });
  $("#deptAddBtn").addEventListener("click", () => openDeptModal(null));
  $("#deptRetryBtn").addEventListener("click", () => loadDepartmentPage());
  $("#deptSaveBtn").addEventListener("click", () => saveDepartment());
  $("#exportBtn").addEventListener("click", exportReport);
  $("#reportMonth").addEventListener("change", () => loadReportPreview());
  $("#reportRefreshBtn").addEventListener("click", () => loadReportPreview());
  $("#reportRetryBtn").addEventListener("click", () => loadReportPreview());
  const bootSaveBtn = $("#bootSaveBtn");
  if (bootSaveBtn) bootSaveBtn.addEventListener("click", saveBootConfig);
  const bootPreviewBtn = $("#bootPreviewBtn");
  if (bootPreviewBtn) bootPreviewBtn.addEventListener("click", () => { window.location.href = "/?boot=1"; });
  document.addEventListener("input", event => {
    if (!event.target || event.target.id !== "reportSearch") return;
    state.report.search = event.target.value || "";
    state.report.page = 1;
    updateReportTable();
  });
  document.addEventListener("change", event => {
    if (!event.target) return;
    if (event.target.id === "reportPageSize") {
      const size = Number(event.target.value);
      state.report.pageSize = [20, 50, 100].includes(size) ? size : 20;
      state.report.page = 1;
      updateReportTable();
      return;
    }
    if (event.target.id === "reportDeptFilter") {
      state.report.dept = event.target.value || "";
      state.report.search = "";
      state.report.page = 1;
      renderReportSection();
    }
  });
  document.addEventListener("click", async event => {
    const reportTab = event.target.closest("[data-report-tab]");
    if (reportTab) {
      switchReportTab(reportTab.dataset.reportTab);
      return;
    }
    const reportMonth = event.target.closest("[data-report-month]");
    if (reportMonth) {
      const month = reportMonth.dataset.reportMonth || "";
      if (/^\d{4}-\d{2}$/.test(month)) {
        $("#reportMonth").value = month;
        loadReportPreview();
      }
      return;
    }
    const reportPage = event.target.closest("[data-report-page]");
    if (reportPage) {
      const page = Number(reportPage.dataset.reportPage);
      if (Number.isFinite(page) && page >= 1) {
        state.report.page = page;
        updateReportTable();
      }
      return;
    }
    const deptEdit = event.target.closest("[data-dept-edit]");
    if (deptEdit) {
      const id = String(deptEdit.dataset.deptEdit || "");
      const item = state.departments.find(department => String(department.id) === id);
      if (item) openDeptModal(item);
      return;
    }
    const deptDelete = event.target.closest("[data-dept-delete]");
    if (deptDelete) {
      await deleteDepartment(deptDelete.dataset.deptDelete, deptDelete.dataset.deptName);
      return;
    }
    if (event.target.closest("[data-close-dept-modal]")) {
      closeDeptModal();
      return;
    }
    const timelineButton = event.target.closest("[data-timeline]");
    if (timelineButton) {
      $("#detailModal").classList.remove("open");
      showMachineTimeline(timelineButton.dataset.timeline, timelineButton.dataset.hostname);
      return;
    }
    if (event.target.closest("[data-timeline-retry]")) {
      showMachineTimeline(state.timeline.fingerprint, state.timeline.hostname);
      return;
    }
    if (event.target.closest("[data-close-timeline]")) {
      closeTimelineModal();
      return;
    }
    const employeeReports = event.target.closest("[data-hardware-employee-reports]");
    if (employeeReports) {
      openHardwareReportList(
        "employee",
        employeeReports.dataset.hardwareEmployeeReports,
        `员工 · ${employeeReports.dataset.employeeName || ""}`,
      );
      return;
    }
    const machineReports = event.target.closest("[data-hardware-machine-reports]");
    if (machineReports) {
      $("#detailModal").classList.remove("open");
      openHardwareReportList(
        "machine",
        machineReports.dataset.hardwareMachineReports,
        `设备 · ${machineReports.dataset.hostname || ""}`,
      );
      return;
    }
    const reportRow = event.target.closest("[data-hardware-report-id]");
    if (reportRow) {
      openHardwareReportDetail(reportRow.dataset.hardwareReportId);
      return;
    }
    if (event.target.closest("[data-hardware-report-retry]")) {
      const context = state.hardwareReports.listContext;
      if (context) openHardwareReportList(context.kind, context.key, context.title);
      return;
    }
    if (event.target.closest("[data-hardware-report-detail-retry]")) {
      if (state.hardwareReports.reportId !== null) {
        openHardwareReportDetail(state.hardwareReports.reportId);
      }
      return;
    }
    if (event.target.closest("[data-close-report-list]")) {
      closeReportListModal();
      return;
    }
    if (event.target.closest("[data-close-hardware-report]")) {
      closeHardwareReportModal();
      return;
    }
    if (event.target.closest("[data-print-hardware-report]")) {
      printHardwareReport();
      return;
    }
    if (event.target.closest("[data-save-hardware-notes]")) {
      saveHardwareReportNotes();
      return;
    }
    if (event.target.closest("[data-print-signoff]")) {
      printHardwareSignoff();
      return;
    }
    const partNoteButton = event.target.closest("[data-part-note]");
    if (partNoteButton) {
      openPartNoteModal(partNoteButton.dataset.partNote);
      return;
    }
    if (event.target.closest("[data-close-part-note]")) {
      closePartNoteModal();
      return;
    }
    const assetHistoryButton = event.target.closest("[data-asset-history]");
    if (assetHistoryButton) {
      openAssetHistory(assetHistoryButton.dataset.assetHistory, assetHistoryButton.dataset.employeeName);
      return;
    }
    if (event.target.closest("[data-close-asset-history]")) {
      closeAssetHistory();
      return;
    }
    if (event.target.closest("[data-asset-history-retry]")) {
      openAssetHistory(state.assetHistory.employeeId, state.assetHistory.name);
      return;
    }
    const leaseToggle = event.target.closest("[data-asset-lease-toggle]");
    if (leaseToggle) {
      toggleAssetLease(leaseToggle);
      return;
    }
    const resign = event.target.closest("[data-employee-resign]");
    if (resign) {
      await resignEmployee(
        resign.dataset.employeeResign,
        resign.dataset.employeeName,
        resign.dataset.employeeMachines,
      );
      return;
    }
    const employeeDelete = event.target.closest("[data-employee-delete]");
    if (employeeDelete) {
      await deleteEmployee(employeeDelete.dataset.employeeDelete, employeeDelete.dataset.employeeName);
      return;
    }
    const toggle = event.target.closest("[data-machine-toggle]");
    if (toggle) {
      await toggleMachineBinding(
        toggle.dataset.machineToggle,
        toggle.dataset.machineEnabled === "true",
      );
      return;
    }
    const remove = event.target.closest("[data-machine-delete]");
    if (remove) {
      await deleteMachineBinding(
        remove.dataset.machineDelete,
        remove.dataset.machineName,
      );
      return;
    }
    const unbind = event.target.closest("[data-unbind]");
    if (unbind) {
      await unbindMachine(unbind.dataset.unbind, unbind.dataset.hostname);
      return;
    }
    const accept = event.target.closest("[data-accept-return]");
    if (accept) {
      await acceptReturn(accept.dataset.acceptReturn, accept.dataset.hostname);
      return;
    }
    const detail = event.target.closest("[data-detail]");
    if (detail) showMachineDetail(detail.dataset.detail).catch(error => alert(error.message));
    const close = event.target.closest("[data-close-modal]");
    if (close) $("#detailModal").classList.remove("open");
    const copy = event.target.closest("[data-copy]");
    if (copy) {
      const command = $("#" + copy.dataset.copy).textContent.trim();
      const ok = await copyText(command);
      copy.textContent = ok ? "已复制" : "复制失败";
      if (!ok) {
        alert("浏览器禁止自动复制，请手动选中命令后再复制。");
      }
      setTimeout(() => copy.textContent = "复制", 1600);
    }
  });
  $("#detailModal").addEventListener("click", event => {
    if (event.target.id === "detailModal") event.currentTarget.classList.remove("open");
  });
  $("#deptModal").addEventListener("click", event => {
    if (event.target.id === "deptModal") closeDeptModal();
  });
  $("#timelineModal").addEventListener("click", event => {
    if (event.target.id === "timelineModal") closeTimelineModal();
  });
  $("#reportListModal").addEventListener("click", event => {
    if (event.target.id === "reportListModal") closeReportListModal();
  });
  $("#hardwareReportModal").addEventListener("click", event => {
    if (event.target.id === "hardwareReportModal") closeHardwareReportModal();
  });
  $("#assetHistoryModal").addEventListener("click", event => {
    if (event.target.id === "assetHistoryModal") closeAssetHistory();
  });
  $("#partNoteModal").addEventListener("click", event => {
    if (event.target.id === "partNoteModal") closePartNoteModal();
  });
  window.addEventListener("afterprint", () => {
    document.body.classList.remove("printing-report", "printing-signoff");
  });
  document.addEventListener("keydown", event => {
    if (event.key === "Escape") {
      const partDateRange = state.partsDateRange;
      if (partDateRange && partDateRange.open) {
        closePartDateRange(true);
        return;
      }
      const partNoteModal = $("#partNoteModal");
      if (partNoteModal && partNoteModal.classList.contains("open")) {
        closePartNoteModal();
        return;
      }
      const assetHistoryModal = $("#assetHistoryModal");
      if (assetHistoryModal && assetHistoryModal.classList.contains("open")) {
        closeAssetHistory();
        return;
      }
      const hardwareReportModal = $("#hardwareReportModal");
      if (hardwareReportModal && hardwareReportModal.classList.contains("open")) {
        closeHardwareReportModal();
        return;
      }
      const reportListModal = $("#reportListModal");
      if (reportListModal && reportListModal.classList.contains("open")) {
        closeReportListModal();
        return;
      }
      const timelineModal = $("#timelineModal");
      if (timelineModal && timelineModal.classList.contains("open")) {
        closeTimelineModal();
        return;
      }
      const deptModal = $("#deptModal");
      if (deptModal && deptModal.classList.contains("open")) {
        closeDeptModal();
        return;
      }
      const detailModal = $("#detailModal");
      if (detailModal && detailModal.classList.contains("open")) {
        detailModal.classList.remove("open");
      }
      return;
    }
    const modal = $("#deptModal");
    if (!modal || !modal.classList.contains("open")) return;
    if (event.key === "Enter" && event.target
        && (event.target.id === "deptNameInput" || event.target.id === "deptSortInput")) {
      event.preventDefault();
      saveDepartment();
    }
  });
}

async function refreshCurrent() {
  if (state.view === "overview") await loadOverview();
  if (state.view === "machines") await loadMachines();
  if (state.view === "employees") await loadEmployees();
  if (state.view === "hardware-reports") await loadHardwareReportsPage();
  if (state.view === "departments") await loadDepartmentPage();
  if (state.view === "parts") await loadParts();
  if (state.view === "settings") await loadBootConfig();
}

/* ================================================================ 主题：暗色默认 / 亮色可选 */
const THEME_STORAGE_KEY = "hcc-theme";
const THEME_META_COLORS = { dark: "#0b1220", light: "#f2f5fa" };

function readStoredTheme() {
  try {
    const saved = localStorage.getItem(THEME_STORAGE_KEY);
    return saved === "light" || saved === "dark" ? saved : "dark";
  } catch (_) { return "dark"; }
}

function applyTheme(theme, persist) {
  const value = theme === "light" ? "light" : "dark";
  document.documentElement.setAttribute("data-theme", value);
  document.documentElement.style.colorScheme = value;
  const meta = document.querySelector('meta[name="theme-color"]');
  if (meta) meta.setAttribute("content", THEME_META_COLORS[value]);
  $$("[data-theme-value]").forEach(button => {
    const active = button.dataset.themeValue === value;
    button.classList.toggle("active", active);
    button.setAttribute("aria-pressed", active ? "true" : "false");
  });
  if (persist) {
    try { localStorage.setItem(THEME_STORAGE_KEY, value); } catch (_) {}
  }
}

function initTheme() {
  applyTheme(readStoredTheme(), false);
  $$("[data-theme-value]").forEach(button => button.addEventListener("click", () => {
    applyTheme(button.dataset.themeValue, true);
  }));
  window.addEventListener("storage", event => {
    if (event.key === THEME_STORAGE_KEY && (event.newValue === "dark" || event.newValue === "light")) {
      applyTheme(event.newValue, false);
    }
  });
}

/* ================================================================ 设置页：启动动画配置 */
const BOOT_MODE_OPTIONS = ["session", "always", "daily"];
const BOOT_STYLE_OPTIONS = ["full", "light"];
const BOOT_DEFAULT_FORM = { enabled: true, mode: "daily", style: "full", allowSkip: true };
const BOOT_CFG_LS_KEY = "hcc.boot.cfg";

function readLocalBootCfg() {
  try {
    const cfg = JSON.parse(localStorage.getItem(BOOT_CFG_LS_KEY) || "null");
    return cfg && typeof cfg === "object" ? cfg : null;
  } catch (_) { return null; }
}

function writeLocalBootCfg(cfg) {
  try { localStorage.setItem(BOOT_CFG_LS_KEY, JSON.stringify(cfg)); } catch (_) {}
}

function applyBootConfigForm(config) {
  const source = config && typeof config === "object" ? config : {};
  const enabled = $("#bootEnabledSwitch");
  if (enabled) enabled.checked = source.enabled !== false;
  const mode = $("#bootModeSelect");
  if (mode) mode.value = BOOT_MODE_OPTIONS.includes(source.mode) ? source.mode : BOOT_DEFAULT_FORM.mode;
  const style = $("#bootStyleSelect");
  if (style) style.value = BOOT_STYLE_OPTIONS.includes(source.style) ? source.style : BOOT_DEFAULT_FORM.style;
  const allowSkip = $("#bootAllowSkipSwitch");
  if (allowSkip) allowSkip.checked = source.allowSkip !== false;
}

function setBootStatus(text, tone) {
  const status = $("#bootStatus");
  if (!status) return;
  status.textContent = text || "";
  status.classList.toggle("ok", tone === "ok");
  status.classList.toggle("bad", tone === "bad");
}

async function loadBootConfig() {
  setBootStatus("读取中…");
  try {
    const data = await api("/api/boot-config");
    applyBootConfigForm((data && data.config) || BOOT_DEFAULT_FORM);
    setBootStatus("");
  } catch (error) {
    if (error.message === "UNAUTHORIZED" || error.message === "FORBIDDEN") {
      setBootStatus("");
      return;
    }
    if (error.status === 404) {
      // 服务端镜像未更新（静态资源是挂载的，可能先于服务端生效）：退回本浏览器缓存
      const local = readLocalBootCfg();
      applyBootConfigForm(local || BOOT_DEFAULT_FORM);
      let serverVersion = "";
      try {
        const health = await fetch("/api/health", { credentials: "include" }).then(r => r.json());
        if (health && health.version) serverVersion = `当前服务端 V${health.version}`;
      } catch (_) {}
      setBootStatus(
        `服务端未更新（/api/boot-config 404）${serverVersion ? "，" + serverVersion : ""}。`
        + "配置暂存本浏览器，跨浏览器需重建服务端镜像（docker compose up -d --build）后重试",
        "bad"
      );
      return;
    }
    applyBootConfigForm(readLocalBootCfg() || BOOT_DEFAULT_FORM);
    setBootStatus("读取失败，使用默认值", "bad");
  }
}

async function saveBootConfig() {
  const button = $("#bootSaveBtn");
  const enabledInput = $("#bootEnabledSwitch");
  const modeInput = $("#bootModeSelect");
  const styleInput = $("#bootStyleSelect");
  const allowSkipInput = $("#bootAllowSkipSwitch");
  const payload = {
    enabled: !!(enabledInput && enabledInput.checked),
    mode: (modeInput && modeInput.value) || BOOT_DEFAULT_FORM.mode,
    style: (styleInput && styleInput.value) || BOOT_DEFAULT_FORM.style,
    allowSkip: !!(allowSkipInput && allowSkipInput.checked),
  };
  if (button) button.disabled = true;
  setBootStatus("保存中…");
  try {
    const data = await api("/api/boot-config", { method: "POST", body: JSON.stringify(payload) });
    applyBootConfigForm((data && data.config) || payload);
    setBootStatus("已保存，下次打开页面生效", "ok");
  } catch (error) {
    if (error.message === "UNAUTHORIZED" || error.message === "FORBIDDEN") {
      setBootStatus("");
      return;
    }
    if (error.status === 404) {
      writeLocalBootCfg(payload);
      applyBootConfigForm(payload);
      setBootStatus(
        "已保存到本浏览器（服务端 /api/boot-config 404，配置不跨浏览器）；"
        + "重建服务端镜像（docker compose up -d --build）后重新保存即可跨浏览器",
        "ok"
      );
      return;
    }
    setBootStatus("保存失败：" + error.message, "bad");
  } finally {
    if (button) button.disabled = false;
  }
}

/* ================================================================ 启动动画（登录后首屏）
 * 定位：me 200 后、主界面数据就绪前的过场，不是登录页。
 * 硬约束：层默认隐藏；start() 才显示并锁滚动；任何异常/超时立即揭幕，绝不黑屏。
 * 必须定义在 init() 之前：文件最后一行是 init();，追加到末尾会触发 TDZ。
 * 状态机：idle → gate →(不播→done) / start → scene1..4 → scene5 → revealing → done
 */
window.HCCBoot = (function () {
  const FAILSAFE = 9000;
  const MAX = 10000;
  const REVEAL_MS = 820;
  const DAY_PREFIX = "hcc.boot.day.";
  const S = {
    gen: 0,
    state: "idle",
    finished: false,
    t0: 0,
    user: "",
    displayName: "",
    roles: [],
    force: false,
    mode: "daily",
    style: "full",
    allowSkip: true,
    dataReady: false,
    pendingSkip: false,
    pendingOverview: null,
    pendingFailed: false,
    scene4: false,
    countTarget: null,
    timers: [],
    capId: 0,
    failId: 0,
    goneId: 0,
    layer: null,
    reduced: false,
    skipBound: false,
  };

  function el(id) { return document.getElementById(id); }

  function today() {
    const now = new Date();
    return `${now.getFullYear()}-${String(now.getMonth() + 1).padStart(2, "0")}-${String(now.getDate()).padStart(2, "0")}`;
  }

  function dayKey(user) { return DAY_PREFIX + user; }

  function lastDay(user) {
    try { return localStorage.getItem(dayKey(user)) || ""; } catch (_) { return ""; }
  }

  function readCfg() {
    let raw = window.__HCC_BOOT_CFG__;
    if (!raw || typeof raw !== "object") {
      // 服务端未更新时没有注入：与设置页共用同一份本浏览器缓存
      try { raw = JSON.parse(localStorage.getItem(BOOT_CFG_LS_KEY) || "null"); } catch (_) { raw = null; }
    }
    const cfg = raw && typeof raw === "object" ? raw : {};
    const mode = ["daily", "session", "always", "off"].includes(cfg.mode) ? cfg.mode : "daily";
    const style = ["full", "light"].includes(cfg.style) ? cfg.style : "full";
    return { enabled: cfg.enabled !== false, mode, style, allowSkip: cfg.allowSkip !== false };
  }

  function toNumber(value) {
    if (value === null || value === undefined || value === "") return null;
    const number = Number(value);
    return Number.isFinite(number) ? number : null;
  }

  function formatCount(value) {
    const number = toNumber(value);
    if (number === null) return "—";
    return String(Math.round(number)).replace(/\B(?=(\d{3})+(?!\d))/g, ",");
  }

  function setText(id, text) {
    const node = el(id);
    if (node) node.textContent = text;
  }

  function setZh(text) {
    const node = el("bootZh");
    if (!node) return;
    node.textContent = text;
    node.classList.remove("boot-show");
    void node.offsetWidth;
    node.classList.add("boot-show");
  }

  function setEn(text) {
    const node = el("bootEn");
    if (!node) return;
    node.textContent = text;
    node.classList.remove("boot-show");
    void node.offsetWidth;
    node.classList.add("boot-show");
  }

  function setProgress(value) {
    const node = el("bootProgress");
    if (!node) return;
    node.style.width = `${Math.max(2, Math.min(100, value))}%`;
  }

  function showMeta(kind) {
    const identity = el("bootMetaId");
    const assets = el("bootMetaAssets");
    const wait = el("bootMetaWait");
    const meta = el("bootMeta");
    if (identity) identity.hidden = kind !== "identity";
    if (assets) assets.hidden = kind !== "assets";
    if (wait) wait.hidden = kind !== "wait";
    if (meta) meta.classList.toggle("boot-show", !!kind);
  }

  function showLine(key) {
    const lines = el("bootLines");
    if (!lines) return;
    const line = lines.querySelector(`.boot-line[data-k="${key}"]`);
    if (!line) return;
    line.classList.add("boot-show", "boot-on");
  }

  function unlockApp() {
    const shell = $(".app-shell");
    if (shell) shell.removeAttribute("aria-hidden");
  }

  function rolesList() {
    return S.roles.filter(role => !!role);
  }

  function rolesText() {
    const roles = rolesList();
    if (!roles.length) return "未分配角色";
    if (roles.length > 3) return `${roles.slice(0, 3).join(" · ")}等 ${roles.length} 个`;
    return roles.join(" · ");
  }

  function roleHeadline() {
    const roles = rolesList();
    if (!roles.length) return "角色授权";
    return `角色授权 · ${roles.slice(0, 3).join(" · ")}`;
  }

  function writeIdentity() {
    const name = String(S.displayName || "门户用户").trim() || "门户用户";
    setText("bootName", name.length > 12 ? `${name.slice(0, 12)}…` : name);
    setText("bootId", S.user ? `工号 ${S.user.length > 16 ? `${S.user.slice(0, 16)}…` : S.user}` : "工号 —");
    setText("bootRoles", rolesText());
  }

  function drawWave() {
    const path = el("bootWavePath");
    if (!path) return;
    try {
      const length = path.getTotalLength();
      path.style.strokeDasharray = String(length);
      path.style.strokeDashoffset = String(length);
      path.style.opacity = "1";
      void path.getBoundingClientRect();
      path.style.transition = "stroke-dashoffset 1s cubic-bezier(.55,.06,.24,1), opacity .3s ease";
      path.style.strokeDashoffset = "0";
    } catch (_) {
      path.style.opacity = "1";
      path.style.strokeDashoffset = "0";
    }
  }

  function clearTimers() {
    S.timers.forEach(id => window.clearTimeout(id));
    S.timers = [];
    if (S.capId) { window.clearTimeout(S.capId); S.capId = 0; }
    if (S.failId) { window.clearTimeout(S.failId); S.failId = 0; }
  }

  function at(gen, delay, run) {
    const id = window.setTimeout(() => {
      if (gen !== S.gen || S.finished) return;
      try {
        run();
      } catch (error) {
        console.warn("[hcc-boot] scene failed", error);
        reveal("error");
      }
    }, delay);
    S.timers.push(id);
    return id;
  }

  function writeMarks() {
    if (S.user) {
      try { localStorage.setItem(dayKey(S.user), today()); } catch (_) {}
    }
    try { sessionStorage.setItem("hcc.boot.shown", "1"); } catch (_) {}
  }

  function hideLayer(reason) {
    try { document.documentElement.classList.remove("boot-lock"); } catch (_) {}
    unlockApp();
    const layer = S.layer || el("bootLayer");
    if (layer) {
      layer.classList.remove("boot-playing");
      layer.setAttribute("aria-hidden", "true");
      if (layer.classList.contains("boot-hidden")) {
        layer.classList.add("gone");
      } else {
        layer.classList.add("out");
        if (S.goneId) window.clearTimeout(S.goneId);
        S.goneId = window.setTimeout(() => { layer.classList.add("gone"); }, REVEAL_MS);
      }
    }
    if (!window.__HCC_BOOT__) {
      window.__HCC_BOOT__ = {
        reason,
        elapsed: S.t0 ? Math.round(performance.now() - S.t0) : 0,
        user: S.user,
      };
    }
  }

  function clearForceOnce() {
    // ?boot=1 / 设置页“立即预览”是一次性强制播放：任何揭幕路径都要清干净，
    // 否则本会话内每次刷新都会被 force 命中、导致动画反复播放。
    if (!S.force) return;
    S.force = false;
    try { sessionStorage.removeItem("hcc.boot.force"); } catch (_) {}
    try {
      if (/[?&]boot=1(?:&|$)/.test(location.search)) {
        const params = new URLSearchParams(location.search);
        params.delete("boot");
        const query = params.toString();
        history.replaceState(null, "", location.pathname + (query ? "?" + query : "") + location.hash);
      }
    } catch (_) {}
  }

  function reveal(reason) {
    if (S.finished) return;
    S.finished = true;
    S.state = "done";
    clearTimers();
    if (S.countTarget !== null) setText("bootCount", formatCount(S.countTarget));
    window.__HCC_BOOT__ = {
      reason,
      elapsed: S.t0 ? Math.round(performance.now() - S.t0) : 0,
      user: S.user,
    };
    if (!S.force && ["done", "skip", "reduced-motion"].includes(reason)) writeMarks();
    clearForceOnce();
    hideLayer(reason);
    try { window.dispatchEvent(new CustomEvent("hcc-boot:done")); } catch (_) {}
  }

  function skip() {
    if (S.finished || !S.allowSkip) return;
    if (S.state === "done") return;
    if (S.state === "idle") {
      S.pendingSkip = true;
      hideLayer("skip");
      return;
    }
    reveal("skip");
  }

  function bindSkip() {
    if (S.skipBound) return;
    S.skipBound = true;
    const layer = S.layer || el("bootLayer");
    const button = el("bootSkip");
    if (button) {
      button.hidden = S.allowSkip === false;
      button.addEventListener("click", event => {
        event.stopPropagation();
        skip();
      });
    }
    if (layer) layer.addEventListener("click", () => skip());
    document.addEventListener("keydown", event => {
      if (event.key === "Escape") skip();
    });
  }

  function countUp(target) {
    const node = el("bootCount");
    if (!node) return;
    if (target === null) {
      node.textContent = "—";
      return;
    }
    const gen = S.gen;
    const startedAt = performance.now();
    const duration = 900;
    node.textContent = "0";
    const frame = () => {
      if (gen !== S.gen || S.finished) return;
      const progress = Math.min(1, (performance.now() - startedAt) / duration);
      const eased = 1 - Math.pow(1 - progress, 3);
      const current = el("bootCount");
      if (!current) return;
      current.textContent = formatCount(target * eased);
      if (progress < 1) requestAnimationFrame(frame);
    };
    requestAnimationFrame(frame);
  }

  function scheduleScene5() {
    const gen = S.gen;
    const light = S.style === "light";
    const wait = Math.max(light ? 500 : 1600,
      S.t0 + (light ? 1800 : 6400) - performance.now());
    at(gen, wait, scene5);
  }

  function scene5() {
    const gen = S.gen;
    const light = S.style === "light";
    const lines = el("bootLines");
    if (lines) lines.classList.add("boot-fade");
    setZh(S.displayName ? `欢迎访问，${S.displayName}` : "欢迎访问");
    setEn("WELCOME, SESSION ESTABLISHED");
    setProgress(96);
    const glow = el("bootGlow");
    if (glow) glow.classList.add("boot-go");
    const flash = el("bootFlash");
    at(gen, light ? 200 : 420, () => {
      if (!flash) return;
      flash.style.transition = "opacity 70ms linear";
      flash.style.opacity = "0.55";
    });
    at(gen, light ? 250 : 510, () => {
      if (!flash) return;
      flash.style.transition = "opacity 340ms cubic-bezier(.4,0,.2,1)";
      flash.style.opacity = "0";
      setProgress(100);
    });
    at(gen, light ? 600 : 1210, () => reveal("done"));
  }

  function applyData(overview) {
    if (S.state !== "playing" || S.dataReady) return;
    S.dataReady = true;
    S.countTarget = toNumber(overview && overview.total);
    showMeta("assets");
    countUp(S.countTarget);
    setText("bootOnline", `${formatCount(overview && overview.online)} 台在线`);
    setText("bootToday", `${formatCount(overview && overview.today_collected)} 台今日已采`);
    const scan = el("bootScan");
    if (scan) {
      scan.classList.remove("boot-go");
      void scan.offsetWidth;
      scan.classList.add("boot-go");
    }
    setProgress(84);
    scheduleScene5();
  }

  function scene4() {
    S.scene4 = true;
    setZh("正在载入资产索引");
    setEn("LOADING ASSET INDEX");
    showMeta("wait");
    showLine("assets");
    setProgress(64);
    if (S.pendingFailed) {
      dataFailed();
      return;
    }
    if (S.pendingOverview) applyData(S.pendingOverview);
  }

  function data(overview) {
    if (S.state !== "playing" || S.dataReady) return;
    if (!S.scene4) {
      S.pendingOverview = overview || {};
      return;
    }
    applyData(overview);
  }

  function dataFailed() {
    if (S.state !== "playing" || S.dataReady) return;
    if (!S.scene4) {
      S.pendingFailed = true;
      return;
    }
    S.dataReady = true;
    setZh("资产索引暂不可用");
    setEn("ASSET INDEX UNAVAILABLE");
    // 同步修正左下状态行，避免还挂着“正在载入资产索引”
    const assetsLine = el("bootLines")
      && el("bootLines").querySelector('.boot-line[data-k="assets"]');
    if (assetsLine) {
      assetsLine.classList.remove("boot-on");
      const zhNode = assetsLine.querySelector("b");
      const enNode = assetsLine.querySelector("em");
      if (zhNode) zhNode.textContent = "资产索引读取失败";
      if (enNode) enNode.textContent = "ASSET INDEX UNAVAILABLE";
    }
    showMeta(null);
    setProgress(84);
    scheduleScene5();
  }

  function timelineLight(gen) {
    // 轻量样式：三幕（品牌 → 身份 → 数据就绪），约 2.5s，不播角色/资产/欢迎的长叙事
    setZh("主机资产中心");
    setEn("HOST CONFIGURATION CENTER");
    setProgress(8);
    at(gen, 300, () => {
      if (S.layer) S.layer.classList.add("boot-lit");
      drawWave();
      setZh("建立安全会话");
      setEn("ESTABLISHING SECURE SESSION");
      setProgress(30);
    });
    at(gen, 800, () => {
      setZh("门户身份已核验");
      setEn("PORTAL IDENTITY VERIFIED");
      setProgress(48);
      showLine("identity");
    });
    at(gen, 1100, () => {
      showMeta("identity");
      setProgress(58);
    });
    at(gen, 1500, () => scene4());
  }

  function timeline(gen) {
    setZh("主机资产中心");
    setEn("HOST CONFIGURATION CENTER");
    setProgress(5);
    at(gen, 1000, () => {
      if (S.layer) S.layer.classList.add("boot-lit");
      drawWave();
      setZh("建立安全会话");
      setEn("ESTABLISHING SECURE SESSION");
      setProgress(16);
    });
    at(gen, 2200, () => {
      setZh("门户身份已核验");
      setEn("PORTAL IDENTITY VERIFIED");
      setProgress(30);
      showLine("identity");
    });
    at(gen, 2900, () => {
      showMeta("identity");
      setProgress(40);
    });
    at(gen, 3500, () => {
      showLine("role");
      setZh(roleHeadline());
      setEn("ROLE GRANTED");
      setProgress(52);
    });
    at(gen, 4200, () => scene4());
  }

  function start(me) {
    if (S.state !== "idle") return;
    S.layer = el("bootLayer");
    S.user = (me && me.username) || "";
    S.displayName = (me && (me.display_name || me.username)) || "门户用户";
    S.roles = me && Array.isArray(me.roles) ? me.roles : [];
    if (S.pendingSkip) {
      S.state = "done";
      if (!S.force) writeMarks();
      clearForceOnce();
      hideLayer("skip");
      return;
    }
    if (S.mode === "daily" && !S.force) {
      let shownThisSession = false;
      try { shownThisSession = sessionStorage.getItem("hcc.boot.shown") === "1"; } catch (_) {}
      if ((S.user && lastDay(S.user) === today()) || shownThisSession) {
        S.state = "done";
        hideLayer("daily");
        return;
      }
    }
    if (!S.layer) {
      S.state = "done";
      unlockApp();
      return;
    }
    try {
      S.state = "playing";
      S.t0 = performance.now();
      S.gen += 1;
      const gen = S.gen;
      const layer = S.layer;
      layer.classList.remove("boot-hidden", "out", "gone");
      layer.classList.add("boot-playing");
      layer.setAttribute("aria-hidden", "false");
      document.documentElement.classList.add("boot-lock");
      writeIdentity();
      const button = el("bootSkip");
      if (button) button.hidden = S.allowSkip === false;
      S.failId = window.setTimeout(() => {
        // 只在「层已显示、数据仍未就绪」时兜底收尾；正常收尾由幕 5 自己完成
        if (S.state === "playing" && !S.dataReady) reveal("failsafe");
      }, FAILSAFE);
      S.timers.push(S.failId);
      S.capId = window.setTimeout(() => {
        if (S.state === "playing") reveal("timeout");
      }, MAX);
      S.timers.push(S.capId);
      document.addEventListener("visibilitychange", () => {
        if (!document.hidden && S.state === "playing" && S.t0 && performance.now() - S.t0 > MAX) {
          reveal("timeout");
        }
      });
      if (S.reduced) {
        layer.classList.add("boot-lit");
        setZh("主机资产中心");
        setEn("HOST CONFIGURATION CENTER");
        setProgress(40);
        at(gen, 600, () => reveal("reduced-motion"));
        return;
      }
      // 让浏览器先绘制一帧「层已显示、文案仍透明」的状态，首幕渐显/波形过渡才会真正播放
      requestAnimationFrame(() => {
        if (gen !== S.gen || S.finished) return;
        if (S.style === "light") timelineLight(gen);
        else timeline(gen);
      });
    } catch (error) {
      console.warn("[hcc-boot] start failed", error);
      reveal("error");
    }
  }

  function gate() {
    const cfg = readCfg();
    S.mode = cfg.mode;
    S.style = cfg.style;
    S.allowSkip = cfg.allowSkip;
    S.force = !!window.__HCC_BOOT_FORCE__;
    S.reduced = !!(window.matchMedia && window.matchMedia("(prefers-reduced-motion: reduce)").matches);
    S.layer = el("bootLayer");
    if (window.__HCC_BOOT_SKIP__) {
      S.state = "done";
      window.__HCC_BOOT__ = {
        reason: window.__HCC_BOOT_REASON__ || "off",
        elapsed: 0,
        user: "",
      };
      clearForceOnce();
      unlockApp();
      return;
    }
    if (!cfg.enabled && !S.force) {
      S.state = "done";
      hideLayer("off");
      return;
    }
    if (S.mode === "off" && !S.force) {
      S.state = "done";
      hideLayer("off");
      return;
    }
    if (document.hidden) {
      S.state = "done";
      window.__HCC_BOOT__ = { reason: "hidden", elapsed: 0, user: "" };
      clearForceOnce();
      hideLayer("hidden");
      return;
    }
    if (!S.layer) {
      S.state = "done";
      unlockApp();
      return;
    }
    bindSkip();
  }

  return { gate, start, data, dataFailed, skip, reveal };
})();

function init() {
  initTheme();
  if (window.HCCBoot) window.HCCBoot.gate();
  const hash = new URLSearchParams(window.location.hash.slice(1));
  const requestedView = hash.get("view");
  const now = new Date();
  $("#reportMonth").value = `${now.getFullYear()}-${String(now.getMonth()+1).padStart(2, "0")}`;
  state.report.month = $("#reportMonth").value;
  setupDeployCommands();
  setupEvents();
  loadVersion();
  connect().then(ok => {
    if (ok && requestedView && titles[requestedView]) switchView(requestedView);
  });
  setInterval(() => {
    if (!state.user) return;
    refreshCurrent().catch(error => {
      if (error.message !== "UNAUTHORIZED" && error.message !== "FORBIDDEN") {
        setServerState(false);
        scheduleReconnect();
      }
    });
  }, 30000);
}

init();
