import pandera.pandas as pa

RawReviews = pa.DataFrameSchema(
    {
        "review_id": pa.Column(str, unique=True),
        "app_id": pa.Column(int),
        "language": pa.Column(str),
        "review": pa.Column(str),
        "voted_up": pa.Column(bool),
        "timestamp_created": pa.Column(int, pa.Check.gt(0)),
        "playtime_at_review": pa.Column(int, pa.Check.ge(0)),
        "steam_purchase": pa.Column(bool),
        "received_for_free": pa.Column(bool),
    },
    strict=True,
    coerce=True,
)
