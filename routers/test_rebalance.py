from __future__ import annotations

import subprocess

from fastapi import APIRouter, Depends, Request
from fastapi.responses import HTMLResponse, JSONResponse
from sqlalchemy.orm import Session

from config import env_float
from database import get_db
from services.rebalance_runner import run_rebalance
from utils.auth import get_current_user
from utils.templates import templates

router = APIRouter(prefix="/test-rebalance", tags=["test-rebalance"])

READ_REQUEST_TIMEOUT = env_float("READ_REQUEST_TIMEOUT", 5.0)
CRON_SCRIPT_PATH = "/app/scripts/rebalance.py"


def _run_cron_script(logs: list[str]) -> None:
    """Запускает cron-скрипт ребаланса через subprocess."""
    try:
        subprocess.run(["python", CRON_SCRIPT_PATH], check=True)
        logs.append(f"cron script executed: {CRON_SCRIPT_PATH}")
        logs.append("Логи в терменале контейнера FastAPI")
    except subprocess.CalledProcessError as exc:
        logs.append(f"cron script failed: exit={exc.returncode}")
        raise


@router.get("", response_class=HTMLResponse)
def rebalance_test_page(request: Request, admin=Depends(get_current_user)):
    """Страница с кнопкой для тестового запуска проверки ребаланса."""
    return templates.TemplateResponse(
        "admin/test/rebalance.html",
        {
            "request": request,
            "admin": admin,
        },
    )


@router.post("/run")
def run_rebalance_test(db: Session = Depends(get_db), _admin=Depends(get_current_user)):
    """Запускает тестовую последовательность проверки позиций и отдаёт логи."""
    logs: list[str] = []
    try:
        run_rebalance(db, log=logs.append, admin=_admin)
    except Exception as exc:  # noqa: BLE001
        logs.append(f"unexpected error: {type(exc).__name__}: {exc}")
    return JSONResponse({"success": True, "logs": logs})


@router.post("/cron")
def run_cron_from_ui(_admin=Depends(get_current_user)):
    """Запускает cron-скрипт ребаланса из UI (для отладки)."""
    logs: list[str] = []
    try:
        _run_cron_script(logs)
    except Exception as exc:  # noqa: BLE001
        return JSONResponse({"success": False, "logs": logs + [str(exc)]})
    return JSONResponse({"success": True, "logs": logs})
