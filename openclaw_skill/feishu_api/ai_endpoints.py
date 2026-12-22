"""飞书 · AI 能力 API 端点（自动生成，勿手工修改）。

来源：https://open.feishu.cn/document/server-docs/api-call-guide/server-api-list
"""

from __future__ import annotations

from ._base import ApiSpec, EndpointGroup


API_INDEX: dict[str, ApiSpec] = {
    "post_document_ai_v1_bank_card_recognize": ApiSpec(
        title='识别文件中的银行卡',
        method="POST",
        path="/open-apis/document_ai/v1/bank_card/recognize",
        scopes=('document_ai:bank_card:recognize',),
        doc_url="https://open.feishu.cn/document/ai/document_ai-v1/bank_card/recognize.md",
    ),
    "post_document_ai_v1_business_card_recognize": ApiSpec(
        title='识别文件中的名片',
        method="POST",
        path="/open-apis/document_ai/v1/business_card/recognize",
        scopes=('document_ai:business_card:recognize',),
        doc_url="https://open.feishu.cn/document/server-docs/ai/document_ai-v1/business_card/recognize.md",
    ),
    "post_document_ai_v1_business_license_recognize": ApiSpec(
        title='识别文件中的营业执照',
        method="POST",
        path="/open-apis/document_ai/v1/business_license/recognize",
        scopes=('document_ai:business_license:recognize',),
        doc_url="https://open.feishu.cn/document/ai/document_ai-v1/business_license/recognize.md",
    ),
    "post_document_ai_v1_chinese_passport_recognize": ApiSpec(
        title='识别文件中的中国护照',
        method="POST",
        path="/open-apis/document_ai/v1/chinese_passport/recognize",
        scopes=('document_ai:chinese_passport:recognize',),
        doc_url="https://open.feishu.cn/document/ai/document_ai-v1/chinese_passport/recognize.md",
    ),
    "post_document_ai_v1_contract_field_extraction": ApiSpec(
        title='提取文件中的合同字段',
        method="POST",
        path="/open-apis/document_ai/v1/contract/field_extraction",
        scopes=('document_ai:contract:field_extract',),
        doc_url="https://open.feishu.cn/document/server-docs/ai/document_ai-v1/contract/field_extraction.md",
    ),
    "post_document_ai_v1_driving_license_recognize": ApiSpec(
        title='识别文件中的驾驶证',
        method="POST",
        path="/open-apis/document_ai/v1/driving_license/recognize",
        scopes=('document_ai:driving_license:recognize',),
        doc_url="https://open.feishu.cn/document/ai/document_ai-v1/driving_license/recognize.md",
    ),
    "post_document_ai_v1_food_manage_license_recognize": ApiSpec(
        title='识别文件中的食品经营许可证',
        method="POST",
        path="/open-apis/document_ai/v1/food_manage_license/recognize",
        scopes=('document_ai:food_manage_license:recognize',),
        doc_url="https://open.feishu.cn/document/ai/document_ai-v1/food_manage_license/recognize.md",
    ),
    "post_document_ai_v1_food_produce_license_recognize": ApiSpec(
        title='识别文件中的食品生产许可证',
        method="POST",
        path="/open-apis/document_ai/v1/food_produce_license/recognize",
        scopes=('document_ai:food_produce_license:recoginze',),
        doc_url="https://open.feishu.cn/document/ai/document_ai-v1/food_produce_license/recognize.md",
    ),
    "post_document_ai_v1_health_certificate_recognize": ApiSpec(
        title='识别文件中的健康证',
        method="POST",
        path="/open-apis/document_ai/v1/health_certificate/recognize",
        scopes=('document_ai:health_certificate:recognize',),
        doc_url="https://open.feishu.cn/document/ai/document_ai-v1/health_certificate/recognize.md",
    ),
    "post_document_ai_v1_hkm_mainland_travel_permit_recognize": ApiSpec(
        title='识别文件中的港澳居民来往内地通行证',
        method="POST",
        path="/open-apis/document_ai/v1/hkm_mainland_travel_permit/recognize",
        scopes=('document_ai:hkm_mainland_travel_permit:recognize',),
        doc_url="https://open.feishu.cn/document/ai/document_ai-v1/hkm_mainland_travel_permit/recognize.md",
    ),
    "post_document_ai_v1_id_card_recognize": ApiSpec(
        title='识别文件中的身份证',
        method="POST",
        path="/open-apis/document_ai/v1/id_card/recognize",
        scopes=('document_ai:id_card:recognize',),
        doc_url="https://open.feishu.cn/document/ai/document_ai-v1/id_card/recognize.md",
    ),
    "post_document_ai_v1_resume_parse": ApiSpec(
        title='识别文件中的简历信息',
        method="POST",
        path="/open-apis/document_ai/v1/resume/parse",
        scopes=('document_ai:resume:recognize',),
        doc_url="https://open.feishu.cn/document/ai/document_ai-v1/resume/parse.md",
    ),
    "post_document_ai_v1_taxi_invoice_recognize": ApiSpec(
        title='识别文件中的出租车发票',
        method="POST",
        path="/open-apis/document_ai/v1/taxi_invoice/recognize",
        scopes=('document_ai:taxi_invoice:recognize',),
        doc_url="https://open.feishu.cn/document/ai/document_ai-v1/taxi_invoice/recognize.md",
    ),
    "post_document_ai_v1_train_invoice_recognize": ApiSpec(
        title='识别文件中的火车票',
        method="POST",
        path="/open-apis/document_ai/v1/train_invoice/recognize",
        scopes=('document_ai:train_invoice:recognize',),
        doc_url="https://open.feishu.cn/document/ai/document_ai-v1/train_invoice/recognize.md",
    ),
    "post_document_ai_v1_tw_mainland_travel_permit_recognize": ApiSpec(
        title='识别文件中的台湾居民来往大陆通行证',
        method="POST",
        path="/open-apis/document_ai/v1/tw_mainland_travel_permit/recognize",
        scopes=('document_ai:tw_mainland_travel_permit:recognize',),
        doc_url="https://open.feishu.cn/document/ai/document_ai-v1/tw_mainland_travel_permit/recognize.md",
    ),
    "post_document_ai_v1_vat_invoice_recognize": ApiSpec(
        title='识别文件中的增值税发票',
        method="POST",
        path="/open-apis/document_ai/v1/vat_invoice/recognize",
        scopes=('document_ai:vat_invoice:recognize',),
        doc_url="https://open.feishu.cn/document/ai/document_ai-v1/vat_invoice/recognize.md",
    ),
    "post_document_ai_v1_vehicle_invoice_recognize": ApiSpec(
        title='识别文件中的机动车发票',
        method="POST",
        path="/open-apis/document_ai/v1/vehicle_invoice/recognize",
        scopes=('document_ai:vehicle_invoice:recognize',),
        doc_url="https://open.feishu.cn/document/ai/document_ai-v1/vehicle_invoice/recognize.md",
    ),
    "post_document_ai_v1_vehicle_license_recognize": ApiSpec(
        title='识别文件中的行驶证',
        method="POST",
        path="/open-apis/document_ai/v1/vehicle_license/recognize",
        scopes=('document_ai:vehicle_license:recognize',),
        doc_url="https://open.feishu.cn/document/ai/document_ai-v1/vehicle_license/recognize.md",
    ),
    "post_optical_char_recognition_v1_image_basic_recognize": ApiSpec(
        title='识别图片中的文字',
        method="POST",
        path="/open-apis/optical_char_recognition/v1/image/basic_recognize",
        scopes=('optical_char_recognition:image',),
        doc_url="https://open.feishu.cn/document/server-docs/ai/optical_char_recognition-v1/basic_recognize.md",
    ),
    "post_speech_to_text_v1_speech_file_recognize": ApiSpec(
        title='识别语音文件',
        method="POST",
        path="/open-apis/speech_to_text/v1/speech/file_recognize",
        scopes=('speech_to_text:speech',),
        doc_url="https://open.feishu.cn/document/server-docs/ai/speech_to_text-v1/file_recognize.md",
    ),
    "post_speech_to_text_v1_speech_stream_recognize": ApiSpec(
        title='识别流式语音',
        method="POST",
        path="/open-apis/speech_to_text/v1/speech/stream_recognize",
        scopes=('speech_to_text:speech',),
        doc_url="https://open.feishu.cn/document/server-docs/ai/speech_to_text-v1/stream_recognize.md",
    ),
    "post_translation_v1_text_detect": ApiSpec(
        title='识别文本语种',
        method="POST",
        path="/open-apis/translation/v1/text/detect",
        scopes=('translation:text',),
        doc_url="https://open.feishu.cn/document/server-docs/ai/translation-v1/detect.md",
    ),
    "post_translation_v1_text_translate": ApiSpec(
        title='翻译文本',
        method="POST",
        path="/open-apis/translation/v1/text/translate",
        scopes=('translation:text',),
        doc_url="https://open.feishu.cn/document/server-docs/ai/translation-v1/translate.md",
    ),
}


