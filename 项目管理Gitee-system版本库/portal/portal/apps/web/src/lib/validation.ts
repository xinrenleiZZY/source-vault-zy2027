/** 与 portal-api/app/validation.py 保持一致的账号密码规则。 */

export const USERNAME_PATTERN = /^[A-Za-z0-9_@·-]+$/;
export const USERNAME_RULE =
  "2～50 位，仅允许英文字母大小写、数字、_、-、@、·";
export const PASSWORD_RULE = "8～24 位";

export function characterLength(value: string): number {
  return Array.from(value).length;
}

export function validateUsername(value: string): string | null {
  const username = value.trim();
  const length = characterLength(username);
  if (length < 2 || length > 50) return "用户名长度需为 2～50 位";
  if (!USERNAME_PATTERN.test(username)) {
    return "用户名仅允许英文字母大小写、数字、_、-、@、·";
  }
  return null;
}

export function validatePassword(value: string): string | null {
  const length = characterLength(value);
  if (length < 8 || length > 24) return PASSWORD_RULE;
  return null;
}
