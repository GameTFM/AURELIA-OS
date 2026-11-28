"""Aurelia AppBridge desktop UI.

The interface never runs a command by itself: every action calls the appbridge
backend, which owns the Wine processes, and anything destructive asks first.
"""
from __future__ import annotations

import os
import sys
import time
from pathlib import Path

from PyQt6.QtCore import QSize, Qt, QThread, pyqtSignal
from PyQt6.QtGui import QColor, QFont, QIcon, QPainter, QPixmap
from PyQt6.QtWidgets import (
    QApplication, QCheckBox, QComboBox, QDialog, QDialogButtonBox, QFileDialog,
    QFrame, QGridLayout, QHBoxLayout, QHeaderView, QLabel, QLineEdit, QListWidget,
    QListWidgetItem, QMainWindow, QMessageBox, QProgressBar, QPushButton,
    QScrollArea, QSizePolicy, QStackedWidget, QTableWidget, QTableWidgetItem,
    QTextEdit, QVBoxLayout, QWidget,
)

from . import catalog, detect, gpu, installer, library, maintenance, sandbox, util, wine

DARK = {
    "bg": "#080C10", "panel": "#0D141A", "panel_hi": "#111B22", "line": "#233039",
    "ink": "#F5F0E7", "dim": "#B9C2C9", "muted": "#8A97A2", "faint": "#5E6B75",
    "gold": "#D9BE88", "gold_deep": "#B99A5E", "ok": "#8CC9A6", "warn": "#D9BE88",
    "danger": "#E08E86", "teal": "#7FC7B6", "input": "#0A1116",
}
LIGHT = {
    "bg": "#F4F1EA", "panel": "#FFFFFF", "panel_hi": "#FAF7F0", "line": "#DCD5C7",
    "ink": "#1B211F", "dim": "#3F4A46", "muted": "#6B7772", "faint": "#8E9993",
    "gold": "#8A6A2F", "gold_deep": "#6F5524", "ok": "#2F6D4F", "warn": "#8A6A2F",
    "danger": "#9C3B33", "teal": "#2C6B63", "input": "#FFFFFF",
}
DISPLAY = '"Playfair Display", "Noto Serif", Georgia, serif'
UI = 'Inter, "Noto Sans", "DejaVu Sans", sans-serif'


def stylesheet(theme: str) -> str:
    c = DARK if theme == "dark" else LIGHT
    return f"""
QWidget {{ font-family: {UI}; font-size: 13px; color: {c['dim']}; background: transparent; }}
QMainWindow, QDialog {{ background: {c['bg']}; }}
QLabel#wordmark {{ font-family: {DISPLAY}; font-size: 19px; letter-spacing: 5px; color: {c['gold']}; }}
QLabel#kicker {{ font-size: 10px; letter-spacing: 3px; font-weight: 700; color: {c['gold_deep']}; }}
QLabel#title {{ font-family: {DISPLAY}; font-size: 30px; color: {c['ink']}; }}
QLabel#h2 {{ font-family: {DISPLAY}; font-size: 21px; color: {c['ink']}; }}
QLabel#body {{ font-size: 13px; color: {c['dim']}; }}
QLabel#muted {{ font-size: 12px; color: {c['muted']}; }}
QLabel#faint {{ font-size: 11px; color: {c['faint']}; }}
QLabel#value {{ font-size: 13px; color: {c['ink']}; }}
QLabel#stat {{ font-family: {DISPLAY}; font-size: 25px; color: {c['ink']}; }}
QLabel#pill {{ font-size: 11px; padding: 4px 10px; border-radius: 10px;
               background: {c['panel_hi']}; color: {c['ink']}; border: 1px solid {c['line']}; }}
QFrame#card {{ background: {c['panel']}; border: 1px solid {c['line']}; border-radius: 14px; }}
QFrame#rail {{ background: {c['panel']}; border-right: 1px solid {c['line']}; }}
QFrame#divider {{ background: {c['line']}; max-height: 1px; border: 0; }}
QPushButton {{ background: transparent; color: {c['dim']}; border: 1px solid {c['line']};
               border-radius: 9px; padding: 9px 16px; }}
QPushButton:hover {{ background: {c['panel_hi']}; color: {c['ink']}; }}
QPushButton:disabled {{ color: {c['faint']}; border-color: {c['line']}; }}
QPushButton#primary {{ background: {c['gold']}; border-color: {c['gold']}; color: #14100A; font-weight: 700; }}
QPushButton#primary:hover {{ background: {c['gold_deep']}; }}
QPushButton#primary:disabled {{ background: {c['line']}; color: {c['faint']}; border-color: {c['line']}; }}
QPushButton#danger {{ color: {c['danger']}; border-color: {c['danger']}; }}
QPushButton#rail {{ border: 0; text-align: left; padding: 11px 14px; border-radius: 9px; color: {c['muted']}; }}
QPushButton#rail:checked {{ background: {c['panel_hi']}; color: {c['ink']}; font-weight: 600; }}
QPushButton#rail:hover {{ color: {c['ink']}; }}
QPushButton#quiet {{ border: 0; color: {c['muted']}; padding: 6px 8px; }}
QPushButton#quiet:hover {{ color: {c['ink']}; }}
QLineEdit, QComboBox {{ background: {c['input']}; border: 1px solid {c['line']}; border-radius: 8px;
                        padding: 8px 10px; color: {c['ink']}; min-height: 18px; }}
QLineEdit:focus, QComboBox:focus {{ border-color: {c['gold_deep']}; }}
QComboBox QAbstractItemView {{ background: {c['panel']}; color: {c['ink']}; border: 1px solid {c['line']};
                               selection-background-color: {c['panel_hi']}; }}
QCheckBox {{ spacing: 9px; color: {c['dim']}; }}
QCheckBox::indicator {{ width: 16px; height: 16px; border: 1px solid {c['line']}; border-radius: 4px;
                         background: {c['input']}; }}
QCheckBox::indicator:checked {{ background: {c['gold']}; border-color: {c['gold']}; }}
QListWidget, QTableWidget {{ background: {c['panel']}; border: 1px solid {c['line']}; border-radius: 12px;
                             outline: 0; }}
QListWidget::item {{ padding: 11px 12px; border-bottom: 1px solid {c['line']}; color: {c['dim']}; }}
QListWidget::item:selected {{ background: {c['panel_hi']}; color: {c['ink']}; }}
QTableWidget {{ gridline-color: {c['line']}; }}
QHeaderView::section {{ background: {c['panel']}; color: {c['faint']}; border: 0;
                        border-bottom: 1px solid {c['line']}; padding: 8px; font-size: 11px; }}
QTableWidget::item {{ padding: 7px; }}
QTableWidget::item:selected {{ background: {c['panel_hi']}; color: {c['ink']}; }}
QScrollArea {{ border: 0; background: transparent; }}
QScrollBar:vertical {{ background: transparent; width: 8px; margin: 2px; }}
QScrollBar::handle:vertical {{ background: {c['line']}; border-radius: 4px; min-height: 30px; }}
QScrollBar::add-line, QScrollBar::sub-line {{ height: 0; }}
QProgressBar {{ background: {c['panel_hi']}; border: 0; border-radius: 3px; height: 6px; }}
QProgressBar::chunk {{ background: {c['gold']}; border-radius: 3px; }}
QTextEdit {{ background: {c['input']}; border: 1px solid {c['line']}; border-radius: 9px;
             color: {c['dim']}; font-family: "JetBrains Mono", "DejaVu Sans Mono", monospace;
             font-size: 11px; padding: 6px; }}
"""


