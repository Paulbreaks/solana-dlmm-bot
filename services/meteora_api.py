# services/meteora_api.py
# Запрос к Meteora API для создания пула

import logging

import requests

from constants.endpoints import DLMM_POOL_API_URL

# Для записи логов в случае ошибок обращения к АПИ
logger = logging.getLogger(__name__)


def fetch_pool_data(pool_address: str) -> dict:
    """
    Делает запрос к Meteora API и возвращает словарь с данными пула.
    """
    url = DLMM_POOL_API_URL.format(address=pool_address)
    try:
        response = requests.get(url, timeout=10)

        # Пишем логи в logger.DEBUG
        logger.debug(f"URL: {url}")
        logger.debug(f"Status: {response.status_code}")
        logger.debug(f"Response Text: {response.text}")

        response.raise_for_status()  # поднимет ошибку, если статус не 200

        return response.json()
    except requests.RequestException as exc:
        raise RuntimeError("Ошибка при обращении к Meteora-API") from exc
