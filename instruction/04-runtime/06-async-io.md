# Async I/O: AsyncRead, AsyncWrite, and Splitting Streams

Every byte a proxy moves goes through two traits, `AsyncRead` and `AsyncWrite`. This file explains their contract (including the parts that bite: short writes, EOF, flush), how TLS slots in behind the same traits, and the tokio helpers that build a TCP tunnel out of them.

## What to learn

### The two traits and their extension methods
`tokio::io::AsyncRead` and `AsyncWrite` are the async cousins of `std::io::Read` and `Write`. Their core methods are poll-style, exactly like `Future::poll` ([`04-runtime/02-waker.md`](02-waker.md)): they either make progress, or register the task's waker and return `Poll::Pending`.

```rust
fn poll_read(self: Pin<&mut Self>, cx: &mut Context<'_>, buf: &mut ReadBuf<'_>) -> Poll<io::Result<()>>;
fn poll_write(self: Pin<&mut Self>, cx: &mut Context<'_>, buf: &[u8]) -> Poll<io::Result<usize>>;
fn poll_flush(self: Pin<&mut Self>, cx: &mut Context<'_>) -> Poll<io::Result<()>>;
fn poll_shutdown(self: Pin<&mut Self>, cx: &mut Context<'_>) -> Poll<io::Result<()>>;
```
You rarely call these. You call the `async` helpers from `AsyncReadExt` and `AsyncWriteExt`: `read`, `read_exact`, `read_buf`, `read_to_end`, `write`, `write_all`, `flush`, `shutdown`. `ReadBuf` tracks which part of a buffer is initialized, so a read does not have to zero memory first.

The contract has four details that cause real bugs:

- **`read` returning `Ok(0)` means EOF**, the peer closed its write side, *unless the buffer you passed was empty*. A zero-length buffer also returns `Ok(0)`, which looks identical. A parser that calls `read` into a buffer with no spare capacity and treats `0` as "closed" drops healthy connections.
- **`write` may write fewer bytes than you gave it** (a short write, [`01-network/12-tcp.md`](../01-network/12-tcp.md)). It returns how many it accepted. `write_all` loops until everything is written.
- **`flush` is not `shutdown`.** `flush` pushes buffered data down. `shutdown` closes the write side: on TCP it sends a FIN, and on a TLS stream it sends `close_notify` first.
- **Dropping a buffered writer does not flush it.** A destructor cannot `.await`, so the last bytes in a `BufWriter` are simply lost if you forget `flush().await` before the drop.

### Write code against the traits, not against `TcpStream`
A function that takes `R: AsyncRead + Unpin` and `W: AsyncWrite + Unpin` works for a `TcpStream`, a `tokio_rustls::server::TlsStream<TcpStream>`, a `UnixStream`, and an in-memory `tokio::io::duplex` pair. That is the design that lets TLS termination slot into a proxy: the TLS stream *wraps* the TCP stream and implements the same two traits, so the HTTP code above it does not change ([`01-network/19-tls.md`](../01-network/19-tls.md)). It is also how you test a connection handler without opening a socket: `tokio::io::duplex(1024)` gives two connected ends in memory ([`03-rust/16-testing-idioms.md`](../03-rust/16-testing-idioms.md)).

Why `Unpin`? The poll methods take `Pin<&mut Self>`, and the convenient `read`/`write_all` helpers need to re-borrow the stream on every call, which they can only do for `Unpin` types ([`03-rust/06-pin.md`](../03-rust/06-pin.md)). `TcpStream` and the TLS stream are `Unpin`. If you hold a `!Unpin` stream, wrap it with `Box::pin` or `tokio::pin!`.

Gotcha: hyper 1.x does not use tokio's traits. It defines its own `hyper::rt::Read` and `Write`, and `hyper_util::rt::TokioIo` is the adapter: `TokioIo::new(tcp_stream)`. You will see it in every server and client built on [`05-http-stack/02-hyper.md`](../05-http-stack/02-hyper.md). A hyper body is also not an `AsyncRead`: it is a stream of frames.

### Splitting a stream into a reader and a writer
A proxy usually needs one task reading while another writes. Three ways to get two halves, with different costs:

- **`stream.split()`** on a `TcpStream` borrows two halves from `&mut stream`. No allocation, but both halves must stay in the same task.
- **`stream.into_split()`** gives `OwnedReadHalf` and `OwnedWriteHalf`. No lock, and each can move to its own task. Dropping the write half shuts down the write side of the connection.
- **`tokio::io::split(stream)`** works for any `AsyncRead + AsyncWrite`, including a TLS stream. It puts the stream behind a lock internally, so it costs a bit more.

