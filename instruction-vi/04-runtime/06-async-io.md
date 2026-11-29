# Async I/O: AsyncRead, AsyncWrite, and Splitting Streams

Mọi byte một proxy chuyển đi đều qua hai trait: `AsyncRead` và `AsyncWrite`. File này giải thích hợp đồng của chúng (gồm cả những chỗ dễ gây bug: short write, EOF, flush), cách TLS gắn vào sau cùng hai trait đó, và các helper của tokio dựng một TCP tunnel từ chúng.

## What to learn

### Hai trait và các extension method của chúng
`tokio::io::AsyncRead` và `AsyncWrite` là bản async của `std::io::Read` và `Write`. Các method lõi theo kiểu poll, đúng như `Future::poll` ([`04-runtime/02-waker.md`](02-waker.md)): hoặc đạt được tiến triển, hoặc đăng ký waker của task rồi trả về `Poll::Pending`.

```rust
fn poll_read(self: Pin<&mut Self>, cx: &mut Context<'_>, buf: &mut ReadBuf<'_>) -> Poll<io::Result<()>>;
fn poll_write(self: Pin<&mut Self>, cx: &mut Context<'_>, buf: &[u8]) -> Poll<io::Result<usize>>;
fn poll_flush(self: Pin<&mut Self>, cx: &mut Context<'_>) -> Poll<io::Result<()>>;
fn poll_shutdown(self: Pin<&mut Self>, cx: &mut Context<'_>) -> Poll<io::Result<()>>;
```
Bạn hiếm khi gọi chúng trực tiếp. Bạn gọi các helper `async` của `AsyncReadExt` và `AsyncWriteExt`: `read`, `read_exact`, `read_buf`, `read_to_end`, `write`, `write_all`, `flush`, `shutdown`. `ReadBuf` theo dõi phần nào của buffer đã được khởi tạo, nên một lần read không phải zero bộ nhớ trước.

Hợp đồng có bốn chi tiết gây bug thật:

- **`read` trả về `Ok(0)` nghĩa là EOF**, tức peer đã đóng phía write của nó, *trừ khi buffer bạn đưa vào là rỗng*. Một buffer dài 0 cũng trả về `Ok(0)`, nhìn y hệt. Một parser gọi `read` vào buffer không còn chỗ trống rồi coi `0` là "đã đóng" sẽ làm rớt những connection còn khỏe.
- **`write` có thể ghi ít byte hơn bạn đưa** (short write, [`01-network/12-tcp.md`](../01-network/12-tcp.md)). Nó trả về số byte đã nhận. `write_all` lặp cho tới khi ghi hết.
- **`flush` không phải `shutdown`.** `flush` đẩy dữ liệu đang buffer xuống. `shutdown` đóng phía write: với TCP nó gửi FIN, còn với TLS stream nó gửi `close_notify` trước.
- **Drop một buffered writer không flush nó.** Destructor không thể `.await`, nên những byte cuối trong một `BufWriter` đơn giản là mất nếu bạn quên `flush().await` trước khi drop.

### Viết code theo trait, không theo `TcpStream`
Một hàm nhận `R: AsyncRead + Unpin` và `W: AsyncWrite + Unpin` chạy được với `TcpStream`, `tokio_rustls::server::TlsStream<TcpStream>`, `UnixStream`, và một cặp `tokio::io::duplex` trong bộ nhớ. Đó là thiết kế cho phép TLS termination gắn vào proxy: TLS stream *bọc* TCP stream và implement cùng hai trait, nên code HTTP bên trên không phải đổi ([`01-network/19-tls.md`](../01-network/19-tls.md)). Đó cũng là cách test một connection handler mà không mở socket: `tokio::io::duplex(1024)` cho bạn hai đầu nối nhau trong bộ nhớ ([`03-rust/16-testing-idioms.md`](../03-rust/16-testing-idioms.md)).

Vì sao cần `Unpin`? Các method poll nhận `Pin<&mut Self>`, còn các helper tiện như `read`/`write_all` cần re-borrow stream ở mỗi lần gọi, việc chỉ làm được với type `Unpin` ([`03-rust/06-pin.md`](../03-rust/06-pin.md)). `TcpStream` và TLS stream là `Unpin`. Nếu bạn giữ một stream `!Unpin`, hãy bọc nó bằng `Box::pin` hoặc `tokio::pin!`.

Gotcha: hyper 1.x không dùng trait của tokio. Nó tự định nghĩa `hyper::rt::Read` và `Write`, và `hyper_util::rt::TokioIo` là adapter: `TokioIo::new(tcp_stream)`. Bạn sẽ gặp nó trong mọi server và client xây trên [`05-http-stack/02-hyper.md`](../05-http-stack/02-hyper.md). Một body của hyper cũng không phải `AsyncRead`: nó là một stream các frame.

### Tách một stream thành reader và writer
Một proxy thường cần một task đọc trong khi task khác ghi. Có ba cách lấy hai nửa, với chi phí khác nhau:

- **`stream.split()`** trên `TcpStream` mượn hai nửa từ `&mut stream`. Không allocate, nhưng cả hai nửa phải ở trong cùng một task.
- **`stream.into_split()`** trả `OwnedReadHalf` và `OwnedWriteHalf`. Không có lock, và mỗi nửa có thể chuyển sang task riêng. Drop nửa write sẽ shutdown phía write của connection.
- **`tokio::io::split(stream)`** dùng được cho mọi `AsyncRead + AsyncWrite`, kể cả TLS stream. Bên trong nó đặt stream sau một lock, nên tốn thêm một chút.

