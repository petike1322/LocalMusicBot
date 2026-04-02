from __future__ import annotations

import os
import sys
from dataclasses import dataclass
from pathlib import Path
from typing import Optional


@dataclass
class AppConfig:
    discord_token: str
    default_guild_id: Optional[int]
    default_voice_channel_id: Optional[int]
    ffmpeg_path: str
    command_prefix: str = "!crow"
    bot_commands_enabled: bool = False
    command_channel_id: Optional[int] = None


def get_config() -> AppConfig:
    token = os.getenv("DISCORD_TOKEN", "").strip()
    ffmpeg_path = _resolve_ffmpeg_path()
    command_prefix = "!crow"

    return AppConfig(
        discord_token=token,
        default_guild_id=None,
        default_voice_channel_id=None,
        ffmpeg_path=ffmpeg_path,
        command_prefix=command_prefix,
        bot_commands_enabled=False,
        command_channel_id=None,
    )


def _resolve_ffmpeg_path() -> str:
    configured_path = os.getenv("FFMPEG_PATH", "").strip()
    if configured_path:
        resolved = _resolve_from_configured_path(configured_path)
        if resolved:
            return resolved
        return configured_path

    app_dir = Path(__file__).resolve().parent
    executable_name = "ffmpeg.exe" if sys.platform.startswith("win") else "ffmpeg"
    candidates = [
        app_dir / "ffmpeg" / "bin" / executable_name,
        app_dir / "ffmpeg" / executable_name,
    ]

    for candidate in candidates:
        if candidate.exists() and candidate.is_file():
            return os.fspath(candidate)

    return "ffmpeg"


def _resolve_from_configured_path(configured_path: str) -> Optional[str]:
    if configured_path.lower() == "ffmpeg":
        return "ffmpeg"

    app_dir = Path(__file__).resolve().parent
    project_root = app_dir.parent

    candidates: list[Path] = []
    raw_path = Path(configured_path)
    if raw_path.is_absolute():
        candidates.append(raw_path)
    else:
        candidates.extend([project_root / raw_path, app_dir / raw_path])

    # Support slash-prefixed repo paths like "/bot_app/ffmpeg" on Windows.
    normalized = configured_path.replace("\\", "/").lstrip("/")
    if normalized:
        candidates.append(project_root / normalized)

    seen: set[str] = set()
    for candidate in candidates:
        key = os.fspath(candidate)
        if key in seen:
            continue
        seen.add(key)
        resolved = _resolve_ffmpeg_executable(candidate)
        if resolved:
            return resolved

    return None


def _resolve_ffmpeg_executable(path: Path) -> Optional[str]:
    executable_name = "ffmpeg.exe" if sys.platform.startswith("win") else "ffmpeg"
    if path.exists() and path.is_file():
        return os.fspath(path)
    if sys.platform.startswith("win") and path.suffix.lower() != ".exe":
        exe_candidate = path.with_suffix(".exe")
        if exe_candidate.exists() and exe_candidate.is_file():
            return os.fspath(exe_candidate)
    if path.exists() and path.is_dir():
        candidates = [path / "bin" / executable_name, path / executable_name]
        for candidate in candidates:
            if candidate.exists() and candidate.is_file():
                return os.fspath(candidate)
    return None

