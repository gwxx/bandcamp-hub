import logging
import keyring
import keyring.backend
from app.config import logger as _app_logger

# Keep unittest output concise and free of per-test init_db() INFO chatter.
_app_logger.setLevel(logging.WARNING)


class _IsolatedTestKeyring(keyring.backend.KeyringBackend):
    """Default fail-closed test keyring preventing tests from ever touching host OS credentials."""

    priority = 0

    def get_password(self, service, username):
        return None

    def set_password(self, service, username, password):
        raise RuntimeError("Tests must mock keyring explicitly instead of writing to the host credential store.")

    def delete_password(self, service, username):
        raise RuntimeError("Tests must mock keyring explicitly instead of deleting from the host credential store.")


keyring.set_keyring(_IsolatedTestKeyring())
