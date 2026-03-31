from __future__ import annotations

import json
import shutil
from pathlib import Path
from typing import List, Optional

from PyQt5.QtCore import QSize, Qt
from PyQt5.QtGui import QCloseEvent, QColor, QPalette
from PyQt5.QtWidgets import (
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

from discord_bot import BotController, VoiceChannelOption


def _app_data_dir() -> Path:
    return Path(__file__).resolve().parent


def _project_root_dir() -> Path:
    return _app_data_dir().parent


def _sfx_dir() -> Path:
    path = _project_root_dir() / "sfx"
    path.mkdir(parents=True, exist_ok=True)
    return path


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
    return _app_data_dir() / "ui_settings.json"


def _sfx_file() -> Path:
    return _sfx_dir() / "sfx.json"


def _read_json(path: Path, default: object) -> object:
    if not path.exists():
        return default
    try:
        return json.loads(path.read_text(encoding="utf-8"))
    except Exception:  # noqa: BLE001
        return default


def _write_json(path: Path, payload: object) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(payload, ensure_ascii=True, indent=2), encoding="utf-8")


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
        self.resize(460, 150)

        self.guild_input = QLineEdit()
        self.connect_button = QPushButton("Connect Bot")
        self.disconnect_button = QPushButton("Disconnect Bot")
        self.join_button = QPushButton("Join Voice")
        self.leave_button = QPushButton("Leave Voice")
        self.save_button = QPushButton("Save Connection")
        self.status_label = QLabel("Saved connection settings are loaded.")

        layout = QVBoxLayout(self)
        form = QFormLayout()
        form.addRow("Guild ID:", self.guild_input)
        layout.addLayout(form)

        actions = QHBoxLayout()
        actions.addWidget(self.connect_button)
        actions.addWidget(self.disconnect_button)
        actions.addWidget(self.join_button)
        actions.addWidget(self.leave_button)
        layout.addLayout(actions)
        layout.addWidget(self.save_button)
        layout.addWidget(self.status_label)

        self.connect_button.clicked.connect(self.controller.start_bot)
        self.disconnect_button.clicked.connect(self.controller.stop_bot)
        self.join_button.clicked.connect(self._join_voice)
        self.leave_button.clicked.connect(self.controller.leave_voice)
        self.save_button.clicked.connect(self.save_settings)
        self._load_settings()

    def _load_settings(self) -> None:
        data = _read_json(_settings_file(), {})
        if not isinstance(data, dict):
            return
        self.guild_input.setText(str(data.get("guild_id", "")).strip())

    def save_settings(self) -> None:
        payload = {
            "guild_id": self.guild_input.text().strip(),
        }
        _write_json(_settings_file(), payload)
        self.status_label.setText("Connection saved.")

    def _join_voice(self) -> None:
        try:
            guild_text = self.guild_input.text().strip()
            if not guild_text:
                raise ValueError("Guild ID is required.")
            guild_id = int(guild_text)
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


class VoiceChannelPickerDialog(QDialog):
    def __init__(self, parent: QWidget, channels: List[VoiceChannelOption]) -> None:
        super().__init__(parent)
        self.setWindowTitle("Select Voice Channel")
        self.resize(420, 460)
        self.tree = QTreeWidget()
        self.tree.setHeaderHidden(True)
        self.tree.setRootIsDecorated(True)
        self.tree.setUniformRowHeights(True)
        self.ok_button = QPushButton("Join Selected")
        self.cancel_button = QPushButton("Cancel")

        layout = QVBoxLayout(self)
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


