<template>
  <main class="login-error">
    <section>
      <span class="mono">AUTHENTICATION ERROR</span>
      <h1>登录未完成</h1>
      <p>门户授权码无效、已过期，或当前账号没有本系统访问权限。</p>
      <el-button type="primary" @click="retry">重新登录</el-button>
    </section>
  </main>
</template>

<script setup>
function retry() {
  window.location.assign('/api/auth/sso-redirect?path=/')
}
</script>

<style scoped>
.login-error {
  min-height: 100%;
  display: grid;
  place-items: center;
  padding: 24px;
  background:
    radial-gradient(700px 280px at 80% 0%, rgba(77, 107, 254, 0.14), transparent 65%),
    var(--hzx-bg);
}

.login-error section {
  width: min(520px, 100%);
  padding: 38px;
  border: 1px solid var(--hzx-border);
  border-radius: 18px;
  background: var(--hzx-surface);
  box-shadow: var(--hzx-shadow-md);
}

.login-error span {
  color: var(--el-color-primary);
  font-size: 11px;
  font-weight: 700;
  letter-spacing: 0.12em;
}

.login-error h1 {
  margin: 12px 0 8px;
  color: var(--hzx-text);
}

.login-error p {
  margin: 0 0 24px;
  color: var(--hzx-text-2);
}
</style>
