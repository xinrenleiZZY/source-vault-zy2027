"""飞书 · 招聘 API 端点（自动生成，勿手工修改）。

来源：https://open.feishu.cn/document/server-docs/api-call-guide/server-api-list
"""

from __future__ import annotations

from ._base import ApiSpec, EndpointGroup


API_INDEX: dict[str, ApiSpec] = {
    "post_hire_v1_advertisements_by_advertisement_id_publish": ApiSpec(
        title='发布职位广告',
        method="POST",
        path="/open-apis/hire/v1/advertisements/:advertisement_id/publish",
        scopes=('hire:advertisement',),
        doc_url="https://open.feishu.cn/document/server-docs/hire-v1/recruitment-related-configuration/job/publish.md",
    ),
    "get_hire_v1_agencies_by_agency_id": ApiSpec(
        title='获取猎头供应商信息',
        method="GET",
        path="/open-apis/hire/v1/agencies/:agency_id",
        scopes=('hire:agency', 'hire:agency:readonly',),
        doc_url="https://open.feishu.cn/document/server-docs/hire-v1/get-candidates/agency/get.md",
    ),
    "post_hire_v1_agencies_batch_query": ApiSpec(
        title='搜索猎头供应商列表',
        method="POST",
        path="/open-apis/hire/v1/agencies/batch_query",
        scopes=('hire:agency', 'hire:agency:readonly',),
        doc_url="https://open.feishu.cn/document/hire-v1/get-candidates/agency/batch_query.md",
    ),
    "post_hire_v1_agencies_get_agency_account": ApiSpec(
        title='查询猎头供应商下猎头列表',
        method="POST",
        path="/open-apis/hire/v1/agencies/get_agency_account",
        scopes=('hire:agency_account', 'hire:agency_account:readonly',),
        doc_url="https://open.feishu.cn/document/hire-v1/get-candidates/agency/get_agency_account.md",
    ),
    "post_hire_v1_agencies_operate_agency_account": ApiSpec(
        title='禁用/取消禁用猎头',
        method="POST",
        path="/open-apis/hire/v1/agencies/operate_agency_account",
        scopes=('hire:agency_account',),
        doc_url="https://open.feishu.cn/document/hire-v1/get-candidates/agency/operate_agency_account.md",
    ),
    "post_hire_v1_agencies_protect": ApiSpec(
        title='设置猎头保护期',
        method="POST",
        path="/open-apis/hire/v1/agencies/protect",
        scopes=('hire:agency',),
        doc_url="https://open.feishu.cn/document/server-docs/hire-v1/get-candidates/agency/protect.md",
    ),
    "post_hire_v1_agencies_protection_period_search": ApiSpec(
        title='查询猎头保护期信息',
        method="POST",
        path="/open-apis/hire/v1/agencies/protection_period/search",
        scopes=('hire:agency', 'hire:agency:readonly',),
        doc_url="https://open.feishu.cn/document/hire-v1/get-candidates/agency/protect_search.md",
    ),
    "get_hire_v1_agencies_query": ApiSpec(
        title='查询猎头供应商信息',
        method="GET",
        path="/open-apis/hire/v1/agencies/query",
        scopes=('hire:agency', 'hire:agency:readonly',),
        doc_url="https://open.feishu.cn/document/server-docs/hire-v1/get-candidates/agency/query.md",
    ),
    "get_hire_v1_applications": ApiSpec(
        title='获取投递列表',
        method="GET",
        path="/open-apis/hire/v1/applications",
        scopes=('hire:application', 'hire:application:readonly',),
        doc_url="https://open.feishu.cn/document/server-docs/hire-v1/candidate-management/delivery-process-management/application/list.md",
    ),
    "post_hire_v1_applications": ApiSpec(
        title='创建投递',
        method="POST",
        path="/open-apis/hire/v1/applications",
        scopes=('hire:application',),
        doc_url="https://open.feishu.cn/document/server-docs/hire-v1/candidate-management/delivery-process-management/application/create.md",
    ),
    "get_hire_v1_applications_by_application_id": ApiSpec(
        title='获取投递信息',
        method="GET",
        path="/open-apis/hire/v1/applications/:application_id",
        scopes=('hire:application', 'hire:application:readonly',),
        doc_url="https://open.feishu.cn/document/server-docs/hire-v1/candidate-management/delivery-process-management/application/get.md",
    ),
    "post_hire_v1_applications_by_application_id_cancel_onboard": ApiSpec(
        title='取消候选人入职',
        method="POST",
        path="/open-apis/hire/v1/applications/:application_id/cancel_onboard",
        scopes=('hire:application',),
        doc_url="https://open.feishu.cn/document/server-docs/hire-v1/candidate-management/delivery-process-management/onboard/cancel_onboard.md",
    ),
    "get_hire_v1_applications_by_application_id_get_detail": ApiSpec(
        title='获取投递详情',
        method="GET",
        path="/open-apis/hire/v1/applications/:application_id/get_detail",
        scopes=('hire:application', 'hire:application:readonly', 'hire:people_cli',),
        doc_url="https://open.feishu.cn/document/hire-v1/candidate-management/delivery-process-management/application/get_detail.md",
    ),
    "get_hire_v1_applications_by_application_id_offer": ApiSpec(
        title='获取 Offer 信息',
        method="GET",
        path="/open-apis/hire/v1/applications/:application_id/offer",
        scopes=('hire:application', 'hire:application:readonly',),
        doc_url="https://open.feishu.cn/document/server-docs/hire-v1/candidate-management/delivery-process-management/offer/offer.md",
    ),
    "post_hire_v1_applications_by_application_id_recover": ApiSpec(
        title='恢复投递',
        method="POST",
        path="/open-apis/hire/v1/applications/:application_id/recover",
        scopes=('hire:application',),
        doc_url="https://open.feishu.cn/document/hire-v1/candidate-management/delivery-process-management/application/recover.md",
    ),
    "post_hire_v1_applications_by_application_id_terminate": ApiSpec(
        title='终止投递',
        method="POST",
        path="/open-apis/hire/v1/applications/:application_id/terminate",
        scopes=('hire:application',),
        doc_url="https://open.feishu.cn/document/server-docs/hire-v1/candidate-management/delivery-process-management/application/terminate.md",
    ),
    "post_hire_v1_applications_by_application_id_transfer_onboard": ApiSpec(
        title='操作候选人入职',
        method="POST",
        path="/open-apis/hire/v1/applications/:application_id/transfer_onboard",
        scopes=('hire:application',),
        doc_url="https://open.feishu.cn/document/server-docs/hire-v1/candidate-management/delivery-process-management/onboard/transfer_onboard.md",
    ),
    "post_hire_v1_applications_by_application_id_transfer_stage": ApiSpec(
        title='转移投递阶段',
        method="POST",
        path="/open-apis/hire/v1/applications/:application_id/transfer_stage",
        scopes=('hire:application',),
        doc_url="https://open.feishu.cn/document/server-docs/hire-v1/candidate-management/delivery-process-management/application/transfer_stage.md",
    ),
    "post_hire_v1_applications_diversity_inclusions_search": ApiSpec(
        title='获取申请表附加信息',
        method="POST",
        path="/open-apis/hire/v1/applications/diversity_inclusions/search",
        scopes=('hire:talent', 'hire:talent:readonly',),
        doc_url="https://open.feishu.cn/document/server-docs/hire-v1/candidate-management/delivery-process-management/application/search.md",
    ),
    "post_hire_v1_attachments": ApiSpec(
        title='创建附件',
        method="POST",
        path="/open-apis/hire/v1/attachments",
        scopes=('hire:attachment',),
        doc_url="https://open.feishu.cn/document/server-docs/hire-v1/attachment/create_attachment.md",
    ),
    "get_hire_v1_attachments_by_attachment_id": ApiSpec(
        title='获取附件信息',
        method="GET",
        path="/open-apis/hire/v1/attachments/:attachment_id",
        scopes=('hire:attachment', 'hire:attachment:readonly',),
        doc_url="https://open.feishu.cn/document/server-docs/hire-v1/attachment/get.md",
    ),
    "get_hire_v1_attachments_by_attachment_id_preview": ApiSpec(
        title='获取附件 PDF 格式下载链接',
        method="GET",
        path="/open-apis/hire/v1/attachments/:attachment_id/preview",
        scopes=('hire:attachment',),
        doc_url="https://open.feishu.cn/document/server-docs/hire-v1/attachment/preview.md",
    ),
    "get_hire_v1_background_check_orders": ApiSpec(
        title='获取背调信息列表',
        method="GET",
        path="/open-apis/hire/v1/background_check_orders",
        scopes=('hire:background_check_order', 'hire:background_check_order:readonly',),
        doc_url="https://open.feishu.cn/document/server-docs/hire-v1/candidate-management/delivery-process-management/background_check_order/list.md",
    ),
    "post_hire_v1_background_check_orders_batch_query": ApiSpec(
        title='查询背调信息列表',
        method="POST",
        path="/open-apis/hire/v1/background_check_orders/batch_query",
        scopes=('hire:background_check_order', 'hire:background_check_order:readonly',),
        doc_url="https://open.feishu.cn/document/hire-v1/candidate-management/delivery-process-management/background_check_order/batch_query.md",
    ),
    "post_hire_v1_eco_account_custom_fields": ApiSpec(
        title='创建账号自定义字段',
        method="POST",
        path="/open-apis/hire/v1/eco_account_custom_fields",
        scopes=('hire:background_check_order', 'hire:exam',),
        doc_url="https://open.feishu.cn/document/server-docs/hire-v1/ecological-docking/eco_account_custom_field/create.md",
    ),
    "post_hire_v1_eco_account_custom_fields_batch_delete": ApiSpec(
        title='删除账号自定义字段',
        method="POST",
        path="/open-apis/hire/v1/eco_account_custom_fields/batch_delete",
        scopes=('hire:background_check_order', 'hire:exam',),
        doc_url="https://open.feishu.cn/document/server-docs/hire-v1/ecological-docking/eco_account_custom_field/batch_delete.md",
    ),
    "patch_hire_v1_eco_account_custom_fields_batch_update": ApiSpec(
        title='更新账号自定义字段',
        method="PATCH",
        path="/open-apis/hire/v1/eco_account_custom_fields/batch_update",
        scopes=('hire:background_check_order', 'hire:exam',),
        doc_url="https://open.feishu.cn/document/server-docs/hire-v1/ecological-docking/eco_account_custom_field/batch_update.md",
    ),
    "post_hire_v1_eco_background_check_custom_fields": ApiSpec(
        title='创建背调自定义字段',
        method="POST",
        path="/open-apis/hire/v1/eco_background_check_custom_fields",
        scopes=('hire:background_check_order',),
        doc_url="https://open.feishu.cn/document/server-docs/hire-v1/ecological-docking/eco_background_check_custom_field/create.md",
    ),
    "post_hire_v1_eco_background_check_custom_fields_batch_delete": ApiSpec(
        title='删除背调自定义字段',
        method="POST",
        path="/open-apis/hire/v1/eco_background_check_custom_fields/batch_delete",
        scopes=('hire:background_check_order',),
        doc_url="https://open.feishu.cn/document/server-docs/hire-v1/ecological-docking/eco_background_check_custom_field/batch_delete.md",
    ),
    "patch_hire_v1_eco_background_check_custom_fields_batch_update": ApiSpec(
        title='更新背调自定义字段',
        method="PATCH",
        path="/open-apis/hire/v1/eco_background_check_custom_fields/batch_update",
        scopes=('hire:background_check_order',),
        doc_url="https://open.feishu.cn/document/server-docs/hire-v1/ecological-docking/eco_background_check_custom_field/batch_update.md",
    ),
    "post_hire_v1_eco_background_check_packages": ApiSpec(
        title='创建背调套餐和附加调查项',
        method="POST",
        path="/open-apis/hire/v1/eco_background_check_packages",
        scopes=('hire:background_check_order',),
        doc_url="https://open.feishu.cn/document/server-docs/hire-v1/ecological-docking/eco_background_check_package/create.md",
    ),
    "post_hire_v1_eco_background_check_packages_batch_delete": ApiSpec(
        title='删除背调套餐和附加调查项',
        method="POST",
        path="/open-apis/hire/v1/eco_background_check_packages/batch_delete",
        scopes=('hire:background_check_order',),
        doc_url="https://open.feishu.cn/document/server-docs/hire-v1/ecological-docking/eco_background_check_package/batch_delete.md",
    ),
    "patch_hire_v1_eco_background_check_packages_batch_update": ApiSpec(
        title='更新背调套餐和附加调查项',
        method="PATCH",
        path="/open-apis/hire/v1/eco_background_check_packages/batch_update",
        scopes=('hire:background_check_order',),
        doc_url="https://open.feishu.cn/document/server-docs/hire-v1/ecological-docking/eco_background_check_package/batch_update.md",
    ),
    "post_hire_v1_eco_background_checks_cancel": ApiSpec(
        title='终止背调订单',
        method="POST",
        path="/open-apis/hire/v1/eco_background_checks/cancel",
        scopes=('hire:background_check_order',),
        doc_url="https://open.feishu.cn/document/server-docs/hire-v1/ecological-docking/eco_background_check/cancel.md",
    ),
    "post_hire_v1_eco_background_checks_update_progress": ApiSpec(
        title='更新背调订单进度',
        method="POST",
        path="/open-apis/hire/v1/eco_background_checks/update_progress",
        scopes=('hire:background_check_order',),
        doc_url="https://open.feishu.cn/document/server-docs/hire-v1/ecological-docking/eco_background_check/update_progress.md",
    ),
    "post_hire_v1_eco_background_checks_update_result": ApiSpec(
        title='回传背调订单的最终结果',
        method="POST",
        path="/open-apis/hire/v1/eco_background_checks/update_result",
        scopes=('hire:background_check_order',),
        doc_url="https://open.feishu.cn/document/server-docs/hire-v1/ecological-docking/eco_background_check/update_result.md",
    ),
    "post_hire_v1_eco_exam_papers": ApiSpec(
        title='创建试卷列表',
        method="POST",
        path="/open-apis/hire/v1/eco_exam_papers",
        scopes=('hire:exam',),
        doc_url="https://open.feishu.cn/document/server-docs/hire-v1/ecological-docking/eco_exam_paper/create.md",
    ),
    "post_hire_v1_eco_exam_papers_batch_delete": ApiSpec(
        title='删除试卷列表',
        method="POST",
        path="/open-apis/hire/v1/eco_exam_papers/batch_delete",
        scopes=('hire:exam',),
        doc_url="https://open.feishu.cn/document/server-docs/hire-v1/ecological-docking/eco_exam_paper/batch_delete.md",
    ),
    "patch_hire_v1_eco_exam_papers_batch_update": ApiSpec(
        title='更新试卷列表',
        method="PATCH",
        path="/open-apis/hire/v1/eco_exam_papers/batch_update",
        scopes=('hire:exam',),
        doc_url="https://open.feishu.cn/document/server-docs/hire-v1/ecological-docking/eco_exam_paper/batch_update.md",
    ),
    "post_hire_v1_eco_exams_by_exam_id_login_info": ApiSpec(
        title='回传笔试安排结果',
        method="POST",
        path="/open-apis/hire/v1/eco_exams/:exam_id/login_info",
        scopes=('hire:exam', 'hire:exam:readonly',),
        doc_url="https://open.feishu.cn/document/server-docs/hire-v1/ecological-docking/eco_exam/login_info.md",
    ),
    "post_hire_v1_eco_exams_by_exam_id_update_result": ApiSpec(
        title='回传笔试结果',
        method="POST",
        path="/open-apis/hire/v1/eco_exams/:exam_id/update_result",
        scopes=('hire:exam', 'hire:exam:readonly',),
        doc_url="https://open.feishu.cn/document/server-docs/hire-v1/ecological-docking/eco_exam/update_result.md",
    ),
    "patch_hire_v1_ehr_import_tasks_by_ehr_import_task_id": ApiSpec(
        title='更新 e',
        method="PATCH",
        path="/open-apis/hire/v1/ehr_import_tasks/:ehr_import_task_id",
        scopes=('hire:ehr_import',),
        doc_url="https://open.feishu.cn/document/server-docs/hire-v1/candidate-management/delivery-process-management/onboard/patch-2.md",
    ),
    "get_hire_v1_employees_by_employee_id": ApiSpec(
        title='通过员工 ID 获取入职信息',
        method="GET",
        path="/open-apis/hire/v1/employees/:employee_id",
        scopes=('hire:employee', 'hire:employee:readonly',),
        doc_url="https://open.feishu.cn/document/server-docs/hire-v1/candidate-management/delivery-process-management/onboard/get.md",
    ),
    "patch_hire_v1_employees_by_employee_id": ApiSpec(
        title='更新员工状态',
        method="PATCH",
        path="/open-apis/hire/v1/employees/:employee_id",
        scopes=('hire:employee',),
        doc_url="https://open.feishu.cn/document/server-docs/hire-v1/candidate-management/delivery-process-management/onboard/patch.md",
    ),
    "get_hire_v1_employees_get_by_application": ApiSpec(
        title='通过投递 ID 获取入职信息',
        method="GET",
        path="/open-apis/hire/v1/employees/get_by_application",
        scopes=('hire:employee', 'hire:employee:readonly',),
        doc_url="https://open.feishu.cn/document/server-docs/hire-v1/candidate-management/delivery-process-management/onboard/get_by_application.md",
    ),
    "get_hire_v1_evaluation_tasks": ApiSpec(
        title='获取简历评估任务列表',
        method="GET",
        path="/open-apis/hire/v1/evaluation_tasks",
        scopes=('hire:evaluation:readonly',),
        doc_url="https://open.feishu.cn/document/server-docs/hire-v1/candidate-management/recruitment-process-follow-up/list-3.md",
    ),
    "get_hire_v1_evaluations": ApiSpec(
        title='获取简历评估信息列表',
        method="GET",
        path="/open-apis/hire/v1/evaluations",
        scopes=('hire:evaluation:readonly',),
        doc_url="https://open.feishu.cn/document/server-docs/hire-v1/candidate-management/delivery-process-management/evaluation/list.md",
    ),
    "get_hire_v1_exam_marking_tasks": ApiSpec(
        title='获取笔试阅卷任务列表',
        method="GET",
        path="/open-apis/hire/v1/exam_marking_tasks",
        scopes=('hire:exam:readonly',),
        doc_url="https://open.feishu.cn/document/server-docs/hire-v1/candidate-management/recruitment-process-follow-up/list-2.md",
    ),
    "post_hire_v1_exams": ApiSpec(
        title='添加笔试结果',
        method="POST",
        path="/open-apis/hire/v1/exams",
        scopes=('hire:exam',),
        doc_url="https://open.feishu.cn/document/server-docs/hire-v1/candidate-management/delivery-process-management/exam/create.md",
    ),
    "get_hire_v1_external_applications": ApiSpec(
        title='查询外部投递列表',
        method="GET",
        path="/open-apis/hire/v1/external_applications",
        scopes=('hire:external_application',),
        doc_url="https://open.feishu.cn/document/server-docs/hire-v1/get-candidates/import-external-system-information/list.md",
    ),
    "post_hire_v1_external_applications": ApiSpec(
        title='创建外部投递',
        method="POST",
        path="/open-apis/hire/v1/external_applications",
        scopes=('hire:external_application',),
        doc_url="https://open.feishu.cn/document/server-docs/hire-v1/get-candidates/import-external-system-information/create.md",
    ),
    "delete_hire_v1_external_applications_by_external_application_id": ApiSpec(
        title='删除外部投递',
        method="DELETE",
        path="/open-apis/hire/v1/external_applications/:external_application_id",
        scopes=('hire:external_application',),
        doc_url="https://open.feishu.cn/document/server-docs/hire-v1/get-candidates/import-external-system-information/delete.md",
    ),
    "put_hire_v1_external_applications_by_external_application_id": ApiSpec(
        title='更新外部投递',
        method="PUT",
        path="/open-apis/hire/v1/external_applications/:external_application_id",
        scopes=('hire:external_application',),
        doc_url="https://open.feishu.cn/document/server-docs/hire-v1/get-candidates/import-external-system-information/update-2.md",
    ),
    "post_hire_v1_external_background_checks": ApiSpec(
        title='创建外部背调',
        method="POST",
        path="/open-apis/hire/v1/external_background_checks",
        scopes=('hire:external_application',),
        doc_url="https://open.feishu.cn/document/server-docs/hire-v1/get-candidates/import-external-system-information/create-2.md",
    ),
    "delete_hire_v1_external_background_checks_by_external_background_check_id": ApiSpec(
        title='删除外部背调',
        method="DELETE",
        path="/open-apis/hire/v1/external_background_checks/:external_background_check_id",
        scopes=('hire:external_application',),
        doc_url="https://open.feishu.cn/document/hire-v1/get-candidates/import-external-system-information/import-external-background-info/delete.md",
    ),
    "put_hire_v1_external_background_checks_by_external_background_check_id": ApiSpec(
        title='更新外部背调',
        method="PUT",
        path="/open-apis/hire/v1/external_background_checks/:external_background_check_id",
        scopes=('hire:external_application',),
        doc_url="https://open.feishu.cn/document/hire-v1/get-candidates/import-external-system-information/import-external-background-info/update.md",
    ),
    "post_hire_v1_external_background_checks_batch_query": ApiSpec(
        title='查询外部背调列表',
        method="POST",
        path="/open-apis/hire/v1/external_background_checks/batch_query",
        scopes=('hire:external_application', 'hire:external_application:readonly',),
        doc_url="https://open.feishu.cn/document/hire-v1/get-candidates/import-external-system-information/import-external-background-info/batch_query.md",
    ),
    "post_hire_v1_external_interview_assessments": ApiSpec(
        title='创建外部面评',
        method="POST",
        path="/open-apis/hire/v1/external_interview_assessments",
        scopes=('hire:external_application',),
        doc_url="https://open.feishu.cn/document/server-docs/hire-v1/get-candidates/import-external-system-information/create-4.md",
    ),
    "patch_hire_v1_external_interview_assessments_by_external_interview_assessment_id": ApiSpec(
        title='更新外部面评',
        method="PATCH",
        path="/open-apis/hire/v1/external_interview_assessments/:external_interview_assessment_id",
        scopes=('hire:external_application',),
        doc_url="https://open.feishu.cn/document/hire-v1/get-candidates/import-external-system-information/import-external-interview-info/patch.md",
    ),
    "post_hire_v1_external_interviews": ApiSpec(
        title='创建外部面试',
        method="POST",
        path="/open-apis/hire/v1/external_interviews",
        scopes=('hire:external_application',),
        doc_url="https://open.feishu.cn/document/server-docs/hire-v1/get-candidates/import-external-system-information/create-3.md",
    ),
    "delete_hire_v1_external_interviews_by_external_interview_id": ApiSpec(
        title='删除外部面试',
        method="DELETE",
        path="/open-apis/hire/v1/external_interviews/:external_interview_id",
        scopes=('hire:external_application',),
        doc_url="https://open.feishu.cn/document/hire-v1/get-candidates/import-external-system-information/import-external-interview-info/delete.md",
    ),
    "put_hire_v1_external_interviews_by_external_interview_id": ApiSpec(
        title='更新外部面试',
        method="PUT",
        path="/open-apis/hire/v1/external_interviews/:external_interview_id",
        scopes=('hire:external_application',),
        doc_url="https://open.feishu.cn/document/hire-v1/get-candidates/import-external-system-information/import-external-interview-info/update.md",
    ),
    "post_hire_v1_external_interviews_batch_query": ApiSpec(
        title='查询外部面试列表',
        method="POST",
        path="/open-apis/hire/v1/external_interviews/batch_query",
        scopes=('hire:external_application', 'hire:external_application:readonly',),
        doc_url="https://open.feishu.cn/document/hire-v1/get-candidates/import-external-system-information/import-external-interview-info/batch_query.md",
    ),
    "post_hire_v1_external_offers": ApiSpec(
        title='创建外部 Offer',
        method="POST",
        path="/open-apis/hire/v1/external_offers",
        scopes=('hire:external_offer',),
        doc_url="https://open.feishu.cn/document/hire-v1/get-candidates/import-external-system-information/import-external-offer-info/create.md",
    ),
    "delete_hire_v1_external_offers_by_external_offer_id": ApiSpec(
        title='删除外部 Offer',
        method="DELETE",
        path="/open-apis/hire/v1/external_offers/:external_offer_id",
        scopes=('hire:external_offer',),
        doc_url="https://open.feishu.cn/document/hire-v1/get-candidates/import-external-system-information/import-external-offer-info/delete.md",
    ),
    "put_hire_v1_external_offers_by_external_offer_id": ApiSpec(
        title='更新外部 Offer',
        method="PUT",
        path="/open-apis/hire/v1/external_offers/:external_offer_id",
        scopes=('hire:external_offer',),
        doc_url="https://open.feishu.cn/document/hire-v1/get-candidates/import-external-system-information/import-external-offer-info/update.md",
    ),
    "post_hire_v1_external_offers_batch_query": ApiSpec(
        title='查询外部 Offer 列表',
        method="POST",
        path="/open-apis/hire/v1/external_offers/batch_query",
        scopes=('hire:external_offer', 'hire:external_offer:readonly',),
        doc_url="https://open.feishu.cn/document/hire-v1/get-candidates/import-external-system-information/import-external-offer-info/batch_query.md",
    ),
    "post_hire_v1_external_referral_rewards": ApiSpec(
        title='导入外部内推奖励',
        method="POST",
        path="/open-apis/hire/v1/external_referral_rewards",
        scopes=('hire:external_referral_reward',),
        doc_url="https://open.feishu.cn/document/hire-v1/get-candidates/import-external-system-information/import-external-referral-reward-info/create.md",
    ),
    "delete_hire_v1_external_referral_rewards_by_external_referral_reward_id": ApiSpec(
        title='删除外部内推奖励',
        method="DELETE",
        path="/open-apis/hire/v1/external_referral_rewards/:external_referral_reward_id",
        scopes=('hire:external_referral_reward',),
        doc_url="https://open.feishu.cn/document/hire-v1/get-candidates/import-external-system-information/import-external-referral-reward-info/delete.md",
    ),
    "get_hire_v1_interview_feedback_forms": ApiSpec(
        title='获取面试评价表列表',
        method="GET",
        path="/open-apis/hire/v1/interview_feedback_forms",
        scopes=('hire:interview', 'hire:interview:readonly',),
        doc_url="https://open.feishu.cn/document/hire-v1/recruitment-related-configuration/interview-settings/list-3.md",
    ),
    "get_hire_v1_interview_records": ApiSpec(
        title='批量获取面试评价详细信息',
        method="GET",
        path="/open-apis/hire/v1/interview_records",
        scopes=('hire:interview', 'hire:interview:readonly',),
        doc_url="https://open.feishu.cn/document/hire-v1/candidate-management/delivery-process-management/interview/list-3.md",
    ),
    "get_hire_v1_interview_records_by_interview_record_id": ApiSpec(
        title='获取面试评价详细信息',
        method="GET",
        path="/open-apis/hire/v1/interview_records/:interview_record_id",
        scopes=('hire:interview', 'hire:interview:readonly',),
        doc_url="https://open.feishu.cn/document/server-docs/hire-v1/candidate-management/delivery-process-management/interview/get.md",
    ),
    "get_hire_v1_interview_records_attachments": ApiSpec(
        title='获取面试记录附件',
        method="GET",
        path="/open-apis/hire/v1/interview_records/attachments",
        scopes=('hire:interview', 'hire:interview:readonly',),
        doc_url="https://open.feishu.cn/document/server-docs/hire-v1/candidate-management/delivery-process-management/interview/get-2.md",
    ),
    "get_hire_v1_interview_registration_schemas": ApiSpec(
        title='获取面试登记表列表',
        method="GET",
        path="/open-apis/hire/v1/interview_registration_schemas",
        scopes=('hire:interview', 'hire:interview:readonly',),
        doc_url="https://open.feishu.cn/document/server-docs/hire-v1/recruitment-related-configuration/interview-settings/list-3.md",
    ),
    "get_hire_v1_interview_round_types": ApiSpec(
        title='获取面试轮次类型列表',
        method="GET",
        path="/open-apis/hire/v1/interview_round_types",
        scopes=('hire:interview', 'hire:interview:readonly',),
        doc_url="https://open.feishu.cn/document/server-docs/hire-v1/recruitment-related-configuration/interview-settings/list-2.md",
    ),
    "get_hire_v1_interview_tasks": ApiSpec(
        title='获取面试任务列表',
        method="GET",
        path="/open-apis/hire/v1/interview_tasks",
        scopes=('hire:interview:readonly',),
        doc_url="https://open.feishu.cn/document/server-docs/hire-v1/candidate-management/recruitment-process-follow-up/list-4.md",
    ),
    "get_hire_v1_interviewers": ApiSpec(
        title='查询面试官信息列表',
        method="GET",
        path="/open-apis/hire/v1/interviewers",
        scopes=('hire:interviewer', 'hire:interviewer:readonly',),
        doc_url="https://open.feishu.cn/document/hire-v1/recruitment-related-configuration/interview-settings/interviewer/list.md",
    ),
    "patch_hire_v1_interviewers_by_interviewer_id": ApiSpec(
        title='更新面试官信息',
        method="PATCH",
        path="/open-apis/hire/v1/interviewers/:interviewer_id",
        scopes=('hire:interviewer',),
        doc_url="https://open.feishu.cn/document/hire-v1/recruitment-related-configuration/interview-settings/interviewer/patch.md",
    ),
    "get_hire_v1_interviews": ApiSpec(
        title='获取面试信息',
        method="GET",
        path="/open-apis/hire/v1/interviews",
        scopes=('hire:interview', 'hire:interview:readonly',),
        doc_url="https://open.feishu.cn/document/server-docs/hire-v1/candidate-management/delivery-process-management/interview/list.md",
    ),
    "get_hire_v1_interviews_get_by_talent": ApiSpec(
        title='获取人才面试信息',
        method="GET",
        path="/open-apis/hire/v1/interviews/get_by_talent",
        scopes=('hire:interview', 'hire:interview:readonly',),
        doc_url="https://open.feishu.cn/document/server-docs/hire-v1/candidate-management/delivery-process-management/interview/get_by_talent.md",
    ),
    "get_hire_v1_job_functions": ApiSpec(
        title='获取职能分类列表',
        method="GET",
        path="/open-apis/hire/v1/job_functions",
        scopes=('hire:job:readonly',),
        doc_url="https://open.feishu.cn/document/server-docs/hire-v1/recruitment-related-configuration/job/list-3.md",
    ),
    "get_hire_v1_job_processes": ApiSpec(
        title='获取招聘流程信息',
        method="GET",
        path="/open-apis/hire/v1/job_processes",
        scopes=('hire:job_process:readonly',),
        doc_url="https://open.feishu.cn/document/server-docs/hire-v1/recruitment-related-configuration/job_process/list.md",
    ),
    "post_hire_v1_job_publish_records_search": ApiSpec(
        title='获取职位广告发布记录',
        method="POST",
        path="/open-apis/hire/v1/job_publish_records/search",
        scopes=('hire:job', 'hire:job:readonly',),
        doc_url="https://open.feishu.cn/document/server-docs/hire-v1/recruitment-related-configuration/job/search.md",
    ),
    "get_hire_v1_job_requirement_schemas": ApiSpec(
        title='获取招聘需求模板列表',
        method="GET",
        path="/open-apis/hire/v1/job_requirement_schemas",
        scopes=('hire:job_requirement', 'hire:job_requirement:readonly',),
        doc_url="https://open.feishu.cn/document/server-docs/hire-v1/recruitment-related-configuration/job_requirement/list.md",
    ),
    "get_hire_v1_job_requirements": ApiSpec(
        title='获取招聘需求列表',
        method="GET",
        path="/open-apis/hire/v1/job_requirements",
        scopes=('hire:job_requirement', 'hire:job_requirement:readonly',),
        doc_url="https://open.feishu.cn/document/server-docs/hire-v1/recruitment-related-configuration/job_requirement/list-2.md",
    ),
    "post_hire_v1_job_requirements": ApiSpec(
        title='创建招聘需求',
        method="POST",
        path="/open-apis/hire/v1/job_requirements",
        scopes=('hire:job_requirement',),
        doc_url="https://open.feishu.cn/document/server-docs/hire-v1/recruitment-related-configuration/job_requirement/create.md",
    ),
    "delete_hire_v1_job_requirements_by_job_requirement_id": ApiSpec(
        title='删除招聘需求',
        method="DELETE",
        path="/open-apis/hire/v1/job_requirements/:job_requirement_id",
        scopes=('hire:job_requirement',),
        doc_url="https://open.feishu.cn/document/server-docs/hire-v1/recruitment-related-configuration/job_requirement/delete.md",
    ),
    "put_hire_v1_job_requirements_by_job_requirement_id": ApiSpec(
        title='更新招聘需求',
        method="PUT",
        path="/open-apis/hire/v1/job_requirements/:job_requirement_id",
        scopes=('hire:job_requirement',),
        doc_url="https://open.feishu.cn/document/server-docs/hire-v1/recruitment-related-configuration/job_requirement/update.md",
    ),
    "post_hire_v1_job_requirements_search": ApiSpec(
        title='获取招聘需求信息',
        method="POST",
        path="/open-apis/hire/v1/job_requirements/search",
        scopes=('hire:job_requirement', 'hire:job_requirement:readonly',),
        doc_url="https://open.feishu.cn/document/server-docs/hire-v1/recruitment-related-configuration/job_requirement/list_by_id.md",
    ),
    "get_hire_v1_job_schemas": ApiSpec(
        title='获取职位模板',
        method="GET",
        path="/open-apis/hire/v1/job_schemas",
        scopes=('hire:job:readonly',),
        doc_url="https://open.feishu.cn/document/server-docs/hire-v1/recruitment-related-configuration/job/list.md",
    ),
    "get_hire_v1_job_types": ApiSpec(
        title='获取职位类别列表',
        method="GET",
        path="/open-apis/hire/v1/job_types",
        scopes=('hire:job:readonly',),
        doc_url="https://open.feishu.cn/document/hire-v1/recruitment-related-configuration/job/list-4.md",
    ),
    "get_hire_v1_jobs": ApiSpec(
        title='获取职位列表',
        method="GET",
        path="/open-apis/hire/v1/jobs",
        scopes=('hire:job:readonly', 'hire:people_cli',),
        doc_url="https://open.feishu.cn/document/server-docs/hire-v1/recruitment-related-configuration/job/list-2.md",
    ),
    "get_hire_v1_jobs_by_job_id": ApiSpec(
        title='获取职位信息',
        method="GET",
        path="/open-apis/hire/v1/jobs/:job_id",
        scopes=('hire:job:readonly',),
        doc_url="https://open.feishu.cn/document/server-docs/hire-v1/recruitment-related-configuration/job/get.md",
    ),
    "post_hire_v1_jobs_by_job_id_close": ApiSpec(
        title='关闭职位',
        method="POST",
        path="/open-apis/hire/v1/jobs/:job_id/close",
        scopes=('hire:job',),
        doc_url="https://open.feishu.cn/document/server-docs/hire-v1/recruitment-related-configuration/job/close.md",
    ),
    "post_hire_v1_jobs_by_job_id_combined_update": ApiSpec(
        title='更新职位',
        method="POST",
        path="/open-apis/hire/v1/jobs/:job_id/combined_update",
        scopes=('hire:job',),
        doc_url="https://open.feishu.cn/document/server-docs/hire-v1/recruitment-related-configuration/job/combined_update.md",
    ),
    "get_hire_v1_jobs_by_job_id_config": ApiSpec(
        title='获取职位设置',
        method="GET",
        path="/open-apis/hire/v1/jobs/:job_id/config",
        scopes=('hire:job:readonly',),
        doc_url="https://open.feishu.cn/document/server-docs/hire-v1/recruitment-related-configuration/job/config.md",
    ),
    "get_hire_v1_jobs_by_job_id_get_detail": ApiSpec(
        title='获取职位详情',
        method="GET",
        path="/open-apis/hire/v1/jobs/:job_id/get_detail",
        scopes=('hire:job.composite_info:readonly', 'hire:people_cli',),
        doc_url="https://open.feishu.cn/document/hire-v1/recruitment-related-configuration/job/get_detail.md",
    ),
    "post_hire_v1_jobs_by_job_id_managers_batch_update": ApiSpec(
        title='更新职位相关人员',
        method="POST",
        path="/open-apis/hire/v1/jobs/:job_id/managers/batch_update",
        scopes=('hire:job',),
        doc_url="https://open.feishu.cn/document/server-docs/hire-v1/recruitment-related-configuration/job/batch_update.md",
    ),
    "post_hire_v1_jobs_by_job_id_open": ApiSpec(
        title='重启职位',
        method="POST",
        path="/open-apis/hire/v1/jobs/:job_id/open",
        scopes=('hire:job',),
        doc_url="https://open.feishu.cn/document/server-docs/hire-v1/recruitment-related-configuration/job/open.md",
    ),
    "get_hire_v1_jobs_by_job_id_recruiter": ApiSpec(
        title='获取职位上的招聘人员信息',
        method="GET",
        path="/open-apis/hire/v1/jobs/:job_id/recruiter",
        scopes=('hire:job:readonly',),
        doc_url="https://open.feishu.cn/document/hire-v1/recruitment-related-configuration/job/recruiter.md",
    ),
    "post_hire_v1_jobs_by_job_id_update_config": ApiSpec(
        title='更新职位设置',
        method="POST",
        path="/open-apis/hire/v1/jobs/:job_id/update_config",
        scopes=('hire:job',),
        doc_url="https://open.feishu.cn/document/server-docs/hire-v1/recruitment-related-configuration/job/update_config.md",
    ),
    "post_hire_v1_jobs_combined_create": ApiSpec(
        title='新建职位',
        method="POST",
        path="/open-apis/hire/v1/jobs/combined_create",
        scopes=('hire:job',),
        doc_url="https://open.feishu.cn/document/server-docs/hire-v1/recruitment-related-configuration/job/combined_create.md",
    ),
    "get_hire_v1_locations": ApiSpec(
        title='获取地址列表',
        method="GET",
        path="/open-apis/hire/v1/locations",
        scopes=('hire:location:readonly',),
        doc_url="https://open.feishu.cn/document/server-docs/hire-v1/recruitment-related-configuration/location/list.md",
    ),
    "post_hire_v1_locations_query": ApiSpec(
        title='查询地点列表',
        method="POST",
        path="/open-apis/hire/v1/locations/query",
        scopes=('hire:location:readonly',),
        doc_url="https://open.feishu.cn/document/hire-v1/recruitment-related-configuration/location/query.md",
    ),
    "get_hire_v1_minutes": ApiSpec(
        title='获取面试速记明细',
        method="GET",
        path="/open-apis/hire/v1/minutes",
        scopes=('hire:interview', 'hire:interview:readonly',),
        doc_url="https://open.feishu.cn/document/hire-v1/candidate-management/delivery-process-management/interview/get-4.md",
    ),
    "get_hire_v1_notes": ApiSpec(
        title='获取备注列表',
        method="GET",
        path="/open-apis/hire/v1/notes",
        scopes=('hire:note', 'hire:note:readonly',),
        doc_url="https://open.feishu.cn/document/server-docs/hire-v1/candidate-management/note/list.md",
    ),
    "post_hire_v1_notes": ApiSpec(
        title='创建备注',
        method="POST",
        path="/open-apis/hire/v1/notes",
        scopes=('hire:note',),
        doc_url="https://open.feishu.cn/document/server-docs/hire-v1/candidate-management/note/create.md",
    ),
    "delete_hire_v1_notes_by_note_id": ApiSpec(
        title='删除备注',
        method="DELETE",
        path="/open-apis/hire/v1/notes/:note_id",
        scopes=('hire:note',),
        doc_url="https://open.feishu.cn/document/hire-v1/candidate-management/note/delete.md",
    ),
    "get_hire_v1_notes_by_note_id": ApiSpec(
        title='获取备注',
        method="GET",
        path="/open-apis/hire/v1/notes/:note_id",
        scopes=('hire:note', 'hire:note:readonly',),
        doc_url="https://open.feishu.cn/document/server-docs/hire-v1/candidate-management/note/get.md",
    ),
    "patch_hire_v1_notes_by_note_id": ApiSpec(
        title='更新备注',
        method="PATCH",
        path="/open-apis/hire/v1/notes/:note_id",
        scopes=('hire:note',),
        doc_url="https://open.feishu.cn/document/server-docs/hire-v1/candidate-management/note/patch.md",
    ),
    "get_hire_v1_offer_application_forms": ApiSpec(
        title='获取 Offer 申请表列表',
        method="GET",
        path="/open-apis/hire/v1/offer_application_forms",
        scopes=('hire:offer_schema:readonly',),
        doc_url="https://open.feishu.cn/document/server-docs/hire-v1/recruitment-related-configuration/offer-settings/offer_application_form/list.md",
    ),
    "get_hire_v1_offer_application_forms_by_offer_application_form_id": ApiSpec(
        title='获取 Offer 申请表信息',
        method="GET",
        path="/open-apis/hire/v1/offer_application_forms/:offer_application_form_id",
        scopes=('hire:offer_schema:readonly',),
        doc_url="https://open.feishu.cn/document/server-docs/hire-v1/recruitment-related-configuration/offer-settings/offer_application_form/get.md",
    ),
    "get_hire_v1_offer_approval_templates": ApiSpec(
        title='获取 Offer 审批流列表',
        method="GET",
        path="/open-apis/hire/v1/offer_approval_templates",
        scopes=('hire:offer_approval_template:readonly',),
        doc_url="https://open.feishu.cn/document/server-docs/hire-v1/recruitment-related-configuration/offer-settings/offer_approval_template/list.md",
    ),
    "put_hire_v1_offer_custom_fields_by_offer_custom_field_id": ApiSpec(
        title='更新 Offer 申请表自定义字段',
        method="PUT",
        path="/open-apis/hire/v1/offer_custom_fields/:offer_custom_field_id",
        scopes=('hire:offer_selection_object',),
        doc_url="https://open.feishu.cn/document/server-docs/hire-v1/recruitment-related-configuration/offer-settings/offer_application_form/update.md",
    ),
    "get_hire_v1_offers": ApiSpec(
        title='获取 Offer 列表',
        method="GET",
        path="/open-apis/hire/v1/offers",
        scopes=('hire:offer', 'hire:offer:readonly',),
        doc_url="https://open.feishu.cn/document/server-docs/hire-v1/candidate-management/delivery-process-management/offer/list.md",
    ),
    "post_hire_v1_offers": ApiSpec(
        title='创建 Offer',
        method="POST",
        path="/open-apis/hire/v1/offers",
        scopes=('hire:offer',),
        doc_url="https://open.feishu.cn/document/server-docs/hire-v1/candidate-management/delivery-process-management/offer/create.md",
    ),
    "get_hire_v1_offers_by_offer_id": ApiSpec(
        title='获取 Offer 详情',
        method="GET",
        path="/open-apis/hire/v1/offers/:offer_id",
        scopes=('hire:offer', 'hire:offer:low_sensitive_info:readonly', 'hire:offer:readonly',),
        doc_url="https://open.feishu.cn/document/server-docs/hire-v1/candidate-management/delivery-process-management/offer/get.md",
    ),
    "put_hire_v1_offers_by_offer_id": ApiSpec(
        title='更新 Offer 信息',
        method="PUT",
        path="/open-apis/hire/v1/offers/:offer_id",
        scopes=('hire:offer',),
        doc_url="https://open.feishu.cn/document/server-docs/hire-v1/candidate-management/delivery-process-management/offer/update.md",
    ),
    "post_hire_v1_offers_by_offer_id_intern_offer_status": ApiSpec(
        title='更新实习 Offer 入/离职状态',
        method="POST",
        path="/open-apis/hire/v1/offers/:offer_id/intern_offer_status",
        scopes=('hire:offer',),
        doc_url="https://open.feishu.cn/document/server-docs/hire-v1/candidate-management/delivery-process-management/offer/intern_offer_status.md",
    ),
    "patch_hire_v1_offers_by_offer_id_offer_status": ApiSpec(
        title='更新 Offer 状态',
        method="PATCH",
        path="/open-apis/hire/v1/offers/:offer_id/offer_status",
        scopes=('hire:offer',),
        doc_url="https://open.feishu.cn/document/server-docs/hire-v1/candidate-management/delivery-process-management/offer/offer_status.md",
    ),
    "get_hire_v1_portal_apply_schemas": ApiSpec(
        title='获取申请表模板列表',
        method="GET",
        path="/open-apis/hire/v1/portal_apply_schemas",
        scopes=('hire:site', 'hire:site:readonly',),
        doc_url="https://open.feishu.cn/document/hire-v1/portal_apply_schema/list.md",
    ),
    "get_hire_v1_questionnaires": ApiSpec(
        title='获取面试满意度问卷列表',
        method="GET",
        path="/open-apis/hire/v1/questionnaires",
        scopes=('hire:questionnaire', 'hire:questionnaire:readonly',),
        doc_url="https://open.feishu.cn/document/server-docs/hire-v1/candidate-management/delivery-process-management/interview/list-2.md",
    ),
    "post_hire_v1_referral_account": ApiSpec(
        title='注册内推账户',
        method="POST",
        path="/open-apis/hire/v1/referral_account",
        scopes=('hire:referral_account',),
        doc_url="https://open.feishu.cn/document/hire-v1/referral_account/create.md",
    ),
    "post_hire_v1_referral_account_by_referral_account_id_deactivate": ApiSpec(
        title='停用内推账户',
        method="POST",
        path="/open-apis/hire/v1/referral_account/:referral_account_id/deactivate",
        scopes=('hire:referral_account',),
        doc_url="https://open.feishu.cn/document/hire-v1/referral_account/deactivate.md",
    ),
    "post_hire_v1_referral_account_by_referral_account_id_withdraw": ApiSpec(
        title='全额提取内推账户余额',
        method="POST",
        path="/open-apis/hire/v1/referral_account/:referral_account_id/withdraw",
        scopes=('hire:referral_account',),
        doc_url="https://open.feishu.cn/document/hire-v1/referral_account/withdraw.md",
    ),
    "post_hire_v1_referral_account_enable": ApiSpec(
        title='启用内推账户',
        method="POST",
        path="/open-apis/hire/v1/referral_account/enable",
        scopes=('hire:referral_account',),
        doc_url="https://open.feishu.cn/document/hire-v1/referral_account/enable.md",
    ),
    "get_hire_v1_referral_account_get_account_assets": ApiSpec(
        title='查询内推账户',
        method="GET",
        path="/open-apis/hire/v1/referral_account/get_account_assets",
        scopes=('hire:referral_account', 'hire:referral_account:readonly',),
        doc_url="https://open.feishu.cn/document/hire-v1/referral_account/get_account_assets.md",
    ),
    "post_hire_v1_referral_account_reconciliation": ApiSpec(
        title='内推账户提现数据对账',
        method="POST",
        path="/open-apis/hire/v1/referral_account/reconciliation",
        scopes=('hire:referral_account',),
        doc_url="https://open.feishu.cn/document/hire-v1/referral_account/reconciliation.md",
    ),
    "get_hire_v1_referral_websites_job_posts": ApiSpec(
        title='获取内推官网下职位广告列表',
        method="GET",
        path="/open-apis/hire/v1/referral_websites/job_posts",
        scopes=('hire:referral_website:readonly',),
        doc_url="https://open.feishu.cn/document/server-docs/hire-v1/get-candidates/referral/list.md",
    ),
    "get_hire_v1_referral_websites_job_posts_by_job_post_id": ApiSpec(
        title='获取内推官网下职位广告详情',
        method="GET",
        path="/open-apis/hire/v1/referral_websites/job_posts/:job_post_id",
        scopes=('hire:referral_website:readonly',),
        doc_url="https://open.feishu.cn/document/server-docs/hire-v1/get-candidates/referral/get.md",
    ),
    "get_hire_v1_referrals_get_by_application": ApiSpec(
        title='获取内推信息',
        method="GET",
        path="/open-apis/hire/v1/referrals/get_by_application",
        scopes=('hire:referral', 'hire:referral:readonly',),
        doc_url="https://open.feishu.cn/document/server-docs/hire-v1/get-candidates/referral/get_by_application.md",
    ),
    "post_hire_v1_referrals_search": ApiSpec(
        title='查询人才内推信息',
        method="POST",
        path="/open-apis/hire/v1/referrals/search",
        scopes=('hire:referral', 'hire:referral:readonly',),
        doc_url="https://open.feishu.cn/document/hire-v1/get-candidates/referral/search.md",
    ),
    "get_hire_v1_registration_schemas": ApiSpec(
        title='获取信息登记表列表',
        method="GET",
        path="/open-apis/hire/v1/registration_schemas",
        scopes=('hire:talent', 'hire:talent:readonly',),
        doc_url="https://open.feishu.cn/document/hire-v1/recruitment-related-configuration/application/list.md",
    ),
    "get_hire_v1_resume_sources": ApiSpec(
        title='获取简历来源列表',
        method="GET",
        path="/open-apis/hire/v1/resume_sources",
        scopes=('hire:talent', 'hire:talent:readonly',),
        doc_url="https://open.feishu.cn/document/server-docs/hire-v1/candidate-management/resume_source/list.md",
    ),
    "get_hire_v1_roles": ApiSpec(
        title='获取角色列表',
        method="GET",
        path="/open-apis/hire/v1/roles",
        scopes=('hire:auth', 'hire:auth:readonly',),
        doc_url="https://open.feishu.cn/document/server-docs/hire-v1/recruitment-related-configuration/auth/list.md",
    ),
    "get_hire_v1_roles_by_role_id": ApiSpec(
        title='获取角色详情',
        method="GET",
        path="/open-apis/hire/v1/roles/:role_id",
        scopes=('hire:auth', 'hire:auth:readonly',),
        doc_url="https://open.feishu.cn/document/hire-v1/recruitment-related-configuration/auth/get.md",
    ),
    "get_hire_v1_subjects": ApiSpec(
        title='获取项目列表',
        method="GET",
        path="/open-apis/hire/v1/subjects",
        scopes=('hire:subject:readonly',),
        doc_url="https://open.feishu.cn/document/server-docs/hire-v1/recruitment-related-configuration/subject/list.md",
    ),
    "post_hire_v1_talent_blocklist_change_talent_block": ApiSpec(
        title='加入/移除屏蔽名单',
        method="POST",
        path="/open-apis/hire/v1/talent_blocklist/change_talent_block",
        scopes=('hire:talent_blocklist',),
        doc_url="https://open.feishu.cn/document/hire-v1/candidate-management/talent/change_talent_block.md",
    ),
    "get_hire_v1_talent_folders": ApiSpec(
        title='获取人才文件夹列表',
        method="GET",
        path="/open-apis/hire/v1/talent_folders",
        scopes=('hire:talent_folder', 'hire:talent_folder:readonly',),
        doc_url="https://open.feishu.cn/document/server-docs/hire-v1/candidate-management/talent/list-2.md",
    ),
    "get_hire_v1_talent_objects_query": ApiSpec(
        title='获取人才字段',
        method="GET",
        path="/open-apis/hire/v1/talent_objects/query",
        scopes=('hire:talent', 'hire:talent:readonly',),
        doc_url="https://open.feishu.cn/document/server-docs/hire-v1/candidate-management/talent/query.md",
    ),
    "get_hire_v1_talent_pools": ApiSpec(
        title='获取人才库列表',
        method="GET",
        path="/open-apis/hire/v1/talent_pools/",
        scopes=('hire:talent_folder', 'hire:talent_folder:readonly',),
        doc_url="https://open.feishu.cn/document/server-docs/hire-v1/candidate-management/talent_pool/search.md",
    ),
    "post_hire_v1_talent_pools_by_talent_pool_id_batch_change_talent_pool": ApiSpec(
        title='批量加入/移除人才库中人才',
        method="POST",
        path="/open-apis/hire/v1/talent_pools/:talent_pool_id/batch_change_talent_pool",
        scopes=('hire:talent_folder',),
        doc_url="https://open.feishu.cn/document/hire-v1/candidate-management/talent_pool/batch_change_talent_pool.md",
    ),
    "post_hire_v1_talent_pools_by_talent_pool_id_talent_relationship": ApiSpec(
        title='将人才加入人才库',
        method="POST",
        path="/open-apis/hire/v1/talent_pools/:talent_pool_id/talent_relationship",
        scopes=('hire:talent_folder',),
        doc_url="https://open.feishu.cn/document/server-docs/hire-v1/candidate-management/talent_pool/move_talent.md",
    ),
    "get_hire_v1_talent_tags": ApiSpec(
        title='获取人才标签信息列表',
        method="GET",
        path="/open-apis/hire/v1/talent_tags",
        scopes=('hire:talent_tag', 'hire:talent_tag:readonly',),
        doc_url="https://open.feishu.cn/document/hire-v1/recruitment-related-configuration/application/list-2.md",
    ),
    "get_hire_v1_talents": ApiSpec(
        title='获取人才列表',
        method="GET",
        path="/open-apis/hire/v1/talents",
        scopes=('hire:talent', 'hire:talent:readonly',),
        doc_url="https://open.feishu.cn/document/server-docs/hire-v1/candidate-management/talent/list.md",
    ),
    "get_hire_v1_talents_by_talent_id": ApiSpec(
        title='获取人才信息',
        method="GET",
        path="/open-apis/hire/v1/talents/:talent_id",
        scopes=('hire:talent', 'hire:talent:readonly',),
        doc_url="https://open.feishu.cn/document/server-docs/hire-v1/candidate-management/talent/get.md",
    ),
    "post_hire_v1_talents_by_talent_id_external_info": ApiSpec(
        title='创建人才外部信息',
        method="POST",
        path="/open-apis/hire/v1/talents/:talent_id/external_info",
        scopes=('hire:talent',),
        doc_url="https://open.feishu.cn/document/server-docs/hire-v1/get-candidates/import-external-system-information/create-5.md",
    ),
    "put_hire_v1_talents_by_talent_id_external_info": ApiSpec(
        title='更新人才外部信息',
        method="PUT",
        path="/open-apis/hire/v1/talents/:talent_id/external_info",
        scopes=('hire:talent',),
        doc_url="https://open.feishu.cn/document/server-docs/hire-v1/get-candidates/import-external-system-information/update.md",
    ),
    "post_hire_v1_talents_by_talent_id_onboard_status": ApiSpec(
        title='更新人才在职状态',
        method="POST",
        path="/open-apis/hire/v1/talents/:talent_id/onboard_status",
        scopes=('hire:talent',),
        doc_url="https://open.feishu.cn/document/server-docs/hire-v1/candidate-management/talent/onboard_status.md",
    ),
    "post_hire_v1_talents_by_talent_id_tag": ApiSpec(
        title='操作人才标签',
        method="POST",
        path="/open-apis/hire/v1/talents/:talent_id/tag",
        scopes=('hire:talent',),
        doc_url="https://open.feishu.cn/document/hire-v1/candidate-management/talent/tag.md",
    ),
    "post_hire_v1_talents_add_to_folder": ApiSpec(
        title='将人才加入指定文件夹',
        method="POST",
        path="/open-apis/hire/v1/talents/add_to_folder",
        scopes=('hire:talent', 'hire:talent_folder_association',),
        doc_url="https://open.feishu.cn/document/server-docs/hire-v1/candidate-management/talent/add_to_folder.md",
    ),
    "post_hire_v1_talents_batch_get_id": ApiSpec(
        title='批量获取人才ID',
        method="POST",
        path="/open-apis/hire/v1/talents/batch_get_id",
        scopes=('hire:talent', 'hire:talent:readonly',),
        doc_url="https://open.feishu.cn/document/server-docs/hire-v1/candidate-management/talent/batch_get_id.md",
    ),
    "post_hire_v1_talents_combined_create": ApiSpec(
        title='创建人才',
        method="POST",
        path="/open-apis/hire/v1/talents/combined_create",
        scopes=('hire:talent',),
        doc_url="https://open.feishu.cn/document/server-docs/hire-v1/candidate-management/talent/combined_create.md",
    ),
    "post_hire_v1_talents_combined_update": ApiSpec(
        title='更新人才',
        method="POST",
        path="/open-apis/hire/v1/talents/combined_update",
        scopes=('hire:talent',),
        doc_url="https://open.feishu.cn/document/server-docs/hire-v1/candidate-management/talent/combined_update.md",
    ),
    "post_hire_v1_talents_remove_to_folder": ApiSpec(
        title='将人才从指定文件夹移除',
        method="POST",
        path="/open-apis/hire/v1/talents/remove_to_folder",
        scopes=('hire:talent_folder_association',),
        doc_url="https://open.feishu.cn/document/hire-v1/candidate-management/talent/remove_to_folder.md",
    ),
    "get_hire_v1_termination_reasons": ApiSpec(
        title='获取终止投递原因',
        method="GET",
        path="/open-apis/hire/v1/termination_reasons",
        scopes=('hire:application', 'hire:application:readonly',),
        doc_url="https://open.feishu.cn/document/server-docs/hire-v1/candidate-management/delivery-process-management/application/list-2.md",
    ),
    "post_hire_v1_tests_search": ApiSpec(
        title='获取笔试列表',
        method="POST",
        path="/open-apis/hire/v1/tests/search",
        scopes=('hire:exam', 'hire:exam:readonly',),
        doc_url="https://open.feishu.cn/document/server-docs/hire-v1/candidate-management/delivery-process-management/exam/search.md",
    ),
    "get_hire_v1_todos": ApiSpec(
        title='批量获取待办事项',
        method="GET",
        path="/open-apis/hire/v1/todos",
        scopes=('hire:todo:readonly',),
        doc_url="https://open.feishu.cn/document/server-docs/hire-v1/candidate-management/recruitment-process-follow-up/list.md",
    ),
    "get_hire_v1_tripartite_agreements": ApiSpec(
        title='获取三方协议',
        method="GET",
        path="/open-apis/hire/v1/tripartite_agreements",
        scopes=('hire:tripartite_agreement', 'hire:tripartite_agreement:readonly',),
        doc_url="https://open.feishu.cn/document/hire-v1/candidate-management/delivery-process-management/tripartite_agreement/list.md",
    ),
    "post_hire_v1_tripartite_agreements": ApiSpec(
        title='创建三方协议',
        method="POST",
        path="/open-apis/hire/v1/tripartite_agreements",
        scopes=('hire:tripartite_agreement',),
        doc_url="https://open.feishu.cn/document/hire-v1/candidate-management/delivery-process-management/tripartite_agreement/create.md",
    ),
    "delete_hire_v1_tripartite_agreements_by_tripartite_agreement_id": ApiSpec(
        title='删除三方协议',
        method="DELETE",
        path="/open-apis/hire/v1/tripartite_agreements/:tripartite_agreement_id",
        scopes=('hire:tripartite_agreement',),
        doc_url="https://open.feishu.cn/document/hire-v1/candidate-management/delivery-process-management/tripartite_agreement/delete.md",
    ),
    "put_hire_v1_tripartite_agreements_by_tripartite_agreement_id": ApiSpec(
        title='更新三方协议',
        method="PUT",
        path="/open-apis/hire/v1/tripartite_agreements/:tripartite_agreement_id",
        scopes=('hire:tripartite_agreement',),
        doc_url="https://open.feishu.cn/document/hire-v1/candidate-management/delivery-process-management/tripartite_agreement/update.md",
    ),
    "get_hire_v1_user_roles": ApiSpec(
        title='获取用户角色列表',
        method="GET",
        path="/open-apis/hire/v1/user_roles",
        scopes=('hire:auth', 'hire:auth:readonly',),
        doc_url="https://open.feishu.cn/document/server-docs/hire-v1/recruitment-related-configuration/auth/list-2.md",
    ),
    "get_hire_v1_websites": ApiSpec(
        title='获取招聘官网列表',
        method="GET",
        path="/open-apis/hire/v1/websites",
        scopes=('hire:site', 'hire:site:readonly',),
        doc_url="https://open.feishu.cn/document/server-docs/hire-v1/get-candidates/website/list.md",
    ),
    "get_hire_v1_websites_by_website_id_channels": ApiSpec(
        title='获取招聘官网推广渠道列表',
        method="GET",
        path="/open-apis/hire/v1/websites/:website_id/channels",
        scopes=('hire:site', 'hire:site:readonly',),
        doc_url="https://open.feishu.cn/document/server-docs/hire-v1/get-candidates/website/list-3.md",
    ),
    "post_hire_v1_websites_by_website_id_channels": ApiSpec(
        title='新建招聘官网推广渠道',
        method="POST",
        path="/open-apis/hire/v1/websites/:website_id/channels",
        scopes=('hire:site',),
        doc_url="https://open.feishu.cn/document/server-docs/hire-v1/get-candidates/website/create-2.md",
    ),
    "delete_hire_v1_websites_by_website_id_channels_by_channel_id": ApiSpec(
        title='删除招聘官网推广渠道',
        method="DELETE",
        path="/open-apis/hire/v1/websites/:website_id/channels/:channel_id",
        scopes=('hire:site',),
        doc_url="https://open.feishu.cn/document/server-docs/hire-v1/get-candidates/website/delete.md",
    ),
    "put_hire_v1_websites_by_website_id_channels_by_channel_id": ApiSpec(
        title='更新招聘官网推广渠道',
        method="PUT",
        path="/open-apis/hire/v1/websites/:website_id/channels/:channel_id",
        scopes=('hire:site',),
        doc_url="https://open.feishu.cn/document/server-docs/hire-v1/get-candidates/website/update.md",
    ),
    "post_hire_v1_websites_by_website_id_deliveries_create_by_attachment": ApiSpec(
        title='根据简历附件创建招聘官网投递任务',
        method="POST",
        path="/open-apis/hire/v1/websites/:website_id/deliveries/create_by_attachment",
        scopes=('hire:site_application',),
        doc_url="https://open.feishu.cn/document/server-docs/hire-v1/get-candidates/website/create_by_attachment.md",
    ),
    "post_hire_v1_websites_by_website_id_deliveries_create_by_resume": ApiSpec(
        title='新建招聘官网投递',
        method="POST",
        path="/open-apis/hire/v1/websites/:website_id/deliveries/create_by_resume",
        scopes=('hire:site_application',),
        doc_url="https://open.feishu.cn/document/server-docs/hire-v1/get-candidates/website/create_by_resume.md",
    ),
    "get_hire_v1_websites_by_website_id_delivery_tasks_by_delivery_task_id": ApiSpec(
        title='获取招聘官网投递任务结果',
        method="GET",
        path="/open-apis/hire/v1/websites/:website_id/delivery_tasks/:delivery_task_id",
        scopes=('hire:site_application', 'hire:site_application:readonly',),
        doc_url="https://open.feishu.cn/document/server-docs/hire-v1/get-candidates/website/get-2.md",
    ),
    "get_hire_v1_websites_by_website_id_job_posts": ApiSpec(
        title='获取招聘官网下的职位广告列表',
        method="GET",
        path="/open-apis/hire/v1/websites/:website_id/job_posts",
        scopes=('hire:site_job_post:readonly',),
        doc_url="https://open.feishu.cn/document/server-docs/hire-v1/get-candidates/website/list-2.md",
    ),
    "get_hire_v1_websites_by_website_id_job_posts_by_job_post_id": ApiSpec(
        title='获取招聘官网下职位广告详情',
        method="GET",
        path="/open-apis/hire/v1/websites/:website_id/job_posts/:job_post_id",
        scopes=('hire:site_job_post:readonly',),
        doc_url="https://open.feishu.cn/document/server-docs/hire-v1/get-candidates/website/get.md",
    ),
    "post_hire_v1_websites_by_website_id_job_posts_search": ApiSpec(
        title='搜索招聘官网下的职位广告列表',
        method="POST",
        path="/open-apis/hire/v1/websites/:website_id/job_posts/search",
        scopes=('hire:site_job_post:readonly',),
        doc_url="https://open.feishu.cn/document/server-docs/hire-v1/get-candidates/website/search.md",
    ),
    "post_hire_v1_websites_by_website_id_site_users": ApiSpec(
        title='新建招聘官网用户',
        method="POST",
        path="/open-apis/hire/v1/websites/:website_id/site_users",
        scopes=('hire:site',),
        doc_url="https://open.feishu.cn/document/server-docs/hire-v1/get-candidates/website/create.md",
    ),
    "get_hire_v2_interview_records": ApiSpec(
        title='批量获取面试评价详细信息（新版）',
        method="GET",
        path="/open-apis/hire/v2/interview_records",
        scopes=('hire:interview', 'hire:interview:readonly',),
        doc_url="https://open.feishu.cn/document/hire-v1/candidate-management/delivery-process-management/interview/list-4.md",
    ),
    "get_hire_v2_interview_records_by_interview_record_id": ApiSpec(
        title='获取面试评价详细信息（新版）',
        method="GET",
        path="/open-apis/hire/v2/interview_records/:interview_record_id",
        scopes=('hire:interview', 'hire:interview:readonly',),
        doc_url="https://open.feishu.cn/document/hire-v1/candidate-management/delivery-process-management/interview/get-3.md",
    ),
    "get_hire_v2_talents_by_talent_id": ApiSpec(
        title='获取人才详情',
        method="GET",
        path="/open-apis/hire/v2/talents/:talent_id",
        scopes=('hire:talent', 'hire:talent:readonly',),
        doc_url="https://open.feishu.cn/document/server-docs/hire-v1/candidate-management/talent/get-2.md",
    ),
}


