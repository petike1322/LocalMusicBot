from __future__ import annotations

import asyncio
import logging
import threading
import time
from dataclasses import dataclass
from typing import Callable, Coroutine, Optional

import discord
from discord.ext import commands
from PyQt5.QtCore import QObject, pyqtSignal

from audio import AudioSourceError, MixingAudioSource, PreparedAudio, prepare_audio
from config import AppConfig

logger = logging.getLogger(__name__)


@dataclass
class TrackItem:
    query: str
    is_sfx: bool = False
    start_seconds: float = 0.0


@dataclass
class VoiceChannelOption:
    category_name: str
    channel_id: int
    channel_name: str


@dataclass
class TextChannelOption:
    category_name: str
    channel_id: int
    channel_name: str


@dataclass
class GuildOption:
    guild_id: int
    guild_name: str


class DiscordBotRuntime:
    def __init__(
        self,
        config: AppConfig,
        log_callback: Callable[[str], None],
        bot_status_callback: Callable[[str], None],
        voice_status_callback: Callable[[str], None],
        now_playing_callback: Callable[[str], None],
        playback_progress_callback: Callable[[int, int, bool], None],
    ) -> None:
        self.config = config
        self._log = log_callback
        self._bot_status = bot_status_callback
        self._voice_status = voice_status_callback
        self._now_playing = now_playing_callback
        self._playback_progress = playback_progress_callback

        intents = discord.Intents.default()
        intents.guilds = True
        intents.voice_states = True
        intents.message_content = True
        intents.messages = True

        self.command_prefix: str = config.command_prefix
        self.bot = commands.Bot(command_prefix=self._dynamic_prefix, intents=intents)
        self.loop: Optional[asyncio.AbstractEventLoop] = None
        self.voice_client: Optional[discord.VoiceClient] = None
        self.queue: asyncio.Queue[TrackItem] = asyncio.Queue()
        self.player_task: Optional[asyncio.Task] = None
        self.active_mixer: Optional[MixingAudioSource] = None
        self.current_guild_id: Optional[int] = config.default_guild_id
        self.current_channel_id: Optional[int] = config.default_voice_channel_id
        self.volume: float = 0.5
        self._current_item: Optional[TrackItem] = None
        self._current_duration_seconds: Optional[float] = None
        self._current_started_monotonic: Optional[float] = None
        self._current_elapsed_seconds: float = 0.0
        self._current_base_start_seconds: float = 0.0
        self._current_seekable: bool = False
        self._pending_seek_seconds: Optional[float] = None
        self.commands_enabled: bool = config.bot_commands_enabled
        self.command_channel_id: Optional[int] = config.command_channel_id

        self._wire_events()
        self._wire_commands()

    async def _dynamic_prefix(self, _: commands.Bot, __: discord.Message) -> str:
        return self.command_prefix

    def _wire_events(self) -> None:
        @self.bot.event
        async def on_ready() -> None:
            self._bot_status("Connected")
            self._log(f"Logged in as {self.bot.user}.")

        @self.bot.event
        async def on_disconnect() -> None:
            self._bot_status("Disconnected")
            self._voice_status("Not connected")

        @self.bot.event
        async def on_command_error(ctx: commands.Context, error: Exception) -> None:
            if isinstance(error, commands.CheckFailure):
                await ctx.send(str(error))
                return
            if isinstance(error, commands.CommandNotFound):
                return
            self._log(f"Command error: {error}")

    def _wire_commands(self) -> None:
        @self.bot.check
        async def _commands_gate(ctx: commands.Context) -> bool:
            if not self.commands_enabled:
                raise commands.CheckFailure("Bot commands are currently disabled.")
            if self.command_channel_id is not None and ctx.channel.id != self.command_channel_id:
                raise commands.CheckFailure("Bot commands are only allowed in the configured channel.")
            return True

        @self.bot.command(name="join")
        async def join_cmd(ctx: commands.Context, channel_id: Optional[int] = None) -> None:
            try:
                if channel_id is None and getattr(ctx.author, "voice", None):
                    channel_id = ctx.author.voice.channel.id
                await self.join_voice(ctx.guild.id if ctx.guild else None, channel_id)
                await ctx.send("Joined voice channel.")
            except Exception as exc:  # noqa: BLE001
                await ctx.send(f"Join failed: {exc}")

        @self.bot.command(name="leave")
        async def leave_cmd(ctx: commands.Context) -> None:
            await self.leave_voice()
            await ctx.send("Left voice channel.")

        @self.bot.command(name="play")
        async def play_cmd(ctx: commands.Context, *, query: str) -> None:
            await self.enqueue(query)
            await ctx.send(f"Queued: {query}")

        @self.bot.command(name="pause")
        async def pause_cmd(ctx: commands.Context) -> None:
            await self.pause()
            await ctx.send("Paused.")

        @self.bot.command(name="resume")
        async def resume_cmd(ctx: commands.Context) -> None:
            await self.resume()
            await ctx.send("Resumed.")

        @self.bot.command(name="stop")
        async def stop_cmd(ctx: commands.Context) -> None:
            await self.stop()
            await ctx.send("Stopped.")

        @self.bot.command(name="skip")
        async def skip_cmd(ctx: commands.Context) -> None:
            await self.skip()
            await ctx.send("Skipped.")

        @self.bot.command(name="volume")
        async def volume_cmd(ctx: commands.Context, level: int) -> None:
            await self.set_volume(level / 100.0)
            await ctx.send(f"Volume set to {max(0, min(level, 100))}%.")

    async def start(self) -> None:
        self.loop = asyncio.get_running_loop()
        self.player_task = asyncio.create_task(self._player_loop())
        asyncio.create_task(self._progress_loop())
        await self.bot.start(self.config.discord_token)

    async def join_voice(
        self, guild_id: Optional[int] = None, channel_id: Optional[int] = None
    ) -> None:
        guild_id = guild_id or self.config.default_guild_id
        channel_id = channel_id or self.config.default_voice_channel_id
        if guild_id is None or channel_id is None:
            raise ValueError("Guild ID and Voice Channel ID are required.")

        guild = await self._resolve_guild(guild_id)

        channel = guild.get_channel(channel_id)
        if channel is None:
            channel = await self.bot.fetch_channel(channel_id)

        if not isinstance(channel, discord.VoiceChannel):
            raise ValueError("Target channel is not a voice channel.")

        if self.voice_client and self.voice_client.is_connected():
            await self.voice_client.move_to(channel)
        else:
            self.voice_client = await channel.connect()

        self.current_guild_id = guild_id
        self.current_channel_id = channel_id
        self._voice_status(f"Connected to {guild.name} / {channel.name}")
        self._log(f"Voice connected: guild={guild_id}, channel={channel_id}")

    async def list_voice_channels(self, guild_id: int) -> list[VoiceChannelOption]:
        guild = await self._resolve_guild(guild_id)

        options: list[VoiceChannelOption] = []
        for channel in guild.channels:
            if isinstance(channel, discord.VoiceChannel):
                category_name = (
                    channel.category.name if getattr(channel, "category", None) else "No Category"
                )
                options.append(
                    VoiceChannelOption(
                        category_name=category_name,
                        channel_id=channel.id,
                        channel_name=channel.name,
                    )
                )
        options.sort(key=lambda row: (row.category_name.lower(), row.channel_name.lower()))
        return options

    async def list_text_channels(self, guild_id: int) -> list[TextChannelOption]:
        guild = await self._resolve_guild(guild_id)

        options: list[TextChannelOption] = []
        for channel in guild.channels:
            if isinstance(channel, discord.TextChannel):
                category_name = (
                    channel.category.name if getattr(channel, "category", None) else "No Category"
                )
                options.append(
                    TextChannelOption(
                        category_name=category_name,
                        channel_id=channel.id,
                        channel_name=channel.name,
                    )
                )
        options.sort(key=lambda row: (row.category_name.lower(), row.channel_name.lower()))
        return options

    async def list_guilds(self) -> list[GuildOption]:
        options = [
            GuildOption(guild_id=guild.id, guild_name=guild.name)
            for guild in self.bot.guilds
        ]
        options.sort(key=lambda row: row.guild_name.lower())
        if not options:
            raise ValueError("No servers found for this bot. Invite it to a server first.")
        return options

    async def _resolve_guild(self, guild_id: int) -> discord.Guild:
        guild = self.bot.get_guild(guild_id)
        if guild is not None:
            return guild
        try:
            return await self.bot.fetch_guild(guild_id)
        except discord.NotFound as exc:
            raise ValueError(
                "Guild not found. Check the Guild ID and make sure the bot is in that server."
            ) from exc
        except discord.Forbidden as exc:
            raise ValueError(
                "Bot does not have permission to access that server."
            ) from exc

    async def leave_voice(self) -> None:
        if self.voice_client and self.voice_client.is_connected():
            await self.voice_client.disconnect(force=True)
        self.voice_client = None
        self._pending_seek_seconds = None
        self._current_item = None
        self._current_duration_seconds = None
        self._current_started_monotonic = None
        self._current_elapsed_seconds = 0.0
        self._current_base_start_seconds = 0.0
        self._current_seekable = False
        self._voice_status("Not connected")
        self._now_playing("-")
        self._playback_progress(0, 0, False)

    async def enqueue(self, query: str, is_sfx: bool = False) -> None:
        await self.queue.put(TrackItem(query=query, is_sfx=is_sfx))
        self._log(f"Queued {'SFX' if is_sfx else 'track'}: {query}")

    async def play_sfx(self, path: str) -> None:
        if self.voice_client and self.voice_client.is_connected() and self.active_mixer:
            prepared = await prepare_audio(
                path,
                ffmpeg_path=self.config.ffmpeg_path,
                volume=self.volume,
            )
            self.active_mixer.add_overlay(prepared.source)
            self._log(f"Overlay SFX: {prepared.title}")
            return
        await self.enqueue(path, is_sfx=True)

    async def stop_sfx(self) -> None:
        if self.active_mixer:
            self.active_mixer.clear_overlays()
        if (
            self.voice_client
            and (self.voice_client.is_playing() or self.voice_client.is_paused())
            and self._current_item
            and self._current_item.is_sfx
        ):
            self.voice_client.stop()
        self._log("Stopped SFX playback.")

    async def pause(self) -> None:
        if self.voice_client and self.voice_client.is_playing():
            if self._current_started_monotonic is not None:
                self._current_elapsed_seconds = max(
                    0.0,
                    (time.monotonic() - self._current_started_monotonic)
                    + self._current_base_start_seconds,
                )
                self._current_started_monotonic = None
            self.voice_client.pause()

    async def resume(self) -> None:
        if self.voice_client and self.voice_client.is_paused():
            self._current_base_start_seconds = self._current_elapsed_seconds
            self._current_started_monotonic = time.monotonic()
            self.voice_client.resume()

    async def toggle_playback(self, query: str) -> str:
        if not self.voice_client or not self.voice_client.is_connected():
            raise ValueError("Not connected to a voice channel.")
        if self.voice_client.is_paused():
            await self.resume()
            return "resumed"
        if self.voice_client.is_playing():
            await self.pause()
            return "paused"
        value = query.strip()
        if not value:
            raise ValueError("Enter a URL or local file path first.")
        await self.enqueue(value)
        return "queued"

    async def stop(self) -> None:
        if self.voice_client and (self.voice_client.is_playing() or self.voice_client.is_paused()):
            self.voice_client.stop()
        self._pending_seek_seconds = None
        self._current_item = None
        self._current_duration_seconds = None
        self._current_started_monotonic = None
        self._current_elapsed_seconds = 0.0
        self._current_base_start_seconds = 0.0
        self._current_seekable = False
        await self._clear_queue()
        self._now_playing("-")
        self._playback_progress(0, 0, False)

    async def skip(self) -> None:
        if self.voice_client and self.voice_client.is_playing():
            self.voice_client.stop()

    async def set_volume(self, volume: float) -> None:
        self.volume = max(0.0, min(volume, 1.0))
        if self.voice_client and self.voice_client.source:
            source = self.voice_client.source
            if isinstance(source, discord.PCMVolumeTransformer):
                source.volume = self.volume
        self._log(f"Volume set to {int(self.volume * 100)}%.")

    async def seek_to_seconds(self, target_seconds: float) -> None:
        if not self.voice_client or not self.voice_client.is_connected():
            raise ValueError("Not connected to a voice channel.")
        if not self._current_item:
            raise ValueError("Nothing is currently playing.")
        if not self._current_seekable:
            raise ValueError("Current track does not support seeking.")
        if self._current_duration_seconds:
            target_seconds = max(0.0, min(target_seconds, self._current_duration_seconds))
        else:
            target_seconds = max(0.0, target_seconds)

        self._pending_seek_seconds = target_seconds
        if self.voice_client.is_playing() or self.voice_client.is_paused():
            self.voice_client.stop()

    async def _clear_queue(self) -> None:
        while not self.queue.empty():
            try:
                self.queue.get_nowait()
                self.queue.task_done()
            except asyncio.QueueEmpty:
                break

    async def _player_loop(self) -> None:
        while True:
            item = await self.queue.get()
            try:
                while True:
                    if not self.voice_client or not self.voice_client.is_connected():
                        self._log("Not connected to voice; dropping queued item.")
                        break

                    prepared: PreparedAudio = await prepare_audio(
                        item.query,
                        ffmpeg_path=self.config.ffmpeg_path,
                        volume=self.volume,
                        start_seconds=item.start_seconds,
                    )
                    self._now_playing(prepared.title)
                    self._log(f"Playing: {prepared.title}")
                    self.active_mixer = MixingAudioSource(prepared.source)
                    output_source = discord.PCMVolumeTransformer(self.active_mixer, volume=self.volume)
                    self._current_item = item
                    self._current_duration_seconds = prepared.duration_seconds
                    self._current_elapsed_seconds = item.start_seconds
                    self._current_base_start_seconds = item.start_seconds
                    self._current_seekable = prepared.seekable
                    self._playback_progress(
                        int(item.start_seconds),
                        int(prepared.duration_seconds or 0),
                        prepared.seekable,
                    )

                    finished = asyncio.Event()

                    def _after_playback(error: Optional[Exception]) -> None:
                        if error:
                            self._log(f"Playback error: {error}")
                        if self.loop and not self.loop.is_closed():
                            self.loop.call_soon_threadsafe(finished.set)

                    self.voice_client.play(output_source, after=_after_playback)
                    self._current_started_monotonic = time.monotonic()
                    await finished.wait()

                    if self._pending_seek_seconds is not None:
                        next_start = self._pending_seek_seconds
                        self._pending_seek_seconds = None
                        item = TrackItem(
                            query=item.query,
                            is_sfx=item.is_sfx,
                            start_seconds=next_start,
                        )
                        continue
                    self._now_playing("-")
                    self._playback_progress(0, 0, False)
                    self._current_item = None
                    self._current_duration_seconds = None
                    self._current_started_monotonic = None
                    self._current_elapsed_seconds = 0.0
                    self._current_base_start_seconds = 0.0
                    self._current_seekable = False
                    break
            except AudioSourceError as exc:
                self._log(f"Audio source error: {exc}")
            except Exception as exc:  # noqa: BLE001
                self._log(f"Playback failure: {exc}")
            finally:
                self.active_mixer = None
                self.queue.task_done()

    async def _progress_loop(self) -> None:
        while True:
            await asyncio.sleep(1.0)
            if not self._current_item or not self.voice_client:
                continue

            if self.voice_client.is_playing() and self._current_started_monotonic is not None:
                self._current_elapsed_seconds = max(
                    0.0,
                    (time.monotonic() - self._current_started_monotonic)
                    + self._current_base_start_seconds,
                )
            elif not self.voice_client.is_paused():
                continue

            total = int(self._current_duration_seconds or 0)
            self._playback_progress(int(self._current_elapsed_seconds), total, self._current_seekable)


