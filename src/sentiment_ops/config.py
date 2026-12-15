from functools import lru_cache
from typing import Annotated

from pydantic import Field, field_validator
from pydantic_settings import BaseSettings, NoDecode, SettingsConfigDict


class Settings(BaseSettings):
    model_config = SettingsConfigDict(env_file=".env", extra="ignore")

    # Where date partitions live: a local path in dev, gs://bucket/prefix in the cloud.
    data_root: str = "data"

    # Counter-Strike 2, Helldivers 2, Rust, Path of Exile 2, Battlefield 2042, Cyberpunk 2077,
    # Baldur's Gate 3, Valheim. Picked (2026-12) for a mix of volume and negative-review share,
    # and because the API returns fresh reviews for them (for some games, e.g. Dead by Daylight
    # and PUBG, "newest first" starts weeks in the past).
    steam_app_ids: Annotated[list[int], NoDecode] = Field(
        default=[730, 553850, 252490, 2694490, 1517290, 1091500, 1086940, 892970]
    )
    # Page cap per game per day. It must cover a whole day for the busiest game (CS2 is
    # up to ~3k reviews/day = 30 pages, plus whatever is newer); a day the walk stops inside
    # is not stored.
    steam_max_pages_per_day: int = 60
    steam_request_delay_s: float = 1.0
    # A game-day (or month) fails the completeness check when it has less than this share of
    # Steam's own total and is short by more than `completeness_slack` reviews. 1-3% is
    # normally missing; the slack keeps one or two from failing a game with ~10 a day.
    completeness_min_ratio: float = 0.95
    completeness_slack: int = 5

    mlflow_experiment: str = "steam-sentiment"
    # Days of prepared data a model trains on; the day after the window is the holdout.
    train_window_days: int = 7

    # Retrain triggers (ADR 0004).
    f1_threshold: float = 0.70
    drift_threshold: float = 0.4

    @field_validator("steam_app_ids", mode="before")
    @classmethod
    def _split_ids(cls, v):
        if isinstance(v, str):
            return [int(x) for x in v.split(",") if x.strip()]
        return v


@lru_cache
def get_settings() -> Settings:
    return Settings()
