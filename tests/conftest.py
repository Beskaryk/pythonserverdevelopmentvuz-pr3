"""Настоящий HTTP-сервер и отдельная база на каждый тест."""

import subprocess
import sys
from pathlib import Path
from threading import Thread

import httpx
import pytest
from werkzeug.serving import make_server

from src.app import create_app
from src.client import HEADERS
from src.settings import load_settings

ROOT = Path(__file__).resolve().parents[1]


def run_module(name, *args):
    return subprocess.run([sys.executable, "-m", name, *args],
                          cwd=ROOT, timeout=30, check=True)


@pytest.fixture
def settings(tmp_path, monkeypatch):
    path = tmp_path / "config.toml"
    path.write_text('data_dir = "data"\npoll_minutes = 0.001\n',
                    encoding="utf-8")
    monkeypatch.setenv("PR3_CONFIG", str(path))
    return load_settings()


@pytest.fixture
def app(settings):
    return create_app()


@pytest.fixture
def url(app):
    server = make_server("127.0.0.1", 0, app, threaded=True)
    thread = Thread(target=server.serve_forever)
    thread.start()
    try:
        yield f"http://127.0.0.1:{server.server_port}"
    finally:
        server.shutdown()
        thread.join()
        server.server_close()


@pytest.fixture
def api(url):
    with httpx.Client(base_url=url + "/core/api/", headers=HEADERS) as http:
        yield http


@pytest.fixture
def samples(settings):
    run_module("src.demo")
    return sorted((settings.data_dir / "examples").glob("*.mp4"))


@pytest.fixture
def worker_once():
    def process_queue():
        return run_module("src.worker", "--once")
    return process_queue
