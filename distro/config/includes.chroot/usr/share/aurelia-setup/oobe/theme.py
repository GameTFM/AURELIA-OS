"""AURELIA OOBE design system.

Every visual in the setup experience is painted here so the wizard has one
consistent language: a deep forest-night canvas, warm champagne accents, ivory
type and restrained glass. Nothing depends on a compositor effect, which matters
on machines without a GPU.
"""
from __future__ import annotations

import math
import random
from pathlib import Path

from PyQt6.QtCore import QPointF, QRectF, QSize, Qt, QTimer, QVariantAnimation, pyqtProperty
from PyQt6.QtGui import (
    QColor, QFont, QFontDatabase, QLinearGradient, QPainter, QPainterPath, QPen,
    QPixmap, QRadialGradient,
)
from PyQt6.QtWidgets import (
    QAbstractButton, QFrame, QHBoxLayout, QLabel, QPushButton, QSizePolicy,
    QVBoxLayout, QWidget,
)

FONT_DIRS = (
    Path("/usr/share/fonts/truetype/aurelia"),
    Path(__file__).resolve().parents[2] / "fonts" / "truetype" / "aurelia",
)

INK = "#F5F0E7"
INK_DIM = "#C8CBD0"
MUTED = "#8F9BA6"
FAINT = "#63707A"
LINE = "#243039"
CARD = "#0D141A"
CARD_HI = "#111B22"
GOLD = "#D9BE88"
GOLD_DEEP = "#B99A5E"
TEAL = "#7FC7B6"
WINE = "#C07B72"
DANGER = "#E08E86"
OK = "#8CC9A6"

DISPLAY_STACK = '"Playfair Display", "Noto Serif", Georgia, serif'
UI_STACK = 'Inter, "Noto Sans", "DejaVu Sans", sans-serif'


def load_fonts() -> None:
    for directory in FONT_DIRS:
        if not directory.is_dir():
            continue
        for path in sorted(directory.glob("*.ttf")):
            QFontDatabase.addApplicationFont(str(path))


def accent_colour(rgb: str) -> QColor:
    parts = [int(part) for part in rgb.split(",")]
    if len(parts) != 3:
        return QColor(GOLD)
    return QColor(*parts)


def rgba(colour: str, alpha: float) -> QColor:
    value = QColor(colour)
    value.setAlphaF(max(0.0, min(1.0, alpha)))
    return value


