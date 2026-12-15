"""Проверки очереди, SSE и полученного MP3."""

import asyncio
import json
from http import HTTPStatus

import httpx
import pytest

from src import events
from src.client import Client, HEADERS
from src.storage import Store

FIRST_COMMAND = 1
EXPECTED_SAMPLE_COUNT = 3


async def wait_for_queue(http, count):
    async with asyncio.timeout(10):
        while len(await pending_commands(http)) < count:
            await asyncio.sleep(0.02)


async def pending_commands(http):
    response = await http.get("/core/api/participant-fetch")
    participants = response.raise_for_status().json()
    commands = []
    for item in participants:
        route = f"/core/api/command-fetch/{item['identifier']}"
        commands.extend((await http.get(route)).raise_for_status().json())
    return commands


async def watch_first_command(http, settings, process_queue):
    route = f"/core/api/command-events/{FIRST_COMMAND}"
    async with http.stream("GET", route) as stream:
        assert stream.headers["content-type"].startswith("text/event-stream")
        lines = stream.aiter_lines()
        start = json.loads((await anext(lines)).removeprefix("data: "))
        assert start["command"]["state"] == "pending"
        assert start["output"] is None
        assert await anext(lines) == ""
        assert await anext(lines) == ": keep-alive"
        assert not settings.audio.exists()
        await asyncio.to_thread(process_queue)
        await assert_completion_event(lines)


async def assert_completion_event(lines):
    async for line in lines:
        if not line.startswith("data: "):
            continue
        event = json.loads(line.removeprefix("data: "))
        if event["output"] is None:
            assert event["command"]["state"] == "working"
            continue
        assert event["command"]["state"] == "done"
        assert event["output"]["command"] == FIRST_COMMAND
        return
    pytest.fail("SSE не прислал итоговый статус")


async def convert_three(url, samples, settings, process_queue):
    client = Client(url)
    assert len(samples) == EXPECTED_SAMPLE_COUNT
    async with httpx.AsyncClient(base_url=url, headers=HEADERS) as http:
        async with asyncio.TaskGroup() as group:
            conversions = [group.create_task(
                client.convert(path.name, path.read_bytes()))
                for path in samples]
            await wait_for_queue(http, len(samples))
            await watch_first_command(http, settings, process_queue)
        return [task.result() for task in conversions]


def test_three_conversions(url, samples, settings, worker_once):
    outputs = asyncio.run(convert_three(url, samples, settings, worker_once))
    expected_ids = range(FIRST_COMMAND, FIRST_COMMAND + EXPECTED_SAMPLE_COUNT)
    ids = {output["command"] for output in outputs}
    assert ids == set(expected_ids)
    with httpx.Client(base_url=url) as http:
        assert "Извлечение звука" in http.get("/").text
        results = [download(http, output) for output in outputs]
        assert len(set(results)) == len(samples)
    client = Client(url)
    for output in outputs:
        assert_saved_output(client, output)
    journal = (settings.data_dir / "journal.log").read_text(encoding="utf-8")
    work = [line.split()[1] for line in journal.splitlines()
            if " working" in line]
    assert work == [f"command={identifier}" for identifier in expected_ids]


def download(http, output):
    response = http.get(output["result"])
    assert response.status_code == HTTPStatus.OK
    assert response.headers["content-type"] == "audio/mpeg"
    assert response.content.startswith(b"ID3")
    return response.content


def assert_saved_output(client, output):
    assert output["state"] == "done"
    assert output["exception"] == ""
    command = output["command"]
    assert client.fetch_outputs(command) == [output]
    assert client.inspect_output(output["identifier"]) == output
    assert client.inspect_command(command)["state"] == "done"


async def convert_invalid(url, settings, process_queue):
    async with httpx.AsyncClient(base_url=url, headers=HEADERS) as http:
        async with asyncio.TaskGroup() as group:
            task = group.create_task(Client(url).convert("bad.mp4", b"broken"))
            await wait_for_queue(http, 1)
            store = Store(settings.database)
            identifier, _ = store.claim(FIRST_COMMAND)
            assert store.inspect("command", identifier)["state"] == "working"
            await asyncio.to_thread(process_queue)
        return task.result()


def test_restart_retries_working_and_records_ffmpeg_error(
        url, api, settings, worker_once):
    output = asyncio.run(convert_invalid(url, settings, worker_once))
    assert output["state"] == "failed"
    assert output["result"] == ""
    assert "Cannot extract MP3" in output["exception"]
    assert api.get("command-inspect?identifier=1").json()["state"] == "failed"
    worker_once()
    assert api.get("output-fetch/1").json() == [output]


def test_closed_stream(url, monkeypatch):
    def interrupted(store, snapshot):
        return iter([": keep-alive\n\n"])

    monkeypatch.setattr(events, "status_events", interrupted)
    with pytest.raises(RuntimeError, match="Поток SSE закрыт"):
        asyncio.run(Client(url).convert("sample.mp4", b"video"))
