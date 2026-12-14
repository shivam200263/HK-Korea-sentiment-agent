### HK

| Sample | Method | n | MAE (return, pp) | Directional accuracy (95% CI) |
|---|---|---|---|---|
| all test rows | naive (tomorrow = today) | 200 | 1.805 | n/a |
| all test rows | momentum (last return) | 200 | 2.609 | 56.1% (49.1%–62.9%) |
| all test rows | ridge/logistic, price only | 200 | 1.829 | 49.5% (42.6%–56.4%) |
| all test rows | ridge/logistic, price + sentiment | 200 | 1.829 | 49.5% (42.6%–56.4%) |

40 test days (2026-10-16 to 2026-12-11), 200 ticker-days, 0 with social posts; share of up days 41.3%.

**Verdict:** Sentiment does NOT help: no improvement over price-only features (direction z=0.00). Rows from the same day are correlated across tickers, so the effective sample is smaller than n; social history is only a few days long.

### KR

| Sample | Method | n | MAE (return, pp) | Directional accuracy (95% CI) |
|---|---|---|---|---|
| all test rows | naive (tomorrow = today) | 200 | 2.983 | n/a |
| all test rows | momentum (last return) | 200 | 4.381 | 46.7% (39.9%–53.7%) |
| all test rows | ridge/logistic, price only | 200 | 2.987 | 56.3% (49.3%–63.0%) |
| all test rows | ridge/logistic, price + sentiment | 200 | 2.987 | 56.3% (49.3%–63.0%) |

40 test days (2026-10-19 to 2026-12-11), 200 ticker-days, 0 with social posts; share of up days 50.3%.

**Verdict:** Sentiment does NOT help: no improvement over price-only features (direction z=0.00). Rows from the same day are correlated across tickers, so the effective sample is smaller than n; social history is only a few days long.