STYLESHEET = f"""
QWidget {{ font-family: {UI_STACK}; font-size: 13px; color: {INK_DIM}; }}
QLabel {{ background: transparent; }}
QLabel#wordmark {{ font-family: {DISPLAY_STACK}; font-size: 26px; letter-spacing: 4px; color: {GOLD}; }}
QLabel#kicker {{ font-size: 10px; letter-spacing: 3px; font-weight: 700; color: {GOLD_DEEP}; }}
QLabel#title {{ font-family: {DISPLAY_STACK}; font-size: 38px; color: {INK}; }}
QLabel#subtitle {{ font-size: 14px; color: {MUTED}; }}
QLabel#section {{ font-size: 10px; letter-spacing: 2px; font-weight: 700; color: {FAINT}; }}
QLabel#hint {{ font-size: 12px; color: {MUTED}; }}
QLabel#body {{ font-size: 13px; color: {INK_DIM}; }}
QLabel#value {{ font-size: 13px; color: {INK}; }}
QLabel#pill {{ font-size: 11px; color: {INK}; padding: 5px 12px; border-radius: 11px; background: #16232B; }}
QLabel#error {{ font-size: 12px; color: {DANGER}; }}
QLabel#ok {{ font-size: 12px; color: {OK}; }}
QLabel#step {{ font-size: 10px; letter-spacing: 2px; color: {FAINT}; }}

QFrame#card {{ background: rgba(255,255,255,0.028); border: 1px solid {LINE}; border-radius: 14px; }}
QFrame#card:hover {{ border-color: #33434F; }}
QFrame#cardSelected {{ background: rgba(217,190,136,0.075); border: 1px solid {GOLD_DEEP}; border-radius: 14px; }}
QFrame#divider {{ background: {LINE}; max-height: 1px; border: 0; }}

QPushButton {{ background: transparent; color: {INK_DIM}; border: 1px solid {LINE}; border-radius: 9px;
               padding: 10px 18px; font-size: 13px; }}
QPushButton:hover {{ background: rgba(255,255,255,0.05); border-color: #3B4C58; color: {INK}; }}
QPushButton:pressed {{ background: rgba(255,255,255,0.08); }}
QPushButton:focus {{ border-color: {GOLD_DEEP}; }}
QPushButton:disabled {{ color: #4C585F; border-color: #1B242A; }}
QPushButton#primary {{ background: {GOLD}; color: #14100A; border: 1px solid {GOLD}; font-weight: 700; padding: 11px 26px; }}
QPushButton#primary:hover {{ background: #E7CF9E; border-color: #E7CF9E; }}
QPushButton#primary:disabled {{ background: #2C3033; border-color: #2C3033; color: #6C7378; }}
QPushButton#quiet {{ border: 0; color: {MUTED}; padding: 8px 10px; }}
QPushButton#quiet:hover {{ color: {INK}; background: transparent; }}
QPushButton#link {{ border: 0; color: {GOLD}; padding: 2px; text-align: left; }}
QPushButton#link:hover {{ color: #EBD3A4; background: transparent; }}
QPushButton#choice {{ text-align: left; padding: 14px 16px; border-radius: 12px; color: {INK}; background: rgba(255,255,255,0.022); }}
QPushButton#choice:hover {{ border-color: #40525E; }}
QPushButton#choice:checked {{ border-color: {GOLD_DEEP}; background: rgba(217,190,136,0.08); }}

QLineEdit, QComboBox {{ background: #0A1116; border: 1px solid #26333C; border-radius: 9px;
                        padding: 10px 12px; color: {INK}; selection-background-color: {GOLD_DEEP};
                        selection-color: #100D08; min-height: 20px; font-size: 13px; }}
QLineEdit:focus, QComboBox:focus {{ border-color: {GOLD_DEEP}; }}
QLineEdit:disabled {{ color: {FAINT}; border-color: #1A2329; }}
QLineEdit::placeholder {{ color: {FAINT}; }}
QComboBox::drop-down {{ border: 0; width: 26px; }}
QComboBox QAbstractItemView {{ background: #0C151B; border: 1px solid #26333C; color: {INK};
                               selection-background-color: #22343F; outline: 0; padding: 4px; }}
QCheckBox, QRadioButton {{ spacing: 10px; color: {INK_DIM}; font-size: 13px; }}
QCheckBox::indicator, QRadioButton::indicator {{ width: 17px; height: 17px; }}
QCheckBox::indicator {{ border: 1px solid #3A4B56; border-radius: 4px; background: #0A1116; }}
QCheckBox::indicator:checked {{ background: {GOLD}; border-color: {GOLD}; }}
QRadioButton::indicator {{ border: 1px solid #3A4B56; border-radius: 8px; background: #0A1116; }}
QRadioButton::indicator:checked {{ border: 4px solid {GOLD}; background: #0A1116; border-radius: 8px; }}
QScrollArea, QScrollArea > QWidget > QWidget {{ border: 0; background: transparent; }}
QScrollArea > QWidget > QWidget > QWidget {{ background: transparent; }}
QScrollBar:vertical {{ background: transparent; width: 8px; margin: 2px; }}
QScrollBar::handle:vertical {{ background: #2C3A44; border-radius: 4px; min-height: 32px; }}
QScrollBar::handle:vertical:hover {{ background: #3D4F5B; }}
QScrollBar::add-line, QScrollBar::sub-line {{ height: 0; }}
QTextEdit {{ background: #080E12; border: 1px solid #1E2A33; border-radius: 10px; color: {INK_DIM};
             font-family: "JetBrains Mono", "DejaVu Sans Mono", monospace; font-size: 11px; padding: 8px; }}
QProgressBar {{ background: #16222A; border: 0; border-radius: 3px; max-height: 5px; min-height: 5px; }}
QProgressBar::chunk {{ background: {GOLD}; border-radius: 3px; }}
QSlider::groove:horizontal {{ height: 3px; background: #22303A; border-radius: 2px; }}
QSlider::handle:horizontal {{ width: 15px; margin: -6px 0; border-radius: 8px; background: {GOLD}; }}
QToolTip {{ background: #0D171E; color: {INK}; border: 1px solid #33444F; padding: 6px; }}
"""

