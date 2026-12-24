# Daily market snapshot

From the repo root with the project environment activated, run the offline
tests first. Only the last command needs market data access.

```bash
python -m unittest discover -s tests -p test_multi_asset.py -v
python multi_asset.py
```

Edit config/assets.json to change groups. Keep SPY and use unique US symbols
with the same trading calendar. Groups are watchlist labels only.

The script requests five years of daily bars for each symbol sequentially.
It reuses the SPY pipeline's validation and 11 features. All assets must
have at least 600 sessions, no gaps and the same last eligible XNYS session
(close plus one hour, including early closes). No models are trained here.

Read outputs/market_snapshot.json only after exit code 0. Check schema
quantlab.market.v1, status ok and as_of against pipeline.cutoff(datetime.now(ET))
before use. generated_at records the start of the run in New York time.
Each assets entry has bar and features. excess_ret_20_vs_spy is the
20-session adjusted return minus SPY's. A value of 0.02 means two percentage
points of outperformance. This is a historical observation.

A failed refresh leaves status unavailable and prints the error to stderr.
Retry the entire command after fixing the issue. Avoid overlapping runs.
The original pipeline.py and agent.py still use outputs/snapshot.json for SPY.
No broker orders, scheduled jobs or AI calls are made.
