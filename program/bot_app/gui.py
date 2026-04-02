from __future__ import annotations

import base64
import json
import shutil
from pathlib import Path
from typing import List, Optional

from cryptography.fernet import Fernet, InvalidToken
from PyQt5.QtCore import QSize, Qt
from PyQt5.QtGui import QCloseEvent, QColor, QPalette
from PyQt5.QtWidgets import (
    QApplication,
    QCheckBox,
    QComboBox,
    QDialog,
    QFormLayout,
    QFileDialog,
    QGroupBox,
    QHBoxLayout,
    QLabel,
    QLineEdit,
    QListWidget,
    QListWidgetItem,
    QMainWindow,
    QMessageBox,
    QPushButton,
    QSlider,
    QStyle,
    QTextEdit,
    QTreeWidget,
    QTreeWidgetItem,
    QVBoxLayout,
    QWidget,
)

from discord_bot import BotController, GuildOption, TextChannelOption, VoiceChannelOption


def _theme_tokens() -> dict[str, str]:
    return {
        "bg0": "#090d16",
        "bg1": "#0f1626",
        "bg2": "#141e31",
        "bg3": "#1a2539",
        "border0": "#263550",
        "border1": "#35517d",
        "text0": "#e8f0ff",
        "text1": "#b4c4df",
        "muted": "#7f92af",
        "accent": "#69a6ff",
        "accent_hover": "#89bbff",
        "accent_dim": "#274778",
        "ok": "#36d086",
        "danger": "#ef4f6b",
        "radius_sm": "8px",
        "radius_md": "12px",
        "radius_lg": "16px",
        "font_body": "13px",
        "font_title": "15px",
    }


def _build_app_stylesheet() -> str:
    t = _theme_tokens()
    return """
    QWidget {{
        background: {bg0};
        color: {text0};
        font-size: {font_body};
    }}
    QWidget#dialogSurface, QWidget#appShell {{
        background: {bg1};
    }}
    QLabel#statusBanner {{
        background: {bg2};
        border: 1px solid {border0};
        border-radius: {radius_sm};
        color: {text1};
        padding: 6px 10px;
    }}
    QLabel#pillLabel {{
        background: {bg2};
        border: 1px solid {border0};
        border-radius: {radius_sm};
        color: {text0};
        padding: 6px 8px;
    }}
    QLabel#mutedText {{
        color: {muted};
    }}
    QGroupBox {{
        border: 1px solid {border0};
        border-radius: {radius_lg};
        margin-top: 12px;
        padding-top: 14px;
        background: {bg1};
        font-weight: 600;
        font-size: {font_title};
    }}
    QGroupBox::title {{
        subcontrol-origin: margin;
        left: 12px;
        padding: 0 8px;
        color: {text1};
    }}
    QLabel {{
        background: transparent;
    }}
    QLineEdit, QComboBox {{
        border: 1px solid {border0};
        border-radius: {radius_sm};
        padding: 8px 11px;
        background: {bg0};
        color: {text0};
        selection-background-color: {accent_dim};
    }}
    QComboBox::drop-down {{
        border: 0;
        width: 22px;
    }}
    QLineEdit:focus, QComboBox:focus {{
        border: 1px solid {accent};
    }}
    QListWidget, QTextEdit, QTreeWidget {{
        border: 1px solid {border0};
        border-radius: {radius_md};
        background: {bg0};
        color: {text0};
        padding: 6px;
    }}
    QListWidget::item, QTreeWidget::item {{
        border-radius: 6px;
        padding: 4px;
    }}
    QListWidget::item:selected, QTreeWidget::item:selected {{
        background: {accent_dim};
    }}
    QPushButton {{
        border: 1px solid {border0};
        border-radius: {radius_sm};
        background: {bg3};
        color: {text0};
        padding: 8px 12px;
        font-weight: 600;
    }}
    QPushButton:hover {{
        background: #22324d;
        border-color: {border1};
    }}
    QPushButton:pressed {{
        background: #1a2740;
    }}
    QPushButton[variant="primary"] {{
        background: {accent};
        color: #061326;
        border: 1px solid {accent};
    }}
    QPushButton[variant="primary"]:hover {{
        background: {accent_hover};
        border: 1px solid {accent_hover};
    }}
    QPushButton[variant="danger"] {{
        background: rgba(239,79,107,0.16);
        border: 1px solid rgba(239,79,107,0.6);
        color: #ffcad3;
    }}
    QPushButton[variant="subtle"] {{
        background: transparent;
        border: 1px solid {border0};
        color: {text1};
    }}
    QPushButton:disabled {{
        color: {muted};
        border-color: #1f2d47;
        background: #111a2b;
    }}
    QCheckBox {{
        spacing: 8px;
        color: {text1};
    }}
    QCheckBox::indicator {{
        width: 15px;
        height: 15px;
        border-radius: 4px;
        border: 1px solid {border1};
        background: {bg0};
    }}
    QCheckBox::indicator:checked {{
        background: {accent};
    }}
    QSlider::groove:horizontal {{
        border: 0;
        height: 7px;
        background: #20304a;
        border-radius: 4px;
    }}
    QSlider::sub-page:horizontal {{
        background: {accent};
        border-radius: 4px;
    }}
    QSlider::handle:horizontal {{
        background: #dce8ff;
        border: 1px solid {accent};
        width: 16px;
        margin: -5px 0;
        border-radius: 8px;
    }}
    QScrollBar:vertical {{
        background: {bg1};
        width: 10px;
        margin: 4px 0;
    }}
    QScrollBar::handle:vertical {{
        background: #314a71;
        min-height: 24px;
        border-radius: 5px;
    }}
    QScrollBar::add-line:vertical, QScrollBar::sub-line:vertical {{
        height: 0;
    }}
    """.format(**t)


def _app_data_dir() -> Path:
    return Path(__file__).resolve().parent


def _project_root_dir() -> Path:
    return _app_data_dir().parent


def _config_dir() -> Path:
    path = _project_root_dir() / "config"
    path.mkdir(parents=True, exist_ok=True)
    return path


def _sfx_dir() -> Path:
    new_path = _config_dir() / "sfx"
    new_path.mkdir(parents=True, exist_ok=True)
    return new_path


def _project_relative_path(path: Path) -> str:
    project_root = _project_root_dir().resolve()
    try:
        return path.resolve().relative_to(project_root).as_posix()
    except ValueError:
        return str(path.resolve())


def _resolve_sfx_path(path_text: str) -> str:
    raw = Path(path_text).expanduser()
    if raw.is_absolute():
        return str(raw)
    return str((_project_root_dir() / raw).resolve())


def _settings_file() -> Path:
    new_path = _config_dir() / "ui_settings.json"
    _migrate_legacy_config(_app_data_dir() / "ui_settings.json", new_path)
    return new_path


