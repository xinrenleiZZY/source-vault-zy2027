"""SQLAlchemy models for the phase-1 IAM schema.

These models intentionally do not define ORM relationships.  The compatibility
layer needs to address legacy tables explicitly, and explicit queries make the
tenant/legacy mapping easier to audit.
"""
from __future__ import annotations

from sqlalchemy import (
    BigInteger,
    Boolean,
    Column,
    DateTime,
    ForeignKey,
    Integer,
    String,
    Text,
    func,
)
from sqlalchemy.dialects.postgresql import JSONB

from app.database import Base


class IAMTenant(Base):
    __tablename__ = "iam_tenant"

    id = Column(BigInteger, primary_key=True)
    tenant_id = Column(BigInteger, nullable=False)
    created_at = Column(DateTime(timezone=True), server_default=func.now(), nullable=False)
    created_by = Column(BigInteger)
    updated_at = Column(DateTime(timezone=True), server_default=func.now(), nullable=False)
    updated_by = Column(BigInteger)
    deleted_at = Column(DateTime(timezone=True))
    version = Column(Integer, nullable=False, default=0)
    code = Column(String(32), nullable=False)
    name = Column(String(100), nullable=False)
    short_name = Column(String(50))
    tenant_type = Column(String(32), nullable=False, default="group")
    parent_tenant_id = Column(BigInteger)
    domain = Column(String(200))
    logo_url = Column(String(1000))
    locale = Column(String(16), nullable=False, default="zh-CN")
    time_zone = Column(String(64), nullable=False, default="Asia/Shanghai")
    max_user_count = Column(Integer)
    expire_at = Column(DateTime(timezone=True))
    status = Column(String(32), nullable=False, default="active")
    remark = Column(String(500))


class IAMUser(Base):
    __tablename__ = "iam_user"

    id = Column(BigInteger, primary_key=True)
    tenant_id = Column(BigInteger, nullable=False, default=0)
    created_at = Column(DateTime(timezone=True), server_default=func.now(), nullable=False)
    created_by = Column(BigInteger)
    updated_at = Column(DateTime(timezone=True), server_default=func.now(), nullable=False)
    updated_by = Column(BigInteger)
    deleted_at = Column(DateTime(timezone=True))
    version = Column(Integer, nullable=False, default=0)
    username = Column(String(64), nullable=False)
    display_name = Column(String(100))
    email = Column(String(200))
    legacy_user_id = Column(BigInteger)
    user_type = Column(String(32), nullable=False, default="person")
    avatar_url = Column(String(1000))
    locale = Column(String(16), nullable=False, default="zh-CN")
    time_zone = Column(String(64), nullable=False, default="Asia/Shanghai")
    status = Column(String(32), nullable=False, default="active")
    is_platform_admin = Column(Boolean, nullable=False, default=False)
    password_hash = Column(String(255), nullable=False)
    password_alg = Column(String(32), nullable=False, default="bcrypt")
    password_changed_at = Column(
        DateTime(timezone=True), server_default=func.now(), nullable=False
    )
    password_expires_at = Column(DateTime(timezone=True))
    must_change_password = Column(Boolean, nullable=False, default=False)
    last_login_at = Column(DateTime(timezone=True))
    last_login_ip = Column(String(64))
    remark = Column(String(500))


class IAMUserTenant(Base):
    __tablename__ = "iam_user_tenant"

    id = Column(BigInteger, primary_key=True)
    tenant_id = Column(BigInteger, ForeignKey("iam_tenant.id"), nullable=False)
    created_at = Column(DateTime(timezone=True), server_default=func.now(), nullable=False)
    created_by = Column(BigInteger)
    updated_at = Column(DateTime(timezone=True), server_default=func.now(), nullable=False)
    updated_by = Column(BigInteger)
    deleted_at = Column(DateTime(timezone=True))
    version = Column(Integer, nullable=False, default=0)
    user_id = Column(BigInteger, ForeignKey("iam_user.id"), nullable=False)
    membership_type = Column(String(32), nullable=False, default="employee")
    employee_id = Column(BigInteger)
    primary_org_id = Column(BigInteger)
    is_default = Column(Boolean, nullable=False, default=False)
    perm_version = Column(Integer, nullable=False, default=1)
    status = Column(String(32), nullable=False, default="active")
    source = Column(String(32), nullable=False, default="manual")
    joined_at = Column(DateTime(timezone=True), server_default=func.now(), nullable=False)
    left_at = Column(DateTime(timezone=True))
    last_access_at = Column(DateTime(timezone=True))
    remark = Column(String(500))