class BotController(QObject):
    log_message = pyqtSignal(str)
    bot_status_changed = pyqtSignal(str)
    voice_status_changed = pyqtSignal(str)
    now_playing_changed = pyqtSignal(str)
    playback_progress_changed = pyqtSignal(int, int, bool)

    def __init__(self, config: AppConfig) -> None:
        super().__init__()
        self.config = config
        self.runtime = self._build_runtime()
        self._thread: Optional[threading.Thread] = None
        self._loop: Optional[asyncio.AbstractEventLoop] = None

    def _build_runtime(self) -> DiscordBotRuntime:
        return DiscordBotRuntime(
            config=self.config,
            log_callback=self.log_message.emit,
            bot_status_callback=self.bot_status_changed.emit,
            voice_status_callback=self.voice_status_changed.emit,
            now_playing_callback=self.now_playing_changed.emit,
            playback_progress_callback=self.playback_progress_changed.emit,
        )

    def start_bot(self) -> None:
        if self._thread and self._thread.is_alive():
            self.log_message.emit("Bot is already running.")
            return
        if not self.config.discord_token.strip():
            self.log_message.emit("DISCORD_TOKEN is empty. Set a bot token in Connection settings.")
            self.bot_status_changed.emit("Missing Token")
            return

        self.bot_status_changed.emit("Starting...")
        self.runtime = self._build_runtime()
        self._thread = threading.Thread(target=self._thread_main, daemon=True)
        self._thread.start()

    def _thread_main(self) -> None:
        self._loop = asyncio.new_event_loop()
        asyncio.set_event_loop(self._loop)
        try:
            self._loop.run_until_complete(self.runtime.start())
        except Exception as exc:  # noqa: BLE001
            logger.exception("Bot crashed")
            self.log_message.emit(f"Bot error: {exc}")
            self.bot_status_changed.emit("Error")
        finally:
            pending = asyncio.all_tasks(self._loop)
            for task in pending:
                task.cancel()
            if pending:
                self._loop.run_until_complete(asyncio.gather(*pending, return_exceptions=True))
            self._loop.close()
            self._loop = None
            self.bot_status_changed.emit("Stopped")
            self.voice_status_changed.emit("Not connected")

    def stop_bot(self) -> None:
        if not self._loop or not self._thread or not self._thread.is_alive():
            self.log_message.emit("Bot is not running.")
            return
        fut = asyncio.run_coroutine_threadsafe(self.runtime.bot.close(), self._loop)
        try:
            fut.result(timeout=8)
        except Exception as exc:  # noqa: BLE001
            self.log_message.emit(f"Error while stopping bot: {exc}")
        if self._thread.is_alive():
            self._thread.join(timeout=3)

    def _run_async(self, coroutine: Coroutine[object, object, object]) -> None:
        if not self._loop or not self._thread or not self._thread.is_alive():
            self.log_message.emit("Bot loop is not running. Click Connect Bot first.")
            return

        future = asyncio.run_coroutine_threadsafe(coroutine, self._loop)

        def _done_callback(fut: asyncio.Future) -> None:
            try:
                err = fut.exception()
            except asyncio.CancelledError:
                return
            except Exception as exc:  # noqa: BLE001
                self.log_message.emit(f"Action failed: {exc}")
                return
            if err:
                self.log_message.emit(f"Action failed: {err}")

        future.add_done_callback(_done_callback)

    def join_voice(self, guild_id_text: str, channel_id_text: str) -> None:
        guild_id = int(guild_id_text) if guild_id_text.strip() else None
        channel_id = int(channel_id_text) if channel_id_text.strip() else None
        self._run_async(self.runtime.join_voice(guild_id, channel_id))

    def list_voice_channels(self, guild_id: int) -> list[VoiceChannelOption]:
        if not self._loop or not self._thread or not self._thread.is_alive():
            raise ValueError("Bot loop is not running. Click Connect Bot first.")
        future = asyncio.run_coroutine_threadsafe(self.runtime.list_voice_channels(guild_id), self._loop)
        return future.result(timeout=10)

    def list_text_channels(self, guild_id: int) -> list[TextChannelOption]:
        if not self._loop or not self._thread or not self._thread.is_alive():
            raise ValueError("Bot loop is not running. Click Connect Bot first.")
        future = asyncio.run_coroutine_threadsafe(self.runtime.list_text_channels(guild_id), self._loop)
        return future.result(timeout=10)

    def list_guilds(self) -> list[GuildOption]:
        if not self._loop or not self._thread or not self._thread.is_alive():
            raise ValueError("Bot loop is not running. Click Connect Bot first.")
        future = asyncio.run_coroutine_threadsafe(self.runtime.list_guilds(), self._loop)
        return future.result(timeout=10)

    def update_connection_settings(
        self,
        *,
        token: str,
        command_prefix: str,
        commands_enabled: bool,
        command_channel_id: Optional[int],
    ) -> None:
        self.config.discord_token = token.strip()
        self.config.command_prefix = command_prefix.strip() or "!"
        self.config.bot_commands_enabled = commands_enabled
        self.config.command_channel_id = command_channel_id
        self.runtime.command_prefix = self.config.command_prefix
        self.runtime.commands_enabled = commands_enabled
        self.runtime.command_channel_id = command_channel_id

    def leave_voice(self) -> None:
        self._run_async(self.runtime.leave_voice())

    def queue_source(self, query: str) -> None:
        self._run_async(self.runtime.enqueue(query))

    def play_sfx(self, path: str) -> None:
        self._run_async(self.runtime.play_sfx(path))

    def stop_sfx(self) -> None:
        self._run_async(self.runtime.stop_sfx())

    def pause(self) -> None:
        self._run_async(self.runtime.pause())

    def resume(self) -> None:
        self._run_async(self.runtime.resume())

    def toggle_playback(self, query: str) -> None:
        self._run_async(self.runtime.toggle_playback(query))

    def stop(self) -> None:
        self._run_async(self.runtime.stop())

    def skip(self) -> None:
        self._run_async(self.runtime.skip())

    def set_volume(self, volume_percent: int) -> None:
        self._run_async(self.runtime.set_volume(max(0, min(volume_percent, 100)) / 100.0))

    def seek_to_seconds(self, target_seconds: int) -> None:
        self._run_async(self.runtime.seek_to_seconds(max(0, target_seconds)))

