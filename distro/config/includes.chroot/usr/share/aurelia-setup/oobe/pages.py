"""The thirteen setup screens and their live previews.

Each page owns its layout and validates itself in ``collect()``. Pages only
write to memory; the system is changed once, on the installation screen, so
nothing is half-applied while somebody is still choosing.
"""
from __future__ import annotations

import os
import re
import time
from pathlib import Path
from typing import Callable, Optional

from PyQt6.QtCore import QRectF, QSize, Qt, QThread, QTimer, pyqtSignal
from PyQt6.QtGui import QColor, QFont, QPainter, QPainterPath, QPen, QPixmap
from PyQt6.QtWidgets import (
    QButtonGroup, QCheckBox, QColorDialog, QComboBox, QFileDialog, QFrame,
    QGridLayout, QHBoxLayout, QLabel, QLineEdit, QMessageBox, QProgressBar,
    QPushButton, QRadioButton, QScrollArea, QSizePolicy, QTextEdit, QVBoxLayout,
    QWidget,
)

from . import state as st
from . import system as sysint
from .theme import (
    FAINT, GOLD, INK, INK_DIM, LINE, MUTED, DesktopPreview, KeyboardPreview,
    LogoMark, Segmented, StrengthMeter, Toggle, accent_colour,
)

GREETINGS = {
    "en": "Good evening",
    "es": "Buenas noches",
    "fr": "Bonsoir",
    "de": "Guten Abend",
    "hi": "शुभ संध्या",
    "pt": "Boa noite",
    "ja": "こんばんは",
    "zh": "晚上好",
}

TERMS_TEXT = """AURELIA OS TERMS OF SERVICE — version 2026-11

1. What this software is
AureliaOS is a complete operating system built on free software. It includes the Linux kernel, KDE Plasma, the Apex browser and the Aurelia applications. You may use it on any computer you own or are authorised to use.

2. Your licence
The operating system is provided under the free software licences listed in /usr/share/doc and in the About panel of Settings. Those licences give you the right to run, study, change and share the software. Nothing in this agreement removes those rights.

3. Your responsibility
You are responsible for what you do with this computer, for the accounts you create and for the data you store on it. Keep your password safe; encryption and backups protect you only when they are configured and the keys are held securely.

4. Updates
AureliaOS installs security updates when you allow it. Updates can change the system, and a failed update can leave a computer unbootable if it is interrupted. Keep backups of anything you cannot replace.

5. No warranty
The software is provided "as is", without warranty of any kind. To the extent permitted by law, the AureliaOS project is not liable for lost data, lost time or damage arising from the use of this software.

6. Ending this agreement
You may stop using AureliaOS at any time. Because it runs locally, no account needs to be closed and no permission is required.
"""

PRIVACY_TEXT = """AURELIA OS PRIVACY POLICY — version 2026-11

The short version: AureliaOS does not have a telemetry client. Your files, browsing history, notes and photographs stay on this computer unless you deliberately send them somewhere.

What stays on this computer
• Your account, password hash, files, settings and application data.
• The setup choices you make here, stored in your home directory so setup can resume.
• A local record that setup was completed, so the wizard does not appear again.

What leaves this computer
• Nothing by default. The network screen connects you to Wi-Fi, and the update service downloads security fixes; both are ordinary network requests.
• If you enable diagnostic reports, KDE's crash handler may send an anonymous crash report.
• If you install Flathub applications, your computer contacts the Flathub service.

Location
Location services are off unless you switch them on. When enabled, applications must still ask for permission and Plasma records that permission locally.

Search and recommendations
Recommendations are computed locally from your own use. There is no advertising identifier and no profile is uploaded.

Your choices
Every toggle on the privacy screen can be changed later in Settings → Privacy. You can audit what is stored by reading ~/.config/aurelia/.
"""

SOFTWARE_TEXT = """AURELIOS 1.0 "SOLSTICE" — SOFTWARE INFORMATION

Desktop        KDE Plasma, Wayland session
Browser        Apex
Installer      Calamares
Boot           GRUB 2 with the Aurelia theme, Plymouth splash
Updates        apt with the Aurelia update guard and automatic security fixes
Recovery       Aurelia Recovery, Safe Mode and Backup & Restore (restic)

Components and their licences are listed in /usr/share/doc. The Aurelia
wallpapers, wordmark and sound design are licensed CC BY-SA 4.0. The Playfair
Display typeface is used under the SIL Open Font License.

This build contains no proprietary telemetry, no advertising identifier and no
mandatory online account.
"""


# ------------------------------------------------------------------- workers
class Worker(QThread):
    result = pyqtSignal(object)

    def __init__(self, function: Callable[[], object], parent: QWidget | None = None) -> None:
        super().__init__(parent)
        self._function = function

    def run(self) -> None:
        try:
            value = self._function()
        except Exception as exc:  # surfaced in the UI, never swallowed
            value = exc
        self.result.emit(value)


# ------------------------------------------------------------------- helpers
def label(text: str, role: str = "body", wrap: bool = False) -> QLabel:
    widget = QLabel(text)
    widget.setObjectName(role)
    widget.setSizePolicy(QSizePolicy.Policy.Preferred, QSizePolicy.Policy.Maximum)
    if wrap:
        widget.setWordWrap(True)
    return widget


def heading(kicker: str, title: str, subtitle: str) -> QWidget:
    block = QWidget()
    block.setSizePolicy(QSizePolicy.Policy.Preferred, QSizePolicy.Policy.Maximum)
    layout = QVBoxLayout(block)
    layout.setContentsMargins(0, 0, 0, 0)
    layout.setSpacing(8)
    if kicker:
        layout.addWidget(label(kicker, "kicker"))
    layout.addWidget(label(title, "title", True))
    if subtitle:
        layout.addWidget(label(subtitle, "subtitle", True))
    return block


def card(spacing: int = 10) -> tuple[QFrame, QVBoxLayout]:
    frame = QFrame()
    frame.setObjectName("card")
    frame.setSizePolicy(QSizePolicy.Policy.Preferred, QSizePolicy.Policy.Maximum)
    layout = QVBoxLayout(frame)
    layout.setContentsMargins(18, 16, 18, 16)
    layout.setSpacing(spacing)
    return frame, layout