def label(text: str, name: str = "body", wrap: bool = False) -> QLabel:
    widget = QLabel(text)
    widget.setObjectName(name)
    widget.setWordWrap(wrap)
    widget.setTextInteractionFlags(Qt.TextInteractionFlag.TextSelectableByMouse)
    return widget


def divider() -> QFrame:
    frame = QFrame()
    frame.setObjectName("divider")
    frame.setFixedHeight(1)
    return frame


def status_colour(status: str) -> str:
    return {"supported": "ok", "partial": "warn", "limited": "warn",
            "unsupported": "danger", "installed": "teal", "install-failed": "danger"}.get(status, "muted")


class Worker(QThread):
    progress = pyqtSignal(dict)
    finished_ok = pyqtSignal(dict)

    def __init__(self, function, **kwargs) -> None:
        super().__init__()
        self.function = function
        self.kwargs = kwargs

    def run(self) -> None:  # noqa: D401
        try:
            result = self.function(progress=self.progress.emit, **self.kwargs)
        except Exception as exc:  # surfaced to the dialog, never swallowed
            result = {"ok": False, "error": str(exc)}
        self.finished_ok.emit(result)


class InstallDialog(QDialog):
    installed = pyqtSignal(dict)

    def __init__(self, parent: QWidget | None, path: str, theme: str) -> None:
        super().__init__(parent)
        self.setWindowTitle("Aurelia AppBridge")
        self.setMinimumSize(660, 620)
        self.theme = theme
        self.path = Path(path)
        self.worker: Worker | None = None
        self.assessment = detect.assess(self.path)
        self.setStyleSheet(stylesheet(theme))
        self._build()
        self._install_clicked = False

    def _build(self) -> None:
        a = self.assessment
        layout = QVBoxLayout(self)
        layout.setContentsMargins(26, 22, 26, 20)
        layout.setSpacing(12)

        layout.addWidget(label("WINDOWS APPLICATION DETECTED", "kicker"))
        title = label("Install on AureliaOS?", "title")
        layout.addWidget(title)
        layout.addWidget(label(f'"{a.get("name") or self.path.stem}" can run in its own Windows '
                               "environment, without touching the rest of AureliaOS.", "muted", True))

        card = QFrame()
        card.setObjectName("card")
        grid = QGridLayout(card)
        grid.setContentsMargins(18, 14, 18, 14)
        grid.setHorizontalSpacing(22)
        grid.setVerticalSpacing(8)
        rows = [
            ("Application", a.get("name") or self.path.stem),
            ("Installer", f"{self.path.name} · {util.human_size(a.get('size', 0))}"),
            ("Architecture", f"{a.get('architecture') or 'unknown'} {a.get('bits') or ''}".strip()),
            ("Type", a.get("kind", "").upper()),
            ("Windows version", a.get("recommended_winver", "win10")),
            ("Compatibility", catalog.STATUS_LABELS.get(a.get("status", "untested"), "Untested")),
        ]
        for index, (key, value) in enumerate(rows):
            grid.addWidget(label(key.upper(), "faint"), index, 0)
            grid.addWidget(label(str(value), "value"), index, 1)
        layout.addWidget(card)

        if a.get("requirements"):
            chips = QHBoxLayout()
            chips.setSpacing(6)
            for requirement in a["requirements"][:4]:
                chip = label(requirement, "pill")
                chips.addWidget(chip)
            chips.addStretch(1)
            layout.addLayout(chips)

        for reason in a.get("reasons", [])[:3]:
            tone = "danger" if a.get("rating") == "unsupported" else "muted"
            layout.addWidget(label(f"— {reason}", tone, True))
        for warning in a.get("warnings", [])[:3]:
            layout.addWidget(label(f"— {warning}", "muted", True))
        if a.get("workarounds"):
            box = QFrame()
            box.setObjectName("card")
            box_layout = QVBoxLayout(box)
            box_layout.setContentsMargins(14, 10, 14, 10)
            box_layout.addWidget(label("KNOWN WORKAROUNDS", "faint"))
            for item in a["workarounds"][:4]:
                box_layout.addWidget(label(f"• {item}", "muted", True))
            layout.addWidget(box)

        options = QFrame()
        options.setObjectName("card")
        opt = QVBoxLayout(options)
        opt.setContentsMargins(16, 12, 16, 12)
        opt.setSpacing(8)
        opt.addWidget(label("ENVIRONMENT", "faint"))
        id_row = QHBoxLayout()
        id_row.addWidget(label("Name", "muted"))
        self.id_edit = QLineEdit(a.get("profile_id") or util.slugify(a.get("name", "windows-app")))
        id_row.addWidget(self.id_edit, 1)
        id_row.addWidget(label("Windows", "muted"))
        self.winver = QComboBox()
        self.winver.addItems(["win10", "win11", "win8.1", "win7"])
        self.winver.setCurrentText(a.get("recommended_winver", "win10"))
        id_row.addWidget(self.winver)
        opt.addLayout(id_row)
        self.deps_check = QCheckBox("Install required Windows runtimes "
                                    + (f"({', '.join(a.get('deps', []))})" if a.get("deps") else ""))
        self.deps_check.setChecked(bool(a.get("deps")))
        self.deps_check.setEnabled(bool(a.get("deps")))
        opt.addWidget(self.deps_check)
        self.dxvk_check = QCheckBox("Install Direct3D translation (DXVK) for games and video apps")
        self.dxvk_check.setChecked(bool(a.get("dxvk", True)))
        opt.addWidget(self.dxvk_check)
        self.isolation = QCheckBox("Isolate the application from my home folder")
        self.isolation.setChecked(util.load_settings().get("sandbox") == "isolated")
        self.isolation.setEnabled(sandbox.available())
        if not sandbox.available():
            self.isolation.setToolTip(sandbox.reason_unavailable())
        opt.addWidget(self.isolation)
        layout.addWidget(options)

        self.progress = QProgressBar()
        self.progress.setRange(0, 100)
        self.progress.setValue(0)
        self.progress.setVisible(False)
        layout.addWidget(self.progress)
        self.status = label("", "muted", True)
        layout.addWidget(self.status)

        buttons = QHBoxLayout()
        self.log_button = QPushButton("View install log")
        self.log_button.setObjectName("quiet")
        self.log_button.setVisible(False)
        self.log_button.clicked.connect(self._show_log)
        buttons.addWidget(self.log_button)
        buttons.addStretch(1)
        self.cancel = QPushButton("Cancel")
        self.cancel.clicked.connect(self.reject)
        buttons.addWidget(self.cancel)
        self.install_button = QPushButton("Install")
        self.install_button.setObjectName("primary")
        self.install_button.setEnabled(bool(a.get("can_install")))
        self.install_button.clicked.connect(self._start)
        buttons.addWidget(self.install_button)
        layout.addLayout(buttons)
        self._log_path = ""

    def _start(self) -> None:
        if self.worker is not None:
            return
        self._install_clicked = True
        self.install_button.setEnabled(False)
        self.cancel.setEnabled(False)
        self.progress.setVisible(True)
        self.status.setText("Preparing…")
        self.worker = Worker(
            installer.install,
            source=str(self.path),
            app_id=self.id_edit.text().strip() or None,
            winver=self.winver.currentText(),
            install_deps=self.deps_check.isChecked() and self.deps_check.isEnabled(),
            dxvk=self.dxvk_check.isChecked(),
            sandbox_mode="isolated" if self.isolation.isChecked() else "standard",
            confirm=True,
        )
        self.worker.progress.connect(self._on_progress)
        self.worker.finished_ok.connect(self._on_finished)
        self.worker.start()

    def _on_progress(self, payload: dict) -> None:
        self.progress.setValue(int(payload.get("percent", 0)))
        self.status.setText(str(payload.get("message", "")))

    def _on_finished(self, result: dict) -> None:
        self.worker = None
        self.cancel.setEnabled(True)
        self.cancel.setText("Close")
        self.installed.emit(result)
        if result.get("ok"):
            self.progress.setValue(100)
            self.status.setText("Installed. It is now in your application menu.")
            self.install_button.setText("Done")
            self.install_button.setEnabled(True)
            self.install_button.clicked.disconnect()
            self.install_button.clicked.connect(self.accept)
            return
        self.status.setText(result.get("error", "Installation failed."))
        self._log_path = (result.get("logs") or [""])[-1]
        self.log_button.setVisible(bool(self._log_path))
        self.install_button.setText("Try again")
        self.install_button.setEnabled(True)
        self.install_button.clicked.disconnect()
        self.install_button.clicked.connect(self._retry)

    def _retry(self) -> None:
        self.install_button.setText("Install")
        self.install_button.clicked.disconnect()
        self.install_button.clicked.connect(self._start)
        self.install_button.setEnabled(True)
        self._start()

    def _show_log(self) -> None:
        dialog = LogDialog(self, self._log_path, self.theme)
        dialog.exec()

    def reject(self) -> None:  # noqa: D401
        if self.worker is not None:
            return
        super().reject()


