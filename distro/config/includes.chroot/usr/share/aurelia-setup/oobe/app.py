"""The AureliaOS first-boot application shell.

A frameless window with a night-sky canvas, a splash that really is the app
starting up, a step rail, live previews and a short welcome tour. Keyboard
navigation, focus order and an accessibility mode are part of the shell, not an
afterthought.
"""
from __future__ import annotations

import json
import os
import sys
import time
from pathlib import Path
from typing import Optional

from PyQt6.QtCore import QEasingCurve, QPoint, QPropertyAnimation, QRect, QSize, Qt, QTimer, pyqtSignal
from PyQt6.QtGui import QColor, QFont, QGuiApplication, QIcon, QKeySequence, QPainter, QShortcut
from PyQt6.QtWidgets import (
    QApplication, QFrame, QGraphicsOpacityEffect, QHBoxLayout, QLabel, QMainWindow,
    QMessageBox, QProgressBar, QPushButton, QSizePolicy, QStackedWidget, QVBoxLayout, QWidget,
)

from . import state as st
from . import system as sysint
from .pages import (
    AccountPage, DevicePage, KeyboardPage, LanguagePage, LicensePage, NetworkPage, Page,
    WelcomePage, label,
)
from .pages2 import (
    AiPage, FinishPage, GamingPage, ImportPage, InstallPage, PersonalizePage, PrivacyPage,
    WindowsPage,
)
from .theme import ACCESSIBLE_STYLESHEET, FAINT, GOLD, INK, MUTED, ParticleField, STYLESHEET, load_fonts

STEP_TITLES = [
    "Welcome", "Language", "Keyboard", "Network", "Agreement", "Account", "Device",
    "Files", "Appearance", "Privacy", "Assistant", "Gaming", "Windows apps", "Install",
    "Ready",
]


class ProgressLine(QWidget):
    def __init__(self, parent: QWidget | None = None) -> None:
        super().__init__(parent)
        self._fraction = 0.0
        self.setFixedHeight(2)

    def set_fraction(self, value: float) -> None:
        self._fraction = max(0.0, min(1.0, value))
        self.update()

    def paintEvent(self, event) -> None:  # noqa: N802
        painter = QPainter(self)
        painter.setPen(Qt.PenStyle.NoPen)
        painter.setBrush(QColor(255, 255, 255, 16))
        painter.drawRoundedRect(0, 0, self.width(), 2, 1, 1)
        painter.setBrush(QColor(GOLD))
        painter.drawRoundedRect(0, 0, int(self.width() * self._fraction), 2, 1, 1)
        painter.end()


class DotsLoader(QWidget):
    def __init__(self, parent: QWidget | None = None) -> None:
        super().__init__(parent)
        self._phase = 0
        self.setFixedSize(58, 14)
        self._timer = QTimer(self)
        self._timer.timeout.connect(self._tick)
        self._timer.start(220)

    def _tick(self) -> None:
        self._phase = (self._phase + 1) % 6
        self.update()

    def paintEvent(self, event) -> None:  # noqa: N802
        painter = QPainter(self)
        painter.setRenderHint(QPainter.RenderHint.Antialiasing)
        for index in range(3):
            distance = min(abs(self._phase - index * 2), abs(self._phase - index * 2 + 6))
            alpha = 220 if distance == 0 else (150 if distance == 1 else 60)
            painter.setPen(Qt.PenStyle.NoPen)
            painter.setBrush(QColor(217, 190, 136, alpha))
            painter.drawEllipse(6 + index * 18, 4, 6, 6)
        painter.end()


