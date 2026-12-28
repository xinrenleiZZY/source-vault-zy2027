"""任务大厅创建人字段测试。"""

from types import SimpleNamespace

from app.models.task_job import TaskJob
from app.security import current_login_name


def test_task_job_has_created_by_column():
    assert "created_by" in TaskJob.__table__.columns


def test_current_login_name_uses_authenticated_subject():
    request = SimpleNamespace(
        state=SimpleNamespace(user={"sub": "li-liujuan", "username": "ignored"})
    )
    assert current_login_name(request) == "li-liujuan"


def test_current_login_name_falls_back_to_system_without_auth_state():
    request = SimpleNamespace(state=SimpleNamespace())
    assert current_login_name(request) == "system"
