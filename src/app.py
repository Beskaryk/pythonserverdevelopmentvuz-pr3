"""HTTP API для постановки задач в очередь."""

import time
from base64 import b64decode
from binascii import Error as DecodeError
from http import HTTPStatus

import pydantic
from flask import (Blueprint, Flask, current_app, jsonify, render_template,
                   request, send_from_directory)
from werkzeug.exceptions import BadRequest, RequestEntityTooLarge

from .events import command_events
from .schemas import (CommandCreate, CommandFilters, IdentifierQuery,
                      OutputFilters, ParticipantCreate, ParticipantFilters)
from .settings import load_settings
from .storage import RecordNotFoundError, Store, ValidationError

api = Blueprint("api", __name__, url_prefix="/core/api")
VIDEO_LIMIT = 10 * 1024 * 1024
REQUEST_LIMIT = 14 * 1024 * 1024
JSON = "application/json"


def create_app(settings=None):
    """Настроить Flask и создать таблицы при первом запуске."""
    settings = settings or load_settings()
    app = Flask(__name__, template_folder="../templates")
    app.config.update(MAX_CONTENT_LENGTH=REQUEST_LIMIT, SETTINGS=settings,
                      STORE=Store(settings.database))
    app.register_blueprint(api)
    app.add_url_rule("/", view_func=index)
    app.add_url_rule("/audio/<int:identifier>", view_func=download_audio)
    app.add_url_rule("/core/api/command-events/<int:identifier>",
                     view_func=command_events)
    return app


def index():
    return render_template("index.html")


def download_audio(identifier):
    return send_from_directory(
        current_app.config["SETTINGS"].audio, f"{identifier}.mp3",
        as_attachment=True, download_name="audio.mp3")


@api.before_request
def check_headers():
    if request.method == "POST" and request.mimetype != JSON:
        return error("Content-Type должен быть application/json",
                     HTTPStatus.UNSUPPORTED_MEDIA_TYPE)
    if request.headers.get("Accept") != JSON:
        return error("Accept должен быть application/json",
                     HTTPStatus.NOT_ACCEPTABLE)
    if request.headers.get("Accept-Language") != "en":
        return error("Accept-Language должен быть en",
                     HTTPStatus.NOT_ACCEPTABLE)
    return None


@api.errorhandler(RequestEntityTooLarge)
def large_request(exception):
    return error("Файл слишком большой", HTTPStatus.REQUEST_ENTITY_TOO_LARGE)


@api.errorhandler(RecordNotFoundError)
def not_found(exception):
    return error(str(exception), HTTPStatus.NOT_FOUND)


@api.errorhandler(ValidationError)
@api.errorhandler(BadRequest)
def invalid(exception):
    return error(str(exception), HTTPStatus.BAD_REQUEST)


@api.errorhandler(pydantic.ValidationError)
def schema_invalid(exception):
    return error("Неверные входные данные", HTTPStatus.BAD_REQUEST)


@api.post("/participant-create")
def participant_create():
    body = json_body(ParticipantCreate)
    return jsonify(store().create_participant(body.model_dump()))


@api.get("/participant-fetch")
def participant_fetch():
    return jsonify(store().fetch("participant",
                                 **query_values(ParticipantFilters)))


@api.get("/participant-inspect")
def participant_inspect():
    return jsonify(store().inspect("participant", required_identifier()))


@api.post("/command-create")
def command_create():
    body = json_body(CommandCreate)
    video = decode_video(body)
    command = store().create_command(body, video, int(time.time()))
    settings = current_app.config["SETTINGS"]
    settings.journal(f"command={command['identifier']} pending")
    return jsonify({"command": command, "output": None})


def decode_video(body):
    if not body.video or not body.content.lower().endswith(".mp4"):
        raise ValidationError("Нужен MP4-файл в поле video")
    try:
        video = b64decode(body.video, validate=True)
    except (DecodeError, ValueError) as exception:
        raise ValidationError("Некорректный Base64") from exception
    if len(video) > VIDEO_LIMIT:
        raise RequestEntityTooLarge()
    return video


@api.get("/command-fetch/<int:participant>")
def command_fetch(participant):
    filters = query_values(CommandFilters)
    filters["participant"] = IdentifierQuery(identifier=participant).identifier
    return jsonify(store().fetch("command", **filters))


@api.get("/command-inspect")
def command_inspect():
    return jsonify(store().inspect("command", required_identifier()))


@api.get("/output-fetch/<int:command>")
def output_fetch(command):
    filters = query_values(OutputFilters)
    filters["command"] = IdentifierQuery(identifier=command).identifier
    return jsonify(store().fetch("output", **filters))


@api.get("/output-inspect")
def output_inspect():
    return jsonify(store().inspect("output", required_identifier()))


@api.get("/report-fetch")
def report_fetch():
    return jsonify(store().fetch_report(int(time.time())))


def store():
    return current_app.config["STORE"]


def json_body(model):
    return model.model_validate(request.get_json())


def query_values(model):
    values = model.model_validate(request.args.to_dict())
    return values.model_dump(exclude_none=True)


def required_identifier():
    return IdentifierQuery.model_validate(request.args.to_dict()).identifier


def error(message, status):
    return jsonify({"error": message}), status
