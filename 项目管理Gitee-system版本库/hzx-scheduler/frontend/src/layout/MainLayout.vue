<template>
  <el-container class="layout">
    <el-aside width="210px" class="aside">
      <div class="logo">
        <el-icon :size="22"><AlarmClock /></el-icon>
        <span>HZX 定时任务</span>
      </div>
      <el-menu :default-active="activeMenu" router class="menu">
        <el-menu-item v-for="item in menus" :key="item.path" :index="item.path">
          <el-icon><component :is="item.icon" /></el-icon>
          <span>{{ item.title }}</span>
        </el-menu-item>
      </el-menu>
      <div class="aside-footer mono">{{ appInfo.version }}</div>
    </el-aside>

    <el-container>
      <el-header class="header">
        <div class="header-title">{{ currentTitle }}</div>
        <div class="header-right">
          <el-tag type="success" effect="plain" size="small">调度器运行中</el-tag>
          <el-popover
            v-model:visible="menuVisible"
            placement="bottom-end"
            :width="340"
            trigger="click"
            popper-class="user-menu-popper"
          >
            <template #reference>
              <button class="user-chip" type="button" aria-label="用户菜单">
                <span class="user-avatar">{{ userInitial }}</span>
                <span class="user-name">{{ currentUser?.display_name || currentUser?.username }}</span>
                <el-icon><ArrowDown /></el-icon>
              </button>
            </template>
            <div class="profile-menu">
              <div class="profile-head">
                <span class="profile-avatar">{{ userInitial }}</span>
                <div class="profile-copy">
                  <strong>{{ currentUser?.display_name || currentUser?.username }}</strong>
                  <span><i></i>{{ roleText }}</span>
                </div>
                <el-tag v-if="isAdmin" size="small" type="danger" effect="plain">ADMIN</el-tag>
              </div>
              <div class="portal-status">
                <CircleCheckFilled />
                <span>已通过企业门户登录</span>
              </div>
              <div class="profile-actions">
                <button type="button" @click="showPersonalInfo">
                  <User /><span>个人信息</span>
                </button>
                <button type="button" @click="openTutorial">
                  <QuestionFilled /><span>帮助</span>
                </button>
                <button type="button" @click="openApiDocs">
                  <Document /><span>API 文档</span>
                </button>
                <button type="button" @click="openPortal">
                  <Monitor /><span>前往企业门户</span>
                </button>
              </div>
              <div class="profile-theme">
                <span>界面主题</span>
                <div>
                  <button type="button" :class="{ active: !dark }" @click="setTheme(false)">
                    <Sunny /> 亮色
                  </button>
                  <button type="button" :class="{ active: dark }" @click="setTheme(true)">
                    <Moon /> 暗色
                  </button>
                </div>
              </div>
              <div class="profile-footer-actions">
                <button type="button" @click="syncAccount">
                  <Switch /><span>同步账户信息</span>
                </button>
                <button type="button" @click="logoutLocal">
                  <Right /><span>退出本系统</span>
                </button>
                <button type="button" class="danger" @click="logoutFromPortal">
                  <SwitchButton /><span>同时退出门户</span>
                </button>
              </div>
            </div>
          </el-popover>
        </div>
      </el-header>
      <el-main class="main">
        <router-view v-slot="{ Component }">
          <keep-alive :max="3">
            <component :is="Component" />
          </keep-alive>
        </router-view>
      </el-main>
    </el-container>
  </el-container>
</template>

<script setup>
import { computed, onMounted, ref } from 'vue'
import { useRoute, useRouter } from 'vue-router'
import { ElMessage, ElMessageBox } from 'element-plus'
import {
  ArrowDown,
  CircleCheckFilled,
  Document,
  Monitor,
  Moon,
  QuestionFilled,
  Right,
  Sunny,
  Switch,
  SwitchButton,
  User
} from '@element-plus/icons-vue'
import {
  getAppInfo,
  getDashboard,
  getSettings,
  logoutCurrent,
  logoutPortal,
  updateSettings
} from '../api'
import { bootData, bootDataFailed, startBoot } from '../boot'
import { clearCurrentUser, currentUser, ensureCurrentUser } from '../auth/session'

