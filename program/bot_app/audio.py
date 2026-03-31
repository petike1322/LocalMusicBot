from __future__ import annotations

import asyncio
import os
import subprocess
import threading
from dataclasses import dataclass
from pathlib import Path
from array import array
from typing import Any, Optional
from urllib.parse import urlparse

import discord
import yt_dlp


class AudioSourceError(Exception):
    """Raised when an audio source cannot be prepared."""


@dataclass
class PreparedAudio:
    source: discord.AudioSource
    title: str
    duration_seconds: Optional[float]
    seekable: bool


def is_url(value: str) -> bool:
    parsed = urlparse(value.strip())
    return parsed.scheme in {"http", "https"} and bool(parsed.netloc)


def _extract_url_info(url: str) -> dict[str, Any]:
    options = {
        "format": "bestaudio/best",
        "noplaylist": True,
        "quiet": True,
        "default_search": "ytsearch",
        "source_address": "0.0.0.0",
    }
    with yt_dlp.YoutubeDL(options) as ydl:
        info = ydl.extract_info(url, download=False)
        if "entries" in info and info["entries"]:
            info = info["entries"][0]
        return info


def _probe_duration_seconds(path: Path, ffmpeg_path: str) -> Optional[float]:
    ffprobe_path = "ffprobe"
    ffmpeg_executable = Path(ffmpeg_path)
    if ffmpeg_executable.name.lower().startswith("ffmpeg"):
        ffprobe_candidate = ffmpeg_executable.with_name(
            ffmpeg_executable.name.replace("ffmpeg", "ffprobe", 1)
        )
        ffprobe_path = os.fspath(ffprobe_candidate)

    command = [
        ffprobe_path,
        "-v",
        "error",
        "-show_entries",
        "format=duration",
        "-of",
        "default=noprint_wrappers=1:nokey=1",
        os.fspath(path),
    ]
    try:
        result = subprocess.run(
            command,
            capture_output=True,
            text=True,
            check=True,
        )
        duration = float(result.stdout.strip())
        return duration if duration > 0 else None
    except Exception:  # noqa: BLE001
        return None


def _mix_pcm_frames(base_frame: bytes, overlays: list[bytes]) -> bytes:
    if not overlays:
        return base_frame

    mixed = array("h")
    mixed.frombytes(base_frame)

    for overlay in overlays:
        other = array("h")
        other.frombytes(overlay)
        max_index = min(len(mixed), len(other))
        for idx in range(max_index):
            value = mixed[idx] + other[idx]
            if value > 32767:
                value = 32767
            elif value < -32768:
                value = -32768
            mixed[idx] = value
    return mixed.tobytes()


class MixingAudioSource(discord.AudioSource):
    """Mixes one base source with any number of overlay sources."""

    def __init__(self, base_source: discord.AudioSource) -> None:
        self._base_source = base_source
        self._base_ended = False
        self._overlay_sources: list[discord.AudioSource] = []
        self._lock = threading.Lock()

    def add_overlay(self, overlay_source: discord.AudioSource) -> None:
        with self._lock:
            self._overlay_sources.append(overlay_source)

    def clear_overlays(self) -> None:
        with self._lock:
            for overlay in self._overlay_sources:
                overlay_cleanup = getattr(overlay, "cleanup", None)
                if callable(overlay_cleanup):
                    overlay_cleanup()
            self._overlay_sources = []

    def read(self) -> bytes:
        base_frame = b""
        if not self._base_ended:
            base_frame = self._base_source.read()
            if not base_frame:
                self._base_ended = True

        overlay_frames: list[bytes] = []
        with self._lock:
            active_overlays: list[discord.AudioSource] = []
            for overlay in self._overlay_sources:
                frame = overlay.read()
                if frame:
                    overlay_frames.append(frame)
                    active_overlays.append(overlay)
                else:
                    cleanup = getattr(overlay, "cleanup", None)
                    if callable(cleanup):
                        cleanup()
            self._overlay_sources = active_overlays

        if base_frame:
            return _mix_pcm_frames(base_frame, overlay_frames)
        if overlay_frames:
            first = overlay_frames[0]
            return _mix_pcm_frames(first, overlay_frames[1:])
        return b""

    def cleanup(self) -> None:
        cleanup = getattr(self._base_source, "cleanup", None)
        if callable(cleanup):
            cleanup()
        with self._lock:
            for overlay in self._overlay_sources:
                overlay_cleanup = getattr(overlay, "cleanup", None)
                if callable(overlay_cleanup):
                    overlay_cleanup()
            self._overlay_sources = []


async def prepare_audio(
    query_or_path: str,
    ffmpeg_path: str = "ffmpeg",
    volume: float = 0.5,
    start_seconds: float = 0.0,
) -> PreparedAudio:
    value = query_or_path.strip()
    if not value:
        raise AudioSourceError("Audio source cannot be empty.")

    normalized_start = max(0.0, float(start_seconds))
    seek_before = f" -ss {normalized_start}" if normalized_start > 0 else ""
    before_options = f"-reconnect 1 -reconnect_streamed 1 -reconnect_delay_max 5{seek_before}"
    ffmpeg_options = "-vn"

    if is_url(value):
        info = await asyncio.to_thread(_extract_url_info, value)
        stream_url = info.get("url")
        if not stream_url:
            raise AudioSourceError("Unable to resolve stream URL from the provided link.")
        title = info.get("title") or value
        audio = discord.FFmpegPCMAudio(
            stream_url,
            executable=ffmpeg_path,
            before_options=before_options,
            options=ffmpeg_options,
        )
        duration_value = info.get("duration")
        duration_seconds = None
        if isinstance(duration_value, (int, float)):
            duration_seconds = float(duration_value)
        return PreparedAudio(
            source=audio,
            title=title,
            duration_seconds=duration_seconds,
            seekable=False,
        )

    local_path = Path(value)
    if not local_path.exists() or not local_path.is_file():
        raise AudioSourceError(f"Local file not found: {local_path}")

    audio = discord.FFmpegPCMAudio(
        os.fspath(local_path),
        executable=ffmpeg_path,
        before_options=seek_before.strip() if seek_before else None,
        options=ffmpeg_options,
    )
    duration_seconds = await asyncio.to_thread(_probe_duration_seconds, local_path, ffmpeg_path)
    return PreparedAudio(
        source=audio,
        title=local_path.name,
        duration_seconds=duration_seconds,
        seekable=True,
    )

