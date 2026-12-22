export function createClientId(prefix: string) {
  const cryptoApi =
    typeof globalThis.crypto === "undefined" ? null : globalThis.crypto;
  if (cryptoApi && typeof cryptoApi.randomUUID === "function") {
    return `${prefix}_${cryptoApi.randomUUID().replaceAll("-", "").slice(0, 24)}`;
  }
  if (cryptoApi && typeof cryptoApi.getRandomValues === "function") {
    const bytes = cryptoApi.getRandomValues(new Uint8Array(12));
    return `${prefix}_${Array.from(bytes, (value) =>
      value.toString(16).padStart(2, "0"),
    ).join("")}`;
  }
  return `${prefix}_${Date.now().toString(36)}${Math.random()
    .toString(36)
    .slice(2, 12)}`;
}
