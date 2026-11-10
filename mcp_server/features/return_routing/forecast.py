"""Builds forecasts.csv (weekly demand per store + item + size) from sales.csv with TimesFM 2.5.

Run once before the demo, from the mcp_server folder:
    python -m features.return_routing.forecast

Each store + item + size has its own daily sales history. TimesFM predicts the
next horizon_days days for every history in one call, and the weekly demand is
the sum of those days (scaled to 7 days if the horizon is not a week).
The first run downloads the model (about 1 GB) from Hugging Face.
"""

import csv
from collections import defaultdict
from datetime import date

import numpy as np

from .data_files import DATA_DIR, FILES, read_table
from .settings import load_settings


def load_histories(settings: dict) -> dict[tuple[str, str, str], np.ndarray]:
    """Daily units sold per (store, sku, size), oldest day first."""
    series = defaultdict(list)
    for row in sorted(read_table("sales", settings), key=lambda r: r["date"]):
        series[(row["store"], row["sku"], row["size"])].append(float(row["qty_sold"]))
    return {key: np.array(values) for key, values in series.items()}


def forecast_weekly_demand(histories: dict, model_name: str, horizon: int) -> dict:
    """Weekly demand per (store, sku, size) predicted by TimesFM."""
    import timesfm  # imported here: only the forecast needs PyTorch and the model

    model = timesfm.TimesFM_2p5_200M_torch.from_pretrained(model_name)
    model.compile(timesfm.ForecastConfig(
        max_context=1024,
        max_horizon=256,
        normalize_inputs=True,
        infer_is_positive=True,  # sales can't go below zero
    ))
    keys = list(histories)
    point, _ = model.forecast(horizon=horizon, inputs=[histories[k] for k in keys])
    # point has one row per history and one column per future day
    return {key: float(point[i][:horizon].sum()) * 7 / horizon for i, key in enumerate(keys)}


def write_forecasts(weekly: dict, settings: dict, model_name: str) -> None:
    cols = settings["columns"]["forecasts"]
    path = DATA_DIR / FILES["forecasts"]
    with path.open("w", newline="", encoding="utf-8") as f:
        writer = csv.writer(f)
        writer.writerow([cols["store"], cols["sku"], cols["size"], cols["weekly_demand"], "model", "run_date"])
        for (store, sku, size), demand in sorted(weekly.items()):
            writer.writerow([store, sku, size, round(demand, 2), model_name, date.today().isoformat()])


def main() -> None:
    settings = load_settings()
    model_name = settings["forecast"]["model"]
    horizon = settings["forecast"]["horizon_days"]

    histories = load_histories(settings)
    print(f"Forecasting {len(histories)} store + item + size combinations, {horizon} days ahead, with {model_name}...")
    weekly = forecast_weekly_demand(histories, model_name, horizon)
    write_forecasts(weekly, settings, model_name)
    print(f"Wrote {len(weekly)} rows to {DATA_DIR / FILES['forecasts']}")


if __name__ == "__main__":
    main()