ACCESSIBLE_STYLESHEET = f"""
QLabel#title {{ font-size: 44px; }}
QLabel#subtitle {{ font-size: 17px; }}
QWidget {{ font-size: 15px; }}
QPushButton {{ font-size: 15px; padding: 13px 22px; }}
QLineEdit, QComboBox {{ font-size: 15px; padding: 13px 14px; }}
QCheckBox, QRadioButton {{ font-size: 15px; }}
"""


class ParticleField(QWidget):
    """Night-sky canvas: soft light pools, drifting motes, subtle grain."""

    def __init__(self, parent: QWidget | None = None, density: int = 46) -> None:
        super().__init__(parent)
        self.setAttribute(Qt.WidgetAttribute.WA_StyledBackground, False)
        self._phase = 0.0
        self._motes: list[list[float]] = []
        self._density = density
        self._seed = random.Random(7)
        self._reduce = False
        self._build_motes()
        self._timer = QTimer(self)
        self._timer.timeout.connect(self._tick)
        self._timer.start(40)

    def set_reduced_motion(self, reduced: bool) -> None:
        self._reduce = reduced
        if reduced:
            self._timer.stop()
        elif not self._timer.isActive():
            self._timer.start(40)

    def resizeEvent(self, event) -> None:  # noqa: N802 - Qt naming
        super().resizeEvent(event)
        self._build_motes()

    def _build_motes(self) -> None:
        width = max(1, self.width())
        height = max(1, self.height())
        self._motes = []
        for _ in range(self._density):
            self._motes.append([
                self._seed.uniform(0, width),
                self._seed.uniform(0, height),
                self._seed.uniform(0.6, 1.9),
                self._seed.uniform(0.12, 0.55),
                self._seed.uniform(0, math.tau),
                self._seed.uniform(0.002, 0.012),
            ])

    def _tick(self) -> None:
        self._phase += 0.012
        width = self.width()
        height = self.height()
        for mote in self._motes:
            mote[4] += 0.004
            mote[0] += math.cos(mote[4]) * mote[5] * 9
            mote[1] -= mote[5] * 7
            if mote[1] < -6:
                mote[1] = height + 6
                mote[0] = self._seed.uniform(0, width)
            if mote[0] < -6:
                mote[0] = width + 6
            elif mote[0] > width + 6:
                mote[0] = -6
        self.update()

    def paintEvent(self, event) -> None:  # noqa: N802
        painter = QPainter(self)
        painter.setRenderHint(QPainter.RenderHint.Antialiasing)
        rect = QRectF(self.rect())
        base = QLinearGradient(rect.topLeft(), rect.bottomRight())
        base.setColorAt(0.0, QColor("#06090C"))
        base.setColorAt(0.48, QColor("#0A1015"))
        base.setColorAt(1.0, QColor("#0D1319"))
        painter.fillRect(rect, base)

        glow = QRadialGradient(QPointF(rect.width() * 0.22, rect.height() * 0.18), rect.width() * 0.55)
        glow.setColorAt(0.0, QColor(63, 96, 92, 92))
        glow.setColorAt(0.55, QColor(30, 55, 56, 44))
        glow.setColorAt(1.0, QColor(0, 0, 0, 0))
        painter.fillRect(rect, glow)

        warm = QRadialGradient(QPointF(rect.width() * 0.86, rect.height() * 0.92), rect.width() * 0.5)
        warm.setColorAt(0.0, QColor(120, 92, 52, 58))
        warm.setColorAt(0.6, QColor(70, 54, 32, 26))
        warm.setColorAt(1.0, QColor(0, 0, 0, 0))
        painter.fillRect(rect, warm)

        for x, y, radius, alpha, phase, _speed in self._motes:
            pulse = 0.55 + 0.45 * math.sin(self._phase * 2.0 + phase)
            painter.setPen(Qt.PenStyle.NoPen)
            painter.setBrush(QColor(226, 214, 188, int(38 * alpha * pulse)))
            painter.drawEllipse(QPointF(x, y), radius, radius)

        painter.setPen(QPen(QColor(255, 255, 255, 7), 1))
        step = 64
        for x in range(0, int(rect.width()), step):
            painter.drawLine(QPointF(x, 0), QPointF(x, rect.height()))
        painter.end()


