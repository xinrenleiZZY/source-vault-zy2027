const PROTOCOL = "hzxrdp";
const CONNECTOR_PATH = "/hzx-rdp/connect.ps1";
const MONITOR_PATH = "/hzx-rdp/monitor.ps1";
const VERSION_PATH = "/hzx-rdp/version.json";
export const CONNECTOR_VERSION = "3.0.0";
const REGISTER_PROTOCOL_B64 =
  "JABjAG8AbQBtAGEAbgBkAFAAYQB0AGgAIAA9ACAASgBvAGkAbgAtAFAAYQB0AGgAIAAkAGUAbgB2ADoATABPAEMAQQBMAEEAUABQAEQAQQBUAEEAIAAnAGgAegB4AC0AcgBkAHAAXABjAG8AbgBuAGUAYwB0AC4AcABzADEAJwAKACQAcAByAG8AdABvAGMAbwBsAEMAbwBtAG0AYQBuAGQAIAA9ACAAJwBwAG8AdwBlAHIAcwBoAGUAbABsAC4AZQB4AGUAIAAtAE4AbwBMAG8AZwBvACAALQBOAG8AbgBJAG4AdABlAHIAYQBjAHQAaQB2AGUAIAAtAE4AbwBQAHIAbwBmAGkAbABlACAALQBFAHgAZQBjAHUAdABpAG8AbgBQAG8AbABpAGMAeQAgAEIAeQBwAGEAcwBzACAALQBGAGkAbABlACAAIgAnACAAKwAgACQAYwBvAG0AbQBhAG4AZABQAGEAdABoACAAKwAgACcAIgAgACIAJQAxACIAJwAKACQAYwBsAGEAcwBzAGUAcwAgAD0AIAAnAEgASwBDAFUAOgBcAFMAbwBmAHQAdwBhAHIAZQBcAEMAbABhAHMAcwBlAHMAXABoAHoAeAByAGQAcAAnAAoATgBlAHcALQBJAHQAZQBtACAALQBQAGEAdABoACAAJABjAGwAYQBzAHMAZQBzACAALQBGAG8AcgBjAGUAIAB8ACAATwB1AHQALQBOAHUAbABsAAoATgBlAHcALQBJAHQAZQBtACAALQBQAGEAdABoACAAIgAkAGMAbABhAHMAcwBlAHMAXABzAGgAZQBsAGwAXABvAHAAZQBuAFwAYwBvAG0AbQBhAG4AZAAiACAALQBGAG8AcgBjAGUAIAB8ACAATwB1AHQALQBOAHUAbABsAAoAUwBlAHQALQBJAHQAZQBtACAALQBQAGEAdABoACAAJABjAGwAYQBzAHMAZQBzACAALQBWAGEAbAB1AGUAIAAnAFUAUgBMADoAaAB6AHgAcgBkAHAAIABQAHIAbwB0AG8AYwBvAGwAJwAKAE4AZQB3AC0ASQB0AGUAbQBQAHIAbwBwAGUAcgB0AHkAIAAtAFAAYQB0AGgAIAAkAGMAbABhAHMAcwBlAHMAIAAtAE4AYQBtAGUAIAAnAFUAUgBMACAAUAByAG8AdABvAGMAbwBsACcAIAAtAFYAYQBsAHUAZQAgACcAJwAgAC0AUAByAG8AcABlAHIAdAB5AFQAeQBwAGUAIABTAHQAcgBpAG4AZwAgAC0ARgBvAHIAYwBlACAAfAAgAE8AdQB0AC0ATgB1AGwAbAAKAFMAZQB0AC0ASQB0AGUAbQAgAC0AUABhAHQAaAAgACIAJABjAGwAYQBzAHMAZQBzAFwAcwBoAGUAbABsAFwAbwBwAGUAbgBcAGMAbwBtAG0AYQBuAGQAIgAgAC0AVgBhAGwAdQBlACAAJABwAHIAbwB0AG8AYwBvAGwAQwBvAG0AbQBhAG4AZAA=";

interface VMOpts {
  name: string;
  ip: string;
  port?: number;
  username?: string | null;
}

export interface RdpSession {
  id: number;
  token: string;
}

