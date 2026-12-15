# 0003 — Classical TF-IDF char n-gram models

**Status:** Accepted (2026-12-13); candidates and features revised by ADR 0011

## Context

Training runs inside the Airflow DAG on a laptop / small VM with no GPU. Reviews are
multilingual, including languages without spaces (Thai, Chinese, Japanese). Model
quality is not the focus of the project.

## Decision

`TfidfVectorizer(analyzer="char_wb", ngram_range=(2, 5))` feeding
LogisticRegression (class-weighted) and XGBoost. Primary metric: macro F1.

## Consequences

- Trains in minutes on CPU; small image; fast Cloud Run start.
- Char n-grams work across scripts without per-language tokenizers.
- Accuracy is below a transformer. Accepted.