def _sfx_file() -> Path:
    new_path = _config_dir() / "sfx.json"
    _migrate_legacy_config(_sfx_dir() / "sfx.json", new_path)
    return new_path


def _token_file() -> Path:
    new_path = _config_dir() / "bot_tokens.json"
    _migrate_legacy_config(_app_data_dir() / "bot_tokens.json", new_path)
    return new_path


def _config_key_file() -> Path:
    return _config_dir() / ".config.key"


def _get_or_create_config_key() -> bytes:
    key_file = _config_key_file()
    if key_file.exists():
        value = key_file.read_text(encoding="utf-8").strip()
        if value:
            return value.encode("utf-8")
    key = Fernet.generate_key()
    key_file.write_text(key.decode("utf-8"), encoding="utf-8")
    return key


def _encrypt_payload(payload: str) -> str:
    fernet = Fernet(_get_or_create_config_key())
    encrypted = fernet.encrypt(payload.encode("utf-8"))
    return "enc:v1:" + base64.urlsafe_b64encode(encrypted).decode("ascii")


def _decrypt_payload(raw: str) -> str:
    if not raw.startswith("enc:v1:"):
        return raw
    encoded = raw[len("enc:v1:") :].strip()
    token = base64.urlsafe_b64decode(encoded.encode("ascii"))
    fernet = Fernet(_get_or_create_config_key())
    return fernet.decrypt(token).decode("utf-8")


def _migrate_legacy_config(old_path: Path, new_path: Path) -> None:
    if new_path.exists() or not old_path.exists():
        return
    new_path.parent.mkdir(parents=True, exist_ok=True)
    try:
        old_path.replace(new_path)
    except Exception:  # noqa: BLE001
        try:
            shutil.copy2(old_path, new_path)
        except Exception:  # noqa: BLE001
            return


def _read_json(path: Path, default: object) -> object:
    if not path.exists():
        return default
    try:
        raw_text = path.read_text(encoding="utf-8")
        try:
            payload_text = _decrypt_payload(raw_text)
        except (InvalidToken, ValueError):
            return default
        return json.loads(payload_text)
    except Exception:  # noqa: BLE001
        return default


def _write_json(path: Path, payload: object) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    raw_json = json.dumps(payload, ensure_ascii=True, indent=2)
    path.write_text(_encrypt_payload(raw_json), encoding="utf-8")


def _copy_sfx_source_to_library(source_path_text: str) -> str:
    source = Path(source_path_text).expanduser()
    if not source.exists() or not source.is_file():
        raise ValueError(f"SFX file not found: {source}")

    library_dir = _sfx_dir()
    source_resolved = source.resolve()
    library_resolved = library_dir.resolve()
    if source_resolved.parent == library_resolved:
        return _project_relative_path(source_resolved)

    destination = library_dir / source.name
    if destination.exists():
        stem = source.stem
        suffix = source.suffix
        counter = 2
        while True:
            candidate = library_dir / f"{stem}_{counter}{suffix}"
            if not candidate.exists():
                destination = candidate
                break
            counter += 1

    shutil.copy2(source_resolved, destination)
    return _project_relative_path(destination.resolve())