class HireEndpoints(EndpointGroup):
    module = "招聘"
    api_index = API_INDEX

    def post_hire_v1_advertisements_by_advertisement_id_publish(self, *, path_params=None, query=None, body=None):
        """发布职位广告 · POST /open-apis/hire/v1/advertisements/:advertisement_id/publish"""
        return self._call("post_hire_v1_advertisements_by_advertisement_id_publish", path_params=path_params, query=query, body=body)

    def get_hire_v1_agencies_by_agency_id(self, *, path_params=None, query=None, body=None):
        """获取猎头供应商信息 · GET /open-apis/hire/v1/agencies/:agency_id"""
        return self._call("get_hire_v1_agencies_by_agency_id", path_params=path_params, query=query, body=body)

    def post_hire_v1_agencies_batch_query(self, *, path_params=None, query=None, body=None):
        """搜索猎头供应商列表 · POST /open-apis/hire/v1/agencies/batch_query"""
        return self._call("post_hire_v1_agencies_batch_query", path_params=path_params, query=query, body=body)

    def post_hire_v1_agencies_get_agency_account(self, *, path_params=None, query=None, body=None):
        """查询猎头供应商下猎头列表 · POST /open-apis/hire/v1/agencies/get_agency_account"""
        return self._call("post_hire_v1_agencies_get_agency_account", path_params=path_params, query=query, body=body)

    def post_hire_v1_agencies_operate_agency_account(self, *, path_params=None, query=None, body=None):
        """禁用/取消禁用猎头 · POST /open-apis/hire/v1/agencies/operate_agency_account"""
        return self._call("post_hire_v1_agencies_operate_agency_account", path_params=path_params, query=query, body=body)

    def post_hire_v1_agencies_protect(self, *, path_params=None, query=None, body=None):
        """设置猎头保护期 · POST /open-apis/hire/v1/agencies/protect"""
        return self._call("post_hire_v1_agencies_protect", path_params=path_params, query=query, body=body)

    def post_hire_v1_agencies_protection_period_search(self, *, path_params=None, query=None, body=None):
        """查询猎头保护期信息 · POST /open-apis/hire/v1/agencies/protection_period/search"""
        return self._call("post_hire_v1_agencies_protection_period_search", path_params=path_params, query=query, body=body)

    def get_hire_v1_agencies_query(self, *, path_params=None, query=None, body=None):
        """查询猎头供应商信息 · GET /open-apis/hire/v1/agencies/query"""
        return self._call("get_hire_v1_agencies_query", path_params=path_params, query=query, body=body)

    def get_hire_v1_applications(self, *, path_params=None, query=None, body=None):
        """获取投递列表 · GET /open-apis/hire/v1/applications"""
        return self._call("get_hire_v1_applications", path_params=path_params, query=query, body=body)

    def post_hire_v1_applications(self, *, path_params=None, query=None, body=None):
        """创建投递 · POST /open-apis/hire/v1/applications"""
        return self._call("post_hire_v1_applications", path_params=path_params, query=query, body=body)

    def get_hire_v1_applications_by_application_id(self, *, path_params=None, query=None, body=None):
        """获取投递信息 · GET /open-apis/hire/v1/applications/:application_id"""
        return self._call("get_hire_v1_applications_by_application_id", path_params=path_params, query=query, body=body)

    def post_hire_v1_applications_by_application_id_cancel_onboard(self, *, path_params=None, query=None, body=None):
        """取消候选人入职 · POST /open-apis/hire/v1/applications/:application_id/cancel_onboard"""
        return self._call("post_hire_v1_applications_by_application_id_cancel_onboard", path_params=path_params, query=query, body=body)

    def get_hire_v1_applications_by_application_id_get_detail(self, *, path_params=None, query=None, body=None):
        """获取投递详情 · GET /open-apis/hire/v1/applications/:application_id/get_detail"""
        return self._call("get_hire_v1_applications_by_application_id_get_detail", path_params=path_params, query=query, body=body)

    def get_hire_v1_applications_by_application_id_offer(self, *, path_params=None, query=None, body=None):
        """获取 Offer 信息 · GET /open-apis/hire/v1/applications/:application_id/offer"""
        return self._call("get_hire_v1_applications_by_application_id_offer", path_params=path_params, query=query, body=body)

    def post_hire_v1_applications_by_application_id_recover(self, *, path_params=None, query=None, body=None):
        """恢复投递 · POST /open-apis/hire/v1/applications/:application_id/recover"""
        return self._call("post_hire_v1_applications_by_application_id_recover", path_params=path_params, query=query, body=body)

    def post_hire_v1_applications_by_application_id_terminate(self, *, path_params=None, query=None, body=None):
        """终止投递 · POST /open-apis/hire/v1/applications/:application_id/terminate"""
        return self._call("post_hire_v1_applications_by_application_id_terminate", path_params=path_params, query=query, body=body)

    def post_hire_v1_applications_by_application_id_transfer_onboard(self, *, path_params=None, query=None, body=None):
        """操作候选人入职 · POST /open-apis/hire/v1/applications/:application_id/transfer_onboard"""
        return self._call("post_hire_v1_applications_by_application_id_transfer_onboard", path_params=path_params, query=query, body=body)

    def post_hire_v1_applications_by_application_id_transfer_stage(self, *, path_params=None, query=None, body=None):
        """转移投递阶段 · POST /open-apis/hire/v1/applications/:application_id/transfer_stage"""
        return self._call("post_hire_v1_applications_by_application_id_transfer_stage", path_params=path_params, query=query, body=body)

    def post_hire_v1_applications_diversity_inclusions_search(self, *, path_params=None, query=None, body=None):
        """获取申请表附加信息 · POST /open-apis/hire/v1/applications/diversity_inclusions/search"""
        return self._call("post_hire_v1_applications_diversity_inclusions_search", path_params=path_params, query=query, body=body)

    def post_hire_v1_attachments(self, *, path_params=None, query=None, body=None):
        """创建附件 · POST /open-apis/hire/v1/attachments"""
        return self._call("post_hire_v1_attachments", path_params=path_params, query=query, body=body)

    def get_hire_v1_attachments_by_attachment_id(self, *, path_params=None, query=None, body=None):
        """获取附件信息 · GET /open-apis/hire/v1/attachments/:attachment_id"""
        return self._call("get_hire_v1_attachments_by_attachment_id", path_params=path_params, query=query, body=body)

    def get_hire_v1_attachments_by_attachment_id_preview(self, *, path_params=None, query=None, body=None):
        """获取附件 PDF 格式下载链接 · GET /open-apis/hire/v1/attachments/:attachment_id/preview"""
        return self._call("get_hire_v1_attachments_by_attachment_id_preview", path_params=path_params, query=query, body=body)

    def get_hire_v1_background_check_orders(self, *, path_params=None, query=None, body=None):
        """获取背调信息列表 · GET /open-apis/hire/v1/background_check_orders"""
        return self._call("get_hire_v1_background_check_orders", path_params=path_params, query=query, body=body)

    def post_hire_v1_background_check_orders_batch_query(self, *, path_params=None, query=None, body=None):
        """查询背调信息列表 · POST /open-apis/hire/v1/background_check_orders/batch_query"""
        return self._call("post_hire_v1_background_check_orders_batch_query", path_params=path_params, query=query, body=body)

    def post_hire_v1_eco_account_custom_fields(self, *, path_params=None, query=None, body=None):
        """创建账号自定义字段 · POST /open-apis/hire/v1/eco_account_custom_fields"""
        return self._call("post_hire_v1_eco_account_custom_fields", path_params=path_params, query=query, body=body)

    def post_hire_v1_eco_account_custom_fields_batch_delete(self, *, path_params=None, query=None, body=None):
        """删除账号自定义字段 · POST /open-apis/hire/v1/eco_account_custom_fields/batch_delete"""
        return self._call("post_hire_v1_eco_account_custom_fields_batch_delete", path_params=path_params, query=query, body=body)

    def patch_hire_v1_eco_account_custom_fields_batch_update(self, *, path_params=None, query=None, body=None):
        """更新账号自定义字段 · PATCH /open-apis/hire/v1/eco_account_custom_fields/batch_update"""
        return self._call("patch_hire_v1_eco_account_custom_fields_batch_update", path_params=path_params, query=query, body=body)

    def post_hire_v1_eco_background_check_custom_fields(self, *, path_params=None, query=None, body=None):
        """创建背调自定义字段 · POST /open-apis/hire/v1/eco_background_check_custom_fields"""
        return self._call("post_hire_v1_eco_background_check_custom_fields", path_params=path_params, query=query, body=body)

    def post_hire_v1_eco_background_check_custom_fields_batch_delete(self, *, path_params=None, query=None, body=None):
        """删除背调自定义字段 · POST /open-apis/hire/v1/eco_background_check_custom_fields/batch_delete"""
        return self._call("post_hire_v1_eco_background_check_custom_fields_batch_delete", path_params=path_params, query=query, body=body)

    def patch_hire_v1_eco_background_check_custom_fields_batch_update(self, *, path_params=None, query=None, body=None):
        """更新背调自定义字段 · PATCH /open-apis/hire/v1/eco_background_check_custom_fields/batch_update"""
        return self._call("patch_hire_v1_eco_background_check_custom_fields_batch_update", path_params=path_params, query=query, body=body)

    def post_hire_v1_eco_background_check_packages(self, *, path_params=None, query=None, body=None):
        """创建背调套餐和附加调查项 · POST /open-apis/hire/v1/eco_background_check_packages"""
        return self._call("post_hire_v1_eco_background_check_packages", path_params=path_params, query=query, body=body)

    def post_hire_v1_eco_background_check_packages_batch_delete(self, *, path_params=None, query=None, body=None):
        """删除背调套餐和附加调查项 · POST /open-apis/hire/v1/eco_background_check_packages/batch_delete"""
        return self._call("post_hire_v1_eco_background_check_packages_batch_delete", path_params=path_params, query=query, body=body)

    def patch_hire_v1_eco_background_check_packages_batch_update(self, *, path_params=None, query=None, body=None):
        """更新背调套餐和附加调查项 · PATCH /open-apis/hire/v1/eco_background_check_packages/batch_update"""
        return self._call("patch_hire_v1_eco_background_check_packages_batch_update", path_params=path_params, query=query, body=body)

    def post_hire_v1_eco_background_checks_cancel(self, *, path_params=None, query=None, body=None):
        """终止背调订单 · POST /open-apis/hire/v1/eco_background_checks/cancel"""
        return self._call("post_hire_v1_eco_background_checks_cancel", path_params=path_params, query=query, body=body)

    def post_hire_v1_eco_background_checks_update_progress(self, *, path_params=None, query=None, body=None):
        """更新背调订单进度 · POST /open-apis/hire/v1/eco_background_checks/update_progress"""
        return self._call("post_hire_v1_eco_background_checks_update_progress", path_params=path_params, query=query, body=body)

    def post_hire_v1_eco_background_checks_update_result(self, *, path_params=None, query=None, body=None):
        """回传背调订单的最终结果 · POST /open-apis/hire/v1/eco_background_checks/update_result"""
        return self._call("post_hire_v1_eco_background_checks_update_result", path_params=path_params, query=query, body=body)

    def post_hire_v1_eco_exam_papers(self, *, path_params=None, query=None, body=None):
        """创建试卷列表 · POST /open-apis/hire/v1/eco_exam_papers"""
        return self._call("post_hire_v1_eco_exam_papers", path_params=path_params, query=query, body=body)

    def post_hire_v1_eco_exam_papers_batch_delete(self, *, path_params=None, query=None, body=None):
        """删除试卷列表 · POST /open-apis/hire/v1/eco_exam_papers/batch_delete"""
        return self._call("post_hire_v1_eco_exam_papers_batch_delete", path_params=path_params, query=query, body=body)

    def patch_hire_v1_eco_exam_papers_batch_update(self, *, path_params=None, query=None, body=None):
        """更新试卷列表 · PATCH /open-apis/hire/v1/eco_exam_papers/batch_update"""
        return self._call("patch_hire_v1_eco_exam_papers_batch_update", path_params=path_params, query=query, body=body)

    def post_hire_v1_eco_exams_by_exam_id_login_info(self, *, path_params=None, query=None, body=None):
        """回传笔试安排结果 · POST /open-apis/hire/v1/eco_exams/:exam_id/login_info"""
        return self._call("post_hire_v1_eco_exams_by_exam_id_login_info", path_params=path_params, query=query, body=body)

    def post_hire_v1_eco_exams_by_exam_id_update_result(self, *, path_params=None, query=None, body=None):
        """回传笔试结果 · POST /open-apis/hire/v1/eco_exams/:exam_id/update_result"""
        return self._call("post_hire_v1_eco_exams_by_exam_id_update_result", path_params=path_params, query=query, body=body)

    def patch_hire_v1_ehr_import_tasks_by_ehr_import_task_id(self, *, path_params=None, query=None, body=None):
        """更新 e · PATCH /open-apis/hire/v1/ehr_import_tasks/:ehr_import_task_id"""
        return self._call("patch_hire_v1_ehr_import_tasks_by_ehr_import_task_id", path_params=path_params, query=query, body=body)

    def get_hire_v1_employees_by_employee_id(self, *, path_params=None, query=None, body=None):
        """通过员工 ID 获取入职信息 · GET /open-apis/hire/v1/employees/:employee_id"""
        return self._call("get_hire_v1_employees_by_employee_id", path_params=path_params, query=query, body=body)

    def patch_hire_v1_employees_by_employee_id(self, *, path_params=None, query=None, body=None):
        """更新员工状态 · PATCH /open-apis/hire/v1/employees/:employee_id"""
        return self._call("patch_hire_v1_employees_by_employee_id", path_params=path_params, query=query, body=body)

    def get_hire_v1_employees_get_by_application(self, *, path_params=None, query=None, body=None):
        """通过投递 ID 获取入职信息 · GET /open-apis/hire/v1/employees/get_by_application"""
        return self._call("get_hire_v1_employees_get_by_application", path_params=path_params, query=query, body=body)

    def get_hire_v1_evaluation_tasks(self, *, path_params=None, query=None, body=None):
        """获取简历评估任务列表 · GET /open-apis/hire/v1/evaluation_tasks"""
        return self._call("get_hire_v1_evaluation_tasks", path_params=path_params, query=query, body=body)

    def get_hire_v1_evaluations(self, *, path_params=None, query=None, body=None):
        """获取简历评估信息列表 · GET /open-apis/hire/v1/evaluations"""
        return self._call("get_hire_v1_evaluations", path_params=path_params, query=query, body=body)

    def get_hire_v1_exam_marking_tasks(self, *, path_params=None, query=None, body=None):
        """获取笔试阅卷任务列表 · GET /open-apis/hire/v1/exam_marking_tasks"""
        return self._call("get_hire_v1_exam_marking_tasks", path_params=path_params, query=query, body=body)

    def post_hire_v1_exams(self, *, path_params=None, query=None, body=None):
        """添加笔试结果 · POST /open-apis/hire/v1/exams"""
        return self._call("post_hire_v1_exams", path_params=path_params, query=query, body=body)

    def get_hire_v1_external_applications(self, *, path_params=None, query=None, body=None):
        """查询外部投递列表 · GET /open-apis/hire/v1/external_applications"""
        return self._call("get_hire_v1_external_applications", path_params=path_params, query=query, body=body)

    def post_hire_v1_external_applications(self, *, path_params=None, query=None, body=None):
        """创建外部投递 · POST /open-apis/hire/v1/external_applications"""
        return self._call("post_hire_v1_external_applications", path_params=path_params, query=query, body=body)

    def delete_hire_v1_external_applications_by_external_application_id(self, *, path_params=None, query=None, body=None):
        """删除外部投递 · DELETE /open-apis/hire/v1/external_applications/:external_application_id"""
        return self._call("delete_hire_v1_external_applications_by_external_application_id", path_params=path_params, query=query, body=body)

    def put_hire_v1_external_applications_by_external_application_id(self, *, path_params=None, query=None, body=None):
        """更新外部投递 · PUT /open-apis/hire/v1/external_applications/:external_application_id"""
        return self._call("put_hire_v1_external_applications_by_external_application_id", path_params=path_params, query=query, body=body)

    def post_hire_v1_external_background_checks(self, *, path_params=None, query=None, body=None):
        """创建外部背调 · POST /open-apis/hire/v1/external_background_checks"""
        return self._call("post_hire_v1_external_background_checks", path_params=path_params, query=query, body=body)

    def delete_hire_v1_external_background_checks_by_external_background_check_id(self, *, path_params=None, query=None, body=None):
        """删除外部背调 · DELETE /open-apis/hire/v1/external_background_checks/:external_background_check_id"""
        return self._call("delete_hire_v1_external_background_checks_by_external_background_check_id", path_params=path_params, query=query, body=body)

    def put_hire_v1_external_background_checks_by_external_background_check_id(self, *, path_params=None, query=None, body=None):
        """更新外部背调 · PUT /open-apis/hire/v1/external_background_checks/:external_background_check_id"""
        return self._call("put_hire_v1_external_background_checks_by_external_background_check_id", path_params=path_params, query=query, body=body)

    def post_hire_v1_external_background_checks_batch_query(self, *, path_params=None, query=None, body=None):
        """查询外部背调列表 · POST /open-apis/hire/v1/external_background_checks/batch_query"""
        return self._call("post_hire_v1_external_background_checks_batch_query", path_params=path_params, query=query, body=body)

    def post_hire_v1_external_interview_assessments(self, *, path_params=None, query=None, body=None):
        """创建外部面评 · POST /open-apis/hire/v1/external_interview_assessments"""
        return self._call("post_hire_v1_external_interview_assessments", path_params=path_params, query=query, body=body)

    def patch_hire_v1_external_interview_assessments_by_external_interview_assessment_id(self, *, path_params=None, query=None, body=None):
        """更新外部面评 · PATCH /open-apis/hire/v1/external_interview_assessments/:external_interview_assessment_id"""
        return self._call("patch_hire_v1_external_interview_assessments_by_external_interview_assessment_id", path_params=path_params, query=query, body=body)

    def post_hire_v1_external_interviews(self, *, path_params=None, query=None, body=None):
        """创建外部面试 · POST /open-apis/hire/v1/external_interviews"""
        return self._call("post_hire_v1_external_interviews", path_params=path_params, query=query, body=body)

    def delete_hire_v1_external_interviews_by_external_interview_id(self, *, path_params=None, query=None, body=None):
        """删除外部面试 · DELETE /open-apis/hire/v1/external_interviews/:external_interview_id"""
        return self._call("delete_hire_v1_external_interviews_by_external_interview_id", path_params=path_params, query=query, body=body)

    def put_hire_v1_external_interviews_by_external_interview_id(self, *, path_params=None, query=None, body=None):
        """更新外部面试 · PUT /open-apis/hire/v1/external_interviews/:external_interview_id"""
        return self._call("put_hire_v1_external_interviews_by_external_interview_id", path_params=path_params, query=query, body=body)

    def post_hire_v1_external_interviews_batch_query(self, *, path_params=None, query=None, body=None):
        """查询外部面试列表 · POST /open-apis/hire/v1/external_interviews/batch_query"""
        return self._call("post_hire_v1_external_interviews_batch_query", path_params=path_params, query=query, body=body)

    def post_hire_v1_external_offers(self, *, path_params=None, query=None, body=None):
        """创建外部 Offer · POST /open-apis/hire/v1/external_offers"""
        return self._call("post_hire_v1_external_offers", path_params=path_params, query=query, body=body)

    def delete_hire_v1_external_offers_by_external_offer_id(self, *, path_params=None, query=None, body=None):
        """删除外部 Offer · DELETE /open-apis/hire/v1/external_offers/:external_offer_id"""
        return self._call("delete_hire_v1_external_offers_by_external_offer_id", path_params=path_params, query=query, body=body)

    def put_hire_v1_external_offers_by_external_offer_id(self, *, path_params=None, query=None, body=None):
        """更新外部 Offer · PUT /open-apis/hire/v1/external_offers/:external_offer_id"""
        return self._call("put_hire_v1_external_offers_by_external_offer_id", path_params=path_params, query=query, body=body)

    def post_hire_v1_external_offers_batch_query(self, *, path_params=None, query=None, body=None):
        """查询外部 Offer 列表 · POST /open-apis/hire/v1/external_offers/batch_query"""
        return self._call("post_hire_v1_external_offers_batch_query", path_params=path_params, query=query, body=body)

    def post_hire_v1_external_referral_rewards(self, *, path_params=None, query=None, body=None):
        """导入外部内推奖励 · POST /open-apis/hire/v1/external_referral_rewards"""
        return self._call("post_hire_v1_external_referral_rewards", path_params=path_params, query=query, body=body)

    def delete_hire_v1_external_referral_rewards_by_external_referral_reward_id(self, *, path_params=None, query=None, body=None):
        """删除外部内推奖励 · DELETE /open-apis/hire/v1/external_referral_rewards/:external_referral_reward_id"""
        return self._call("delete_hire_v1_external_referral_rewards_by_external_referral_reward_id", path_params=path_params, query=query, body=body)

    def get_hire_v1_interview_feedback_forms(self, *, path_params=None, query=None, body=None):
        """获取面试评价表列表 · GET /open-apis/hire/v1/interview_feedback_forms"""
        return self._call("get_hire_v1_interview_feedback_forms", path_params=path_params, query=query, body=body)

    def get_hire_v1_interview_records(self, *, path_params=None, query=None, body=None):
        """批量获取面试评价详细信息 · GET /open-apis/hire/v1/interview_records"""
        return self._call("get_hire_v1_interview_records", path_params=path_params, query=query, body=body)

    def get_hire_v1_interview_records_by_interview_record_id(self, *, path_params=None, query=None, body=None):
        """获取面试评价详细信息 · GET /open-apis/hire/v1/interview_records/:interview_record_id"""
        return self._call("get_hire_v1_interview_records_by_interview_record_id", path_params=path_params, query=query, body=body)

    def get_hire_v1_interview_records_attachments(self, *, path_params=None, query=None, body=None):
        """获取面试记录附件 · GET /open-apis/hire/v1/interview_records/attachments"""
        return self._call("get_hire_v1_interview_records_attachments", path_params=path_params, query=query, body=body)

    def get_hire_v1_interview_registration_schemas(self, *, path_params=None, query=None, body=None):
        """获取面试登记表列表 · GET /open-apis/hire/v1/interview_registration_schemas"""
        return self._call("get_hire_v1_interview_registration_schemas", path_params=path_params, query=query, body=body)

    def get_hire_v1_interview_round_types(self, *, path_params=None, query=None, body=None):
        """获取面试轮次类型列表 · GET /open-apis/hire/v1/interview_round_types"""
        return self._call("get_hire_v1_interview_round_types", path_params=path_params, query=query, body=body)

    def get_hire_v1_interview_tasks(self, *, path_params=None, query=None, body=None):
        """获取面试任务列表 · GET /open-apis/hire/v1/interview_tasks"""
        return self._call("get_hire_v1_interview_tasks", path_params=path_params, query=query, body=body)

    def get_hire_v1_interviewers(self, *, path_params=None, query=None, body=None):
        """查询面试官信息列表 · GET /open-apis/hire/v1/interviewers"""
        return self._call("get_hire_v1_interviewers", path_params=path_params, query=query, body=body)

    def patch_hire_v1_interviewers_by_interviewer_id(self, *, path_params=None, query=None, body=None):
        """更新面试官信息 · PATCH /open-apis/hire/v1/interviewers/:interviewer_id"""
        return self._call("patch_hire_v1_interviewers_by_interviewer_id", path_params=path_params, query=query, body=body)

    def get_hire_v1_interviews(self, *, path_params=None, query=None, body=None):
        """获取面试信息 · GET /open-apis/hire/v1/interviews"""
        return self._call("get_hire_v1_interviews", path_params=path_params, query=query, body=body)

    def get_hire_v1_interviews_get_by_talent(self, *, path_params=None, query=None, body=None):
        """获取人才面试信息 · GET /open-apis/hire/v1/interviews/get_by_talent"""
        return self._call("get_hire_v1_interviews_get_by_talent", path_params=path_params, query=query, body=body)

    def get_hire_v1_job_functions(self, *, path_params=None, query=None, body=None):
        """获取职能分类列表 · GET /open-apis/hire/v1/job_functions"""
        return self._call("get_hire_v1_job_functions", path_params=path_params, query=query, body=body)

    def get_hire_v1_job_processes(self, *, path_params=None, query=None, body=None):
        """获取招聘流程信息 · GET /open-apis/hire/v1/job_processes"""
        return self._call("get_hire_v1_job_processes", path_params=path_params, query=query, body=body)

    def post_hire_v1_job_publish_records_search(self, *, path_params=None, query=None, body=None):
        """获取职位广告发布记录 · POST /open-apis/hire/v1/job_publish_records/search"""
        return self._call("post_hire_v1_job_publish_records_search", path_params=path_params, query=query, body=body)

    def get_hire_v1_job_requirement_schemas(self, *, path_params=None, query=None, body=None):
        """获取招聘需求模板列表 · GET /open-apis/hire/v1/job_requirement_schemas"""
        return self._call("get_hire_v1_job_requirement_schemas", path_params=path_params, query=query, body=body)

    def get_hire_v1_job_requirements(self, *, path_params=None, query=None, body=None):
        """获取招聘需求列表 · GET /open-apis/hire/v1/job_requirements"""
        return self._call("get_hire_v1_job_requirements", path_params=path_params, query=query, body=body)

    def post_hire_v1_job_requirements(self, *, path_params=None, query=None, body=None):
        """创建招聘需求 · POST /open-apis/hire/v1/job_requirements"""
        return self._call("post_hire_v1_job_requirements", path_params=path_params, query=query, body=body)

    def delete_hire_v1_job_requirements_by_job_requirement_id(self, *, path_params=None, query=None, body=None):
        """删除招聘需求 · DELETE /open-apis/hire/v1/job_requirements/:job_requirement_id"""
        return self._call("delete_hire_v1_job_requirements_by_job_requirement_id", path_params=path_params, query=query, body=body)

    def put_hire_v1_job_requirements_by_job_requirement_id(self, *, path_params=None, query=None, body=None):
        """更新招聘需求 · PUT /open-apis/hire/v1/job_requirements/:job_requirement_id"""
        return self._call("put_hire_v1_job_requirements_by_job_requirement_id", path_params=path_params, query=query, body=body)

    def post_hire_v1_job_requirements_search(self, *, path_params=None, query=None, body=None):
        """获取招聘需求信息 · POST /open-apis/hire/v1/job_requirements/search"""
        return self._call("post_hire_v1_job_requirements_search", path_params=path_params, query=query, body=body)

    def get_hire_v1_job_schemas(self, *, path_params=None, query=None, body=None):
        """获取职位模板 · GET /open-apis/hire/v1/job_schemas"""
        return self._call("get_hire_v1_job_schemas", path_params=path_params, query=query, body=body)

    def get_hire_v1_job_types(self, *, path_params=None, query=None, body=None):
        """获取职位类别列表 · GET /open-apis/hire/v1/job_types"""
        return self._call("get_hire_v1_job_types", path_params=path_params, query=query, body=body)

    def get_hire_v1_jobs(self, *, path_params=None, query=None, body=None):
        """获取职位列表 · GET /open-apis/hire/v1/jobs"""
        return self._call("get_hire_v1_jobs", path_params=path_params, query=query, body=body)

    def get_hire_v1_jobs_by_job_id(self, *, path_params=None, query=None, body=None):
        """获取职位信息 · GET /open-apis/hire/v1/jobs/:job_id"""
        return self._call("get_hire_v1_jobs_by_job_id", path_params=path_params, query=query, body=body)

    def post_hire_v1_jobs_by_job_id_close(self, *, path_params=None, query=None, body=None):
        """关闭职位 · POST /open-apis/hire/v1/jobs/:job_id/close"""
        return self._call("post_hire_v1_jobs_by_job_id_close", path_params=path_params, query=query, body=body)

    def post_hire_v1_jobs_by_job_id_combined_update(self, *, path_params=None, query=None, body=None):
        """更新职位 · POST /open-apis/hire/v1/jobs/:job_id/combined_update"""
        return self._call("post_hire_v1_jobs_by_job_id_combined_update", path_params=path_params, query=query, body=body)

    def get_hire_v1_jobs_by_job_id_config(self, *, path_params=None, query=None, body=None):
        """获取职位设置 · GET /open-apis/hire/v1/jobs/:job_id/config"""
        return self._call("get_hire_v1_jobs_by_job_id_config", path_params=path_params, query=query, body=body)

    def get_hire_v1_jobs_by_job_id_get_detail(self, *, path_params=None, query=None, body=None):
        """获取职位详情 · GET /open-apis/hire/v1/jobs/:job_id/get_detail"""
        return self._call("get_hire_v1_jobs_by_job_id_get_detail", path_params=path_params, query=query, body=body)

    def post_hire_v1_jobs_by_job_id_managers_batch_update(self, *, path_params=None, query=None, body=None):
        """更新职位相关人员 · POST /open-apis/hire/v1/jobs/:job_id/managers/batch_update"""
        return self._call("post_hire_v1_jobs_by_job_id_managers_batch_update", path_params=path_params, query=query, body=body)

    def post_hire_v1_jobs_by_job_id_open(self, *, path_params=None, query=None, body=None):
        """重启职位 · POST /open-apis/hire/v1/jobs/:job_id/open"""
        return self._call("post_hire_v1_jobs_by_job_id_open", path_params=path_params, query=query, body=body)

    def get_hire_v1_jobs_by_job_id_recruiter(self, *, path_params=None, query=None, body=None):
        """获取职位上的招聘人员信息 · GET /open-apis/hire/v1/jobs/:job_id/recruiter"""
        return self._call("get_hire_v1_jobs_by_job_id_recruiter", path_params=path_params, query=query, body=body)

    def post_hire_v1_jobs_by_job_id_update_config(self, *, path_params=None, query=None, body=None):
        """更新职位设置 · POST /open-apis/hire/v1/jobs/:job_id/update_config"""
        return self._call("post_hire_v1_jobs_by_job_id_update_config", path_params=path_params, query=query, body=body)

    def post_hire_v1_jobs_combined_create(self, *, path_params=None, query=None, body=None):
        """新建职位 · POST /open-apis/hire/v1/jobs/combined_create"""
        return self._call("post_hire_v1_jobs_combined_create", path_params=path_params, query=query, body=body)

    def get_hire_v1_locations(self, *, path_params=None, query=None, body=None):
        """获取地址列表 · GET /open-apis/hire/v1/locations"""
        return self._call("get_hire_v1_locations", path_params=path_params, query=query, body=body)

    def post_hire_v1_locations_query(self, *, path_params=None, query=None, body=None):
        """查询地点列表 · POST /open-apis/hire/v1/locations/query"""
        return self._call("post_hire_v1_locations_query", path_params=path_params, query=query, body=body)

    def get_hire_v1_minutes(self, *, path_params=None, query=None, body=None):
        """获取面试速记明细 · GET /open-apis/hire/v1/minutes"""
        return self._call("get_hire_v1_minutes", path_params=path_params, query=query, body=body)

    def get_hire_v1_notes(self, *, path_params=None, query=None, body=None):
        """获取备注列表 · GET /open-apis/hire/v1/notes"""
        return self._call("get_hire_v1_notes", path_params=path_params, query=query, body=body)

    def post_hire_v1_notes(self, *, path_params=None, query=None, body=None):
        """创建备注 · POST /open-apis/hire/v1/notes"""
        return self._call("post_hire_v1_notes", path_params=path_params, query=query, body=body)

    def delete_hire_v1_notes_by_note_id(self, *, path_params=None, query=None, body=None):
        """删除备注 · DELETE /open-apis/hire/v1/notes/:note_id"""
        return self._call("delete_hire_v1_notes_by_note_id", path_params=path_params, query=query, body=body)

    def get_hire_v1_notes_by_note_id(self, *, path_params=None, query=None, body=None):
        """获取备注 · GET /open-apis/hire/v1/notes/:note_id"""
        return self._call("get_hire_v1_notes_by_note_id", path_params=path_params, query=query, body=body)

    def patch_hire_v1_notes_by_note_id(self, *, path_params=None, query=None, body=None):
        """更新备注 · PATCH /open-apis/hire/v1/notes/:note_id"""
        return self._call("patch_hire_v1_notes_by_note_id", path_params=path_params, query=query, body=body)

    def get_hire_v1_offer_application_forms(self, *, path_params=None, query=None, body=None):
        """获取 Offer 申请表列表 · GET /open-apis/hire/v1/offer_application_forms"""
        return self._call("get_hire_v1_offer_application_forms", path_params=path_params, query=query, body=body)

    def get_hire_v1_offer_application_forms_by_offer_application_form_id(self, *, path_params=None, query=None, body=None):
        """获取 Offer 申请表信息 · GET /open-apis/hire/v1/offer_application_forms/:offer_application_form_id"""
        return self._call("get_hire_v1_offer_application_forms_by_offer_application_form_id", path_params=path_params, query=query, body=body)

    def get_hire_v1_offer_approval_templates(self, *, path_params=None, query=None, body=None):
        """获取 Offer 审批流列表 · GET /open-apis/hire/v1/offer_approval_templates"""
        return self._call("get_hire_v1_offer_approval_templates", path_params=path_params, query=query, body=body)

    def put_hire_v1_offer_custom_fields_by_offer_custom_field_id(self, *, path_params=None, query=None, body=None):
        """更新 Offer 申请表自定义字段 · PUT /open-apis/hire/v1/offer_custom_fields/:offer_custom_field_id"""
        return self._call("put_hire_v1_offer_custom_fields_by_offer_custom_field_id", path_params=path_params, query=query, body=body)

    def get_hire_v1_offers(self, *, path_params=None, query=None, body=None):
        """获取 Offer 列表 · GET /open-apis/hire/v1/offers"""
        return self._call("get_hire_v1_offers", path_params=path_params, query=query, body=body)

    def post_hire_v1_offers(self, *, path_params=None, query=None, body=None):
        """创建 Offer · POST /open-apis/hire/v1/offers"""
        return self._call("post_hire_v1_offers", path_params=path_params, query=query, body=body)

    def get_hire_v1_offers_by_offer_id(self, *, path_params=None, query=None, body=None):
        """获取 Offer 详情 · GET /open-apis/hire/v1/offers/:offer_id"""
        return self._call("get_hire_v1_offers_by_offer_id", path_params=path_params, query=query, body=body)

    def put_hire_v1_offers_by_offer_id(self, *, path_params=None, query=None, body=None):
        """更新 Offer 信息 · PUT /open-apis/hire/v1/offers/:offer_id"""
        return self._call("put_hire_v1_offers_by_offer_id", path_params=path_params, query=query, body=body)

    def post_hire_v1_offers_by_offer_id_intern_offer_status(self, *, path_params=None, query=None, body=None):
        """更新实习 Offer 入/离职状态 · POST /open-apis/hire/v1/offers/:offer_id/intern_offer_status"""
        return self._call("post_hire_v1_offers_by_offer_id_intern_offer_status", path_params=path_params, query=query, body=body)

    def patch_hire_v1_offers_by_offer_id_offer_status(self, *, path_params=None, query=None, body=None):
        """更新 Offer 状态 · PATCH /open-apis/hire/v1/offers/:offer_id/offer_status"""
        return self._call("patch_hire_v1_offers_by_offer_id_offer_status", path_params=path_params, query=query, body=body)

    def get_hire_v1_portal_apply_schemas(self, *, path_params=None, query=None, body=None):
        """获取申请表模板列表 · GET /open-apis/hire/v1/portal_apply_schemas"""
        return self._call("get_hire_v1_portal_apply_schemas", path_params=path_params, query=query, body=body)

    def get_hire_v1_questionnaires(self, *, path_params=None, query=None, body=None):
        """获取面试满意度问卷列表 · GET /open-apis/hire/v1/questionnaires"""
        return self._call("get_hire_v1_questionnaires", path_params=path_params, query=query, body=body)

    def post_hire_v1_referral_account(self, *, path_params=None, query=None, body=None):
        """注册内推账户 · POST /open-apis/hire/v1/referral_account"""
        return self._call("post_hire_v1_referral_account", path_params=path_params, query=query, body=body)

    def post_hire_v1_referral_account_by_referral_account_id_deactivate(self, *, path_params=None, query=None, body=None):
        """停用内推账户 · POST /open-apis/hire/v1/referral_account/:referral_account_id/deactivate"""
        return self._call("post_hire_v1_referral_account_by_referral_account_id_deactivate", path_params=path_params, query=query, body=body)

    def post_hire_v1_referral_account_by_referral_account_id_withdraw(self, *, path_params=None, query=None, body=None):
        """全额提取内推账户余额 · POST /open-apis/hire/v1/referral_account/:referral_account_id/withdraw"""
        return self._call("post_hire_v1_referral_account_by_referral_account_id_withdraw", path_params=path_params, query=query, body=body)

    def post_hire_v1_referral_account_enable(self, *, path_params=None, query=None, body=None):
        """启用内推账户 · POST /open-apis/hire/v1/referral_account/enable"""
        return self._call("post_hire_v1_referral_account_enable", path_params=path_params, query=query, body=body)

    def get_hire_v1_referral_account_get_account_assets(self, *, path_params=None, query=None, body=None):
        """查询内推账户 · GET /open-apis/hire/v1/referral_account/get_account_assets"""
        return self._call("get_hire_v1_referral_account_get_account_assets", path_params=path_params, query=query, body=body)

    def post_hire_v1_referral_account_reconciliation(self, *, path_params=None, query=None, body=None):
        """内推账户提现数据对账 · POST /open-apis/hire/v1/referral_account/reconciliation"""
        return self._call("post_hire_v1_referral_account_reconciliation", path_params=path_params, query=query, body=body)

    def get_hire_v1_referral_websites_job_posts(self, *, path_params=None, query=None, body=None):
        """获取内推官网下职位广告列表 · GET /open-apis/hire/v1/referral_websites/job_posts"""
        return self._call("get_hire_v1_referral_websites_job_posts", path_params=path_params, query=query, body=body)

    def get_hire_v1_referral_websites_job_posts_by_job_post_id(self, *, path_params=None, query=None, body=None):
        """获取内推官网下职位广告详情 · GET /open-apis/hire/v1/referral_websites/job_posts/:job_post_id"""
        return self._call("get_hire_v1_referral_websites_job_posts_by_job_post_id", path_params=path_params, query=query, body=body)

    def get_hire_v1_referrals_get_by_application(self, *, path_params=None, query=None, body=None):
        """获取内推信息 · GET /open-apis/hire/v1/referrals/get_by_application"""
        return self._call("get_hire_v1_referrals_get_by_application", path_params=path_params, query=query, body=body)

    def post_hire_v1_referrals_search(self, *, path_params=None, query=None, body=None):
        """查询人才内推信息 · POST /open-apis/hire/v1/referrals/search"""
        return self._call("post_hire_v1_referrals_search", path_params=path_params, query=query, body=body)

    def get_hire_v1_registration_schemas(self, *, path_params=None, query=None, body=None):
        """获取信息登记表列表 · GET /open-apis/hire/v1/registration_schemas"""
        return self._call("get_hire_v1_registration_schemas", path_params=path_params, query=query, body=body)

    def get_hire_v1_resume_sources(self, *, path_params=None, query=None, body=None):
        """获取简历来源列表 · GET /open-apis/hire/v1/resume_sources"""
        return self._call("get_hire_v1_resume_sources", path_params=path_params, query=query, body=body)

    def get_hire_v1_roles(self, *, path_params=None, query=None, body=None):
        """获取角色列表 · GET /open-apis/hire/v1/roles"""
        return self._call("get_hire_v1_roles", path_params=path_params, query=query, body=body)

    def get_hire_v1_roles_by_role_id(self, *, path_params=None, query=None, body=None):
        """获取角色详情 · GET /open-apis/hire/v1/roles/:role_id"""
        return self._call("get_hire_v1_roles_by_role_id", path_params=path_params, query=query, body=body)

    def get_hire_v1_subjects(self, *, path_params=None, query=None, body=None):
        """获取项目列表 · GET /open-apis/hire/v1/subjects"""
        return self._call("get_hire_v1_subjects", path_params=path_params, query=query, body=body)

    def post_hire_v1_talent_blocklist_change_talent_block(self, *, path_params=None, query=None, body=None):
        """加入/移除屏蔽名单 · POST /open-apis/hire/v1/talent_blocklist/change_talent_block"""
        return self._call("post_hire_v1_talent_blocklist_change_talent_block", path_params=path_params, query=query, body=body)

    def get_hire_v1_talent_folders(self, *, path_params=None, query=None, body=None):
        """获取人才文件夹列表 · GET /open-apis/hire/v1/talent_folders"""
        return self._call("get_hire_v1_talent_folders", path_params=path_params, query=query, body=body)

    def get_hire_v1_talent_objects_query(self, *, path_params=None, query=None, body=None):
        """获取人才字段 · GET /open-apis/hire/v1/talent_objects/query"""
        return self._call("get_hire_v1_talent_objects_query", path_params=path_params, query=query, body=body)

    def get_hire_v1_talent_pools(self, *, path_params=None, query=None, body=None):
        """获取人才库列表 · GET /open-apis/hire/v1/talent_pools/"""
        return self._call("get_hire_v1_talent_pools", path_params=path_params, query=query, body=body)

    def post_hire_v1_talent_pools_by_talent_pool_id_batch_change_talent_pool(self, *, path_params=None, query=None, body=None):
        """批量加入/移除人才库中人才 · POST /open-apis/hire/v1/talent_pools/:talent_pool_id/batch_change_talent_pool"""
        return self._call("post_hire_v1_talent_pools_by_talent_pool_id_batch_change_talent_pool", path_params=path_params, query=query, body=body)

    def post_hire_v1_talent_pools_by_talent_pool_id_talent_relationship(self, *, path_params=None, query=None, body=None):
        """将人才加入人才库 · POST /open-apis/hire/v1/talent_pools/:talent_pool_id/talent_relationship"""
        return self._call("post_hire_v1_talent_pools_by_talent_pool_id_talent_relationship", path_params=path_params, query=query, body=body)

    def get_hire_v1_talent_tags(self, *, path_params=None, query=None, body=None):
        """获取人才标签信息列表 · GET /open-apis/hire/v1/talent_tags"""
        return self._call("get_hire_v1_talent_tags", path_params=path_params, query=query, body=body)

    def get_hire_v1_talents(self, *, path_params=None, query=None, body=None):
        """获取人才列表 · GET /open-apis/hire/v1/talents"""
        return self._call("get_hire_v1_talents", path_params=path_params, query=query, body=body)

    def get_hire_v1_talents_by_talent_id(self, *, path_params=None, query=None, body=None):
        """获取人才信息 · GET /open-apis/hire/v1/talents/:talent_id"""
        return self._call("get_hire_v1_talents_by_talent_id", path_params=path_params, query=query, body=body)

    def post_hire_v1_talents_by_talent_id_external_info(self, *, path_params=None, query=None, body=None):
        """创建人才外部信息 · POST /open-apis/hire/v1/talents/:talent_id/external_info"""
        return self._call("post_hire_v1_talents_by_talent_id_external_info", path_params=path_params, query=query, body=body)

    def put_hire_v1_talents_by_talent_id_external_info(self, *, path_params=None, query=None, body=None):
        """更新人才外部信息 · PUT /open-apis/hire/v1/talents/:talent_id/external_info"""
        return self._call("put_hire_v1_talents_by_talent_id_external_info", path_params=path_params, query=query, body=body)

    def post_hire_v1_talents_by_talent_id_onboard_status(self, *, path_params=None, query=None, body=None):
        """更新人才在职状态 · POST /open-apis/hire/v1/talents/:talent_id/onboard_status"""
        return self._call("post_hire_v1_talents_by_talent_id_onboard_status", path_params=path_params, query=query, body=body)

    def post_hire_v1_talents_by_talent_id_tag(self, *, path_params=None, query=None, body=None):
        """操作人才标签 · POST /open-apis/hire/v1/talents/:talent_id/tag"""
        return self._call("post_hire_v1_talents_by_talent_id_tag", path_params=path_params, query=query, body=body)

    def post_hire_v1_talents_add_to_folder(self, *, path_params=None, query=None, body=None):
        """将人才加入指定文件夹 · POST /open-apis/hire/v1/talents/add_to_folder"""
        return self._call("post_hire_v1_talents_add_to_folder", path_params=path_params, query=query, body=body)

    def post_hire_v1_talents_batch_get_id(self, *, path_params=None, query=None, body=None):
        """批量获取人才ID · POST /open-apis/hire/v1/talents/batch_get_id"""
        return self._call("post_hire_v1_talents_batch_get_id", path_params=path_params, query=query, body=body)

    def post_hire_v1_talents_combined_create(self, *, path_params=None, query=None, body=None):
        """创建人才 · POST /open-apis/hire/v1/talents/combined_create"""
        return self._call("post_hire_v1_talents_combined_create", path_params=path_params, query=query, body=body)

    def post_hire_v1_talents_combined_update(self, *, path_params=None, query=None, body=None):
        """更新人才 · POST /open-apis/hire/v1/talents/combined_update"""
        return self._call("post_hire_v1_talents_combined_update", path_params=path_params, query=query, body=body)

    def post_hire_v1_talents_remove_to_folder(self, *, path_params=None, query=None, body=None):
        """将人才从指定文件夹移除 · POST /open-apis/hire/v1/talents/remove_to_folder"""
        return self._call("post_hire_v1_talents_remove_to_folder", path_params=path_params, query=query, body=body)

    def get_hire_v1_termination_reasons(self, *, path_params=None, query=None, body=None):
        """获取终止投递原因 · GET /open-apis/hire/v1/termination_reasons"""
        return self._call("get_hire_v1_termination_reasons", path_params=path_params, query=query, body=body)

    def post_hire_v1_tests_search(self, *, path_params=None, query=None, body=None):
        """获取笔试列表 · POST /open-apis/hire/v1/tests/search"""
        return self._call("post_hire_v1_tests_search", path_params=path_params, query=query, body=body)

    def get_hire_v1_todos(self, *, path_params=None, query=None, body=None):
        """批量获取待办事项 · GET /open-apis/hire/v1/todos"""
        return self._call("get_hire_v1_todos", path_params=path_params, query=query, body=body)

    def get_hire_v1_tripartite_agreements(self, *, path_params=None, query=None, body=None):
        """获取三方协议 · GET /open-apis/hire/v1/tripartite_agreements"""
        return self._call("get_hire_v1_tripartite_agreements", path_params=path_params, query=query, body=body)

    def post_hire_v1_tripartite_agreements(self, *, path_params=None, query=None, body=None):
        """创建三方协议 · POST /open-apis/hire/v1/tripartite_agreements"""
        return self._call("post_hire_v1_tripartite_agreements", path_params=path_params, query=query, body=body)

    def delete_hire_v1_tripartite_agreements_by_tripartite_agreement_id(self, *, path_params=None, query=None, body=None):
        """删除三方协议 · DELETE /open-apis/hire/v1/tripartite_agreements/:tripartite_agreement_id"""
        return self._call("delete_hire_v1_tripartite_agreements_by_tripartite_agreement_id", path_params=path_params, query=query, body=body)

    def put_hire_v1_tripartite_agreements_by_tripartite_agreement_id(self, *, path_params=None, query=None, body=None):
        """更新三方协议 · PUT /open-apis/hire/v1/tripartite_agreements/:tripartite_agreement_id"""
        return self._call("put_hire_v1_tripartite_agreements_by_tripartite_agreement_id", path_params=path_params, query=query, body=body)

    def get_hire_v1_user_roles(self, *, path_params=None, query=None, body=None):
        """获取用户角色列表 · GET /open-apis/hire/v1/user_roles"""
        return self._call("get_hire_v1_user_roles", path_params=path_params, query=query, body=body)

    def get_hire_v1_websites(self, *, path_params=None, query=None, body=None):
        """获取招聘官网列表 · GET /open-apis/hire/v1/websites"""
        return self._call("get_hire_v1_websites", path_params=path_params, query=query, body=body)

    def get_hire_v1_websites_by_website_id_channels(self, *, path_params=None, query=None, body=None):
        """获取招聘官网推广渠道列表 · GET /open-apis/hire/v1/websites/:website_id/channels"""
        return self._call("get_hire_v1_websites_by_website_id_channels", path_params=path_params, query=query, body=body)

    def post_hire_v1_websites_by_website_id_channels(self, *, path_params=None, query=None, body=None):
        """新建招聘官网推广渠道 · POST /open-apis/hire/v1/websites/:website_id/channels"""
        return self._call("post_hire_v1_websites_by_website_id_channels", path_params=path_params, query=query, body=body)

    def delete_hire_v1_websites_by_website_id_channels_by_channel_id(self, *, path_params=None, query=None, body=None):
        """删除招聘官网推广渠道 · DELETE /open-apis/hire/v1/websites/:website_id/channels/:channel_id"""
        return self._call("delete_hire_v1_websites_by_website_id_channels_by_channel_id", path_params=path_params, query=query, body=body)

    def put_hire_v1_websites_by_website_id_channels_by_channel_id(self, *, path_params=None, query=None, body=None):
        """更新招聘官网推广渠道 · PUT /open-apis/hire/v1/websites/:website_id/channels/:channel_id"""
        return self._call("put_hire_v1_websites_by_website_id_channels_by_channel_id", path_params=path_params, query=query, body=body)

    def post_hire_v1_websites_by_website_id_deliveries_create_by_attachment(self, *, path_params=None, query=None, body=None):
        """根据简历附件创建招聘官网投递任务 · POST /open-apis/hire/v1/websites/:website_id/deliveries/create_by_attachment"""
        return self._call("post_hire_v1_websites_by_website_id_deliveries_create_by_attachment", path_params=path_params, query=query, body=body)

    def post_hire_v1_websites_by_website_id_deliveries_create_by_resume(self, *, path_params=None, query=None, body=None):
        """新建招聘官网投递 · POST /open-apis/hire/v1/websites/:website_id/deliveries/create_by_resume"""
        return self._call("post_hire_v1_websites_by_website_id_deliveries_create_by_resume", path_params=path_params, query=query, body=body)

    def get_hire_v1_websites_by_website_id_delivery_tasks_by_delivery_task_id(self, *, path_params=None, query=None, body=None):
        """获取招聘官网投递任务结果 · GET /open-apis/hire/v1/websites/:website_id/delivery_tasks/:delivery_task_id"""
        return self._call("get_hire_v1_websites_by_website_id_delivery_tasks_by_delivery_task_id", path_params=path_params, query=query, body=body)

    def get_hire_v1_websites_by_website_id_job_posts(self, *, path_params=None, query=None, body=None):
        """获取招聘官网下的职位广告列表 · GET /open-apis/hire/v1/websites/:website_id/job_posts"""
        return self._call("get_hire_v1_websites_by_website_id_job_posts", path_params=path_params, query=query, body=body)

    def get_hire_v1_websites_by_website_id_job_posts_by_job_post_id(self, *, path_params=None, query=None, body=None):
        """获取招聘官网下职位广告详情 · GET /open-apis/hire/v1/websites/:website_id/job_posts/:job_post_id"""
        return self._call("get_hire_v1_websites_by_website_id_job_posts_by_job_post_id", path_params=path_params, query=query, body=body)

    def post_hire_v1_websites_by_website_id_job_posts_search(self, *, path_params=None, query=None, body=None):
        """搜索招聘官网下的职位广告列表 · POST /open-apis/hire/v1/websites/:website_id/job_posts/search"""
        return self._call("post_hire_v1_websites_by_website_id_job_posts_search", path_params=path_params, query=query, body=body)

    def post_hire_v1_websites_by_website_id_site_users(self, *, path_params=None, query=None, body=None):
        """新建招聘官网用户 · POST /open-apis/hire/v1/websites/:website_id/site_users"""
        return self._call("post_hire_v1_websites_by_website_id_site_users", path_params=path_params, query=query, body=body)

    def get_hire_v2_interview_records(self, *, path_params=None, query=None, body=None):
        """批量获取面试评价详细信息（新版） · GET /open-apis/hire/v2/interview_records"""
        return self._call("get_hire_v2_interview_records", path_params=path_params, query=query, body=body)

    def get_hire_v2_interview_records_by_interview_record_id(self, *, path_params=None, query=None, body=None):
        """获取面试评价详细信息（新版） · GET /open-apis/hire/v2/interview_records/:interview_record_id"""
        return self._call("get_hire_v2_interview_records_by_interview_record_id", path_params=path_params, query=query, body=body)

    def get_hire_v2_talents_by_talent_id(self, *, path_params=None, query=None, body=None):
        """获取人才详情 · GET /open-apis/hire/v2/talents/:talent_id"""
        return self._call("get_hire_v2_talents_by_talent_id", path_params=path_params, query=query, body=body)
