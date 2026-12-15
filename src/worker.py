"""Последовательная обработка задач в отдельном процессе."""

import argparse
import subprocess
import sys
import time

from .settings import load_settings
from .storage import Store

CONVERSION_TIMEOUT = 150


def convert_job(settings, identifier, video):
    """Передать MP4 на стандартный ввод CLI и сохранить итог."""
    url = f"/audio/{identifier}"
    output = {"state": "done", "result": url, "exception": ""}
    try:
        subprocess.run(
            [sys.executable, "-m", "src.converter", "--output",
             str(settings.audio / f"{identifier}.mp3")],
            input=video, capture_output=True, check=True,
            timeout=CONVERSION_TIMEOUT)
    except subprocess.CalledProcessError as error:
        output = {"state": "failed", "result": "",
                  "exception": error.stderr.decode("utf-8", errors="replace")
                  .strip()}
    except (OSError, subprocess.TimeoutExpired) as error:
        output = {"state": "failed", "result": "", "exception": str(error)}
    return {**output, "timestamp": int(time.time())}


def run_job(settings, store, job):
    identifier, video = job
    settings.journal(f"command={identifier} working")
    result = convert_job(settings, identifier, video)
    store.complete(identifier, result)
    state = result["state"]
    settings.journal(f"command={identifier} {state} {result['exception']}")


def run(settings, once=False):
    """Обрабатывать очередь и ждать N минут, если она пуста."""
    store = Store(settings.database)
    while True:
        identifiers = store.unfinished_identifiers()
        if identifiers:
            for identifier in identifiers:
                job = store.claim(identifier)
                if job is not None:
                    run_job(settings, store, job)
        elif once:
            return
        else:
            time.sleep(settings.poll_seconds)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--once", action="store_true",
                        help="Обработать очередь до опустошения и выйти")
    run(load_settings(), once=parser.parse_args().once)


if __name__ == "__main__":
    main()