class LogoMark(QWidget):
    """The Aurelia sun-arc mark, drawn as vectors so it stays crisp."""

    def __init__(self, size: int = 96, glow: bool = True, parent: QWidget | None = None) -> None:
        super().__init__(parent)
        self._size = size
        self._glow = glow
        self._phase = 0.0
        self.setFixedSize(size + 48, size + 48)
        if glow:
            self._timer = QTimer(self)
            self._timer.timeout.connect(self._tick)
            self._timer.start(50)
        self.setAttribute(Qt.WidgetAttribute.WA_TranslucentBackground)

    def _tick(self) -> None:
        self._phase += 0.05
        self.update()

    def sizeHint(self) -> QSize:  # noqa: N802
        return QSize(self._size, self._size)

    def paintEvent(self, event) -> None:  # noqa: N802
        painter = QPainter(self)
        painter.setRenderHint(QPainter.RenderHint.Antialiasing)
        centre = QRectF(self.rect()).center()
        radius = self._size / 2.0
        if self._glow:
            pulse = 0.5 + 0.5 * math.sin(self._phase)
            halo = QRadialGradient(centre, radius * (1.6 + 0.12 * pulse))
            halo.setColorAt(0.0, QColor(217, 190, 136, int(46 + 22 * pulse)))
            halo.setColorAt(0.55, QColor(217, 190, 136, 18))
            halo.setColorAt(1.0, QColor(217, 190, 136, 0))
            painter.setPen(Qt.PenStyle.NoPen)
            painter.setBrush(halo)
            painter.drawEllipse(centre, radius * 1.8, radius * 1.8)

        painter.setBrush(QColor("#F5F0E7"))
        painter.setPen(Qt.PenStyle.NoPen)
        painter.drawEllipse(centre, radius * 0.72, radius * 0.72)

        painter.setBrush(QColor("#0A1015"))
        painter.drawEllipse(centre + QPointF(0, radius * 0.34), radius * 0.58, radius * 0.52)

        pen = QPen(QColor(GOLD), max(2.0, self._size / 26.0))
        pen.setCapStyle(Qt.PenCapStyle.RoundCap)
        painter.setPen(pen)
        painter.setBrush(Qt.BrushStyle.NoBrush)
        span = QRectF(centre.x() - radius * 0.62, centre.y() - radius * 0.62, radius * 1.24, radius * 1.24)
        painter.drawArc(span, 20 * 16, 140 * 16)
        painter.end()


