# Pin

## What to learn

### Vì sao Pin tồn tại: self-referential future
Khi một `async fn` được biến thành một struct state machine (xem
[`03-rust/05-async.md`](05-async.md)), struct đó có thể borrow từ chính các
field của nó. Ví dụ, một local variable ở đoạn đầu hàm bị borrow bởi một biểu
thức `.await` ở đoạn sau, và cả hai cùng được lưu trong một struct do compiler
sinh ra. Một struct như vậy không được phép di chuyển trong bộ nhớ sau khi các
tham chiếu nội bộ đã được thiết lập, vì sau khi di chuyển, tham chiếu nội bộ vẫn
trỏ vào vị trí cũ. `Pin<P>` là một wrapper quanh một pointer type, và nó giữ
đúng một đảm bảo: đã pin rồi thì đối tượng được trỏ tới không di chuyển nữa (với
các type không phải `Unpin`). Chính đảm bảo đó làm cho việc poll một
self-referential future trở nên sound.

```rust
// Conceptually, an async fn awaiting across a borrow generates something like:
struct GeneratedFuture<'a> {
    local: String,
    borrow: &'a str, // borrows `local`, a sibling field — self-referential
}
// This shape is only sound to poll if it's guaranteed never to move: hence Pin.
```

### `Unpin`: trường hợp phổ biến
Phần lớn các type là `Unpin` (tự động implement cho mọi thứ không chứa cấu trúc
self-referential). Di chuyển chúng luôn ổn, và `Pin<&mut T>` với `T: Unpin` hoạt
động y hệt `&mut T` (bạn còn lấy lại được `&mut T` qua `Pin::get_mut`). Bạn chỉ
cần cân nhắc kỹ các type `!Unpin` khi tự implement `Future` cho một thứ giữ
tham chiếu vào chính nó. Code ứng dụng thông thường gần như không bao giờ viết
`Pin` bằng tay; nó chỉ xuất hiện trong signature của `Future::poll` và trong code
của executor.

```rust
fn poll(self: std::pin::Pin<&mut Self>, cx: &mut std::task::Context<'_>) -> std::task::Poll<()> {
    // `self` is guaranteed not to move again while pending
    std::task::Poll::Pending
}
```

### `Pin<Box<dyn Future<Output = T>>>`
Box một future rồi pin cái box đó là cách chuẩn để lưu một future nằm trên heap
và dùng dynamic dispatch. Ví dụ: task queue của một executor tự viết, hoặc một
hàm trả về "một future nào đó, không cần biết type cụ thể" mà không dùng
`async fn` trong trait. `Box::pin` allocate trên heap và pin ngay, nên không còn
câu hỏi giá trị có bị di chuyển trên stack về sau hay không.

```rust
struct Task {
    future: std::pin::Pin<Box<dyn std::future::Future<Output = ()> + Send>>,
}

let task = Task { future: Box::pin(async { /* ... */ }) };
```

Gotcha: `Pin` chỉ ngăn việc di chuyển *đối tượng được trỏ tới*, nó không nói gì
về thread-safety. Một boxed future vẫn cần `+ Send` trong kiểu trait object nếu
executor của bạn poll task từ một thread pool (executor của tokio làm vậy). Nếu
lẫn hai chuyện này, bạn sẽ gặp một lỗi compiler về `Send` rất khó hiểu, mà thực
ra do thiếu bound trên trait object chứ không liên quan tới bản thân `Pin`.

## Practice
1. Viết một struct self-referential `!Unpin` tối giản (không dùng async) bằng
   `PhantomPinned`, pin nó bằng `Box::pin`, rồi xem compiler từ chối khi bạn thử
   di chuyển nó.
2. Trong bài executor tự viết ở [`03-rust/05-async.md`](05-async.md), định nghĩa
   type `Task` của bạn là `Pin<Box<dyn Future<Output = ()> + Send>>` và implement
   run-queue của executor xoay quanh nó.
3. Giải thích bằng lời của bạn (một comment cũng được) vì sao `Future::poll`
   nhận `self: Pin<&mut Self>` thay vì `&mut self` thông thường. Hãy liên hệ với
   struct self-referential trong [`03-rust/05-async.md`](05-async.md).
4. Đọc docs của thư viện chuẩn cho `Pin::get_mut` và `Pin::new_unchecked`, rồi
   viết ra chính xác invariant nào mà `new_unchecked` bắt bạn phải tự giữ đúng
   (nó là unsafe, xem [`03-rust/03-unsafe.md`](03-unsafe.md)).

---

<!-- nav -->
← Trước: [`03-rust/05-async.md`](05-async.md) · [Mục lục](00-README.md) · Tiếp theo: [`03-rust/07-traits-and-generics.md`](07-traits-and-generics.md) →
