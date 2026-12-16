# HK and Korea Sentiment Agent

A Python pipeline for CrowdWisdomTrading that scores crowd sentiment for 5 Hong Kong (HKEX) and 5 Korean (KRX) stocks and predicts each stock's next-trading-day (n+1) price. It combines two sentiment sources, Exa news and public social posts scraped with Apify (two different sites per exchange), classifies them with Gemini, aligns them to daily price bars without look-ahead, computes support/resistance levels, and evaluates a ridge/logistic model with expanding-window walk-forward validation against two baselines. It writes one static HTML report and one JSON file per exchange.

## Setup (reviewer)

```bash
git clone <this repo> && cd <repo>
python -m venv .venv && source .venv/bin/activate
pip install -r requirements.txt
python run.py --exchange HK --days 10      # no keys: runs on data/sample and labels reports SAMPLE
```

For a live run, copy `.env.example` to `.env` and fill in the three variables, or export them:

| Variable | Used for |
|---|---|
| `APIFY_TOKEN` | Apify social scrapers |
| `EXA_API_KEY` | Exa news search |
| `GEMINI_API_KEY` | Gemini sentiment classification (free tier) |

Then edit `config.yaml`: replace each `TODO_SET_..._ACTOR_ID` with the real actor ID and check that `run_input` and `field_map` match that actor's input/output schema. Then:

```bash
python run.py --exchange HK --days 10
python run.py --exchange KR --days 10
```

If any key is missing, the run uses `data/sample/` and writes `reports/*_SAMPLE.*` with a SAMPLE DATA banner. Sample data is synthetic and is never presented as live. `--require-live` makes the run fail instead of falling back.

**No laptop?** In GitHub: Settings > Secrets and variables > Actions, add the three secrets; Settings > Actions > General > Workflow permissions > Read and write. Then Actions tab > "Run pipeline" > Run workflow. It runs the pipeline and commits `data/live/`, `reports/` and this README's validation table back to the repo.

## Outputs

- `reports/HK.html`, `reports/KR.html`: ranked table (mentions, then sentiment, then direction), sentiment bars, price charts with support/resistance, validation table. Open the file in a browser.
- `reports/HK.json`, `reports/KR.json`: per ticker: ticker, asset name, current price, sentiment, direction, position, support, resistance (20-day and pivot, plus crowd-mentioned), n+1 prediction.
- `data/live/`: collected prices, classified posts and news (history accumulates across runs).

## Sources and actor IDs

| Exchange | Source | Type | Apify actor ID | Exa / other token name |
|---|---|---|---|---|
| HK | LIHKG | social | _set in `config.yaml`_ | `APIFY_TOKEN` |
| HK | AAStocks forum | social | _set in `config.yaml`_ | `APIFY_TOKEN` |
| KR | Naver Finance discussion boards | social | _set in `config.yaml`_ | `APIFY_TOKEN` |
| KR | Public Telegram channels | social | _set in `config.yaml`_ | `APIFY_TOKEN` |
| Both | Exa news search (`/search`, category news) | news | n/a | `EXA_API_KEY` |
| Both | yfinance daily bars (about 2 years) | prices | n/a | none |
| Both | Gemini (`gemini-2.0-flash`) | classifier | n/a | `GEMINI_API_KEY` |

## Field limitations

Every post is stored with: UTC timestamp, text, likes, reposts, views, author handle, author follower count. Where a site does not provide a field it is stored as `null` (never 0). Expected availability, to be verified against the chosen actors' output:

| Source | likes | reposts | views | author followers |
|---|---|---|---|---|
| LIHKG | yes (likes) | null | null | null |
| AAStocks forum | yes | null | yes | null |
| Naver Finance boards | yes (agree votes) | null | yes | null |
| Telegram channels | null | yes (forwards) | yes | yes (channel subscribers) |

Mapping is set per source in `config.yaml` (`field_map`). Only public posts are collected; only the author handle and follower count are kept as author data.

## Method

- **Alignment:** a post or article is attached to the first daily bar whose close (HKEX 16:00 HKT, KRX 15:30 KST) it precedes. Anything after the last close is only used for the live prediction.
- **Sentiment:** Gemini returns per item: sentiment (-1 to 1), direction (up/down/neutral), position (long/short/none), price levels mentioned, language.
- **Levels:** support/resistance = rolling 20-day low/high; pivot S1/R1 from the last bar. Crowd levels = median of mentioned levels within 25% of price; marked "agrees" if within 3% of the computed level.
- **Model:** ridge regression (next-day return) and logistic regression (direction), seed 42. Features: 3 lagged returns, volume change, news sentiment, social sentiment, log social mention count. Pooled across the 5 tickers of an exchange.
- **Validation:** expanding-window walk-forward; each test day is predicted from models trained only on earlier days. Baselines: naive (tomorrow = today) and momentum (last return). Metrics: MAE of the next-day return in percentage points (equals the n+1 price error as % of price), directional accuracy with a 95% Wilson interval, sample size. A price-only model is run next to the price + sentiment model, and the final n+1 prediction uses sentiment only if it is shown to help.

## Validation results

<!-- VALIDATION:START -->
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

<!-- VALIDATION:END -->

## Limitations (honest)

- Social data covers only the last 10 days per run, so the sentiment features have very little history (social rows in the test set are a few dozen at most). Results about whether sentiment helps are weak evidence either way. Running the workflow daily accumulates history in `data/live/`.
- News history is longer (90 days) but limited to what Exa returns per ticker.
- Test rows from the same day are correlated across tickers, so the effective sample is smaller than the reported n.
- Gemini labels are not human-verified; posts in Cantonese slang, Korean slang and sarcasm are error-prone.
- Actor schemas differ; `run_input` and `field_map` in `config.yaml` must be checked per actor. A failing or unconfigured source is skipped and logged (post counts per source are printed and shown in the report).
- Daily bars only; no intraday timing, transaction costs or position sizing. Not investment advice.
- The pipeline code was tested end to end only on sample data; live runs depend on your keys and the actors you choose.