class LogDialog(QDialog):
    def __init__(self, parent, path: str, theme: str) -> None:
        super().__init__(parent)
        self.setWindowTitle("Installation log")
        self.resize(760, 520)
        self.setStyleSheet(stylesheet(theme))
        layout = QVBoxLayout(self)
        layout.setContentsMargins(18, 16, 18, 14)
        layout.addWidget(label(Path(path).name, "kicker"))
        view = QTextEdit()
        view.setReadOnly(True)
        view.setPlainText(util.tail(Path(path), 400) or "The log is empty.")
        layout.addWidget(view, 1)
        close = QPushButton("Close")
        close.clicked.connect(self.accept)
        row = QHBoxLayout()
        row.addStretch(1)
        row.addWidget(close)
        layout.addLayout(row)


class ConfigureDialog(QDialog):
    def __init__(self, parent, record: dict, theme: str) -> None:
        super().__init__(parent)
        self.setWindowTitle(f"Configure {record.get('name')}")
        self.setMinimumWidth(520)
        self.record = record
        self.theme = theme
        self.setStyleSheet(stylesheet(theme))
        layout = QVBoxLayout(self)
        layout.setContentsMargins(22, 20, 22, 16)
        layout.setSpacing(10)
        layout.addWidget(label("COMPATIBILITY", "kicker"))
        layout.addWidget(label(record.get("name", ""), "h2"))

        layout.addWidget(label("Windows version", "faint"))
        self.winver = QComboBox()
        self.winver.addItems(["win10", "win11", "win8.1", "win7"])
        self.winver.setCurrentText(record.get("winver", "win10"))
        layout.addWidget(self.winver)

        layout.addWidget(label("Graphics mode", "faint"))
        self.graphics = QComboBox()
        for key, mode in gpu.MODES.items():
            self.graphics.addItem(mode["label"], key)
        index = self.graphics.findData(record.get("graphics_mode", "balanced"))
        self.graphics.setCurrentIndex(max(0, index))
        layout.addWidget(self.graphics)
        layout.addWidget(label("; ".join(mode["description"] for mode in gpu.MODES.values()), "faint", True))

        self.dxvk = QCheckBox("Use DXVK for Direct3D 9/10/11")
        self.dxvk.setChecked(bool(record.get("dxvk", True)))
        layout.addWidget(self.dxvk)
        self.isolation = QCheckBox("Run isolated (no home folder access)")
        self.isolation.setChecked(record.get("sandbox") == "isolated")
        self.isolation.setEnabled(sandbox.available())
        layout.addWidget(self.isolation)
        self.network = QCheckBox("Allow network access")
        self.network.setChecked(bool(record.get("network", True)))
        layout.addWidget(self.network)
        self.home_files = QCheckBox("Allow access to Documents, Downloads and media")
        self.home_files.setChecked(bool(record.get("home_files", False)))
        layout.addWidget(self.home_files)

        buttons = QDialogButtonBox(QDialogButtonBox.StandardButton.Save
                                   | QDialogButtonBox.StandardButton.Cancel)
        buttons.accepted.connect(self._save)
        buttons.rejected.connect(self.reject)
        layout.addWidget(buttons)

    def _save(self) -> None:
        library.set_graphics(self.record["id"], self.graphics.currentData(),
                             self.dxvk.isChecked())
        library.set_permissions(self.record["id"], network=self.network.isChecked(),
                                home_files=self.home_files.isChecked(),
                                sandbox_mode="isolated" if self.isolation.isChecked() else "standard")
        if self.winver.currentText() != self.record.get("winver"):
            runtime = wine.resolve()
            if runtime:
                wine.set_winver(Path(self.record["prefix"]), runtime, self.winver.currentText(),
                                library.app_dir(self.record["id"]) / "logs/prefix.log")
            updated = library.load(self.record["id"])
            if updated:
                updated["winver"] = self.winver.currentText()
                library.save(updated)
        self.accept()


