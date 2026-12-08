"""AYON / ftrack credentials: environment > Windows Credential Manager > secrets.json."""
import unittest

from logic import credentials as cred
from logic.traypublisher import build_env

URL = "https://ayon.studio.com"
FT = "https://studio.ftrackapp.com"


class Fake:
    def __init__(self):
        self.store = {}

    def get_password(self, s, i):
        return self.store.get((s, i))

    def set_password(self, s, i, v):
        self.store[(s, i)] = v

    def delete_password(self, s, i):
        self.store.pop((s, i), None)


class TestResolve(unittest.TestCase):
    def setUp(self):
        self.kr = Fake()
        cred.set_keyring_backend(self.kr)
        self.cfg = {"ayon_server_url": URL, "ayon_api_key": "FILEKEY", "ftrack_server": FT,
                    "ftrack_api_user": "fileuser", "ftrack_api_key": "FILEFT"}

    def test_secrets_json_fallback(self):
        c = cred.resolve(self.cfg, env={})
        self.assertEqual((c["ayon_key"], c["sources"]["ayon"]), ("FILEKEY", cred.SOURCE_FILE))
        self.assertEqual((c["ftrack_user"], c["sources"]["ftrack"]), ("fileuser", cred.SOURCE_FILE))

    def test_keyring_wins_over_file(self):
        cred.save_ayon(URL, "jiri", "TOKEN")
        cred.save_ftrack(FT, "jiri", "KEY")
        self.assertIn(("IngestDesktop/ayon/ayon.studio.com", "token"), self.kr.store)
        c = cred.resolve(self.cfg, env={})
        self.assertEqual((c["ayon_key"], c["ayon_user"], c["sources"]["ayon"]), ("TOKEN", "jiri", cred.SOURCE_KEYRING))
        self.assertEqual((c["ftrack_key"], c["sources"]["ftrack"]), ("KEY", cred.SOURCE_KEYRING))

    def test_environment_wins(self):
        cred.save_ayon(URL, "jiri", "TOKEN")
        c = cred.resolve(self.cfg, env={"AYON_SERVER_URL": URL, "AYON_API_KEY": "ENVKEY"})
        self.assertEqual((c["ayon_key"], c["sources"]["ayon"]), ("ENVKEY", cred.SOURCE_ENV))

    def test_expired_token_falls_back_to_file(self):
        cred.save_ayon(URL, "jiri", "OLD")
        c = cred.connection_credentials(self.cfg, env={}, check=lambda url, token: False)
        self.assertEqual((c["ayon_key"], c["sources"]["ayon"]), ("FILEKEY", cred.SOURCE_FILE))
        self.assertIsNone(cred.get_ayon(URL)[1])       # the expired token is forgotten
        self.assertEqual(cred.get_ayon(URL)[0], "jiri")  # the user name pre-fills the next sign-in

    def test_valid_token(self):
        cred.save_ayon(URL, "jiri", "TOKEN")
        c = cred.connection_credentials(self.cfg, env={}, check=lambda url, token: True)
        self.assertEqual(c["ayon_key"], "TOKEN")

    def test_traypublisher_env_uses_keyring_ftrack(self):
        cred.save_ftrack(FT, "jiri", "KEY")
        env = build_env(self.cfg, base={})
        self.assertEqual((env["FTRACK_SERVER"], env["FTRACK_API_USER"], env["FTRACK_API_KEY"]), (FT, "jiri", "KEY"))

    def test_describe(self):
        self.assertEqual(cred.describe(cred.resolve({}, env={}), "ayon"), "not signed in")


class TestSecretsTab(unittest.TestCase):
    def test_accounts_box(self):
        import sys
        from PySide6.QtWidgets import QApplication
        app = QApplication.instance() or QApplication(sys.argv)  # noqa: F841
        cred.set_keyring_backend(Fake())
        from gui.prefs_dialog import PreferencesDialog
        dlg = PreferencesDialog({}, {"ayon_server_url": URL, "ayon_api_key": "FILEKEY"})
        status, btn_in, btn_out = dlg.account_rows[cred.AYON]
        self.assertEqual(status.text(), "from secrets.json (fallback)")
        self.assertFalse(btn_out.isVisible() and not btn_out.isHidden())
        cred.save_ayon(URL, "jiri", "TOKEN")
        dlg._refresh_accounts()
        self.assertIn("signed in as jiri", status.text())
        self.assertFalse(btn_out.isHidden())


if __name__ == "__main__":
    unittest.main()