class ConnectionDialog(QDialog):
    def __init__(self, parent: QWidget, controller: BotController) -> None:
        super().__init__(parent)
        self.controller = controller
        self.setWindowTitle("Connection")
        self.setModal(False)
        self.resize(640, 380)
        self.setObjectName("dialogSurface")

        self.guild_input = QLineEdit()
        self.guild_input.setReadOnly(True)
        self.select_guild_button = QPushButton("Select Server")
        self.token_input = QLineEdit()
        self.token_input.setEchoMode(QLineEdit.Password)
        self.token_name_combo = QComboBox()
        self.manage_tokens_button = QPushButton("Manage Tokens")
        self.prefix_input = QLineEdit()
        self.prefix_input.setPlaceholderText("e.g. ! or !crow")
        self.commands_enabled_checkbox = QCheckBox("Enable bot text commands")
        self.command_channel_display = QLineEdit()
        self.command_channel_display.setReadOnly(True)
        self.select_command_channel_button = QPushButton("Select Command Channel")
        self.connect_button = QPushButton("Connect Bot")
        self.connect_button.setProperty("variant", "primary")
        self.disconnect_button = QPushButton("Disconnect Bot")
        self.disconnect_button.setProperty("variant", "danger")
        self.join_button = QPushButton("Join Voice")
        self.join_button.setProperty("variant", "primary")
        self.leave_button = QPushButton("Leave Voice")
        self.leave_button.setProperty("variant", "subtle")
        self.save_button = QPushButton("Save Connection")
        self.save_button.setProperty("variant", "primary")
        self.status_label = QLabel("Saved connection settings are loaded.")
        self.status_label.setObjectName("mutedText")

        layout = QVBoxLayout(self)
        layout.setContentsMargins(16, 16, 16, 16)
        layout.setSpacing(10)
        form = QFormLayout()
        form.setSpacing(10)
        token_row = QHBoxLayout()
        token_row.addWidget(self.token_name_combo, stretch=1)
        token_row.addWidget(self.manage_tokens_button)
        form.addRow("Saved Tokens:", token_row)
        form.addRow("Bot Token:", self.token_input)
        guild_row = QHBoxLayout()
        guild_row.addWidget(self.guild_input, stretch=1)
        guild_row.addWidget(self.select_guild_button)
        form.addRow("Server:", guild_row)
        form.addRow("Command Prefix:", self.prefix_input)
        form.addRow("", self.commands_enabled_checkbox)
        command_channel_row = QHBoxLayout()
        command_channel_row.addWidget(self.command_channel_display, stretch=1)
        command_channel_row.addWidget(self.select_command_channel_button)
        form.addRow("Command Channel:", command_channel_row)
        layout.addLayout(form)

        actions = QHBoxLayout()
        actions.addWidget(self.connect_button)
        actions.addWidget(self.disconnect_button)
        actions.addWidget(self.join_button)
        actions.addWidget(self.leave_button)
        layout.addLayout(actions)
        layout.addWidget(self.save_button)
        layout.addWidget(self.status_label)

        self.connect_button.clicked.connect(self._connect_bot_clicked)
        self.disconnect_button.clicked.connect(self.controller.stop_bot)
        self.join_button.clicked.connect(self._join_voice)
        self.leave_button.clicked.connect(self.controller.leave_voice)
        self.save_button.clicked.connect(self.save_settings)
        self.manage_tokens_button.clicked.connect(self._open_token_manager)
        self.token_name_combo.currentIndexChanged.connect(self._token_selected)
        self.select_guild_button.clicked.connect(self._pick_guild)
        self.select_command_channel_button.clicked.connect(self._pick_command_channel)
        self.commands_enabled_checkbox.toggled.connect(self._sync_command_channel_controls)
        self._load_tokens()
        self._load_settings()

    def _load_settings(self) -> None:
        data = _read_json(_settings_file(), {})
        if not isinstance(data, dict):
            return
        saved_token_name = str(data.get("selected_token_name", "")).strip()
        if saved_token_name:
            index = self.token_name_combo.findText(saved_token_name)
            if index >= 0:
                self.token_name_combo.setCurrentIndex(index)
        self.guild_input.setText(str(data.get("guild_id", "")).strip())
        if not self.token_input.text().strip():
            self.token_input.setText(str(data.get("bot_token", "")).strip())
        self.prefix_input.setText(str(data.get("command_prefix", "!crow")).strip() or "!crow")
        command_channel_id = str(data.get("command_channel_id", "")).strip()
        self.command_channel_display.setText(command_channel_id)
        self.commands_enabled_checkbox.setChecked(bool(data.get("bot_commands_enabled", False)))
        self._sync_command_channel_controls(self.commands_enabled_checkbox.isChecked())
        self._apply_settings_to_controller()

    def _apply_settings_to_controller(self) -> None:
        self.controller.update_connection_settings(
            token=self.token_input.text().strip(),
            command_prefix=self.prefix_input.text().strip() or "!",
            commands_enabled=self.commands_enabled_checkbox.isChecked(),
            command_channel_id=self._command_channel_id(),
        )

    def save_settings(self) -> bool:
        if self.commands_enabled_checkbox.isChecked() and not self.command_channel_display.text().strip():
            QMessageBox.warning(
                self,
                "Missing Command Channel",
                "Select one text channel before enabling bot text commands.",
            )
            return False
        payload = {
            "selected_token_name": self.token_name_combo.currentText().strip(),
            "bot_token": self.token_input.text().strip(),
            "guild_id": self.guild_input.text().strip(),
            "command_prefix": self.prefix_input.text().strip() or "!",
            "bot_commands_enabled": self.commands_enabled_checkbox.isChecked(),
            "command_channel_id": self.command_channel_display.text().strip(),
        }
        _write_json(_settings_file(), payload)
        self._apply_settings_to_controller()
        self.status_label.setText("Connection saved.")
        return True

    def _command_channel_id(self) -> Optional[int]:
        value = self.command_channel_display.text().strip()
        if not value:
            return None
        return int(value)

    def _sync_command_channel_controls(self, enabled: bool) -> None:
        self.command_channel_display.setEnabled(enabled)
        self.select_command_channel_button.setEnabled(enabled)

    def _token_entries(self) -> List[dict]:
        raw = _read_json(_token_file(), [])
        entries: List[dict] = []
        if not isinstance(raw, list):
            return entries
        for row in raw:
            if not isinstance(row, dict):
                continue
            name = str(row.get("name", "")).strip()
            token = str(row.get("token", "")).strip()
            if name and token:
                entries.append({"name": name, "token": token})
        entries.sort(key=lambda row: row["name"].lower())
        return entries

    def _load_tokens(self) -> None:
        current_name = self.token_name_combo.currentText().strip()
        self.token_name_combo.blockSignals(True)
        self.token_name_combo.clear()
        entries = self._token_entries()
        for row in entries:
            self.token_name_combo.addItem(row["name"], row["token"])
        self.token_name_combo.blockSignals(False)
        if current_name:
            index = self.token_name_combo.findText(current_name)
            if index >= 0:
                self.token_name_combo.setCurrentIndex(index)
        if self.token_name_combo.count() > 0 and not self.token_input.text().strip():
            self._token_selected(self.token_name_combo.currentIndex())

    def _open_token_manager(self) -> None:
        dialog = TokenManagerDialog(self)
        if dialog.exec_() == QDialog.Accepted:
            self._load_tokens()

    def _token_selected(self, index: int) -> None:
        if index < 0:
            return
        token = str(self.token_name_combo.itemData(index) or "").strip()
        if token:
            self.token_input.setText(token)

    def _guild_id(self) -> Optional[int]:
        text = self.guild_input.text().strip()
        if not text:
            return None
        return int(text)

    def _pick_guild(self) -> None:
        try:
            guilds = self.controller.list_guilds()
            picker = GuildPickerDialog(self, guilds)
            if picker.exec_() != QDialog.Accepted:
                return
            selected_guild_id = picker.selected_guild_id()
            if selected_guild_id is None:
                QMessageBox.information(self, "Select Server", "Select a server first.")
                return
            self.guild_input.setText(str(selected_guild_id))
        except ValueError as exc:
            QMessageBox.warning(self, "Select Server", str(exc))
        except Exception as exc:  # noqa: BLE001
            QMessageBox.warning(self, "Select Server", str(exc))

    def _pick_command_channel(self) -> None:
        try:
            guild_id = self._guild_id()
            if guild_id is None:
                raise ValueError("Guild ID is required.")
            channels = self.controller.list_text_channels(guild_id)
            picker = TextChannelPickerDialog(self, channels)
            if picker.exec_() != QDialog.Accepted:
                return
            selected_channel_id = picker.selected_channel_id()
            if selected_channel_id is None:
                QMessageBox.information(self, "Select Channel", "Select a text channel first.")
                return
            self.command_channel_display.setText(str(selected_channel_id))
        except ValueError as exc:
            QMessageBox.warning(self, "Command Channel", str(exc))
        except Exception as exc:  # noqa: BLE001
            QMessageBox.warning(self, "Command Channel", str(exc))

    def _join_voice(self) -> None:
        try:
            guild_id = self._guild_id()
            if guild_id is None:
                raise ValueError("Guild ID is required.")
            channels = self.controller.list_voice_channels(guild_id)
            picker = VoiceChannelPickerDialog(self, channels)
            if picker.exec_() != QDialog.Accepted:
                return
            selected_channel_id = picker.selected_channel_id()
            if selected_channel_id is None:
                QMessageBox.information(self, "Select Channel", "Select a voice channel first.")
                return
            self.controller.join_voice(str(guild_id), str(selected_channel_id))
            self.save_settings()
        except ValueError as exc:
            QMessageBox.warning(self, "Join failed", str(exc))
        except Exception as exc:  # noqa: BLE001
            QMessageBox.warning(self, "Join failed", str(exc))

    def _connect_bot_clicked(self) -> None:
        if self.save_settings():
            self.controller.start_bot()