class IAMRole(Base):
    __tablename__ = "iam_role"

    id = Column(BigInteger, primary_key=True)
    tenant_id = Column(BigInteger, ForeignKey("iam_tenant.id"), nullable=False)
    created_at = Column(DateTime(timezone=True), server_default=func.now(), nullable=False)
    created_by = Column(BigInteger)
    updated_at = Column(DateTime(timezone=True), server_default=func.now(), nullable=False)
    updated_by = Column(BigInteger)
    deleted_at = Column(DateTime(timezone=True))
    version = Column(Integer, nullable=False, default=0)
    role_code = Column(String(64), nullable=False)
    role_name = Column(String(100), nullable=False)
    legacy_role_id = Column(BigInteger)
    role_type = Column(String(32), nullable=False, default="custom")
    scope_level = Column(String(32), nullable=False, default="tenant")
    is_system = Column(Boolean, nullable=False, default=False)
    is_assignable = Column(Boolean, nullable=False, default=True)
    sort_order = Column(Integer, nullable=False, default=0)
    status = Column(String(32), nullable=False, default="enabled")
    description = Column(String(500))
    remark = Column(String(500))


class IAMPermission(Base):
    __tablename__ = "iam_permission"

    id = Column(BigInteger, primary_key=True)
    tenant_id = Column(BigInteger, nullable=False, default=0)
    created_at = Column(DateTime(timezone=True), server_default=func.now(), nullable=False)
    created_by = Column(BigInteger)
    updated_at = Column(DateTime(timezone=True), server_default=func.now(), nullable=False)
    updated_by = Column(BigInteger)
    deleted_at = Column(DateTime(timezone=True))
    version = Column(Integer, nullable=False, default=0)
    parent_id = Column(BigInteger, ForeignKey("iam_permission.id"))
    code = Column(String(128), nullable=False)
    perm_name = Column(String(100), nullable=False)
    perm_type = Column(String(32), nullable=False, default="api")
    module_code = Column(String(64), nullable=False, default="")
    resource_code = Column(String(64), nullable=False, default="")
    action_code = Column(String(32), nullable=False, default="")
    http_method = Column(String(16))
    path_pattern = Column(String(200))
    perm_level = Column(Integer, nullable=False, default=1)
    ancestors = Column(String(1000), nullable=False, default="/")
    is_wildcard = Column(Boolean, nullable=False, default=False)
    is_system = Column(Boolean, nullable=False, default=False)
    field_mask = Column(JSONB, nullable=False, default=dict)
    sort_order = Column(Integer, nullable=False, default=0)
    status = Column(String(32), nullable=False, default="enabled")
    description = Column(String(500))


class IAMRolePermission(Base):
    __tablename__ = "iam_role_permission"

    id = Column(BigInteger, primary_key=True)
    tenant_id = Column(BigInteger, ForeignKey("iam_tenant.id"), nullable=False)
    created_at = Column(DateTime(timezone=True), server_default=func.now(), nullable=False)
    created_by = Column(BigInteger)
    updated_at = Column(DateTime(timezone=True), server_default=func.now(), nullable=False)
    updated_by = Column(BigInteger)
    deleted_at = Column(DateTime(timezone=True))
    version = Column(Integer, nullable=False, default=0)
    role_id = Column(BigInteger, ForeignKey("iam_role.id"), nullable=False)
    permission_id = Column(BigInteger, ForeignKey("iam_permission.id"), nullable=False)
    effect = Column(String(16), nullable=False, default="allow")
    granted_at = Column(DateTime(timezone=True), server_default=func.now(), nullable=False)
    granted_by = Column(BigInteger)
    remark = Column(String(500))


class IAMUserRole(Base):
    __tablename__ = "iam_user_role"

    id = Column(BigInteger, primary_key=True)
    tenant_id = Column(BigInteger, ForeignKey("iam_tenant.id"), nullable=False)
    created_at = Column(DateTime(timezone=True), server_default=func.now(), nullable=False)
    created_by = Column(BigInteger)
    updated_at = Column(DateTime(timezone=True), server_default=func.now(), nullable=False)
    updated_by = Column(BigInteger)
    deleted_at = Column(DateTime(timezone=True))
    version = Column(Integer, nullable=False, default=0)
    user_id = Column(BigInteger, ForeignKey("iam_user.id"), nullable=False)
    role_id = Column(BigInteger, ForeignKey("iam_role.id"), nullable=False)
    effective_from = Column(DateTime(timezone=True), server_default=func.now(), nullable=False)
    effective_to = Column(DateTime(timezone=True))
    grant_source = Column(String(32), nullable=False, default="manual")
    grant_reason = Column(String(500))
    granted_by = Column(BigInteger)
    granted_at = Column(DateTime(timezone=True), server_default=func.now(), nullable=False)
    status = Column(String(32), nullable=False, default="active")
    remark = Column(String(500))


