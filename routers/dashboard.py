from __future__ import annotations

from fastapi import APIRouter, Depends, Request
from fastapi.responses import HTMLResponse
from sqlalchemy.orm import Session

from database import get_db
from services.dashboard_metrics import build_session_metrics
from utils.auth import get_current_user
from utils.templates import templates

router = APIRouter()


@router.get("/dashboard", response_class=HTMLResponse)
def dashboard_view(
    request: Request,
    admin=Depends(get_current_user),
    db: Session = Depends(get_db),
):
    """Показать дашборд со сводной статистикой закрытых сессий."""
    metrics = build_session_metrics(db)

    return templates.TemplateResponse(
        "admin/main/dashboard.html",
        {
            "request": request,
            "admin": admin,
            "metrics": metrics,
        },
    )
