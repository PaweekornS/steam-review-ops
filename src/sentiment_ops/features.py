"""Turn raw reviews into model-ready rows."""

import re

import pandas as pd

_URL = re.compile(r"https?://\S+")
_BBCODE = re.compile(r"\[/?[a-z0-9*]+(=[^\]]*)?\]", re.IGNORECASE)
_SPACE = re.compile(r"\s+")

MIN_CHARS = 3


def clean_text(text: str) -> str:
    text = _URL.sub(" ", text)
    text = _BBCODE.sub(" ", text)  # Steam reviews use BBCode: [b], [spoiler], [url=...]
    return _SPACE.sub(" ", text).strip()


def prepare(raw: pd.DataFrame) -> pd.DataFrame:
    """Clean text, drop empty/too-short reviews, keep columns used downstream."""
    raw = raw.drop_duplicates("review_id")
    out = raw.assign(text=raw["review"].map(clean_text), label=raw["voted_up"].astype(int))
    out = out[out["text"].str.len() >= MIN_CHARS]
    return out[["review_id", "app_id", "language", "timestamp_created", "text", "label"]]