/** 生成连接 .bat（手动下载兜底方案） */
export function buildConnectBat(vm: VMOpts): string {
  const target = vm.port && vm.port !== 3389 ? `${vm.ip}:${vm.port}` : vm.ip;
  const lines = ["@echo off", `echo 正在连接 ${vm.name} (${target})...`, ""];
  lines.push(`mstsc /v:${target} /f`, "pause");
  return lines.join("\r\n");
}

/** 触发 hzxrdp:// 协议，自动打开远程桌面 */
export function openVmRdp(vm: VMOpts, session?: RdpSession): void {
  const q = new URLSearchParams();
  if (vm.username) q.set("user", vm.username);
  q.set("portal", window.location.origin);
  if (vm.port && vm.port !== 3389) q.set("port", String(vm.port));
  if (session) {
    q.set("sid", String(session.id));
    q.set("session_token", session.token);
    q.set(
      "callback",
      `${window.location.origin}/api/vms/sessions/${session.id}`
    );
  }
  const query = q.toString();
  window.location.href = `${PROTOCOL}://${vm.ip}${query ? `?${query}` : ""}`;
}

export async function fetchConnectorVersion(): Promise<{ version: string; notes?: string }> {
  const response = await fetch(`${VERSION_PATH}?t=${Date.now()}`, {
    cache: "no-store",
    credentials: "omit",
  });
  if (!response.ok) throw new Error("无法获取连接脚本版本");
  return response.json();
}

function downloadBat(content: string, filename: string): void {
  const blob = new Blob([content], { type: "application/octet-stream" });
  const url = URL.createObjectURL(blob);
  const a = document.createElement("a");
  a.href = url;
  a.download = filename;
  document.body.appendChild(a);
  a.click();
  document.body.removeChild(a);
  URL.revokeObjectURL(url);
}

/** 下载连接 .bat 手动执行（兜底） */
export function downloadConnectBat(vm: VMOpts): void {
  downloadBat(buildConnectBat(vm), `connect_${vm.name}.bat`);
}

/**
 * 生成一键部署批处理。
 * 从门户公开静态资源下载，避免把大型 PowerShell 脚本内嵌到浏览器包。
 */
export function buildDeployBat(origin?: string): string {
  const base = (origin || (typeof window !== "undefined" ? window.location.origin : "")).replace(/\/$/, "");
  const connectorUrl = `${base}${CONNECTOR_PATH}`;
  const monitorUrl = `${base}${MONITOR_PATH}`;
  const lines = [
    "@echo off",
    "setlocal",
    'set "DIR=%USERPROFILE%\\AppData\\Local\\hzx-rdp"',
    'if not exist "%DIR%" mkdir "%DIR%" >nul 2>&1',
    "",
    `echo Installing hzxrdp connector v${CONNECTOR_VERSION}...`,
    `powershell -NoProfile -ExecutionPolicy Bypass -Command "$dir = Join-Path $env:LOCALAPPDATA 'hzx-rdp'; New-Item -ItemType Directory -Force -Path $dir | Out-Null; Invoke-WebRequest -UseBasicParsing -Uri '${connectorUrl}' -OutFile (Join-Path $dir 'connect.ps1'); Invoke-WebRequest -UseBasicParsing -Uri '${monitorUrl}' -OutFile (Join-Path $dir 'monitor.ps1'); if (-not (Select-String -Path (Join-Path $dir 'connect.ps1') -Pattern 'ConnectorVersion' -Quiet) -or -not (Select-String -Path (Join-Path $dir 'monitor.ps1') -Pattern 'MonitorVersion' -Quiet)) { exit 2 }"`,
    "if errorlevel 1 goto :deploy_failed",
    "",
    `powershell -NoProfile -ExecutionPolicy Bypass -EncodedCommand ${REGISTER_PROTOCOL_B64}`,
    "",
    "echo.",
    "echo  Connector installation completed.",
    "echo  The launcher checks for updates automatically.",
    "echo  Log: %LOCALAPPDATA%\\hzx-rdp\\connector.log",
    "pause",
    "exit /b 0",
    "",
    ":deploy_failed",
    "echo.",
    `echo  Installation failed: could not download or validate connector v${CONNECTOR_VERSION}.`,
    `echo  connector URL: ${connectorUrl}`,
    "pause",
    "exit /b 1",
  ];
  return lines.join("\r\n");
}

/** 一键下载部署批处理（用户需在本机运行一次） */
export function downloadDeployBat(): void {
  window.location.assign(`/hzx-rdp/deploy.bat?v=${CONNECTOR_VERSION}`);
}
