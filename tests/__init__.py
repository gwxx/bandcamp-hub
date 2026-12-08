import logging
from app.config import logger as _app_logger

# Keep unittest output concise and free of per-test init_db() INFO chatter.
_app_logger.setLevel(logging.WARNING)
