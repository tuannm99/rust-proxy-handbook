# Iterators and Closures

## What to learn

### Iterator là lazy, và đó là phần zero-cost
`.iter().map(f).filter(g)` dựng một chuỗi các struct adapter, và chúng không làm
gì cho tới khi có thứ gì đó kéo chúng chạy (`.collect()`, một vòng `for`, hoặc
gọi `.next()` trực tiếp). Compiler thường inline và gộp cả chuỗi thành một vòng
lặp duy nhất, không có allocation nào cho chính các adapter. Đó là nghĩa thực tế
của "zero-cost abstraction": code khai báo, nối chuỗi, nhưng compile ra gần như
giống một vòng lặp viết tay.

```rust
let hot_upstreams: Vec<_> = pool.iter()
    .filter(|u| u.healthy())
    .map(|u| u.addr)
    .collect(); // filter + map run in one pass; only .collect() allocates
```
Gotcha: `.collect::<Vec<_>>()` có allocate. Nối nhiều adapter rồi chỉ collect một
lần ở cuối vừa đúng idiom hơn, vừa rẻ hơn collect sau từng bước.

### `Fn` / `FnMut` / `FnOnce`: closure là một struct
Closure được compiler biến thành một struct vô danh chứa các giá trị nó bắt
(capture) từ môi trường, kèm một method gọi do compiler sinh ra. `Fn` gọi qua
`&self` (gọi lại được nhiều lần, không sửa giá trị đã bắt). `FnMut` gọi qua
`&mut self` (gọi lại được, có sửa). `FnOnce` gọi qua `self` (tiêu thụ giá trị đã
bắt, nên chỉ gọi được đúng một lần). Vì `Fn: FnMut: FnOnce`, mọi closure `Fn` đều
thỏa bound `FnMut` và `FnOnce`, nhưng chiều ngược lại thì không.

```rust
let counter = std::sync::atomic::AtomicUsize::new(0);
let record_hit = || counter.fetch_add(1, std::sync::atomic::Ordering::Relaxed); // Fn: shared-ref capture, callable many times
```
Gotcha: một closure phải chạy nhiều lần (ví dụ handler cho từng connection, được
map qua nhiều connection) thì cần `Fn`/`FnMut`. Nhưng nếu bên trong nó *move* một
resource không `Clone`, nó trở thành `FnOnce` và không compile được ở chỗ đòi `Fn`.
Cách sửa thường là clone một `Arc` vào closure thay vì move giá trị gốc.

`move` là một câu hỏi khác. Nó quyết định closure bắt giá trị theo kiểu sở hữu hay
theo kiểu tham chiếu (nên closure có sống lâu hơn scope hiện tại được hay không,
như `spawn` đòi hỏi). Nó không quyết định closure là `Fn`, `FnMut` hay `FnOnce`;
điều đó chỉ phụ thuộc vào việc thân closure làm gì với các giá trị đã bắt. Xem
[`04-runtime/01-tokio.md`](../04-runtime/01-tokio.md) về lý do `tokio::spawn` cần
`move`.

### `impl Trait` ở vị trí trả về vs `Box<dyn Fn>`
Trả về `impl Fn(...) -> ...` là trả về một closure type cụ thể (không có tên),
được monomorphize và không tốn chi phí lúc chạy. Nhưng mỗi hàm trả về `impl Fn`,
dù signature giống hệt nhau, vẫn trả về một type *riêng* của nó. `Box<dyn Fn(...)>`
thì xóa type đi. Bạn cần nó để lưu các closure khác loại trong một collection (ví
dụ một `Vec` các route handler, xem
[`05-http-stack/04-router.md`](../05-http-stack/04-router.md)).

```rust
fn make_key_extractor(header: &'static str) -> impl Fn(&Request) -> Option<&str> {
    move |req| req.headers().get(header)?.to_str().ok()
}
```

### Các iterator adapter đáng biết trên hot path của proxy
- `.peekable()`: nhìn trước một phần tử mà không tiêu thụ nó, hữu ích trong parser
  tự viết (`01-http-parser`).
- `.windows()`/`.chunks()` trên slice, cho logic framing.
- `.try_fold()`: tích lũy và dừng sớm khi gặp lỗi `Result`.
- `.zip()`: ghép cặp tên header với giá trị.

Tránh `.collect::<Vec<_>>()` rồi lại `.iter()` ngay sau đó. Vòng qua một allocation
như vậy thường bỏ được bằng cách giữ chuỗi lazy thêm một bước nữa.

## Practice
1. Trong [`labs/01-http-parser`](../../labs/01-http-parser), tìm một vòng `for` tự
   theo dõi index bằng tay (ví dụ quét tìm `\r\n`) và viết lại nó bằng iterator
   adapter (`.position()`, `.windows()`, `.split()`). So sánh độ dễ đọc của hai
   phiên bản.
2. Viết một closure bắt một `Arc<Mutex<Stats>>` đã clone và sửa nó mỗi lần được
   gọi, từ nhiều task được spawn. Giải thích vì sao nó phải là `Fn` chứ không phải
   `FnOnce` thì mới dùng được kiểu này.
3. Implement `Iterator` bằng tay cho một type tự định nghĩa (ví dụ một struct duyệt
   qua các chunk của một buffer `Bytes`), rồi chạy nó bằng một vòng `for` thường để
   kiểm tra cơ chế `IntoIterator` hoạt động.
4. Trong [`labs/03-router`](../../labs/03-router), lưu các route handler dưới dạng
   `Box<dyn Fn(&Request) -> Response + Send + Sync>` trong một `Vec`, và giải thích
   vì sao kiểu field đó không dùng `impl Fn` được.
5. So sánh một chuỗi `.filter().map().collect()` với một vòng lặp viết tay làm cùng
   việc, bằng cách xem codegen `--release` (`cargo asm`, hoặc đơn giản là đo thời
   gian cả hai dưới tải), và xác nhận chúng gần như bằng nhau.

---

<!-- nav -->
← Trước: [`03-rust/08-error-handling.md`](08-error-handling.md) · [Mục lục](00-README.md) · Tiếp theo: [`03-rust/10-smart-pointers-and-interior-mutability.md`](10-smart-pointers-and-interior-mutability.md) →
