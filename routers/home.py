from fastapi import APIRouter, Depends, Request
from fastapi.responses import HTMLResponse, RedirectResponse
from sqlalchemy.orm import Session

from config import settings
from constants.roles import ADMIN_ROLES
from crud import users as crud_users
from database import get_db
from utils.templates import templates

router = APIRouter()


@router.get("/", response_class=HTMLResponse)
def home(request: Request, db: Session = Depends(get_db)):
    user_ulid = request.session.get("user_ulid")
    if user_ulid:
        user = crud_users.get_user_by_ulid(db, user_ulid)
        if user and user.power in ADMIN_ROLES:
            dashboard_url = settings.admin_path("dashboard")
            return RedirectResponse(url=dashboard_url, status_code=302)

    login_url = settings.admin_path("login")
    return templates.TemplateResponse(
        "home/index.html",
        {
            "request": request,
            "login_url": login_url,
        },
    )
