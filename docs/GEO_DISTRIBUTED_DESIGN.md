# Geo-distributed design — architecture proposal, not a deployment claim

This document describes how the lab would be evolved for multiple regions. The repository has **not** been operated as a real multi-region production system.

## Proposed topology

- regional stateless API/orchestrator pools behind global traffic management;
- region-local Kafka/RabbitMQ and caches to keep the hot path local;
- globally unique run/idempotency keys and explicit event versioning;
- asynchronous cross-region replication for audit data;
- active/passive or active/active data strategy chosen per data class;
- regional LLM gateways with policy-based routing and data-residency controls.

## Failure and consistency decisions

- commands use at-least-once delivery and idempotent handlers;
- audit events are append-only and deduplicated by event ID;
- human approvals are strongly consistent within the system of record;
- non-critical analytics can tolerate eventual consistency;
- regional failover requires tested RPO/RTO, replay drills and broker-lag monitoring.

## Required validation before production

Chaos tests, zone/region failure drills, capacity tests, backup restore, secret rotation, SLO/error-budget definition, data residency review and security approval.
