"""飞书 · 妙记 API 端点（自动生成，勿手工修改）。

来源：https://open.feishu.cn/document/server-docs/api-call-guide/server-api-list
"""

from __future__ import annotations

from ._base import ApiSpec, EndpointGroup


API_INDEX: dict[str, ApiSpec] = {
    "get_minutes_v1_minutes_by_minute_token": ApiSpec(
        title='获取妙记信息',
        method="GET",
        path="/open-apis/minutes/v1/minutes/:minute_token",
        scopes=('minutes:minutes', 'minutes:minutes.basic:read', 'minutes:minutes:readonly',),
        doc_url="https://open.feishu.cn/document/server-docs/minutes-v1/minute/get.md",
    ),
    "get_minutes_v1_minutes_by_minute_token_media": ApiSpec(
        title='下载妙记音视频文件',
        method="GET",
        path="/open-apis/minutes/v1/minutes/:minute_token/media",
        scopes=('minutes:minute:download', 'minutes:minutes.media:export',),
        doc_url="https://open.feishu.cn/document/minutes-v1/minute-media/get.md",
    ),
    "get_minutes_v1_minutes_by_minute_token_statistics": ApiSpec(
        title='获取妙记统计数据',
        method="GET",
        path="/open-apis/minutes/v1/minutes/:minute_token/statistics",
        scopes=('minutes:minutes', 'minutes:minutes.statistics:read', 'minutes:minutes:readonly',),
        doc_url="https://open.feishu.cn/document/server-docs/minutes-v1/minute-statistics/get.md",
    ),
    "get_minutes_v1_minutes_by_minute_token_transcript": ApiSpec(
        title='导出妙记文字记录',
        method="GET",
        path="/open-apis/minutes/v1/minutes/:minute_token/transcript",
        scopes=('minutes:minute:download', 'minutes:minutes.transcript:export',),
        doc_url="https://open.feishu.cn/document/minutes-v1/minute-transcript/get.md",
    ),
}


class MinutesEndpoints(EndpointGroup):
    module = "妙记"
    api_index = API_INDEX

    def get_minutes_v1_minutes_by_minute_token(self, *, path_params=None, query=None, body=None):
        """获取妙记信息 · GET /open-apis/minutes/v1/minutes/:minute_token"""
        return self._call("get_minutes_v1_minutes_by_minute_token", path_params=path_params, query=query, body=body)

    def get_minutes_v1_minutes_by_minute_token_media(self, *, path_params=None, query=None, body=None):
        """下载妙记音视频文件 · GET /open-apis/minutes/v1/minutes/:minute_token/media"""
        return self._call("get_minutes_v1_minutes_by_minute_token_media", path_params=path_params, query=query, body=body)

    def get_minutes_v1_minutes_by_minute_token_statistics(self, *, path_params=None, query=None, body=None):
        """获取妙记统计数据 · GET /open-apis/minutes/v1/minutes/:minute_token/statistics"""
        return self._call("get_minutes_v1_minutes_by_minute_token_statistics", path_params=path_params, query=query, body=body)

    def get_minutes_v1_minutes_by_minute_token_transcript(self, *, path_params=None, query=None, body=None):
        """导出妙记文字记录 · GET /open-apis/minutes/v1/minutes/:minute_token/transcript"""
        return self._call("get_minutes_v1_minutes_by_minute_token_transcript", path_params=path_params, query=query, body=body)
