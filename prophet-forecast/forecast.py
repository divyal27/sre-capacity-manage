import json
import logging
import os
from datetime import datetime, timedelta, timezone

import numpy as np
import pandas as pd
import yaml
from prometheus_api_client import PrometheusConnect
from prophet import Prophet

logging.basicConfig(level=logging.INFO, format="%(asctime)s [%(levelname)s] %(message)s")
logger = logging.getLogger(__name__)


def load_config(path: str = "config.yaml") -> dict:
    with open(path) as f:
        return yaml.safe_load(f)


def fetch_historical_metrics(cfg: dict) -> pd.DataFrame:
    prom = PrometheusConnect(url=cfg["prometheus"]["server_url"], disable_ssl=True)
    end = datetime.now(timezone.utc)
    start = end - timedelta(days=cfg["prometheus"]["lookback_days"])
    step = cfg["prometheus"]["step_minutes"]

    result = prom.custom_query_range(
        query=cfg["prometheus"]["query"],
        start_time=start,
        end_time=end,
        step=step,
    )

    if not result:
        raise ValueError("No data returned from Prometheus query")

    records = []
    for series in result:
        for ts, val in series["values"]:
            records.append({"ds": datetime.fromtimestamp(float(ts), tz=timezone.utc), "y": float(val)})

    df = pd.DataFrame(records)
    df = df.sort_values("ds").drop_duplicates(subset="ds").reset_index(drop=True)
    df["y"] = df["y"].clip(lower=0)
    logger.info("Fetched %d data points from Prometheus", len(df))
    return df


def train_forecast(df: pd.DataFrame, cfg: dict) -> Prophet:
    fc = cfg["forecast"]
    model = Prophet(
        seasonality_mode=fc.get("seasonality_mode", "multiplicative"),
        yearly_seasonality=fc.get("yearly_seasonality", True),
        weekly_seasonality=fc.get("weekly_seasonality", True),
        daily_seasonality=fc.get("daily_seasonality", True),
        changepoint_prior_scale=fc.get("changepoint_prior_scale", 0.05),
        interval_width=fc.get("uncertainty_interval", 0.80),
    )
    model.fit(df)
    logger.info("Prophet model trained on %d rows", len(df))
    return model


def predict_load(model: Prophet, cfg: dict) -> pd.DataFrame:
    horizon = cfg["forecast"]["horizon_hours"]
    future = model.make_future_dataframe(periods=horizon, freq="h", include_history=False)
    forecast = model.predict(future)
    logger.info("Generated %d-hour forecast", horizon)
    return forecast


def detect_spikes(forecast: pd.DataFrame, threshold_pct: float) -> pd.DataFrame:
    baseline = forecast["yhat"].iloc[:24].mean()
    forecast["threshold"] = baseline * (1 + threshold_pct / 100)
    spikes = forecast[forecast["yhat"] > forecast["threshold"]].copy()
    logger.info("Detected %d spike windows above %.1f%% threshold", len(spikes), threshold_pct)
    return spikes


def save_metrics(forecast: pd.DataFrame, output_path: str):
    summary = {
        "generated_at": datetime.now(timezone.utc).isoformat(),
        "peak_predicted": float(forecast["yhat"].max()),
        "peak_upper": float(forecast["yhat_upper"].max()),
        "avg_predicted": float(forecast["yhat"].mean()),
        "next_24h_max": float(forecast.iloc[:24]["yhat"].max()),
    }
    os.makedirs(os.path.dirname(output_path) or ".", exist_ok=True)
    with open(output_path, "w") as f:
        json.dump(summary, f, indent=2)
    logger.info("Metrics saved to %s", output_path)


def main():
    cfg = load_config()
    df = fetch_historical_metrics(cfg)
    model = train_forecast(df, cfg)
    forecast = predict_load(model, cfg)

    threshold = cfg["pre_scaler"].get("scale_up_threshold_percent", 20)
    spikes = detect_spikes(forecast, threshold)

    output_path = cfg["output"].get("metrics_file", "/tmp/forecast_metrics.json")
    save_metrics(forecast, output_path)

    plot_dir = cfg["output"].get("plot_dir", "/tmp/forecast_plots")
    os.makedirs(plot_dir, exist_ok=True)

    fig1 = model.plot(forecast)
    fig1.savefig(f"{plot_dir}/forecast.png")

    fig2 = model.plot_components(forecast)
    fig2.savefig(f"{plot_dir}/components.png")

    logger.info("Forecast complete. Plots saved to %s", plot_dir)
    print(json.dumps({"spike_windows": len(spikes), "peak_predicted": float(forecast["yhat"].max())}))


if __name__ == "__main__":
    main()
