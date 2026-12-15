"""Steam sentiment pipeline DAGs. Orchestration only; logic lives in sentiment_ops.

steam_daily     one run per day (logical date = the day processed). Ingest → verify →
                prepare → monitor (champion F1 + Evidently drift) → branch → train/promote
                → publish what the API serves.
                max_active_runs=1 because each day depends on the champion left by the
                previous one. Replay history with an Airflow backfill (see docs/runbook.md).
steam_backfill  manual: fetch a date range with one API walk per game (mapped task), verify
                it against Steam's totals and prepare it, so a replay of steam_daily reads
                from storage (ADR 0002, 0010).
"""

from datetime import timedelta

import pendulum
from airflow.sdk import CronDataIntervalTimetable, Param, dag, task

VENV_PYTHON = "/opt/sentiment/bin/python"
DEFAULT_ARGS = {"retries": 2, "retry_delay": timedelta(minutes=2)}


@task.external_python(python=VENV_PYTHON, expect_airflow=False, task_id="ingest")
def ingest_day(day: str) -> int:
    """Fetch the day for games that don't have it yet (a prior backfill may have)."""
    import logging
    from datetime import date

    from sentiment_ops.config import get_settings
    from sentiment_ops.pipeline import ingest

    logging.basicConfig(level=logging.INFO)
    d = date.fromisoformat(day)
    return ingest(get_settings(), d, d, skip_existing=True).get(d, 0)


@task.external_python(python=VENV_PYTHON, expect_airflow=False, task_id="verify")
def verify_range(first: str, last: str) -> None:
    """Fail unless every game has every day and the counts match Steam's own totals."""
    import logging
    from datetime import date

    from sentiment_ops.completeness import verify_days
    from sentiment_ops.config import get_settings
    from sentiment_ops.pipeline import days_between

    logging.basicConfig(level=logging.INFO)
    verify_days(get_settings(), days_between(date.fromisoformat(first),
                                             date.fromisoformat(last)))


@task.external_python(python=VENV_PYTHON, expect_airflow=False, task_id="prepare")
def prepare_day(day: str) -> None:
    from datetime import date

    from sentiment_ops.config import get_settings
    from sentiment_ops.pipeline import prepare_days

    prepare_days(get_settings(), [date.fromisoformat(day)])


@task.external_python(python=VENV_PYTHON, expect_airflow=False, task_id="monitor")
def monitor(day: str) -> dict:
    import logging
    from datetime import date

    from sentiment_ops.config import get_settings
    from sentiment_ops.pipeline import monitor_day

    logging.basicConfig(level=logging.INFO)
    result = monitor_day(get_settings(), date.fromisoformat(day))
    if result is None:
        return {"retrain": True, "reasons": ["no champion yet"]}
    return result.to_dict()


@task.branch(task_id="decide")
def decide(monitoring: dict) -> str:
    return "train" if monitoring["retrain"] else "keep_champion"


@task.external_python(python=VENV_PYTHON, expect_airflow=False, task_id="train")
def train(day: str) -> dict:
    import logging
    from dataclasses import asdict
    from datetime import date

    from sentiment_ops.config import get_settings
    from sentiment_ops.pipeline import train_on_window

    logging.basicConfig(level=logging.INFO)
    return asdict(train_on_window(get_settings(), date.fromisoformat(day)))


@task(task_id="keep_champion")
def keep_champion() -> None:
    """No retrain needed: the champion stays."""


@task.external_python(python=VENV_PYTHON, expect_airflow=False, task_id="publish",
                      trigger_rule="none_failed_min_one_success")
def publish_release() -> None:
    """Runs after either branch: the day's monitoring is new even when the champion is not."""
    import logging

    from sentiment_ops.config import get_settings
    from sentiment_ops.publish import publish

    logging.basicConfig(level=logging.INFO)
    publish(get_settings())


@dag(
    dag_id="steam_daily",
    # Not "@daily": Airflow 3 gives that an empty interval starting at the run time, so the
    # midnight run would process the day that has just begun.
    schedule=CronDataIntervalTimetable("@daily", timezone="UTC"),
    start_date=pendulum.datetime(2026, 9, 1, tz="UTC"),
    catchup=False,
    max_active_runs=1,
    default_args=DEFAULT_ARGS,
    tags=["sentiment"],
)
def steam_daily():
    # A run fires at the end of its interval; the interval's start is the day to process.
    day = "{{ data_interval_start | ds }}"
    i = ingest_day(day)
    p = prepare_day(day)
    m = monitor(day)
    i >> verify_range(day, day) >> p >> m
    decide(m) >> [train(day), keep_champion()] >> publish_release()


@task.external_python(python=VENV_PYTHON, expect_airflow=False, task_id="list_games")
def list_games() -> list[int]:
    from sentiment_ops.config import get_settings

    return get_settings().steam_app_ids


@task.external_python(python=VENV_PYTHON, expect_airflow=False, task_id="ingest_game",
                      max_active_tis_per_dag=1, retries=5)
def ingest_game(app_id: int, first: str, last: str, overwrite: bool) -> int:
    """One game, one walk. Days are written as they complete, so a retry resumes cheaply.
    One game at a time (max_active_tis_per_dag=1) keeps the API request rate polite."""
    import logging
    from datetime import date

    from sentiment_ops.config import get_settings
    from sentiment_ops.pipeline import ingest

    logging.basicConfig(level=logging.INFO)
    counts = ingest(get_settings(), date.fromisoformat(first), date.fromisoformat(last),
                    skip_existing=not overwrite, app_ids=[app_id])
    return sum(counts.values())


@task.external_python(python=VENV_PYTHON, expect_airflow=False, task_id="prepare_range")
def prepare_range(first: str, last: str) -> None:
    from datetime import date

    from sentiment_ops.config import get_settings
    from sentiment_ops.pipeline import days_between, prepare_days

    prepare_days(get_settings(), days_between(date.fromisoformat(first),
                                              date.fromisoformat(last)))


@dag(
    dag_id="steam_backfill",
    schedule=None,
    start_date=pendulum.datetime(2026, 1, 1, tz="UTC"),
    catchup=False,
    params={
        "first": Param("2026-09-01", type="string", format="date"),
        "last": Param("2026-12-12", type="string", format="date"),
        "overwrite": Param(False, type="boolean",
                           description="Refetch days that already have a raw partition"),
    },
    render_template_as_native_obj=True,
    tags=["sentiment"],
)
def steam_backfill():
    first, last = "{{ params.first }}", "{{ params.last }}"
    fetched = ingest_game.partial(
        first=first, last=last, overwrite="{{ params.overwrite }}"
    ).expand(app_id=list_games())
    fetched >> verify_range(first, last) >> prepare_range(first, last)


steam_daily()
steam_backfill()