class Toggle(QAbstractButton):
    """A restrained switch that animates its knob."""

    def __init__(self, parent: QWidget | None = None, checked: bool = False) -> None:
        super().__init__(parent)
        self.setCheckable(True)
        self.setChecked(checked)
        self.setCursor(Qt.CursorShape.PointingHandCursor)
        self.setFixedSize(42, 24)
        self._offset = 1.0 if checked else 0.0
        self._animation = QVariantAnimation(self)
        self._animation.setDuration(160)
        self._animation.setStartValue(self._offset)
        self._animation.valueChanged.connect(self._set_offset)
        self.toggled.connect(self._animate)

    def _set_offset(self, value) -> None:
        self._offset = float(value)
        self.update()

    def _animate(self, checked: bool) -> None:
        self._animation.stop()
        self._animation.setStartValue(self._offset)
        self._animation.setEndValue(1.0 if checked else 0.0)
        self._animation.start()

    def paintEvent(self, event) -> None:  # noqa: N802
        painter = QPainter(self)
        painter.setRenderHint(QPainter.RenderHint.Antialiasing)
        rect = QRectF(0.5, 0.5, self.width() - 1, self.height() - 1)
        track_on = QColor(GOLD)
        track_off = QColor("#243039")
        colour = QColor(
            int(track_off.red() + (track_on.red() - track_off.red()) * self._offset),
            int(track_off.green() + (track_on.green() - track_off.green()) * self._offset),
            int(track_off.blue() + (track_on.blue() - track_off.blue()) * self._offset),
        )
        painter.setPen(QPen(QColor(255, 255, 255, 26) if not self.isChecked() else QColor(0, 0, 0, 0), 1))
        painter.setBrush(colour)
        painter.drawRoundedRect(rect, rect.height() / 2, rect.height() / 2)
        knob_x = 3 + (self.width() - 21) * self._offset
        painter.setPen(Qt.PenStyle.NoPen)
        painter.setBrush(QColor("#14100A") if self._offset > 0.5 else QColor("#D5DCE0"))
        painter.drawEllipse(QRectF(knob_x, 3, 18, 18))
        painter.end()


class Segmented(QWidget):
    """A pill of mutually exclusive options."""

    def __init__(self, options: list[str], current: int = 0, parent: QWidget | None = None) -> None:
        super().__init__(parent)
        self.buttons: list[QPushButton] = []
        layout = QHBoxLayout(self)
        layout.setContentsMargins(3, 3, 3, 3)
        layout.setSpacing(3)
        self.setStyleSheet("Segmented { background: #0A1116; border: 1px solid #22303A; border-radius: 10px; }")
        self._group = []
        for index, label in enumerate(options):
            button = QPushButton(label)
            button.setCheckable(True)
            button.setChecked(index == current)
            button.setCursor(Qt.CursorShape.PointingHandCursor)
            button.setAccessibleName(label)
            button.setStyleSheet(
                "QPushButton { border: 0; border-radius: 7px; padding: 8px 16px; color: #8F9BA6; background: transparent; }"
                "QPushButton:checked { background: #1B2830; color: #F5F0E7; }"
                "QPushButton:hover { color: #F5F0E7; }"
            )
            button.clicked.connect(lambda _=False, i=index: self.set_current(i))
            layout.addWidget(button)
            self.buttons.append(button)
        self._current = current

    def set_current(self, index: int) -> None:
        self._current = max(0, min(len(self.buttons) - 1, index))
        for position, button in enumerate(self.buttons):
            button.setChecked(position == self._current)

    def current(self) -> int:
        return self._current


class StrengthMeter(QWidget):
    def __init__(self, parent: QWidget | None = None) -> None:
        super().__init__(parent)
        self._score = 0
        self.setFixedHeight(6)
        self.setSizePolicy(QSizePolicy.Policy.Expanding, QSizePolicy.Policy.Fixed)

    def set_score(self, score: int) -> None:
        self._score = max(0, min(4, score))
        self.update()

    def paintEvent(self, event) -> None:  # noqa: N802
        painter = QPainter(self)
        painter.setRenderHint(QPainter.RenderHint.Antialiasing)
        gap = 6
        width = (self.width() - gap * 3) / 4
        colours = ["#333B41", WINE, "#C9A96A", TEAL, OK]
        for index in range(4):
            rect = QRectF(index * (width + gap), 0, width, self.height())
            active = index < self._score
            colour = QColor(colours[self._score] if active else "#1D262C")
            painter.setPen(Qt.PenStyle.NoPen)
            painter.setBrush(colour)
            painter.drawRoundedRect(rect, 3, 3)
        painter.end()


