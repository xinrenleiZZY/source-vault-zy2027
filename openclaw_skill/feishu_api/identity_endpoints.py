"""飞书 · 实名认证 API 端点（自动生成，勿手工修改）。

来源：https://open.feishu.cn/document/server-docs/api-call-guide/server-api-list
"""

from __future__ import annotations

from ._base import ApiSpec, EndpointGroup


API_INDEX: dict[str, ApiSpec] = {
    "post_face_verify_v1_crop_face_image": ApiSpec(
        title='裁剪人脸图片',
        method="POST",
        path="/open-apis/face_verify/v1/crop_face_image",
        scopes=(),
        doc_url="https://open.feishu.cn/document/server-docs/human_authentication-v1/facial-image-cropping.md",
    ),
    "get_face_verify_v1_query_auth_result": ApiSpec(
        title='查询人脸认证结果',
        method="GET",
        path="/open-apis/face_verify/v1/query_auth_result",
        scopes=(),
        doc_url="https://open.feishu.cn/document/server-docs/human_authentication-v1/query-recognition-result.md",
    ),
    "post_face_verify_v1_upload_face_image": ApiSpec(
        title='上传人脸基准图片',
        method="POST",
        path="/open-apis/face_verify/v1/upload_face_image",
        scopes=(),
        doc_url="https://open.feishu.cn/document/server-docs/human_authentication-v1/upload-facial-reference-image.md",
    ),
    "post_human_authentication_v1_identities": ApiSpec(
        title='录入身份信息',
        method="POST",
        path="/open-apis/human_authentication/v1/identities",
        scopes=('human_authentication:identity',),
        doc_url="https://open.feishu.cn/document/server-docs/human_authentication-v1/create.md",
    ),
}


class IdentityEndpoints(EndpointGroup):
    module = "实名认证"
    api_index = API_INDEX

    def post_face_verify_v1_crop_face_image(self, *, path_params=None, query=None, body=None):
        """裁剪人脸图片 · POST /open-apis/face_verify/v1/crop_face_image"""
        return self._call("post_face_verify_v1_crop_face_image", path_params=path_params, query=query, body=body)

    def get_face_verify_v1_query_auth_result(self, *, path_params=None, query=None, body=None):
        """查询人脸认证结果 · GET /open-apis/face_verify/v1/query_auth_result"""
        return self._call("get_face_verify_v1_query_auth_result", path_params=path_params, query=query, body=body)

    def post_face_verify_v1_upload_face_image(self, *, path_params=None, query=None, body=None):
        """上传人脸基准图片 · POST /open-apis/face_verify/v1/upload_face_image"""
        return self._call("post_face_verify_v1_upload_face_image", path_params=path_params, query=query, body=body)

    def post_human_authentication_v1_identities(self, *, path_params=None, query=None, body=None):
        """录入身份信息 · POST /open-apis/human_authentication/v1/identities"""
        return self._call("post_human_authentication_v1_identities", path_params=path_params, query=query, body=body)
