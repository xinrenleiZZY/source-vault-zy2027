"""飞书 · 组织架构 API 端点（自动生成，勿手工修改）。

来源：https://open.feishu.cn/document/server-docs/api-call-guide/server-api-list
"""

from __future__ import annotations

from ._base import ApiSpec, EndpointGroup


API_INDEX: dict[str, ApiSpec] = {
    "post_directory_v1_departments": ApiSpec(
        title='创建部门',
        method="POST",
        path="/open-apis/directory/v1/departments",
        scopes=('directory:department.create:write', 'directory:department:write',),
        doc_url="https://open.feishu.cn/document/directory-v1/department/create.md",
    ),
    "delete_directory_v1_departments_by_department_id": ApiSpec(
        title='删除部门',
        method="DELETE",
        path="/open-apis/directory/v1/departments/:department_id",
        scopes=('directory:department.delete:write', 'directory:department:write',),
        doc_url="https://open.feishu.cn/document/directory-v1/department/delete.md",
    ),
    "patch_directory_v1_departments_by_department_id": ApiSpec(
        title='更新部门',
        method="PATCH",
        path="/open-apis/directory/v1/departments/:department_id",
        scopes=('directory:department.update:write', 'directory:department:write',),
        doc_url="https://open.feishu.cn/document/directory-v1/department/patch.md",
    ),
    "post_directory_v1_departments_filter": ApiSpec(
        title='获取部门列表',
        method="POST",
        path="/open-apis/directory/v1/departments/filter",
        scopes=('directory:department:list',),
        doc_url="https://open.feishu.cn/document/directory-v1/department/filter.md",
    ),
    "post_directory_v1_departments_mget": ApiSpec(
        title='批量获取部门信息',
        method="POST",
        path="/open-apis/directory/v1/departments/mget",
        scopes=('directory:department:read',),
        doc_url="https://open.feishu.cn/document/directory-v1/department/mget.md",
    ),
    "post_directory_v1_departments_search": ApiSpec(
        title='搜索部门',
        method="POST",
        path="/open-apis/directory/v1/departments/search",
        scopes=('directory:department:search',),
        doc_url="https://open.feishu.cn/document/directory-v1/department/search.md",
    ),
    "post_directory_v1_employees": ApiSpec(
        title='创建员工',
        method="POST",
        path="/open-apis/directory/v1/employees",
        scopes=('directory:employee.create:write', 'directory:employee:write',),
        doc_url="https://open.feishu.cn/document/directory-v1/employee/create.md",
    ),
    "delete_directory_v1_employees_by_employee_id": ApiSpec(
        title='离职员工',
        method="DELETE",
        path="/open-apis/directory/v1/employees/:employee_id",
        scopes=('directory:employee.resign:write', 'directory:employee:write',),
        doc_url="https://open.feishu.cn/document/directory-v1/employee/delete.md",
    ),
    "patch_directory_v1_employees_by_employee_id": ApiSpec(
        title='更新员工信息',
        method="PATCH",
        path="/open-apis/directory/v1/employees/:employee_id",
        scopes=('directory:employee.update:write', 'directory:employee:write',),
        doc_url="https://open.feishu.cn/document/directory-v1/employee/patch.md",
    ),
    "patch_directory_v1_employees_by_employee_id_regular": ApiSpec(
        title='更新待离职成员为在职',
        method="PATCH",
        path="/open-apis/directory/v1/employees/:employee_id/regular",
        scopes=('directory:employee.to_be_resigned:write',),
        doc_url="https://open.feishu.cn/document/directory-v1/employee/regular.md",
    ),
    "post_directory_v1_employees_by_employee_id_resurrect": ApiSpec(
        title='恢复离职员工',
        method="POST",
        path="/open-apis/directory/v1/employees/:employee_id/resurrect",
        scopes=('directory:employee.resurrect:write', 'directory:employee:write',),
        doc_url="https://open.feishu.cn/document/directory-v1/employee/resurrect.md",
    ),
    "patch_directory_v1_employees_by_employee_id_to_be_resigned": ApiSpec(
        title='更新在职员工为待离职',
        method="PATCH",
        path="/open-apis/directory/v1/employees/:employee_id/to_be_resigned",
        scopes=('directory:employee.to_be_resigned:write',),
        doc_url="https://open.feishu.cn/document/directory-v1/employee/to_be_resigned.md",
    ),
    "post_directory_v1_employees_filter": ApiSpec(
        title='批量获取员工列表',
        method="POST",
        path="/open-apis/directory/v1/employees/filter",
        scopes=('directory:employee:list',),
        doc_url="https://open.feishu.cn/document/directory-v1/employee/filter.md",
    ),
    "post_directory_v1_employees_mget": ApiSpec(
        title='批量获取员工信息',
        method="POST",
        path="/open-apis/directory/v1/employees/mget",
        scopes=('directory:employee:read',),
        doc_url="https://open.feishu.cn/document/directory-v1/employee/mget.md",
    ),
    "post_directory_v1_employees_search": ApiSpec(
        title='搜索员工信息',
        method="POST",
        path="/open-apis/directory/v1/employees/search",
        scopes=('directory:employee:search',),
        doc_url="https://open.feishu.cn/document/directory-v1/employee/search.md",
    ),
}