def hline() -> QFrame:
    line = QFrame()
    line.setObjectName("divider")
    line.setFixedHeight(1)
    return line


def field(title: str, widget: QWidget, hint: str = "") -> QWidget:
    block = QWidget()
    block.setSizePolicy(QSizePolicy.Policy.Preferred, QSizePolicy.Policy.Maximum)
    layout = QVBoxLayout(block)
    layout.setContentsMargins(0, 0, 0, 0)
    layout.setSpacing(6)
    layout.addWidget(label(title.upper(), "section"))
    layout.addWidget(widget)
    if hint:
        layout.addWidget(label(hint, "hint", True))
    return block


def toggle_row(title: str, description: str, toggle: Toggle) -> QWidget:
    row = QWidget()
    layout = QHBoxLayout(row)
    layout.setContentsMargins(0, 8, 0, 8)
    layout.setSpacing(16)
    text = QVBoxLayout()
    text.setSpacing(3)
    text.addWidget(label(title, "value"))
    hint = label(description, "hint", True)
    text.addWidget(hint)
    layout.addLayout(text, 1)
    layout.addWidget(toggle, 0, Qt.AlignmentFlag.AlignTop)
    return row


class ChoiceCard(QPushButton):
    """A large selectable option card."""

    def __init__(self, title: str, description: str, parent: QWidget | None = None) -> None:
        super().__init__(parent)
        self.setCheckable(True)
        self.setObjectName("choice")
        self.setCursor(Qt.CursorShape.PointingHandCursor)
        self.setMinimumHeight(74)
        layout = QVBoxLayout(self)
        layout.setContentsMargins(16, 12, 16, 12)
        layout.setSpacing(4)
        self._title = label(title, "value")
        font = self._title.font()
        font.setWeight(QFont.Weight.DemiBold)
        self._title.setFont(font)
        self._description = label(description, "hint", True)
        layout.addWidget(self._title)
        layout.addWidget(self._description)
        self.setAccessibleName(title)
        self.setAccessibleDescription(description)


class WallpaperTile(QPushButton):
    def __init__(self, identifier: str, name: str, path: str, parent: QWidget | None = None) -> None:
        super().__init__(parent)
        self.identifier = identifier
        self.name = name
        self.setCheckable(True)
        self.setCursor(Qt.CursorShape.PointingHandCursor)
        self.setFixedSize(148, 96)
        self._pixmap = QPixmap(path) if path and Path(path).is_file() else QPixmap()
        self.setAccessibleName(f"{name} wallpaper")
        self.setToolTip(f"{name} — {path}")

    def paintEvent(self, event) -> None:  # noqa: N802
        painter = QPainter(self)
        painter.setRenderHint(QPainter.RenderHint.Antialiasing)
        rect = self.rect().adjusted(1, 1, -1, -1)
        path = QPainterPath()
        path.addRoundedRect(float(rect.x()), float(rect.y()), float(rect.width()),
                            float(rect.height()), 9, 9)
        painter.setClipPath(path)
        if not self._pixmap.isNull():
            scaled = self._pixmap.scaled(self.size(), Qt.AspectRatioMode.KeepAspectRatioByExpanding,
                                         Qt.TransformationMode.SmoothTransformation)
            painter.drawPixmap(int((self.width() - scaled.width()) / 2),
                               int((self.height() - scaled.height()) / 2), scaled)
        else:
            painter.fillRect(rect, QColor("#131C22"))
        gradient = QColor(8, 11, 14, 205)
        painter.fillRect(0, self.height() - 30, self.width(), 30, gradient)
        painter.setPen(QColor(INK))
        painter.setFont(QFont("Inter", 9))
        painter.drawText(rect.adjusted(9, 0, -8, -8), Qt.AlignmentFlag.AlignLeft | Qt.AlignmentFlag.AlignBottom,
                         self.name)
        painter.setBrush(Qt.BrushStyle.NoBrush)
        painter.setPen(QPen(QColor(GOLD), 2) if self.isChecked() else QPen(QColor(255, 255, 255, 28), 1))
        painter.drawRoundedRect(QRectF(rect.x() + 0.5, rect.y() + 0.5,
                                       rect.width() - 1, rect.height() - 1), 9, 9)
        if self.isChecked():
            painter.setBrush(QColor(GOLD))
            painter.setPen(Qt.PenStyle.NoPen)
            painter.drawEllipse(self.width() - 22, 10, 9, 9)
        painter.end()


class AvatarView(QWidget):
    def __init__(self, size: int = 88, parent: QWidget | None = None) -> None:
        super().__init__(parent)
        self._size = size
        self._pixmap: QPixmap | None = None
        self._initials = "A"
        self.setFixedSize(size, size)

    def set_picture(self, path: str) -> None:
        pixmap = QPixmap(path) if path and Path(path).is_file() else QPixmap()
        self._pixmap = pixmap if not pixmap.isNull() else None
        self.update()

    def set_initials(self, name: str) -> None:
        parts = [part for part in re.split(r"\s+", name.strip()) if part]
        self._initials = "".join(part[0] for part in parts[:2]).upper() or "A"
        self.update()

    def paintEvent(self, event) -> None:  # noqa: N802
        painter = QPainter(self)
        painter.setRenderHint(QPainter.RenderHint.Antialiasing)
        circle = QPainterPath()
        circle.addEllipse(0, 0, self._size, self._size)
        painter.setClipPath(circle)
        if self._pixmap is not None:
            scaled = self._pixmap.scaled(self._size, self._size, Qt.AspectRatioMode.KeepAspectRatioByExpanding,
                                         Qt.TransformationMode.SmoothTransformation)
            painter.drawPixmap(int((self._size - scaled.width()) / 2),
                               int((self._size - scaled.height()) / 2), scaled)
        else:
            painter.fillPath(circle, QColor(GOLD))
            painter.setPen(QColor("#14100A"))
            font = QFont("Inter", int(self._size * 0.34), QFont.Weight.Bold)
            painter.setFont(font)
            painter.drawText(self.rect(), Qt.AlignmentFlag.AlignCenter, self._initials)
        painter.setClipping(False)
        painter.setPen(QPen(QColor(255, 255, 255, 40), 1))
        painter.setBrush(Qt.BrushStyle.NoBrush)
        painter.drawEllipse(0, 0, self._size - 1, self._size - 1)
        painter.end()


