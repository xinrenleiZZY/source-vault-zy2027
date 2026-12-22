"""任务管理接口。"""
from fastapi import APIRouter, Depends, HTTPException, Query, Request
from sqlalchemy.orm import Session

from ..audit_log import add_task_audit, request_actor
from ..database import get_db
from ..models import Task, TaskLog
from ..scheduler import execute_task, validate_cron
from ..schemas import ActionResult, TaskCreate, TaskLogOut, TaskOut, TaskUpdate
from ..serializers import task_to_out

router = APIRouter(prefix="/api/tasks", tags=["tasks"])


def _validate_task_payload(data) -> None:
    category = getattr(data, "category", None)
    if category is not None and len(category) > 64:
        raise HTTPException(status_code=400, detail="任务分类不能超过 64 个字符")
    schedule_type = getattr(data, "schedule_type", None)
    if schedule_type == "cron":
        expr = getattr(data, "cron_expr", "")
        if not validate_cron(expr):
            raise HTTPException(status_code=400, detail="Cron 表达式无效，格式应为：分 时 日 月 周（标准 cron，周：0/7=周日，1=周一 … 6=周六）")


@router.get("", response_model=list[TaskOut])
def list_tasks(
    enabled: bool | None = Query(default=None),
    pinned: bool | None = Query(default=None),
    category: str | None = Query(default=None),
    keyword: str | None = Query(default=None),
    db: Session = Depends(get_db),
):
    query = db.query(Task)
    if enabled is not None:
        query = query.filter(Task.enabled.is_(enabled))
    if pinned is not None:
        query = query.filter(Task.pinned.is_(pinned))
    if category:
        query = query.filter(Task.category == category)
    if keyword:
        query = query.filter(Task.name.ilike(f"%{keyword.strip()}%"))
    tasks = query.order_by(Task.created_at.desc()).all()
    return [task_to_out(t) for t in tasks]


@router.post("", response_model=TaskOut, status_code=201)
def create_task(payload: TaskCreate, request: Request, db: Session = Depends(get_db)):
    _validate_task_payload(payload)
    task = Task(**payload.model_dump())
    db.add(task)
    db.flush()
    operator_name, ip_address = request_actor(request)
    add_task_audit(
        db,
        task=task,
        action="task.create",
        status="success",
        operator_name=operator_name,
        ip_address=ip_address,
        details=f"创建任务；分类={task.category or '通用'}；调度={task.schedule_type}；发送方式={task.send_type}",
    )
    db.commit()
    db.refresh(task)
    return task_to_out(task)


@router.get("/{task_id}", response_model=TaskOut)
def get_task(task_id: str, db: Session = Depends(get_db)):
    task = db.get(Task, task_id)
    if not task:
        raise HTTPException(status_code=404, detail="任务不存在")
    return task_to_out(task)


@router.put("/{task_id}", response_model=TaskOut)
def update_task(task_id: str, payload: TaskUpdate, request: Request, db: Session = Depends(get_db)):
    task = db.get(Task, task_id)
    if not task:
        raise HTTPException(status_code=404, detail="任务不存在")
    data = payload.model_dump(exclude_unset=True)
    if "category" in data and data["category"] is None:
        data["category"] = "通用"
    if "schedule_type" in data and data["schedule_type"] == "cron" and not validate_cron(
        data.get("cron_expr", task.cron_expr)
    ):
        raise HTTPException(status_code=400, detail="Cron 表达式无效")
    for key, value in data.items():
        setattr(task, key, value)
    operator_name, ip_address = request_actor(request)
    add_task_audit(
        db,
        task=task,
        action="task.update",
        status="success",
        operator_name=operator_name,
        ip_address=ip_address,
        details=f"更新字段：{', '.join(sorted(data))}" if data else "提交更新（无字段变化）",
    )
    db.commit()
    db.refresh(task)
    return task_to_out(task)


@router.delete("/{task_id}", response_model=ActionResult)
def delete_task(task_id: str, request: Request, db: Session = Depends(get_db)):
    task = db.get(Task, task_id)
    if not task:
        raise HTTPException(status_code=404, detail="任务不存在")
    operator_name, ip_address = request_actor(request)
    add_task_audit(
        db,
        task=task,
        action="task.delete",
        status="success",
        operator_name=operator_name,
        ip_address=ip_address,
        details=f"删除任务；分类={task.category or '通用'}",
    )
    db.delete(task)
    db.commit()
    return ActionResult(success=True, message="任务已删除")


@router.post("/{task_id}/toggle", response_model=TaskOut)
def toggle_task(task_id: str, request: Request, db: Session = Depends(get_db)):
    task = db.get(Task, task_id)
    if not task:
        raise HTTPException(status_code=404, detail="任务不存在")
    task.enabled = not task.enabled
    operator_name, ip_address = request_actor(request)
    add_task_audit(
        db,
        task=task,
        action="task.toggle",
        status="success",
        operator_name=operator_name,
        ip_address=ip_address,
        details=f"{'启用' if task.enabled else '停用'}任务",
    )
    db.commit()
    db.refresh(task)
    return task_to_out(task)


@router.post("/{task_id}/pin", response_model=TaskOut)
def toggle_pin(task_id: str, request: Request, db: Session = Depends(get_db)):
    task = db.get(Task, task_id)
    if not task:
        raise HTTPException(status_code=404, detail="任务不存在")
    task.pinned = not task.pinned
    operator_name, ip_address = request_actor(request)
    add_task_audit(
        db,
        task=task,
        action="task.pin",
        status="success",
        operator_name=operator_name,
        ip_address=ip_address,
        details="关注任务" if task.pinned else "取消关注任务",
    )
    db.commit()
    db.refresh(task)
    return task_to_out(task)


@router.post("/{task_id}/run", response_model=ActionResult)
def run_task(task_id: str, request: Request, db: Session = Depends(get_db)):
    task = db.get(Task, task_id)
    if not task:
        raise HTTPException(status_code=404, detail="任务不存在")
    operator_name, ip_address = request_actor(request)
    ok, msg = execute_task(
        task_id,
        trigger="manual",
        operator_name=operator_name,
        source_ip=ip_address,
    )
    return ActionResult(success=ok, message="触发成功" if ok else f"触发失败: {msg}")


@router.get("/{task_id}/logs", response_model=list[TaskLogOut])
def task_logs(task_id: str, limit: int = 200, db: Session = Depends(get_db)):
    if not db.get(Task, task_id):
        raise HTTPException(status_code=404, detail="任务不存在")
    rows = (
        db.query(TaskLog)
        .filter(TaskLog.task_id == task_id)
        .order_by(TaskLog.ts.desc())
        .limit(limit)
        .all()
    )
    return rows


@router.delete("/{task_id}/logs", response_model=ActionResult)
def clear_task_logs(task_id: str, request: Request, db: Session = Depends(get_db)):
    task = db.get(Task, task_id)
    if not task:
        raise HTTPException(status_code=404, detail="任务不存在")
    db.query(TaskLog).filter(TaskLog.task_id == task_id).delete()
    operator_name, ip_address = request_actor(request)
    add_task_audit(
        db,
        task=task,
        action="task.logs.clear",
        status="success",
        operator_name=operator_name,
        ip_address=ip_address,
        details="清空任务运行日志",
    )
    db.commit()
    return ActionResult(success=True, message="日志已清空")