class VoiceChannelPickerDialog(QDialog):
    def __init__(self, parent: QWidget, channels: List[VoiceChannelOption]) -> None:
        super().__init__(parent)
        self.setWindowTitle("Select Voice Channel")
        self.resize(420, 460)
        self.setObjectName("dialogSurface")
        self.tree = QTreeWidget()
        self.tree.setHeaderHidden(True)
        self.tree.setRootIsDecorated(True)
        self.tree.setUniformRowHeights(True)
        self.ok_button = QPushButton("Join Selected")
        self.ok_button.setProperty("variant", "primary")
        self.cancel_button = QPushButton("Cancel")
        self.cancel_button.setProperty("variant", "subtle")

        layout = QVBoxLayout(self)
        layout.setContentsMargins(14, 14, 14, 14)
        layout.setSpacing(10)
        layout.addWidget(self.tree, stretch=1)
        actions = QHBoxLayout()
        actions.addStretch(1)
        actions.addWidget(self.ok_button)
        actions.addWidget(self.cancel_button)
        layout.addLayout(actions)

        self.ok_button.clicked.connect(self.accept)
        self.cancel_button.clicked.connect(self.reject)
        self.tree.itemDoubleClicked.connect(self._double_click_accept)
        self._populate(channels)

    def _populate(self, channels: List[VoiceChannelOption]) -> None:
        by_category: dict[str, list[VoiceChannelOption]] = {}
        for row in channels:
            by_category.setdefault(row.category_name, []).append(row)

        for category_name in sorted(by_category.keys(), key=str.lower):
            category_item = QTreeWidgetItem([category_name])
            category_item.setData(0, Qt.UserRole, None)
            category_item.setFlags(Qt.ItemIsEnabled)
            self.tree.addTopLevelItem(category_item)
            for channel in sorted(by_category[category_name], key=lambda r: r.channel_name.lower()):
                voice_item = QTreeWidgetItem([f"# {channel.channel_name}"])
                voice_item.setData(0, Qt.UserRole, channel.channel_id)
                category_item.addChild(voice_item)
            category_item.setExpanded(True)

    def selected_channel_id(self) -> Optional[int]:
        item = self.tree.currentItem()
        if item is None:
            return None
        value = item.data(0, Qt.UserRole)
        return int(value) if isinstance(value, int) else None

    def _double_click_accept(self, item: QTreeWidgetItem, _: int) -> None:
        value = item.data(0, Qt.UserRole)
        if isinstance(value, int):
            self.accept()


class TextChannelPickerDialog(QDialog):
    def __init__(self, parent: QWidget, channels: List[TextChannelOption]) -> None:
        super().__init__(parent)
        self.setWindowTitle("Select Text Command Channel")
        self.resize(420, 460)
        self.setObjectName("dialogSurface")
        self.tree = QTreeWidget()
        self.tree.setHeaderHidden(True)
        self.tree.setRootIsDecorated(True)
        self.tree.setUniformRowHeights(True)
        self.ok_button = QPushButton("Use Selected")
        self.ok_button.setProperty("variant", "primary")
        self.cancel_button = QPushButton("Cancel")
        self.cancel_button.setProperty("variant", "subtle")

        layout = QVBoxLayout(self)
        layout.setContentsMargins(14, 14, 14, 14)
        layout.setSpacing(10)
        layout.addWidget(self.tree, stretch=1)
        actions = QHBoxLayout()
        actions.addStretch(1)
        actions.addWidget(self.ok_button)
        actions.addWidget(self.cancel_button)
        layout.addLayout(actions)

        self.ok_button.clicked.connect(self.accept)
        self.cancel_button.clicked.connect(self.reject)
        self.tree.itemDoubleClicked.connect(self._double_click_accept)
        self._populate(channels)

    def _populate(self, channels: List[TextChannelOption]) -> None:
        by_category: dict[str, list[TextChannelOption]] = {}
        for row in channels:
            by_category.setdefault(row.category_name, []).append(row)

        for category_name in sorted(by_category.keys(), key=str.lower):
            category_item = QTreeWidgetItem([category_name])
            category_item.setData(0, Qt.UserRole, None)
            category_item.setFlags(Qt.ItemIsEnabled)
            self.tree.addTopLevelItem(category_item)
            for channel in sorted(by_category[category_name], key=lambda r: r.channel_name.lower()):
                text_item = QTreeWidgetItem([f"# {channel.channel_name}"])
                text_item.setData(0, Qt.UserRole, channel.channel_id)
                category_item.addChild(text_item)
            category_item.setExpanded(True)

    def selected_channel_id(self) -> Optional[int]:
        item = self.tree.currentItem()
        if item is None:
            return None
        value = item.data(0, Qt.UserRole)
        return int(value) if isinstance(value, int) else None

    def _double_click_accept(self, item: QTreeWidgetItem, _: int) -> None:
        value = item.data(0, Qt.UserRole)
        if isinstance(value, int):
            self.accept()


class GuildPickerDialog(QDialog):
    def __init__(self, parent: QWidget, guilds: List[GuildOption]) -> None:
        super().__init__(parent)
        self.setWindowTitle("Select Server")
        self.resize(420, 460)
        self.setObjectName("dialogSurface")
        self.tree = QTreeWidget()
        self.tree.setHeaderHidden(True)
        self.tree.setRootIsDecorated(False)
        self.tree.setUniformRowHeights(True)
        self.ok_button = QPushButton("Use Selected")
        self.ok_button.setProperty("variant", "primary")
        self.cancel_button = QPushButton("Cancel")
        self.cancel_button.setProperty("variant", "subtle")

        layout = QVBoxLayout(self)
        layout.setContentsMargins(14, 14, 14, 14)
        layout.setSpacing(10)
        layout.addWidget(self.tree, stretch=1)
        actions = QHBoxLayout()
        actions.addStretch(1)
        actions.addWidget(self.ok_button)
        actions.addWidget(self.cancel_button)
        layout.addLayout(actions)

        self.ok_button.clicked.connect(self.accept)
        self.cancel_button.clicked.connect(self.reject)
        self.tree.itemDoubleClicked.connect(self._double_click_accept)
        self._populate(guilds)

    def _populate(self, guilds: List[GuildOption]) -> None:
        for guild in sorted(guilds, key=lambda row: row.guild_name.lower()):
            item = QTreeWidgetItem([guild.guild_name])
            item.setData(0, Qt.UserRole, guild.guild_id)
            self.tree.addTopLevelItem(item)

    def selected_guild_id(self) -> Optional[int]:
        item = self.tree.currentItem()
        if item is None:
            return None
        value = item.data(0, Qt.UserRole)
        return int(value) if isinstance(value, int) else None

    def _double_click_accept(self, item: QTreeWidgetItem, _: int) -> None:
        value = item.data(0, Qt.UserRole)
        if isinstance(value, int):
            self.accept()


