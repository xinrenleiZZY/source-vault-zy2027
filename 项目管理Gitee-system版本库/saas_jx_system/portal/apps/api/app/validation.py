"""账号与密码规则常量及共用校验函数。"""
from __future__ import annotations

import re


USERNAME_MIN_LENGTH = 2
USERNAME_MAX_LENGTH = 50
PASSWORD_MIN_LENGTH = 8
PASSWORD_MAX_LENGTH = 24

# 仅允许英文字母大小写、数字、下划线、@、连字符和中点。
USERNAME_PATTERN = r"^[A-Za-z0-9_@·-]+$"
USERNAME_RE = re.compile(USERNAME_PATTERN)

USERNAME_RULE = (
    "用户名需为 2～50 位，仅允许英文字母大小写、数字、"
    "下划线（_）以及特殊字符 -、@、·"
)
PASSWORD_RULE = "密码需为 8～24 位"


def normalize_username(value: str) -> str:
    """去除首尾空白，字符限制仍由调用方统一校验。"""
    return value.strip()


def username_error(value: str) -> str | None:
    username = normalize_username(value)
    if not USERNAME_MIN_LENGTH <= len(username) <= USERNAME_MAX_LENGTH:
        return "用户名长度需为 2～50 位"
    if not USERNAME_RE.fullmatch(username):
        return "用户名仅允许英文字母大小写、数字、_、-、@、·"
    return None


def password_error(value: str) -> str | None:
    if not PASSWORD_MIN_LENGTH <= len(value) <= PASSWORD_MAX_LENGTH:
        return PASSWORD_RULE
    return None
