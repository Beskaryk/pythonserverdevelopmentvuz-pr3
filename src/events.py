"""Поток статусов задачи в формате Server-Sent Events."""

import json
import time
from http import HTTPStatus

from flask import Response, current_app, jsonify
from pydantic import ValidationError

from .schemas import IdentifierQuery
from .storage import RecordNotFoundError

UPDATE_INTERVAL = 0.25


def command_events(identifier):
    store = current_app.config["STORE"]
    try:
        IdentifierQuery(identifier=identifier)
        snapshot = store.status(identifier)
    except ValidationError:
        return jsonify(error="Неверный ID задачи"), HTTPStatus.BAD_REQUEST
    except RecordNotFoundError as exception:
        return jsonify(error=str(exception)), HTTPStatus.NOT_FOUND
    return Response(
        status_events(store, snapshot), mimetype="text/event-stream",
        headers={"Cache-Control": "no-cache", "X-Accel-Buffering": "no"})


def status_events(store, snapshot):
    command = snapshot["command"]
    identifier = command["identifier"]
    previous = None
    while True:
        state = snapshot["command"]["state"]
        if state != previous:
            yield f"data: {json.dumps(snapshot)}\n\n"
            previous = state
        else:
            yield ": keep-alive\n\n"
        if snapshot["output"] is not None:
            return
        time.sleep(UPDATE_INTERVAL)
        snapshot = store.status(identifier)
