# Health Check Monitor

Python-сервіс моніторингу зовнішнього API. Періодично перевіряє доступність ендпоінтів, фіксує час відповіді та надсилає алерт у Slack, якщо щось пішло не так.

## Можливості

- Паралельна перевірка ендпоінтів (asyncio + httpx)
- Retry-логіка для тимчасових помилок (timeout, connection error, 5xx)
- Slack-алерти через Incoming Webhook
- Збереження результатів у `health_report.json`
- Історія перевірок у SQLite
- Airflow DAG для запуску кожні 15 хвилин
- Docker-підтримка

## Швидкий старт

```bash
# Клонувати репозиторій
git clone <repo-url>
cd health-monitor

# Створити віртуальне середовище
python3 -m venv venv
source venv/bin/activate

# Встановити залежності
pip install -r requirements.txt

# Налаштувати змінні оточення (опціонально)
cp .env.example .env
# Відредагувати .env — вказати SLACK_WEBHOOK_URL

# Запустити перевірку
python monitor.py
```

## Змінні оточення

| Змінна | Опис | Обов'язкова |
|---|---|---|
| `SLACK_WEBHOOK_URL` | URL Slack Incoming Webhook для алертів | Ні (без неї алерт виводиться в консоль) |

## Конфігурація ендпоінтів

Ендпоінти задаються у файлі `endpoints.json`:

```json
[
  {
    "name": "Users API",
    "url": "https://jsonplaceholder.typicode.com/users",
    "method": "GET",
    "expected_status": 200
  }
]
```

Кожен ендпоінт перевіряється на:
- Відповідність HTTP-статусу (`expected_status`)
- Час відповіді < 2000ms
- Доступність (timeout 5 секунд)

## Результати

Після кожної перевірки:
- `health_report.json` — повний звіт
- `health_history.db` — SQLite з історією перевірок
- Slack-повідомлення або вивід у консоль

### Формат звіту

```json
{
  "checked_at": "2026-03-04T10:00:00",
  "summary": {
    "total": 4,
    "ok": 3,
    "failed": 1
  },
  "results": [...]
}
```

## Airflow DAG

Файл `dags/health_check_dag.py` — готовий DAG для Apache Airflow.

Для підключення:
1. Скопіювати `dags/health_check_dag.py` у директорію DAG-ів Airflow
2. Переконатися, що модулі проекту доступні в `PYTHONPATH`
3. DAG `health_check_monitor` з'явиться з розкладом `*/15 * * * *`

При наявності failed-ендпоінтів задача завершується з помилкою — Airflow може надіслати власне сповіщення.

## Docker

### Передумови

- Docker та Docker Compose встановлені
- Файл `.env` створено (скопіювати з `.env.example`)

### Крок за кроком

```bash
# 1. Створити .env файл з налаштуваннями
cp .env.example .env
# Відредагувати .env — вказати SLACK_WEBHOOK_URL (опціонально)

# 2. Зібрати образ та запустити через docker compose
docker compose up --build

# Або вручну:
docker build -t health-monitor .
docker run --rm --env-file .env health-monitor
```

### Що відбувається при запуску

1. Збирається Docker-образ на базі `python:3.12-slim`
2. Встановлюються залежності з `requirements.txt`
3. Запускається `python monitor.py`
4. Перевіряються всі ендпоінти з `endpoints.json`
5. Результат зберігається у `health_report.json` та SQLite
6. Якщо є SLACK_WEBHOOK_URL — надсилається алерт у Slack
7. Якщо є failed-ендпоінти — контейнер завершується з кодом 1

### Slack-інтеграція в Docker

Щоб отримувати алерти у Slack, додайте webhook URL у `.env`:

```
SLACK_WEBHOOK_URL=https://hooks.slack.com/services/T.../B.../xxx
```

Без цієї змінної алерт буде виведено у stdout контейнера.

## Тести

```bash
pytest tests/ -v
```

## Структура проекту

```
├── models.py           # Pydantic-моделі
├── checker.py          # Async health-check + retry
├── notifier.py         # Slack-алерти
├── storage.py          # SQLite-історія
├── monitor.py          # Точка входу
├── dags/
│   └── health_check_dag.py
├── tests/
│   ├── conftest.py
│   ├── test_models.py
│   ├── test_checker.py
│   ├── test_notifier.py
│   ├── test_storage.py
│   ├── test_integration.py
│   ├── test_e2e.py     # E2E тести з реальним API
│   └── test_dag.py     # Тести Airflow DAG
├── endpoints.json
├── requirements.txt
├── pytest.ini
├── Dockerfile
├── docker-compose.yml
├── .env.example
└── .dockerignore
```

## Стек

- Python 3.9+
- httpx (async HTTP)
- pydantic v2
- aiosqlite
- python-dotenv
- Apache Airflow (DAG)