class SignalBars(QWidget):
    def __init__(self, strength: int, parent: QWidget | None = None) -> None:
        super().__init__(parent)
        self._strength = strength
        self.setFixedSize(26, 16)

    def paintEvent(self, event) -> None:  # noqa: N802
        painter = QPainter(self)
        painter.setRenderHint(QPainter.RenderHint.Antialiasing)
        active = max(1, min(4, round(self._strength / 25)))
        for index in range(4):
            height = 4 + index * 4
            colour = QColor(GOLD) if index < active else QColor("#2C3A44")
            painter.setBrush(colour)
            painter.setPen(Qt.PenStyle.NoPen)
            painter.drawRoundedRect(index * 6, 16 - height, 4, height, 1, 1)
        painter.end()


# --------------------------------------------------------------------- pages
class Page(QWidget):
    title = ""
    subtitle = ""
    next_label = "Continue"

    def __init__(self, window) -> None:
        super().__init__()
        self.window = window
        self.state = window.state
        layout = QVBoxLayout(self)
        layout.setContentsMargins(0, 0, 0, 0)
        layout.setSpacing(20)
        content = self.build()
        layout.addWidget(self.scrollable(content), 1)
        self._scroll = None

    def build(self) -> QWidget:
        raise NotImplementedError

    def preview(self) -> QWidget | None:
        return None

    def enter(self) -> None:
        pass

    def collect(self) -> bool:
        return True

    def refresh_preview(self) -> None:
        pass

    def scrollable(self, content: QWidget) -> QWidget:
        area = QScrollArea()
        area.setWidgetResizable(True)
        area.setFrameShape(QFrame.Shape.NoFrame)
        area.setHorizontalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAlwaysOff)
        area.viewport().setAutoFillBackground(False)
        area.setStyleSheet("background: transparent;")
        content.setAttribute(Qt.WidgetAttribute.WA_TranslucentBackground, True)
        content.setSizePolicy(QSizePolicy.Policy.Preferred, QSizePolicy.Policy.Maximum)
        area.setWidget(content)
        self._scroll = area
        return area


class WelcomePage(Page):
    title = ""
    next_label = "Start setup"

    def build(self) -> QWidget:
        block = QWidget()
        layout = QVBoxLayout(block)
        layout.setContentsMargins(0, 8, 0, 0)
        layout.setSpacing(18)

        logo = LogoMark(88)
        layout.addWidget(logo, 0, Qt.AlignmentFlag.AlignLeft)
        layout.addSpacing(6)
        layout.addWidget(heading("WELCOME", "Welcome to AureliaOS.",
                                 "An entirely new way to experience your computer."))

        wins = QHBoxLayout()
        wins.setSpacing(10)
        for text in ("Local-first", "Private by default", "Ready in minutes"):
            pill = label(text, "pill")
            pill.setAlignment(Qt.AlignmentFlag.AlignCenter)
            wins.addWidget(pill)
        wins.addStretch(1)
        layout.addLayout(wins)

        detail, detail_layout = card()
        detail_layout.addWidget(label("WHAT HAPPENS NEXT", "section"))
        for number, text in (
            ("01", "Choose your language, keyboard and network."),
            ("02", "Create the account that protects this computer."),
            ("03", "Bring files across, then make the desktop yours."),
        ):
            row = QHBoxLayout()
            index = label(number, "kicker")
            index.setFixedWidth(28)
            row.addWidget(index)
            row.addWidget(label(text, "body"), 1)
            detail_layout.addLayout(row)
        layout.addWidget(detail)

        language_row = QHBoxLayout()
        language_row.setSpacing(12)
        language_row.addWidget(label("Language", "section"))
        self.welcome_language = QComboBox()
        self.welcome_language.setMinimumWidth(250)
        self.welcome_language.setAccessibleName("Setup language")
        for name, locale, _english in st.LANGUAGES:
            self.welcome_language.addItem(name, locale)
        index = self.welcome_language.findData(self.state.get("language"))
        if index >= 0:
            self.welcome_language.setCurrentIndex(index)
        self.welcome_language.currentIndexChanged.connect(self._language)
        language_row.addWidget(self.welcome_language)
        language_row.addStretch(1)
        layout.addLayout(language_row)

        access = QPushButton("Accessibility options")
        access.setObjectName("link")
        access.setAccessibleName("Open accessibility options")
        access.clicked.connect(self.window.toggle_accessibility)
        layout.addWidget(access, alignment=Qt.AlignmentFlag.AlignLeft)
        layout.addStretch(1)
        return block

    def _language(self) -> None:
        self.state["language"] = self.welcome_language.currentData()
        self.state["language_name"] = self.welcome_language.currentText()

    def enter(self) -> None:
        self.window.set_next_visible(True, "Start setup")
        index = self.welcome_language.findData(self.state.get("language"))
        if index >= 0:
            self.welcome_language.blockSignals(True)
            self.welcome_language.setCurrentIndex(index)
            self.welcome_language.blockSignals(False)

    def preview(self) -> QWidget | None:
        frame, layout = card(8)
        layout.addWidget(label("AURELIA 1.0  ·  SOLSTICE", "section"))
        image = QLabel()
        pixmap = QPixmap(st.wallpaper_path("AureliaSolstice"))
        if not pixmap.isNull():
            image.setPixmap(pixmap.scaled(340, 224, Qt.AspectRatioMode.KeepAspectRatioByExpanding,
                                          Qt.TransformationMode.SmoothTransformation))
        image.setFixedHeight(224)
        image.setStyleSheet("border-radius: 10px;")
        layout.addWidget(image)
        layout.addWidget(label("The lake at first light", "value"))
        layout.addWidget(label("A quiet desktop, a local account and nothing sent anywhere unless "
                               "you choose it.", "hint", True))
        return frame


