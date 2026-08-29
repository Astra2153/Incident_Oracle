"""
Incident Oracle - Seed Script

Populates a running local API with 3 realistic dummy incidents so you
can see the full analyze pipeline work end-to-end via /docs, without
needing a real production system feeding it data.

Usage (with the API running via `docker compose up`):
    docker compose exec api python scripts/seed_incidents.py

Or from your host machine (if you have Python + httpx installed):
    python scripts/seed_incidents.py
"""

import asyncio

import httpx

API_BASE = "http://localhost:8000/api/incidents"

SAMPLE_INCIDENTS = [
    {
        "title": "Payment API returning 504 Gateway Timeout",
        "service": "payment-api",
        "severity": "critical",
        "source": "manual",
        "error_logs": (
            "2026-08-28 14:02:01 ERROR [payment-api] connection pool exhausted, "
            "waited 30000ms for connection\n"
            "2026-08-28 14:02:03 ERROR [payment-api] connection pool exhausted\n"
            "2026-08-28 14:02:05 WARN  [gateway] upstream timeout for payment-api, "
            "returning 504 to client"
        ),
        "metrics": (
            "db_connections_active: 100/100 (ceiling reached at 14:01:58)\n"
            "p99_latency_ms: 30000 (baseline: 120ms)\n"
            "request_rate: 850 req/min (normal for this hour)"
        ),
    },
    {
        "title": "Checkout service memory usage climbing steadily, pods restarting",
        "service": "checkout-service",
        "severity": "critical",
        "source": "manual",
        "error_logs": (
            "2026-08-28 09:15:00 INFO  [checkout-service] deploy v2.14.0 rolled out\n"
            "2026-08-28 11:40:22 WARN  [checkout-service] heap usage at 85%\n"
            "2026-08-28 12:05:47 ERROR [k8s] OOMKilled: container checkout-service "
            "exceeded memory limit (2Gi)\n"
            "2026-08-28 12:05:50 INFO  [k8s] restarting pod checkout-service-7f9d"
        ),
        "metrics": (
            "memory_usage_pct: climbed linearly from 40% (09:15) to 98% (12:05)\n"
            "pod_restarts: 4 in the last 3 hours"
        ),
        "code_diff": (
            "+ from cachetools import LRUCache\n"
            "+ product_cache = {}  # NOTE: plain dict, no eviction policy\n"
            "+ def get_product(id):\n"
            "+     if id not in product_cache:\n"
            "+         product_cache[id] = fetch_product_from_db(id)\n"
            "+     return product_cache[id]"
        ),
    },
    {
        "title": "Customers report order status reverting to 'pending' after confirmation",
        "service": "orders-api",
        "severity": "warning",
        "source": "manual",
        "error_logs": (
            "2026-08-28 03:00:00 INFO  [batch-job] nightly-inventory-sync started, "
            "writing to orders-db primary\n"
            "2026-08-28 03:04:12 WARN  [orders-db] replica lag: 12s\n"
            "2026-08-28 03:07:40 WARN  [orders-db] replica lag: 45s\n"
            "2026-08-28 03:08:02 INFO  [orders-api] order #58213 read from replica "
            "showed status=pending (expected: confirmed)"
        ),
        "metrics": (
            "replica_lag_seconds: spiked from 0.5s to 45s at 03:04, "
            "recovered by 03:20\n"
            "write_volume_primary: 15x normal (nightly batch job)"
        ),
    },
]


async def seed() -> None:
    async with httpx.AsyncClient(timeout=30.0) as client:
        created_ids = []
        for incident in SAMPLE_INCIDENTS:
            resp = await client.post(API_BASE, json=incident)
            resp.raise_for_status()
            data = resp.json()
            created_ids.append(data["id"])
            print(f"Created incident: {data['id']}  —  {data['title']}")

        print("\nSeeded 3 incidents. Analyze each one with:\n")
        for incident_id in created_ids:
            print(f"  POST {API_BASE}/{incident_id}/analyze")
        print("\nOr just open http://localhost:8000/docs and try them there.")


if __name__ == "__main__":
    asyncio.run(seed())
