const DEFAULTS = {
  enabled: true,
  mode: 'daily',
  style: 'full',
  allowSkip: true
}

const state = {
  started: false,
  revealing: false,
  scene4: false,
  data: null,
  dataFailed: false,
  config: { ...DEFAULTS },
  user: null,
  timers: [],
  gen: 0
}

const q = (selector) => document.querySelector(selector)

function config() {
  const injected = window.__HZX_BOOT_CFG__
  let local = {}
  try {
    local = JSON.parse(localStorage.getItem('hzx.boot.cfg') || '{}')
  } catch {
    local = {}
  }
  return { ...DEFAULTS, ...local, ...(injected && typeof injected === 'object' ? injected : {}) }
}

function later(fn, delay, gen) {
  const timer = window.setTimeout(() => {
    if (gen === state.gen) fn()
  }, delay)
  state.timers.push(timer)
  return timer
}

function clearTimers() {
  state.timers.forEach((timer) => window.clearTimeout(timer))
  state.timers = []
}

function setText(zh, en, progress) {
  const zhNode = q('#bootZh')
  const enNode = q('#bootEn')
  const progressNode = q('#bootProgress')
  if (zhNode) zhNode.textContent = zh
  if (enNode) enNode.textContent = en
  if (progressNode) progressNode.style.width = `${progress}%`
}

function setLine(name, on = true) {
  const node = q(`[data-boot-line="${name}"]`)
  if (!node) return
  node.classList.add('boot-show')
  node.classList.toggle('boot-on', on)
}

function setMeta() {
  const meta = q('#bootMeta')
  if (!meta || !state.user) return
  const roles = (state.user.roles || []).slice(0, 3).join(' / ') || 'PORTAL USER'
  meta.innerHTML = ''
  const identity = document.createElement('div')
  identity.className = 'boot-identity'
  const name = document.createElement('strong')
  name.textContent = state.user.display_name || state.user.username || '门户用户'
  const detail = document.createElement('span')
  detail.textContent = `${state.user.username || ''} · ${roles}`
  identity.append(name, detail)
  meta.append(identity)
}

function setDataMeta() {
  const meta = q('#bootMeta')
  if (!meta || !state.data) return
  q('#bootLayer')?.classList.add('boot-on-data')
  const stats = state.data.stats || {}
  meta.innerHTML = ''
  const grid = document.createElement('div')
  grid.className = 'boot-data-grid'
  const values = [
    ['任务总数', stats.total_tasks ?? 0],
    ['已启用', stats.enabled_tasks ?? 0],
    ['成功率', `${stats.success_rate ?? 0}%`]
  ]
  values.forEach(([label, value]) => {
    const item = document.createElement('div')
    const strong = document.createElement('strong')
    strong.textContent = String(value)
    const span = document.createElement('span')
    span.textContent = label
    item.append(strong, span)
    grid.append(item)
  })
  meta.append(grid)
}

function unlockApp() {
  document.documentElement.classList.remove('boot-lock')
  q('#app')?.removeAttribute('aria-hidden')
}

function finalize(reason) {
  const layer = q('#bootLayer')
  if (!layer || state.revealing) return
  state.revealing = true
  state.revealingReason = reason
  clearTimers()
  unlockApp()
  layer.classList.add('out')
  layer.setAttribute('aria-hidden', 'true')
  try {
    const url = new URL(window.location.href)
    if (url.searchParams.get('boot') === '1') {
      url.searchParams.delete('boot')
      history.replaceState({}, '', `${url.pathname}${url.search}${url.hash}`)
    }
  } catch {
    // URL 清理失败不影响揭幕。
  }
  window.__HZX_BOOT__ = {
    reason,
    elapsed: Math.round(performance.now() - (state.t0 || performance.now())),
    user: state.user?.username || ''
  }
  window.setTimeout(() => {
    layer.classList.add('gone')
  }, 820)
}

function reveal(reason) {
  const layer = q('#bootLayer')
  if (!layer || state.revealing) return
  layer.classList.add('boot-flashing')
  setText('欢迎访问，' + (state.user?.display_name || '门户用户'), 'SESSION ESTABLISHED', 100)
  window.setTimeout(() => {
    setLine('tasks', true)
    finalize(reason)
  }, 510)
}

function scheduleFinish(gen, light = false) {
  if (!state.scene4) return
  const minimum = light ? 1800 : 6400
  const tail = light ? 500 : 1600
  const remaining = Math.max(tail, state.t0 + minimum - performance.now())
  later(() => reveal('done'), remaining, gen)
}

function scene4(gen, light = false) {
  if (state.scene4) return
  state.scene4 = true
  setText('正在载入任务索引', 'LOADING TASK INDEX', 64)
  setLine('tasks')
  if (state.data) setDataMeta()
  if (state.dataFailed) setText('任务索引暂不可用', 'TASK INDEX UNAVAILABLE', 76)
  if (state.data || state.dataFailed) scheduleFinish(gen, light)
}

