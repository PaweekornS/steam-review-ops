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
    # ~2k reviews/day = 20 pages); a truncated day keeps only its latest hours, which skews
    # the language mix by time zone and shows up as false drift.
    steam_max_pages_per_day: int = 25
    steam_request_delay_s: float = 1.0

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