class AddTokenDialog(QDialog):
    def __init__(self, parent: QWidget) -> None:
        super().__init__(parent)
        self.setWindowTitle("Add Bot Token")
        self.resize(520, 180)
        self.setObjectName("dialogSurface")
        self.name_input = QLineEdit()
        self.token_input = QLineEdit()
        self.token_input.setEchoMode(QLineEdit.Password)
        self.ok_button = QPushButton("Add")
        self.ok_button.setProperty("variant", "primary")
        self.cancel_button = QPushButton("Cancel")
        self.cancel_button.setProperty("variant", "subtle")

        layout = QVBoxLayout(self)
        layout.setContentsMargins(14, 14, 14, 14)
        layout.setSpacing(10)
        form = QFormLayout()
        form.addRow("Name:", self.name_input)
        form.addRow("Token:", self.token_input)
        layout.addLayout(form)
        actions = QHBoxLayout()
        actions.addStretch(1)
        actions.addWidget(self.ok_button)
        actions.addWidget(self.cancel_button)
        layout.addLayout(actions)

        self.ok_button.clicked.connect(self.accept)
        self.cancel_button.clicked.connect(self.reject)


class TokenManagerDialog(QDialog):
    def __init__(self, parent: QWidget) -> None:
        super().__init__(parent)
        self.setWindowTitle("Token Manager")
        self.resize(560, 420)
        self.setObjectName("dialogSurface")
        self.list_widget = QListWidget()
        self.add_button = QPushButton("Add")
        self.add_button.setProperty("variant", "primary")
        self.edit_button = QPushButton("Edit")
        self.remove_button = QPushButton("Remove")
        self.remove_button.setProperty("variant", "danger")
        self.sort_button = QPushButton("Sort A-Z")
        self.sort_button.setProperty("variant", "subtle")
        self.save_button = QPushButton("Save")
        self.save_button.setProperty("variant", "primary")
        self.reload_button = QPushButton("Reload")
        self.reload_button.setProperty("variant", "subtle")
        self.close_button = QPushButton("Done")
        self.close_button.setProperty("variant", "subtle")
        self.status_label = QLabel()
        self.status_label.setObjectName("mutedText")

        layout = QVBoxLayout(self)
        layout.setContentsMargins(14, 14, 14, 14)
        layout.setSpacing(10)
        layout.addWidget(self.list_widget, stretch=1)
        actions = QHBoxLayout()
        actions.addWidget(self.add_button)
        actions.addWidget(self.edit_button)
        actions.addWidget(self.remove_button)
        actions.addWidget(self.sort_button)
        actions.addWidget(self.save_button)
        actions.addWidget(self.reload_button)
        actions.addStretch(1)
        actions.addWidget(self.close_button)
        layout.addLayout(actions)
        layout.addWidget(self.status_label)

        self.add_button.clicked.connect(self._add_item)
        self.edit_button.clicked.connect(self._edit_item)
        self.remove_button.clicked.connect(self._remove_item)
        self.sort_button.clicked.connect(self._sort_items)
        self.save_button.clicked.connect(self.save_tokens)
        self.reload_button.clicked.connect(self.load_tokens)
        self.close_button.clicked.connect(self.accept)
        self.load_tokens()

    def _entries(self) -> List[dict]:
        entries: List[dict] = []
        for idx in range(self.list_widget.count()):
            item = self.list_widget.item(idx)
            if item is None:
                continue
            entries.append({"name": item.text().strip(), "token": str(item.data(Qt.UserRole)).strip()})
        return entries

    def _render_entries(self, entries: List[dict]) -> None:
        self.list_widget.clear()
        for row in entries:
            item = QListWidgetItem(str(row.get("name", "")).strip())
            token = str(row.get("token", "")).strip()
            item.setData(Qt.UserRole, token)
            item.setToolTip(f"Token length: {len(token)}")
            self.list_widget.addItem(item)

    def _sort_items(self) -> None:
        entries = self._entries()
        entries.sort(key=lambda row: row["name"].lower())
        self._render_entries(entries)
        self.status_label.setText("Sorted tokens.")

    def _add_item(self) -> None:
        dialog = AddTokenDialog(self)
        if dialog.exec_() != QDialog.Accepted:
            return
        name = dialog.name_input.text().strip()
        token = dialog.token_input.text().strip()
        if not name or not token:
            QMessageBox.warning(self, "Missing data", "Name and token are required.")
            return
        item = QListWidgetItem(name)
        item.setData(Qt.UserRole, token)
        item.setToolTip(f"Token length: {len(token)}")
        self.list_widget.addItem(item)

    def _edit_item(self) -> None:
        item = self.list_widget.currentItem()
        if item is None:
            QMessageBox.information(self, "Select Token", "Pick a token entry first.")
            return
        dialog = AddTokenDialog(self)
        dialog.setWindowTitle("Edit Bot Token")
        dialog.ok_button.setText("Save")
        dialog.name_input.setText(item.text())
        dialog.token_input.setText(str(item.data(Qt.UserRole) or ""))
        if dialog.exec_() != QDialog.Accepted:
            return
        name = dialog.name_input.text().strip()
        token = dialog.token_input.text().strip()
        if not name or not token:
            QMessageBox.warning(self, "Missing data", "Name and token are required.")
            return
        item.setText(name)
        item.setData(Qt.UserRole, token)
        item.setToolTip(f"Token length: {len(token)}")

    def _remove_item(self) -> None:
        row = self.list_widget.currentRow()
        if row >= 0:
            self.list_widget.takeItem(row)

    def load_tokens(self) -> None:
        raw = _read_json(_token_file(), [])
        entries: List[dict] = []
        if isinstance(raw, list):
            for row in raw:
                if not isinstance(row, dict):
                    continue
                name = str(row.get("name", "")).strip()
                token = str(row.get("token", "")).strip()
                if name and token:
                    entries.append({"name": name, "token": token})
        entries.sort(key=lambda row: row["name"].lower())
        self._render_entries(entries)
        self.status_label.setText(f"{len(entries)} token(s) loaded.")

    def save_tokens(self) -> None:
        entries = [row for row in self._entries() if row["name"] and row["token"]]
        entries.sort(key=lambda row: row["name"].lower())
        _write_json(_token_file(), entries)
        self._render_entries(entries)
        self.status_label.setText("Tokens saved.")


class AddSfxDialog(QDialog):
    def __init__(self, parent: QWidget) -> None:
        super().__init__(parent)
        self.setWindowTitle("Add Sound Effect")
        self.resize(500, 140)
        self.setObjectName("dialogSurface")
        self.name_input = QLineEdit()
        self.path_input = QLineEdit()
        self.browse_button = QPushButton("Browse")
        self.ok_button = QPushButton("Add")
        self.ok_button.setProperty("variant", "primary")
        self.cancel_button = QPushButton("Cancel")
        self.cancel_button.setProperty("variant", "subtle")

        layout = QVBoxLayout(self)
        layout.setContentsMargins(14, 14, 14, 14)
        layout.setSpacing(10)
        form = QFormLayout()
        form.addRow("Name:", self.name_input)
        row = QHBoxLayout()
        row.addWidget(self.path_input, stretch=1)
        row.addWidget(self.browse_button)
        form.addRow("File:", row)
        layout.addLayout(form)

        actions = QHBoxLayout()
        actions.addStretch(1)
        actions.addWidget(self.ok_button)
        actions.addWidget(self.cancel_button)
        layout.addLayout(actions)

        self.browse_button.clicked.connect(self._browse)
        self.ok_button.clicked.connect(self.accept)
        self.cancel_button.clicked.connect(self.reject)

    def _browse(self) -> None:
        path, _ = QFileDialog.getOpenFileName(
            self,
            "Select SFX file",
            "",
            "Audio Files (*.mp3 *.wav *.ogg *.m4a *.flac);;All Files (*)",
        )
        if path:
            self.path_input.setText(path)


