import logging
import os

from cryptography.fernet import Fernet

logger = logging.getLogger(__name__)

FERNET_KEY = os.getenv("FERNET_KEY")
if not FERNET_KEY:
    logger.error("FERNET_KEY is missing")
    raise RuntimeError("FERNET_KEY отстутствует в .env")
fernet = Fernet(FERNET_KEY.encode())


def encrypt_private_key(private_key: str) -> str:
    return fernet.encrypt(private_key.encode()).decode()


def decrypt_private_key(encrypted_key: str) -> str:
    return fernet.decrypt(encrypted_key.encode()).decode()