export function bootGate() {
  const cfg = config()
  state.config = normalizeConfig(cfg)
  window.__HZX_BOOT_CFG__ = state.config
  const layer = q('#bootLayer')
  if (!layer) return
  const force = new URLSearchParams(window.location.search).get('boot') === '1'
  if (force) {
    sessionStorage.setItem('hzx.boot.force', '1')
  }
  const forced = force || sessionStorage.getItem('hzx.boot.force') === '1'
  const mode = new URLSearchParams(window.location.search).get('style')
  if (mode === 'light' || mode === 'full') state.config.style = mode
  const alreadySession = sessionStorage.getItem('hzx.boot.shown') === '1'
  if (!forced && (!state.config.enabled || (state.config.mode === 'session' && alreadySession))) {
    layer.classList.add('gone')
  }
}

function normalizeConfig(raw) {
  return {
    enabled: raw.enabled !== false,
    mode: ['daily', 'session', 'always'].includes(raw.mode) ? raw.mode : 'daily',
    style: ['full', 'light'].includes(raw.style) ? raw.style : 'full',
    allowSkip: raw.allowSkip !== false
  }
}

export function startBoot(user) {
  if (state.started && !state.revealing) return
  if (state.revealing) return
  const layer = q('#bootLayer')
  if (!layer || layer.classList.contains('gone')) return
  state.user = user
  state.config = normalizeConfig(config())
  const force = sessionStorage.getItem('hzx.boot.force') === '1'
  const dayKey = `hzx.boot.day.${user.uid}.${user.tenant_id}`
  const today = new Date().toISOString().slice(0, 10)
  if (!force && !state.config.enabled) {
    layer.classList.add('gone')
    return
  }
  if (!force && state.config.mode === 'daily' && localStorage.getItem(dayKey) === today) {
    layer.classList.add('gone')
    return
  }
  if (!force && document.hidden) {
    layer.classList.add('gone')
    return
  }

  state.started = true
  state.gen += 1
  const gen = state.gen
  state.t0 = performance.now()
  state.scene4 = false
  state.data = null
  state.dataFailed = false
  state.revealing = false
  clearTimers()
  layer.classList.remove('boot-hidden', 'out', 'gone', 'boot-flashing')
  layer.setAttribute('aria-hidden', 'false')
  document.documentElement.classList.add('boot-lock')
  q('#app')?.setAttribute('aria-hidden', 'true')
  sessionStorage.setItem('hzx.boot.shown', '1')
  if (state.config.mode === 'daily') localStorage.setItem(dayKey, today)

  const light = state.config.style === 'light'
  const skip = q('#bootSkip')
  if (skip) skip.hidden = !state.config.allowSkip
  const skipHandler = () => {
    if (state.config.allowSkip) reveal('skip')
  }
  q('#bootSkip')?.addEventListener('click', skipHandler, { once: true })
  layer.addEventListener('click', skipHandler, { once: true })
  window.addEventListener(
    'keydown',
    (event) => {
      if (event.key === 'Escape' && state.config.allowSkip) reveal('skip')
    },
    { once: true }
  )

  setText('HZX 定时任务系统', 'HZX SCHEDULER CONTROL CENTER', 5)
  setLine('session', false)
  setLine('identity', false)
  setLine('tasks', false)
  if (matchMedia('(prefers-reduced-motion: reduce)').matches) {
    later(() => reveal('reduced-motion'), 600, gen)
    return
  }
  if (light) {
    later(() => {
      layer.classList.add('boot-lit')
      setText('建立安全会话', 'ESTABLISHING SECURE SESSION', 30)
      setLine('session')
    }, 300, gen)
    later(() => {
      setText('门户身份已核验', 'PORTAL IDENTITY VERIFIED', 48)
      setLine('identity')
    }, 800, gen)
    later(() => setMeta(), 1050, gen)
    later(() => scene4(gen, true), 1500, gen)
  } else {
    later(() => {
      layer.classList.add('boot-lit')
      setText('建立安全会话', 'ESTABLISHING SECURE SESSION', 16)
      setLine('session')
    }, 1000, gen)
    later(() => {
      setText('门户身份已核验', 'PORTAL IDENTITY VERIFIED', 30)
      setLine('identity')
    }, 2200, gen)
    later(() => {
      setMeta()
      setText('身份信息已载入', 'IDENTITY RESOLVED', 40)
    }, 2900, gen)
    later(() => setText('角色授权 · HZX', 'ROLE GRANTED', 52), 3500, gen)
    later(() => scene4(gen, false), 4200, gen)
  }
  later(() => reveal('failsafe'), 9000, gen)
  later(() => reveal('timeout'), 10000, gen)
}

export function bootData(dashboard) {
  state.data = dashboard
  if (state.scene4) {
    setDataMeta()
    scheduleFinish(state.gen, state.config.style === 'light')
  }
}

export function bootDataFailed() {
  state.dataFailed = true
  if (state.scene4) setText('任务索引暂不可用', 'TASK INDEX UNAVAILABLE', 76)
}

