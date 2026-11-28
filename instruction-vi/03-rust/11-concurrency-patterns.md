# Concurrency Patterns: Channels and Message Passing

## What to learn

### Shared state vs. message passing
[`03-rust/04-sync.md`](04-sync.md) đã nói về shared state kiểu `Arc<Mutex<_>>`:
nhiều task cùng đọc/ghi một vùng nhớ dưới một lock. Cách còn lại là message
passing: các task không dùng chung bộ nhớ mà gửi giá trị cho nhau qua một channel,
và tại mỗi thời điểm chỉ có một task sở hữu dữ liệu. Mô hình ownership của Rust
làm message passing đặc biệt dễ suy luận. Gửi một giá trị vào channel là một
move thật sự, nên sender không thể chạm vào nó nữa, do cấu trúc của ngôn ngữ chứ
không phải do quy ước.

### Các loại channel của tokio, và khi nào dùng loại nào
- `mpsc`: nhiều sender, một receiver. Đây là hàng đợi công việc mặc định (nhiều
  connection handler đổ vào một task tổng hợp).
- `oneshot`: đúng một giá trị, đúng một lần. Đây là cách chuẩn để nhận một *phản
  hồi* từ một task bạn đã spawn (đặt một `oneshot::Sender` vào trong message
  request, rồi `.await` `oneshot::Receiver` tương ứng để lấy kết quả).
- `broadcast`: một-tới-nhiều, mọi receiver đều nhận mọi message (ví dụ phát tín hiệu
  reload config tới mọi connection handler, xem
  [`09-architecture/03-config.md`](../09-architecture/03-config.md)).
- `watch`: giống broadcast nhưng chỉ giữ giá trị *mới nhất*. Receiver vào muộn chỉ
  thấy trạng thái hiện tại, không có backlog (ví dụ trạng thái health-check hiện
  tại, hoặc snapshot config mà mỗi request handler đọc).

```rust
let (tx, rx) = tokio::sync::oneshot::channel();
tokio::spawn(async move {
    let result = do_upstream_call().await;
    let _ = tx.send(result); // ignore send error: receiver may have been dropped (caller cancelled)
});
let result = rx.await?;
```
Gotcha: gửi vào một channel `mpsc` có giới hạn (bounded) tự nó là một điểm
`.await`, và có thể chặn vô thời hạn nếu receiver chậm hoặc bị kẹt. Đó là
backpressure đúng nghĩa, nhưng cũng có nghĩa là một lần gửi trên channel bounded
phải được cân nhắc về cancellation-safety như mọi thao tác "chờ một peer chậm"
khác: hãy cho nó chạy đua với `tokio::select!` và một timeout, giống phần bàn về
cancellation trong [`03-rust/05-async.md`](05-async.md).

### Actor pattern
Một "actor" là một task sở hữu riêng một phần state, và chỉ cho bên ngoài tiếp cận
nó qua message trên một channel. Không cần `Mutex`, vì chỉ có đúng task đó chạm
trực tiếp vào state. Cách này đổi lock contention lấy chi phí message passing (một
vòng đi-về qua channel, cộng một lần nhảy task). Nó hợp tự nhiên với những thứ có
invariant dễ bị vi phạm nếu sửa dở dang: sliding window của một rate limiter
([`07-security/07-ratelimit.md`](../07-security/07-ratelimit.md)), một config
store có thể hot-reload ([`09-architecture/03-config.md`](../09-architecture/03-config.md)),
free-list của một connection pool ([`06-proxy/01-upstream.md`](../06-proxy/01-upstream.md)).

```rust
enum PoolMsg { Acquire(tokio::sync::oneshot::Sender<Conn>), Release(Conn) }

async fn pool_actor(mut rx: tokio::sync::mpsc::Receiver<PoolMsg>) {
    let mut free: Vec<Conn> = Vec::new();
    while let Some(msg) = rx.recv().await {
        match msg {
            PoolMsg::Acquire(reply) => { if let Some(c) = free.pop() { let _ = reply.send(c); } }
            PoolMsg::Release(conn) => free.push(conn),
        }
    }
}
```

### Chọn shared state hay actor
Nếu critical section ngắn và contention thấp, `Arc<Mutex<_>>` đơn giản hơn và
thường nhanh hơn, vì không phải nhảy task thêm. Nếu state có invariant không tầm
thường và dễ hỏng khi sửa dở, hoặc bạn muốn một điểm tuần tự hóa rõ ràng và dễ
đo đạc, thì actor thường đáng với cái giá phải trả về throughput. Không cách nào
là "idiomatic" duy nhất: một codebase proxy thật dùng cả hai, tùy từng component.

## Practice
1. Xây một vòng request/reply bằng `oneshot`: spawn một worker xử lý và trả lời, để
   caller await câu trả lời đó. Sau đó drop receiver sớm (giả lập cancellation) và
   xác nhận `tx.send()` của worker fail một cách vô hại thay vì panic.
2. Implement connection pool của [`06-proxy/01-upstream.md`](../06-proxy/01-upstream.md)
   hai lần: một lần dưới dạng `Arc<Mutex<Vec<Conn>>>`, một lần dưới dạng actor đứng
   sau một channel `mpsc`. Load-test cả hai và so sánh latency/throughput khi có
   contention.
3. Dùng `tokio::sync::watch` để phát một tín hiệu reload config tới vài task
   "handler" đang chạy. Xác nhận một handler được spawn *sau* lần cập nhật cuối vẫn
   thấy ngay giá trị hiện tại, chứ không phải chờ lần cập nhật kế tiếp.
4. Tái tạo gotcha backpressure của `mpsc` bounded: làm receiver chậm một cách nhân
   tạo, gửi từ nhiều task, và quan sát các sender bị nghẽn ở `.send().await`. Rồi
   cho một lần gửi chạy đua với `tokio::time::timeout` để giới hạn thời gian caller
   phải chờ.
5. Chọn một component thật của [`proxy`](../../proxy) (rate limiter, connection pool
   hoặc config store), viết ra bạn sẽ chọn pattern nào và vì sao, và dẫn đúng file
   handbook của component đó.

---

<!-- nav -->
← Trước: [`03-rust/10-smart-pointers-and-interior-mutability.md`](10-smart-pointers-and-interior-mutability.md) · [Mục lục](00-README.md) · Tiếp theo: [`03-rust/12-macros.md`](12-macros.md) →
