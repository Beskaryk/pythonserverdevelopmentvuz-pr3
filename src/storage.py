"""Общая база очереди для Flask и отдельного процесса."""

import sqlite3
from contextlib import closing, contextmanager

COLUMNS = {
    "participant": "identifier, timestamp, locale, platform",
    "command": "identifier, timestamp, content, participant, state, enqueued",
    "output": "identifier, timestamp, result, state, exception, command",
}
SELECTION_WINDOW = 360
SCHEMA = """
CREATE TABLE IF NOT EXISTS participant (
    identifier INTEGER PRIMARY KEY,
    timestamp INTEGER NOT NULL,
    locale TEXT NOT NULL,
    platform TEXT NOT NULL
);
CREATE TABLE IF NOT EXISTS command (
    identifier INTEGER PRIMARY KEY,
    timestamp INTEGER NOT NULL,
    content TEXT NOT NULL,
    participant INTEGER NOT NULL REFERENCES participant(identifier),
    state TEXT NOT NULL,
    enqueued INTEGER NOT NULL,
    video BLOB
);
CREATE TABLE IF NOT EXISTS output (
    identifier INTEGER PRIMARY KEY,
    timestamp INTEGER NOT NULL,
    result TEXT NOT NULL,
    state TEXT NOT NULL,
    exception TEXT NOT NULL,
    command INTEGER NOT NULL UNIQUE REFERENCES command(identifier)
);
CREATE INDEX IF NOT EXISTS command_state ON command(state, identifier);
"""


class RecordNotFoundError(Exception):
    """Запись с заданным идентификатором отсутствует."""


class ValidationError(Exception):
    """Запрос содержит неверные данные."""


class Store:
    """Каждая операция открывает своё подключение SQLite."""

    def __init__(self, path):
        self.path = path
        path.parent.mkdir(parents=True, exist_ok=True)
        with self.connect() as connection:
            connection.executescript(SCHEMA)

    @contextmanager
    def connect(self):
        with closing(sqlite3.connect(self.path, timeout=10)) as connection:
            connection.row_factory = sqlite3.Row
            connection.execute("PRAGMA foreign_keys = ON")
            with connection:
                yield connection

    def _insert(self, connection, table, record):
        columns = ", ".join(record)
        placeholders = ", ".join("?" for _ in record)
        cursor = connection.execute(
            f"INSERT INTO {table} ({columns}) VALUES ({placeholders})",
            tuple(record.values()))
        return cursor.lastrowid

    def fetch(self, table, **filters):
        """Выбрать записи по проверенным именам полей модели."""
        where = " AND ".join(f"{key} = ?" for key in filters)
        with self.connect() as connection:
            rows = connection.execute(
                f"SELECT {COLUMNS[table]} FROM {table} "
                f"WHERE {where or 'TRUE'} ORDER BY identifier",
                tuple(filters.values()))
            return [dict(row) for row in rows]

    def inspect(self, table, identifier):
        records = self.fetch(table, identifier=identifier)
        if not records:
            message = f"{table}: запись {identifier} не найдена"
            raise RecordNotFoundError(message)
        return records[0]

    def create_participant(self, record):
        with self.connect() as connection:
            identifier = self._insert(connection, "participant", record)
        return {"identifier": identifier, **record}

    def create_command(self, body, video, moment):
        record = {"timestamp": body.timestamp, "content": body.content,
                  "participant": body.participant, "state": "pending",
                  "enqueued": moment}
        try:
            with self.connect() as connection:
                identifier = self._insert(connection, "command",
                                          {**record, "video": video})
        except sqlite3.IntegrityError as exception:
            raise ValidationError("Участник не найден") from exception
        return {"identifier": identifier, **record}

    def unfinished_identifiers(self):
        """Получить номера задач для очередного прохода обработчика."""
        with self.connect() as connection:
            rows = connection.execute(
                "SELECT identifier FROM command "
                "WHERE state IN ('pending', 'working') ORDER BY identifier")
            return [row["identifier"] for row in rows]

    def claim(self, identifier):
        """Взять выбранную задачу, если она ещё не завершена."""
        with self.connect() as connection:
            connection.execute("BEGIN IMMEDIATE")
            row = connection.execute(
                "SELECT video FROM command WHERE identifier = ? "
                "AND state IN ('pending', 'working')", (identifier,)).fetchone()
            if row is None:
                return None
            connection.execute(
                "UPDATE command SET state = 'working' WHERE identifier = ?",
                (identifier,))
            return identifier, row["video"]

    def complete(self, identifier, output):
        """Сохранить результат и статус в одной транзакции."""
        with self.connect() as connection:
            record = {**output, "command": identifier}
            self._insert(connection, "output", record)
            connection.execute(
                "UPDATE command SET state = ?, video = NULL "
                "WHERE identifier = ?", (output["state"], identifier))

    def status(self, identifier):
        """Прочитать команду и итог из одного снимка базы."""
        with self.connect() as connection:
            connection.execute("BEGIN")
            row = connection.execute(
                f"SELECT {COLUMNS['command']} FROM command "
                "WHERE identifier = ?", (identifier,)).fetchone()
            if row is None:
                message = f"command: запись {identifier} не найдена"
                raise RecordNotFoundError(message)
            output = connection.execute(
                "SELECT * FROM output WHERE command = ?",
                (identifier,)).fetchone()
            return {"command": dict(row),
                    "output": None if output is None else dict(output)}

    def fetch_report(self, moment):
        with self.connect() as connection:
            return [dict(row) for row in connection.execute(
                "SELECT c.content, p.locale, p.platform FROM participant p "
                "LEFT JOIN command c ON c.participant = p.identifier "
                "WHERE p.timestamp >= ? ORDER BY p.identifier, c.identifier",
                (moment - SELECTION_WINDOW,))]