const route = useRoute()
const router = useRouter()
const appInfo = ref({ version: '' })
const dark = ref(false)
const menuVisible = ref(false)

const menus = [
  { path: '/dashboard', title: '首页', icon: 'HomeFilled' },
  { path: '/tasks', title: '任务管理', icon: 'List' },
  { path: '/monitor', title: '任务监控', icon: 'Monitor' },
  { path: '/logs', title: '日志', icon: 'Document' },
  { path: '/bots', title: '应用机器人', icon: 'MagicStick' },
  { path: '/chats', title: '群聊配置', icon: 'ChatDotRound' },
  { path: '/users', title: '用户配置', icon: 'User' },
  { path: '/backup', title: '备份恢复', icon: 'RefreshLeft' },
  { path: '/email', title: '邮箱反馈', icon: 'Message' },
  { path: '/settings', title: '设置', icon: 'Setting' },
  { path: '/tutorial', title: '使用教程', icon: 'Reading' }
]

const activeMenu = computed(() => route.path)
const currentTitle = computed(() => route.meta?.title || '首页')
const userInitial = computed(() => {
  const value = currentUser.value?.display_name || currentUser.value?.username || 'H'
  return value.slice(0, 1).toUpperCase()
})
const roleText = computed(() => {
  const roles = currentUser.value?.roles || []
  if (!roles.length) return '企业门户用户'
  const labels = { admin: '超级管理员', operator: '任务操作员', viewer: '只读用户' }
  return roles.map((role) => labels[role] || role).join(' / ')
})
const isAdmin = computed(() => (currentUser.value?.roles || []).includes('admin'))

function applyDark(value) {
  document.documentElement.classList.toggle('dark', value)
  localStorage.setItem('hzx-theme', value ? 'dark' : 'light')
}

async function toggleDark(value) {
  applyDark(value)
  try {
    await updateSettings({ theme: value ? 'dark' : 'light' })
  } catch (e) {
    /* 忽略持久化失败 */
  }
}

async function setTheme(value) {
  dark.value = value
  await toggleDark(value)
}

function showPersonalInfo() {
  menuVisible.value = false
  ElMessageBox.alert(
    `用户名：${currentUser.value?.username || '—'}\n显示名称：${currentUser.value?.display_name || '—'}\n租户 ID：${currentUser.value?.tenant_id || '—'}\n角色：${roleText.value}`,
    '个人信息',
    { confirmButtonText: '关闭', customClass: 'profile-info-message' }
  )
}

function openTutorial() {
  menuVisible.value = false
  router.push('/tutorial')
}

function openApiDocs() {
  menuVisible.value = false
  window.open('/docs', '_blank', 'noopener')
}

function openPortal() {
  menuVisible.value = false
  if (appInfo.value.portal_url) window.open(appInfo.value.portal_url, '_blank', 'noopener')
}

async function syncAccount() {
  menuVisible.value = false
  await ensureCurrentUser(true)
  ElMessage.success('账户信息已同步')
}

async function logoutLocal() {
  menuVisible.value = false
  try {
    await logoutCurrent()
  } finally {
    clearCurrentUser()
  }
}

function logoutFromPortal() {
  menuVisible.value = false
  clearCurrentUser()
  logoutPortal()
}

onMounted(async () => {
  if (currentUser.value) {
    startBoot(currentUser.value)
  }
  getDashboard().then(bootData).catch(bootDataFailed)
  try {
    appInfo.value = await getAppInfo()
  } catch (e) {
    /* ignore */
  }
  try {
    const s = await getSettings()
    dark.value = s.theme === 'dark'
    applyDark(dark.value)
  } catch (e) {
    dark.value = localStorage.getItem('hzx-theme') === 'dark'
    applyDark(dark.value)
  }
})
</script>

<style scoped>
.layout {
  height: 100%;
}

.aside {
  background: var(--hzx-aside-bg);
  border-right: 1px solid var(--hzx-aside-border);
  display: flex;
  flex-direction: column;
  position: relative;
  overflow: hidden;
  transition: background 0.3s ease;
}