class IAMLoginLog(Base):
    __tablename__ = "iam_login_log"

    id = Column(BigInteger, primary_key=True)
    tenant_id = Column(BigInteger, nullable=False, default=0)
    created_at = Column(DateTime(timezone=True), server_default=func.now(), nullable=False)
    user_id = Column(BigInteger)
    username = Column(String(64), nullable=False, default="")
    login_type = Column(String(32), nullable=False, default="password")
    result = Column(String(32), nullable=False, default="fail")
    fail_reason = Column(String(100))
    risk_level = Column(String(16), nullable=False, default="low")
    ip = Column(String(64), nullable=False, default="")
    user_agent = Column(String(500))
    device_type = Column(String(32))
    device_fp = Column(String(128))
    location = Column(String(200))
    session_id = Column(String(64))
    request_id = Column(String(64))
    trace_id = Column(String(64))
    detail = Column(JSONB, nullable=False, default=dict)


class IAMUserSession(Base):
    __tablename__ = "iam_user_session"

    id = Column(BigInteger, primary_key=True)
    tenant_id = Column(BigInteger, nullable=False, default=0)
    created_at = Column(DateTime(timezone=True), server_default=func.now(), nullable=False)
    created_by = Column(BigInteger)
    updated_at = Column(DateTime(timezone=True), server_default=func.now(), nullable=False)
    updated_by = Column(BigInteger)
    deleted_at = Column(DateTime(timezone=True))
    version = Column(Integer, nullable=False, default=0)
    user_id = Column(BigInteger, ForeignKey("iam_user.id"), nullable=False)
    session_id = Column(String(64), nullable=False)
    active_tenant_id = Column(BigInteger, ForeignKey("iam_tenant.id"))
    status = Column(String(32), nullable=False, default="pending_tenant")
    tenant_ticket_hash = Column(String(255))
    login_type = Column(String(32), nullable=False, default="password")
    device_type = Column(String(32), nullable=False, default="web")
    device_fp = Column(String(128))
    device_name = Column(String(100))
    ip = Column(String(64), nullable=False, default="")
    user_agent = Column(String(500))
    location = Column(String(200))
    login_at = Column(DateTime(timezone=True), server_default=func.now(), nullable=False)
    last_active_at = Column(DateTime(timezone=True), server_default=func.now(), nullable=False)
    expires_at = Column(DateTime(timezone=True), nullable=False)
    revoked_at = Column(DateTime(timezone=True))
    revoke_reason = Column(String(200))
    remark = Column(String(500))


class IAMRefreshToken(Base):
    __tablename__ = "iam_refresh_token"

    id = Column(BigInteger, primary_key=True)
    tenant_id = Column(BigInteger, nullable=False, default=0)
    created_at = Column(DateTime(timezone=True), server_default=func.now(), nullable=False)
    created_by = Column(BigInteger)
    updated_at = Column(DateTime(timezone=True), server_default=func.now(), nullable=False)
    updated_by = Column(BigInteger)
    deleted_at = Column(DateTime(timezone=True))
    version = Column(Integer, nullable=False, default=0)
    user_id = Column(BigInteger, ForeignKey("iam_user.id"), nullable=False)
    session_id = Column(BigInteger, ForeignKey("iam_user_session.id"), nullable=False)
    token_hash = Column(String(255), nullable=False)
    token_family_id = Column(String(64), nullable=False)
    prev_token_id = Column(BigInteger, ForeignKey("iam_refresh_token.id"))
    rotate_seq = Column(Integer, nullable=False, default=0)
    scope = Column(String(500))
    ip = Column(String(64))
    user_agent = Column(String(500))
    issued_at = Column(DateTime(timezone=True), server_default=func.now(), nullable=False)
    expires_at = Column(DateTime(timezone=True), nullable=False)
    used_at = Column(DateTime(timezone=True))
    revoked_at = Column(DateTime(timezone=True))
    revoke_reason = Column(String(200))
    reuse_detected_at = Column(DateTime(timezone=True))
    status = Column(String(32), nullable=False, default="active")


