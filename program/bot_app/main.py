from __future__ import annotations

import logging
import subprocess
import sys

from dotenv import load_dotenv
from PyQt5.QtWidgets import QApplication, QMessageBox

from config import get_config
from discord_bot import BotController
from gui import MainWindow


def _configure_logging() -> None:
    logging.basicConfig(
        level=logging.INFO,
        format="%(asctime)s %(levelname)s %(name)s: %(message)s",
    )


def _check_ffmpeg(ffmpeg_path: str) -> bool:
    try:
        subprocess.run(
            [ffmpeg_path, "-version"],
            stdout=subprocess.DEVNULL,
            stderr=subprocess.DEVNULL,
            check=True,
        )
        return True
    except Exception:  # noqa: BLE001
        return False


def main() -> int:
    load_dotenv()
    _configure_logging()

    app = QApplication(sys.argv)

    try:
        config = get_config()
    except ValueError as exc:
        QMessageBox.critical(
            None,
            "Configuration Error",
            f"{exc}\n\nCreate a .env file with DISCORD_TOKEN=your_bot_token",
        )
        return 1

    if not _check_ffmpeg(config.ffmpeg_path):
        QMessageBox.warning(
            None,
            "ffmpeg Not Found",
            "ffmpeg was not found. Put it in app/ffmpeg (or app/ffmpeg/bin), ensure it is in PATH, or set FFMPEG_PATH in .env.",
        )

    controller = BotController(config)
    window = MainWindow(controller)
    window.show()
    return app.exec_()


if __name__ == "__main__":
    raise SystemExit(main())