class AddSfxDialog(QDialog):
    def __init__(self, parent: QWidget) -> None:
        super().__init__(parent)
        self.setWindowTitle("Add Sound Effect")
        self.resize(500, 140)
        self.name_input = QLineEdit()
        self.path_input = QLineEdit()
        self.browse_button = QPushButton("Browse")
        self.ok_button = QPushButton("Add")
        self.cancel_button = QPushButton("Cancel")

        layout = QVBoxLayout(self)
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
        self.list_widget = QListWidget()
        self.add_button = QPushButton("Add")
        self.remove_button = QPushButton("Remove")
        self.sort_button = QPushButton("Sort A-Z")
        self.save_button = QPushButton("Save")
        self.reload_button = QPushButton("Reload")
        self.status_label = QLabel()

        layout = QVBoxLayout(self)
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
        self.setCentralWidget(self.output)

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
        self.status_banner = QLabel("Status: Disconnected")
        self.voice_status_label = QLabel("Voice: Not connected")
        self.time_label = QLabel("00:00 / 00:00")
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
        self._build_ui()
        self._apply_modern_theme()
        self._wire_signals()
        self._set_controls_enabled(False)
        self._load_sfx_into_main()

    def _build_ui(self) -> None:
        central = QWidget()
        root = QVBoxLayout(central)
        root.setContentsMargins(14, 14, 14, 14)
        root.setSpacing(12)

        top_row = QHBoxLayout()
        top_row.setSpacing(8)
        top_row.addWidget(self.connection_indicator)
        top_row.addWidget(self.open_connection_button)
        top_row.addWidget(self.open_sfx_button)
        top_row.addWidget(self.open_logs_button)
        top_row.addStretch(1)
        top_row.addWidget(self.status_banner)
        root.addLayout(top_row)

        content_row = QHBoxLayout()
        content_row.setSpacing(12)

        music_box = QGroupBox("Player")
        music_layout = QVBoxLayout(music_box)
        music_layout.setContentsMargins(12, 12, 12, 12)
        music_layout.setSpacing(10)
        source_row = QHBoxLayout()
        source_row.setSpacing(8)
        source_row.addWidget(self.source_input)
        source_row.addWidget(self.browse_button)
        source_row.addWidget(self.queue_button)
        music_layout.addLayout(source_row)

        playback_row = QHBoxLayout()
        playback_row.setSpacing(8)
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
        sfx_layout.setContentsMargins(12, 12, 12, 12)
        sfx_layout.setSpacing(10)
        sfx_source_row = QHBoxLayout()
        sfx_source_row.setSpacing(8)
        sfx_source_row.addWidget(self.sfx_url_input)
        sfx_source_row.addWidget(self.play_sfx_url_button)
        sfx_layout.addLayout(sfx_source_row)
        sfx_layout.addWidget(self.sfx_list)
        sfx_buttons = QHBoxLayout()
        sfx_buttons.setSpacing(8)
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
        palette.setColor(
            QPalette.Window,
            QColor("#22aa44") if connected else QColor("#aa3333"),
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
            button.setIconSize(QSize(18, 18))
            button.setFixedSize(32, 32)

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
        self.setStyleSheet(
            """
            QWidget {
                background: #12161f;
                color: #e8edf7;
                font-size: 12px;
            }
            QGroupBox {
                border: 1px solid #2a3242;
                border-radius: 10px;
                margin-top: 10px;
                padding-top: 12px;
                background: #171d29;
                font-weight: 600;
            }
            QGroupBox::title {
                subcontrol-origin: margin;
                left: 10px;
                padding: 0 6px;
                color: #9db2d6;
            }
            QLabel {
                background: transparent;
            }
            QLineEdit {
                border: 1px solid #2e3b52;
                border-radius: 8px;
                padding: 7px 10px;
                background: #0f141d;
                color: #eff3fb;
            }
            QLineEdit:focus {
                border: 1px solid #4b8dff;
            }
            QListWidget, QTextEdit {
                border: 1px solid #2e3b52;
                border-radius: 10px;
                background: #0f141d;
                color: #e8edf7;
                padding: 4px;
            }
            QPushButton {
                border: 1px solid #30415e;
                border-radius: 9px;
                background: #1d2636;
            }
            QPushButton:hover {
                background: #243047;
                border-color: #446392;
            }
            QPushButton:pressed {
                background: #1a2333;
            }
            QPushButton:disabled {
                color: #7a869c;
                border-color: #293141;
                background: #171d29;
            }
            QSlider::groove:horizontal {
                border: 0;
                height: 6px;
                background: #273248;
                border-radius: 3px;
            }
            QSlider::sub-page:horizontal {
                background: #4f8dff;
                border-radius: 3px;
            }
            QSlider::handle:horizontal {
                background: #d8e4ff;
                border: 1px solid #4f8dff;
                width: 14px;
                margin: -5px 0;
                border-radius: 7px;
            }
            """
        )

    @staticmethod
    def _format_time(seconds: int) -> str:
        seconds = max(0, int(seconds))
        minutes, remainder = divmod(seconds, 60)
        return f"{minutes:02d}:{remainder:02d}"

