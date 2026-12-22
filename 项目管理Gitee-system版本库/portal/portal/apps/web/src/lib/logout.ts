/**
 * 统一登出逻辑（客户端）。
 *
 * 背景：此前没有 /logout 路由，也没有后端 logout 端点，
 *       侧边栏「登出」按钮直接 removeToken() + router.replace("/login")。
 *       现在侧边栏按钮与 /logout 页面共用这一份逻辑，避免两处行为不一致。
 *
 * 步骤：
 *   1. 尽力通知后端 POST /api/v1/iam/auth/logout（清 refresh/session cookie）
 *   2. 清理内存 access token + /api/auth/me 缓存
 *
 * 注意：后端不可达、超时、404 都**不能**阻塞登出 —— 本地 token 必须清掉，
 *       否则用户会卡在「以为登出了其实没登出」的状态。
 */
import { api } from "./api";
import { removeToken } from "./auth";

export async function performLogout(): Promise<void> {
  try {
    await api.post("/api/v1/iam/auth/logout", undefined, {
      skipAuth: true,      // token 可能已过期，不带 Authorization 也照样能登出
      skipRedirect: true,  // 401 不要触发 api.ts 的自动跳转（登出流程自己会跳）
      timeout: 5_000,
    });
  } catch {
    /* ignore —— 后端清 cookie 是尽力而为 */
  }
  removeToken();
}
