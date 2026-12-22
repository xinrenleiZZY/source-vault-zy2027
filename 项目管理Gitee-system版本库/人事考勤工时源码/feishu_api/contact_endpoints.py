"""飞书 · 通讯录 API 端点（自动生成，勿手工修改）。

来源：https://open.feishu.cn/document/server-docs/api-call-guide/server-api-list
"""

from __future__ import annotations

from ._base import ApiSpec, EndpointGroup


API_INDEX: dict[str, ApiSpec] = {
    "get_contact_v3_custom_attrs": ApiSpec(
        title='获取企业自定义用户字段',
        method="GET",
        path="/open-apis/contact/v3/custom_attrs",
        scopes=('contact:contact.base:readonly',),
        doc_url="https://open.feishu.cn/document/server-docs/contact-v3/custom_attr/list.md",
    ),
    "post_contact_v3_departments": ApiSpec(
        title='创建部门',
        method="POST",
        path="/open-apis/contact/v3/departments",
        scopes=('contact:contact',),
        doc_url="https://open.feishu.cn/document/server-docs/contact-v3/department/create.md",
    ),
    "delete_contact_v3_departments_by_department_id": ApiSpec(
        title='删除部门',
        method="DELETE",
        path="/open-apis/contact/v3/departments/:department_id",
        scopes=('contact:contact',),
        doc_url="https://open.feishu.cn/document/server-docs/contact-v3/department/delete.md",
    ),
    "get_contact_v3_departments_by_department_id": ApiSpec(
        title='获取单个部门信息',
        method="GET",
        path="/open-apis/contact/v3/departments/:department_id",
        scopes=('contact:contact.base:readonly', 'contact:contact:access_as_app', 'contact:contact:readonly', 'contact:contact:readonly_as_app',),
        doc_url="https://open.feishu.cn/document/server-docs/contact-v3/department/get.md",
    ),
    "patch_contact_v3_departments_by_department_id": ApiSpec(
        title='修改部门部分信息',
        method="PATCH",
        path="/open-apis/contact/v3/departments/:department_id",
        scopes=('contact:contact',),
        doc_url="https://open.feishu.cn/document/server-docs/contact-v3/department/patch.md",
    ),
    "put_contact_v3_departments_by_department_id": ApiSpec(
        title='更新部门所有信息',
        method="PUT",
        path="/open-apis/contact/v3/departments/:department_id",
        scopes=('contact:contact',),
        doc_url="https://open.feishu.cn/document/server-docs/contact-v3/department/update.md",
    ),
    "get_contact_v3_departments_by_department_id_children": ApiSpec(
        title='获取子部门列表',
        method="GET",
        path="/open-apis/contact/v3/departments/:department_id/children",
        scopes=('contact:contact.base:readonly', 'contact:contact:access_as_app', 'contact:contact:readonly', 'contact:contact:readonly_as_app', 'contact:department.organize:readonly',),
        doc_url="https://open.feishu.cn/document/server-docs/contact-v3/department/children.md",
    ),
    "patch_contact_v3_departments_by_department_id_update_department_id": ApiSpec(
        title='更新部门 ID',
        method="PATCH",
        path="/open-apis/contact/v3/departments/:department_id/update_department_id",
        scopes=('contact:contact:update_department_id',),
        doc_url="https://open.feishu.cn/document/contact-v3/department/update_department_id.md",
    ),
    "get_contact_v3_departments_batch": ApiSpec(
        title='批量获取部门信息',
        method="GET",
        path="/open-apis/contact/v3/departments/batch",
        scopes=('contact:contact.base:readonly',),
        doc_url="https://open.feishu.cn/document/contact-v3/department/batch.md",
    ),
    "get_contact_v3_departments_parent": ApiSpec(
        title='获取父部门信息',
        method="GET",
        path="/open-apis/contact/v3/departments/parent",
        scopes=('contact:contact.base:readonly', 'contact:contact:access_as_app', 'contact:contact:readonly', 'contact:contact:readonly_as_app', 'contact:department.organize:readonly',),
        doc_url="https://open.feishu.cn/document/server-docs/contact-v3/department/parent.md",
    ),
    "post_contact_v3_departments_search": ApiSpec(
        title='搜索部门',
        method="POST",
        path="/open-apis/contact/v3/departments/search",
        scopes=('contact:contact.base:readonly', 'contact:contact:access_as_app', 'contact:contact:readonly_as_app', 'search:department:read',),
        doc_url="https://open.feishu.cn/document/server-docs/contact-v3/department/search.md",
    ),
    "post_contact_v3_departments_unbind_department_chat": ApiSpec(
        title='部门群转为普通群',
        method="POST",
        path="/open-apis/contact/v3/departments/unbind_department_chat",
        scopes=('contact:contact',),
        doc_url="https://open.feishu.cn/document/server-docs/contact-v3/department/unbind_department_chat.md",
    ),
    "get_contact_v3_employee_type_enums": ApiSpec(
        title='查询人员类型',
        method="GET",
        path="/open-apis/contact/v3/employee_type_enums",
        scopes=('contact:contact.base:readonly', 'contact:contact:access_as_app', 'contact:contact:readonly_as_app',),
        doc_url="https://open.feishu.cn/document/server-docs/contact-v3/employee_type_enum/list.md",
    ),
    "post_contact_v3_employee_type_enums": ApiSpec(
        title='新增人员类型',
        method="POST",
        path="/open-apis/contact/v3/employee_type_enums",
        scopes=('contact:contact',),
        doc_url="https://open.feishu.cn/document/server-docs/contact-v3/employee_type_enum/create.md",
    ),
    "delete_contact_v3_employee_type_enums_by_enum_id": ApiSpec(
        title='删除人员类型',
        method="DELETE",
        path="/open-apis/contact/v3/employee_type_enums/:enum_id",
        scopes=('contact:contact',),
        doc_url="https://open.feishu.cn/document/server-docs/contact-v3/employee_type_enum/delete.md",
    ),
    "put_contact_v3_employee_type_enums_by_enum_id": ApiSpec(
        title='更新人员类型',
        method="PUT",
        path="/open-apis/contact/v3/employee_type_enums/:enum_id",
        scopes=('contact:contact',),
        doc_url="https://open.feishu.cn/document/server-docs/contact-v3/employee_type_enum/update.md",
    ),
    "post_contact_v3_functional_roles": ApiSpec(
        title='创建角色',
        method="POST",
        path="/open-apis/contact/v3/functional_roles",
        scopes=('contact:functional_role',),
        doc_url="https://open.feishu.cn/document/server-docs/contact-v3/functional_role/create.md",
    ),
    "delete_contact_v3_functional_roles_by_role_id": ApiSpec(
        title='删除角色',
        method="DELETE",
        path="/open-apis/contact/v3/functional_roles/:role_id",
        scopes=('contact:functional_role',),
        doc_url="https://open.feishu.cn/document/server-docs/contact-v3/functional_role/delete.md",
    ),
    "put_contact_v3_functional_roles_by_role_id": ApiSpec(
        title='修改角色名称',
        method="PUT",
        path="/open-apis/contact/v3/functional_roles/:role_id",
        scopes=('contact:functional_role',),
        doc_url="https://open.feishu.cn/document/server-docs/contact-v3/functional_role/update.md",
    ),
    "get_contact_v3_functional_roles_by_role_id_members": ApiSpec(
        title='查询角色下的所有成员信息',
        method="GET",
        path="/open-apis/contact/v3/functional_roles/:role_id/members",
        scopes=('contact:functional_role', 'contact:functional_role:readonly',),
        doc_url="https://open.feishu.cn/document/server-docs/contact-v3/functional_role-member/list.md",
    ),
    "get_contact_v3_functional_roles_by_role_id_members_by_member_id": ApiSpec(
        title='查询角色下某个成员的管理范围',
        method="GET",
        path="/open-apis/contact/v3/functional_roles/:role_id/members/:member_id",
        scopes=('contact:functional_role', 'contact:functional_role:readonly',),
        doc_url="https://open.feishu.cn/document/server-docs/contact-v3/functional_role-member/get.md",
    ),
    "post_contact_v3_functional_roles_by_role_id_members_batch_create": ApiSpec(
        title='批量添加角色成员',
        method="POST",
        path="/open-apis/contact/v3/functional_roles/:role_id/members/batch_create",
        scopes=('contact:functional_role',),
        doc_url="https://open.feishu.cn/document/server-docs/contact-v3/functional_role-member/batch_create.md",
    ),
    "patch_contact_v3_functional_roles_by_role_id_members_batch_delete": ApiSpec(
        title='删除角色下的成员',
        method="PATCH",
        path="/open-apis/contact/v3/functional_roles/:role_id/members/batch_delete",
        scopes=('contact:functional_role',),
        doc_url="https://open.feishu.cn/document/server-docs/contact-v3/functional_role-member/batch_delete.md",
    ),
    "patch_contact_v3_functional_roles_by_role_id_members_scopes": ApiSpec(
        title='批量设置角色成员管理范围',
        method="PATCH",
        path="/open-apis/contact/v3/functional_roles/:role_id/members/scopes",
        scopes=('contact:functional_role',),
        doc_url="https://open.feishu.cn/document/server-docs/contact-v3/functional_role-member/scopes.md",
    ),
    "post_contact_v3_group": ApiSpec(
        title='创建用户组',
        method="POST",
        path="/open-apis/contact/v3/group",
        scopes=('contact:group',),
        doc_url="https://open.feishu.cn/document/server-docs/contact-v3/group/create.md",
    ),
    "delete_contact_v3_group_by_group_id": ApiSpec(
        title='删除用户组',
        method="DELETE",
        path="/open-apis/contact/v3/group/:group_id",
        scopes=('contact:group',),
        doc_url="https://open.feishu.cn/document/server-docs/contact-v3/group/delete.md",
    ),
    "get_contact_v3_group_by_group_id": ApiSpec(
        title='查询指定用户组',
        method="GET",
        path="/open-apis/contact/v3/group/:group_id",
        scopes=('contact:group:readonly',),
        doc_url="https://open.feishu.cn/document/server-docs/contact-v3/group/get.md",
    ),
    "patch_contact_v3_group_by_group_id": ApiSpec(
        title='更新用户组',
        method="PATCH",
        path="/open-apis/contact/v3/group/:group_id",
        scopes=('contact:group',),
        doc_url="https://open.feishu.cn/document/server-docs/contact-v3/group/patch.md",
    ),
    "post_contact_v3_group_by_group_id_member_add": ApiSpec(
        title='添加用户组成员',
        method="POST",
        path="/open-apis/contact/v3/group/:group_id/member/add",
        scopes=('contact:group',),
        doc_url="https://open.feishu.cn/document/server-docs/contact-v3/group-member/add.md",
    ),
    "post_contact_v3_group_by_group_id_member_batch_add": ApiSpec(
        title='批量添加用户组成员',
        method="POST",
        path="/open-apis/contact/v3/group/:group_id/member/batch_add",
        scopes=('contact:group',),
        doc_url="https://open.feishu.cn/document/server-docs/contact-v3/group-member/batch_add.md",
    ),
    "post_contact_v3_group_by_group_id_member_batch_remove": ApiSpec(
        title='批量移除用户组成员',
        method="POST",
        path="/open-apis/contact/v3/group/:group_id/member/batch_remove",
        scopes=('contact:group',),
        doc_url="https://open.feishu.cn/document/server-docs/contact-v3/group-member/batch_remove.md",
    ),
    "post_contact_v3_group_by_group_id_member_remove": ApiSpec(
        title='移除用户组成员',
        method="POST",
        path="/open-apis/contact/v3/group/:group_id/member/remove",
        scopes=('contact:group',),
        doc_url="https://open.feishu.cn/document/server-docs/contact-v3/group-member/remove.md",
    ),
    "get_contact_v3_group_by_group_id_member_simplelist": ApiSpec(
        title='查询用户组成员列表',
        method="GET",
        path="/open-apis/contact/v3/group/:group_id/member/simplelist",
        scopes=('contact:group:readonly',),
        doc_url="https://open.feishu.cn/document/server-docs/contact-v3/group-member/simplelist.md",
    ),
    "get_contact_v3_group_member_belong": ApiSpec(
        title='查询用户所属用户组',
        method="GET",
        path="/open-apis/contact/v3/group/member_belong",
        scopes=('contact:group:readonly',),
        doc_url="https://open.feishu.cn/document/server-docs/contact-v3/group/member_belong.md",
    ),
    "get_contact_v3_group_simplelist": ApiSpec(
        title='查询用户组列表',
        method="GET",
        path="/open-apis/contact/v3/group/simplelist",
        scopes=('contact:group:readonly',),
        doc_url="https://open.feishu.cn/document/server-docs/contact-v3/group/simplelist.md",
    ),
    "get_contact_v3_job_families": ApiSpec(
        title='获取租户序列列表',
        method="GET",
        path="/open-apis/contact/v3/job_families",
        scopes=('contact:contact:readonly_as_app', 'contact:job_family', 'contact:job_family:readonly',),
        doc_url="https://open.feishu.cn/document/server-docs/contact-v3/job_family/list.md",
    ),
    "post_contact_v3_job_families": ApiSpec(
        title='创建序列',
        method="POST",
        path="/open-apis/contact/v3/job_families",
        scopes=('contact:contact', 'contact:job_family',),
        doc_url="https://open.feishu.cn/document/server-docs/contact-v3/job_family/create.md",
    ),
    "delete_contact_v3_job_families_by_job_family_id": ApiSpec(
        title='删除序列',
        method="DELETE",
        path="/open-apis/contact/v3/job_families/:job_family_id",
        scopes=('contact:contact', 'contact:job_family',),
        doc_url="https://open.feishu.cn/document/server-docs/contact-v3/job_family/delete.md",
    ),
    "get_contact_v3_job_families_by_job_family_id": ApiSpec(
        title='获取单个序列信息',
        method="GET",
        path="/open-apis/contact/v3/job_families/:job_family_id",
        scopes=('contact:contact:readonly_as_app', 'contact:job_family', 'contact:job_family:readonly',),
        doc_url="https://open.feishu.cn/document/server-docs/contact-v3/job_family/get.md",
    ),
    "put_contact_v3_job_families_by_job_family_id": ApiSpec(
        title='更新序列',
        method="PUT",
        path="/open-apis/contact/v3/job_families/:job_family_id",
        scopes=('contact:contact', 'contact:job_family',),
        doc_url="https://open.feishu.cn/document/server-docs/contact-v3/job_family/update.md",
    ),
    "get_contact_v3_job_levels": ApiSpec(
        title='获取租户职级列表',
        method="GET",
        path="/open-apis/contact/v3/job_levels",
        scopes=('contact:contact:readonly_as_app', 'contact:job_level', 'contact:job_level:readonly',),
        doc_url="https://open.feishu.cn/document/server-docs/contact-v3/job_level/list.md",
    ),
    "post_contact_v3_job_levels": ApiSpec(
        title='创建职级',
        method="POST",
        path="/open-apis/contact/v3/job_levels",
        scopes=('contact:contact', 'contact:job_level',),
        doc_url="https://open.feishu.cn/document/server-docs/contact-v3/job_level/create.md",
    ),
    "delete_contact_v3_job_levels_by_job_level_id": ApiSpec(
        title='删除职级',
        method="DELETE",
        path="/open-apis/contact/v3/job_levels/:job_level_id",
        scopes=('contact:contact', 'contact:job_level',),
        doc_url="https://open.feishu.cn/document/server-docs/contact-v3/job_level/delete.md",
    ),
    "get_contact_v3_job_levels_by_job_level_id": ApiSpec(
        title='获取单个职级信息',
        method="GET",
        path="/open-apis/contact/v3/job_levels/:job_level_id",
        scopes=('contact:contact:readonly_as_app', 'contact:job_level', 'contact:job_level:readonly',),
        doc_url="https://open.feishu.cn/document/server-docs/contact-v3/job_level/get.md",
    ),
    "put_contact_v3_job_levels_by_job_level_id": ApiSpec(
        title='更新职级',
        method="PUT",
        path="/open-apis/contact/v3/job_levels/:job_level_id",
        scopes=('contact:contact', 'contact:job_level',),
        doc_url="https://open.feishu.cn/document/server-docs/contact-v3/job_level/update.md",
    ),
    "get_contact_v3_job_titles": ApiSpec(
        title='获取租户职务列表',
        method="GET",
        path="/open-apis/contact/v3/job_titles",
        scopes=('contact:contact:access_as_user', 'contact:contact:readonly_as_app', 'contact:job_title:readonly',),
        doc_url="https://open.feishu.cn/document/contact-v3/job_title/list.md",
    ),
    "get_contact_v3_job_titles_by_job_title_id": ApiSpec(
        title='获取单个职务信息',
        method="GET",
        path="/open-apis/contact/v3/job_titles/:job_title_id",
        scopes=('contact:contact:access_as_user', 'contact:contact:readonly_as_app', 'contact:job_title:readonly',),
        doc_url="https://open.feishu.cn/document/contact-v3/job_title/get.md",
    ),
    "get_contact_v3_scopes": ApiSpec(
        title='获取通讯录授权范围',
        method="GET",
        path="/open-apis/contact/v3/scopes",
        scopes=('contact:contact.base:readonly', 'contact:contact:access_as_app', 'contact:contact:readonly_as_app',),
        doc_url="https://open.feishu.cn/document/server-docs/contact-v3/scope/list.md",
    ),
    "get_contact_v3_unit": ApiSpec(
        title='获取单位列表',
        method="GET",
        path="/open-apis/contact/v3/unit",
        scopes=('contact:unit:readonly',),
        doc_url="https://open.feishu.cn/document/server-docs/contact-v3/unit/list.md",
    ),
    "post_contact_v3_unit": ApiSpec(
        title='创建单位',
        method="POST",
        path="/open-apis/contact/v3/unit",
        scopes=('contact:unit',),
        doc_url="https://open.feishu.cn/document/server-docs/contact-v3/unit/create.md",
    ),
    "delete_contact_v3_unit_by_unit_id": ApiSpec(
        title='删除单位',
        method="DELETE",
        path="/open-apis/contact/v3/unit/:unit_id",
        scopes=('contact:unit',),
        doc_url="https://open.feishu.cn/document/server-docs/contact-v3/unit/delete.md",
    ),
    "get_contact_v3_unit_by_unit_id": ApiSpec(
        title='获取单位信息',
        method="GET",
        path="/open-apis/contact/v3/unit/:unit_id",
        scopes=('contact:unit:readonly',),
        doc_url="https://open.feishu.cn/document/server-docs/contact-v3/unit/get.md",
    ),
    "patch_contact_v3_unit_by_unit_id": ApiSpec(
        title='修改单位信息',
        method="PATCH",
        path="/open-apis/contact/v3/unit/:unit_id",
        scopes=('contact:unit',),
        doc_url="https://open.feishu.cn/document/server-docs/contact-v3/unit/patch.md",
    ),
    "post_contact_v3_unit_bind_department": ApiSpec(
        title='建立部门与单位的绑定关系',
        method="POST",
        path="/open-apis/contact/v3/unit/bind_department",
        scopes=('contact:unit',),
        doc_url="https://open.feishu.cn/document/server-docs/contact-v3/unit/bind_department.md",
    ),
    "get_contact_v3_unit_list_department": ApiSpec(
        title='获取单位绑定的部门列表',
        method="GET",
        path="/open-apis/contact/v3/unit/list_department",
        scopes=('contact:unit:readonly',),
        doc_url="https://open.feishu.cn/document/server-docs/contact-v3/unit/list_department.md",
    ),
    "post_contact_v3_unit_unbind_department": ApiSpec(
        title='解除部门与单位的绑定关系',
        method="POST",
        path="/open-apis/contact/v3/unit/unbind_department",
        scopes=('contact:unit',),
        doc_url="https://open.feishu.cn/document/server-docs/contact-v3/unit/unbind_department.md",
    ),
    "post_contact_v3_users": ApiSpec(
        title='创建用户',
        method="POST",
        path="/open-apis/contact/v3/users",
        scopes=('contact:contact',),
        doc_url="https://open.feishu.cn/document/server-docs/contact-v3/user/create.md",
    ),
    "delete_contact_v3_users_by_user_id": ApiSpec(
        title='删除用户',
        method="DELETE",
        path="/open-apis/contact/v3/users/:user_id",
        scopes=('contact:contact',),
        doc_url="https://open.feishu.cn/document/server-docs/contact-v3/user/delete.md",
    ),
    "get_contact_v3_users_by_user_id": ApiSpec(
        title='获取单个用户信息',
        method="GET",
        path="/open-apis/contact/v3/users/:user_id",
        scopes=('contact:contact.base:readonly', 'contact:contact:access_as_app', 'contact:contact:readonly', 'contact:contact:readonly_as_app',),
        doc_url="https://open.feishu.cn/document/server-docs/contact-v3/user/get.md",
    ),
    "patch_contact_v3_users_by_user_id": ApiSpec(
        title='修改用户部分信息',
        method="PATCH",
        path="/open-apis/contact/v3/users/:user_id",
        scopes=('contact:contact', 'contact:user.base',),
        doc_url="https://open.feishu.cn/document/server-docs/contact-v3/user/patch.md",
    ),
    "post_contact_v3_users_by_user_id_resurrect": ApiSpec(
        title='恢复已删除用户',
        method="POST",
        path="/open-apis/contact/v3/users/:user_id/resurrect",
        scopes=('contact:contact',),
        doc_url="https://open.feishu.cn/document/server-docs/contact-v3/user/resurrect.md",
    ),
    "patch_contact_v3_users_by_user_id_update_user_id": ApiSpec(
        title='更新用户 ID',
        method="PATCH",
        path="/open-apis/contact/v3/users/:user_id/update_user_id",
        scopes=('contact:contact:update_user_id',),
        doc_url="https://open.feishu.cn/document/contact-v3/user/update_user_id.md",
    ),
    "get_contact_v3_users_batch": ApiSpec(
        title='批量获取用户信息',
        method="GET",
        path="/open-apis/contact/v3/users/batch",
        scopes=('contact:contact.base:readonly',),
        doc_url="https://open.feishu.cn/document/contact-v3/user/batch.md",
    ),
    "post_contact_v3_users_batch_get_id": ApiSpec(
        title='通过手机号或邮箱获取用户 ID',
        method="POST",
        path="/open-apis/contact/v3/users/batch_get_id",
        scopes=('contact:user.id:readonly',),
        doc_url="https://open.feishu.cn/document/server-docs/contact-v3/user/batch_get_id.md",
    ),
    "get_contact_v3_users_find_by_department": ApiSpec(
        title='获取部门直属用户列表',
        method="GET",
        path="/open-apis/contact/v3/users/find_by_department",
        scopes=('contact:contact.base:readonly', 'contact:contact:access_as_app', 'contact:contact:readonly', 'contact:contact:readonly_as_app', 'contact:department.organize:readonly',),
        doc_url="https://open.feishu.cn/document/server-docs/contact-v3/user/find_by_department.md",
    ),
    "get_contact_v3_work_cities": ApiSpec(
        title='获取租户工作城市列表',
        method="GET",
        path="/open-apis/contact/v3/work_cities",
        scopes=('contact:contact:access_as_user', 'contact:contact:readonly_as_app', 'contact:work_city:readonly',),
        doc_url="https://open.feishu.cn/document/contact-v3/work_city/list.md",
    ),
    "get_contact_v3_work_cities_by_work_city_id": ApiSpec(
        title='获取单个工作城市信息',
        method="GET",
        path="/open-apis/contact/v3/work_cities/:work_city_id",
        scopes=('contact:contact:access_as_user', 'contact:contact:readonly_as_app', 'contact:work_city:readonly',),
        doc_url="https://open.feishu.cn/document/contact-v3/work_city/get.md",
    ),
    "get_search_v1_user": ApiSpec(
        title='搜索用户',
        method="GET",
        path="/open-apis/search/v1/user",
        scopes=('contact:user:search',),
        doc_url="https://open.feishu.cn/document/server-docs/contact-v3/user/search-users.md",
    ),
}


