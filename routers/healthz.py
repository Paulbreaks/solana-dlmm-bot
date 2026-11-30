# routers/healthz.py
# Простой маршрут для проверки состояния сервиса

from fastapi import APIRouter
from fastapi.responses import PlainTextResponse

router = APIRouter()


@router.get("/healthz", include_in_schema=False)
def healthz():
    return PlainTextResponse("OK")
