"""Sign-in dialogs for AYON and ftrack (Preferences > Secrets > Accounts).

Adapted from TinyLib (github.com/jrsndl/tinylib, actions/ayon_publish/publish_dialog.py).
The credentials are kept in the Windows Credential Manager (logic/credentials.py).
"""
from PySide6 import QtCore, QtWidgets

from logic import credentials as cred


def exec_dialog(dialog):
    return dialog.exec()


class _Invoker(QtCore.QObject):
    """Runs a callable in the GUI thread (the ftrack browser sign-in calls back from its thread)."""
    call = QtCore.Signal(object)

    def __init__(self, parent=None):
        super().__init__(parent)
        self.call.connect(lambda function: function(), QtCore.Qt.QueuedConnection)


def busy(on):
    if on:
        QtWidgets.QApplication.setOverrideCursor(QtCore.Qt.WaitCursor)
    else:
        QtWidgets.QApplication.restoreOverrideCursor()
    QtWidgets.QApplication.processEvents()


class _SignInDialog(QtWidgets.QDialog):
    """Common parts: server URL, message line, buttons."""

    def __init__(self, title, intro, url, parent=None):
        super().__init__(parent)
        self.setWindowTitle(title)
        self.setMinimumWidth(460)
        self.main_layout = QtWidgets.QVBoxLayout(self)
        intro_label = QtWidgets.QLabel(intro)
        intro_label.setWordWrap(True)
        self.main_layout.addWidget(intro_label)
        self.form = QtWidgets.QFormLayout()
        self.main_layout.addLayout(self.form)
        self.url_edit = QtWidgets.QLineEdit(url or '')
        self.url_edit.setPlaceholderText('https://...')
        self.url_edit.setReadOnly(bool(url))  # A configured URL is not changed here.
        self.form.addRow('Server:', self.url_edit)
        self.message = QtWidgets.QLabel('')
        self.message.setWordWrap(True)
        self.main_layout.addWidget(self.message)
        self.buttons = QtWidgets.QDialogButtonBox()
        self.buttons.addButton(QtWidgets.QDialogButtonBox.Cancel).clicked.connect(self.reject)
        self.main_layout.addWidget(self.buttons)

    def url(self):
        return self.url_edit.text().strip().rstrip('/')

    def show_message(self, text, error=False):
        self.message.setStyleSheet('color: #ff6060;' if error else '')
        self.message.setText(text)


class AyonSignInDialog(_SignInDialog):
    """AYON user name and password; only the session token is stored."""

    def __init__(self, url, parent=None):
        super().__init__('Sign in to AYON',
                         'Your AYON session is stored in the Windows Credential Manager, only for your Windows '
                         'user. Your password is not stored: when the session expires, IngestDesktop asks for it again.',
                         url, parent)
        user, _ = cred.get_ayon(url) if url else (None, None)
        self.user_edit = QtWidgets.QLineEdit(user or cred.windows_user())
        self.password_edit = QtWidgets.QLineEdit()
        self.password_edit.setEchoMode(QtWidgets.QLineEdit.Password)
        self.form.addRow('User name:', self.user_edit)
        self.form.addRow('Password:', self.password_edit)
        self.password_edit.setFocus()
        if user:
            self.show_message('Your AYON session has expired or was signed out: enter your password to sign in again.')
        button = self.buttons.addButton('Sign in', QtWidgets.QDialogButtonBox.AcceptRole)
        button.clicked.connect(self._login)
        button.setDefault(True)

    def _login(self):
        url, user = self.url(), self.user_edit.text().strip()
        busy(True)
        try:
            token, message = cred.ayon_login(url, user, self.password_edit.text())
        finally:
            busy(False)
        if token is None:
            self.show_message('Sign-in failed: ' + message, error=True)
            return
        if not cred.save_ayon(url, user, token):
            self.show_message('Signed in, but the session could not be stored in the Windows Credential Manager.',
                              error=True)
            return
        if not self.url_edit.isReadOnly():
            cred.save_server_url(cred.AYON, url)
        self.accept()


class FtrackSignInDialog(_SignInDialog):
    """The personal ftrack API key: from the ftrack web app in the browser, or typed in."""

    def __init__(self, url, parent=None):
        super().__init__('Sign in to ftrack',
                         'With ftrack, Traypublisher also creates the ftrack reviewable. IngestDesktop keeps your '
                         'personal ftrack API key in the Windows Credential Manager, only for your Windows user.',
                         url, parent)
        self._thread = None
        self._invoker = _Invoker(self)
        browser = QtWidgets.QPushButton('Sign in with web browser')
        browser.setToolTip('Opens ftrack in your web browser. When you are signed in there (or sign in),\n'
                           'ftrack sends your personal API key back to IngestDesktop.')
        browser.clicked.connect(self._browser_login)
        self.main_layout.insertWidget(2, browser)
        user, _ = cred.get_ftrack(url) if url else (None, None)
        self.user_edit = QtWidgets.QLineEdit(user or '')
        self.key_edit = QtWidgets.QLineEdit()
        self.key_edit.setEchoMode(QtWidgets.QLineEdit.Password)
        self.key_edit.setToolTip('ftrack web app: My Account > Security > Personal API key')
        manual = QtWidgets.QGroupBox('Or enter it yourself')
        form = QtWidgets.QFormLayout(manual)
        form.addRow('User name:', self.user_edit)
        form.addRow('API key:', self.key_edit)
        self.main_layout.insertWidget(3, manual)
        button = self.buttons.addButton('Sign in', QtWidgets.QDialogButtonBox.AcceptRole)
        button.clicked.connect(lambda: self._finish(self.user_edit.text().strip(), self.key_edit.text().strip()))
        button.setDefault(True)

    def _browser_login(self):
        url = self.url()
        if not url:
            self.show_message('Enter the ftrack server first.', error=True)
            return
        self._stop_thread()
        self.show_message('Waiting for the web browser... finish the sign-in there.')

        def received(api_user, api_key):
            self._invoker.call.emit(lambda: self._finish(api_user, api_key))

        self._thread = cred.FtrackBrowserLogin(url, received)
        self._thread.start()

    def _finish(self, user, key):
        url = self.url()
        busy(True)
        try:
            ok, message = cred.check_ftrack(url, user, key)
        finally:
            busy(False)
        if not ok:
            self.show_message('Sign-in failed: ' + message, error=True)
            return
        if not cred.save_ftrack(url, user, key):
            self.show_message('The key could not be stored in the Windows Credential Manager.', error=True)
            return
        if not self.url_edit.isReadOnly():
            cred.save_server_url(cred.FTRACK, url)
        self.accept()

    def _stop_thread(self):
        if self._thread is not None:
            self._thread.stop()
            self._thread = None

    def done(self, result):
        self._stop_thread()
        super().done(result)


