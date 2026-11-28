# Ownership

## What to learn

### Move semantics
Mỗi giá trị trong Rust có đúng một owner. Khi bạn gán hoặc truyền một giá
trị không phải `Copy`, nó bị move: binding cũ không dùng được nữa, và compiler
báo lỗi ngay lúc compile. Vì vậy không tốn chi phí gì lúc chạy, và không thể
có use-after-free do còn giữ một alias cũ. Đây cũng là lý do một proxy có thể
chuyền một `Vec<u8>` read buffer qua nhiều lớp (parser -> router -> upstream
writer) mà không phải copy lần nào.

```rust
let buf: Vec<u8> = read_request();
let parsed = parse(buf); // buf moved into parse; buf is no longer usable here
```

Gotcha: bạn không thể move một giá trị *ra khỏi* field của struct khi đang có
một borrow `&mut` của cả struct. Tình huống này hay gặp khi bạn muốn lấy
ownership của read buffer trong một connection, trong lúc vẫn đang giữ
mutable reference tới connection đó để cập nhật trạng thái. Cách xử lý: tách
struct ra, hoặc dùng `Option::take`.

### Copy vs Clone
Các type `Copy` (integer, bool, dữ liệu nhỏ có kích thước cố định) được copy
từng bit khi gán. Không có move nào xảy ra, nên cả hai binding đều còn dùng
được. `Clone` thì khác: đó là deep copy mà bạn phải gọi rõ ràng bằng
`.clone()`, và có thể rất tốn. Trên hot path của request, một `.clone()` vô
tình trên header map vài KB là bug hiệu năng thật sự, không chỉ là chuyện style.
Hãy ưu tiên `Arc` (xem [`03-rust/04-sync.md`](04-sync.md)) hoặc borrow thay vì
clone buffer cho từng request.

```rust
#[derive(Clone, Copy)]
struct ConnId(u64); // rẻ, Copy là đúng đắn

struct Headers(Vec<(String, String)>); // KHÔNG Copy — clone là O(n) và có allocate
```

### Quy tắc borrowing
Tại một thời điểm, bạn chỉ được có **một `&mut T`** hoặc **bất kỳ số lượng
`&T`**, không bao giờ cả hai cùng lúc. Compiler kiểm tra điều này lúc compile,
không tốn chi phí lúc chạy. Nhờ quy tắc này, zero-copy parsing không cần
`unsafe` mới làm được: parser trả về các slice `&[u8]` trỏ thẳng vào read
buffer gốc thay vì allocate substring, vì borrow checker đảm bảo buffer còn
sống lâu hơn các slice đó.

```rust
fn parse_method(buf: &[u8]) -> &[u8] {
    &buf[..buf.iter().position(|&b| b == b' ').unwrap()]
}
```

Vì sao có quy tắc này? Hai con trỏ cùng trỏ vào một vùng nhớ, trong đó ít nhất
một con có quyền ghi, chính là công thức của mọi bug bộ nhớ kinh điển:
use-after-free, iterator invalidation, data race. Nhiều `&T` cùng lúc thì an
toàn vì không ai có thể thay đổi thứ mà tất cả đang nhìn. Một `&mut T` duy nhất
cũng an toàn vì không ai khác được nhìn trong lúc nó thay đổi dữ liệu. Trộn hai
loại với nhau thì ra đoạn code này:

```rust
let first = &v[0];       // shared borrow into the heap buffer v owns
v.push(4);               // needs &mut v; may reallocate and free that buffer
println!("{first}");     // would read freed memory: compile error E0502
```

Trong C++, đoạn code tương tự vẫn compile và đôi khi chạy đúng, cho tới lúc
`push` tình cờ phải cấp phát lại buffer. Rust từ chối nó ngay lúc compile.
Cần phân biệt: ownership (một owner quyết định khi nào giá trị bị drop) và
borrowing (ai được đọc hoặc sửa trong lúc owner đứng chờ) là hai quy tắc khác
nhau. Lỗi ở trên là lỗi borrowing, không phải lỗi ownership.

Gotcha: bạn không thể giữ một borrow qua điểm `.await` nếu future đó cũng phải
là `Send` và dữ liệu được borrow nằm trên stack frame của caller (frame này có
thể bị di chuyển). Đây là nguyên nhân gốc của rất nhiều lỗi "future cannot be
sent between threads" khi trộn borrowed slice với async fn. Xem
[`03-rust/02-lifetimes.md`](02-lifetimes.md) và [`03-rust/05-async.md`](05-async.md).

### Drop order và RAII
Các giá trị bị drop theo thứ tự khai báo ngược lại khi ra khỏi scope; còn các
field của struct bị drop theo thứ tự khai báo. Nếu bạn bọc một resource thô
(socket fd, vùng mmap, lock guard) trong một type có `Drop` để giải phóng nó,
thì chuyện "quên dọn dẹp" không còn xảy ra nữa: việc dọn dẹp tự chạy khi giá
trị ra khỏi scope, thay vì thành memory leak lúc chạy. `MutexGuard` và
`TcpListener` cũng dùng đúng mẹo này.

```rust
struct UpstreamConn {
    id: u64,
    // socket dropped automatically when UpstreamConn drops
}
```

Gotcha: `std::mem::forget` (hoặc một panic trong lúc unwind với
`catch_unwind`) sẽ bỏ qua `Drop`. Điều này quan trọng nếu bạn đưa một raw fd
cho code `libc` (xem [`03-rust/03-unsafe.md`](03-unsafe.md)) và trông chờ `Drop`
của Rust đóng nó.

## Practice
1. Viết một hàm nhận ownership của một `Vec<u8>` request buffer, parse ra
   view method/path/headers dưới dạng borrowed slice, và trả về một struct
   giữ cả buffer lẫn các slice. Để ý vì sao việc này cần một lifetime
   parameter (tiếp tục ở [`03-rust/02-lifetimes.md`](02-lifetimes.md)).
2. Chủ động gây ra rồi sửa một lỗi "use of moved value": sửa lại hàm để nó
   borrow thay vì lấy ownership.
3. Benchmark (dùng `std::time::Instant` là đủ) việc clone một header map 8KB
   1 triệu lần, so với bọc nó trong `Arc` rồi clone `Arc`. Đo xong rồi hẵng
   tin là sự khác biệt có thật.
4. Trong [`labs/00-tcp-server`](../../labs/00-tcp-server), quyết định read
   buffer của mỗi connection thuộc về task hay được mượn từ một pool, và giải
   thích lựa chọn đó trong một comment.
5. Viết một type nhỏ có `Drop` tự viết, in ra khi nó chạy. Dự đoán thứ tự drop
   qua các struct lồng nhau và `Vec<T>`, rồi chạy để kiểm tra.
6. Tái hiện ví dụ `first`/`push` ở trên. Đọc hết thông báo lỗi E0502, rồi viết
   một câu: nếu compiler cho qua thì chuyện gì xảy ra trong bộ nhớ? Sau đó
   sửa chương trình để nó compile được mà *không* dùng `.clone()` (gợi ý: rút
   ngắn thời gian sống của borrow, hoặc chỉ copy đúng phần tử bạn cần).

---

<!-- nav -->
← Trước: [`03-rust/00-README.md`](00-README.md) · [Mục lục](00-README.md) · Tiếp theo: [`03-rust/02-lifetimes.md`](02-lifetimes.md) →