class LanguagePage(Page):
    title = "Language and region"

    def build(self) -> QWidget:
        block = QWidget()
        layout = QVBoxLayout(block)
        layout.setContentsMargins(0, 0, 0, 0)
        layout.setSpacing(18)
        layout.addWidget(heading("STEP 02 · LANGUAGE & REGION", "Your language, your region.",
                                 "AureliaOS uses this for menus, dates, numbers and your time zone."))

        self.language_combo = QComboBox()
        for name, locale, _english in st.LANGUAGES:
            self.language_combo.addItem(name, locale)
        layout.addWidget(field("Preferred language", self.language_combo))

        self.country_combo = QComboBox()
        for name, locale, timezone, date_format in st.COUNTRIES:
            self.country_combo.addItem(f"{name}   ·   {timezone}", (name, locale, timezone, date_format))
        layout.addWidget(field("Country or region", self.country_combo,
                              "Sets the regional formats and the system time zone."))

        self.region_card, region_layout = card()
        region_layout.addWidget(label("WHAT THIS APPLIES", "section"))
        self.region_detail = label("", "body", True)
        region_layout.addWidget(self.region_detail)
        layout.addWidget(self.region_card)

        self.language_combo.currentIndexChanged.connect(self._sync)
        self.country_combo.currentIndexChanged.connect(self._sync)
        index = self.language_combo.findData(self.state.get("language"))
        if index >= 0:
            self.language_combo.blockSignals(True)
            self.language_combo.setCurrentIndex(index)
            self.language_combo.blockSignals(False)
        self._sync()
        return block

    def enter(self) -> None:
        index = self.language_combo.findData(self.state.get("language"))
        if index >= 0:
            self.language_combo.blockSignals(True)
            self.language_combo.setCurrentIndex(index)
            self.language_combo.blockSignals(False)
        self._sync()

    def _sync(self) -> None:
        language_name = self.language_combo.currentText()
        locale = self.language_combo.currentData()
        country, region, timezone, date_format = self.country_combo.currentData()
        self.state["language"] = locale
        self.state["language_name"] = language_name
        self.state["country"] = country
        self.state["region"] = region
        self.state["timezone"] = timezone
        self.state["date_format"] = date_format
        self.region_detail.setText(
            f"Language   {language_name}\n"
            f"Formats    {region}   ·   dates as {date_format}\n"
            f"Time zone  {timezone}\n"
            f"Example    28 November 2026, 19:42")
        self.window.refresh_preview()

    def preview(self) -> QWidget | None:
        frame, layout = card()
        layout.addWidget(label("PREVIEW", "section"))
        self.greeting = QLabel("Good evening")
        self.greeting.setStyleSheet('font-family: "Playfair Display"; font-size: 34px; color: #F5F0E7;')
        layout.addWidget(self.greeting)
        self.greeting_sub = label("", "hint", True)
        layout.addWidget(self.greeting_sub)
        layout.addSpacing(10)
        self.clock_preview = label("19:42\nSaturday, 28 November", "body")
        self.clock_preview.setStyleSheet("font-size: 15px; color: #C8CBD0;")
        layout.addWidget(self.clock_preview)
        self._greeting_frame = frame
        QTimer.singleShot(0, self.refresh_preview)
        return frame

    def refresh_preview(self) -> None:
        if not hasattr(self, "greeting"):
            return
        prefix = self.language_combo.currentData().split("_")[0]
        greeting = GREETINGS.get(prefix, "Good evening")
        self.greeting.setText(greeting)
        name = self.state.get("full_name") or "friend"
        self.greeting_sub.setText(f"{name} · {self.language_combo.currentText()}")
        _country, _region, timezone, date_format = self.country_combo.currentData()
        self.clock_preview.setText(f"19:42   ·   {timezone}\n28 November 2026   ·   {date_format}")


class KeyboardPage(Page):
    title = "Keyboard"

    def build(self) -> QWidget:
        block = QWidget()
        layout = QVBoxLayout(block)
        layout.setContentsMargins(0, 0, 0, 0)
        layout.setSpacing(18)
        layout.addWidget(heading("STEP 03 · KEYBOARD", "Choose your keyboard.",
                                 "Pick the layout printed on your keys. You can add more layouts later in Settings."))

        self.layout_combo = QComboBox()
        for name, code, family in st.KEYBOARDS:
            self.layout_combo.addItem(f"{name}   ·   {family}", code)
        layout.addWidget(field("Keyboard layout", self.layout_combo))

        self.preview_widget = KeyboardPreview()
        preview_frame, preview_layout = card()
        preview_layout.addWidget(label("LAYOUT PREVIEW", "section"))
        preview_layout.addWidget(self.preview_widget)
        layout.addWidget(preview_frame)

        self.test_edit = QLineEdit()
        self.test_edit.setPlaceholderText("Type a sentence to test the layout")
        self.test_edit.textChanged.connect(self._test)
        layout.addWidget(field("Try it", self.test_edit, "Nothing typed here is stored."))
        self.test_hint = label("", "hint", True)
        layout.addWidget(self.test_hint)

        self.layout_combo.currentIndexChanged.connect(self._sync)
        self._sync()
        return block

    def _sync(self) -> None:
        code = self.layout_combo.currentData()
        self.state["keyboard"] = code
        self.preview_widget.set_layout(code)
        self.test_hint.setText(f"Active layout: {self.layout_combo.currentText().split('   ·   ')[0]} ({code}).")

    def _test(self, text: str) -> None:
        if text:
            self.test_hint.setText(f"{len(text)} characters typed. The layout is applied after setup.")

    def preview(self) -> QWidget | None:
        frame, layout = card()
        layout.addWidget(label("PHYSICAL KEYS", "section"))
        layout.addWidget(label("A 105-key layout with a numeric row, function keys and a standard bottom row.",
                              "hint", True))
        layout.addSpacing(8)
        self.rows_label = label("", "body", True)
        layout.addWidget(self.rows_label)
        layout.addStretch(1)
        self._preview_frame = frame
        QTimer.singleShot(0, self._preview_sync)
        return frame

    def _preview_sync(self) -> None:
        if hasattr(self, "rows_label"):
            self.rows_label.setText(
                "Function row   Esc  F1–F12  Insert  Delete\n"
                f"Letter rows    {' / '.join(KeyboardPreview.ROWS.get(self.state.get('keyboard', 'us'), []))}\n"
                "Modifiers      Ctrl  Alt  Super  AltGr")