class SfxManagerDialog(QDialog):
    def __init__(self, parent: QWidget) -> None:
        super().__init__(parent)
        self.setWindowTitle("SFX Manager")
        self.setModal(False)
        self.resize(560, 420)
        self.setObjectName("dialogSurface")
        self.list_widget = QListWidget()
        self.add_button = QPushButton("Add")
        self.add_button.setProperty("variant", "primary")
        self.remove_button = QPushButton("Remove")
        self.remove_button.setProperty("variant", "danger")
        self.sort_button = QPushButton("Sort A-Z")
        self.sort_button.setProperty("variant", "subtle")
        self.save_button = QPushButton("Save")
        self.save_button.setProperty("variant", "primary")
        self.reload_button = QPushButton("Reload")
        self.reload_button.setProperty("variant", "subtle")
        self.status_label = QLabel()
        self.status_label.setObjectName("mutedText")

        layout = QVBoxLayout(self)
        layout.setContentsMargins(14, 14, 14, 14)
        layout.setSpacing(10)
        layout.addWidget(self.list_widget, stretch=1)
        actions = QHBoxLayout()
        actions.addWidget(self.add_button)
        actions.addWidget(self.remove_button)
        actions.addWidget(self.sort_button)
        actions.addWidget(self.save_button)
        actions.addWidget(self.reload_button)
        layout.addLayout(actions)
        layout.addWidget(self.status_label)

        self.add_button.clicked.connect(self._add_item)
        self.remove_button.clicked.connect(self._remove_item)
        self.sort_button.clicked.connect(self._sort_items)
        self.save_button.clicked.connect(self.save_sfx)
        self.reload_button.clicked.connect(self.load_sfx)
        self.load_sfx()

    def _entries(self) -> List[dict]:
        items: List[dict] = []
        for idx in range(self.list_widget.count()):
            item = self.list_widget.item(idx)
            if item is None:
                continue
            items.append(
                {
                    "name": item.text(),
                    "path": str(item.data(Qt.UserRole)),
                }
            )
        return items

    def _render_entries(self, entries: List[dict]) -> None:
        self.list_widget.clear()
        for entry in entries:
            item = QListWidgetItem(str(entry.get("name", "")).strip())
            item.setData(Qt.UserRole, str(entry.get("path", "")).strip())
            item.setToolTip(str(entry.get("path", "")).strip())
            self.list_widget.addItem(item)

    def _sort_items(self) -> None:
        entries = self._entries()
        entries.sort(key=lambda row: row["name"].lower())
        self._render_entries(entries)
        self.status_label.setText("Sorted sound effects.")

    def _add_item(self) -> None:
        dialog = AddSfxDialog(self)
        if dialog.exec_() != QDialog.Accepted:
            return
        name = dialog.name_input.text().strip()
        path = dialog.path_input.text().strip()
        if not name or not path:
            QMessageBox.warning(self, "Missing data", "Name and file path are required.")
            return
        try:
            copied_path = _copy_sfx_source_to_library(path)
        except Exception as exc:  # noqa: BLE001
            QMessageBox.warning(self, "Add SFX failed", str(exc))
            return
        item = QListWidgetItem(name)
        item.setData(Qt.UserRole, copied_path)
        item.setToolTip(copied_path)
        self.list_widget.addItem(item)

    def _remove_item(self) -> None:
        row = self.list_widget.currentRow()
        if row >= 0:
            self.list_widget.takeItem(row)

    def load_sfx(self) -> None:
        payload = _read_json(_sfx_file(), [])
        entries: List[dict] = []
        if isinstance(payload, list):
            for row in payload:
                if not isinstance(row, dict):
                    continue
                name = str(row.get("name", "")).strip()
                path = str(row.get("path", "")).strip()
                if name and path:
                    entries.append({"name": name, "path": path})
        entries.sort(key=lambda row: row["name"].lower())
        self._render_entries(entries)
        self.status_label.setText(f"{len(entries)} sound effects loaded.")

    def save_sfx(self) -> None:
        entries = self._entries()
        entries = [row for row in entries if row["name"] and row["path"]]
        for row in entries:
            row["path"] = _project_relative_path(Path(_resolve_sfx_path(row["path"])))
        entries.sort(key=lambda row: row["name"].lower())
        _write_json(_sfx_file(), entries)
        self._render_entries(entries)
        self.status_label.setText("Sound effects saved.")


class LogsWindow(QMainWindow):
    def __init__(self, parent: QWidget | None = None) -> None:
        super().__init__(parent)
        self.setWindowTitle("Logs")
        self.resize(760, 360)
        self.output = QTextEdit()
        self.output.setReadOnly(True)
        shell = QWidget()
        shell.setObjectName("appShell")
        layout = QVBoxLayout(shell)
        layout.setContentsMargins(12, 12, 12, 12)
        layout.addWidget(self.output)
        self.setCentralWidget(shell)

    def append_log(self, message: str) -> None:
        self.output.append(message)