class KeyboardPreview(QWidget):
    """A small, honest preview of the letter rows for the chosen layout."""

    ROWS = {
        "us": ["QWERTYUIOP", "ASDFGHJKL", "ZXCVBNM"],
        "gb": ["QWERTYUIOP", "ASDFGHJKL", "ZXCVBNM"],
        "in": ["QWERTYUIOP", "ASDFGHJKL", "ZXCVBNM"],
        "de": ["QWERTZUIOPÜ", "ASDFGHJKLÖÄ", "YXCVBNM"],
        "fr": ["AZERTYUIOP", "QSDFGHJKLM", "WXCVBN"],
        "es": ["QWERTYUIOP", "ASDFGHJKLÑ", "ZXCVBNM"],
        "jp": ["QWERTYUIOP", "ASDFGHJKL", "ZXCVBNM"],
        "br": ["QWERTYUIOP", "ASDFGHJKLÇ", "ZXCVBNM"],
    }

    def __init__(self, parent: QWidget | None = None) -> None:
        super().__init__(parent)
        self._layout = "us"
        self.setMinimumHeight(150)
        self.setSizePolicy(QSizePolicy.Policy.Expanding, QSizePolicy.Policy.Fixed)

    def set_layout(self, code: str) -> None:
        self._layout = code if code in self.ROWS else "us"
        self.update()

    def paintEvent(self, event) -> None:  # noqa: N802
        painter = QPainter(self)
        painter.setRenderHint(QPainter.RenderHint.Antialiasing)
        rows = self.ROWS[self._layout]
        key = 30
        gap = 5
        top = 8
        for index, row in enumerate(rows):
            width = len(row) * (key + gap) - gap
            left = (self.width() - width) / 2 + index * 6
            for position, letter in enumerate(row):
                rect = QRectF(left + position * (key + gap), top + index * (key + gap), key, key)
                painter.setPen(QPen(QColor("#2A3841"), 1))
                painter.setBrush(QColor("#101A21"))
                painter.drawRoundedRect(rect, 6, 6)
                painter.setPen(QColor(INK))
                painter.setFont(QFont("Inter", 9, QFont.Weight.DemiBold))
                painter.drawText(rect, Qt.AlignmentFlag.AlignCenter, letter)
        bar = QRectF(self.width() / 2 - 90, top + 3 * (key + gap) + 4, 180, 26)
        painter.setPen(QPen(QColor("#2A3841"), 1))
        painter.setBrush(QColor("#0B141A"))
        painter.drawRoundedRect(bar, 6, 6)
        painter.setPen(QColor(FAINT))
        painter.setFont(QFont("Inter", 8))
        painter.drawText(bar, Qt.AlignmentFlag.AlignCenter, "space")
        painter.end()


