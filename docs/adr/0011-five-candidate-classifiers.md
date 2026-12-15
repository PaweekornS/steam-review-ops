# 0011 — Five candidate classifiers on shared character and word features

**Status:** Accepted (2026-12-15). Replaces the candidate list in ADR 0003; the rest of it stands.

## Context

Training compared only logistic regression and XGBoost. XGBoost lost the first run
(macro F1 0.734 against 0.776) and was slow to fit.

We compared five classifiers on five folds from October to December 2026. Each fold trains on
7 days and tests on the next, as the pipeline does. The data was still missing part of the
Counter-Strike 2 and Path of Exile 2 reviews (ADR 0010), so treat the numbers as a ranking.

| Mean macro F1 | char n-grams | char + word n-grams | Fit time |
|---|---|---|---|
| Logistic regression | 0.771 | **0.780** | 0.7 s |
| SGD (modified Huber) | 0.769 | 0.774 | 0.2 s |
| Linear SVM, calibrated | 0.753 | 0.759 | 1.0 s |
| Random forest | 0.757 | 0.758 | 3.6 s |
| Complement naive Bayes | 0.704 | 0.720 | <0.1 s |
| Always "positive" | 0.438 | | |

## Decision

- Candidates: logistic regression, SGD, calibrated linear SVM, random forest, complement naive
  Bayes. XGBoost is removed.
- All share one TF-IDF feature set, fitted once: `char_wb` 2–5 grams plus word 1–2 grams,
  50k each.
- Classes are balanced with sample weights, the same way for every candidate.
- Every candidate's metrics are logged to MLflow. Only the winner's model is saved and
  registered.

## Consequences

- A saved model is 76 MB, or 270 MB if the random forest wins. Saving all five would cost
  about 600 MB per retrain.
- A losing candidate can be compared in MLflow but not loaded.
- A new candidate needs `sample_weight` and `predict_proba`.
