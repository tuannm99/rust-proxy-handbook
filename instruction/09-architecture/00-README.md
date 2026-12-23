# Architecture

Phase 9. How the pieces from [`05-http-stack/`](../05-http-stack), [`06-proxy/`](../06-proxy), and
[`07-security/`](../07-security) fit together into one program — and how that program gets
reconfigured, deployed, and restarted without dropping traffic.

## Files

- [`01-components.md`](01-components.md) — the Listener → ConnMgr → Codec → Router → Modules pipeline, and why module order is a security decision
- [`02-plugin.md`](02-plugin.md) — compile-time composition vs runtime plugins, sandboxing a guest, fail-open vs fail-closed
- [`03-config.md`](03-config.md) — validate-then-swap reload, what can't be hot-reloaded, snapshotting config per request
- [`04-graceful-shutdown.md`](04-graceful-shutdown.md) — the drain sequence, the pre-stop delay, long-lived connections, flushing telemetry
- [`05-rolling-restart.md`](05-rolling-restart.md) — `SO_REUSEPORT`, fd handoff, socket activation, and the state a restart loses
- [`06-canary-deploy.md`](06-canary-deploy.md) — weighted splitting, sticky routing, automated rollback and its sample-size problem
- [`07-build-and-deploy.md`](07-build-and-deploy.md) — release profile, static vs dynamic linking, container image, systemd unit, knowing which build is running

## Reading order

[`01-components.md`](01-components.md) first — it's the map the rest hangs off, and its module
ordering table collects constraints scattered through [`05-http-stack/`](../05-http-stack) and
[`07-security/`](../07-security). Then [`03-config.md`](03-config.md) and [`04-graceful-shutdown.md`](04-graceful-shutdown.md), which back
[`labs/13-hot-reload`](../../labs/13-hot-reload) and are prerequisites for [`05-rolling-restart.md`](05-rolling-restart.md).
[`02-plugin.md`](02-plugin.md) backs [`labs/14-plugin`](../../labs/14-plugin). [`06-canary-deploy.md`](06-canary-deploy.md) last; it builds on
[`06-proxy/02-load-balancer.md`](../06-proxy/02-load-balancer.md). Read [`07-build-and-deploy.md`](07-build-and-deploy.md) when [`proxy/`](../../proxy) is ready to run somewhere other than your machine.

This is the phase where [`proxy/`](../../proxy) stops being a collection of labs and
becomes something you could run.

---

<!-- nav -->
Next: [`09-architecture/01-components.md`](01-components.md) →