class OrganizationEndpoints(EndpointGroup):
    module = "组织架构"
    api_index = API_INDEX

    def post_directory_v1_departments(self, *, path_params=None, query=None, body=None):
        """创建部门 · POST /open-apis/directory/v1/departments"""
        return self._call("post_directory_v1_departments", path_params=path_params, query=query, body=body)

    def delete_directory_v1_departments_by_department_id(self, *, path_params=None, query=None, body=None):
        """删除部门 · DELETE /open-apis/directory/v1/departments/:department_id"""
        return self._call("delete_directory_v1_departments_by_department_id", path_params=path_params, query=query, body=body)

    def patch_directory_v1_departments_by_department_id(self, *, path_params=None, query=None, body=None):
        """更新部门 · PATCH /open-apis/directory/v1/departments/:department_id"""
        return self._call("patch_directory_v1_departments_by_department_id", path_params=path_params, query=query, body=body)

    def post_directory_v1_departments_filter(self, *, path_params=None, query=None, body=None):
        """获取部门列表 · POST /open-apis/directory/v1/departments/filter"""
        return self._call("post_directory_v1_departments_filter", path_params=path_params, query=query, body=body)

    def post_directory_v1_departments_mget(self, *, path_params=None, query=None, body=None):
        """批量获取部门信息 · POST /open-apis/directory/v1/departments/mget"""
        return self._call("post_directory_v1_departments_mget", path_params=path_params, query=query, body=body)

    def post_directory_v1_departments_search(self, *, path_params=None, query=None, body=None):
        """搜索部门 · POST /open-apis/directory/v1/departments/search"""
        return self._call("post_directory_v1_departments_search", path_params=path_params, query=query, body=body)

    def post_directory_v1_employees(self, *, path_params=None, query=None, body=None):
        """创建员工 · POST /open-apis/directory/v1/employees"""
        return self._call("post_directory_v1_employees", path_params=path_params, query=query, body=body)

    def delete_directory_v1_employees_by_employee_id(self, *, path_params=None, query=None, body=None):
        """离职员工 · DELETE /open-apis/directory/v1/employees/:employee_id"""
        return self._call("delete_directory_v1_employees_by_employee_id", path_params=path_params, query=query, body=body)

    def patch_directory_v1_employees_by_employee_id(self, *, path_params=None, query=None, body=None):
        """更新员工信息 · PATCH /open-apis/directory/v1/employees/:employee_id"""
        return self._call("patch_directory_v1_employees_by_employee_id", path_params=path_params, query=query, body=body)

    def patch_directory_v1_employees_by_employee_id_regular(self, *, path_params=None, query=None, body=None):
        """更新待离职成员为在职 · PATCH /open-apis/directory/v1/employees/:employee_id/regular"""
        return self._call("patch_directory_v1_employees_by_employee_id_regular", path_params=path_params, query=query, body=body)

    def post_directory_v1_employees_by_employee_id_resurrect(self, *, path_params=None, query=None, body=None):
        """恢复离职员工 · POST /open-apis/directory/v1/employees/:employee_id/resurrect"""
        return self._call("post_directory_v1_employees_by_employee_id_resurrect", path_params=path_params, query=query, body=body)

    def patch_directory_v1_employees_by_employee_id_to_be_resigned(self, *, path_params=None, query=None, body=None):
        """更新在职员工为待离职 · PATCH /open-apis/directory/v1/employees/:employee_id/to_be_resigned"""
        return self._call("patch_directory_v1_employees_by_employee_id_to_be_resigned", path_params=path_params, query=query, body=body)

    def post_directory_v1_employees_filter(self, *, path_params=None, query=None, body=None):
        """批量获取员工列表 · POST /open-apis/directory/v1/employees/filter"""
        return self._call("post_directory_v1_employees_filter", path_params=path_params, query=query, body=body)

    def post_directory_v1_employees_mget(self, *, path_params=None, query=None, body=None):
        """批量获取员工信息 · POST /open-apis/directory/v1/employees/mget"""
        return self._call("post_directory_v1_employees_mget", path_params=path_params, query=query, body=body)

    def post_directory_v1_employees_search(self, *, path_params=None, query=None, body=None):
        """搜索员工信息 · POST /open-apis/directory/v1/employees/search"""
        return self._call("post_directory_v1_employees_search", path_params=path_params, query=query, body=body)
