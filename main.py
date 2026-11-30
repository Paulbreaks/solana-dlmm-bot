import logging

from fastapi import Depends, FastAPI, Request
from fastapi.responses import RedirectResponse
from fastapi.staticfiles import StaticFiles

from config import settings as app_settings
from routers import (
    admins,
    auth,
    dashboard,
    exchange,
    healthz,
    history,
    home,
    pools,
    positions,
    sessions,
    settings,
    test,
    test_rebalance,
    tokens,
    trademodes,
    transactions,
    wallets,
)

# Единая настройка сессий (Secure/HttpOnly/SameSite/TTL из .env)
from utils.csrf import verify_csrf
from utils.sessions import setup_sessions

# ---------------------------
# Инициализация приложения
# ---------------------------
app = FastAPI(title="DLMM v2", version="2.0")

# ---------------------------
# Логирование
# ---------------------------
# LOG_LEVEL из .env: DEBUG | INFO | WARNING | ERROR | CRITICAL
log_level_name = app_settings.log_level
log_level = getattr(logging, log_level_name, logging.INFO)
logging.basicConfig(level=log_level, format="%(message)s")

# ---------------------------
# Статика
# ---------------------------
# Отдаём файлы из ./static по URL /static
app.mount("/static", StaticFiles(directory="static"), name="static")

# ---------------------------
# Сессии (cookie)
# ---------------------------
# Настраивает SessionMiddleware с параметрами из .env:
#   SECRET_KEY (обязателен), SESSION_COOKIE_NAME, SESSION_MAX_AGE, SESSION_SAMESITE, SESSION_SECURE
# При отсутствии SECRET_KEY упадём на старте — это корректно.
setup_sessions(app)

# ---------------------------
# Роутеры
# ---------------------------
# Служебные
app.include_router(home.router)
app.include_router(healthz.router)
if app_settings.enable_test_routes:
    app.include_router(test.router, prefix="/test", dependencies=[Depends(verify_csrf)])

# Админка
admin_prefix = app_settings.admin_router_prefix
if app_settings.enable_test_routes:
    app.include_router(test_rebalance.router, prefix=admin_prefix)
app.include_router(auth.router, prefix=admin_prefix, dependencies=[Depends(verify_csrf)])
app.include_router(admins.router, prefix=admin_prefix, dependencies=[Depends(verify_csrf)])
app.include_router(dashboard.router, prefix=admin_prefix, dependencies=[Depends(verify_csrf)])
app.include_router(settings.router, prefix=admin_prefix, dependencies=[Depends(verify_csrf)])
app.include_router(trademodes.router, prefix=admin_prefix, dependencies=[Depends(verify_csrf)])
app.include_router(pools.router, prefix=admin_prefix, dependencies=[Depends(verify_csrf)])
app.include_router(tokens.router, prefix=admin_prefix, dependencies=[Depends(verify_csrf)])

# Общие
app.include_router(wallets.router, prefix=admin_prefix, dependencies=[Depends(verify_csrf)])
app.include_router(exchange.router, prefix=admin_prefix, dependencies=[Depends(verify_csrf)])
app.include_router(sessions.router, prefix=admin_prefix, dependencies=[Depends(verify_csrf)])
app.include_router(transactions.router, prefix=admin_prefix, dependencies=[Depends(verify_csrf)])
app.include_router(positions.router, prefix=admin_prefix, dependencies=[Depends(verify_csrf)])
app.include_router(history.router, prefix=admin_prefix, dependencies=[Depends(verify_csrf)])


@app.exception_handler(404)
async def not_found_handler(request: Request, exc: Exception):
    return RedirectResponse(url="/", status_code=302)
