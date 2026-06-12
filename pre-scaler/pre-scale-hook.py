import json
import logging
import os
from datetime import datetime, timezone

from kubernetes import client, config

logging.basicConfig(level=logging.INFO, format="%(asctime)s [%(levelname)s] %(message)s")
logger = logging.getLogger(__name__)


def load_forecast_metrics(path: str = "/tmp/forecast_metrics.json") -> dict:
    with open(path) as f:
        return json.load(f)


def get_current_replicas(namespace: str, deployment: str) -> int:
    apps = client.AppsV1Api()
    dep = apps.read_namespaced_deployment(name=deployment, namespace=namespace)
    return dep.spec.replicas


def scale_deployment(namespace: str, deployment: str, replicas: int):
    apps = client.AppsV1Api()
    body = {"spec": {"replicas": replicas}}
    apps.patch_namespaced_deployment_scale(name=deployment, namespace=namespace, body=body)
    logger.info("Scaled %s/%s to %d replicas", namespace, deployment, replicas)


def compute_target_replicas(
    predicted_load: float,
    current_replicas: int,
    min_replicas: int,
    max_replicas: int,
    load_per_replica: float = 100.0,
) -> int:
    desired = int(predicted_load / load_per_replica) + 1
    clamped = max(min_replicas, min(desired, max_replicas))
    logger.info("Target replicas: %d (predicted=%.1f, current=%d)", clamped, predicted_load, current_replicas)
    return clamped


def main():
    namespace = os.environ.get("TARGET_NAMESPACE", "default")
    deployment = os.environ.get("TARGET_DEPLOYMENT", "api-server")
    min_replicas = int(os.environ.get("MIN_REPLICAS", "2"))
    max_replicas = int(os.environ.get("MAX_REPLICAS", "25"))
    lead_time = int(os.environ.get("LEAD_TIME_MINUTES", "15"))

    config.load_incluster_config()

    forecast_path = os.environ.get("FORECAST_METRICS_PATH", "/tmp/forecast_metrics.json")
    if not os.path.exists(forecast_path):
        logger.warning("No forecast data at %s — skipping pre-scale", forecast_path)
        return

    metrics = load_forecast_metrics(forecast_path)
    predicted = metrics.get("next_24h_max", 0)
    if predicted == 0:
        logger.info("Predicted load is zero; no pre-scale needed")
        return

    current = get_current_replicas(namespace, deployment)
    target = compute_target_replicas(predicted, current, min_replicas, max_replicas)

    if target > current:
        scale_deployment(namespace, deployment, target)
        logger.info("Pre-scaled %d -> %d replicas (%d min lead time)", current, target, lead_time)
    else:
        logger.info("No scale-up needed (target=%d <= current=%d)", target, current)


if __name__ == "__main__":
    main()