class MainWindow(QMainWindow):
    def __init__(self, controller: BotController) -> None:
        super().__init__()
        self.controller = controller
        self.setWindowTitle("Discord Music Bot Controller")
        self.resize(900, 600)
        self.setMinimumSize(840, 540)
        self.setMaximumSize(1024, 680)

        self.source_input = QLineEdit()
        self.source_input.setPlaceholderText("Enter URL or local file path")
        self.sfx_url_input = QLineEdit()
        self.sfx_url_input.setPlaceholderText("Enter SFX URL or local path")
        self.sfx_list = QListWidget()
        self.now_playing_label = QLabel("-")
        self.now_playing_label.setObjectName("pillLabel")
        self.status_banner = QLabel("Status: Disconnected")
        self.status_banner.setObjectName("statusBanner")
        self.voice_status_label = QLabel("Voice: Not connected")
        self.voice_status_label.setObjectName("pillLabel")
        self.time_label = QLabel("00:00 / 00:00")
        self.time_label.setObjectName("pillLabel")
        self.volume_slider = QSlider(Qt.Horizontal)
        self.volume_slider.setRange(0, 100)
        self.volume_slider.setValue(50)
        self.playback_mode = "stopped"

        self.connection_indicator = QLabel("  ")
        self.connection_indicator.setFixedWidth(16)
        self.connection_indicator.setAutoFillBackground(True)
        self._set_indicator(False)

        self.open_connection_button = QPushButton("Connection")
        self.open_sfx_button = QPushButton("SFX Manager")
        self.open_logs_button = QPushButton("Logs")
        self.browse_button = QPushButton("Browse")
        self.queue_button = QPushButton()
        self.play_sfx_url_button = QPushButton()
        self.play_sfx_button = QPushButton()
        self.stop_sfx_button = QPushButton()
        self.reload_sfx_button = QPushButton()

        self.play_pause_button = QPushButton()
        self.stop_button = QPushButton()
        self.skip_button = QPushButton()

        self.connection_dialog = ConnectionDialog(self, controller)
        self.sfx_manager_dialog = SfxManagerDialog(self)
        self.logs_window = LogsWindow(self)
        self.sfx_manager_dialog.save_button.clicked.connect(self._load_sfx_into_main)
        self.sfx_manager_dialog.reload_button.clicked.connect(self._load_sfx_into_main)

        self._apply_media_icons()
        self._apply_button_variants()
        self._build_ui()
        self._apply_modern_theme()
        self._wire_signals()
        self._set_controls_enabled(False)
        self._load_sfx_into_main()

    def _build_ui(self) -> None:
        central = QWidget()
        central.setObjectName("appShell")
        root = QVBoxLayout(central)
        root.setContentsMargins(18, 18, 18, 18)
        root.setSpacing(14)

        top_row = QHBoxLayout()
        top_row.setSpacing(10)
        top_row.addWidget(self.connection_indicator)
        top_row.addWidget(self.open_connection_button)
        top_row.addWidget(self.open_sfx_button)
        top_row.addWidget(self.open_logs_button)
        top_row.addStretch(1)
        top_row.addWidget(self.status_banner)
        root.addLayout(top_row)

        content_row = QHBoxLayout()
        content_row.setSpacing(14)

        music_box = QGroupBox("Player")
        music_layout = QVBoxLayout(music_box)
        music_layout.setContentsMargins(14, 14, 14, 14)
        music_layout.setSpacing(12)
        source_row = QHBoxLayout()
        source_row.setSpacing(10)
        source_row.addWidget(self.source_input)
        source_row.addWidget(self.browse_button)
        source_row.addWidget(self.queue_button)
        music_layout.addLayout(source_row)

        playback_row = QHBoxLayout()
        playback_row.setSpacing(10)
        playback_row.addStretch(1)
        playback_row.addWidget(self.play_pause_button)
        playback_row.addWidget(self.stop_button)
        playback_row.addWidget(self.skip_button)
        playback_row.addStretch(1)
        music_layout.addLayout(playback_row)
        music_layout.addWidget(self.time_label)
        music_layout.addWidget(QLabel("Volume"))
        music_layout.addWidget(self.volume_slider)
        music_layout.addWidget(QLabel("Now Playing"))
        music_layout.addWidget(self.now_playing_label)
        music_layout.addWidget(self.voice_status_label)
        music_layout.addStretch(1)

        sfx_box = QGroupBox("Sound Effects")
        sfx_layout = QVBoxLayout(sfx_box)
        sfx_layout.setContentsMargins(14, 14, 14, 14)
        sfx_layout.setSpacing(12)
        sfx_source_row = QHBoxLayout()
        sfx_source_row.setSpacing(10)
        sfx_source_row.addWidget(self.sfx_url_input)
        sfx_source_row.addWidget(self.play_sfx_url_button)
        sfx_layout.addLayout(sfx_source_row)
        sfx_layout.addWidget(self.sfx_list)
        sfx_buttons = QHBoxLayout()
        sfx_buttons.setSpacing(10)
        sfx_buttons.addWidget(self.play_sfx_button)
        sfx_buttons.addWidget(self.stop_sfx_button)
        sfx_buttons.addWidget(self.reload_sfx_button)
        sfx_buttons.addStretch(1)
        sfx_layout.addLayout(sfx_buttons)

        content_row.addWidget(music_box, stretch=2)
        content_row.addWidget(sfx_box, stretch=1)
        root.addLayout(content_row)
        self.setCentralWidget(central)

    def _wire_signals(self) -> None:
        self.open_connection_button.clicked.connect(self.connection_dialog.show)
        self.open_sfx_button.clicked.connect(self._open_sfx_manager)
        self.open_logs_button.clicked.connect(self.logs_window.show)
        self.queue_button.clicked.connect(self._handle_queue_source)
        self.play_pause_button.clicked.connect(self._handle_play_pause)
        self.browse_button.clicked.connect(self._browse_audio_file)
        self.stop_button.clicked.connect(self.controller.stop)
        self.stop_button.clicked.connect(self._set_stopped_ui)
        self.skip_button.clicked.connect(self.controller.skip)
        self.play_sfx_url_button.clicked.connect(self._play_sfx_from_input)
        self.play_sfx_button.clicked.connect(self._play_selected_sfx)
        self.stop_sfx_button.clicked.connect(self.controller.stop_sfx)
        self.reload_sfx_button.clicked.connect(self._load_sfx_into_main)
        self.volume_slider.valueChanged.connect(self.controller.set_volume)

        self.controller.log_message.connect(self.logs_window.append_log)
        self.controller.bot_status_changed.connect(self._update_bot_status)
        self.controller.voice_status_changed.connect(self.voice_status_label.setText)
        self.controller.now_playing_changed.connect(self.now_playing_label.setText)
        self.controller.playback_progress_changed.connect(self._update_progress)

    def _set_controls_enabled(self, enabled: bool) -> None:
        for widget in [
            self.play_pause_button,
            self.queue_button,
            self.browse_button,
            self.stop_button,
            self.skip_button,
            self.play_sfx_url_button,
            self.play_sfx_button,
            self.stop_sfx_button,
            self.reload_sfx_button,
            self.volume_slider,
        ]:
            widget.setEnabled(enabled)

    def _update_bot_status(self, value: str) -> None:
        connected = value.lower() == "connected"
        self.status_banner.setText(f"Status: {value}")
        self._set_indicator(connected)
        self._set_controls_enabled(connected)
        if not connected:
            self._set_playback_mode("stopped")

    def _handle_queue_source(self) -> None:
        value = self.source_input.text().strip()
        if not value:
            QMessageBox.information(self, "Missing Source", "Enter a URL or local file path first.")
            return
        self.controller.queue_source(value)
        if self.playback_mode == "stopped":
            self._set_playback_mode("playing")

    def _handle_play_pause(self) -> None:
        value = self.source_input.text().strip()
        self.controller.toggle_playback(value)
        if self.playback_mode == "paused":
            self._set_playback_mode("playing")
        elif self.playback_mode == "playing":
            self._set_playback_mode("paused")
        else:
            self._set_playback_mode("playing")

    def _browse_audio_file(self) -> None:
        path, _ = QFileDialog.getOpenFileName(
            self,
            "Select audio file",
            "",
            "Audio Files (*.mp3 *.wav *.ogg *.m4a *.flac);;All Files (*)",
        )
        if path:
            self.source_input.setText(path)

    def _load_sfx_into_main(self) -> None:
        self.sfx_list.clear()
        for entry in self._read_sfx_entries():
            item = QListWidgetItem(entry["name"])
            item.setData(Qt.UserRole, entry["path"])
            item.setToolTip(entry["path"])
            self.sfx_list.addItem(item)

    def _read_sfx_entries(self) -> List[dict]:
        raw = _read_json(_sfx_file(), [])
        entries = []
        if not isinstance(raw, list):
            return entries
        for row in raw:
            name = str(row.get("name", "")).strip()
            path = str(row.get("path", "")).strip()
            if name and path:
                entries.append({"name": name, "path": path})
        entries.sort(key=lambda row: row["name"].lower())
        return entries

    def _play_selected_sfx(self) -> None:
        item = self.sfx_list.currentItem()
        if item is None:
            QMessageBox.information(self, "Select SFX", "Pick a sound effect first.")
            return
        path = _resolve_sfx_path(str(item.data(Qt.UserRole)))
        self.controller.play_sfx(path)

    def _play_sfx_from_input(self) -> None:
        value = self.sfx_url_input.text().strip()
        if not value:
            QMessageBox.information(self, "Missing SFX Source", "Enter an SFX URL or local path first.")
            return
        self.controller.play_sfx(value)

    def _open_sfx_manager(self) -> None:
        self.sfx_manager_dialog.load_sfx()
        self.sfx_manager_dialog.show()
        self.sfx_manager_dialog.raise_()
        self.sfx_manager_dialog.activateWindow()

    def _set_indicator(self, connected: bool) -> None:
        palette = self.connection_indicator.palette()
        tokens = _theme_tokens()
        palette.setColor(
            QPalette.Window,
            QColor(tokens["ok"]) if connected else QColor(tokens["danger"]),
        )
        self.connection_indicator.setPalette(palette)

    def _apply_media_icons(self) -> None:
        style = self.style()
        self.play_pause_button.setIcon(style.standardIcon(QStyle.SP_MediaPlay))
        self.stop_button.setIcon(style.standardIcon(QStyle.SP_MediaStop))
        self.skip_button.setIcon(style.standardIcon(QStyle.SP_MediaSkipForward))
        self.queue_button.setIcon(style.standardIcon(QStyle.SP_ArrowForward))
        self.browse_button.setIcon(style.standardIcon(QStyle.SP_DirOpenIcon))
        self.play_sfx_url_button.setIcon(style.standardIcon(QStyle.SP_MediaPlay))
        self.play_sfx_button.setIcon(style.standardIcon(QStyle.SP_MediaPlay))
        self.stop_sfx_button.setIcon(style.standardIcon(QStyle.SP_MediaStop))
        self.reload_sfx_button.setIcon(style.standardIcon(QStyle.SP_BrowserReload))
        self.open_connection_button.setIcon(style.standardIcon(QStyle.SP_DialogYesButton))
        self.open_sfx_button.setIcon(style.standardIcon(QStyle.SP_FileDialogDetailedView))
        self.open_logs_button.setIcon(style.standardIcon(QStyle.SP_FileDialogInfoView))

        icon_only_buttons = [
            self.open_connection_button,
            self.open_sfx_button,
            self.open_logs_button,
            self.browse_button,
            self.queue_button,
            self.play_pause_button,
            self.stop_button,
            self.skip_button,
            self.play_sfx_url_button,
            self.play_sfx_button,
            self.stop_sfx_button,
            self.reload_sfx_button,
        ]
        for button in icon_only_buttons:
            button.setText("")
            button.setIconSize(QSize(20, 20))
            button.setFixedSize(38, 38)

        self.open_connection_button.setToolTip("Connection")
        self.open_sfx_button.setToolTip("SFX Manager")
        self.open_logs_button.setToolTip("Logs")
        self.browse_button.setToolTip("Browse audio")
        self.queue_button.setToolTip("Queue source")
        self.play_pause_button.setToolTip("Play/Pause/Resume")
        self.stop_button.setToolTip("Stop")
        self.skip_button.setToolTip("Skip")
        self.play_sfx_url_button.setToolTip("Play SFX from URL/path")
        self.play_sfx_button.setToolTip("Play selected SFX")
        self.stop_sfx_button.setToolTip("Stop SFX")
        self.reload_sfx_button.setToolTip("Reload SFX")

    def _apply_button_variants(self) -> None:
        for button in [
            self.open_connection_button,
            self.open_sfx_button,
            self.open_logs_button,
            self.browse_button,
            self.stop_button,
            self.stop_sfx_button,
            self.reload_sfx_button,
        ]:
            button.setProperty("variant", "subtle")
        for button in [self.queue_button, self.play_pause_button, self.play_sfx_url_button, self.play_sfx_button]:
            button.setProperty("variant", "primary")
        self.skip_button.setProperty("variant", "danger")

    def _update_progress(self, elapsed_seconds: int, total_seconds: int, seekable: bool) -> None:
        if elapsed_seconds > 0 and self.playback_mode != "paused":
            self._set_playback_mode("playing")
        self.time_label.setText(
            f"{self._format_time(elapsed_seconds)} / {self._format_time(total_seconds)}"
        )
        if elapsed_seconds == 0 and total_seconds == 0:
            self._set_playback_mode("stopped")

    def _set_playback_mode(self, mode: str) -> None:
        self.playback_mode = mode
        style = self.style()
        if mode == "playing":
            self.play_pause_button.setIcon(style.standardIcon(QStyle.SP_MediaPause))
        else:
            self.play_pause_button.setIcon(style.standardIcon(QStyle.SP_MediaPlay))

    def _set_stopped_ui(self) -> None:
        self._set_playback_mode("stopped")
        self.time_label.setText("00:00 / 00:00")

    def closeEvent(self, event: QCloseEvent) -> None:
        self.controller.leave_voice()
        self.controller.stop_bot()
        event.accept()

    def _apply_modern_theme(self) -> None:
        stylesheet = _build_app_stylesheet()
        app = QApplication.instance()
        if app is not None:
            app.setStyleSheet(stylesheet)
        self.setStyleSheet(stylesheet)

    @staticmethod
    def _format_time(seconds: int) -> str:
        seconds = max(0, int(seconds))
        minutes, remainder = divmod(seconds, 60)
        return f"{minutes:02d}:{remainder:02d}"

