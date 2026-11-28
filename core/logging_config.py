"""Privacy-conscious rotating application logging."""

import logging
from logging.handlers import RotatingFileHandler
from pathlib import Path


def configure_logging(directory: str | Path = "logs") -> logging.Logger:
    """Configure a small rotating log containing no DNS/device metadata."""
    log_dir = Path(directory)
    log_dir.mkdir(parents=True, exist_ok=True)

    logger = logging.getLogger("mac_web_tracker")
    if not logger.handlers:
        handler = RotatingFileHandler(
            log_dir / "system.log",
            maxBytes=2 * 1024 * 1024,
            backupCount=3,
            encoding="utf-8",
        )
        handler.setFormatter(
            logging.Formatter("[%(asctime)s] [%(levelname)s] %(message)s")
        )
        logger.addHandler(handler)
        logger.setLevel(logging.INFO)
        logger.propagate = False
    return logger
