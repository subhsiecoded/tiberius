Written by `python -m app.training.train_market` (and the weekly GitHub workflow):

- `tiberius_market_model.json` - the signed quant model. Each run continues from it and learns only new trading days.
- `market_snapshot.json` - whole-market returns, volatility, trend and size, used by Tiberius AI for market scans.

Commit both. They hold model weights and public price statistics, no secrets.
