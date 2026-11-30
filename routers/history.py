from __future__ import annotations

from fastapi import APIRouter, Depends, Query, Request
from fastapi.responses import HTMLResponse
from sqlalchemy.orm import Session

from crud import history as crud_history
from database import get_db
from utils.auth import get_current_user
from utils.format_utils import fmt_amount_6dp, fmt_dt_short, fmt_money_2dp
from utils.templates import templates

router = APIRouter(prefix="/history", tags=["history"])


@router.get("", response_class=HTMLResponse)
def history_page(
    request: Request,
    session_id: int | None = Query(None),
    db: Session = Depends(get_db),
    admin=Depends(get_current_user),
):
    records = crud_history.get_history(db, session_id=session_id)

    rows = []
    for item in records:
        rows.append(
            {
                "session_id": getattr(item, "session_id", None),
                "trademode": getattr(item, "trademode", "-"),
                "binid_last": getattr(item, "binid_last", "-"),
                "token_x_amount": fmt_amount_6dp(getattr(item, "token_x_amount", 0)),
                "token_y_amount": fmt_amount_6dp(getattr(item, "token_y_amount", 0)),
                "rate_sol_usd": fmt_money_2dp(getattr(item, "rate_sol_usd", 0)),
                "total_xy_usd": fmt_money_2dp(getattr(item, "total_xy_usd", 0)),
                "total_fee_usd": fmt_money_2dp(getattr(item, "total_fee_usd", 0)),
                "total_usd": fmt_money_2dp(getattr(item, "total_usd", 0)),
                "closed_at": fmt_dt_short(getattr(item, "closed_at", None)),
            }
        )

    message = None if rows else "Записей истории не найдено"

    return templates.TemplateResponse(
        "admin/history/history.html",
        {
            "request": request,
            "admin": admin,
            "records": rows,
            "session_id": session_id,
            "message": message,
        },
    )
