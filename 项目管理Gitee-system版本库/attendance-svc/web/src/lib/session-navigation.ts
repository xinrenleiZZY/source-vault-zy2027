export function attendancePathWithReauth(
  pathname = window.location.pathname,
  search = window.location.search,
) {
  const target = new URL(`${pathname}${search}`, window.location.origin);
  target.searchParams.set("_reauth", "1");
  return `${target.pathname}${target.search}`;
}

export function redirectToPortalLogin({
  reauth = false,
  replace = true,
}: {
  reauth?: boolean;
  replace?: boolean;
}) {
  const path = reauth
    ? attendancePathWithReauth()
    : `${window.location.pathname}${window.location.search}`;
  const target = `/api/auth/sso-redirect?path=${encodeURIComponent(path)}`;
  if (replace) {
    window.location.replace(target);
  } else {
    window.location.assign(target);
  }
}
