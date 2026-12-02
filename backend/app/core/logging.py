import logging
import sys

from app.core.config import settings


def setup_logging() -> None:
    root = logging.getLogger()
    if root.handlers:  # already configured (e.g. under pytest / reload)
        root.setLevel(settings.LOG_LEVEL.upper())
        return
    handler = logging.StreamHandler(sys.stdout)
    handler.setFormatter(
        logging.Formatter("%(asctime)s | %(levelname)-8s | %(name)s | %(message)s")
    )
    root.addHandler(handler)
    root.setLevel(settings.LOG_LEVEL.upper())
