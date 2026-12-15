"""Ошибки запуска CLI и ожидание при пустой очереди."""

import subprocess
from http import HTTPStatus

import pytest

from src import worker
from src.storage import Store

EXPECTED_WAIT_SECONDS = 0.06
STALE_COMMAND = 1


@pytest.mark.parametrize("error", [
    OSError("CLI missing"), subprocess.TimeoutExpired("ffmpeg", 150)])
def test_worker_records_process_failure(api, settings, monkeypatch, error):
    response = api.post("participant-create", json={
        "timestamp": 1, "locale": "ru-RU", "platform": "test"})
    participant = response.raise_for_status().json()["identifier"]
    response = api.post("command-create", json={
        "timestamp": 1, "participant": participant,
        "content": "test.mp4", "video": "YQ=="})
    assert response.status_code == HTTPStatus.OK

    def broken_process(*args, **kwargs):
        raise error

    monkeypatch.setattr(worker.subprocess, "run", broken_process)
    worker.run(settings, once=True)
    output, = api.get("output-fetch/1").json()
    assert output["state"] == "failed"
    assert output["exception"] == str(error)


def test_empty_queue_waits_configured_time(settings, monkeypatch):
    class StopWorkerError(Exception):
        """Прервать цикл после первого ожидания."""

    def stop_after_wait(seconds):
        assert seconds == pytest.approx(EXPECTED_WAIT_SECONDS)
        raise StopWorkerError

    monkeypatch.setattr(worker.time, "sleep", stop_after_wait)
    with pytest.raises(StopWorkerError):
        worker.run(settings)


def test_worker_skips_stale_identifier(settings, monkeypatch):
    batches = iter(([{"identifier": STALE_COMMAND}], []))
    monkeypatch.setattr(
        Store, "unfinished_commands", lambda store: next(batches))

    worker.run(settings, once=True)

    assert not (settings.data_dir / "journal.log").exists()


def test_cli_imports_do_not_start_work(settings):
    from src import converter, demo

    assert callable(converter.main) and callable(demo.main)
    assert not settings.data_dir.exists()