### Copy: `copy` và `copy_bidirectional`
`tokio::io::copy(&mut reader, &mut writer)` copy một chiều cho tới khi reader gặp EOF rồi trả về số byte. Nó **không** shutdown writer. `tokio::io::copy_bidirectional(&mut a, &mut b)` copy cả hai chiều trong một future. Khi một chiều gặp EOF, nó shutdown phía write của bên kia và tiếp tục copy chiều ngược lại cho tới khi xong. Nó trả về `(a_to_b, b_to_a)`. Đây là lõi của một L4 TCP proxy và của một tunnel `CONNECT` ([`05-http-stack/02-hyper.md`](../05-http-stack/02-hyper.md)): half-close đã được xử lý giùm bạn.

```rust
let (to_upstream, to_client) = tokio::io::copy_bidirectional(&mut client, &mut upstream).await?;
```
Gotcha:
- `copy_bidirectional` **không có timeout**. Một connection không có gì chuyển động sẽ mở mãi. Bọc cả lời gọi trong `tokio::time::timeout` sẽ giết cả những lần truyền dài mà khỏe mạnh; bạn cần một idle timeout được reset mỗi khi có hoạt động, nghĩa là tự viết vòng copy hoặc bọc stream trong một type ghi lại lần hoạt động cuối ([`07-security/10-slowloris.md`](../07-security/10-slowloris.md)).
- Mỗi chiều dùng một buffer nội bộ 8 KiB. `copy_bidirectional_with_sizes` cho phép chọn kích thước khác; 100 000 connection với hai buffer mỗi cái là một lượng bộ nhớ thật ([`14-memory/04-buffer-pool.md`](../14-memory/04-buffer-pool.md)).
- Nó trả về ở lỗi I/O đầu tiên từ bất kỳ phía nào, và không cho biết phía nào lỗi.

### Backpressure đi kèm với các trait
Khi peer đọc chậm, receive window trong kernel của nó đầy, rồi send buffer của socket bạn đầy, và `poll_write` trả về `Poll::Pending`. Một vòng `copy` đang chờ ghi sẽ không đọc từ phía bên kia, nên client chậm làm chậm tốc độ bạn đọc từ upstream thay vì làm bộ nhớ của bạn phình ra. Thiết kế phá điều này là hai task nối nhau bằng một unbounded channel: reader không bao giờ phải chờ, và queue lớn dần cho tới khi process hết bộ nhớ. Một buffer có giới hạn, hoặc một vòng lặp kiểu `copy`, giữ áp lực đúng chỗ ([`07-security/11-load-shedding.md`](../07-security/11-load-shedding.md)). Công thức "client chỉ gửi mà không đọc" trong [`12-testing/06-lab-environment.md`](../12-testing/06-lab-environment.md) là bài test cho điều này.

### Cancellation safety của các helper
Bên trong `select!` ([`04-runtime/04-structured-concurrency.md`](04-structured-concurrency.md)), `read` và `write` là cancel-safe: nếu nhánh kia thắng thì không byte nào bị tiêu thụ hay mất. `read_exact` và `write_all` thì **không**: khi bị drop, chúng có thể đã lấy một phần dữ liệu vào state của riêng mình, và lần gọi sau bắt đầu sai vị trí. Khi bạn `select!` giữa việc đọc một frame và một tín hiệu shutdown, hãy đọc vào buffer của chính bạn bằng `read`/`read_buf` rồi parse từ đó.

## Practice
Làm theo thứ tự này.

1. Viết một echo handler generic trên `R: AsyncRead + AsyncWrite + Unpin` và test nó với `tokio::io::duplex(64)`, không dùng socket. **Done when** cùng hàm đó cũng chạy được trên một `TcpStream` thật trong [`labs/00-tcp-server`](../../labs/00-tcp-server).
2. Viết một wrapper `AsyncWrite` nhỏ chỉ nhận tối đa một byte mỗi `poll_write`. **Done when** một lần `write` trả về 1 và `write_all` vẫn giao đủ cả message, được chứng minh bằng một test.
3. Gọi `read` với một slice rỗng trên một connection đang mở. **Done when** bạn đã thấy `Ok(0)` trên một stream còn khỏe và nói được parser nên tránh nhầm nó với EOF thế nào.
4. Dùng một cặp `duplex`, chạy `copy` rồi `copy_bidirectional`. **Done when** bạn chỉ ra được rằng riêng `copy` để writer mở, còn `copy_bidirectional` truyền half-close đi và trả về cả hai số byte.
5. Dựng một TCP tunnel bằng `copy_bidirectional` trong [`labs/05-reverse-proxy`](../../labs/05-reverse-proxy), rồi thêm idle timeout. **Done when** một connection `nc` không có traffic bị đóng sau N giây, còn một lần truyền vẫn đang gửi thì không.
6. Gửi 1 GiB qua tunnel của bạn tới một client không bao giờ đọc (xem [`12-testing/06-lab-environment.md`](../12-testing/06-lab-environment.md)). **Done when** `VmRSS` của proxy giữ phẳng và bạn giải thích được `poll_write` nào đang pending.
7. Bọc một writer trong `BufWriter`, ghi một message ngắn, drop nó mà không `flush`, rồi xem peer nhận được gì. **Done when** các byte bị thiếu và cách sửa (`flush().await`) đã được thêm vào.
8. Terminate TLS trong [`labs/07-tls`](../../labs/07-tls) và đưa `TlsStream` cho chính hàm generic ở bước 1. **Done when** nó chạy không cần sửa và `openssl s_client` báo đóng sạch chứ không phải EOF bất ngờ, nhờ bạn đã gọi `shutdown`.

---

<!-- nav -->
← Trước: [`04-runtime/05-runtime-comparisons.md`](05-runtime-comparisons.md) · [Mục lục](00-README.md) · Tiếp theo: [`04-runtime/07-tower-service.md`](07-tower-service.md) →
