# Capacity Model — SRE Capacity Manager

## Current Baseline

| Service | Replicas | CPU per Pod | Memory per Pod | Monthly Cost |
|---------|----------|-------------|----------------|--------------|
| api-server | 6 | 500m | 1Gi | $1,200 |
| order-processor | 8 | 1000m | 2Gi | $2,400 |
| event-processor | 5 | 750m | 1.5Gi | $1,500 |
| **Total** | **19** | | | **$5,100** |

## Projected at 2x Current Load

| Scenario | Total Replicas | Est. Monthly Cost | Cost vs Baseline |
|----------|---------------|-------------------|------------------|
| Reactive (no pre-scaling) | 38 | $10,200 | 2.0x |
| Predictive (this project) | 28 | $6,630 | 1.3x |
| Over-provisioned | 50 | $13,500 | 2.6x |
| **Savings vs Reactive** | **-10** | **-$3,570** | **-35%** |

## Projected at 5x Current Load

| Scenario | Total Replicas | Est. Monthly Cost | Cost vs Baseline |
|----------|---------------|-------------------|------------------|
| Reactive (no pre-scaling) | 95 | $25,500 | 5.0x |
| Predictive (this project) | 55 | $13,260 | 2.6x |
| Over-provisioned | 120 | $32,400 | 6.4x |
| **Savings vs Reactive** | **-40** | **-$12,240** | **-48%** |

## Assumptions

- EKS pricing: ~$0.10/hr per vCPU, ~$0.01/hr per GiB memory
- Predictive model assumes 70% of peak capacity can be scheduled off-peak
- VPA recommendations reduce per-pod requests by ~28% on average
- Kafka/RabbitMQ queue-based scaling prevents backlog amplification at scale

## Model Validation

| Check | Method | Frequency |
|-------|--------|-----------|
| Forecast error (MAPE) | Backtest vs historical | Weekly |
| Cost allocation drift | Kubecost reconciliation | Daily |
| Scaling trigger accuracy | Spike vs actual arrival time | Per-event |
| VPA recommendation drift | Resource usage vs request | Weekly |

## Recommendation

At **2x load**: Predictive scaling is sufficient; no architecture changes needed.

At **5x load**: Consider moving to KEDA HTTP Add-on for scale-to-zero dev/staging, and adding cluster-autoscaler node pool diversification (on-demand + spot) to maintain availability during regional traffic spikes.