class IAMAuditLog(Base):
    __tablename__ = "sys_audit_log"

    id = Column(BigInteger, primary_key=True)
    tenant_id = Column(BigInteger, nullable=False)
    user_id = Column(BigInteger)
    username = Column(String(100))
    client_id = Column(String(64))
    module = Column(String(64), nullable=False)
    action = Column(String(64), nullable=False)
    resource_type = Column(String(64))
    resource_id = Column(String(64))
    method = Column(String(8))
    path = Column(String(1000))
    ip = Column(String(64))
    user_agent = Column(String(500))
    request_id = Column(String(64))
    trace_id = Column(String(64))
    before_data = Column(JSONB)
    after_data = Column(JSONB)
    result = Column(String(16), nullable=False, default="success")
    http_status = Column(Integer)
    error_msg = Column(Text)
    duration_ms = Column(Integer)
    extra = Column(JSONB)
    created_at = Column(
        DateTime(timezone=True), primary_key=True, server_default=func.now(), nullable=False
    )


class IAMAccountUpgradeRequest(Base):
    __tablename__ = "iam_account_upgrade_request"

    id = Column(BigInteger, primary_key=True)
    tenant_id = Column(BigInteger, ForeignKey("iam_tenant.id"), nullable=False)
    user_id = Column(BigInteger, ForeignKey("iam_user.id"), nullable=False)
    requested_membership_type = Column(String(32), nullable=False)
    status = Column(String(32), nullable=False, default="pending")
    assigned_approver_user_id = Column(BigInteger, ForeignKey("iam_user.id"))
    decided_by = Column(BigInteger, ForeignKey("iam_user.id"))
    reason = Column(String(500))
    decision_comment = Column(String(500))
    requested_at = Column(
        DateTime(timezone=True), server_default=func.now(), nullable=False
    )
    decided_at = Column(DateTime(timezone=True))
    updated_at = Column(
        DateTime(timezone=True), server_default=func.now(), nullable=False
    )


class IAMOrgJoinRequest(Base):
    __tablename__ = "iam_org_join_request"

    id = Column(BigInteger, primary_key=True)
    tenant_id = Column(BigInteger, ForeignKey("iam_tenant.id"), nullable=False)
    user_id = Column(BigInteger, ForeignKey("iam_user.id"), nullable=False)
    org_id = Column(BigInteger, ForeignKey("iam_org.id"), nullable=False)
    status = Column(String(32), nullable=False, default="pending")
    assigned_approver_user_id = Column(
        BigInteger, ForeignKey("iam_user.id")
    )
    decided_by = Column(BigInteger, ForeignKey("iam_user.id"))
    reason = Column(String(500))
    decision_comment = Column(String(500))
    requested_at = Column(
        DateTime(timezone=True), server_default=func.now(), nullable=False
    )
    decided_at = Column(DateTime(timezone=True))
    updated_at = Column(
        DateTime(timezone=True), server_default=func.now(), nullable=False
    )


class IAMTenantJoinRequest(Base):
    __tablename__ = "iam_tenant_join_request"

    id = Column(BigInteger, primary_key=True)
    source_tenant_id = Column(
        BigInteger, ForeignKey("iam_tenant.id"), nullable=False
    )
    target_tenant_id = Column(
        BigInteger, ForeignKey("iam_tenant.id"), nullable=False
    )
    user_id = Column(BigInteger, ForeignKey("iam_user.id"), nullable=False)
    status = Column(String(32), nullable=False, default="pending")
    assigned_approver_user_id = Column(
        BigInteger, ForeignKey("iam_user.id")
    )
    decided_by = Column(BigInteger, ForeignKey("iam_user.id"))
    reason = Column(String(500))
    decision_comment = Column(String(500))
    requested_at = Column(
        DateTime(timezone=True), server_default=func.now(), nullable=False
    )
    decided_at = Column(DateTime(timezone=True))
    updated_at = Column(
        DateTime(timezone=True), server_default=func.now(), nullable=False
    )


class IAMPermissionImportExemption(Base):
    """Time-limited approval bypass for permission catalog imports."""

    __tablename__ = "iam_permission_import_exemption"

    id = Column(BigInteger, primary_key=True)
    tenant_id = Column(
        BigInteger, ForeignKey("iam_tenant.id"), nullable=False
    )
    user_id = Column(BigInteger, ForeignKey("iam_user.id"), nullable=False)
    app_code = Column(String(64))
    granted_by = Column(BigInteger, ForeignKey("iam_user.id"))
    reason = Column(String(500))
    starts_at = Column(
        DateTime(timezone=True), server_default=func.now(), nullable=False
    )
    expires_at = Column(DateTime(timezone=True), nullable=False)
    revoked_at = Column(DateTime(timezone=True))
    revoked_by = Column(BigInteger, ForeignKey("iam_user.id"))
    created_at = Column(
        DateTime(timezone=True), server_default=func.now(), nullable=False
    )