class NetworkPage(Page):
    title = "Network"
    next_label = "Continue"

    def build(self) -> QWidget:
        block = QWidget()
        layout = QVBoxLayout(block)
        layout.setContentsMargins(0, 0, 0, 0)
        layout.setSpacing(16)
        layout.addWidget(heading("STEP 04 · NETWORK", "Let's connect you to a network.",
                                 "A connection lets AureliaOS fetch updates and optional apps. You can also finish offline."))

        self.status_row = QHBoxLayout()
        self.status_dot = label("●", "ok")
        self.status_text = label("Checking network status…", "body", True)
        self.status_row.addWidget(self.status_dot)
        self.status_row.addWidget(self.status_text, 1)
        self.refresh_button = QPushButton("Scan again")
        self.refresh_button.setObjectName("quiet")
        self.refresh_button.clicked.connect(self.scan)
        self.status_row.addWidget(self.refresh_button)
        layout.addLayout(self.status_row)

        self.list_frame, list_layout = card(6)
        top = QHBoxLayout()
        top.addWidget(label("AVAILABLE NETWORKS", "section"))
        top.addStretch(1)
        self.scan_label = label("", "hint")
        top.addWidget(self.scan_label)
        list_layout.addLayout(top)
        self.network_area = QScrollArea()
        self.network_area.setWidgetResizable(True)
        self.network_area.setMinimumHeight(150)
        self.network_area.setMaximumHeight(228)
        self.network_area.setHorizontalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAlwaysOff)
        self.network_holder = QWidget()
        self.network_layout = QVBoxLayout(self.network_holder)
        self.network_layout.setContentsMargins(0, 0, 4, 0)
        self.network_layout.setSpacing(4)
        self.network_layout.addStretch(1)
        self.network_area.setWidget(self.network_holder)
        list_layout.addWidget(self.network_area)
        layout.addWidget(self.list_frame)

        self.connect_panel, connect_layout = card(8)
        self.selected_label = label("Select a network above.", "body")
        connect_layout.addWidget(self.selected_label)
        self.password_edit = QLineEdit()
        self.password_edit.setEchoMode(QLineEdit.EchoMode.Password)
        self.password_edit.setPlaceholderText("Network password")
        self.password_edit.returnPressed.connect(self.connect)
        self.show_password = QPushButton("Show")
        self.show_password.setObjectName("quiet")
        self.show_password.setCheckable(True)
        self.show_password.toggled.connect(self._toggle_password)
        password_row = QHBoxLayout()
        password_row.addWidget(self.password_edit, 1)
        password_row.addWidget(self.show_password)
        connect_layout.addLayout(password_row)
        actions = QHBoxLayout()
        self.connect_button = QPushButton("Connect")
        self.connect_button.setObjectName("primary")
        self.connect_button.clicked.connect(self.connect)
        self.skip_button = QPushButton("Continue without a network")
        self.skip_button.setObjectName("quiet")
        self.skip_button.clicked.connect(self._skip)
        actions.addWidget(self.connect_button)
        actions.addWidget(self.skip_button)
        actions.addStretch(1)
        connect_layout.addLayout(actions)
        self.error_label = label("", "error", True)
        connect_layout.addWidget(self.error_label)
        layout.addWidget(self.connect_panel)
        self.connect_panel.setVisible(False)
        self.selected: Optional[dict] = None
        self._scanning = False
        self._worker: Optional[Worker] = None
        return block

    def enter(self) -> None:
        self._refresh_status()
        self.scan()

    def _refresh_status(self) -> None:
        info = sysint.network_state()
        if info["ethernet"]:
            self.status_text.setText(f"Ethernet connected   ·   {info['ethernet_name']}")
            self.status_dot.setStyleSheet("color: #8CC9A6;")
        elif info["connected"]:
            self.status_text.setText(f"Wi-Fi connected to {info['ssid']}")
            self.status_dot.setStyleSheet("color: #8CC9A6;")
        elif not info["wifi_available"]:
            self.status_text.setText(f"No Wi-Fi adapter detected. NetworkManager: {info['state']}")
            self.status_dot.setStyleSheet("color: #C07B72;")
        else:
            self.status_text.setText(f"Not connected. NetworkManager: {info['state']}")
            self.status_dot.setStyleSheet("color: #63707A;")

    def scan(self) -> None:
        if self._scanning:
            return
        self._scanning = True
        self.scan_label.setText("Scanning…")
        self.refresh_button.setEnabled(False)
        self._worker = Worker(sysint.scan_wifi, self)
        self._worker.result.connect(self._show_networks)
        self._worker.start()

    def _show_networks(self, result) -> None:
        self._scanning = False
        self.refresh_button.setEnabled(True)
        while self.network_layout.count() > 1:
            item = self.network_layout.takeAt(0)
            widget = item.widget()
            if widget is not None:
                widget.deleteLater()
        if isinstance(result, Exception):
            self.scan_label.setText("Scan failed")
            self.error_label.setText(f"Wi-Fi scan failed: {result}")
            return
        networks = result or []
        self.scan_label.setText(f"{len(networks)} found" if networks else "None found")
        if not networks:
            empty = label("No wireless networks were reported. Move closer to the router, or use an Ethernet cable.",
                          "hint", True)
            self.network_layout.insertWidget(0, empty)
            return
        for index, network in enumerate(networks):
            self.network_layout.insertWidget(index, self._network_row(network))

    def _network_row(self, network: dict) -> QWidget:
        button = QPushButton()
        button.setObjectName("choice")
        button.setCheckable(True)
        button.setChecked(self.selected is not None and self.selected["ssid"] == network["ssid"])
        button.setMinimumHeight(46)
        button.setCursor(Qt.CursorShape.PointingHandCursor)
        row = QHBoxLayout(button)
        row.setContentsMargins(14, 8, 14, 8)
        row.setSpacing(12)
        row.addWidget(SignalBars(network["signal"]))
        name = label(network["ssid"], "value")
        row.addWidget(name, 1)
        if network["active"]:
            row.addWidget(label("Connected", "ok"))
        row.addWidget(label("🔒" if network["secured"] else "Open", "hint"))
        button.clicked.connect(lambda _checked=False, item=network: self._select(item))
        button.setAccessibleName(f"{network['ssid']}, {'secured' if network['secured'] else 'open'}, "
                                 f"signal {network['signal']} percent")
        return button

    def _select(self, network: dict) -> None:
        self.selected = network
        self.connect_panel.setVisible(True)
        self.error_label.setText("")
        secured = network["secured"]
        self.selected_label.setText(
            f"{network['ssid']}   ·   {'secured network' if secured else 'open network'}   ·   "
            f"signal {network['signal']}%")
        self.password_edit.setVisible(secured)
        self.show_password.setVisible(secured)
        self.connect_button.setText("Connect")
        if network["active"]:
            self.selected_label.setText(f"{network['ssid']}   ·   already connected")
            self.password_edit.setVisible(False)
            self.show_password.setVisible(False)
            self.connect_button.setText("Connected")

    def _toggle_password(self, shown: bool) -> None:
        self.password_edit.setEchoMode(QLineEdit.EchoMode.Normal if shown else QLineEdit.EchoMode.Password)
        self.show_password.setText("Hide" if shown else "Show")

    def connect(self) -> None:
        if not self.selected:
            return
        if self.selected["active"]:
            return
        password = self.password_edit.text()
        if self.selected["secured"] and not password:
            self.error_label.setText("Enter the network password.")
            return
        self.connect_button.setEnabled(False)
        self.connect_button.setText("Connecting…")
        self.error_label.setText("")
        ssid = self.selected["ssid"]
        worker = Worker(lambda: sysint.wifi_connect(ssid, password), self)
        worker.result.connect(self._connected)
        worker.start()
        self._worker = worker

    def _connected(self, result) -> None:
        self.connect_button.setEnabled(True)
        self.connect_button.setText("Connect")
        if isinstance(result, Exception):
            self.error_label.setText(str(result))
            return
        ok, message = result
        if ok:
            self.state["network"].update({"ssid": self.selected["ssid"] if self.selected else "",
                                          "connected": True, "skipped": False})
            self.error_label.setObjectName("ok")
            self.error_label.setStyleSheet("color: #8CC9A6;")
            self.error_label.setText(message)
            self._refresh_status()
            self.scan()
        else:
            self.error_label.setStyleSheet("color: #E08E86;")
            self.error_label.setText(message)

    def _skip(self) -> None:
        self.state["network"].update({"skipped": True, "connected": False})
        self.window.advance()