class AiEndpoints(EndpointGroup):
    module = "AI 能力"
    api_index = API_INDEX

    def post_document_ai_v1_bank_card_recognize(self, *, path_params=None, query=None, body=None):
        """识别文件中的银行卡 · POST /open-apis/document_ai/v1/bank_card/recognize"""
        return self._call("post_document_ai_v1_bank_card_recognize", path_params=path_params, query=query, body=body)

    def post_document_ai_v1_business_card_recognize(self, *, path_params=None, query=None, body=None):
        """识别文件中的名片 · POST /open-apis/document_ai/v1/business_card/recognize"""
        return self._call("post_document_ai_v1_business_card_recognize", path_params=path_params, query=query, body=body)

    def post_document_ai_v1_business_license_recognize(self, *, path_params=None, query=None, body=None):
        """识别文件中的营业执照 · POST /open-apis/document_ai/v1/business_license/recognize"""
        return self._call("post_document_ai_v1_business_license_recognize", path_params=path_params, query=query, body=body)

    def post_document_ai_v1_chinese_passport_recognize(self, *, path_params=None, query=None, body=None):
        """识别文件中的中国护照 · POST /open-apis/document_ai/v1/chinese_passport/recognize"""
        return self._call("post_document_ai_v1_chinese_passport_recognize", path_params=path_params, query=query, body=body)

    def post_document_ai_v1_contract_field_extraction(self, *, path_params=None, query=None, body=None):
        """提取文件中的合同字段 · POST /open-apis/document_ai/v1/contract/field_extraction"""
        return self._call("post_document_ai_v1_contract_field_extraction", path_params=path_params, query=query, body=body)

    def post_document_ai_v1_driving_license_recognize(self, *, path_params=None, query=None, body=None):
        """识别文件中的驾驶证 · POST /open-apis/document_ai/v1/driving_license/recognize"""
        return self._call("post_document_ai_v1_driving_license_recognize", path_params=path_params, query=query, body=body)

    def post_document_ai_v1_food_manage_license_recognize(self, *, path_params=None, query=None, body=None):
        """识别文件中的食品经营许可证 · POST /open-apis/document_ai/v1/food_manage_license/recognize"""
        return self._call("post_document_ai_v1_food_manage_license_recognize", path_params=path_params, query=query, body=body)

    def post_document_ai_v1_food_produce_license_recognize(self, *, path_params=None, query=None, body=None):
        """识别文件中的食品生产许可证 · POST /open-apis/document_ai/v1/food_produce_license/recognize"""
        return self._call("post_document_ai_v1_food_produce_license_recognize", path_params=path_params, query=query, body=body)

    def post_document_ai_v1_health_certificate_recognize(self, *, path_params=None, query=None, body=None):
        """识别文件中的健康证 · POST /open-apis/document_ai/v1/health_certificate/recognize"""
        return self._call("post_document_ai_v1_health_certificate_recognize", path_params=path_params, query=query, body=body)

    def post_document_ai_v1_hkm_mainland_travel_permit_recognize(self, *, path_params=None, query=None, body=None):
        """识别文件中的港澳居民来往内地通行证 · POST /open-apis/document_ai/v1/hkm_mainland_travel_permit/recognize"""
        return self._call("post_document_ai_v1_hkm_mainland_travel_permit_recognize", path_params=path_params, query=query, body=body)

    def post_document_ai_v1_id_card_recognize(self, *, path_params=None, query=None, body=None):
        """识别文件中的身份证 · POST /open-apis/document_ai/v1/id_card/recognize"""
        return self._call("post_document_ai_v1_id_card_recognize", path_params=path_params, query=query, body=body)

    def post_document_ai_v1_resume_parse(self, *, path_params=None, query=None, body=None):
        """识别文件中的简历信息 · POST /open-apis/document_ai/v1/resume/parse"""
        return self._call("post_document_ai_v1_resume_parse", path_params=path_params, query=query, body=body)

    def post_document_ai_v1_taxi_invoice_recognize(self, *, path_params=None, query=None, body=None):
        """识别文件中的出租车发票 · POST /open-apis/document_ai/v1/taxi_invoice/recognize"""
        return self._call("post_document_ai_v1_taxi_invoice_recognize", path_params=path_params, query=query, body=body)

    def post_document_ai_v1_train_invoice_recognize(self, *, path_params=None, query=None, body=None):
        """识别文件中的火车票 · POST /open-apis/document_ai/v1/train_invoice/recognize"""
        return self._call("post_document_ai_v1_train_invoice_recognize", path_params=path_params, query=query, body=body)

    def post_document_ai_v1_tw_mainland_travel_permit_recognize(self, *, path_params=None, query=None, body=None):
        """识别文件中的台湾居民来往大陆通行证 · POST /open-apis/document_ai/v1/tw_mainland_travel_permit/recognize"""
        return self._call("post_document_ai_v1_tw_mainland_travel_permit_recognize", path_params=path_params, query=query, body=body)

    def post_document_ai_v1_vat_invoice_recognize(self, *, path_params=None, query=None, body=None):
        """识别文件中的增值税发票 · POST /open-apis/document_ai/v1/vat_invoice/recognize"""
        return self._call("post_document_ai_v1_vat_invoice_recognize", path_params=path_params, query=query, body=body)

    def post_document_ai_v1_vehicle_invoice_recognize(self, *, path_params=None, query=None, body=None):
        """识别文件中的机动车发票 · POST /open-apis/document_ai/v1/vehicle_invoice/recognize"""
        return self._call("post_document_ai_v1_vehicle_invoice_recognize", path_params=path_params, query=query, body=body)

    def post_document_ai_v1_vehicle_license_recognize(self, *, path_params=None, query=None, body=None):
        """识别文件中的行驶证 · POST /open-apis/document_ai/v1/vehicle_license/recognize"""
        return self._call("post_document_ai_v1_vehicle_license_recognize", path_params=path_params, query=query, body=body)

    def post_optical_char_recognition_v1_image_basic_recognize(self, *, path_params=None, query=None, body=None):
        """识别图片中的文字 · POST /open-apis/optical_char_recognition/v1/image/basic_recognize"""
        return self._call("post_optical_char_recognition_v1_image_basic_recognize", path_params=path_params, query=query, body=body)

    def post_speech_to_text_v1_speech_file_recognize(self, *, path_params=None, query=None, body=None):
        """识别语音文件 · POST /open-apis/speech_to_text/v1/speech/file_recognize"""
        return self._call("post_speech_to_text_v1_speech_file_recognize", path_params=path_params, query=query, body=body)

    def post_speech_to_text_v1_speech_stream_recognize(self, *, path_params=None, query=None, body=None):
        """识别流式语音 · POST /open-apis/speech_to_text/v1/speech/stream_recognize"""
        return self._call("post_speech_to_text_v1_speech_stream_recognize", path_params=path_params, query=query, body=body)

    def post_translation_v1_text_detect(self, *, path_params=None, query=None, body=None):
        """识别文本语种 · POST /open-apis/translation/v1/text/detect"""
        return self._call("post_translation_v1_text_detect", path_params=path_params, query=query, body=body)

    def post_translation_v1_text_translate(self, *, path_params=None, query=None, body=None):
        """翻译文本 · POST /open-apis/translation/v1/text/translate"""
        return self._call("post_translation_v1_text_translate", path_params=path_params, query=query, body=body)
