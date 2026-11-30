from fastapi import APIRouter, Depends, Request
from fastapi.responses import HTMLResponse
from sqlalchemy.orm import Session

from constants.roles import ADMIN_ROLES
from crud import users as crud_users
from database import get_db
from schemas.admins import AdminRead
from utils.auth import get_current_user
from utils.templates import templates

router = APIRouter()


@router.get("/settings", response_class=HTMLResponse)
def settings_page(
    request: Request,
    db: Session = Depends(get_db),
    admin=Depends(get_current_user),
):
    """
    Страница настроек: список админов, смена пароля текущего админа.
    Дальнейшие действия выполняются через JSON API /admins.
    """
    admins = [AdminRead.model_validate(user) for user in crud_users.get_all_users(db) if user.power in ADMIN_ROLES]
    return templates.TemplateResponse(
        "admin/settings/admins.html",
        {"request": request, "admin": admin, "admins": admins, "active_tab": "admins"},
    )