class LicensePage(Page):
    title = "Terms and privacy"
    next_label = "Accept and continue"

    def build(self) -> QWidget:
        block = QWidget()
        layout = QVBoxLayout(block)
        layout.setContentsMargins(0, 0, 0, 0)
        layout.setSpacing(14)
        layout.addWidget(heading("STEP 05 · AGREEMENT", "The details, in plain language.",
                                 "AureliaOS ships no telemetry and needs no online account. These documents explain exactly what the system does."))
        self.tabs = Segmented(["Terms of Service", "Privacy Policy", "Software"], 0)
        for index, button in enumerate(self.tabs.buttons):
            button.clicked.connect(lambda _=False, i=index: self._show(i))
        layout.addWidget(self.tabs)
        self.text = QTextEdit()
        self.text.setReadOnly(True)
        self.text.setMinimumHeight(240)
        self.text.setPlainText(TERMS_TEXT)
        layout.addWidget(self.text)
        self.accept = QCheckBox("I have read and accept the Terms of Service and the Privacy Policy.")
        self.accept.setAccessibleName("Accept the terms of service and privacy policy")
        self.accept.toggled.connect(lambda checked: self.window.set_continue_enabled(checked))
        layout.addWidget(self.accept)
        self.note = label("You must accept to continue. The acceptance is recorded locally with its version.",
                          "hint", True)
        layout.addWidget(self.note)
        QTimer.singleShot(0, lambda: self.window.set_continue_enabled(self.accept.isChecked()))
        return block

    def _show(self, index: int) -> None:
        self.tabs.set_current(index)
        self.text.setPlainText([TERMS_TEXT, PRIVACY_TEXT, SOFTWARE_TEXT][index])
        self.text.verticalScrollBar().setValue(0)

    def enter(self) -> None:
        self.window.set_continue_enabled(self.accept.isChecked())

    def collect(self) -> bool:
        if not self.accept.isChecked():
            self.note.setText("Accept the agreement to continue.")
            self.note.setStyleSheet("color: #E08E86;")
            return False
        self.state["license_accepted"] = True
        self.state["license_version"] = st.LICENSE_VERSION
        return True

    def preview(self) -> QWidget | None:
        frame, layout = card()
        layout.addWidget(label("AT A GLANCE", "section"))
        for title, body in (
            ("No telemetry", "There is no analytics client and no advertising identifier in this build."),
            ("No required account", "AureliaOS works fully offline with a local account."),
            ("Your files stay here", "Nothing is uploaded unless you install an app that does so."),
            ("Change your mind", "Every privacy choice can be changed later in Settings."),
        ):
            layout.addWidget(label(title, "value"))
            layout.addWidget(label(body, "hint", True))
            layout.addSpacing(6)
        return frame