class DesktopPreview(QWidget):
    """Live mock of the desktop that mirrors the choices on this screen."""

    def __init__(self, parent: QWidget | None = None) -> None:
        super().__init__(parent)
        self.theme = "dark"
        self.accent = "#D9BE88"
        self.wallpaper_path = ""
        self.taskbar = "center"
        self.animations = "full"
        self._pixmap: QPixmap | None = None
        self._pixmap_path = ""
        self.setMinimumSize(420, 268)
        self.setSizePolicy(QSizePolicy.Policy.Expanding, QSizePolicy.Policy.Expanding)

    def configure(self, theme: str, accent: str, wallpaper_path: str, taskbar: str, animations: str) -> None:
        self.theme = theme
        self.accent = accent
        self.wallpaper_path = wallpaper_path
        self.taskbar = taskbar
        self.animations = animations
        if wallpaper_path != self._pixmap_path:
            pixmap = QPixmap(wallpaper_path) if wallpaper_path else QPixmap()
            self._pixmap = pixmap if not pixmap.isNull() else None
            self._pixmap_path = wallpaper_path
        self.update()

    def paintEvent(self, event) -> None:  # noqa: N802
        painter = QPainter(self)
        painter.setRenderHint(QPainter.RenderHint.Antialiasing)
        screen = QRectF(0, 0, self.width(), self.height())
        path = QPainterPath()
        path.addRoundedRect(screen, 16, 16)
        painter.setClipPath(path)

        if self._pixmap is not None:
            scaled = self._pixmap.scaled(
                self.size(), Qt.AspectRatioMode.KeepAspectRatioByExpanding,
                Qt.TransformationMode.SmoothTransformation,
            )
            painter.drawPixmap(int((self.width() - scaled.width()) / 2),
                               int((self.height() - scaled.height()) / 2), scaled)
        else:
            fallback = QLinearGradient(0, 0, self.width(), self.height())
            fallback.setColorAt(0, QColor("#101B22"))
            fallback.setColorAt(1, QColor("#241E16"))
            painter.fillRect(screen, fallback)

        tint = 0.06 if self.theme == "dark" else 0.02
        painter.fillRect(screen, QColor(6, 9, 12, int(255 * tint)))

        light = self.theme == "light"
        text = QColor("#12161A") if light else QColor("#F6F1E7")
        dim = QColor(18, 22, 26, 150) if light else QColor(246, 241, 231, 150)

        painter.setPen(QColor(255, 255, 255, 30))
        painter.setBrush(QColor(255, 255, 255, 44 if not light else 128))
        painter.drawRoundedRect(QRectF(18, 14, self.width() - 36, 22), 11, 11)
        painter.setBrush(text)
        painter.setFont(QFont("Inter", 8, QFont.Weight.DemiBold))
        painter.drawText(QRectF(32, 14, 120, 22), Qt.AlignmentFlag.AlignVCenter, "AURELIA")
        painter.setBrush(dim)
        for index in range(3):
            painter.drawEllipse(QPointF(self.width() - 42 - index * 14, 25), 3, 3)

        painter.setPen(text)
        font = QFont("Playfair Display", max(16, int(self.height() * 0.13)))
        painter.setFont(font)
        painter.drawText(QRectF(24, self.height() * 0.26, self.width() - 48, 46),
                         Qt.AlignmentFlag.AlignLeft | Qt.AlignmentFlag.AlignVCenter, "Saturday")
        painter.setBrush(QColor(self.accent))
        painter.setPen(Qt.PenStyle.NoPen)
        painter.drawRoundedRect(QRectF(24, self.height() * 0.26 + 46, 46, 3), 2, 2)

        dock_width = 176
        dock_x = (self.width() - dock_width) / 2 if self.taskbar == "center" else 22
        dock = QRectF(dock_x, self.height() - 44, dock_width, 30)
        painter.setPen(QPen(QColor(255, 255, 255, 24), 1))
        painter.setBrush(QColor(10, 14, 18, 150 if not light else 110))
        painter.drawRoundedRect(dock, 15, 15)
        icon_colours = [self.accent, "#7FC7B6", "#C07B72", "#8AA9D6", "#D9BE88"]
        for index, colour in enumerate(icon_colours):
            painter.setBrush(QColor(colour))
            painter.setPen(Qt.PenStyle.NoPen)
            painter.drawRoundedRect(QRectF(dock.x() + 11 + index * 30, dock.y() + 8, 14, 14), 4, 4)

        painter.setPen(QColor(self.accent))
        painter.setFont(QFont("Inter", 8))
        painter.drawText(QRectF(self.width() - 150, self.height() - 30, 128, 16),
                         Qt.AlignmentFlag.AlignRight,
                         "Full motion" if self.animations == "full" else "Reduced motion")
        painter.end()
