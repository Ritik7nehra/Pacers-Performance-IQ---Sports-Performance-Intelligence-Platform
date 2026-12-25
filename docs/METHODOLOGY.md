# Methodology

All parameters live in [`config/settings.yaml`](../config/settings.yaml).

## 0. Cleaning

The pipeline starts from imperfect synthetic exports. Values with one safe meaning are standardised; rows that
cannot be tied to a real athlete, game and day are rejected; the latest version of each record is kept. Nothing
is filled in or estimated. Rules and counts: [data flow](DATA_FLOW.md).

## 1. Timing rule

A row dated *D* describes what staff know on the **morning of D**. Wellness and jump tests are collected that
morning. Training and games on D have not happened, so load features end at D-1.

## 2. Personal baselines

For each athlete and measure, a robust z-score against earlier observations only:

```text
z = (x - median(history)) / (1.4826 × MAD(history))
```

- Wellness and load: the previous 28 days, at least 10 values.
- Jump height and RSI-mod: the previous 12 **test days**, at least 6 tests.
- If the MAD is zero, the standard deviation is used; a change from a perfectly flat baseline is reported as ±10.
- An athlete has no score until 10 complete wellness surveys exist.

A jump result stays visible for 7 days and then expires.

## 3. Readiness score

Each factor becomes a one-sided *concern*: only the unhelpful direction counts (less sleep, more fatigue, lower
jump). Concerns are capped at 6, and load has a 0.5 dead band.

```text
score = 100 - 19 × Σ weight × concern          (clipped to 0-100)
Normal ≥ 80 > Monitor ≥ 69 > Discuss
```

Weights: jump height 0.25; sleep, fatigue, soreness, RSI-mod and load 0.15 each. A factor that was not measured
adds nothing, and *data confidence* says how much was available.

The two constants (19 points per unit, Discuss below 69) were set on the tuning seasons so that "below 80" flags
about 10% of athlete-days. The weights are a transparent starting judgement, not fitted values.

## 4. Test-change rule

For a new session mean *x*, with the previous *n* ≤ 8 sessions (at least 3, no older than 200 days):

```text
threshold = max( t(0.95, n-1) × s × sqrt(1 + 1/n),  0.2 × SD )
s         = max( SD of previous session means,  typical error of a session mean )
```

This is a 90% prediction interval for one more result from the same athlete. The floor on *s* stops an unusually
tight run of sessions making ordinary noise look real. For timed tests, lower is better.

## 5. Alert evaluation

- **Truth:** days on which the simulator deliberately worsened an athlete's sleep, fatigue and soreness (2.7% of
  days).
- **Split:** 20 tuning seasons set thresholds and fit reference models; 40 other seasons give every reported number.
- **Comparison:** all methods at the same alert budget; average precision for ranking quality; 95% intervals from
  bootstrapping whole seasons.
- **References:** team-wide cutoffs, largest single deviation, isolation forest and a logistic regression that is
  given labels. The last is an upper reference, not a deployable option.

Run with `python -m src.analytics.alert_evaluation`.

## 6. Statistics

| Question | Method |
|---|---|
| Is a test repeatable? | ICC(2,1) and ICC(3,1) from a sessions × trials table; SEM = between-session SD × √(1 − ICC); MDC95 = 1.96 × √2 × SEM |
| Can the methods find planted effects? | Mixed models with a random athlete intercept, repeated over 40 seasons to check interval coverage |
| Within an athlete or between athletes? | Readiness split into athlete mean and deviation from it, both in one mixed model |
| Per-athlete correlations | Spearman with Benjamini-Hochberg correction |
| Is one season enough? | Fisher z sample size for the implied correlation |

The ICC here is **trial-to-trial within a session**. Day-to-day reliability needs a test-retest design.

## 7. Forecasting

Next-morning fatigue, predicted from information available the night before. Five walk-forward folds split by date,
so training data always precede test data. Ridge, random forest and gradient boosting are compared with the
athlete's own 28-day median and with yesterday's value; the gain over the median has a bootstrap interval.

## 8. Two implementations

The daily score is written twice: in pandas (`src/feature_engineering.py`) and in SQL (`dbt/models`). The dbt test
`assert_matches_python_pipeline` fails on any athlete-day where status, factor, confidence, score or z-scores
differ. It implements the weighted mean only.