class IAMRoleInherit(Base):
    __tablename__ = "iam_role_inherit"

    id = Column(BigInteger, primary_key=True)
    tenant_id = Column(BigInteger, ForeignKey("iam_tenant.id"), nullable=False)
    role_id = Column(BigInteger, ForeignKey("iam_role.id"), nullable=False)
    inherits_role_id = Column(BigInteger, ForeignKey("iam_role.id"), nullable=False)
    include_permissions = Column(Boolean, nullable=False, default=True)
    include_resources = Column(Boolean, nullable=False, default=False)
    created_at = Column(DateTime(timezone=True), server_default=func.now(), nullable=False)
    created_by = Column(BigInteger)
    deleted_at = Column(DateTime(timezone=True))


class IAMOrg(Base):
    __tablename__ = "iam_org"

    id = Column(BigInteger, primary_key=True)
    tenant_id = Column(BigInteger, ForeignKey("iam_tenant.id"), nullable=False)
    parent_id = Column(BigInteger, ForeignKey("iam_org.id"))
    code = Column(String(64), nullable=False)
    name = Column(String(100), nullable=False)
    org_type = Column(String(32), nullable=False, default="department")
    path = Column(String(1000), nullable=False, default="/")
    depth = Column(Integer, nullable=False, default=1)
    sort_order = Column(Integer, nullable=False, default=0)
    status = Column(String(16), nullable=False, default="enabled")
    created_by = Column(BigInteger)
    created_at = Column(DateTime(timezone=True), server_default=func.now(), nullable=False)
    updated_by = Column(BigInteger)
    updated_at = Column(DateTime(timezone=True), server_default=func.now(), nullable=False)
    deleted_at = Column(DateTime(timezone=True))


class IAMUserOrg(Base):
    __tablename__ = "iam_user_org"

    id = Column(BigInteger, primary_key=True)
    tenant_id = Column(BigInteger, ForeignKey("iam_tenant.id"), nullable=False)
    user_id = Column(BigInteger, ForeignKey("iam_user.id"), nullable=False)
    org_id = Column(BigInteger, ForeignKey("iam_org.id"), nullable=False)
    is_primary = Column(Boolean, nullable=False, default=False)
    created_by = Column(BigInteger)
    created_at = Column(DateTime(timezone=True), server_default=func.now(), nullable=False)
    deleted_at = Column(DateTime(timezone=True))


class IAMRoleDataScope(Base):
    __tablename__ = "iam_role_data_scope"

    id = Column(BigInteger, primary_key=True)
    tenant_id = Column(BigInteger, ForeignKey("iam_tenant.id"), nullable=False)
    role_id = Column(BigInteger, ForeignKey("iam_role.id"), nullable=False)
    resource_code = Column(String(128), nullable=False, default="*")
    scope_type = Column(String(32), nullable=False, default="self")
    field_mask = Column(JSONB, nullable=False, default=dict)
    created_by = Column(BigInteger)
    created_at = Column(DateTime(timezone=True), server_default=func.now(), nullable=False)
    updated_by = Column(BigInteger)
    updated_at = Column(DateTime(timezone=True), server_default=func.now(), nullable=False)
    deleted_at = Column(DateTime(timezone=True))


class IAMUserDataScope(Base):
    __tablename__ = "iam_user_data_scope"

    id = Column(BigInteger, primary_key=True)
    tenant_id = Column(BigInteger, ForeignKey("iam_tenant.id"), nullable=False)
    user_id = Column(BigInteger, ForeignKey("iam_user.id"), nullable=False)
    resource_code = Column(String(128), nullable=False, default="*")
    scope_type = Column(String(32), nullable=False, default="self")
    org_ids = Column(JSONB, nullable=False, default=list)
    include_self = Column(Boolean, nullable=False, default=False)
    effect = Column(String(16), nullable=False, default="allow")
    effective_from = Column(
        DateTime(timezone=True), server_default=func.now(), nullable=False
    )
    effective_to = Column(DateTime(timezone=True))
    field_mask = Column(JSONB, nullable=False, default=dict)
    created_by = Column(BigInteger)
    created_at = Column(
        DateTime(timezone=True), server_default=func.now(), nullable=False
    )
    updated_by = Column(BigInteger)
    updated_at = Column(
        DateTime(timezone=True), server_default=func.now(), nullable=False
    )
    deleted_at = Column(DateTime(timezone=True))