class ContactEndpoints(EndpointGroup):
    module = "通讯录"
    api_index = API_INDEX

    def get_contact_v3_custom_attrs(self, *, path_params=None, query=None, body=None):
        """获取企业自定义用户字段 · GET /open-apis/contact/v3/custom_attrs"""
        return self._call("get_contact_v3_custom_attrs", path_params=path_params, query=query, body=body)

    def post_contact_v3_departments(self, *, path_params=None, query=None, body=None):
        """创建部门 · POST /open-apis/contact/v3/departments"""
        return self._call("post_contact_v3_departments", path_params=path_params, query=query, body=body)

    def delete_contact_v3_departments_by_department_id(self, *, path_params=None, query=None, body=None):
        """删除部门 · DELETE /open-apis/contact/v3/departments/:department_id"""
        return self._call("delete_contact_v3_departments_by_department_id", path_params=path_params, query=query, body=body)

    def get_contact_v3_departments_by_department_id(self, *, path_params=None, query=None, body=None):
        """获取单个部门信息 · GET /open-apis/contact/v3/departments/:department_id"""
        return self._call("get_contact_v3_departments_by_department_id", path_params=path_params, query=query, body=body)

    def patch_contact_v3_departments_by_department_id(self, *, path_params=None, query=None, body=None):
        """修改部门部分信息 · PATCH /open-apis/contact/v3/departments/:department_id"""
        return self._call("patch_contact_v3_departments_by_department_id", path_params=path_params, query=query, body=body)

    def put_contact_v3_departments_by_department_id(self, *, path_params=None, query=None, body=None):
        """更新部门所有信息 · PUT /open-apis/contact/v3/departments/:department_id"""
        return self._call("put_contact_v3_departments_by_department_id", path_params=path_params, query=query, body=body)

    def get_contact_v3_departments_by_department_id_children(self, *, path_params=None, query=None, body=None):
        """获取子部门列表 · GET /open-apis/contact/v3/departments/:department_id/children"""
        return self._call("get_contact_v3_departments_by_department_id_children", path_params=path_params, query=query, body=body)

    def patch_contact_v3_departments_by_department_id_update_department_id(self, *, path_params=None, query=None, body=None):
        """更新部门 ID · PATCH /open-apis/contact/v3/departments/:department_id/update_department_id"""
        return self._call("patch_contact_v3_departments_by_department_id_update_department_id", path_params=path_params, query=query, body=body)

    def get_contact_v3_departments_batch(self, *, path_params=None, query=None, body=None):
        """批量获取部门信息 · GET /open-apis/contact/v3/departments/batch"""
        return self._call("get_contact_v3_departments_batch", path_params=path_params, query=query, body=body)

    def get_contact_v3_departments_parent(self, *, path_params=None, query=None, body=None):
        """获取父部门信息 · GET /open-apis/contact/v3/departments/parent"""
        return self._call("get_contact_v3_departments_parent", path_params=path_params, query=query, body=body)

    def post_contact_v3_departments_search(self, *, path_params=None, query=None, body=None):
        """搜索部门 · POST /open-apis/contact/v3/departments/search"""
        return self._call("post_contact_v3_departments_search", path_params=path_params, query=query, body=body)

    def post_contact_v3_departments_unbind_department_chat(self, *, path_params=None, query=None, body=None):
        """部门群转为普通群 · POST /open-apis/contact/v3/departments/unbind_department_chat"""
        return self._call("post_contact_v3_departments_unbind_department_chat", path_params=path_params, query=query, body=body)

    def get_contact_v3_employee_type_enums(self, *, path_params=None, query=None, body=None):
        """查询人员类型 · GET /open-apis/contact/v3/employee_type_enums"""
        return self._call("get_contact_v3_employee_type_enums", path_params=path_params, query=query, body=body)

    def post_contact_v3_employee_type_enums(self, *, path_params=None, query=None, body=None):
        """新增人员类型 · POST /open-apis/contact/v3/employee_type_enums"""
        return self._call("post_contact_v3_employee_type_enums", path_params=path_params, query=query, body=body)

    def delete_contact_v3_employee_type_enums_by_enum_id(self, *, path_params=None, query=None, body=None):
        """删除人员类型 · DELETE /open-apis/contact/v3/employee_type_enums/:enum_id"""
        return self._call("delete_contact_v3_employee_type_enums_by_enum_id", path_params=path_params, query=query, body=body)

    def put_contact_v3_employee_type_enums_by_enum_id(self, *, path_params=None, query=None, body=None):
        """更新人员类型 · PUT /open-apis/contact/v3/employee_type_enums/:enum_id"""
        return self._call("put_contact_v3_employee_type_enums_by_enum_id", path_params=path_params, query=query, body=body)

    def post_contact_v3_functional_roles(self, *, path_params=None, query=None, body=None):
        """创建角色 · POST /open-apis/contact/v3/functional_roles"""
        return self._call("post_contact_v3_functional_roles", path_params=path_params, query=query, body=body)

    def delete_contact_v3_functional_roles_by_role_id(self, *, path_params=None, query=None, body=None):
        """删除角色 · DELETE /open-apis/contact/v3/functional_roles/:role_id"""
        return self._call("delete_contact_v3_functional_roles_by_role_id", path_params=path_params, query=query, body=body)

    def put_contact_v3_functional_roles_by_role_id(self, *, path_params=None, query=None, body=None):
        """修改角色名称 · PUT /open-apis/contact/v3/functional_roles/:role_id"""
        return self._call("put_contact_v3_functional_roles_by_role_id", path_params=path_params, query=query, body=body)

    def get_contact_v3_functional_roles_by_role_id_members(self, *, path_params=None, query=None, body=None):
        """查询角色下的所有成员信息 · GET /open-apis/contact/v3/functional_roles/:role_id/members"""
        return self._call("get_contact_v3_functional_roles_by_role_id_members", path_params=path_params, query=query, body=body)

    def get_contact_v3_functional_roles_by_role_id_members_by_member_id(self, *, path_params=None, query=None, body=None):
        """查询角色下某个成员的管理范围 · GET /open-apis/contact/v3/functional_roles/:role_id/members/:member_id"""
        return self._call("get_contact_v3_functional_roles_by_role_id_members_by_member_id", path_params=path_params, query=query, body=body)

    def post_contact_v3_functional_roles_by_role_id_members_batch_create(self, *, path_params=None, query=None, body=None):
        """批量添加角色成员 · POST /open-apis/contact/v3/functional_roles/:role_id/members/batch_create"""
        return self._call("post_contact_v3_functional_roles_by_role_id_members_batch_create", path_params=path_params, query=query, body=body)

    def patch_contact_v3_functional_roles_by_role_id_members_batch_delete(self, *, path_params=None, query=None, body=None):
        """删除角色下的成员 · PATCH /open-apis/contact/v3/functional_roles/:role_id/members/batch_delete"""
        return self._call("patch_contact_v3_functional_roles_by_role_id_members_batch_delete", path_params=path_params, query=query, body=body)

    def patch_contact_v3_functional_roles_by_role_id_members_scopes(self, *, path_params=None, query=None, body=None):
        """批量设置角色成员管理范围 · PATCH /open-apis/contact/v3/functional_roles/:role_id/members/scopes"""
        return self._call("patch_contact_v3_functional_roles_by_role_id_members_scopes", path_params=path_params, query=query, body=body)

    def post_contact_v3_group(self, *, path_params=None, query=None, body=None):
        """创建用户组 · POST /open-apis/contact/v3/group"""
        return self._call("post_contact_v3_group", path_params=path_params, query=query, body=body)

    def delete_contact_v3_group_by_group_id(self, *, path_params=None, query=None, body=None):
        """删除用户组 · DELETE /open-apis/contact/v3/group/:group_id"""
        return self._call("delete_contact_v3_group_by_group_id", path_params=path_params, query=query, body=body)

    def get_contact_v3_group_by_group_id(self, *, path_params=None, query=None, body=None):
        """查询指定用户组 · GET /open-apis/contact/v3/group/:group_id"""
        return self._call("get_contact_v3_group_by_group_id", path_params=path_params, query=query, body=body)

    def patch_contact_v3_group_by_group_id(self, *, path_params=None, query=None, body=None):
        """更新用户组 · PATCH /open-apis/contact/v3/group/:group_id"""
        return self._call("patch_contact_v3_group_by_group_id", path_params=path_params, query=query, body=body)

    def post_contact_v3_group_by_group_id_member_add(self, *, path_params=None, query=None, body=None):
        """添加用户组成员 · POST /open-apis/contact/v3/group/:group_id/member/add"""
        return self._call("post_contact_v3_group_by_group_id_member_add", path_params=path_params, query=query, body=body)

    def post_contact_v3_group_by_group_id_member_batch_add(self, *, path_params=None, query=None, body=None):
        """批量添加用户组成员 · POST /open-apis/contact/v3/group/:group_id/member/batch_add"""
        return self._call("post_contact_v3_group_by_group_id_member_batch_add", path_params=path_params, query=query, body=body)

    def post_contact_v3_group_by_group_id_member_batch_remove(self, *, path_params=None, query=None, body=None):
        """批量移除用户组成员 · POST /open-apis/contact/v3/group/:group_id/member/batch_remove"""
        return self._call("post_contact_v3_group_by_group_id_member_batch_remove", path_params=path_params, query=query, body=body)

    def post_contact_v3_group_by_group_id_member_remove(self, *, path_params=None, query=None, body=None):
        """移除用户组成员 · POST /open-apis/contact/v3/group/:group_id/member/remove"""
        return self._call("post_contact_v3_group_by_group_id_member_remove", path_params=path_params, query=query, body=body)

    def get_contact_v3_group_by_group_id_member_simplelist(self, *, path_params=None, query=None, body=None):
        """查询用户组成员列表 · GET /open-apis/contact/v3/group/:group_id/member/simplelist"""
        return self._call("get_contact_v3_group_by_group_id_member_simplelist", path_params=path_params, query=query, body=body)

    def get_contact_v3_group_member_belong(self, *, path_params=None, query=None, body=None):
        """查询用户所属用户组 · GET /open-apis/contact/v3/group/member_belong"""
        return self._call("get_contact_v3_group_member_belong", path_params=path_params, query=query, body=body)

    def get_contact_v3_group_simplelist(self, *, path_params=None, query=None, body=None):
        """查询用户组列表 · GET /open-apis/contact/v3/group/simplelist"""
        return self._call("get_contact_v3_group_simplelist", path_params=path_params, query=query, body=body)

    def get_contact_v3_job_families(self, *, path_params=None, query=None, body=None):
        """获取租户序列列表 · GET /open-apis/contact/v3/job_families"""
        return self._call("get_contact_v3_job_families", path_params=path_params, query=query, body=body)

    def post_contact_v3_job_families(self, *, path_params=None, query=None, body=None):
        """创建序列 · POST /open-apis/contact/v3/job_families"""
        return self._call("post_contact_v3_job_families", path_params=path_params, query=query, body=body)

    def delete_contact_v3_job_families_by_job_family_id(self, *, path_params=None, query=None, body=None):
        """删除序列 · DELETE /open-apis/contact/v3/job_families/:job_family_id"""
        return self._call("delete_contact_v3_job_families_by_job_family_id", path_params=path_params, query=query, body=body)

    def get_contact_v3_job_families_by_job_family_id(self, *, path_params=None, query=None, body=None):
        """获取单个序列信息 · GET /open-apis/contact/v3/job_families/:job_family_id"""
        return self._call("get_contact_v3_job_families_by_job_family_id", path_params=path_params, query=query, body=body)

    def put_contact_v3_job_families_by_job_family_id(self, *, path_params=None, query=None, body=None):
        """更新序列 · PUT /open-apis/contact/v3/job_families/:job_family_id"""
        return self._call("put_contact_v3_job_families_by_job_family_id", path_params=path_params, query=query, body=body)

    def get_contact_v3_job_levels(self, *, path_params=None, query=None, body=None):
        """获取租户职级列表 · GET /open-apis/contact/v3/job_levels"""
        return self._call("get_contact_v3_job_levels", path_params=path_params, query=query, body=body)

    def post_contact_v3_job_levels(self, *, path_params=None, query=None, body=None):
        """创建职级 · POST /open-apis/contact/v3/job_levels"""
        return self._call("post_contact_v3_job_levels", path_params=path_params, query=query, body=body)

    def delete_contact_v3_job_levels_by_job_level_id(self, *, path_params=None, query=None, body=None):
        """删除职级 · DELETE /open-apis/contact/v3/job_levels/:job_level_id"""
        return self._call("delete_contact_v3_job_levels_by_job_level_id", path_params=path_params, query=query, body=body)

    def get_contact_v3_job_levels_by_job_level_id(self, *, path_params=None, query=None, body=None):
        """获取单个职级信息 · GET /open-apis/contact/v3/job_levels/:job_level_id"""
        return self._call("get_contact_v3_job_levels_by_job_level_id", path_params=path_params, query=query, body=body)

    def put_contact_v3_job_levels_by_job_level_id(self, *, path_params=None, query=None, body=None):
        """更新职级 · PUT /open-apis/contact/v3/job_levels/:job_level_id"""
        return self._call("put_contact_v3_job_levels_by_job_level_id", path_params=path_params, query=query, body=body)

    def get_contact_v3_job_titles(self, *, path_params=None, query=None, body=None):
        """获取租户职务列表 · GET /open-apis/contact/v3/job_titles"""
        return self._call("get_contact_v3_job_titles", path_params=path_params, query=query, body=body)

    def get_contact_v3_job_titles_by_job_title_id(self, *, path_params=None, query=None, body=None):
        """获取单个职务信息 · GET /open-apis/contact/v3/job_titles/:job_title_id"""
        return self._call("get_contact_v3_job_titles_by_job_title_id", path_params=path_params, query=query, body=body)

    def get_contact_v3_scopes(self, *, path_params=None, query=None, body=None):
        """获取通讯录授权范围 · GET /open-apis/contact/v3/scopes"""
        return self._call("get_contact_v3_scopes", path_params=path_params, query=query, body=body)

    def get_contact_v3_unit(self, *, path_params=None, query=None, body=None):
        """获取单位列表 · GET /open-apis/contact/v3/unit"""
        return self._call("get_contact_v3_unit", path_params=path_params, query=query, body=body)

    def post_contact_v3_unit(self, *, path_params=None, query=None, body=None):
        """创建单位 · POST /open-apis/contact/v3/unit"""
        return self._call("post_contact_v3_unit", path_params=path_params, query=query, body=body)

    def delete_contact_v3_unit_by_unit_id(self, *, path_params=None, query=None, body=None):
        """删除单位 · DELETE /open-apis/contact/v3/unit/:unit_id"""
        return self._call("delete_contact_v3_unit_by_unit_id", path_params=path_params, query=query, body=body)

    def get_contact_v3_unit_by_unit_id(self, *, path_params=None, query=None, body=None):
        """获取单位信息 · GET /open-apis/contact/v3/unit/:unit_id"""
        return self._call("get_contact_v3_unit_by_unit_id", path_params=path_params, query=query, body=body)

    def patch_contact_v3_unit_by_unit_id(self, *, path_params=None, query=None, body=None):
        """修改单位信息 · PATCH /open-apis/contact/v3/unit/:unit_id"""
        return self._call("patch_contact_v3_unit_by_unit_id", path_params=path_params, query=query, body=body)

    def post_contact_v3_unit_bind_department(self, *, path_params=None, query=None, body=None):
        """建立部门与单位的绑定关系 · POST /open-apis/contact/v3/unit/bind_department"""
        return self._call("post_contact_v3_unit_bind_department", path_params=path_params, query=query, body=body)

    def get_contact_v3_unit_list_department(self, *, path_params=None, query=None, body=None):
        """获取单位绑定的部门列表 · GET /open-apis/contact/v3/unit/list_department"""
        return self._call("get_contact_v3_unit_list_department", path_params=path_params, query=query, body=body)

    def post_contact_v3_unit_unbind_department(self, *, path_params=None, query=None, body=None):
        """解除部门与单位的绑定关系 · POST /open-apis/contact/v3/unit/unbind_department"""
        return self._call("post_contact_v3_unit_unbind_department", path_params=path_params, query=query, body=body)

    def post_contact_v3_users(self, *, path_params=None, query=None, body=None):
        """创建用户 · POST /open-apis/contact/v3/users"""
        return self._call("post_contact_v3_users", path_params=path_params, query=query, body=body)

    def delete_contact_v3_users_by_user_id(self, *, path_params=None, query=None, body=None):
        """删除用户 · DELETE /open-apis/contact/v3/users/:user_id"""
        return self._call("delete_contact_v3_users_by_user_id", path_params=path_params, query=query, body=body)

    def get_contact_v3_users_by_user_id(self, *, path_params=None, query=None, body=None):
        """获取单个用户信息 · GET /open-apis/contact/v3/users/:user_id"""
        return self._call("get_contact_v3_users_by_user_id", path_params=path_params, query=query, body=body)

    def patch_contact_v3_users_by_user_id(self, *, path_params=None, query=None, body=None):
        """修改用户部分信息 · PATCH /open-apis/contact/v3/users/:user_id"""
        return self._call("patch_contact_v3_users_by_user_id", path_params=path_params, query=query, body=body)

    def post_contact_v3_users_by_user_id_resurrect(self, *, path_params=None, query=None, body=None):
        """恢复已删除用户 · POST /open-apis/contact/v3/users/:user_id/resurrect"""
        return self._call("post_contact_v3_users_by_user_id_resurrect", path_params=path_params, query=query, body=body)

    def patch_contact_v3_users_by_user_id_update_user_id(self, *, path_params=None, query=None, body=None):
        """更新用户 ID · PATCH /open-apis/contact/v3/users/:user_id/update_user_id"""
        return self._call("patch_contact_v3_users_by_user_id_update_user_id", path_params=path_params, query=query, body=body)

    def get_contact_v3_users_batch(self, *, path_params=None, query=None, body=None):
        """批量获取用户信息 · GET /open-apis/contact/v3/users/batch"""
        return self._call("get_contact_v3_users_batch", path_params=path_params, query=query, body=body)

    def post_contact_v3_users_batch_get_id(self, *, path_params=None, query=None, body=None):
        """通过手机号或邮箱获取用户 ID · POST /open-apis/contact/v3/users/batch_get_id"""
        return self._call("post_contact_v3_users_batch_get_id", path_params=path_params, query=query, body=body)

    def get_contact_v3_users_find_by_department(self, *, path_params=None, query=None, body=None):
        """获取部门直属用户列表 · GET /open-apis/contact/v3/users/find_by_department"""
        return self._call("get_contact_v3_users_find_by_department", path_params=path_params, query=query, body=body)

    def get_contact_v3_work_cities(self, *, path_params=None, query=None, body=None):
        """获取租户工作城市列表 · GET /open-apis/contact/v3/work_cities"""
        return self._call("get_contact_v3_work_cities", path_params=path_params, query=query, body=body)

    def get_contact_v3_work_cities_by_work_city_id(self, *, path_params=None, query=None, body=None):
        """获取单个工作城市信息 · GET /open-apis/contact/v3/work_cities/:work_city_id"""
        return self._call("get_contact_v3_work_cities_by_work_city_id", path_params=path_params, query=query, body=body)

    def get_search_v1_user(self, *, path_params=None, query=None, body=None):
        """搜索用户 · GET /open-apis/search/v1/user"""
        return self._call("get_search_v1_user", path_params=path_params, query=query, body=body)
