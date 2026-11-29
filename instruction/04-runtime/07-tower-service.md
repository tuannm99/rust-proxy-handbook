# Tower: `Service` and `Layer`

Tower is the Rust ecosystem's shared vocabulary for "a thing that turns a request into a response" and "a wrapper that adds behavior around one". axum, tonic, and tower-http are built on it, and it is the model behind the middleware design in [`09-architecture/02-plugin.md`](../09-architecture/02-plugin.md). This file explains the trait, why `poll_ready` exists, and the one cloning gotcha everybody hits.

## What to learn

### The `Service` trait
```rust
pub trait Service<Request> {
    type Response;
    type Error;
    type Future: Future<Output = Result<Self::Response, Self::Error>>;

    fn poll_ready(&mut self, cx: &mut Context<'_>) -> Poll<Result<(), Self::Error>>;
    fn call(&mut self, req: Request) -> Self::Future;
}
```
A service is an async function with two extra ideas. `poll_ready` is **backpressure built into the type**: a service can say "not ready yet" (a concurrency limit is full, a pool has no free connection) before you hand it a request. `call` then starts the work and returns a future. The contract is that you call `call` only after `poll_ready` returned `Ready(Ok(()))`.

`Response`, `Error`, and `Future` are associated types, not generic parameters, because for a given service and request type there is exactly one answer ([`03-rust/07-traits-and-generics.md`](../03-rust/07-traits-and-generics.md)). The request type is a generic parameter so one service can accept several request types.

Gotcha: **hyper 1.x has its own, simpler `Service` trait** (`hyper::service::Service`): `fn call(&self, req: Request) -> Self::Future`, with `&self` and no `poll_ready`. `hyper_util::service::TowerToHyperService` adapts a tower service to it, and `service_fn` builds a hyper service from a closure. Mixing the two in one code base is where most of the "trait bound not satisfied" errors come from. Know which `Service` a signature means ([`05-http-stack/02-hyper.md`](../05-http-stack/02-hyper.md)).

### `Layer`: wrapping a service
A `Layer` takes a service and returns a new service that wraps it:

```rust
pub trait Layer<S> {
    type Service;
    fn layer(&self, inner: S) -> Self::Service;
}
```
`tower::ServiceBuilder` stacks layers. The first layer you add is the **outermost**; a request passes through the layers in the order you wrote them, reaches the inner service, and the response comes back through them in reverse:

```rust
let svc = tower::ServiceBuilder::new()
    .layer(TraceLayer)                                   // outermost: sees everything
    .timeout(Duration::from_secs(5))                     // each call must finish in 5 s
    .concurrency_limit(100)                              // at most 100 in flight
    .service(upstream_client);
```
Order matters. `.timeout(5s).retry(policy)` puts a 5-second budget on the *whole* retry sequence; `.retry(policy).timeout(5s)` gives *each attempt* 5 seconds, so three attempts can take 15. A subtler point: a layer's timeout covers only the future returned by `call`. Time spent in `poll_ready` waiting for a free concurrency permit is outside it, in either order, so if you want queueing time counted you must put `tokio::time::timeout` around `svc.ready().await` and the call together at the call site. The stock layers map straight onto proxy concerns: `timeout` ([`06-proxy/01-upstream.md`](../06-proxy/01-upstream.md)), `retry` ([`06-proxy/05-retry.md`](../06-proxy/05-retry.md)), `limit` (concurrency and rate, [`07-security/07-ratelimit.md`](../07-security/07-ratelimit.md)), and `load_shed` ([`07-security/11-load-shedding.md`](../07-security/11-load-shedding.md)). `tower-http` adds tracing, compression, and CORS.

### Writing a middleware by hand
A middleware is a struct that holds the inner service and implements `Service` by delegating:

