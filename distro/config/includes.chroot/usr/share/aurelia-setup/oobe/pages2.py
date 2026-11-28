"""Second half of the setup screens: transfer, personalisation, privacy,
assistant, gaming, installation and the final summary."""
from __future__ import annotations

import os
import time
from pathlib import Path
from typing import Optional

from PyQt6.QtCore import Qt, QThread, QTimer, pyqtSignal
from PyQt6.QtGui import QColor, QPainter, QPixmap
from PyQt6.QtWidgets import (
    QButtonGroup, QCheckBox, QColorDialog, QComboBox, QFileDialog, QFrame,
    QGridLayout, QHBoxLayout, QLabel, QMessageBox, QProgressBar, QPushButton,
    QRadioButton, QScrollArea, QSizePolicy, QTextEdit, QVBoxLayout, QWidget,
)

from . import state as st
from . import system as sysint
from .pages import AvatarView, ChoiceCard, Page, Worker, card, field, heading, hline, label, toggle_row
from .theme import GOLD, INK, MUTED, DesktopPreview, LogoMark, Segmented, Toggle, accent_colour


class ImportPage(Page):
    title = "Files and restore"

    def build(self) -> QWidget:
        block = QWidget()
        layout = QVBoxLayout(block)
        layout.setContentsMargins(0, 0, 0, 0)
        layout.setSpacing(14)
        layout.addWidget(heading("STEP 08 · BRINGING THINGS TOGETHER", "Bringing everything together?",
                                 "Start clean, copy what matters from Windows, or restore an AureliaOS backup. "
                                 "A Windows drive is only ever mounted read-only."))
        self.group = QButtonGroup(block)
        options = [
            ("new", "Set up as a new device",
             "Start fresh. No other drive is opened, changed or formatted."),
            ("windows", "Import from Windows",
             "Copy Documents, Downloads, Pictures, Videos, Desktop, Music and browser bookmarks."),
            ("backup", "Restore from an AureliaOS backup",
             "Open Backup & Restore and scan a drive or network repository for an encrypted snapshot."),
        ]
        for index, (key, title, description) in enumerate(options):
            choice = ChoiceCard(title, description)
            choice.setProperty("mode", key)
            self.group.addButton(choice, index)
            layout.addWidget(choice)
            choice.clicked.connect(lambda _=False, mode=key: self._mode(mode))
        self.group.button(0).setChecked(True)

        self.panel = QWidget()
        self.panel.setSizePolicy(QSizePolicy.Policy.Preferred, QSizePolicy.Policy.Maximum)
        self.panel_layout = QVBoxLayout(self.panel)
        self.panel_layout.setContentsMargins(0, 0, 0, 0)
        self.panel_layout.setSpacing(10)
        layout.addWidget(self.panel)

        self.new_note = label("Nothing else will be touched. You can bring files across later from "
                              "Backup & Restore or the Windows Migration app.", "hint", True)

        self.windows_card, windows_layout = card(8)
        self.scan_button = QPushButton("Scan for Windows installations")
        self.scan_button.clicked.connect(self.scan)
        windows_layout.addWidget(self.scan_button)
        self.scan_status = label("The drive is mounted read-only. BitLocker volumes must be unlocked first.",
                                 "hint", True)
        windows_layout.addWidget(self.scan_status)
        self.user_combo = QComboBox()
        self.user_combo.currentIndexChanged.connect(self._user_changed)
        self.user_combo.setVisible(False)
        windows_layout.addWidget(self.user_combo)
        self.folder_area = QScrollArea()
        self.folder_area.setWidgetResizable(True)
        self.folder_area.setMaximumHeight(190)
        self.folder_area.setHorizontalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAlwaysOff)
        self.folder_holder = QWidget()
        self.folder_layout = QVBoxLayout(self.folder_holder)
        self.folder_layout.setContentsMargins(0, 0, 4, 0)
        self.folder_layout.setSpacing(2)
        self.folder_area.setWidget(self.folder_holder)
        self.folder_area.setVisible(False)
        windows_layout.addWidget(self.folder_area)
        self.bookmarks_check = QCheckBox("Import browser bookmarks into Apex")
        self.bookmarks_check.setVisible(False)
        windows_layout.addWidget(self.bookmarks_check)
        self.total_label = label("", "body")
        windows_layout.addWidget(self.total_label)
        self.migration_button = QPushButton("Open the full Windows Migration app…")
        self.migration_button.setObjectName("link")
        self.migration_button.clicked.connect(lambda: sysint.open_app(st.MIGRATION_APP))
        windows_layout.addWidget(self.migration_button, alignment=Qt.AlignmentFlag.AlignLeft)

        self.backup_card, backup_layout = card(8)
        backup_layout.addWidget(label("Backup & Restore", "value"))
        backup_layout.addWidget(label("Restores are verified before they are applied. Encrypted repositories "
                                      "ask for their own password inside the app.", "hint", True))
        open_backup = QPushButton("Open Backup & Restore…")
        open_backup.clicked.connect(lambda: sysint.open_app(st.BACKUP_APP))
        backup_layout.addWidget(open_backup, alignment=Qt.AlignmentFlag.AlignLeft)

        self._mode("new")
        self.volumes: list[dict] = []
        self.folder_checks: dict[str, tuple[QCheckBox, int]] = {}
        self._worker: Optional[Worker] = None
        return block

    def _mode(self, mode: str) -> None:
        self.state["import_mode"] = mode
        for button in self.group.buttons():
            button.setChecked(button.property("mode") == mode)
        while self.panel_layout.count():
            item = self.panel_layout.takeAt(0)
            widget = item.widget()
            if widget is not None:
                widget.setParent(None)
        if mode == "new":
            self.panel_layout.addWidget(self.new_note)
        elif mode == "windows":
            self.panel_layout.addWidget(self.windows_card)
        else:
            self.panel_layout.addWidget(self.backup_card)

    def enter(self) -> None:
        self.window.set_continue_enabled(True)

    def scan(self) -> None:
        self.scan_button.setEnabled(False)
        self.scan_status.setText("Looking for NTFS volumes…")
        self._worker = Worker(sysint.windows_volumes, self)
        self._worker.result.connect(self._scanned)
        self._worker.start()

    def _scanned(self, result) -> None:
        self.scan_button.setEnabled(True)
        if isinstance(result, Exception):
            self.scan_status.setText(f"Scan failed: {result}")
            return
        self.volumes = result or []
        usable = [volume for volume in self.volumes if volume["users"]]
        if not usable:
            errors = {volume["error"] for volume in self.volumes if volume["error"]}
            self.scan_status.setText(
                "No readable Windows installation was found. "
                + (" ".join(sorted(errors)) if errors else
                   "Connect the drive, mount it in Files, then scan again."))
            return
        self.scan_status.setText(f"Found {len(usable)} Windows installation(s). Choose what to bring across.")
        self.user_combo.blockSignals(True)
        self.user_combo.clear()
        for volume in usable:
            for user in volume["users"]:
                self.user_combo.addItem(
                    f"{user['name']} on {volume['label']} ({sysint.human_size(volume['size'])})",
                    (volume, user))
        self.user_combo.blockSignals(False)
        self.user_combo.setVisible(True)
        self._user_changed(0)

    def _user_changed(self, _index: int) -> None:
        while self.folder_layout.count():
            item = self.folder_layout.takeAt(0)
            widget = item.widget()
            if widget is not None:
                widget.deleteLater()
        self.folder_checks = {}
        data = self.user_combo.currentData()
        if not data:
            return
        volume, user = data
        self.state["windows_root"] = user["root"]
        found = user["folders"]
        if not found:
            self.folder_layout.addWidget(label("This account has no standard folders to copy.", "hint"))
        for name, _label in st.IMPORT_FOLDERS:
            if name not in found:
                continue
            size = sysint.folder_size(found[name])
            check = QCheckBox(f"{name}   ·   {sysint.human_size(size)}")
            check.setChecked(True)
            check.toggled.connect(self._update_total)
            self.folder_checks[name] = (check, size)
            self.folder_layout.addWidget(check)
        self.bookmarks_check.setVisible(bool(user["bookmarks"]))
        self.bookmarks_check.setChecked(bool(user["bookmarks"]))
        self.folder_area.setVisible(True)
        self._update_total()

    def _update_total(self) -> None:
        total = sum(size for check, size in self.folder_checks.values() if check.isChecked())
        self.total_label.setText(f"Estimated copy   {sysint.human_size(total)}   ·   copied to "
                                 "~/Import/Windows/")

    def collect(self) -> bool:
        mode = self.state.get("import_mode", "new")
        if mode != "windows":
            self.state["import_folders"] = []
            self.state["import_bookmarks"] = False
            self.state["import_sources"] = []
            return True
        data = self.user_combo.currentData()
        if not data:
            self.state["import_folders"] = []
            self.state["import_bookmarks"] = False
            self.state["import_sources"] = []
            return True
        _volume, user = data
        selected = [name for name, (check, _size) in self.folder_checks.items() if check.isChecked()]
        self.state["import_sources"] = [(user["folders"][name], f"{user['name']}/{name}") for name in selected]
        self.state["import_folders"] = selected
        self.state["import_bookmarks"] = self.bookmarks_check.isChecked() and self.bookmarks_check.isVisible()
        self.state["import_bookmark_files"] = user["bookmarks"]
        return True

    def preview(self) -> QWidget | None:
        frame, layout = card(10)
        layout.addWidget(label("PRIVACY OF THE IMPORT", "section"))
        for title, body in (
            ("Read-only", "The Windows partition is mounted without write access."),
            ("Nothing is deleted", "Files are copied, never moved."),
            ("No Windows programs", "Windows applications cannot run here; the Migration app maps "
                                    "supported apps to real Linux packages."),
            ("You choose", "Only the folders you tick are copied."),
        ):
            layout.addWidget(label(title, "value"))
            layout.addWidget(label(body, "hint", True))
            layout.addSpacing(4)
        return frame