class AccountPage(Page):
    title = "Your account"
    next_label = "Continue"

    def build(self) -> QWidget:
        block = QWidget()
        layout = QVBoxLayout(block)
        layout.setContentsMargins(0, 0, 0, 0)
        layout.setSpacing(16)
        layout.addWidget(heading("STEP 06 · ACCOUNT", "Who's going to use this device?",
                                 "This account is local to this computer. The password is hashed by the operating system and never stored by setup."))

        self.tabs = Segmented(["Local account", "Aurelia Account"], 0)
        self.tabs.buttons[1].clicked.connect(self._cloud_note)
        layout.addWidget(self.tabs)

        self.cloud_panel, cloud_layout = card()
        cloud_layout.addWidget(label("Aurelia Account", "value"))
        cloud_layout.addWidget(label(
            "Aurelia Account sign-in is not part of this build. AureliaOS 1.0 uses local accounts only, "
            "so setup never asks for a cloud password. Existing Aurelia Accounts can be linked later when "
            "cloud services ship.", "hint", True))
        cloud_layout.addWidget(label("Continue with a local account below.", "body"))
        self.cloud_panel.setVisible(False)
        layout.addWidget(self.cloud_panel)

        identity, identity_layout = card(12)
        top = QHBoxLayout()
        self.avatar = AvatarView(84)
        self.avatar.set_initials(self.state.get("full_name", "Aurelia"))
        top.addWidget(self.avatar)
        avatar_actions = QVBoxLayout()
        avatar_actions.setSpacing(6)
        choose = QPushButton("Choose a picture…")
        choose.setObjectName("quiet")
        choose.clicked.connect(self.choose_picture)
        clear = QPushButton("Use initials")
        clear.setObjectName("quiet")
        clear.clicked.connect(self.clear_picture)
        for button in (choose, clear):
            button.setMaximumWidth(178)
        avatar_actions.addWidget(choose, 0, Qt.AlignmentFlag.AlignLeft)
        avatar_actions.addWidget(clear, 0, Qt.AlignmentFlag.AlignLeft)
        avatar_actions.addStretch(1)
        top.addLayout(avatar_actions, 1)
        identity_layout.addLayout(top)

        self.name_edit = QLineEdit(self.state.get("full_name", ""))
        self.name_edit.setPlaceholderText("Full name")
        self.name_edit.setAccessibleName("Full name")
        self.name_edit.textChanged.connect(self._name_changed)
        identity_layout.addWidget(field("Your name", self.name_edit,
                                       "Shown on the lock screen and in the account menu."))
        self.login_edit = QLineEdit(self.state.get("login_name", st.current_user()))
        self.login_edit.setAccessibleName("Login name")
        identity_layout.addWidget(field("Login name", self.login_edit,
                                       "Lowercase letters, digits, underscore or hyphen. Changing it applies when you next sign in."))
        layout.addWidget(identity)

        password_card, password_layout = card(10)
        self.password_edit = QLineEdit()
        self.password_edit.setEchoMode(QLineEdit.EchoMode.Password)
        self.password_edit.setPlaceholderText("Password")
        self.password_edit.setAccessibleName("Password")
        self.password_edit.textChanged.connect(self._strength)
        password_layout.addWidget(field("Password", self.password_edit,
                                        "At least 8 characters. A long passphrase is stronger than a short password."))
        self.meter = StrengthMeter()
        password_layout.addWidget(self.meter)
        self.strength_label = label("", "hint")
        password_layout.addWidget(self.strength_label)
        self.confirm_edit = QLineEdit()
        self.confirm_edit.setEchoMode(QLineEdit.EchoMode.Password)
        self.confirm_edit.setPlaceholderText("Confirm password")
        self.confirm_edit.setAccessibleName("Confirm password")
        password_layout.addWidget(field("Confirm password", self.confirm_edit))
        self.error = label("", "error", True)
        password_layout.addWidget(self.error)
        layout.addWidget(password_card)

        recovery_card, recovery_layout = card(8)
        self.recovery_toggle = Toggle(checked=self.state.get("recovery_admin", False))
        recovery_layout.addWidget(toggle_row(
            "Add a recovery administrator",
            "Creates a second local administrator you can use if this password is lost.", self.recovery_toggle))
        self.recovery_panel = QWidget()
        recovery_form = QVBoxLayout(self.recovery_panel)
        recovery_form.setContentsMargins(0, 0, 0, 0)
        recovery_form.setSpacing(8)
        self.recovery_name = QLineEdit(self.state.get("recovery_name", "aurelia-recovery"))
        self.recovery_name.setPlaceholderText("Recovery login name")
        self.recovery_password = QLineEdit()
        self.recovery_password.setEchoMode(QLineEdit.EchoMode.Password)
        self.recovery_password.setPlaceholderText("Recovery password")
        recovery_form.addWidget(self.recovery_name)
        recovery_form.addWidget(self.recovery_password)
        recovery_layout.addWidget(self.recovery_panel)
        self.recovery_panel.setVisible(self.recovery_toggle.isChecked())
        self.recovery_toggle.toggled.connect(self.recovery_panel.setVisible)
        layout.addWidget(recovery_card)
        self._password = ""
        return block

    def _cloud_note(self) -> None:
        self.tabs.set_current(1)
        self.cloud_panel.setVisible(True)

    def enter(self) -> None:
        self.avatar.set_initials(self.state.get("full_name", "Aurelia"))
        self.avatar.set_picture(self.state.get("picture", ""))
        self.window.set_continue_enabled(True)

    def _name_changed(self, text: str) -> None:
        self.avatar.set_initials(text)
        self.state["full_name"] = text
        self.window.refresh_preview()

    def _strength(self, text: str) -> None:
        score, label_text = st.password_score(text)
        self.meter.set_score(score)
        self.strength_label.setText(f"Password strength  ·  {label_text}" if text else "")

    def choose_picture(self) -> None:
        path, _ = QFileDialog.getOpenFileName(self, "Choose a profile picture", str(Path.home()),
                                              "Images (*.png *.jpg *.jpeg *.webp *.bmp)")
        if not path:
            return
        pixmap = QPixmap(path)
        if pixmap.isNull():
            QMessageBox.warning(self, "Picture", "That file could not be read as an image.")
            return
        target = st.aurelia_config_dir() / "avatar.png"
        scaled = pixmap.scaled(512, 512, Qt.AspectRatioMode.KeepAspectRatioByExpanding,
                               Qt.TransformationMode.SmoothTransformation)
        if not scaled.save(str(target), "PNG"):
            QMessageBox.warning(self, "Picture", "The picture could not be stored.")
            return
        os.chmod(target, 0o600)
        self.state["picture"] = str(target)
        self.avatar.set_picture(str(target))

    def clear_picture(self) -> None:
        self.state["picture"] = ""
        self.avatar.set_picture("")
        self.avatar.set_initials(self.name_edit.text())

    def collect(self) -> bool:
        name = self.name_edit.text().strip()
        if not name:
            self.error.setText("Enter your name.")
            return False
        login = self.login_edit.text().strip()
        ok, message = st.validate_login(login)
        if not ok:
            self.error.setText(message)
            return False
        if self.cloud_panel.isVisible():
            self.tabs.set_current(0)
        password = self.password_edit.text()
        ok, message = st.validate_password(password, self.confirm_edit.text())
        if not ok:
            self.error.setText(message)
            return False
        if self.recovery_toggle.isChecked():
            recovery_name = self.recovery_name.text().strip()
            ok, message = st.validate_login(recovery_name)
            if not ok or recovery_name == login:
                self.error.setText("Choose a different, valid recovery login name.")
                return False
            if len(self.recovery_password.text()) < 8:
                self.error.setText("The recovery password needs at least 8 characters.")
                return False
        self.error.setText("")
        self.state["full_name"] = name
        self.state["login_name"] = login
        self.state["recovery_admin"] = self.recovery_toggle.isChecked()
        self.state["recovery_name"] = self.recovery_name.text().strip()
        self.state["_password"] = password
        self.state["_recovery_password"] = self.recovery_password.text() if self.recovery_toggle.isChecked() else ""
        return True

    def preview(self) -> QWidget | None:
        frame, layout = card(10)
        layout.addWidget(label("ACCOUNT PREVIEW", "section"))
        self.preview_avatar = AvatarView(72)
        layout.addWidget(self.preview_avatar)
        self.preview_name = label("Your name", "value")
        self.preview_name.setStyleSheet("font-size: 17px; color: #F5F0E7;")
        layout.addWidget(self.preview_name)
        self.preview_login = label("", "hint", True)
        layout.addWidget(self.preview_login)
        layout.addSpacing(8)
        self.preview_home = label("", "hint", True)
        layout.addWidget(self.preview_home)
        layout.addSpacing(8)
        layout.addWidget(label("PASSWORD", "section"))
        layout.addWidget(label("Stored as a system hash (yescrypt) in /etc/shadow. "
                               "Setup keeps it only until the account is configured.", "hint", True))
        return frame

    def refresh_preview(self) -> None:
        if not hasattr(self, "preview_name"):
            return
        name = self.state.get("full_name") or "Your name"
        login = self.state.get("login_name") or st.current_user()
        self.preview_name.setText(name)
        self.preview_login.setText(login)
        self.preview_avatar.set_initials(name)
        self.preview_avatar.set_picture(self.state.get("picture", ""))
        self.preview_home.setText(f"Home folder   /home/{login}\nProfile        AccountsService icon and ~/.face")


