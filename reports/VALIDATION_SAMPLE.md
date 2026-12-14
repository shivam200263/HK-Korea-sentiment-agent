### HK (SAMPLE DATA)

| Sample | Method | n | MAE (return, pp) | Directional accuracy (95% CI) |
|---|---|---|---|---|
| all test rows | naive (tomorrow = today) | 280 | 1.377 | n/a |
| all test rows | momentum (last return) | 280 | 2.024 | 45.0% (39.3%–50.9%) |
| all test rows | ridge/logistic, price only | 280 | 1.377 | 49.6% (43.8%–55.5%) |
| all test rows | ridge/logistic, price + sentiment | 280 | 1.410 | 48.6% (42.8%–54.4%) |
| rows with social posts | naive (tomorrow = today) | 33 | 1.785 | n/a |
| rows with social posts | momentum (last return) | 33 | 2.536 | 42.4% (27.2%–59.2%) |
| rows with social posts | ridge/logistic, price only | 33 | 1.824 | 48.5% (32.5%–64.8%) |
| rows with social posts | ridge/logistic, price + sentiment | 33 | 2.074 | 39.4% (24.7%–56.3%) |

56 test days (2026-09-14 to 2026-12-10), 280 ticker-days, 33 with social posts; share of up days 51.1%.

**Verdict:** Sentiment does NOT help: no improvement over price-only features (direction z=-0.37). Rows from the same day are correlated across tickers, so the effective sample is smaller than n; social history is only a few days long.

### KR (SAMPLE DATA)

| Sample | Method | n | MAE (return, pp) | Directional accuracy (95% CI) |
|---|---|---|---|---|
| all test rows | naive (tomorrow = today) | 285 | 1.302 | n/a |
| all test rows | momentum (last return) | 285 | 1.861 | 50.2% (44.4%–55.9%) |
| all test rows | ridge/logistic, price only | 285 | 1.313 | 49.8% (44.1%–55.6%) |
| all test rows | ridge/logistic, price + sentiment | 285 | 1.330 | 49.1% (43.4%–54.9%) |
| rows with social posts | naive (tomorrow = today) | 33 | 1.051 | n/a |
| rows with social posts | momentum (last return) | 33 | 1.496 | 54.5% (38.0%–70.2%) |
| rows with social posts | ridge/logistic, price only | 33 | 1.084 | 42.4% (27.2%–59.2%) |
| rows with social posts | ridge/logistic, price + sentiment | 33 | 1.125 | 45.5% (29.8%–62.0%) |

57 test days (2026-09-14 to 2026-12-10), 285 ticker-days, 33 with social posts; share of up days 50.2%.

**Verdict:** Sentiment does NOT help: no improvement over price-only features (direction z=-0.25). Rows from the same day are correlated across tickers, so the effective sample is smaller than n; social history is only a few days long.