class Splash(QWidget):
    """Black first-power-on screen with the mark fading into view."""

    def __init__(self, parent: QWidget, resuming: bool = False) -> None:
        super().__init__(parent)
        self.setAttribute(Qt.WidgetAttribute.WA_StyledBackground, True)
        self.setStyleSheet("background: #05070A;")
        layout = QVBoxLayout(self)
        layout.setContentsMargins(0, 0, 0, 0)
        layout.addStretch(1)
        from .theme import LogoMark

        logo = LogoMark(78)
        layout.addWidget(logo, 0, Qt.AlignmentFlag.AlignHCenter)
        layout.addSpacing(26)
        wordmark = label("AureliaOS", "kicker")
        wordmark.setAlignment(Qt.AlignmentFlag.AlignHCenter)
        wordmark.setStyleSheet("font-family: 'Playfair Display'; font-size: 22px; letter-spacing: 8px;"
                               " color: #F5F0E7;")
        layout.addWidget(wordmark)
        layout.addSpacing(10)
        self.status = QLabel("Resuming setup…" if resuming else "Preparing your experience…")
        self.status.setAlignment(Qt.AlignmentFlag.AlignHCenter)
        self.status.setStyleSheet("color: #8F9BA6; font-size: 12px;")
        layout.addWidget(self.status)
        layout.addSpacing(18)
        layout.addWidget(DotsLoader(), 0, Qt.AlignmentFlag.AlignHCenter)
        layout.addStretch(1)
        footer = QLabel("AureliaOS 1.0 Solstice")
        footer.setAlignment(Qt.AlignmentFlag.AlignHCenter)
        footer.setStyleSheet("color: #3E4A52; font-size: 10px; letter-spacing: 2px;")
        layout.addWidget(footer)
        layout.addSpacing(26)
        self._effect = QGraphicsOpacityEffect(self)
        self.setGraphicsEffect(self._effect)
        self._effect.setOpacity(1.0)

    def fade_out(self, on_done) -> None:
        animation = QPropertyAnimation(self._effect, b"opacity", self)
        animation.setDuration(520)
        animation.setStartValue(1.0)
        animation.setEndValue(0.0)
        animation.setEasingCurve(QEasingCurve.Type.InOutQuad)
        animation.finished.connect(on_done)
        animation.start()
        self._animation = animation


class TourWindow(QWidget):
    """A short, skippable introduction that appears after the first sign-in."""

    STEPS = [
        ("Start menu", "Everything installed lives here. Press the Aurelia key or click the mark."),
        ("The dock", "Pinned apps, running windows and the network, sound and power tray."),
        ("Files", "Your home folder, connected drives and anything you brought from Windows."),
        ("Apex", "The Aurelia browser. Import bookmarks from Settings → Apex."),
        ("Settings", "Appearance, accounts, privacy, network and display all live here."),
        ("Aurelia AI", "When it arrives, it reads your assistant preference before it does anything."),
        ("Gaming Mode", "Quietens the background and hands priority to the game you are playing."),
    ]

    def __init__(self) -> None:
        super().__init__(None, Qt.WindowType.FramelessWindowHint | Qt.WindowType.WindowStaysOnTopHint)
        self.setAttribute(Qt.WidgetAttribute.WA_TranslucentBackground)
        self.setFixedSize(384, 300)
        screen = QGuiApplication.primaryScreen()
        if screen is not None:
            area = screen.availableGeometry()
            self.move(area.right() - self.width() - 28, area.bottom() - self.height() - 28)
        self.index = 0
        self.setStyleSheet(STYLESHEET)
        layout = QVBoxLayout(self)
        layout.setContentsMargins(0, 0, 0, 0)
        panel = QFrame()
        panel.setStyleSheet("QFrame { background: rgba(11,17,22,0.97); border: 1px solid #2A3A44;"
                            " border-radius: 16px; }")
        inner = QVBoxLayout(panel)
        inner.setContentsMargins(22, 20, 22, 18)
        inner.setSpacing(8)
        self.kicker = label("WELCOME TO AURELIOS", "kicker")
        self.title = label("", "value")
        self.title.setStyleSheet("font-family: 'Playfair Display'; font-size: 24px; color: #F5F0E7;")
        self.body = label("", "hint", True)
        self.body.setMinimumHeight(64)
        inner.addWidget(self.kicker)
        inner.addWidget(self.title)
        inner.addWidget(self.body)
        inner.addStretch(1)
        row = QHBoxLayout()
        skip = QPushButton("Skip")
        skip.setObjectName("quiet")
        skip.clicked.connect(self.finish)
        self.next_button = QPushButton("Next")
        self.next_button.setObjectName("primary")
        self.next_button.clicked.connect(self.advance)
        row.addWidget(skip)
        row.addStretch(1)
        row.addWidget(self.next_button)
        inner.addLayout(row)
        layout.addWidget(panel)
        self._render()

    def _render(self) -> None:
        title, body = self.STEPS[self.index]
        self.title.setText(title)
        self.body.setText(body)
        self.next_button.setText("Finish" if self.index == len(self.STEPS) - 1 else "Next")

    def advance(self) -> None:
        if self.index >= len(self.STEPS) - 1:
            self.finish()
            return
        self.index += 1
        self._render()

    def finish(self) -> None:
        self.close()
        QApplication.quit()


