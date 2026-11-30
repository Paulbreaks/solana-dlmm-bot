from __future__ import annotations

from config import configure_logging
from database import db_session_scope
from services.rebalance_runner import run_rebalance

logger = configure_logging("cron.rebalance")


def main() -> None:
    with db_session_scope() as db:
        run_rebalance(db, log=logger.info)


if __name__ == "__main__":
    main()