/* 侧边栏顶部柔和光晕 */
.aside::before {
  content: '';
  position: absolute;
  top: -110px;
  left: -70px;
  width: 260px;
  height: 260px;
  border-radius: 50%;
  background: radial-gradient(circle, rgba(74, 125, 255, 0.38), transparent 66%);
  pointer-events: none;
}

.aside::after {
  content: '';
  position: absolute;
  bottom: -120px;
  right: -80px;
  width: 240px;
  height: 240px;
  border-radius: 50%;
  background: radial-gradient(circle, rgba(123, 92, 255, 0.28), transparent 68%);
  pointer-events: none;
}

.logo {
  position: relative;
  z-index: 1;
  height: 64px;
  display: flex;
  align-items: center;
  gap: 10px;
  padding: 0 16px;
  font-weight: 700;
  font-size: 15.5px;
  letter-spacing: 0.3px;
  color: #ffffff;
  border-bottom: 1px solid var(--hzx-aside-border);
  white-space: nowrap;
}

.logo .el-icon {
  flex: none;
  width: 34px;
  height: 34px;
  border-radius: 11px;
  color: #ffffff;
  background: var(--hzx-brand-grad);
  box-shadow: 0 10px 20px -10px rgba(74, 125, 255, 0.95);
}

.menu {
  position: relative;
  z-index: 1;
  border-right: none;
  background: transparent;
  flex: 1;
  padding: 10px 0;
  overflow-y: auto;
}

.aside-footer {
  position: relative;
  z-index: 1;
  padding: 12px 18px;
  color: var(--hzx-muted);
  font-size: 12px;
  letter-spacing: 0.4px;
  border-top: 1px solid var(--hzx-aside-border);
}

.header {
  position: relative;
  z-index: 2;
  display: flex;
  align-items: center;
  justify-content: space-between;
  gap: 16px;
  background: var(--hzx-header-bg);
  border-bottom: 1px solid var(--hzx-border);
  backdrop-filter: saturate(180%) blur(10px);
  box-shadow: 0 6px 16px -16px rgba(23, 32, 58, 0.6);
  transition: background-color 0.3s ease, border-color 0.3s ease;
}

.header-title {
  display: flex;
  align-items: center;
  gap: 10px;
  font-size: 17px;
  font-weight: 700;
  letter-spacing: 0.2px;
  color: var(--hzx-text);
}

.header-title::before {
  content: '';
  width: 4px;
  height: 18px;
  border-radius: 4px;
  background: var(--hzx-brand-grad);
}

.header-right {
  display: flex;
  align-items: center;
  gap: 14px;
}

.user-chip {
  display: flex;
  align-items: center;
  gap: 8px;
  min-width: 0;
  padding: 5px 9px 5px 5px;
  border: 1px solid var(--hzx-border);
  border-radius: 999px;
  background: var(--hzx-surface);
  color: var(--hzx-text);
  cursor: pointer;
}

.user-chip:hover {
  border-color: rgba(77, 107, 254, 0.35);
  background: var(--hzx-row-hover);
}

.user-avatar {
  display: grid;
  place-items: center;
  width: 27px;
  height: 27px;
  border-radius: 50%;
  background: var(--hzx-brand-grad);
  color: #fff;
  font-size: 12px;
  font-weight: 700;
}

.user-name {
  max-width: 120px;
  overflow: hidden;
  font-size: 13px;
  text-overflow: ellipsis;
  white-space: nowrap;
}

.main {
  background-color: var(--hzx-bg);
  background-image: radial-gradient(900px 320px at 100% -8%, var(--hzx-bg-glow-1), transparent 62%),
    radial-gradient(720px 300px at -6% -4%, var(--hzx-bg-glow-2), transparent 60%);
  background-repeat: no-repeat;
  padding: 18px 20px 26px;
  overflow-y: auto;
  transition: background-color 0.3s ease;
}

@media (max-width: 700px) {
  .user-name {
    display: none;
  }
}
</style>
