"""Клиент HTTP API и асинхронное ожидание через SSE."""

import asyncio
import json
import time
from base64 import b64encode
from http import HTTPStatus

import httpx
import requests

API = "/core/api/"
HEADERS = {"Accept": "application/json", "Accept-Language": "en"}
WAIT_TIMEOUT = 180


class ApiError(Exception):
    """Ошибка HTTP API."""

    def __init__(self, status, message):
        super().__init__(message)
        self.status = status


class Client:
    """Вызовы функций слоя данных через HTTP."""

    def __init__(self, base_url="http://127.0.0.1:5000", test_client=None,
                 session=None, *, timeout=WAIT_TIMEOUT):
        self.base_url = base_url.rstrip("/")
        self.test_client = test_client
        self.timeout = timeout
        self.session = session or requests.Session()

    def create_participant(self, timestamp, locale, platform):
        return self._request("POST", "/core/api/participant-create", body={
            "timestamp": timestamp, "locale": locale, "platform": platform})

    def fetch_participants(self, **filters):
        return self._request("GET", "/core/api/participant-fetch",
                             query=filters)

    def inspect_participant(self, identifier):
        return self._request("GET", "/core/api/participant-inspect",
                             query={"identifier": identifier})

    def create_command(self, timestamp, content, participant, state,
                       enqueued, video=None):
        body = {
            "timestamp": timestamp, "content": content,
            "participant": participant, "state": state,
            "enqueued": enqueued}
        if video is not None:
            body["video"] = video
        return self._request("POST", "/core/api/command-create", body=body)

    def fetch_commands(self, participant, **filters):
        return self._request("GET", f"/core/api/command-fetch/{participant}",
                             query=filters)

    def inspect_command(self, identifier):
        return self._request("GET", "/core/api/command-inspect",
                             query={"identifier": identifier})

    def fetch_outputs(self, command, **filters):
        return self._request("GET", f"/core/api/output-fetch/{command}",
                             query=filters)

    def inspect_output(self, identifier):
        return self._request("GET", "/core/api/output-inspect",
                             query={"identifier": identifier})

    def fetch_report(self):
        return self._request("GET", "/core/api/report-fetch")

    def _request(self, method, path, query=None, body=None):
        headers = dict(HEADERS)
        if body is not None:
            headers["Content-Type"] = "application/json"
        if self.test_client is not None:
            response = self.test_client.open(path, method=method,
                                             headers=headers, json=body,
                                             query_string=query)
            return self._answer(response.status_code, response.get_json())
        response = self.session.request(
            method, self.base_url + path, params=query, json=body,
            headers=headers, timeout=5)
        return self._answer(response.status_code, response.json())

    @staticmethod
    def _answer(status, body):
        if status >= HTTPStatus.BAD_REQUEST:
            raise ApiError(status, body.get("error", "ошибка API"))
        return body

    async def convert(self, filename, video, locale="ru-RU"):
        """Вернуть Output с путём MP3 или описанием ошибки конвертации."""
        async with asyncio.timeout(self.timeout):
            async with httpx.AsyncClient(base_url=self.base_url) as http:
                moment = int(time.time())
                participant = await self._create_participant(
                    http, moment, locale)
                command = await self._create_command(
                    http, moment, participant, filename, video)
                return await self._wait_for_output(http, command)

    async def _create_participant(self, http, moment, locale):
        response = await http.post(API + "participant-create", headers=HEADERS,
                                   json={"timestamp": moment,
                                         "locale": locale,
                                         "platform": "python"})
        return response.raise_for_status().json()["identifier"]

    async def _create_command(self, http, moment, participant, filename,
                              video):
        response = await http.post(API + "command-create", headers=HEADERS,
                                   json={"timestamp": moment,
                                         "content": filename,
                                         "participant": participant,
                                         "video": b64encode(video).decode()})
        return response.raise_for_status().json()["command"]["identifier"]

    async def _wait_for_output(self, http, identifier):
        route = f"{API}command-events/{identifier}"
        async with http.stream("GET", route,
                               headers={"Accept": "text/event-stream"}) as sse:
            sse.raise_for_status()
            async for line in sse.aiter_lines():
                if line.startswith("data: "):
                    output = json.loads(line.removeprefix("data: "))["output"]
                    if output is not None:
                        return output
        raise RuntimeError("Поток SSE закрыт до получения результата")
