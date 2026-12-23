# Build and Deploy

A proxy that passes its tests on your laptop still has to be built for speed, packaged, and started by something that can restart it. This file covers the release build, the container image, and the service definition, with the failures each one causes.

## What to learn

### The release profile
`cargo build --release` optimizes, but its defaults favor compile time. The settings that matter for a proxy go in the **workspace root** `Cargo.toml`; a `[profile.*]` section in a member crate is ignored.

```toml
[profile.release]
lto = "thin"          # cross-crate inlining; "fat" is slower to build, sometimes faster to run
codegen-units = 1     # fewer units, better optimization, slower build
debug = "line-tables-only"   # backtraces and flamegraphs keep file and line
# panic stays "unwind"
```

Measure before and after with the same load test ([`12-testing/01-load-testing.md`](../12-testing/01-load-testing.md)). A proxy spends most of its time in I/O, so the gain may be small.

Gotcha: do not set `panic = "abort"` to shrink the binary. With unwinding, a panic kills one tokio task and the other connections carry on ([`03-rust/08-error-handling.md`](../03-rust/08-error-handling.md)). With abort, one request that hits a panic takes down every connection in the process.

Gotcha: `-C target-cpu=native` uses the instructions of the build machine. Run that binary on an older CPU and it dies with `SIGILL`.

### Linking and `Cargo.lock`
A default Linux build links dynamically against glibc. A binary built against a newer glibc than the target has will not start (``version `GLIBC_2.xx' not found``), so build on the same distribution release you run on. The alternative is a static binary with the `x86_64-unknown-linux-musl` target. It runs anywhere, but musl's allocator is slow under many threads, so set `#[global_allocator]` to jemalloc or mimalloc and benchmark ([`14-memory/01-allocator.md`](../14-memory/01-allocator.md)). Check what you built with `file` and `ldd`.

For a deployable program, commit `Cargo.lock` and build with `--locked`, so the build that ships uses the versions you tested. This repository ignores `Cargo.lock` in `.gitignore`; change that before you deploy [`proxy`](../../proxy).

### The container image
Build in one stage, run in another, so the image carries the binary and not the toolchain.

```dockerfile
FROM rust:1-bookworm AS build
WORKDIR /src
COPY . .
RUN cargo build --release --locked -p proxy

FROM gcr.io/distroless/cc-debian12:nonroot
COPY --from=build /src/target/release/proxy /usr/local/bin/proxy
ENTRYPOINT ["/usr/local/bin/proxy"]
```

Both stages are Debian 12, so the glibc versions match. Add a `.dockerignore` containing `target/`, or every build copies gigabytes of artifacts into the build context.

Four things differ from running on your machine:

- **PID 1 and signals.** Use the JSON form of `ENTRYPOINT`. The shell form runs your proxy under `sh`, which does not forward `SIGTERM`. Install a handler too, for the reason in [`09-architecture/04-graceful-shutdown.md`](04-graceful-shutdown.md).
- **Descriptor limit.** The container has its own `ulimit -n`. Set it where you start the container (`docker run --ulimit nofile=65536:65536`) and log the value at startup ([`02-linux/20-limits-and-proc.md`](../02-linux/20-limits-and-proc.md)).
- **Ports and user.** The image runs as a non-root user. Listen on 8080 and 8443 and map 80 and 443 to them, instead of running as root.
- **No shell.** A distroless image has no `sh` or `curl`, so a health check must be an HTTP probe made from outside.

Gotcha: a CPU limit on the container does not change how many cores the machine has. Check the worker count your runtime actually picked ([`02-linux/13-containers.md`](../02-linux/13-containers.md), [`04-runtime/03-runtime-config.md`](../04-runtime/03-runtime-config.md)) and set `worker_threads` to match the limit if they differ, or the threads get throttled and p99 latency jumps.

### Running under systemd
On a plain host, systemd does the supervising ([`02-linux/21-systemd-and-services.md`](../02-linux/21-systemd-and-services.md)).

```ini
[Service]
ExecStart=/usr/local/bin/proxy
ExecReload=/bin/kill -HUP $MAINPID
Restart=on-failure
DynamicUser=yes
AmbientCapabilities=CAP_NET_BIND_SERVICE
LimitNOFILE=65536
TimeoutStopSec=40
```

`CAP_NET_BIND_SERVICE` lets an unprivileged user bind 80 and 443. `ExecReload` maps `systemctl reload` to the SIGHUP reload of [`09-architecture/03-config.md`](03-config.md). `TimeoutStopSec` must be longer than your drain deadline, or systemd sends `SIGKILL` in the middle of the drain.

Gotcha: `DynamicUser=yes` cannot read a private key owned by root with mode `0600`. Pass it with `LoadCredential=` and read it from `$CREDENTIALS_DIRECTORY`, rather than loosening the file's permissions.

### Knowing what is running
Print the version and the git commit at startup, and export them as a metric with constant value 1 ([`08-observability/02-metrics.md`](../08-observability/02-metrics.md)). During a rollout ([`09-architecture/06-canary-deploy.md`](06-canary-deploy.md)) that is how you tell which instances run the new build. Keep the previous image or binary until the new one has served real traffic, so rolling back is one command.

## Practice
Build these in order.

1. Add the release profile above to the workspace and load-test [`proxy`](../../proxy) (or [`labs/05-reverse-proxy`](../../labs/05-reverse-proxy)) before and after. **Done when** you have written down build time, binary size, throughput, and p99 for both.
2. Trigger a panic inside one request handler with `panic = "unwind"`, then with `panic = "abort"`, while a second client downloads slowly. **Done when** you have seen the second client survive the first case and be cut off in the second.
3. Build the container image and compare its size with the build stage. **Done when** the image starts, serves a request, and `docker stop` finishes in less than the grace period with in-flight requests completed.
4. Start the container with `--ulimit nofile=256:256` and a CPU limit of 1. **Done when** you can show from logs or `/proc` the descriptor limit and worker count the process really has.
5. Write a unit file for the proxy on a Linux machine or VM. **Done when** it binds port 443 without root, `systemctl reload` applies a config change, and `systemctl stop` under load fails no in-flight request.
6. Add the version and commit to the startup log and as a metric. **Done when** you can tell two running builds apart from `/metrics` alone.

---

<!-- nav -->
← Previous: [`09-architecture/06-canary-deploy.md`](06-canary-deploy.md) · [Index](00-README.md)
