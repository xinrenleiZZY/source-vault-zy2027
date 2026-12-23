export function safeInternalPath(raw: string | null | undefined): string {
  const value = (raw || "/").trim();
  if (!value.startsWith("/") || value.startsWith("//") || value.includes("\\")) {
    return "/";
  }
  return value;
}
