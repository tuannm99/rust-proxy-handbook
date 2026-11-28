# Lifetimes

## What to learn

### Lifetime elision và annotation rõ ràng
Lifetime là những nhãn chỉ tồn tại lúc compile. Borrow checker dùng chúng để
chứng minh một reference không bao giờ sống lâu hơn thứ nó trỏ tới. Chúng không
để lại dấu vết nào lúc chạy. Các quy tắc elision đã lo hầu hết các trường hợp
phổ biến (một input reference thì output borrow từ nó; method `&self` thì
output borrow từ `self`), nên bạn thường chỉ phải viết `'a` khi một hàm hoặc
struct liên hệ *nhiều* borrow độc lập với nhau.

```rust
struct RequestView<'a> {
    method: &'a [u8],
    path: &'a [u8],
}

fn view<'a>(buf: &'a [u8]) -> RequestView<'a> { RequestView { method: buf, path: buf } }
```

### Struct giữ borrowed data
Một struct có lifetime parameter không thể sống lâu hơn dữ liệu nó borrow, và
compiler kiểm tra điều này ở mọi chỗ struct được dùng. Nhờ đó một
`RequestView<'a>` zero-copy (như trên) vẫn an toàn: bạn không thể trả nó về hay
cất nó ở nơi nào sống lâu hơn read buffer gốc.

Gotcha: đây cũng là lý do zero-copy parser và self-referential state không đi
chung với nhau. Một struct không thể vừa giữ một buffer vừa giữ một borrow vào
chính buffer đó, dưới dạng hai field cạnh nhau. Borrow ấy sẽ phải trỏ vào một
field của chính struct chứa nó, và mô hình ownership của Rust cấm điều này nếu
không có thêm một lớp gián tiếp. Có hai cách: dùng `Pin` (xem
[`03-rust/06-pin.md`](06-pin.md)), hoặc đơn giản hơn là lưu một offset hay
`Range<usize>` thay cho `&[u8]`. Cách thứ hai là cách phần lớn zero-copy parser
trong production đang dùng.

### Lifetime với async
Các điểm `.await` là nơi lifetime gây rắc rối nhiều nhất trong một proxy. Một
`async fn` được compiler biến thành một state machine, và state machine đó phải
giữ mọi thứ còn sống qua một `.await`, kể cả các borrow. Nếu nó còn phải là
`'static` (đúng với mọi thứ bạn đưa vào `tokio::spawn`), nó không được giữ
borrow của bất cứ thứ gì sống ngắn hơn chính task đó.

```rust
async fn handle(buf: &[u8]) { /* ... */ } // fine to call and .await inline

// but you CANNOT do:
// tokio::spawn(handle(&local_buf)); // error: `local_buf` does not live long enough
```

Cách sửa gần như luôn là để task được spawn **sở hữu** dữ liệu của nó
(`Vec<u8>`, `Bytes` hoặc `Arc<T>`) thay vì borrow. Xem
[`03-rust/04-sync.md`](04-sync.md) về `Arc`, và
[`05-http-stack/01-parser.md`](../05-http-stack/01-parser.md) về `bytes::Bytes`
(một owned buffer clone rất rẻ, và là cách sửa chuẩn cho đúng vấn đề này trong
hệ sinh thái hyper).

### HRTB và trait object (ngắn gọn)
`for<'a> Fn(&'a T) -> ...` (higher-ranked trait bound, viết tắt HRTB) xuất hiện
khi bạn lưu một closure hoặc trait object phải chạy được với *bất kỳ* lifetime
nào do caller chọn, chứ không chỉ một lifetime cố định. Ví dụ: một middleware
trait có method `handle` nhận `&Request`, với lifetime thay đổi theo từng lần
gọi. Bạn không phải viết thứ này thường xuyên, nhưng hãy nhận ra cú pháp này khi
compiler báo "higher-ranked lifetime error" trong lúc bạn xây hệ thống
plugin/middleware ([`09-architecture/02-plugin.md`](../09-architecture/02-plugin.md)).

## Practice
1. Lấy `RequestView<'a>` từ bài tập của 01-ownership.md, rồi viết một phiên bản
   cố trả về `RequestView` sau khi buffer nguồn đã bị drop. Compiler phải từ
   chối nó.
2. Tái cấu trúc một hàm đang borrow buffer thành một hàm sở hữu `bytes::Bytes`.
   Trong một comment, giải thích khi nào mỗi cách là hợp lý cho một type
   request/response đi qua [`labs/02-http-server`](../../labs/02-http-server).
3. Tạo ra lỗi "does not live long enough" từ một borrow đi qua `tokio::spawn`,
   rồi sửa theo ba cách: clone thành owned type, bọc trong `Arc`, và tái cấu
   trúc để không cần spawn.
4. Viết một struct cố tình không compile vì nó giữ một buffer và một slice
   `&[u8]` trỏ vào chính buffer đó, dưới dạng hai field cạnh nhau. Đọc lỗi, rồi
   liên hệ nó với [`03-rust/06-pin.md`](06-pin.md).

---

<!-- nav -->
← Trước: [`03-rust/01-ownership.md`](01-ownership.md) · [Mục lục](00-README.md) · Tiếp theo: [`03-rust/03-unsafe.md`](03-unsafe.md) →
