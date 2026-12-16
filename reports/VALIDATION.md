### HK

| Sample | Method | n | MAE (return, pp) | Directional accuracy (95% CI) |
|---|---|---|---|---|
| all test rows | naive (tomorrow = today) | 70 | 1.608 | n/a |
| all test rows | momentum (last return) | 70 | 2.392 | 52.9% (41.2%–64.3%) |
| all test rows | ridge/logistic, price only | 70 | 1.619 | 52.9% (41.2%–64.3%) |
| all test rows | ridge/logistic, price + sentiment | 70 | 1.667 | 54.4% (42.7%–65.7%) |

14 test days (2026-10-28 to 2026-12-14), 70 ticker-days, 0 with social posts; share of up days 36.8%.

**Verdict:** Sentiment looks slightly better on some metrics but the gain is NOT statistically significant (direction z=0.57). Do not claim sentiment helps. Rows from the same day are correlated across tickers, so the effective sample is smaller than n; social history is only a few days long.

### KR

| Sample | Method | n | MAE (return, pp) | Directional accuracy (95% CI) |
|---|---|---|---|---|
| all test rows | naive (tomorrow = today) | 80 | 3.397 | n/a |
| all test rows | momentum (last return) | 80 | 4.655 | 45.6% (35.0%–56.5%) |
| all test rows | ridge/logistic, price only | 80 | 3.389 | 58.2% (47.2%–68.5%) |
| all test rows | ridge/logistic, price + sentiment | 80 | 3.517 | 51.9% (41.1%–62.6%) |

16 test days (2026-10-20 to 2026-12-14), 80 ticker-days, 0 with social posts; share of up days 41.8%.

**Verdict:** Sentiment does NOT help: no improvement over price-only features (direction z=-1.69). Rows from the same day are correlated across tickers, so the effective sample is smaller than n; social history is only a few days long.
