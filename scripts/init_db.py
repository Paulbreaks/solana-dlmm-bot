"""Create the application schema when starting an empty MySQL volume."""

import models  # noqa: F401  # Register model metadata before create_all.
from database import Base, engine


def main() -> None:
    Base.metadata.create_all(bind=engine)


if __name__ == "__main__":
    main()