class DevicePage(Page):
    title = "Device name"

    def build(self) -> QWidget:
        block = QWidget()
        layout = QVBoxLayout(block)
        layout.setContentsMargins(0, 0, 0, 0)
        layout.setSpacing(16)
        layout.addWidget(heading("STEP 07 · DEVICE NAME", "Let's give your device a name.",
                                 "This is the name this computer uses on your network and in Bluetooth pairing."))
        self.name_edit = QLineEdit(self.state.get("device_name", ""))
        self.name_edit.setAccessibleName("Device name")
        self.name_edit.textChanged.connect(self._changed)
        layout.addWidget(field("Device name", self.name_edit,
                               "1–63 letters, digits or hyphens. Start and end with a letter or digit."))
        chips = QHBoxLayout()
        chips.setSpacing(8)
        for suggestion in ("Aurelia-Laptop", "My-Computer", "Gaming-PC", "Workstation"):
            button = QPushButton(suggestion)
            button.setObjectName("quiet")
            button.clicked.connect(lambda _=False, value=suggestion: self.name_edit.setText(value))
            chips.addWidget(button)
        chips.addStretch(1)
        layout.addLayout(chips)
        self.error = label("", "error", True)
        layout.addWidget(self.error)
        self.published, publish_layout = card()
        publish_layout.addWidget(label("WHERE THIS APPEARS", "section"))
        self.published_text = label("", "body", True)
        publish_layout.addWidget(self.published_text)
        layout.addWidget(self.published)
        self._changed(self.name_edit.text())
        return block

    def _changed(self, text: str) -> None:
        self.state["device_name"] = text.strip()
        ok, message = st.validate_device_name(text.strip())
        self.error.setText("" if ok or not text else message)
        self.published_text.setText(
            f"Network name    {text.strip() or '—'}\n"
            f"Terminal prompt  {st.current_user()}@{text.strip() or 'aurelia'}\n"
            f"Bluetooth name   {text.strip() or '—'}\n"
            "This changes /etc/hostname and /etc/hosts on this computer.")
        self.window.refresh_preview()

    def collect(self) -> bool:
        name = self.name_edit.text().strip()
        ok, message = st.validate_device_name(name)
        if not ok:
            self.error.setText(message)
            return False
        self.state["device_name"] = name
        return True

    def preview(self) -> QWidget | None:
        frame, layout = card(10)
        layout.addWidget(label("ON YOUR NETWORK", "section"))
        self.preview_name = QLabel("")
        self.preview_name.setStyleSheet('font-family: "Playfair Display"; font-size: 26px; color: #F5F0E7;')
        self.preview_name.setWordWrap(True)
        layout.addWidget(self.preview_name)
        layout.addWidget(label("Visible to other devices on the same network. It is not published to the internet.",
                               "hint", True))
        layout.addSpacing(10)
        for text in ("Router   ·   new device seen", "Bluetooth   ·   pairable", "Terminal   ·   prompt updated"):
            layout.addWidget(label(text, "hint"))
        return frame

    def refresh_preview(self) -> None:
        if hasattr(self, "preview_name"):
            self.preview_name.setText(self.state.get("device_name") or "Aurelia-Laptop")
