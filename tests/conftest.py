"""pytest setup.

Tests must never read or write the real preference files: every test session
gets an empty settings folder (built-in defaults only) and saving is disabled.
"""
import os
import sys
import tempfile

_settings_dir = tempfile.mkdtemp(prefix="ingestdesktop_test_settings_")
os.environ["INGESTDESKTOP_CONFIG_DIR"] = _settings_dir
os.environ.setdefault("INGESTDESKTOP_NO_SAVE", "1")
# Confirmation boxes (gui/notify.py) are printed instead of shown, so no popup waits for a click
os.environ.setdefault("INGESTDESKTOP_NO_DIALOGS", "1")
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

# ... and never the real Windows Credential Manager: an in-memory keyring for every test
# (logic/credentials.py)
class _MemoryKeyring:
    def __init__(self):
        self.store = {}

    def get_password(self, service, item):
        return self.store.get((service, item))

    def set_password(self, service, item, value):
        self.store[(service, item)] = value

    def delete_password(self, service, item):
        self.store.pop((service, item), None)


from logic import credentials as _credentials  # noqa: E402
_credentials.set_keyring_backend(_MemoryKeyring())
_credentials._STARTUP_ENV.update({k: "" for k in _credentials.CREDENTIAL_ENV_KEYS})
