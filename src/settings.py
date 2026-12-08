"""Настройки API и фонового процесса."""

import os
import tomllib
from dataclasses import dataclass
from datetime import datetime, timezone
from pathlib import Path

DEFAULT_CONFIG = Path(__file__).resolve().parents[1] / "config.toml"
SECONDS_PER_MINUTE = 60


@dataclass(frozen=True)
class Settings:
    data_dir: Path
    poll_seconds: float

    @property
    def database(self):
        return self.data_dir / "audio.sqlite3"

    @property
    def audio(self):
        return self.data_dir / "audio"

    def journal(self, message):
        moment = datetime.now(timezone.utc).isoformat(timespec="seconds")
        path = self.data_dir / "journal.log"
        with path.open("a", encoding="utf-8") as log:
            log.write(f"{moment} {message}\n")


def load_settings():
    path = Path(os.environ.get("PR3_CONFIG", DEFAULT_CONFIG)).resolve()
    values = tomllib.loads(path.read_text(encoding="utf-8"))
    data_dir = path.parent / values["data_dir"]
    seconds = values["poll_minutes"] * SECONDS_PER_MINUTE
    return Settings(data_dir, seconds)
