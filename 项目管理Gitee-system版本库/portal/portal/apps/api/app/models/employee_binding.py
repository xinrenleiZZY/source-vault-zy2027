"""Portal user to HR employee confirmation binding."""
from __future__ import annotations

from sqlalchemy import (
    BigInteger,
    Column,
    DateTime,
    ForeignKey,
    Integer,
    String,
    UniqueConstraint,
    func,
)
from sqlalchemy.dialects.postgresql import JSONB

from app.database import Base


class EmployeeBinding(Base):
    """A confirmed HR employee record owned by one portal user in a tenant."""

    __tablename__ = "employee_information_bindings"
    __table_args__ = (
        UniqueConstraint(
            "tenant_id",
            "user_id",
            name="uq_employee_binding_tenant_user",
        ),
        UniqueConstraint(
            "tenant_id",
            "real_name_normalized",
            name="uq_employee_binding_tenant_name",
        ),
        UniqueConstraint(
            "tenant_id",
            "company_id",
            "employee_id",
            name="uq_employee_binding_tenant_employee",
        ),
    )

    id = Column(Integer, primary_key=True, autoincrement=True)
    tenant_id = Column(
        BigInteger,
        ForeignKey("iam_tenant.id", ondelete="CASCADE"),
        nullable=False,
        index=True,
    )
    user_id = Column(
        Integer,
        ForeignKey("users.id", ondelete="CASCADE"),
        nullable=False,
        index=True,
    )
    company_id = Column(String(64), nullable=False)
    employee_id = Column(String(128), nullable=False)
    employee_no = Column(String(128), nullable=True)
    real_name = Column(String(100), nullable=False)
    real_name_normalized = Column(String(100), nullable=False)
    department_name = Column(String(200), nullable=True)
    job_title = Column(String(200), nullable=True)
    details = Column(JSONB, nullable=False, default=dict)
    bound_at = Column(
        DateTime(timezone=True),
        server_default=func.now(),
        nullable=False,
    )
    updated_at = Column(
        DateTime(timezone=True),
        server_default=func.now(),
        onupdate=func.now(),
        nullable=False,
    )


class EmployeeProfileConfirmationHistory(Base):
    """Names and HR employees ever confirmed by a portal account."""

    __tablename__ = "employee_profile_confirmation_history"
    __table_args__ = (
        UniqueConstraint(
            "tenant_id",
            "user_id",
            "employee_id",
            name="uq_employee_profile_history_tenant_user_employee",
        ),
    )

    id = Column(BigInteger, primary_key=True)
    tenant_id = Column(
        BigInteger,
        ForeignKey("iam_tenant.id", ondelete="CASCADE"),
        nullable=False,
        index=True,
    )
    user_id = Column(
        Integer,
        ForeignKey("users.id", ondelete="CASCADE"),
        nullable=False,
        index=True,
    )
    company_id = Column(String(64), nullable=False)
    employee_id = Column(String(128), nullable=False)
    attendance_employee_id = Column(String(128), nullable=True)
    real_name = Column(String(100), nullable=False)
    real_name_normalized = Column(String(100), nullable=False)
    first_confirmed_at = Column(
        DateTime(timezone=True),
        server_default=func.now(),
        nullable=False,
    )
    last_confirmed_at = Column(
        DateTime(timezone=True),
        server_default=func.now(),
        nullable=False,
    )
    unbound_at = Column(DateTime(timezone=True), nullable=True)
    updated_at = Column(
        DateTime(timezone=True),
        server_default=func.now(),
        onupdate=func.now(),
        nullable=False,
    )
