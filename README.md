# Практическая работа №3 · вариант 5

**Тема:** веб-приложение с HTTP API для асинхронного извлечения звука
в формате MP3 из файлов MP4.

ПР №3 продолжает ПР №2: маршруты HTTP API, поля записей и CLI-конвертер
сохранены. SQLite хранит очередь, которую используют два процесса.
Flask сохраняет MP4 и задачу в этой базе. Во внешнем цикле обработчик
получает список задач со статусом `pending` или `working`. Во внутреннем
цикле он проходит по этому списку по порядку, помечает очередную задачу
как `working` и передаёт её MP4 на стандартный ввод CLI из ПР №2.
CLI запускает FFmpeg.
Процесс сохраняет результат и меняет статус в одной транзакции.
После прерывания процесса задача в статусе `working` выполняется заново.

## Запуск

Нужен Python 3.11 или новее. Из корня репозитория в PowerShell:

```powershell
.\run.bat setup
.\run.bat samples
.\run.bat web
```

Во втором терминале запусти один обработчик для этой базы:

```powershell
.\run.bat worker
```

Открой http://127.0.0.1:5000/ и по очереди отправь три файла
`sample-1.mp4`, `sample-2.mp4` и `sample-3.mp4` из `data/examples/`.
В файлах записаны разные тоны (440, 550 и 660 Гц). Скачай три результата.

Чтобы показать отложенное выполнение, отправь файл до запуска обработчика.
Ответ будет содержать `state: "pending"` и `output: null`.
После запуска обработчика появится результат. Команда
`.\run.bat worker --once` обработает очередь до опустошения и завершится.

## Настройки и данные

В `config.toml` параметр `poll_minutes` задаёт N минут ожидания
при пустой очереди, а `data_dir` — папку данных относительно файла настроек.
Переменная окружения `PR3_CONFIG` задаёт путь к другому TOML-файлу.
API и обработчик читают один файл настроек. По умолчанию:

- `data/audio.sqlite3` хранит таблицы `participant`, `command`, `output`.
  Байтам загруженного MP4 соответствует поле `command.video`.
  После завершения задачи это поле очищается.
- `data/audio/` хранит готовые MP3. `output.result` — путь для скачивания.
- `data/journal.log` хранит время и переходы
  `pending → working → done` или `pending → working → failed`.
  В последнем случае причина есть и в поле `output.exception`.

## HTTP API

JSON-запросы используют заголовки `Accept: application/json` и
`Accept-Language: en`. Для POST добавляется `Content-Type: application/json`.

| Метод и путь | Назначение |
|---|---|
| `POST /core/api/participant-create` | Создать участника из `timestamp`, `locale`, `platform` |
| `GET /core/api/participant-fetch` | Список участников |
| `GET /core/api/participant-inspect?identifier=1` | Участник по ID |
| `POST /core/api/command-create` | Сохранить задачу |
| `GET /core/api/command-fetch/1` | Задачи участника №1 |
| `GET /core/api/command-inspect?identifier=1` | Задача по ID |
| `GET /core/api/output-fetch/1` | Результаты задачи №1 |
| `GET /core/api/output-inspect?identifier=1` | Результат по ID |
| `GET /core/api/report-fetch` | Участники за последние 360 секунд и их задачи |
| `GET /audio/1` | Скачать MP3 задачи №1 |
| `GET /` | Форма загрузки |

Для создания задачи отправь `timestamp` (время в Unix-секундах),
`participant` (ID участника), `content` (имя MP4) и `video` (Base64
содержимого, до 10 МиБ перед кодированием). Сервер назначает статус и
время постановки в очередь. Ответ HTTP 200 содержит
`{"command": {…}, "output": null}`.

## Клиент HTTP API (этап 2)

`Client` сохраняет синхронные методы из ПР №2. Имена методов
соответствуют маршрутам HTTP API. Например, `fetch_commands(participant)`
возвращает задачи участника, а `inspect_output(identifier)` читает итог.
Для ошибок HTTP эти методы поднимают `ApiError` с полем `status`.
Аргумент `base_url` задаёт адрес Flask.

`GET /core/api/command-events/<id>` возвращает поток `text/event-stream`.
Первое событие содержит текущий статус, следующие приходят при изменениях.
Завершающее событие содержит `output` с адресом MP3 или причиной ошибки.
Браузер открывает поток через `EventSource`. Подключение к SSE после
завершения задачи позволяет получить итог сразу, если известен ID задачи.

Метод `Client.convert(filename, video, locale="ru-RU")` регистрирует
участника, отправляет MP4 и асинхронно ждёт итог до 180 секунд
(настраивается аргументом `timeout` клиента). Из корня проекта в Python:

```python
import asyncio
from pathlib import Path
from src.client import Client

file = Path("data/examples/sample-1.mp4")
output = asyncio.run(Client().convert(file.name, file.read_bytes()))
print(output)
```

## Интеграционные тесты (этап 3)

```powershell
.\run.bat test
```

Команда запускает pytest под coverage с учётом ветвей и объединяет данные
основного процесса, процесса очереди и CLI. Порог покрытия кода из `src/`
задан в `.coveragerc`. Команда завершится ошибкой, если покрытие ниже 100%.

Тесты поднимают реальный HTTP-сервер с временной SQLite. Через
`await Client.convert(...)` они отправляют три разных MP4, ждут результаты
через SSE и скачивают MP3. Дополнительно проверяются повтор задачи в
`working`, ошибки FFmpeg и запросов, а также разрыв SSE.

Детальный HTML-отчёт можно собрать после тестов:

```powershell
.\.venv\Scripts\python.exe -m coverage html
```

## Что показать на защите

1. Запусти Flask, отправь один MP4 и покажи в ответе API `pending`.
   На остановленном обработчике запись в `output` отсутствует.
2. Запусти обработчик. Покажи результат в браузере, скачай MP3 и повтори
   с двумя другими примерами. В инструментах разработчика открой запрос
   `command-events/<id>` и покажи SSE. У быстрой задачи промежуточный
   статус `working` может пройти между чтениями базы.
3. Открой `data/journal.log` и покажи таблицы в `data/audio.sqlite3`.
   Для просмотра из терминала при наличии утилиты SQLite:

   ```powershell
   sqlite3 -header -column data/audio.sqlite3 "SELECT identifier, content, state FROM command; SELECT command, state, result FROM output;"
   ```

4. Запусти `.\run.bat test` и покажи строку `TOTAL` в отчёте coverage.
