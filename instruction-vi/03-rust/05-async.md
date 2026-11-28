# Async/Future

## What to learn

### Trait `Future`
`async fn` chỉ là cú pháp rút gọn cho một hàm trả về `impl Future<Output = T>`.
`Future` có đúng một method bắt buộc:
`poll(self: Pin<&mut Self>, cx: &mut Context) -> Poll<T>`, trả về
`Poll::Ready(value)` hoặc `Poll::Pending`. Không có gì chạy cho tới khi một thứ
khác gọi `poll`. Bản thân một `Future` chỉ là một state machine bị động, không
phải một đơn vị công việc đã được lên lịch. Vì vậy thân của một hàm async
không chạy chút nào cho tới khi nó được `.await` hoặc được spawn.

```rust
async fn fetch(id: u64) -> Response { /* ... */ }

let fut = fetch(1); // nothing has run yet — fut is just a value
let resp = fut.await; // NOW it runs, possibly suspending at internal .await points
```

### Async/await desugaring và state machine
Compiler biến thân một `async fn` thành một struct vô danh implement `Future`,
với một enum variant cho mỗi điểm suspension (`.await`). Mỗi variant chỉ giữ
những local variable còn cần dùng sau điểm đó. Vì thế kích thước của future được
cố định lúc compile, và các local còn sống qua `.await` phải thỏa mọi bound mà
future cần (thường là `Send`, nếu bạn định `tokio::spawn` nó). Xem
[`03-rust/02-lifetimes.md`](02-lifetimes.md) để biết chuyện gì xảy ra khi một
trong các local đó là một borrow.

### Cooperative scheduling và blocking
Executor của tokio là cooperative: một task chạy cho tới khi trả về
`Poll::Pending` (thường vì đang chờ I/O) hoặc hoàn tất. Nó không bao giờ bị cắt
ngang giữa một lần poll. Nếu bạn gọi một hàm *blocking* thật sự
(`std::thread::sleep`, sync file I/O, một vòng lặp nặng CPU) bên trong một async
fn, cả worker thread bị nghẽn và mọi task khác lên lịch trên nó bị bỏ đói. Đây là
một trong những bug tokio thực tế hay gặp nhất trong proxy: một connection làm
DNS hoặc disk I/O đồng bộ, và âm thầm làm nghẽn các connection không liên quan
đang dùng chung thread đó.

```rust
// WRONG in async code: blocks the whole worker thread
std::thread::sleep(std::time::Duration::from_secs(1));

// RIGHT: yields control back to the executor while waiting
tokio::time::sleep(std::time::Duration::from_secs(1)).await;

// For unavoidable blocking work (sync I/O, heavy CPU):
tokio::task::spawn_blocking(|| { /* do_blocking_work() */ });
```

### Cancellation: drop chính là cancel
Drop một `Future` trước khi nó xong là hủy nó ngay, tại bất kỳ điểm `.await` nào
nó đang dừng. Không có callback dọn dẹp nào ngoài `Drop` thông thường.
`tokio::select!` và timeout (`tokio::time::timeout`) dựa hoàn toàn vào cơ chế
này: future của nhánh "thua" đơn giản là bị drop. Vì vậy code async phải viết
sao cho việc bị drop giữa chừng không bao giờ để lại shared state không nhất
quán. Ví dụ, một request gửi dở tới upstream phải được hoàn tất hẳn, hoặc bỏ dở
một cách an toàn, và không được để connection ở trạng thái lấp lửng.

```rust
tokio::select! {
    resp = upstream_call() => handle(resp),
    _ = tokio::time::sleep(std::time::Duration::from_secs(5)) => handle_timeout(),
}
// if the timeout branch wins, upstream_call()'s future is dropped mid-flight
```

Gotcha: future bị drop không có nghĩa thao tác ở tầng OS bên dưới (ví dụ một
syscall write đang chạy) được hoàn tác. Cancellation chỉ mang tính hợp tác ở
tầng Rust, không phải ở tầng kernel. Xem [`06-proxy/05-retry.md`](../06-proxy/05-retry.md)
để biết điều này ảnh hưởng thế nào tới tính an toàn của retry (idempotency).

## Practice
1. Tự "desugar" bằng tay: viết một async fn có 2 điểm `.await`, rồi phác ra enum
   mà compiler sẽ sinh cho nó (local nào sống trong variant nào).
2. Chủ động tạo ra một bug executor bị kẹt: gọi `std::thread::sleep` bên trong
   một async task, trên một runtime chỉ có một worker thread, trong khi một task
   khác đang cố chạy tiếp. Quan sát chỗ nghẽn, rồi sửa bằng
   `tokio::time::sleep` hoặc `spawn_blocking`.
3. Viết một `tokio::select!` cho một thao tác thật chạy đua với một timeout. Dùng
   `Drop` impl trên một guard type để xác nhận nhánh thua thật sự bị drop/hủy.
4. Trong một scratch project (nằm ngoài workspace này, vì ở đây không có lab
   riêng cho executor tự viết), implement trait `Future` bằng tay cho một timer
   đơn giản (`poll` trả `Pending` cho tới một deadline, sau đó trả `Ready(())`),
   rồi chạy nó bằng executor do chính bạn viết thay vì của tokio.
5. Trong cùng scratch executor đó, implement một `Waker` (qua `std::task::Wake`
   hoặc `RawWakerVTable`) và một executor với một run-queue duy nhất, chỉ poll
   một task khi waker của nó được gọi. Đây là cơ chế mà
   [`04-runtime/02-waker.md`](../04-runtime/02-waker.md) và reactor của tokio đều
   xây trên đó.

---

<!-- nav -->
← Trước: [`03-rust/04-sync.md`](04-sync.md) · [Mục lục](00-README.md) · Tiếp theo: [`03-rust/06-pin.md`](06-pin.md) →