class SetupWindow(QMainWindow):
    def __init__(self, capture: bool = False, restart: bool = False) -> None:
        super().__init__()
        self.capture = capture
        self.setWindowTitle("AureliaOS Setup")
        self.setMinimumSize(1024, 700)
        self.resize(1360, 860)
        icon = Path(st.ICON_PATH)
        if icon.is_file():
            self.setWindowIcon(QIcon(str(icon)))
        self.setWindowFlag(Qt.WindowType.FramelessWindowHint, True)

        self.state = st.load_state()
        if capture:
            self.state.update({
                "full_name": "Alex Rivera", "login_name": "alex", "device_name": "Aurelia-Laptop",
                "completed": True, "license_accepted": True,
                "network": {"ssid": "Aurelia Home", "connected": True, "skipped": False},
            })
        if restart:
            self.state["step"] = 0
            self.state["completed"] = False
        self.hardware = sysint.hardware_info()
        self.install_errors: list[str] = []
        self._tour: Optional[TourWindow] = None
        self._password = ""

        self.central = ParticleField(density=52)
        self.central.set_reduced_motion(self.state.get("animations") == "reduced")
        self.setCentralWidget(self.central)
        self._build_chrome()
        self._build_pages()

        start = 0 if restart else int(self.state.get("step", 0))
        start = max(0, min(len(self.pages) - 1, start))
        if self.state.get("completed") and start in (len(self.pages) - 2, len(self.pages) - 1):
            start = len(self.pages) - 1
        self.go(start, initial=True)

        if not capture:
            self._show_splash()
            self._install_shortcuts()

    # ---------------------------------------------------------------- chrome
    def _build_chrome(self) -> None:
        layout = QVBoxLayout(self.central)
        layout.setContentsMargins(0, 0, 0, 0)
        layout.setSpacing(0)

        top = QWidget()
        top_layout = QHBoxLayout(top)
        top_layout.setContentsMargins(42, 22, 42, 0)
        top_layout.setSpacing(18)
        wordmark = QLabel("AURELIA")
        wordmark.setObjectName("wordmark")
        top_layout.addWidget(wordmark)
        model = QLabel("  SETUP")
        model.setStyleSheet("color: #4C5A64; font-size: 10px; letter-spacing: 3px;")
        top_layout.addWidget(model)
        top_layout.addStretch(1)
        self.step_label = QLabel("")
        self.step_label.setObjectName("step")
        top_layout.addWidget(self.step_label)
        self.accessibility_button = QPushButton("Accessibility")
        self.accessibility_button.setObjectName("quiet")
        self.accessibility_button.setAccessibleName("Toggle accessibility mode")
        self.accessibility_button.clicked.connect(self.toggle_accessibility)
        top_layout.addWidget(self.accessibility_button)
        self.exit_button = QPushButton("Exit")
        self.exit_button.setObjectName("quiet")
        self.exit_button.clicked.connect(self._confirm_exit)
        top_layout.addWidget(self.exit_button)
        layout.addWidget(top)

        self.progress_line = ProgressLine()
        progress_holder = QWidget()
        progress_layout = QVBoxLayout(progress_holder)
        progress_layout.setContentsMargins(42, 16, 42, 0)
        progress_layout.addWidget(self.progress_line)
        layout.addWidget(progress_holder)

        body = QWidget()
        body_layout = QHBoxLayout(body)
        body_layout.setContentsMargins(42, 18, 42, 0)
        body_layout.setSpacing(30)

        self.stack = QStackedWidget()
        self.stack.setMinimumWidth(560)
        left = QVBoxLayout()
        left.setContentsMargins(0, 0, 0, 0)
        left.addWidget(self.stack)
        body_layout.addLayout(left, 1)

        self.preview_panel = QFrame()
        self.preview_panel.setObjectName("card")
        self.preview_panel.setFixedWidth(392)
        self.preview_panel.setSizePolicy(QSizePolicy.Policy.Fixed, QSizePolicy.Policy.Preferred)
        self.preview_layout = QVBoxLayout(self.preview_panel)
        self.preview_layout.setContentsMargins(20, 20, 20, 20)
        self.preview_layout.setSpacing(10)
        body_layout.addWidget(self.preview_panel, 0, Qt.AlignmentFlag.AlignTop)
        layout.addWidget(body, 1)

        footer = QWidget()
        footer_layout = QHBoxLayout(footer)
        footer_layout.setContentsMargins(42, 16, 42, 24)
        footer_layout.setSpacing(14)
        self.back_button = QPushButton("Back")
        self.back_button.setObjectName("quiet")
        self.back_button.setAccessibleName("Go back one step")
        self.back_button.clicked.connect(self.back)
        footer_layout.addWidget(self.back_button)
        footer_layout.addStretch(1)
        self.hint_label = QLabel("")
        self.hint_label.setObjectName("hint")
        footer_layout.addWidget(self.hint_label)
        footer_layout.addSpacing(16)
        self.continue_button = QPushButton("Continue")
        self.continue_button.setObjectName("primary")
        self.continue_button.setAccessibleName("Continue to the next step")
        self.continue_button.setMinimumWidth(150)
        self.continue_button.setDefault(True)
        self.continue_button.setAutoDefault(True)
        self.continue_button.clicked.connect(self.advance)
        footer_layout.addWidget(self.continue_button)
        layout.addWidget(footer)

    def _build_pages(self) -> None:
        self.pages: list[Page] = [
            WelcomePage(self), LanguagePage(self), KeyboardPage(self), NetworkPage(self),
            LicensePage(self), AccountPage(self), DevicePage(self), ImportPage(self),
            PersonalizePage(self), PrivacyPage(self), AiPage(self), GamingPage(self),
            WindowsPage(self), InstallPage(self), FinishPage(self),
        ]
        for page in self.pages:
            self.stack.addWidget(page)

    def _install_shortcuts(self) -> None:
        for sequence in ("Esc", "Alt+Left"):
            shortcut = QShortcut(QKeySequence(sequence), self)
            shortcut.activated.connect(self.back)
        advance = QShortcut(QKeySequence("Ctrl+Return"), self)
        advance.activated.connect(self.advance)

    # ----------------------------------------------------------------- splash
    def _show_splash(self) -> None:
        resuming = int(self.state.get("step", 0)) > 0
        self.splash = Splash(self, resuming=resuming)
        self.splash.setGeometry(self.rect())
        self.splash.raise_()
        self.splash.show()
        QTimer.singleShot(2350, self._end_splash)

    def _end_splash(self) -> None:
        if not hasattr(self, "splash"):
            return
        self.splash.fade_out(self.splash.deleteLater)

    # ------------------------------------------------------------- navigation
    def current_page(self) -> Optional[Page]:
        pages = getattr(self, "pages", None)
        if not pages:
            return None
        index = self.stack.currentIndex()
        if index < 0 or index >= len(pages):
            return None
        return pages[index]

    def _index(self) -> int:
        return self.stack.currentIndex()

    def go(self, index: int, initial: bool = False) -> None:
        index = max(0, min(len(self.pages) - 1, index))
        self.stack.setCurrentIndex(index)
        page = self.pages[index]
        page.enter()
        # Persist the screen the person is actually on, so an interruption
        # resumes here rather than replaying the previous step.
        try:
            st.save_state(self.state, index)
        except OSError:
            pass
        self._update_chrome()
        self._install_preview(page)
        if not self.capture and not initial:
            self._animate_in()

    def _update_chrome(self) -> None:
        index = self._index()
        page = self.pages[index]
        self.step_label.setText(f"{index + 1:02d}  /  {len(self.pages):02d}")
        self.progress_line.set_fraction((index + 1) / len(self.pages))
        self.back_button.setVisible(index > 0 and not isinstance(page, FinishPage))
        self.back_button.setEnabled(index > 0 and not self._installing())
        self.continue_button.setText(page.next_label)
        self.continue_button.setEnabled(True)
        self.hint_label.setText("")
        if isinstance(page, InstallPage):
            self.hint_label.setText("Administrator approval is requested once.")
        if isinstance(page, FinishPage):
            self.hint_label.setText("You can reopen setup from Settings → About this computer.")

    def _installing(self) -> bool:
        page = self.current_page()
        return isinstance(page, InstallPage) and page.worker is not None and page.worker.isRunning()

    def _install_preview(self, page: Page) -> None:
        while self.preview_layout.count():
            item = self.preview_layout.takeAt(0)
            widget = item.widget()
            if widget is not None:
                widget.setParent(None)
        preview = page.preview()
        if preview is None:
            self.preview_panel.setVisible(False)
            return
        self.preview_panel.setVisible(True)
        self.preview_layout.addWidget(preview)
        self.preview_layout.addStretch(1)
        if hasattr(page, "refresh_preview"):
            page.refresh_preview()

    def _animate_in(self) -> None:
        page = self.current_page()
        effect = QGraphicsOpacityEffect(page)
        page.setGraphicsEffect(effect)
        animation = QPropertyAnimation(effect, b"opacity", self)
        animation.setDuration(260)
        animation.setStartValue(0.0)
        animation.setEndValue(1.0)
        animation.setEasingCurve(QEasingCurve.Type.OutCubic)
        animation.finished.connect(lambda: page.setGraphicsEffect(None))
        animation.start()
        self._fade = animation

    def advance(self) -> None:
        page = self.current_page()
        if isinstance(page, InstallPage) and page.worker is not None and page.worker.isRunning():
            return
        if not page.collect():
            return
        st.save_state(self.state, self._index())
        if isinstance(page, FinishPage):
            self.finish()
            return
        self.go(self._index() + 1)

    def back(self) -> None:
        if self._installing():
            return
        if self._index() == 0:
            return
        page = self.current_page()
        if isinstance(page, InstallPage) and self.state.get("completed"):
            return
        st.save_state(self.state, self._index())
        self.go(self._index() - 1)

    def set_continue_enabled(self, value) -> None:
        if value is None:
            return
        self.continue_button.setEnabled(bool(value))

    def set_next_visible(self, visible: bool, text: str = "") -> None:
        if text:
            self.continue_button.setText(text)
        self.continue_button.setVisible(visible)

    def refresh_preview(self) -> None:
        page = self.current_page()
        if page is not None and hasattr(page, "refresh_preview"):
            page.refresh_preview()

    def install_finished(self, ok: bool, errors: list) -> None:
        self.install_errors = [str(error) for error in errors]
        if ok:
            st.save_state(self.state, self._index())

    # ------------------------------------------------------------------ modes
    def toggle_accessibility(self) -> None:
        self._accessible = not getattr(self, "_accessible", False)
        app = QApplication.instance()
        if app is not None:
            app.setStyleSheet(STYLESHEET + (ACCESSIBLE_STYLESHEET if self._accessible else ""))
        self.accessibility_button.setText("Standard text" if self._accessible else "Accessibility")
        if hasattr(self, "central"):
            self.central.set_reduced_motion(self._accessible)

    def _confirm_exit(self) -> None:
        answer = QMessageBox.question(
            self, "Leave setup?",
            "AureliaOS is not configured yet. Your answers are saved and setup resumes where you "
            "stopped the next time it starts.",
            QMessageBox.StandardButton.Discard | QMessageBox.StandardButton.Cancel,
            QMessageBox.StandardButton.Cancel)
        if answer == QMessageBox.StandardButton.Discard:
            st.save_state(self.state, self._index())
            QApplication.quit()

    def finish(self) -> None:
        page = self.pages[-1]
        if isinstance(page, FinishPage):
            page.collect()
        st.save_state(self.state, len(self.pages) - 1)
        sysint.notify("Welcome to AureliaOS",
                      f"Your desktop is ready, {self.state.get('full_name') or 'friend'}.")
        tour = bool(self.state.get("tour"))
        self.close()
        if tour and not self.capture:
            self._tour = TourWindow()
            self._tour.show()
        else:
            QApplication.quit()

    # --------------------------------------------------------------- geometry
    def resizeEvent(self, event) -> None:  # noqa: N802
        super().resizeEvent(event)
        if hasattr(self, "splash") and self.splash is not None:
            self.splash.setGeometry(self.rect())


