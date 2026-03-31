# Discord Music Bot Controller (PyQt + discord.py)

A desktop Python app with a PyQt GUI that controls a Discord bot for voice playback.

## Features

- Connect/disconnect a Discord bot from the GUI.
- Join/leave one guild voice channel at a time.
- Play music from:
  - YouTube/online URLs (resolved via `yt-dlp`)
  - Local audio files
- Queue playback, pause/resume, stop, skip, and volume control.
- Trigger sound effects from a local `sfx.json`.
- Backup Discord text commands with prefix (default `!`).

## Requirements

- Python 3.10+
- `ffmpeg` available via one of:
  - bundled at `bot_app/ffmpeg/bin/ffmpeg(.exe)` or `bot_app/ffmpeg/ffmpeg(.exe)`
  - installed in PATH
  - `FFMPEG_PATH` in `.env`
- A Discord bot token with required intents and voice permissions

## Setup

1. Install dependencies:

   ```bash
   pip install -r requirements.txt
   ```

2. Create a `.env` file in the project root:

   ```env
   DISCORD_TOKEN=your_bot_token_here
   DISCORD_GUILD_ID=123456789012345678
   DISCORD_VOICE_CHANNEL_ID=123456789012345678
   FFMPEG_PATH=
   BOT_COMMAND_PREFIX=!
   ```

   `DISCORD_TOKEN` is required. The guild/channel IDs are optional defaults.

3. Run:

   ```bash
   python -m bot_app.main
   ```

## Sound Effects File

Create `sfx.json` in the project root:

```json
[
  { "name": "Airhorn", "path": "C:/sounds/airhorn.mp3" },
  { "name": "Bruh", "path": "C:/sounds/bruh.wav" }
]
```

Click **Reload SFX** in the GUI after changes.

## Bot Intents / Discord Setup

- Enable **Message Content Intent** in the Discord Developer Portal if using prefix text commands.
- Invite the bot with voice permissions (`Connect`, `Speak`).

## Text Commands

Available while bot is running:

- `!join [channel_id]`
- `!leave`
- `!play <url_or_path>`
- `!pause`
- `!resume`
- `!stop`
- `!skip`
- `!volume <0-100>`

