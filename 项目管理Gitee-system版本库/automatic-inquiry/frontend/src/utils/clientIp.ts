export const CLIENT_IP_HEADER = 'X-AIS-Client-IP';
export const CLIENT_IP_SIGNATURE_HEADER = 'X-AIS-Client-IP-Signature';

export interface ClientIpProof {
  ip: string;
  signature: string;
}

let cachedProof: ClientIpProof | null | undefined;
let pending: Promise<ClientIpProof | null> | null = null;

function validBrowserIp(value: unknown): value is string {
  const ip = String(value || '').trim();
  if (!ip || ip.length > 64 || ip === '127.0.0.1' || ip === '::1') return false;
  return /^[0-9a-fA-F:.]+$/.test(ip) && (ip.includes('.') || ip.includes(':'));
}

/**
 * Ask the Windows host agent for the direct browser peer. Docker's port
 * forwarding replaces that peer with 127.0.0.1 / the bridge gateway, while the
 * native host agent still sees the user's real LAN address.
 */
export function getClientIp(): Promise<ClientIpProof | null> {
  if (cachedProof !== undefined) return Promise.resolve(cachedProof);
  if (pending) return pending;
  if (location.protocol === 'https:' || !location.hostname) {
    cachedProof = null;
    return Promise.resolve(null);
  }

  const probeUrl = `http://${location.hostname}:7400/client-ip`;
  pending = (async () => {
    const controller = new AbortController();
    const timer = window.setTimeout(() => controller.abort(), 600);
    try {
      const response = await fetch(probeUrl, {
        cache: 'no-store',
        credentials: 'omit',
        signal: controller.signal,
      });
      if (!response.ok) return null;
      const payload = await response.json() as { ip?: unknown; signature?: unknown };
      const signature = String(payload.signature || '').trim();
      const resolved = validBrowserIp(payload.ip) && /^[0-9a-f]{64}$/i.test(signature)
        ? { ip: payload.ip.trim(), signature }
        : null;
      cachedProof = resolved;
      return resolved;
    } catch {
      return null;
    } finally {
      window.clearTimeout(timer);
      pending = null;
      if (cachedProof === undefined) cachedProof = null;
    }
  })();
  return pending;
}