def capture_splash(window: SetupWindow, directory: Path) -> Path:
    """Render the first-power-on screen so the boot experience is verifiable."""
    app = QApplication.instance()
    splash = Splash(window)
    splash.setGeometry(0, 0, window.width(), window.height())
    splash.show()
    if app is not None:
        for _ in range(3):
            app.processEvents()
    path = directory / "oobe-00-splash.png"
    splash.grab().save(str(path), "PNG")
    splash.hide()
    splash.setParent(None)
    splash.deleteLater()
    if app is not None:
        app.processEvents()
    return path


def sample_capture(window: SetupWindow, directory: Path) -> list[Path]:
    """Render every screen to PNG. Used by --capture and by verification."""
    directory.mkdir(parents=True, exist_ok=True)
    written: list[Path] = []
    app = QApplication.instance()
    window.show()
    if app is not None:
        app.processEvents()
    written.append(capture_splash(window, directory))
    for index, page in enumerate(window.pages):
        window.stack.setCurrentIndex(index)
        page.enter()
        window._update_chrome()
        window._install_preview(page)
        if app is not None:
            # Wi-Fi scanning and volume checks are asynchronous; let them land so
            # the captured screen shows what a person would see a moment later.
            rounds = 24 if page.__class__.__name__ == "NetworkPage" else 3
            for _ in range(rounds):
                app.processEvents()
                if rounds > 3:
                    time.sleep(0.05)
        path = directory / f"oobe-{index + 1:02d}-{page.__class__.__name__.lower()}.png"
        window.grab().save(str(path), "PNG")
        written.append(path)
    return written