```rust
struct Logging<S> { inner: S }

impl<S, Req> Service<Req> for Logging<S>
where S: Service<Req>, Req: std::fmt::Debug {
    type Response = S::Response;
    type Error = S::Error;
    type Future = S::Future;                 // reuse the inner future when you only act before it

    fn poll_ready(&mut self, cx: &mut Context<'_>) -> Poll<Result<(), Self::Error>> {
        self.inner.poll_ready(cx)            // always delegate readiness
    }
    fn call(&mut self, req: Req) -> Self::Future {
        tracing::info!(?req, "request");
        self.inner.call(req)
    }
}
```
If the middleware must do something *after* the inner future finishes, you need a new future type. On stable Rust you cannot name the type of an `async` block in an associated type, so you either write a small named future (usually with `pin-project`) or return `Pin<Box<dyn Future<...>>>` and pay the allocation described in [`03-rust/18-async-traits.md`](../03-rust/18-async-traits.md).

### The `poll_ready` and `Clone` gotcha
`call` takes `&mut self` but returns a future that usually outlives the borrow, so the future cannot hold `self`. The tempting fix is `let mut inner = self.inner.clone();` and moving the clone into an `async move` block. That is subtly wrong: you called `poll_ready` on the *original*, and a fresh clone is not guaranteed to be ready (a clone of a service that reserved a concurrency permit starts without it). The pattern from the tower docs is to swap, so the instance that was made ready is the one that runs:

```rust
fn call(&mut self, req: Req) -> Self::Future {
    let clone = self.inner.clone();
    let mut inner = std::mem::replace(&mut self.inner, clone);  // `inner` is the ready one
    Box::pin(async move { inner.call(req).await })
}
```

### How this relates to hyper, `pingora`, and your plugin design
Tower is a way to compose behavior *around* a protocol library; hyper handles HTTP and a tower stack sits in the service slot. Pingora does not use tower: its `ProxyHttp` trait is a set of callbacks the framework calls at fixed points in the request lifecycle ([`19-reading-source/pingora/reading-guide.md`](../19-reading-source/pingora/reading-guide.md)). The two designs trade differently. A tower stack is built from generic types, so it is statically dispatched with no per-request allocation, but the stack's type grows with every layer and layers cannot be chosen at runtime. A `Vec<Box<dyn Middleware>>` ([`09-architecture/02-plugin.md`](../09-architecture/02-plugin.md)) can be assembled from config at runtime at the cost of the boxed-future allocation per call.

## Practice
Build these in order.

1. Read the docs of `hyper::service::Service` and `tower::Service` side by side. **Done when** you have written down three differences and what each design makes the caller responsible for.
2. Write `Logging<S>` as above and wrap a `tower::service_fn` that returns a response. **Done when** a log line appears for each call and the whole thing compiles with `tower = { version = "0.5", features = ["util", "timeout", "limit"] }`.
3. Build `ServiceBuilder::new().timeout(1s).concurrency_limit(2).service(slow_service)` where `slow_service` takes 2 s, and make five calls at once, each doing `svc.ready().await?` and then `call`. **Done when** you have seen two calls run while the other three wait for `poll_ready`, and the running ones fail with the elapsed error.
4. Time how long the waiting calls took from the start of `ready()` to their result, then wrap `ready().await` and `call` together in `tokio::time::timeout`. **Done when** you can show from your measurements that the layer's timeout did not count the wait for a permit, and the call-site timeout did.
5. Implement a middleware whose future must act after the inner call, using the `mem::replace` pattern. **Done when** you can state in one sentence what would go wrong if you used a plain `clone()` with a service that reserves a permit in `poll_ready`.
6. In [`labs/14-plugin`](../../labs/14-plugin), implement the same two or three middlewares as a tower stack and as `Vec<Box<dyn Middleware>>`. **Done when** a `criterion` benchmark ([`03-rust/16-testing-idioms.md`](../03-rust/16-testing-idioms.md)) shows the per-request cost of each, and you have written down which one you would ship and why.

---

<!-- nav -->
← Previous: [`04-runtime/06-async-io.md`](06-async-io.md) · [Index](00-README.md)