class PersonalizePage(Page):
    title = "Make Aurelia yours"

    def build(self) -> QWidget:
        block = QWidget()
        layout = QVBoxLayout(block)
        layout.setContentsMargins(0, 0, 0, 0)
        layout.setSpacing(16)
        layout.addWidget(heading("STEP 09 · PERSONALISATION", "Make Aurelia yours.",
                                 "These choices are applied to your account now and can be changed at any "
                                 "time in Settings."))
        self.theme_segmented = Segmented([name for _key, name, _desc in st.THEMES], 0)
        for index, button in enumerate(self.theme_segmented.buttons):
            button.clicked.connect(lambda _=False, i=index: self._theme(i))
        layout.addWidget(field("Appearance", self.theme_segmented,
                               "Automatic follows daylight and switches at 07:00 and 19:00."))

        accent_block = QWidget()
        accent_layout = QHBoxLayout(accent_block)
        accent_layout.setContentsMargins(0, 0, 0, 0)
        accent_layout.setSpacing(10)
        self.accent_group = QButtonGroup(block)
        for index, (name, _rgb, hex_value) in enumerate(st.ACCENTS):
            button = QPushButton()
            button.setCheckable(True)
            button.setFixedSize(30, 30)
            button.setCursor(Qt.CursorShape.PointingHandCursor)
            button.setStyleSheet(
                f"QPushButton {{ background: {hex_value}; border-radius: 15px; border: 2px solid transparent; }}"
                "QPushButton:checked { border: 2px solid #F5F0E7; }"
                "QPushButton:hover { border: 2px solid rgba(255,255,255,0.5); }")
            button.setToolTip(name)
            button.setAccessibleName(f"{name} accent colour")
            self.accent_group.addButton(button, index)
            button.clicked.connect(lambda _=False, i=index: self._accent(i))
            accent_layout.addWidget(button)
        custom = QPushButton("Custom…")
        custom.setObjectName("quiet")
        custom.clicked.connect(self._custom_accent)
        accent_layout.addWidget(custom)
        accent_layout.addStretch(1)
        layout.addWidget(field("Accent colour", accent_block))

        walls = QWidget()
        self.wallpaper_layout = QGridLayout(walls)
        self.wallpaper_layout.setContentsMargins(0, 0, 0, 0)
        self.wallpaper_layout.setSpacing(10)
        self.wallpaper_tiles: list[WallpaperTileCls] = []
        for index, (identifier, name, description, _family) in enumerate(st.WALLPAPERS):
            tile = WallpaperTileCls(identifier, name, st.wallpaper_path(identifier))
            tile.setToolTip(f"{name} — {description}")
            tile.clicked.connect(lambda _=False, value=identifier: self._wallpaper(value))
            self.wallpaper_layout.addWidget(tile, index // 3, index % 3)
            self.wallpaper_tiles.append(tile)
        custom_tile = QPushButton("Choose a file…")
        custom_tile.setFixedSize(148, 96)
        custom_tile.setObjectName("quiet")
        custom_tile.clicked.connect(self._custom_wallpaper)
        self.wallpaper_layout.addWidget(custom_tile, len(st.WALLPAPERS) // 3, len(st.WALLPAPERS) % 3)
        layout.addWidget(field("Wallpaper", walls))

        self.taskbar_segmented = Segmented([name for _key, name, _desc in st.TASKBAR_MODES], 0)
        for index, button in enumerate(self.taskbar_segmented.buttons):
            button.clicked.connect(lambda _=False, i=index: self._taskbar(i))
        layout.addWidget(field("Dock", self.taskbar_segmented,
                               "The dock position is written to Plasma's panel configuration."))

        self.motion_segmented = Segmented(["Full animations", "Reduced animations"], 0)
        for index, button in enumerate(self.motion_segmented.buttons):
            button.clicked.connect(lambda _=False, i=index: self._motion(i))
        layout.addWidget(field("Motion", self.motion_segmented,
                               "Reduced motion removes window and menu transitions without changing layout."))
        return block

    def _theme(self, index: int) -> None:
        self.theme_segmented.set_current(index)
        self.state["theme"] = st.THEMES[index][0]
        self.window.refresh_preview()

    def _accent(self, index: int) -> None:
        self.accent_group.button(index).setChecked(True)
        self.state["accent"] = st.ACCENTS[index][0]
        self.state["accent_custom"] = ""
        self.window.refresh_preview()

    def _custom_accent(self) -> None:
        colour = QColorDialog.getColor(accent_colour(st.accent_rgb(self.state)), self, "Accent colour")
        if colour.isValid():
            self.state["accent"] = "Custom"
            self.state["accent_custom"] = colour.name()
            for button in self.accent_group.buttons():
                button.setChecked(False)
            self.window.refresh_preview()

    def _wallpaper(self, identifier: str) -> None:
        self.state["wallpaper"] = identifier
        for tile in self.wallpaper_tiles:
            tile.setChecked(tile.identifier == identifier)
        self.window.refresh_preview()

    def _custom_wallpaper(self) -> None:
        path, _ = QFileDialog.getOpenFileName(self, "Choose a wallpaper", str(Path.home()),
                                              "Images (*.png *.jpg *.jpeg *.webp)")
        if not path:
            return
        pixmap = QPixmap(path)
        if pixmap.isNull():
            QMessageBox.warning(self, "Wallpaper", "That file could not be read as an image.")
            return
        target = st.aurelia_config_dir() / "wallpaper.png"
        pixmap.scaled(3840, 2160, Qt.AspectRatioMode.KeepAspectRatioByExpanding,
                      Qt.TransformationMode.SmoothTransformation).save(str(target), "PNG")
        os.chmod(target, 0o600)
        self.state["wallpaper"] = str(target)
        for tile in self.wallpaper_tiles:
            tile.setChecked(False)
        self.window.refresh_preview()

    def _taskbar(self, index: int) -> None:
        self.taskbar_segmented.set_current(index)
        self.state["taskbar"] = st.TASKBAR_MODES[index][0]
        self.window.refresh_preview()

    def _motion(self, index: int) -> None:
        self.motion_segmented.set_current(index)
        self.state["animations"] = "full" if index == 0 else "reduced"
        self.window.refresh_preview()

    def enter(self) -> None:
        self.window.set_continue_enabled(True)
        for index, (key, _name, _desc) in enumerate(st.THEMES):
            if key == self.state.get("theme"):
                self.theme_segmented.set_current(index)
        for index, (key, _name, _desc) in enumerate(st.TASKBAR_MODES):
            if key == self.state.get("taskbar"):
                self.taskbar_segmented.set_current(index)
        self.motion_segmented.set_current(0 if self.state.get("animations", "full") == "full" else 1)
        for index, (name, _rgb, _hex) in enumerate(st.ACCENTS):
            if name == self.state.get("accent"):
                self.accent_group.button(index).setChecked(True)
        for tile in self.wallpaper_tiles:
            tile.setChecked(tile.identifier == self.state.get("wallpaper"))

    def preview(self) -> QWidget | None:
        frame, layout = card(10)
        layout.addWidget(label("LIVE PREVIEW", "section"))
        self.desktop_preview = DesktopPreview()
        self.desktop_preview.setMinimumHeight(250)
        layout.addWidget(self.desktop_preview)
        layout.addWidget(label("A faithful mock of the wallpaper, dock and accent — not a screenshot.",
                               "hint", True))
        QTimer.singleShot(0, self.refresh_preview)
        return frame

    def refresh_preview(self) -> None:
        if not hasattr(self, "desktop_preview"):
            return
        self.desktop_preview.configure(
            "light" if self.state.get("theme") == "light" else "dark",
            st.accent_hex(self.state),
            st.wallpaper_path(self.state.get("wallpaper", "AureliaSolstice")),
            self.state.get("taskbar", "center"),
            self.state.get("animations", "full"),
        )


class PrivacyPage(Page):
    title = "Privacy and security"

    def build(self) -> QWidget:
        block = QWidget()
        layout = QVBoxLayout(block)
        layout.setContentsMargins(0, 0, 0, 0)
        layout.setSpacing(8)
        layout.addWidget(heading("STEP 10 · PRIVACY", "Privacy, decided by you.",
                                 "AureliaOS has no telemetry client. These switches control what "
                                 "applications may ask for and how the system protects itself."))
        self.toggles: dict[str, Toggle] = {}
        for key, title, description, kind in st.PRIVACY_ITEMS:
            if kind == "readonly":
                row, row_layout = card(4)
                row_layout.addWidget(label(title, "value"))
                row_layout.addWidget(label(description, "hint", True))
                encrypted = self.window.hardware["encrypted"]
                row_layout.addWidget(label("Encrypted (LUKS detected)" if encrypted else
                                           "Not encrypted on this installation — enable it in Settings → Security",
                                           "ok" if encrypted else "hint"))
                layout.addWidget(row)
                continue
            toggle = Toggle(checked=bool(self.state["privacy"].get(key, False)))
            toggle.setAccessibleName(title)
            self.toggles[key] = toggle
            row = toggle_row(title, description, toggle)
            row.setMinimumHeight(46)
            layout.addWidget(row)
        layout.addWidget(label("Every switch here can be changed later in Settings → Privacy. The firewall "
                               "and automatic updates are applied to the system; the rest are recorded for "
                               "your account.", "hint", True))
        return block

    def enter(self) -> None:
        self.window.set_continue_enabled(True)

    def collect(self) -> bool:
        for key, toggle in self.toggles.items():
            self.state["privacy"][key] = toggle.isChecked()
        return True

    def preview(self) -> QWidget | None:
        frame, layout = card(10)
        layout.addWidget(label("WHAT AURELIA NEVER DOES", "section"))
        for text in ("Create an advertising identifier",
                     "Upload documents, photos or browsing history",
                     "Require an online account to finish setup",
                     "Sell or share a profile of you"):
            layout.addWidget(label("—   " + text, "hint", True))
        layout.addSpacing(10)
        layout.addWidget(label("DEVICE PROTECTION", "section"))
        hardware = self.window.hardware
        layout.addWidget(label(f"Firmware          {hardware['firmware']}", "hint"))
        layout.addWidget(label("Disk encryption   " + ("LUKS detected" if hardware["encrypted"] else "not enabled"),
                               "hint"))
        layout.addWidget(label("Firewall          " + ("ufw available" if sysint.have("ufw") else "not installed"),
                               "hint"))
        return frame


class AiPage(Page):
    title = "Aurelia AI"

    def build(self) -> QWidget:
        block = QWidget()
        layout = QVBoxLayout(block)
        layout.setContentsMargins(0, 0, 0, 0)
        layout.setSpacing(14)
        layout.addWidget(heading("STEP 11 · ASSISTANT", "Meet your new assistant.",
                                 "Aurelia AI is designed to search your files, explain settings and help "
                                 "with everyday tasks — on your terms."))
        capabilities, caps_layout = card(6)
        for text in ("Find a file by describing it",
                     "Explain a setting or an error message",
                     "Draft, summarise and organise",
                     "Run supported system tasks with your approval"):
            caps_layout.addWidget(label("—   " + text, "body", True))
        layout.addWidget(capabilities)
        self.enable = Toggle(checked=bool(self.state.get("ai_enabled", True)))
        self.enable.setAccessibleName("Enable Aurelia AI")
        layout.addWidget(toggle_row("Enable Aurelia AI",
                                    "You can turn it off at any time without affecting the rest of the system.",
                                    self.enable))
        self.scope_group = QButtonGroup(block)
        for index, (key, title, description) in enumerate(st.AI_SCOPES):
            radio = QRadioButton(f"{title} — {description}")
            radio.setProperty("scope", key)
            self.scope_group.addButton(radio, index)
            if key == self.state.get("ai_scope", "on-device"):
                radio.setChecked(True)
            layout.addWidget(radio)
        honesty, honesty_layout = card(6)
        honesty_layout.addWidget(label("ABOUT THIS BUILD", "section"))
        honesty_layout.addWidget(label(
            "AureliaOS 1.0 records your assistant preference and privacy scope, but does not bundle an AI "
            "engine yet. No model is downloaded, no account is required and no API key is ever needed to "
            "finish setup. When the assistant ships, it reads this choice before doing anything.",
            "hint", True))
        layout.addWidget(honesty)
        return block

    def collect(self) -> bool:
        self.state["ai_enabled"] = self.enable.isChecked()
        button = self.scope_group.checkedButton()
        self.state["ai_scope"] = button.property("scope") if button else "on-device"
        return True

    def preview(self) -> QWidget | None:
        frame, layout = card(10)
        layout.addWidget(label("ASSISTANT PREVIEW", "section"))
        bubble = QLabel("Where did I put the invoice from October?")
        bubble.setWordWrap(True)
        bubble.setStyleSheet("background: #16232B; border-radius: 10px; padding: 10px 12px; color: #F5F0E7;")
        layout.addWidget(bubble)
        answer = QLabel("Three matches in Documents/Invoices, all local to this computer.")
        answer.setWordWrap(True)
        answer.setStyleSheet("background: rgba(217,190,136,0.12); border: 1px solid rgba(217,190,136,0.35);"
                             " border-radius: 10px; padding: 10px 12px; color: #EADFC8;")
        layout.addWidget(answer)
        layout.addWidget(label("Illustration of the intended experience; the assistant is not installed in "
                               "this build.", "hint", True))
        return frame


class GamingPage(Page):
    title = "Gaming"

    def build(self) -> QWidget:
        block = QWidget()
        layout = QVBoxLayout(block)
        layout.setContentsMargins(0, 0, 0, 0)
        layout.setSpacing(14)
        layout.addWidget(heading("STEP 12 · GAMING", "Aurelia Gaming Mode.",
                                 "Tune how the system behaves while you play. Nothing here promises a frame "
                                 "rate; it controls background work and scheduling."))
        hardware = self.window.hardware
        spec, spec_layout = card(4)
        spec_layout.addWidget(label("THIS COMPUTER", "section"))
        spec_layout.addWidget(label(f"Processor   {hardware['cpu']}", "body", True))
        spec_layout.addWidget(label(f"Graphics    {hardware['gpu']}", "body", True))
        spec_layout.addWidget(label(f"Memory      {hardware['ram']}   ·   {hardware['cores']} threads", "body"))
        spec_layout.addWidget(label("GameMode    " + ("installed" if hardware["gaming"] else
                                                      "not installed in this build"), "hint"))
        layout.addWidget(spec)
        self.enable = Toggle(checked=bool(self.state.get("gaming_enabled", True)))
        self.enable.setAccessibleName("Enable gaming optimisations")
        layout.addWidget(toggle_row("Gaming optimisations",
                                    "Enables GameMode for launched games when the service is available.",
                                    self.enable))
        self.mode = Segmented([name for _key, name, _desc in st.GAMING_MODES], 0)
        for index, button in enumerate(self.mode.buttons):
            button.clicked.connect(lambda _=False, i=index: self._mode(i))
        layout.addWidget(field("Performance preference", self.mode, st.GAMING_MODES[0][2]))
        self.detection = Toggle(checked=bool(self.state.get("gaming_detection", True)))
        layout.addWidget(toggle_row("Detect games automatically",
                                    "Recognise full-screen games and apply the preference while they run.",
                                    self.detection))
        self.background = Toggle(checked=bool(self.state.get("gaming_background", True)))
        layout.addWidget(toggle_row("Pause background indexing during games",
                                    "Holds file indexing and thumbnail generation until you stop playing.",
                                    self.background))
        self.mode_note = label("", "hint", True)
        layout.addWidget(self.mode_note)
        return block

    def _mode(self, index: int) -> None:
        self.mode.set_current(index)
        self.state["gaming_mode"] = st.GAMING_MODES[index][0]
        self.mode_note.setText(st.GAMING_MODES[index][2])

    def collect(self) -> bool:
        self.state["gaming_enabled"] = self.enable.isChecked()
        self.state["gaming_detection"] = self.detection.isChecked()
        self.state["gaming_background"] = self.background.isChecked()
        return True

    def preview(self) -> QWidget | None:
        frame, layout = card(10)
        layout.addWidget(label("WHILE A GAME RUNS", "section"))
        for text in ("Background indexing pauses", "The game process gets CPU priority",
                     "Notifications are held until you exit", "The power profile favours performance"):
            layout.addWidget(label("—   " + text, "hint", True))
        layout.addSpacing(8)
        layout.addWidget(label("HONEST LIMITS", "section"))
        layout.addWidget(label("Frame rate depends on your hardware and the game. AureliaOS will not claim "
                               "otherwise.", "hint", True))
        return frame


class WindowsPage(Page):
    title = "Windows apps"

    def build(self) -> QWidget:
        block = QWidget()
        layout = QVBoxLayout(block)
        layout.setContentsMargins(0, 0, 0, 0)
        layout.setSpacing(12)
        layout.addWidget(heading("STEP 13 · WINDOWS APPS", "Your Windows apps, on AureliaOS.",
                                 "Run many of your favourite Windows applications without leaving "
                                 "AureliaOS. Each one gets its own environment, and nothing is installed "
                                 "until you open an installer."))
        self.group = QButtonGroup(block)
        enable = ChoiceCard(
            "Enable Windows application compatibility",
            "Installs Wine, winetricks, DXVK, Vulkan tools and bubblewrap (about 250 MB). "
            "Aurelia AppBridge then opens when you double-click an EXE or MSI.")
        enable.setProperty("mode", "enable")
        later = ChoiceCard(
            "Configure later",
            "Nothing is downloaded now. Open Aurelia AppBridge from the application menu "
            "whenever you want to install Windows software.")
        later.setProperty("mode", "later")
        for index, choice in enumerate((enable, later)):
            self.group.addButton(choice, index)
            layout.addWidget(choice)
            choice.clicked.connect(lambda _=False, mode=choice.property("mode"): self._mode(mode))
        self.group.button(0).setChecked(True)
        for button in self.group.buttons():
            if button.property("mode") == self.state.get("windows_compat", "enable"):
                button.setChecked(True)

        learn = QPushButton("Learn more about compatibility")
        learn.setObjectName("link")
        learn.clicked.connect(self._toggle_learn)
        layout.addWidget(learn, alignment=Qt.AlignmentFlag.AlignLeft)
        self.learn_card, learn_layout = card(8)
        learn_layout.addWidget(label("WHAT THIS REALLY MEANS", "section"))
        for line in (
            "Supported: ordinary Win32 programs such as 7-Zip, Notepad++ and many older editors.",
            "Partial: Electron and .NET applications, depending on their runtime and audio needs.",
            "Not supported: anti-cheat games, kernel drivers, MSIX packages and current "
            "Microsoft Office or Adobe Creative Cloud installers.",
            "Wine is a compatibility layer, not a security sandbox. AppBridge offers optional "
            "isolation, but the safest assumption is that a Windows application can read the "
            "environment it runs in.",
        ):
            learn_layout.addWidget(label("—   " + line, "hint", True))
        self.learn_card.setVisible(False)
        layout.addWidget(self.learn_card)

        self.note = label("You can change this choice at any time in Aurelia AppBridge.", "hint", True)
        layout.addWidget(self.note)
        return block

    def _mode(self, mode: str) -> None:
        self.state["windows_compat"] = mode
        for button in self.group.buttons():
            button.setChecked(button.property("mode") == mode)
        self.note.setText(
            "Wine and the Direct3D translation layer will be installed during the next step."
            if mode == "enable" else
            "Nothing will be downloaded. Open Aurelia AppBridge later from the application menu.")

    def _toggle_learn(self) -> None:
        self.learn_card.setVisible(not self.learn_card.isVisible())

    def collect(self) -> bool:
        self.state["windows_compat"] = "later" if not self.group.checkedButton() else (
            self.group.checkedButton().property("mode"))
        return True

    def preview(self) -> QWidget | None:
        frame, layout = card(10)
        layout.addWidget(label("HOW IT FEELS", "section"))
        for line in ("Double-click a Windows installer",
                     "AppBridge identifies it and explains compatibility",
                     "It installs into its own environment",
                     "The application appears in your application menu"):
            layout.addWidget(label("—   " + line, "hint", True))
        layout.addSpacing(8)
        layout.addWidget(label("COMPONENTS", "section"))
        for line in ("Wine 10 · Windows API implementation",
                     "winetricks · Visual C++ and .NET runtimes",
                     "DXVK · Direct3D 9/10/11 over Vulkan",
                     "VKD3D-Proton · only through a Steam Proton runtime"):
            layout.addWidget(label(line, "hint", True))
        return frame


class InstallPage(Page):
    title = "Getting Aurelia ready"

    TASKS = [
        "Checking this computer",
        "Applying your appearance and preferences",
        "Securing your account and device",
        "Bringing your files across",
        "Installing the applications you chose",
        "Preparing Windows application support",
        "Preparing your desktop",
        "Writing the completion record",
    ]

    def build(self) -> QWidget:
        block = QWidget()
        layout = QVBoxLayout(block)
        layout.setContentsMargins(0, 0, 0, 0)
        layout.setSpacing(12)
        layout.addWidget(heading("STEP 14 · INSTALLATION", "Getting Aurelia ready…",
                                 "These are real operations on this computer. A step is only marked complete "
                                 "when it succeeded."))
        self.progress = QProgressBar()
        self.progress.setRange(0, len(self.TASKS))
        self.progress.setValue(0)
        layout.addWidget(self.progress)
        task_card, task_layout = card(4)
        self.rows: list[tuple[QLabel, QLabel]] = []
        for title in self.TASKS:
            row = QHBoxLayout()
            marker = label("○", "hint")
            marker.setFixedWidth(20)
            text = label(title, "body")
            detail = label("", "hint")
            row.addWidget(marker)
            row.addWidget(text, 1)
            row.addWidget(detail)
            task_layout.addLayout(row)
            self.rows.append((marker, detail))
        layout.addWidget(task_card)
        self.status = label("", "body", True)
        layout.addWidget(self.status)
        self.retry_button = QPushButton("Try again")
        self.retry_button.setObjectName("primary")
        self.retry_button.setVisible(False)
        self.retry_button.clicked.connect(self.start)
        layout.addWidget(self.retry_button, alignment=Qt.AlignmentFlag.AlignLeft)
        self.log = QTextEdit()
        self.log.setReadOnly(True)
        self.log.setMinimumHeight(110)
        self.log.setVisible(False)
        layout.addWidget(self.log)
        self.toggle_log = QPushButton("Show details")
        self.toggle_log.setObjectName("link")
        self.toggle_log.clicked.connect(self._toggle_log)
        layout.addWidget(self.toggle_log, alignment=Qt.AlignmentFlag.AlignLeft)
        self.worker: Optional[InstallWorker] = None
        return block

    def _toggle_log(self) -> None:
        self.log.setVisible(not self.log.isVisible())
        self.toggle_log.setText("Hide details" if self.log.isVisible() else "Show details")

    def enter(self) -> None:
        self.window.set_continue_enabled(False)
        if self.worker is not None and self.worker.isRunning():
            return
        if self.state.get("completed"):
            for marker, _detail in self.rows:
                marker.setText("✓")
                marker.setStyleSheet("color: #8CC9A6;")
            self.progress.setValue(len(self.TASKS))
            self.status.setText("Setup already completed. Continue to your desktop.")
            self.window.set_continue_enabled(True)
            return
        self.start()

    def start(self) -> None:
        if self.worker is not None and self.worker.isRunning():
            return
        self.retry_button.setVisible(False)
        self.status.setStyleSheet("")
        for marker, detail in self.rows:
            marker.setText("○")
            marker.setStyleSheet("color: #63707A;")
            detail.setText("")
        self.progress.setValue(0)
        self.log.clear()
        self.status.setText("Starting…")
        self.worker = InstallWorker(self.window.state, self)
        self.worker.task.connect(self._task)
        self.worker.log.connect(self._log)
        self.worker.done.connect(self._done)
        self.worker.start()

    def _task(self, index: int, state: str, message: str) -> None:
        if index < 0 or index >= len(self.rows):
            return
        marker, detail = self.rows[index]
        symbols = {"running": "●", "done": "✓", "warning": "!", "failed": "✕"}
        colours = {"running": "color: #D9BE88;", "done": "color: #8CC9A6;",
                   "warning": "color: #C9A96A;", "failed": "color: #E08E86;"}
        marker.setText(symbols.get(state, "○"))
        marker.setStyleSheet(colours.get(state, "color: #63707A;"))
        if message:
            detail.setText(message[:64])
        if state == "running":
            self.status.setText(self.TASKS[index] + "…")
        if state in {"done", "warning", "failed"}:
            self.progress.setValue(max(self.progress.value(), index + 1))

    def _log(self, message: str) -> None:
        self.log.append(message)

    def _done(self, ok: bool, errors: list) -> None:
        if ok:
            self.status.setText("Every requested change was applied. Continue to your desktop.")
            self.window.set_continue_enabled(True)
        else:
            self.status.setText("Setup could not finish. Details are below; nothing was marked complete.")
            self.status.setStyleSheet("color: #E08E86;")
            for message in errors:
                self.log.append("• " + str(message))
            if not self.log.isVisible():
                self._toggle_log()
            self.window.set_continue_enabled(False)
            self.retry_button.setVisible(True)
        self.window.install_finished(ok, errors)

    def collect(self) -> bool:
        return bool(self.state.get("completed"))

    def preview(self) -> QWidget | None:
        frame, layout = card(10)
        layout.addWidget(label("WHAT IS BEING WRITTEN", "section"))
        for line in ("~/.config/plasma-localerc    language and formats",
                     "~/.config/kxkbrc    keyboard layout",
                     "~/.config/kdeglobals    colour scheme and accent",
                     "~/.config/plasma-org.kde.plasma.desktop-appletsrc    dock",
                     "/etc/hostname    device name (administrator)",
                     "/etc/shadow    password hash (administrator)",
                     "/var/lib/aurelia/oobe-complete    first-boot record"):
            layout.addWidget(label(line, "hint", True))
        return frame


class FinishPage(Page):
    title = "You're all set"
    next_label = "Enter AureliaOS"

    def build(self) -> QWidget:
        block = QWidget()
        layout = QVBoxLayout(block)
        layout.setContentsMargins(0, 4, 0, 0)
        layout.setSpacing(16)
        layout.addWidget(LogoMark(72))
        layout.addWidget(heading("READY", "You're all set.",
                                 "Your computer. Your experience. Your Aurelia."))
        summary, summary_layout = card(10)
        top = QHBoxLayout()
        self.avatar = AvatarView(64)
        top.addWidget(self.avatar)
        who = QVBoxLayout()
        who.setSpacing(2)
        self.name_label = label("", "value")
        self.name_label.setStyleSheet("font-size: 18px; color: #F5F0E7;")
        who.addWidget(self.name_label)
        self.login_label = label("", "hint")
        who.addWidget(self.login_label)
        top.addLayout(who, 1)
        summary_layout.addLayout(top)
        summary_layout.addWidget(hline())
        self.device_label = label("", "body")
        summary_layout.addWidget(self.device_label)
        self.look_label = label("", "hint", True)
        summary_layout.addWidget(self.look_label)
        layout.addWidget(summary)
        self.warning = label("", "warning", True)
        self.warning.setStyleSheet("color: #C9A96A;")
        self.warning.setVisible(False)
        layout.addWidget(self.warning)
        self.tour_check = QCheckBox("Show me around AureliaOS")
        self.tour_check.setChecked(bool(self.state.get("tour", True)))
        layout.addWidget(self.tour_check)
        self.signin_note = label("", "hint", True)
        layout.addWidget(self.signin_note)
        return block

    def enter(self) -> None:
        self.window.set_continue_enabled(True)
        self.avatar.set_picture(self.state.get("picture", ""))
        self.avatar.set_initials(self.state.get("full_name", "Aurelia"))
        self.name_label.setText(self.state.get("full_name") or "Aurelia user")
        self.login_label.setText(self.state.get("login_name") or st.current_user())
        self.device_label.setText(f"Device   {self.state.get('device_name', 'Aurelia-Laptop')}")
        theme = self.state.get("theme", "dark").capitalize()
        identifier = self.state.get("wallpaper", "AureliaSolstice")
        wallpaper = next((name for key, name, _desc, _family in st.WALLPAPERS if key == identifier),
                         Path(identifier).stem if "/" in identifier else identifier)
        self.look_label.setText(f"Appearance   {theme}   ·   {wallpaper}   ·   "
                                f"{self.state.get('taskbar', 'center')} dock")
        if self.state.get("login_name") != st.current_user():
            self.signin_note.setText(f"Your login name changes to {self.state.get('login_name')} when the "
                                     "computer restarts. Until then this session keeps its current name.")
        else:
            self.signin_note.setText("The first-boot automatic sign-in has been removed. Next time, AureliaOS "
                                     "asks for your password.")
        errors = self.window.install_errors
        if errors:
            self.warning.setText(f"{len(errors)} step(s) reported a problem. Open the installation details or "
                                 "Settings to review them.")
            self.warning.setVisible(True)
        else:
            self.warning.setVisible(False)
        self.state["tour"] = self.tour_check.isChecked()

    def collect(self) -> bool:
        self.state["tour"] = self.tour_check.isChecked()
        return True


class InstallWorker(QThread):
    task = pyqtSignal(int, str, str)
    log = pyqtSignal(str)
    done = pyqtSignal(bool, list)

    def __init__(self, state: dict, parent: QWidget | None = None) -> None:
        super().__init__(parent)
        self.state = state
        self.cancelled = False

    def _mark(self, index: int, status: str, message: str = "") -> None:
        self.task.emit(index, status, message)

    def run(self) -> None:
        errors: list[str] = []
        state = self.state
        hardware = sysint.hardware_info()
        self._mark(0, "running")
        self.log.emit(f"Processor: {hardware['cpu']}")
        self.log.emit(f"Memory: {hardware['ram']} · Graphics: {hardware['gpu']}")
        self.log.emit(f"Firmware: {hardware['firmware']} · Disk encryption: "
                      f"{'yes' if hardware['encrypted'] else 'no'}")
        self._mark(0, "done", "hardware detected")

        self._mark(1, "running")
        operations, config_errors = sysint.apply_user_choices(state, self.log.emit)
        for operation in operations:
            self.log.emit(operation)
        errors.extend(config_errors)
        self._mark(1, "warning" if config_errors else "done",
                   f"{len(config_errors)} issue(s)" if config_errors else "applied")

        self._mark(2, "running")
        password = state.pop("_password", "")
        recovery_password = state.pop("_recovery_password", "")
        ok, privileged, privileged_errors = sysint.apply_privileged(state, password, password,
                                                                   recovery_password)
        for operation in privileged:
            self.log.emit(operation)
        errors.extend(privileged_errors)
        self._mark(2, "done" if ok else "failed", "account secured" if ok else "needs attention")
        if not ok:
            self.done.emit(False, [str(error) for error in errors])
            return

        self._mark(3, "running")
        imported = 0
        import_errors: list[str] = []
        if state.get("import_mode") == "windows" and state.get("import_sources"):
            target = sysint.home() / "Import" / "Windows"
            imported, import_errors = sysint.copy_imports(
                state["import_sources"], target,
                lambda message: self.log.emit(message), lambda: self.cancelled)
            self.log.emit(f"Copied {sysint.human_size(imported)} into {target}.")
            if state.get("import_bookmarks") and state.get("import_bookmark_files"):
                count, bookmark_errors = sysint.import_browser_bookmarks(
                    state["import_bookmark_files"], self.log.emit)
                self.log.emit(f"Imported {count} bookmarks into Apex.")
                import_errors.extend(bookmark_errors)
        errors.extend(import_errors)
        self._mark(3, "warning" if import_errors else "done",
                   f"{sysint.human_size(imported)} copied" if imported else "nothing to copy")

        self._mark(4, "running")
        selected = [item for item in OPTIONAL_APPS if item[0] in state.get("optional_apps", [])]
        app_errors = sysint.install_apps(selected, self.log.emit) if selected else []
        errors.extend(app_errors)
        self._mark(4, "warning" if app_errors else "done",
                   f"{len(selected)} selected" if selected else "none selected")

        self._mark(5, "running")
        if state.get("windows_compat") == "enable":
            windows_errors = sysint.install_windows_support(state, self.log.emit)
            errors.extend(windows_errors)
            self._mark(5, "warning" if windows_errors else "done",
                       "needs attention" if windows_errors else "Wine installed")
        else:
            self.log.emit("Windows application support deferred; nothing was downloaded.")
            self._mark(5, "done", "set up later")

        self._mark(6, "running")
        self.log.emit("Desktop session preferences prepared.")
        self._mark(6, "done", "desktop prepared")

        self._mark(7, "running")
        marker_ok, marker_detail = sysint.write_completion_marker(state)
        if not marker_ok:
            errors.append(f"Completion record: {marker_detail}")
            self._mark(7, "failed")
            self.done.emit(False, [str(error) for error in errors])
            return
        state["completed"] = True
        state["completed_at"] = time.time()
        self._mark(7, "done", "recorded")
        self.done.emit(True, [str(error) for error in errors])


# Imported late to keep the module import order readable.
from .pages import WallpaperTile as WallpaperTileCls  # noqa: E402
from .state import OPTIONAL_APPS  # noqa: E402