def run(argv: Optional[list[str]] = None) -> int:
    argv = list(sys.argv if argv is None else argv)
    capture_dir = ""
    restart = False
    auto = False
    args = argv[1:]
    position = 0
    while position < len(args):
        argument = args[position]
        if argument == "--capture" and position + 1 < len(args):
            capture_dir = args[position + 1]
            position += 2
            continue
        if argument == "--restart":
            restart = True
        elif argument == "--auto":
            auto = True
        position += 1

    app = QApplication([argv[0] if argv else "aurelia-setup"])
    # QFontDatabase needs a QApplication; loading earlier silently adds nothing.
    load_fonts()
    app.setApplicationName(st.APP_NAME)
    app.setApplicationVersion(st.APP_VERSION)
    app.setOrganizationName("AURELIA")
    app.setStyleSheet(STYLESHEET)
    app.setQuitOnLastWindowClosed(False)

    if not capture_dir and not restart and not auto and st.is_complete():
        print("AureliaOS setup has already been completed for this user.")
        return 0
    if not capture_dir and st.state_path().is_file() and auto:
        print("Resuming the AureliaOS setup that was interrupted.")

    window = SetupWindow(capture=bool(capture_dir), restart=restart)
    if capture_dir:
        written = sample_capture(window, Path(capture_dir))
        for path in written:
            print(path)
        return 0
    window.showFullScreen()
    return app.exec()
