"""Интеграционные проверки маршрутов Flask через HTTP."""

import time
from http import HTTPStatus

import pytest

from src import app
from src.client import ApiError, Client


def participant(api):
    response = api.post("participant-create", json={
        "timestamp": int(time.time()), "locale": "ru-RU", "platform": "test"})
    assert response.status_code == HTTPStatus.OK
    return response.json()


def test_read_routes(url):
    client = Client(url)
    record = client.create_participant(int(time.time()), "ru-RU", "test")
    identifier = record["identifier"]
    assert client.fetch_participants() == [record]
    assert client.fetch_participants(locale="en-US") == []
    assert client.inspect_participant(identifier) == record
    assert client.fetch_commands(identifier) == []
    assert client.fetch_outputs(identifier) == []
    assert client.fetch_report() == [
        {"locale": "ru-RU", "platform": "test", "content": None}]


def test_legacy_client_can_submit_pending_task(url, app):
    client = Client(url)
    participant = client.create_participant(1, "ru-RU", "test")
    identifier = participant["identifier"]
    data = client.create_command(1, "sample.mp4", identifier, "done", 1,
                                 video="YQ==")
    command = data["command"]
    assert command["state"] == "pending"
    assert data["output"] is None
    local_client = Client(test_client=app.test_client())
    assert local_client.inspect_command(command["identifier"]) == command
    with pytest.raises(ApiError) as error:
        client.create_command(1, "sample.mp4", identifier, "done", 1)
    assert error.value.status == HTTPStatus.BAD_REQUEST


@pytest.mark.parametrize("route", [
    "participant-inspect", "command-inspect", "output-inspect"])
def test_missing_record(api, route):
    assert api.get(f"{route}?identifier=1").status_code == HTTPStatus.NOT_FOUND


def test_input_headers_and_schema(api):
    assert api.post("participant-create", content="{}").status_code == (
        HTTPStatus.UNSUPPORTED_MEDIA_TYPE)
    response = api.get("participant-fetch", headers={"Accept": "*/*"})
    assert response.status_code == HTTPStatus.NOT_ACCEPTABLE
    response = api.get("participant-fetch", headers={"Accept-Language": "ru"})
    assert response.status_code == HTTPStatus.NOT_ACCEPTABLE
    response = api.post("participant-create", content="{",
                        headers={"Content-Type": "application/json"})
    assert response.status_code == HTTPStatus.BAD_REQUEST
    assert api.post("participant-create", json={}).status_code == (
        HTTPStatus.BAD_REQUEST)
    assert api.get("command-inspect?identifier=hello").status_code == (
        HTTPStatus.BAD_REQUEST)


@pytest.mark.parametrize("content, video", [
    ("sample.txt", "YQ=="), ("sample.mp4", None), ("sample.mp4", "!!!!")])
def test_invalid_video(api, content, video):
    identifier = participant(api)["identifier"]
    response = api.post("command-create", json={
        "timestamp": 1, "participant": identifier, "content": content,
        "video": video})
    assert response.status_code == HTTPStatus.BAD_REQUEST
    assert api.get(f"command-fetch/{identifier}").json() == []


def test_decoded_video_limit(api, monkeypatch):
    monkeypatch.setattr(app, "VIDEO_LIMIT", 1)
    identifier = participant(api)["identifier"]
    response = api.post("command-create", json={
        "timestamp": 1, "participant": identifier,
        "content": "sample.mp4", "video": "YWI="})
    assert response.status_code == HTTPStatus.REQUEST_ENTITY_TOO_LARGE
    assert api.get(f"command-fetch/{identifier}").json() == []


def test_unknown_participant(api):
    response = api.post("command-create", json={
        "timestamp": 1, "participant": 99,
        "content": "sample.mp4", "video": "YQ=="})
    assert response.status_code == HTTPStatus.BAD_REQUEST
    assert response.json()["error"] == "Участник не найден"


def test_invalid_event_ids(api):
    assert api.get("command-events/1").status_code == HTTPStatus.NOT_FOUND
    response = api.get(f"command-events/{2**63}")
    assert response.status_code == HTTPStatus.BAD_REQUEST
