"""
TDD 冒烟测试 (RED → GREEN)

先验证模块导入失败（RED），实现后再跑通过（GREEN）。
"""
import sys
import os

# 确保 portal-api 目录在 sys.path 中
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))


def test_import_database():
    """应能导入 database 模块的 Base / engine / AsyncSessionLocal / get_db"""
    from app.database import Base, engine, AsyncSessionLocal, get_db
    assert Base is not None
    assert engine is not None
    assert AsyncSessionLocal is not None
    assert callable(get_db)


def test_import_models():
    """应能导入 3 个模型：User, Role, App"""
    from app.models.user import User
    from app.models.role import Role
    from app.models.app import App
    from app.models import User as U2, Role as R2, App as A2
    assert User is U2
    assert Role is R2
    assert App is A2


def test_model_attributes_exist():
    """模型关键属性/关联应存在"""
    from app.models.user import User
    from app.models.role import Role
    from app.models.app import App

    user_cols = {c.name for c in User.__table__.columns}
    required_user = {"id", "username", "password", "display_name", "email", "enabled"}
    assert required_user.issubset(user_cols), f"缺少列: {required_user - user_cols}"

    role_cols = {c.name for c in Role.__table__.columns}
    required_role = {"id", "name", "description", "is_system"}
    assert required_role.issubset(role_cols), f"缺少列: {required_role - role_cols}"

    app_cols = {c.name for c in App.__table__.columns}
    required_app = {"id", "name", "url", "icon", "description", "category",
                    "open_mode", "sort_order", "enabled"}
    assert required_app.issubset(app_cols), f"缺少列: {required_app - app_cols}"

    # User 应有 roles 关联，Role 应有 users 关联
    assert hasattr(User, "roles"), "User 缺少 roles M2M 关系"
    assert hasattr(Role, "users"), "Role 缺少 users M2M 关系"
    # App 应有 roles 关联，Role 应有 apps 关联
    assert hasattr(App, "roles"), "App 缺少 roles M2M 关系"
    assert hasattr(Role, "apps"), "Role 缺少 apps M2M 关系"


if __name__ == "__main__":
    tests = [test_import_database, test_import_models, test_model_attributes_exist]
    failed = 0
    for t in tests:
        try:
            t()
            print(f"  PASS  {t.__name__}")
        except Exception as e:
            print(f"  FAIL  {t.__name__}: {type(e).__name__}: {e}")
            failed += 1
    print()
    if failed:
        print(f"RESULT: {failed}/{len(tests)} FAILED (RED - expected at this stage)")
        sys.exit(1)
    else:
        print(f"RESULT: all {len(tests)} passed (GREEN)")
        sys.exit(0)
