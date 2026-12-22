"""领星 ERP API 客户端 - 复用自 领星申报流程/lingxing_client.py

提供领星开放 API 的认证和请求封装。
"""

import hashlib
import json
import time
import base64
import os
import sys
from typing import Dict, Optional

import requests
from requests.adapters import HTTPAdapter

from config.settings import LINGXING


class LingXingClient:
    """领星 API 客户端（OpenAPI 模式）"""

    def __init__(self, app_id: str = "", app_secret: str = ""):
        self.app_id = app_id or LINGXING["app_id"]
        self.app_secret = app_secret or LINGXING["app_secret"]
        self.base_url = LINGXING["openapi_url"]
        self.access_token = ""
        self.token_expires = 0

        # 会话管理
        self._session = requests.Session()
        adapter = HTTPAdapter(pool_connections=10, pool_maxsize=10)
        self._session.mount("http://", adapter)
        self._session.mount("https://", adapter)

    def get_token(self) -> Optional[str]:
        """获取 access_token"""
        if self.access_token and time.time() < self.token_expires - 300:
            return self.access_token

        url = f"{self.base_url}/api/auth-server/oauth/access-token"
        try:
            resp = self._session.post(url, data={
                "appId": self.app_id,
                "appSecret": self.app_secret,
            }, timeout=15)
            resp.raise_for_status()
            result = resp.json()
            if str(result.get("code")) == "200":
                self.access_token = result["data"]["access_token"]
                self.token_expires = time.time() + int(result["data"]["expires_in"])
                return self.access_token
            print(f"[LingXing] 获取token失败: {result.get('msg')}")
        except Exception as e:
            print(f"[LingXing] 请求token异常: {e}")
        return None

    def _make_sign(self, params: dict) -> str:
        """生成接口签名"""
        flat = {}
        for k, v in params.items():
            if isinstance(v, (list, dict)):
                flat[k] = json.dumps(v, separators=(",", ":"), ensure_ascii=False)
            else:
                flat[k] = v

        sorted_items = sorted((k, v) for k, v in flat.items() if v != "" and v is not None)
        query = "&".join(f"{k}={v}" for k, v in sorted_items)
        md5_val = hashlib.md5(query.encode()).hexdigest().upper()

        key = self.app_id.encode().ljust(16, b"\0")

        try:
            from Crypto.Cipher import AES
            from Crypto.Util.Padding import pad
        except ImportError:
            try:
                from Cryptodome.Cipher import AES
                from Cryptodome.Util.Padding import pad
            except ImportError:
                raise ImportError("需要安装 pycryptodome: pip install pycryptodome")

        cipher = AES.new(key, AES.MODE_ECB)
        encrypted = cipher.encrypt(pad(md5_val.encode(), 16))
        return base64.b64encode(encrypted).decode()

    def post(self, api_path: str, payload: dict = None, retries: int = 3) -> Dict:
        """发送 POST 请求"""
        if not self.access_token:
            self.get_token()

        if payload is None:
            payload = {}

        for attempt in range(retries):
            try:
                timestamp = str(int(time.time()))
                sign_params = {
                    **payload,
                    "access_token": self.access_token,
                    "app_key": self.app_id,
                    "timestamp": timestamp,
                }
                sign = self._make_sign(sign_params)
                params = {
                    "access_token": self.access_token,
                    "app_key": self.app_id,
                    "timestamp": timestamp,
                    "sign": sign,
                }

                url = f"{self.base_url}{api_path}"
                resp = self._session.post(url, params=params, json=payload, timeout=30)
                resp.raise_for_status()
                result = resp.json()

                # token 过期重试
                if str(result.get("code")) == "2001003" and attempt < retries - 1:
                    print("[LingXing] token 过期，刷新后重试")
                    self.get_token()
                    time.sleep(1)
                    continue

                return result

            except Exception as e:
                print(f"[LingXing] 请求异常: {e}")
                if attempt < retries - 1:
                    time.sleep(2**attempt * 2)
                else:
                    raise

        return {"code": -1, "msg": "请求失败"}
