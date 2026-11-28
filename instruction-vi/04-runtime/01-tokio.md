# Tokio Internals

Reactor, executor, scheduler.

## What to learn

### Reactor
Reactor sở hữu event source của OS (epoll trên Linux, xem
[`02-linux/14-epoll.md`](../02-linux/14-epoll.md)) và biến readiness event thành wakeup. Mỗi
`TcpStream`/`TcpListener` đăng ký fd của nó với reactor một lần; khi
epoll báo fd readable, reactor tìm `Waker` gắn với task đang block trên
fd đó và gọi `.wake()`. Reactor không chạy code của bạn — nó chỉ quyết
định *khi nào* một task xứng đáng được `poll()` lần nữa.

### Executor & work-stealing scheduler
Executor multi-threaded của tokio chạy N worker thread, mỗi thread có
một run queue cục bộ, cộng một global injection queue. Worker rảnh sẽ steal task từ queue của worker bận thay vì block, giữ CPU bận rộn mà không
cần một lock trung tâm cho mỗi lần schedule. `tokio::spawn` đặt một task
vào local queue của worker hiện tại; rẻ, nhưng nghĩa là một đợt spawn dồn
dập từ một connection có thể khiến các worker khác chờ không có việc cho tới lần steal kế tiếp.

```rust
#[tokio::main] // runtime multi-threaded, mặc định một worker mỗi core
async fn main() {
    tokio::spawn(handle_connection(socket)); // được schedule trên một worker nào đó, không nhất thiết là worker này
}
```

### Blocking work vs `spawn_blocking`
Một điểm `.await` là một lời hứa rằng lần poll hiện tại sẽ không block OS
thread. Bất cứ thứ gì có thể thực sự block (sync file I/O, nén tốn CPU
nặng, một mutex blocking, một lời gọi vào thư viện C đồng bộ) phải đi qua
`tokio::task::spawn_blocking`, chạy nó trên một thread pool blocking
riêng. Quên điều này là cách phổ biến nhất vô tình làm nghẽn toàn bộ một
worker thread — và mọi task được schedule trên worker đó — dưới tải.

### Vì sao `tokio::spawn` cần `move` (`'static` + `Send`)
`tokio::spawn` giao future cho một worker thread nào đó rồi trả về ngay, nên task
có thể vẫn đang chạy khi hàm đã spawn nó đã return. Vì vậy future phải là
`'static`: nó không được borrow bất cứ thứ gì từ stack frame của nơi spawn. Nó
cũng phải là `Send`, vì một worker khác với worker hiện tại có thể nhận nó (và
sau mỗi `.await`, lại có thể được resume trên một worker khác nữa).

```rust
let n = 5;
tokio::spawn(async move { println!("{n}"); }); // `move` copies/moves n into the task
// without `move`: error — the async block may outlive `n`
```

Quy tắc này cũng đúng với `std::thread::spawn(|| ...)`. Dữ liệu dùng chung được
đưa vào bằng cách move một handle sở hữu được (một bản clone của `Arc`, một
channel sender), không phải bằng borrow. Phần `Fn`/`FnMut`/`FnOnce` của
closure nằm ở [`03-rust/09-iterators-and-closures.md`](../03-rust/09-iterators-and-closures.md):
`move` nói về việc *giá trị được bắt nằm ở đâu*, không liên quan tới việc
closure implement trait `Fn*` nào.

### Cooperative scheduling & starvation
Tokio giới hạn số lần poll cho mỗi task trước khi buộc nó nhường lại cho
scheduler (`tokio::task::coop`), nên một task luôn sẵn sàng ngay lập tức
(ví dụ một vòng lặp chặt trên một channel trong-memory) không thể độc
chiếm một worker thread mãi mãi. Điều này quan trọng với một proxy: một
connection upstream nóng đang bơm dữ liệu không nên làm đói các task health
check trên cùng worker.

### Vì sao điều này quan trọng với một proxy
Một reverse proxy về bản chất là "đọc từ một socket, ghi vào một socket
khác, lặp lại, nhân với hàng chục ngàn connection." Việc của tokio là làm
cho điều đó rẻ: một task cho mỗi connection (không phải một thread), I/O
non-blocking multiplex qua một nhúm OS thread, và một scheduler giữ mọi
core bận rộn. Làm sai sự phân chia reactor/executor (ví dụ block một
worker thread) làm suy giảm mọi connection trên worker đó, không chỉ connection
chậm.

## Practice
1. Trong executor tự viết tay bạn sẽ xây ở bài tập [`03-rust/05-async.md`](../03-rust/05-async.md)
   (một scratch project, không thuộc workspace này), poll một `Vec`
   future trong một vòng lặp với một waker no-op, và quan sát nó
   busy-spin thay vì sleep — đây chính là *lý do* một reactor + waker thật
   sự tồn tại.
2. Trong [`labs/00-tcp-server`](../../labs/00-tcp-server), log OS thread ID nào xử lý mỗi connection
   (`std::thread::current().id()`) và xác nhận các connection được rải đều
   trên các worker.
3. Cố tình gọi một `std::thread::sleep` blocking bên trong một handler
   async trong `tcp-server` và quan sát các connection khác bị nghẽn; sửa
   nó bằng `tokio::time::sleep` rồi lại bằng `spawn_blocking`, và so
   sánh.
4. Đọc metrics worker của tokio (`tokio::runtime::Handle::metrics()`;
   riêng steal count cần `RUSTFLAGS="--cfg tokio_unstable"`, tập con
   stable chỉ có số worker, số task còn sống, và độ sâu global queue) và in
   steal count dưới tải đồng thời.

---

<!-- nav -->
← Trước: [`04-runtime/00-README.md`](00-README.md) · [Mục lục](00-README.md) · Tiếp theo: [`04-runtime/02-waker.md`](02-waker.md) →