class MainWindow(QMainWindow):
    def __init__(self, install_file: str | None = None) -> None:
        super().__init__()
        self.setWindowTitle("Aurelia AppBridge")
        self.resize(1180, 760)
        self.theme = util.load_settings().get("theme", "dark")
        self.settings = util.load_settings()
        self.selected_app = ""
        self.install_file = install_file
        self.setStyleSheet(stylesheet(self.theme))
        self._build()
        self.refresh_all()
        if install_file:
            self.open_installer(install_file)

    # ------------------------------------------------------------------ build
    def _build(self) -> None:
        root = QWidget()
        self.setCentralWidget(root)
        layout = QHBoxLayout(root)
        layout.setContentsMargins(0, 0, 0, 0)
        layout.setSpacing(0)

        rail = QFrame()
        rail.setObjectName("rail")
        rail.setFixedWidth(232)
        rail_layout = QVBoxLayout(rail)
        rail_layout.setContentsMargins(20, 22, 20, 18)
        rail_layout.setSpacing(6)
        rail_layout.addWidget(label("AURELIA", "wordmark"))
        rail_layout.addWidget(label("APP BRIDGE", "kicker"))
        rail_layout.addSpacing(22)

        self.nav_buttons: list[QPushButton] = []
        for index, (name, icon_text) in enumerate((("Dashboard", ""), ("Applications", ""),
                                                   ("Environments", ""), ("Settings", ""))):
            button = QPushButton(f"  {name}")
            button.setObjectName("rail")
            button.setCheckable(True)
            button.setChecked(index == 0)
            button.setCursor(Qt.CursorShape.PointingHandCursor)
            button.clicked.connect(lambda _=False, i=index: self.go(i))
            rail_layout.addWidget(button)
            self.nav_buttons.append(button)
        rail_layout.addStretch(1)
        self.rail_status = label("", "faint", True)
        rail_layout.addWidget(self.rail_status)
        rail_layout.addSpacing(8)
        theme_button = QPushButton("Light theme" if self.theme == "dark" else "Dark theme")
        theme_button.setObjectName("quiet")
        theme_button.clicked.connect(self.toggle_theme)
        rail_layout.addWidget(theme_button)
        layout.addWidget(rail)

        body = QWidget()
        body_layout = QVBoxLayout(body)
        body_layout.setContentsMargins(30, 22, 30, 22)
        body_layout.setSpacing(14)
        self.stack = QStackedWidget()
        self.stack.addWidget(self._dashboard())
        self.stack.addWidget(self._applications())
        self.stack.addWidget(self._environments())
        self.stack.addWidget(self._settings())
        body_layout.addWidget(self.stack, 1)
        layout.addWidget(body, 1)

    def _page(self) -> tuple[QWidget, QVBoxLayout]:
        page = QWidget()
        layout = QVBoxLayout(page)
        layout.setContentsMargins(0, 0, 0, 0)
        layout.setSpacing(14)
        return page, layout

    def _dashboard(self) -> QWidget:
        page, layout = self._page()
        header = QHBoxLayout()
        titles = QVBoxLayout()
        titles.addWidget(label("WINDOWS APPLICATIONS", "kicker"))
        titles.addWidget(label("AppBridge", "title"))
        header.addLayout(titles)
        header.addStretch(1)
        install = QPushButton("Install Windows app")
        install.setObjectName("primary")
        install.clicked.connect(self.pick_installer)
        header.addWidget(install)
        layout.addLayout(header)
        layout.addWidget(label("Run Windows software in isolated environments, launched from your "
                               "own application menu.", "muted", True))

        stats = QHBoxLayout()
        stats.setSpacing(12)
        self.stat_apps = self._stat_card(stats, "INSTALLED", "0")
        self.stat_envs = self._stat_card(stats, "ENVIRONMENTS", "0")
        self.stat_gpu = self._stat_card(stats, "GRAPHICS", "—")
        self.stat_runtime = self._stat_card(stats, "RUNTIME", "—")
        layout.addLayout(stats)

        mid = QHBoxLayout()
        mid.setSpacing(14)
        recent_card = QFrame()
        recent_card.setObjectName("card")
        recent_layout = QVBoxLayout(recent_card)
        recent_layout.setContentsMargins(18, 16, 18, 16)
        recent_layout.addWidget(label("RECENT", "faint"))
        self.recent_list = QVBoxLayout()
        self.recent_list.setSpacing(6)
        recent_layout.addLayout(self.recent_list)
        recent_layout.addStretch(1)
        mid.addWidget(recent_card, 1)

        alert_card = QFrame()
        alert_card.setObjectName("card")
        alert_layout = QVBoxLayout(alert_card)
        alert_layout.setContentsMargins(18, 16, 18, 16)
        alert_layout.addWidget(label("COMPATIBILITY NOTES", "faint"))
        self.alert_label = label("", "muted", True)
        alert_layout.addWidget(self.alert_label)
        alert_layout.addStretch(1)
        mid.addWidget(alert_card, 1)
        layout.addLayout(mid, 1)

        components = QFrame()
        components.setObjectName("card")
        comp_layout = QHBoxLayout(components)
        comp_layout.setContentsMargins(18, 14, 18, 14)
        self.component_summary = label("", "muted", True)
        comp_layout.addWidget(self.component_summary, 1)
        manage = QPushButton("Manage components")
        manage.clicked.connect(lambda: self.go(3))
        comp_layout.addWidget(manage)
        layout.addWidget(components)
        return page

    def _stat_card(self, row: QHBoxLayout, title: str, value: str) -> QLabel:
        card = QFrame()
        card.setObjectName("card")
        card.setMinimumHeight(92)
        card_layout = QVBoxLayout(card)
        card_layout.setContentsMargins(16, 13, 16, 13)
        card_layout.addWidget(label(title, "faint"))
        number = label(value, "stat")
        card_layout.addWidget(number)
        row.addWidget(card, 1)
        return number

    def _applications(self) -> QWidget:
        page, layout = self._page()
        header = QHBoxLayout()
        titles = QVBoxLayout()
        titles.addWidget(label("LIBRARY", "kicker"))
        titles.addWidget(label("Installed applications", "title"))
        header.addLayout(titles)
        header.addStretch(1)
        install = QPushButton("Install")
        install.setObjectName("primary")
        install.clicked.connect(self.pick_installer)
        header.addWidget(install)
        layout.addLayout(header)

        split = QHBoxLayout()
        split.setSpacing(14)
        self.app_list = QListWidget()
        self.app_list.setMinimumWidth(330)
        self.app_list.currentRowChanged.connect(self._select_app)
        split.addWidget(self.app_list, 2)

        self.detail_panel = QFrame()
        self.detail_panel.setObjectName("card")
        detail_layout = QVBoxLayout(self.detail_panel)
        detail_layout.setContentsMargins(22, 20, 22, 18)
        detail_layout.setSpacing(8)
        self.detail_title = label("Select an application", "h2")
        self.detail_sub = label("Installed Windows applications appear here.", "muted", True)
        detail_layout.addWidget(self.detail_title)
        detail_layout.addWidget(self.detail_sub)
        detail_layout.addWidget(divider())
        self.detail_grid = QGridLayout()
        self.detail_grid.setVerticalSpacing(6)
        detail_layout.addLayout(self.detail_grid)
        self.detail_notes = label("", "muted", True)
        detail_layout.addWidget(self.detail_notes)
        detail_layout.addStretch(1)
        actions = QHBoxLayout()
        self.launch_button = QPushButton("Launch")
        self.launch_button.setObjectName("primary")
        self.launch_button.clicked.connect(self.launch_selected)
        self.repair_button = QPushButton("Repair")
        self.repair_button.clicked.connect(self.repair_selected)
        self.config_button = QPushButton("Configure")
        self.config_button.clicked.connect(self.configure_selected)
        self.remove_button = QPushButton("Uninstall")
        self.remove_button.setObjectName("danger")
        self.remove_button.clicked.connect(self.uninstall_selected)
        for button in (self.launch_button, self.repair_button, self.config_button, self.remove_button):
            button.setEnabled(False)
            actions.addWidget(button)
        detail_layout.addLayout(actions)
        split.addWidget(self.detail_panel, 3)
        layout.addLayout(split, 1)
        return page

    def _environments(self) -> QWidget:
        page, layout = self._page()
        layout.addWidget(label("ISOLATION", "kicker"))
        layout.addWidget(label("Windows environments", "title"))
        layout.addWidget(label("Each application can own a separate Wine prefix, with its own Windows "
                               "version, dependencies and backups.", "muted", True))
        self.env_table = QTableWidget(0, 5)
        self.env_table.setHorizontalHeaderLabels(["Application", "Windows", "Size", "Wine", "Backups"])
        self.env_table.verticalHeader().setVisible(False)
        self.env_table.horizontalHeader().setSectionResizeMode(0, QHeaderView.ResizeMode.Stretch)
        self.env_table.setSelectionBehavior(QTableWidget.SelectionBehavior.SelectRows)
        self.env_table.setEditTriggers(QTableWidget.EditTrigger.NoEditTriggers)
        layout.addWidget(self.env_table, 1)
        row = QHBoxLayout()
        backup = QPushButton("Back up")
        backup.clicked.connect(lambda: self._env_action("backup"))
        restore = QPushButton("Restore")
        restore.clicked.connect(lambda: self._env_action("restore"))
        reset = QPushButton("Reset")
        reset.clicked.connect(lambda: self._env_action("reset"))
        delete = QPushButton("Delete")
        delete.setObjectName("danger")
        delete.clicked.connect(lambda: self._env_action("delete"))
        row.addWidget(backup)
        row.addWidget(restore)
        row.addWidget(reset)
        row.addWidget(delete)
        row.addStretch(1)
        refresh = QPushButton("Refresh")
        refresh.setObjectName("quiet")
        refresh.clicked.connect(self.refresh_environments)
        row.addWidget(refresh)
        layout.addLayout(row)
        return page

    def _settings(self) -> QWidget:
        page, layout = self._page()
        layout.addWidget(label("CONFIGURATION", "kicker"))
        layout.addWidget(label("Settings", "title"))
        scroll = QScrollArea()
        scroll.setWidgetResizable(True)
        content = QWidget()
        settings_layout = QVBoxLayout(content)
        settings_layout.setContentsMargins(0, 0, 8, 0)
        settings_layout.setSpacing(12)

        runtime_card = QFrame()
        runtime_card.setObjectName("card")
        runtime_layout = QVBoxLayout(runtime_card)
        runtime_layout.setContentsMargins(18, 14, 18, 14)
        runtime_layout.addWidget(label("WINE RUNTIME", "faint"))
        self.runtime_combo = QComboBox()
        runtime_layout.addWidget(self.runtime_combo)
        self.runtime_note = label("", "faint", True)
        runtime_layout.addWidget(self.runtime_note)
        self.install_components = QPushButton("Install compatibility components")
        self.install_components.clicked.connect(self.install_components_clicked)
        runtime_layout.addWidget(self.install_components)
        settings_layout.addWidget(runtime_card)

        defaults = QFrame()
        defaults.setObjectName("card")
        default_layout = QGridLayout(defaults)
        default_layout.setContentsMargins(18, 14, 18, 14)
        default_layout.setVerticalSpacing(10)
        default_layout.addWidget(label("DEFAULTS", "faint"), 0, 0, 1, 2)
        self.winver_combo = QComboBox()
        self.winver_combo.addItems(["win10", "win11", "win8.1", "win7"])
        self.winver_combo.setCurrentText(self.settings.get("default_winver", "win10"))
        self.graphics_combo = QComboBox()
        for key, mode in gpu.MODES.items():
            self.graphics_combo.addItem(mode["label"], key)
        self.graphics_combo.setCurrentIndex(max(0, self.graphics_combo.findData(
            self.settings.get("graphics_mode", "balanced"))))
        self.dxvk_check = QCheckBox("Use DXVK by default")
        self.dxvk_check.setChecked(bool(self.settings.get("dxvk", True)))
        self.network_check = QCheckBox("Allow network access by default")
        self.network_check.setChecked(bool(self.settings.get("allow_network", True)))
        self.isolation_check = QCheckBox("Isolate new applications by default")
        self.isolation_check.setChecked(self.settings.get("sandbox") == "isolated")
        self.isolation_check.setEnabled(sandbox.available())
        default_layout.addWidget(label("Windows version", "muted"), 1, 0)
        default_layout.addWidget(self.winver_combo, 1, 1)
        default_layout.addWidget(label("Graphics mode", "muted"), 2, 0)
        default_layout.addWidget(self.graphics_combo, 2, 1)
        default_layout.addWidget(self.dxvk_check, 3, 0, 1, 2)
        default_layout.addWidget(self.network_check, 4, 0, 1, 2)
        default_layout.addWidget(self.isolation_check, 5, 0, 1, 2)
        settings_layout.addWidget(defaults)
        save = QPushButton("Save defaults")
        save.setObjectName("primary")
        save.clicked.connect(self.save_defaults)
        settings_layout.addWidget(save, 0, Qt.AlignmentFlag.AlignLeft)

        components = QFrame()
        components.setObjectName("card")
        comp_layout = QVBoxLayout(components)
        comp_layout.setContentsMargins(18, 14, 18, 14)
        comp_layout.addWidget(label("COMPATIBILITY COMPONENTS", "faint"))
        self.component_text = label("", "muted", True)
        comp_layout.addWidget(self.component_text)
        row = QHBoxLayout()
        check = QPushButton("Check for updates")
        check.clicked.connect(self.check_updates)
        row.addWidget(check)
        self.update_button = QPushButton("Install updates")
        self.update_button.setObjectName("primary")
        self.update_button.setEnabled(False)
        self.update_button.clicked.connect(self.apply_updates)
        row.addWidget(self.update_button)
        row.addStretch(1)
        comp_layout.addLayout(row)
        settings_layout.addWidget(components)

        sandbox_card = QFrame()
        sandbox_card.setObjectName("card")
        sandbox_layout = QVBoxLayout(sandbox_card)
        sandbox_layout.setContentsMargins(18, 14, 18, 14)
        sandbox_layout.addWidget(label("SECURITY", "faint"))
        sandbox_layout.addWidget(label(sandbox.describe()["caveat"], "muted", True))
        sandbox_layout.addWidget(label(sandbox.reason_unavailable() if not sandbox.available()
                                        else "Isolation is available on this machine.", "faint", True))
        settings_layout.addWidget(sandbox_card)
        settings_layout.addStretch(1)
        scroll.setWidget(content)
        layout.addWidget(scroll, 1)
        return page

    # ----------------------------------------------------------------- actions
    def go(self, index: int) -> None:
        self.stack.setCurrentIndex(index)
        for position, button in enumerate(self.nav_buttons):
            button.setChecked(position == index)
        if index == 2:
            self.refresh_environments()
        if index == 3:
            self.refresh_components()

    def toggle_theme(self) -> None:
        self.theme = "light" if self.theme == "dark" else "dark"
        self.settings["theme"] = self.theme
        util.save_settings(self.settings)
        self.setStyleSheet(stylesheet(self.theme))
        for button in self.findChildren(QPushButton):
            if button.text() in {"Light theme", "Dark theme"}:
                button.setText("Light theme" if self.theme == "dark" else "Dark theme")

    def pick_installer(self) -> None:
        path, _filter = QFileDialog.getOpenFileName(
            self, "Choose a Windows application", str(Path.home() / "Downloads"),
            "Windows installers (*.exe *.msi *.msix *.bat *.cmd *.reg *.dll);;All files (*)")
        if path:
            self.open_installer(path)

    def open_installer(self, path: str) -> None:
        dialog = InstallDialog(self, path, self.theme)
        dialog.installed.connect(lambda _result: self.refresh_all())
        dialog.exec()

    def refresh_all(self) -> None:
        self.refresh_dashboard()
        self.refresh_apps()
        self.refresh_environments()
        self.refresh_components()

    def refresh_dashboard(self) -> None:
        apps = library.list_apps()
        self.stat_apps.setText(str(len(apps)))
        environments = [item for item in util.prefixes_dir().iterdir() if item.is_dir()]
        self.stat_envs.setText(str(len(environments)))
        report = gpu.report()
        self.stat_gpu.setText(report.get("vendor", "unknown"))
        runtime = wine.resolve()
        self.stat_runtime.setText(f"Wine {runtime.get('version', '—')}" if runtime else "Not installed")
        self.rail_status.setText(
            f"{len(apps)} Windows app{'s' if len(apps) != 1 else ''}\n"
            f"{len(environments)} environment{'s' if len(environments) != 1 else ''}\n"
            f"{runtime.get('version', 'no Wine') if runtime else 'no Wine'}")

        while self.recent_list.count():
            item = self.recent_list.takeAt(0)
            widget = item.widget()
            if widget:
                widget.deleteLater()
        ordered = sorted(apps, key=lambda item: item.get("last_launched") or "", reverse=True)[:4]
        if not ordered:
            self.recent_list.addWidget(label("Nothing installed yet. Open an EXE or MSI to begin.", "muted", True))
        for app in ordered:
            row = QHBoxLayout()
            row.addWidget(label(app.get("name", app["id"]), "value"))
            row.addStretch(1)
            row.addWidget(label(app.get("last_launched", "never")[:16] or "never", "faint"))
            holder = QWidget()
            holder.setLayout(row)
            self.recent_list.addWidget(holder)

        notes = []
        if not wine.resolve():
            notes.append("Wine is not installed yet, so installers cannot run.")
        if not sandbox.available():
            notes.append("Isolated mode is unavailable: " + sandbox.reason_unavailable())
        notes.append("Wine applications are not sandboxed unless you enable isolation.")
        self.alert_label.setText("\n\n".join(notes))

    def refresh_apps(self) -> None:
        selected = self.selected_app
        self.app_list.blockSignals(True)
        self.app_list.clear()
        apps = library.list_apps()
        for app in apps:
            item = QListWidgetItem(f"{app.get('name', app['id'])}   ·   "
                                   f"{catalog.STATUS_LABELS.get(app.get('status'), 'Installed')}")
            item.setData(Qt.ItemDataRole.UserRole, app["id"])
            item.setToolTip(f"{app.get('exe', '')}\n{app.get('prefix', '')}")
            self.app_list.addItem(item)
        self.app_list.blockSignals(False)
        if apps:
            index = next((i for i, app in enumerate(apps) if app["id"] == selected), 0)
            self.app_list.setCurrentRow(index)
        else:
            self._show_detail(None)

    def _select_app(self, row: int) -> None:
        item = self.app_list.item(row)
        if not item:
            self._show_detail(None)
            return
        self.selected_app = item.data(Qt.ItemDataRole.UserRole)
        self._show_detail(library.load(self.selected_app))

    def _clear_detail(self) -> None:
        while self.detail_grid.count():
            entry = self.detail_grid.takeAt(0)
            widget = entry.widget()
            if widget:
                widget.deleteLater()

    def _show_detail(self, record: dict | None) -> None:
        self._clear_detail()
        enabled = bool(record)
        for button in (self.launch_button, self.repair_button, self.config_button, self.remove_button):
            button.setEnabled(enabled)
        if not record:
            self.detail_title.setText("Select an application")
            self.detail_sub.setText("Installed Windows applications appear here.")
            self.detail_notes.setText("")
            return
        self.detail_title.setText(record.get("name", record["id"]))
        self.detail_sub.setText(f"{record.get('vendor') or 'Unknown vendor'} · "
                                f"{catalog.CATEGORIES.get(record.get('category'), 'Other')} · "
                                f"{catalog.STATUS_LABELS.get(record.get('status'), 'Installed')}")
        rows = [
            ("Version", record.get("version", "Unknown")),
            ("Executable", Path(record.get("exe") or "").name or "not found"),
            ("Environment", record.get("prefix", "")),
            ("Windows", record.get("winver", "")),
            ("Wine", record.get("wine_version", "") or record.get("wine_path", "")),
            ("Dependencies", ", ".join(record.get("deps") or []) or "none"),
            ("Graphics", f"{record.get('graphics_mode', 'balanced')}"
                         + (" · DXVK" if record.get("dxvk") else " · WineD3D")),
            ("Isolation", record.get("sandbox", "standard")),
            ("Last launched", record.get("last_launched") or "never"),
        ]
        for index, (key, value) in enumerate(rows):
            self.detail_grid.addWidget(label(key.upper(), "faint"), index, 0)
            self.detail_grid.addWidget(label(str(value), "value"), index, 1)
        self.detail_notes.setText(record.get("notes", ""))

    def launch_selected(self) -> None:
        if not self.selected_app:
            return
        result = library.launch(self.selected_app)
        if not result.get("ok"):
            QMessageBox.warning(self, "Could not start the application", result.get("error", ""))
        else:
            self.statusBar().showMessage("Started", 3000)
        self.refresh_dashboard()

    def repair_selected(self) -> None:
        if not self.selected_app:
            return
        answer = QMessageBox.question(
            self, "Repair application?",
            "The installer will run again in the same environment. Your files stay in place.",
            QMessageBox.StandardButton.Yes | QMessageBox.StandardButton.Cancel)
        if answer != QMessageBox.StandardButton.Yes:
            return
        result = installer.repair(self.selected_app, confirm=True)
        if not result.get("ok"):
            QMessageBox.warning(self, "Repair did not finish", result.get("error", "See the log."))
        self.refresh_all()

    def configure_selected(self) -> None:
        record = library.load(self.selected_app)
        if not record:
            return
        dialog = ConfigureDialog(self, record, self.theme)
        if dialog.exec() == QDialog.DialogCode.Accepted:
            self.refresh_apps()
            self.refresh_dashboard()

    def uninstall_selected(self) -> None:
        record = library.load(self.selected_app)
        if not record:
            return
        answer = QMessageBox.question(
            self, "Uninstall application?",
            f"Remove {record.get('name')} and its Windows environment? "
            "The installer file is kept unless you remove it manually.",
            QMessageBox.StandardButton.Yes | QMessageBox.StandardButton.Cancel,
            QMessageBox.StandardButton.Cancel)
        if answer != QMessageBox.StandardButton.Yes:
            return
        library.uninstall(self.selected_app, keep_installer=True)
        self.selected_app = ""
        self.refresh_all()

    def refresh_environments(self) -> None:
        apps = library.list_apps()
        self.env_table.setRowCount(len(apps))
        for row, app in enumerate(apps):
            prefix = Path(app.get("prefix") or "")
            size = util.human_size(util.directory_size(prefix)) if prefix.is_dir() else "missing"
            values = [app.get("name", app["id"]), app.get("winver", ""), size,
                      app.get("wine_version", ""), str(len(wine.list_backups(app["id"])))]
            for column, value in enumerate(values):
                cell = QTableWidgetItem(str(value))
                cell.setData(Qt.ItemDataRole.UserRole, app["id"])
                self.env_table.setItem(row, column, cell)
        self.env_table.resizeColumnsToContents()
        self.env_table.horizontalHeader().setSectionResizeMode(0, QHeaderView.ResizeMode.Stretch)

    def _env_action(self, action: str) -> None:
        row = self.env_table.currentRow()
        if row < 0:
            QMessageBox.information(self, "Select an environment", "Choose an application first.")
            return
        cell = self.env_table.item(row, 0)
        app_id = cell.data(Qt.ItemDataRole.UserRole) if cell else ""
        if not app_id:
            return
        if action == "backup":
            result = maintenance.backup_app(app_id)
        elif action == "restore":
            result = maintenance.restore_app(app_id)
        elif action == "reset":
            if QMessageBox.question(self, "Reset environment?",
                                    "All Windows files for this application will be deleted. "
                                    "You can reinstall from the kept installer.",
                                    QMessageBox.StandardButton.Yes | QMessageBox.StandardButton.Cancel
                                    ) != QMessageBox.StandardButton.Yes:
                return
            record = library.load(app_id)
            runtime = wine.resolve()
            if not record or not runtime:
                return
            log = library.app_dir(app_id) / "logs/prefix.log"
            wine.reset_prefix(Path(record["prefix"]), runtime, log)
            result = {"ok": True}
        elif action == "delete":
            if QMessageBox.question(self, "Delete environment?",
                                    "The environment is deleted but the application entry stays, "
                                    "marked as broken.",
                                    QMessageBox.StandardButton.Yes | QMessageBox.StandardButton.Cancel
                                    ) != QMessageBox.StandardButton.Yes:
                return
            import shutil

            record = library.load(app_id)
            if record:
                shutil.rmtree(Path(record["prefix"]), ignore_errors=True)
                record["status"] = "broken"
                library.save(record)
            result = {"ok": True}
        else:
            result = {"ok": False}
        if not result.get("ok"):
            QMessageBox.warning(self, "Action failed", result.get("error", "Unknown error"))
        self.refresh_all()

    def refresh_components(self) -> None:
        components = maintenance.components()
        runtime = components.get("wine") or {}
        self.runtime_combo.clear()
        for item in components.get("wine_alternatives", []):
            suffix = " (Proton, experimental)" if item.get("experimental") else ""
            self.runtime_combo.addItem(f"{item['path']} · {item.get('version', 'unknown')}{suffix}",
                                       item["path"])
        if runtime.get("path"):
            index = self.runtime_combo.findData(runtime["path"])
            if index >= 0:
                self.runtime_combo.setCurrentIndex(index)
        self.runtime_note.setText(
            "Wine is installed." if runtime else
            "Wine is not installed. AppBridge can install Wine, winetricks, DXVK, icoutils and "
            "bubblewrap from the AureliaOS archive.")
        self.install_components.setVisible(not bool(runtime))
        dxvk = components.get("dxvk", {})
        vkd3d = components.get("vkd3d", {})
        self.component_text.setText(
            f"Wine: {runtime.get('version') or 'not installed'}\n"
            f"winetricks: {components.get('winetricks', {}).get('version') or 'not installed'}\n"
            f"DXVK: {dxvk.get('package') or 'not installed'}"
            f"{' · setup tool available' if dxvk.get('setup_tool') else ''}\n"
            f"VKD3D-Proton: {'available via Proton' if vkd3d.get('available') else 'not available'}\n"
            f"bubblewrap: {components.get('sandbox', {}).get('bwrap') or 'not installed'}")
        self.update_button.setEnabled(False)

    def save_defaults(self) -> None:
        self.settings.update({
            "default_winver": self.winver_combo.currentText(),
            "graphics_mode": self.graphics_combo.currentData(),
            "dxvk": self.dxvk_check.isChecked(),
            "allow_network": self.network_check.isChecked(),
            "sandbox": "isolated" if self.isolation_check.isChecked() else "standard",
            "wine_path": self.runtime_combo.currentData() or "",
            "theme": self.theme,
        })
        util.save_settings(self.settings)
        self.statusBar().showMessage("Defaults saved", 2500)

    def install_components_clicked(self) -> None:
        answer = QMessageBox.question(
            self, "Install compatibility components?",
            "AppBridge will install Wine, winetricks, DXVK, icoutils, cabextract, bubblewrap and "
            "Vulkan tools from the AureliaOS archive. Administrator approval is requested once.",
            QMessageBox.StandardButton.Yes | QMessageBox.StandardButton.Cancel)
        if answer != QMessageBox.StandardButton.Yes:
            return
        result = maintenance.install_components(confirm=True)
        if not result.get("ok"):
            QMessageBox.warning(self, "Installation failed",
                                result.get("error", "") + "\n" + result.get("output", "")[-600:])
        self.refresh_all()

    def check_updates(self) -> None:
        report = maintenance.updates()
        pending = report.get("updates", [])
        if pending:
            self.component_text.setText(self.component_text.text()
                                        + f"\n\nUpdates available: {', '.join(pending)}")
            self.update_button.setEnabled(True)
        else:
            self.statusBar().showMessage("Compatibility components are up to date", 4000)

    def apply_updates(self) -> None:
        if QMessageBox.question(
                self, "Install compatibility updates?",
                "Wine and DXVK updates can break existing environments. AppBridge backs up nothing "
                "automatically: back up important environments first.",
                QMessageBox.StandardButton.Yes | QMessageBox.StandardButton.Cancel
                ) != QMessageBox.StandardButton.Yes:
            return
        result = maintenance.upgrade(maintenance.updates().get("updates", []), confirm=True)
        if not result.get("ok"):
            QMessageBox.warning(self, "Update failed", result.get("error", "") or result.get("output", "")[-600:])
        self.refresh_components()


def run_ui(install_file: str | None = None) -> int:
    app = QApplication.instance() or QApplication(sys.argv[:1])
    app.setApplicationName("Aurelia AppBridge")
    app.setOrganizationName("AURELIA")
    window = MainWindow(install_file)
    window.show()
    return app.exec()
