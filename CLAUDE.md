# Health Check Monitor

## Stack
- Python 3.12+
- httpx (async HTTP client)
- pydantic v2 (data validation)
- asyncio (parallel execution)
- aiosqlite (async SQLite)
- python-dotenv (env variables)

## Conventions
- All HTTP requests are async (httpx.AsyncClient)
- Logging via `logging` module, not print()
- Pydantic models for all data structures
- Commit messages: `type: description` (feat, fix, docs, init)

## Commands
- Run tests: `pytest tests/ -v`
- Run monitor: `python monitor.py`
- Install deps: `pip install -r requirements.txt`

## Project structure
- `models.py` — pydantic models and config loader
- `checker.py` — async health-check logic with retry
- `notifier.py` — Slack alert formatting and sending
- `storage.py` — SQLite history storage
- `monitor.py` — entry point
- `dags/health_check_dag.py` — Airflow DAG