class IAMObjectGrant(Base):
    __tablename__ = "iam_object_grant"

    id = Column(BigInteger, primary_key=True)
    tenant_id = Column(BigInteger, ForeignKey("iam_tenant.id"), nullable=False)
    resource_code = Column(String(128), nullable=False)
    object_id = Column(String(256), nullable=False)
    subject_type = Column(String(16), nullable=False)
    subject_id = Column(BigInteger, nullable=False)
    action_code = Column(String(64), nullable=False)
    effect = Column(String(16), nullable=False, default="allow")
    effective_from = Column(
        DateTime(timezone=True), server_default=func.now(), nullable=False
    )
    effective_to = Column(DateTime(timezone=True))
    created_by = Column(BigInteger)
    created_at = Column(
        DateTime(timezone=True), server_default=func.now(), nullable=False
    )
    updated_by = Column(BigInteger)
    updated_at = Column(
        DateTime(timezone=True), server_default=func.now(), nullable=False
    )
    deleted_at = Column(DateTime(timezone=True))


class IAMResourceGrant(Base):
    __tablename__ = "iam_resource_grant"

    id = Column(BigInteger, primary_key=True)
    tenant_id = Column(BigInteger, ForeignKey("iam_tenant.id"), nullable=False)
    role_id = Column(BigInteger, ForeignKey("iam_role.id"), nullable=False)
    resource_type = Column(String(16), nullable=False)
    resource_id = Column(BigInteger, nullable=False)
    effect = Column(String(16), nullable=False, default="allow")
    source = Column(String(16), nullable=False, default="manual")
    created_by = Column(BigInteger)
    created_at = Column(DateTime(timezone=True), server_default=func.now(), nullable=False)
    deleted_at = Column(DateTime(timezone=True))


class IAMSecurityPolicy(Base):
    __tablename__ = "iam_security_policy"

    id = Column(BigInteger, primary_key=True)
    tenant_id = Column(BigInteger, ForeignKey("iam_tenant.id"), nullable=False, unique=True)
    enforce_initial_password = Column(Boolean, nullable=False, default=True)
    password_min_length = Column(Integer, nullable=False, default=8)
    password_max_length = Column(Integer, nullable=False, default=24)
    password_expire_days = Column(Integer, nullable=True)
    user_lock_failures = Column(Integer, nullable=False, default=5)
    ip_lock_failures = Column(Integer, nullable=False, default=20)
    user_lock_minutes = Column(Integer, nullable=False, default=15)
    ip_lock_minutes = Column(Integer, nullable=False, default=10)
    reminder_channels = Column(JSONB, nullable=False, default=list)
    status = Column(String(20), nullable=False, default="enabled")
    created_at = Column(DateTime(timezone=True), server_default=func.now(), nullable=False)
    created_by = Column(BigInteger)
    updated_at = Column(DateTime(timezone=True), server_default=func.now(), nullable=False)
    updated_by = Column(BigInteger)


class IAMSecurityCase(Base):
    __tablename__ = "iam_security_case"

    id = Column(BigInteger, primary_key=True)
    case_no = Column(String(64), nullable=False, unique=True)
    tenant_id = Column(BigInteger, nullable=False, default=0)
    case_type = Column(String(64), nullable=False)
    severity = Column(String(16), nullable=False, default="warning")
    target_type = Column(String(32), nullable=False)
    target_id = Column(String(200), nullable=False)
    target_label = Column(String(200), nullable=True)
    reason = Column(Text, nullable=False)
    status = Column(String(20), nullable=False, default="open")
    occurred_at = Column(DateTime(timezone=True), server_default=func.now(), nullable=False)
    expires_at = Column(DateTime(timezone=True), nullable=True)
    resolved_at = Column(DateTime(timezone=True), nullable=True)
    resolved_by = Column(BigInteger, nullable=True)
    resolution = Column(Text, nullable=True)
    details = Column("metadata", JSONB, nullable=False, default=dict)
    created_at = Column(DateTime(timezone=True), server_default=func.now(), nullable=False)
    updated_at = Column(DateTime(timezone=True), server_default=func.now(), nullable=False)