### Copying: `copy` and `copy_bidirectional`
`tokio::io::copy(&mut reader, &mut writer)` copies one direction until the reader hits EOF and returns the byte count. It does **not** shut down the writer. `tokio::io::copy_bidirectional(&mut a, &mut b)` copies both directions inside one future. When one direction reaches EOF it shuts down the other side's write half and keeps copying the opposite direction until that finishes too. It returns `(a_to_b, b_to_a)`. This is the core of an L4 TCP proxy and of a `CONNECT` tunnel ([`05-http-stack/02-hyper.md`](../05-http-stack/02-hyper.md)): half-close is handled for you.

```rust
let (to_upstream, to_client) = tokio::io::copy_bidirectional(&mut client, &mut upstream).await?;
```
Gotchas:
- `copy_bidirectional` has **no timeout**. A connection where nothing moves stays open forever. Wrapping the whole call in `tokio::time::timeout` would kill long, healthy transfers; you need an idle timeout that resets on activity, which means writing your own copy loop or wrapping the streams in a type that records the last activity ([`07-security/10-slowloris.md`](../07-security/10-slowloris.md)).
- Each direction uses an internal buffer of 8 KiB. `copy_bidirectional_with_sizes` lets you pick other sizes; 100 000 connections at two buffers each is real memory ([`14-memory/04-buffer-pool.md`](../14-memory/04-buffer-pool.md)).
- It returns on the first I/O error from either side, with no information on which side failed.

### Backpressure comes with the traits
When the peer reads slowly, its kernel receive window fills, then your socket's send buffer fills, and `poll_write` returns `Poll::Pending`. A `copy` loop that is waiting on a write does not read from the other side, so the slow client slows down how fast you read from the upstream instead of making your memory grow. The design that breaks this is two tasks joined by an unbounded channel: the reader never waits, and the queue grows until the process runs out of memory. A bounded buffer, or a loop like `copy`, keeps the pressure where it belongs ([`07-security/11-load-shedding.md`](../07-security/11-load-shedding.md)). The "client that sends but never reads" recipe in [`12-testing/06-lab-environment.md`](../12-testing/06-lab-environment.md) is the test for this.

### Cancellation safety of the helpers
Inside `select!` ([`04-runtime/04-structured-concurrency.md`](04-structured-concurrency.md)), `read` and `write` are cancel-safe: if the other arm wins, no bytes were consumed or lost. `read_exact` and `write_all` are **not**: they may have consumed part of the data into their own state when dropped, and the next call starts at the wrong place. When you `select!` between reading a frame and a shutdown signal, read into your own buffer with `read`/`read_buf` and parse from it.

## Practice
Build these in order.

1. Write an echo handler that is generic over `R: AsyncRead + AsyncWrite + Unpin` and test it with `tokio::io::duplex(64)`, no socket. **Done when** the same function also runs over a real `TcpStream` in [`labs/00-tcp-server`](../../labs/00-tcp-server).
2. Write a small `AsyncWrite` wrapper that accepts at most one byte per `poll_write`. **Done when** a single `write` returns 1 and `write_all` still delivers the whole message, shown by a test.
3. Call `read` with an empty slice on an open connection. **Done when** you have seen `Ok(0)` on a healthy stream and can say how a parser should avoid mistaking it for EOF.
4. Using a `duplex` pair, run `copy` and then `copy_bidirectional`. **Done when** you can show that `copy` alone leaves the writer open, and that `copy_bidirectional` propagates a half-close and returns both byte counts.
5. Build a TCP tunnel with `copy_bidirectional` in [`labs/05-reverse-proxy`](../../labs/05-reverse-proxy), then add an idle timeout. **Done when** an `nc` connection with no traffic is closed after N seconds, while a transfer that keeps sending is not.
6. Send 1 GiB through your tunnel to a client that never reads (see [`12-testing/06-lab-environment.md`](../12-testing/06-lab-environment.md)). **Done when** the proxy's `VmRSS` stays flat and you can explain which `poll_write` is pending.
7. Wrap a writer in `BufWriter`, write a short message, drop it without `flush`, and look at what the peer received. **Done when** the bytes are missing and the fix (`flush().await`) is in place.
8. Terminate TLS in [`labs/07-tls`](../../labs/07-tls) and pass the `TlsStream` to the same generic function from step 1. **Done when** it works unchanged and `openssl s_client` reports a clean close, not an unexpected EOF, because you called `shutdown`.

---

<!-- nav -->
← Previous: [`04-runtime/05-runtime-comparisons.md`](05-runtime-comparisons.md) · [Index](00-README.md) · Next: [`04-runtime/07-tower-service.md`](07-tower-service.md) →
