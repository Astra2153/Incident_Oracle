"""
Incident Oracle - Knowledge Base Corpus

This corpus serves two purposes at once:
  1. It's the training text the embedding model (TF-IDF + SVD) fits on,
     so the vector space understands SRE/incident vocabulary.
  2. It IS the seeded knowledge base content — each entry becomes a row
     in the `knowledge_base` table that the kb_search tool retrieves
     from, via scripts/seed_knowledge_base.py.

Keeping training data and RAG content unified like this is a deliberate
choice: for a corpus this size (well under vector-DB-at-scale territory),
there's no benefit to separating them, and it keeps the whole RAG layer
easy to reason about.
"""

KNOWLEDGE_BASE_CORPUS: list[dict[str, str]] = [
    {
        "title": "Database connection pool exhaustion",
        "content": (
            "Symptoms: request timeouts, 504/502 errors, connection pool "
            "utilization pinned at 100%. Root cause is usually more "
            "concurrent requests than the pool was sized for, or a "
            "connection leak in request-handling code. Fix: increase pool "
            "size, add pool utilization alerting at 80%, and audit for "
            "unclosed connections after error paths."
        ),
    },
    {
        "title": "Memory leak causing OOM kills",
        "content": (
            "Symptoms: heap usage climbs linearly over hours, container "
            "restarts via OOMKilled. Common cause: an unbounded cache or "
            "collection added in a recent deploy with no eviction policy. "
            "Fix: add TTL/max-size eviction, roll back the offending "
            "deploy, and capture a heap profile before re-deploying."
        ),
    },
    {
        "title": "Read replica lag causing stale reads",
        "content": (
            "Symptoms: users see stale data immediately after a write "
            "(e.g. an order appears 'pending' after confirmation). Root "
            "cause: replica lag spikes, often from a large batch job "
            "writing to the primary during peak hours. Fix: move batch "
            "jobs to off-peak windows, add read-after-write consistency "
            "for critical flows, alert on lag above a few seconds."
        ),
    },
    {
        "title": "Third-party API rate limiting cascading failures",
        "content": (
            "Symptoms: 429 responses from an external API followed by "
            "retry storms and downstream failures. Root cause: traffic "
            "pattern change breaches the vendor's rate limit, and naive "
            "retries amplify it. Fix: exponential backoff with jitter, a "
            "circuit breaker around the integration, and tracking "
            "rate-limit headroom as a first-class metric."
        ),
    },
    {
        "title": "Disk space exhaustion from log growth",
        "content": (
            "Symptoms: writes start failing, service becomes unresponsive, "
            "disk usage at or near 100%. Root cause is almost always "
            "unrotated or overly verbose logs, or a runaway temp-file "
            "writer. Fix: enable log rotation with retention limits, add "
            "disk usage alerting at 80%, and clean up orphaned temp files."
        ),
    },
    {
        "title": "TLS certificate expiry outage",
        "content": (
            "Symptoms: sudden hard failures on all HTTPS connections to a "
            "service, clients report SSL handshake errors. Root cause: a "
            "certificate expired without renewal automation or alerting. "
            "Fix: automate renewal (e.g. ACME/cert-manager), alert 30 and "
            "7 days before expiry, and monitor certificate expiry as a "
            "first-class SLO."
        ),
    },
    {
        "title": "DNS resolution failures after infrastructure change",
        "content": (
            "Symptoms: intermittent connection failures with 'name or "
            "service not known' errors, often right after a DNS record or "
            "infra change. Root cause: DNS propagation delay, a stale TTL "
            "cached by clients, or a misconfigured record. Fix: lower TTL "
            "before planned changes, verify propagation before cutover, "
            "and add DNS resolution health checks."
        ),
    },
    {
        "title": "Database deadlock / lock contention",
        "content": (
            "Symptoms: queries hang or time out, database logs show "
            "deadlock detected and rolled-back transactions. Root cause: "
            "two transactions acquiring row/table locks in different "
            "orders, often introduced by a new code path touching the "
            "same tables. Fix: enforce a consistent lock acquisition "
            "order, shorten transaction scope, add deadlock retry logic."
        ),
    },
    {
        "title": "Cache stampede after cold cache or mass expiry",
        "content": (
            "Symptoms: sudden latency and database load spike right after "
            "a cache flush, deploy, or synchronized TTL expiry. Root "
            "cause: many requests miss the cache simultaneously and hit "
            "the database at once. Fix: request coalescing/locking on "
            "cache miss, staggered TTLs (jitter), and a pre-warming step "
            "on deploy."
        ),
    },
    {
        "title": "Message queue backlog and consumer lag",
        "content": (
            "Symptoms: growing queue depth, delayed processing, "
            "eventually consumer timeouts or OOM from buffering. Root "
            "cause: consumer throughput dropped (bug, resource "
            "starvation) or producer rate spiked unexpectedly. Fix: "
            "autoscale consumers on queue depth, add backpressure, alert "
            "on consumer lag rather than just queue depth."
        ),
    },
    {
        "title": "Container OOM-killed under normal load",
        "content": (
            "Symptoms: pod restarts with OOMKilled status even though "
            "traffic looks normal. Root cause: the memory limit was set "
            "too low relative to actual peak usage, or a per-request "
            "memory spike (e.g. large payload processing) crosses it. "
            "Fix: right-size memory limits from real usage data, stream "
            "large payloads instead of buffering fully in memory."
        ),
    },
    {
        "title": "Load balancer misconfiguration routing to unhealthy nodes",
        "content": (
            "Symptoms: a fraction of requests fail or are slow while "
            "others succeed, correlating with specific backend nodes. "
            "Root cause: health check misconfiguration keeps a degraded "
            "node in rotation, or connection draining isn't happening on "
            "deploy. Fix: tighten health check thresholds, ensure graceful "
            "connection draining before node removal."
        ),
    },
    {
        "title": "Config drift after manual production change",
        "content": (
            "Symptoms: behavior differs between environments in ways not "
            "reflected in version control, hard-to-reproduce bugs. Root "
            "cause: a manual hotfix or config change made directly in "
            "production was never backported to IaC/config repos. Fix: "
            "enforce config-as-code with drift detection, require all "
            "prod changes to go through the same pipeline as code."
        ),
    },
    {
        "title": "Credential/secret rotation breaking a service",
        "content": (
            "Symptoms: sudden authentication failures across a service "
            "after a scheduled secret rotation. Root cause: the rotated "
            "credential wasn't propagated to every consumer, or a cached "
            "old credential was still in use. Fix: rotate with an overlap "
            "window where both old and new credentials are valid, verify "
            "all consumers picked up the new value before revoking the old."
        ),
    },
    {
        "title": "Cron job overlap causing duplicate processing",
        "content": (
            "Symptoms: duplicate records, double-charged transactions, or "
            "corrupted aggregates, correlating with scheduled job times. "
            "Root cause: a job run took longer than the schedule interval "
            "and a second instance started before the first finished. "
            "Fix: add a distributed lock/mutex around job execution, "
            "alert if a run exceeds its expected duration."
        ),
    },
    {
        "title": "N+1 query pattern causing latency degradation",
        "content": (
            "Symptoms: response times degrade specifically for requests "
            "returning lists/collections, database CPU rises with query "
            "count rather than data volume. Root cause: an ORM lazily "
            "issuing one query per related object instead of a single "
            "join or batched fetch. Fix: eager-load relations, add query "
            "count assertions in tests to catch regressions."
        ),
    },
    {
        "title": "GC pause causing periodic latency spikes",
        "content": (
            "Symptoms: p99 latency spikes at regular intervals unrelated "
            "to traffic, often on JVM or similar managed-memory runtimes. "
            "Root cause: garbage collector stop-the-world pauses under "
            "memory pressure or with a suboptimal GC configuration. Fix: "
            "tune heap size and GC algorithm for the workload, reduce "
            "allocation rate in hot paths."
        ),
    },
    {
        "title": "Network partition between availability zones",
        "content": (
            "Symptoms: cross-AZ calls fail or time out while same-AZ "
            "calls succeed, split-brain-like symptoms in clustered "
            "services. Root cause: a network partition or elevated "
            "cross-AZ latency from an infra provider issue. Fix: design "
            "for partition tolerance (quorum-based consensus, graceful "
            "degradation), alert specifically on cross-AZ error rates."
        ),
    },
    {
        "title": "API gateway timeout misconfiguration",
        "content": (
            "Symptoms: clients see gateway timeouts even though the "
            "backend eventually would have responded successfully. Root "
            "cause: the gateway's timeout is shorter than a legitimately "
            "slow (but not broken) backend operation. Fix: align gateway "
            "timeout with realistic p99.9 backend latency, or make the "
            "slow operation asynchronous instead."
        ),
    },
    {
        "title": "Webhook retry storm overwhelming a receiver",
        "content": (
            "Symptoms: a receiving service is overwhelmed by duplicate "
            "webhook deliveries after a transient failure. Root cause: "
            "the sender retries aggressively without backoff after "
            "receiving non-2xx responses, and the receiver isn't "
            "idempotent. Fix: implement idempotency keys on the receiver, "
            "ask/configure the sender for exponential backoff."
        ),
    },
    {
        "title": "Object storage throttling under high request rate",
        "content": (
            "Symptoms: increased latency and 503/SlowDown errors from an "
            "object storage service (e.g. S3-compatible) under bursty "
            "traffic. Root cause: request rate exceeded the partition's "
            "throughput, often from a hot-key access pattern. Fix: "
            "randomize key prefixes to spread load, add client-side retry "
            "with backoff, request a rate limit increase if sustained."
        ),
    },
    {
        "title": "CDN cache poisoning from unkeyed headers",
        "content": (
            "Symptoms: some users receive another user's cached response "
            "(wrong personalized content, wrong locale). Root cause: the "
            "CDN cache key doesn't include a header/cookie that the "
            "origin uses to vary the response. Fix: include all "
            "response-varying inputs in the cache key or explicitly mark "
            "the response as private/no-store."
        ),
    },
    {
        "title": "Cross-region replication lag affecting failover",
        "content": (
            "Symptoms: after a regional failover, recent writes appear "
            "missing in the new active region. Root cause: asynchronous "
            "cross-region replication had a lag window at the moment of "
            "failover. Fix: quantify acceptable data-loss window (RPO), "
            "consider synchronous replication for critical data, "
            "communicate the recovery point clearly during incidents."
        ),
    },
    {
        "title": "Clock skew / NTP drift causing auth or ordering bugs",
        "content": (
            "Symptoms: intermittent auth token 'expired' or 'not yet "
            "valid' errors, or events processed out of expected order. "
            "Root cause: a host's clock has drifted due to NTP sync "
            "failure. Fix: monitor NTP sync status and clock drift as a "
            "metric, alert on hosts falling out of sync."
        ),
    },
    {
        "title": "File descriptor exhaustion under load",
        "content": (
            "Symptoms: 'too many open files' errors, new connections "
            "refused, service otherwise looks healthy on CPU/memory. "
            "Root cause: file descriptors (sockets, file handles) aren't "
            "being closed, or the process ulimit is too low for the "
            "concurrency level. Fix: audit for unclosed handles, raise "
            "ulimits appropriately, monitor open FD count."
        ),
    },
    {
        "title": "Ephemeral port exhaustion on high-throughput outbound calls",
        "content": (
            "Symptoms: outbound connections start failing under high "
            "throughput even though the remote service is healthy. Root "
            "cause: the local ephemeral port range is exhausted, often "
            "from connections stuck in TIME_WAIT. Fix: reuse connections "
            "via keep-alive/connection pooling, tune TIME_WAIT settings, "
            "widen the ephemeral port range if appropriate."
        ),
    },
    {
        "title": "JWT token expiry mismatch across services",
        "content": (
            "Symptoms: users get logged out or see 401s inconsistently "
            "across different parts of an application. Root cause: "
            "different services validate token expiry with different "
            "clock tolerance or cached public keys, causing disagreement. "
            "Fix: centralize token validation logic/library version, "
            "ensure consistent clock tolerance configuration."
        ),
    },
    {
        "title": "Feature flag misconfiguration causing partial outage",
        "content": (
            "Symptoms: a subset of users hit errors or a broken "
            "experience right after a feature flag change, not a code "
            "deploy. Root cause: the flag was enabled for a larger "
            "percentage or wrong segment than intended, exposing "
            "unfinished or buggy code paths. Fix: require staged rollout "
            "with monitoring between percentage increases, add automatic "
            "rollback on error-rate spikes tied to a flag."
        ),
    },
    {
        "title": "Blue-green deployment traffic split inconsistency",
        "content": (
            "Symptoms: errors specific to session continuity — a user's "
            "requests bounce between old and new versions mid-session. "
            "Root cause: the traffic split isn't sticky per session, and "
            "the two versions have an incompatible schema or session "
            "format. Fix: use sticky routing during the cutover window, "
            "or ensure both versions are compatible with the same session "
            "format."
        ),
    },
    {
        "title": "Database migration lock blocking production traffic",
        "content": (
            "Symptoms: writes to a table hang or time out during a "
            "deploy. Root cause: a schema migration took an exclusive "
            "lock on a large table for longer than expected. Fix: use "
            "online/non-locking migration techniques (e.g. add columns "
            "nullable first, backfill separately), run migrations during "
            "low-traffic windows, set migration lock timeouts."
        ),
    },
    {
        "title": "Missing index causing sudden query slowdown",
        "content": (
            "Symptoms: a previously fast query becomes slow as data "
            "volume crosses a threshold, often after a new access pattern "
            "was introduced. Root cause: the query planner switches from "
            "an index scan to a sequential scan because no suitable index "
            "exists for the new filter/sort. Fix: add the missing index, "
            "review query plans in CI for new query patterns."
        ),
    },
    {
        "title": "ORM connection leak from unclosed sessions",
        "content": (
            "Symptoms: connection pool usage climbs over time even under "
            "steady traffic, eventually exhausting the pool. Root cause: "
            "a code path (often an error branch) doesn't close/return the "
            "database session, leaking one connection per occurrence. "
            "Fix: use context managers/dependency injection that "
            "guarantee session cleanup on all paths, including exceptions."
        ),
    },
    {
        "title": "Service mesh sidecar crash isolating a pod",
        "content": (
            "Symptoms: a specific pod becomes unreachable while appearing "
            "'running', other pods of the same service are fine. Root "
            "cause: the sidecar proxy (e.g. Envoy) crashed or is "
            "misconfigured, cutting off the pod's network path even "
            "though the main container is alive. Fix: add sidecar health "
            "to the pod readiness check, alert on sidecar restarts "
            "specifically."
        ),
    },
    {
        "title": "Autoscaling lag during traffic spike",
        "content": (
            "Symptoms: elevated latency or errors for several minutes at "
            "the start of a traffic spike, resolving once more instances "
            "come online. Root cause: autoscaling metrics/cooldown "
            "windows are too slow to react to sudden spikes. Fix: scale "
            "on a leading indicator (e.g. request queue depth) rather "
            "than lagging CPU, pre-warm capacity for known traffic "
            "patterns."
        ),
    },
    {
        "title": "Thundering herd on scheduled cache/token refresh",
        "content": (
            "Symptoms: a periodic latency/load spike at a fixed time "
            "interval (e.g. every hour on the hour). Root cause: many "
            "clients or instances refresh a cached value or token at "
            "exactly the same synchronized time. Fix: add jitter to "
            "refresh intervals so clients don't refresh in lockstep."
        ),
    },
    {
        "title": "Zombie/orphaned background jobs consuming resources",
        "content": (
            "Symptoms: gradually increasing resource usage with no "
            "corresponding increase in visible work, eventually resource "
            "exhaustion. Root cause: background workers or jobs aren't "
            "being cleaned up after their parent process/request ends. "
            "Fix: track job lifecycles explicitly, add a reaper process "
            "for orphaned jobs, ensure cancellation propagates."
        ),
    },
    {
        "title": "Circuit breaker misconfiguration causing false trips",
        "content": (
            "Symptoms: a dependency gets marked unhealthy and calls are "
            "short-circuited even though the dependency is actually fine. "
            "Root cause: the circuit breaker's error-rate or latency "
            "threshold is too aggressive for normal variance. Fix: tune "
            "thresholds against real traffic patterns, add a half-open "
            "recovery check before fully closing/opening."
        ),
    },
    {
        "title": "Kubernetes pod eviction from node resource pressure",
        "content": (
            "Symptoms: pods disappear and reschedule elsewhere without an "
            "application-level error, often clustered on the same node. "
            "Root cause: the node hit memory or disk pressure and the "
            "kubelet evicted lower-priority pods. Fix: set appropriate "
            "resource requests/limits, use pod priority classes, monitor "
            "node-level pressure conditions."
        ),
    },
    {
        "title": "Backpressure absence causing upstream overload",
        "content": (
            "Symptoms: a slow downstream dependency causes the calling "
            "service to accumulate unbounded in-flight requests until it "
            "falls over too. Root cause: no backpressure mechanism "
            "(bounded queues, load shedding) exists between the two "
            "services. Fix: add bounded queues with load shedding, "
            "propagate backpressure signals upstream (e.g. 429s)."
        ),
    },
]
