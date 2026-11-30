# Глобальный путь к шаблонам, для routers
from fastapi.templating import Jinja2Templates

from config import settings

templates = Jinja2Templates(directory="templates")
templates.env.globals["bot_base"] = settings.bot_base
templates.env.globals["admin_url"] = settings.admin_path


# Фильтр: 09.08.25 02:12
def dt(value):
    if not value:
        return "—"
    try:
        return value.strftime("%d.%m.%y %H:%M")
    except Exception:
        return "—"


templates.env.filters["dt"] = dt
