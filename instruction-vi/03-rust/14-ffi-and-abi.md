# FFI and ABI

## What to learn

### `repr(C)` và vì sao layout quan trọng ở ranh giới FFI
Layout mặc định của Rust (`repr(Rust)`) cố tình không được đặc tả. Compiler được tự do
sắp xếp lại field để đóng gói gọn hơn, và hai struct có cùng field không bị buộc phải có
cùng layout. `#[repr(C)]` ghim layout theo luật của C (field đúng thứ tự khai báo,
alignment và padding chuẩn). Bạn bắt buộc phải dùng nó khi một struct đi qua ranh giới
FFI. Thiếu nó, hai phía có thể âm thầm hiểu khác nhau về vị trí của từng field.

```rust
#[repr(C)]
struct SockAddrLike { family: u16, port: u16, addr: u32 } // layout now matches C's expectations
```
Đây cũng là lý do các lời gọi `libc` (`epoll_ctl`, `setsockopt`) trong
[`03-rust/03-unsafe.md`](03-unsafe.md) chạy được: mọi struct mà `libc` đưa cho bạn đều
là `#[repr(C)]`.

### Gọi vào C: `extern "C"` và crate `libc`
`extern "C"` trên một hàm khai báo (hoặc định nghĩa, khi bạn export cho C) chọn
calling convention của C. Crate `libc` về cơ bản là một tập lớn các khai báo
`extern "C"` cùng các struct `#[repr(C)]` khớp với header của từng nền tảng. Với các
syscall phổ biến, bạn hiếm khi phải tự viết lại những thứ này vì `libc` đã có sẵn. Chỉ
khi bind một thư viện mà `libc` không bao phủ thì bạn mới tự viết.

```rust
extern "C" { fn getpid() -> i32; } // hand-written binding, though libc::getpid() already exists
unsafe { let pid = getpid(); }
```
Gotcha: mọi lời gọi FFI đều là `unsafe`, vì compiler không kiểm chứng được hợp đồng của
hàm ngoại lai. Nó có đòi chuỗi kết thúc bằng null không? Nó có lấy ownership của con
trỏ bạn truyền vào không? Gọi nó từ thread nào cũng an toàn không? Thói quen viết
comment `// SAFETY:` ở [`03-rust/03-unsafe.md`](03-unsafe.md) còn quan trọng hơn ở đây,
vì invariant nằm trong tài liệu của người khác, và không có borrow checker nào để đối
chiếu.

### Ownership qua ranh giới FFI
Câu hỏi khó nhất của FFI luôn là "ai giải phóng thứ này, và khi nào". Nếu một hàm C trả
về một con trỏ heap, nó có mong bạn gọi hàm free tương ứng của nó không, hay từ giờ Rust
sở hữu nó? Sai chỗ này sẽ dẫn tới double-free hoặc leak, và cả hai đều không lộ ra cho
tới khi chúng lộ ra. Cách sửa chuẩn là một wrapper type của Rust có `Drop` impl gọi đúng
hàm free của C đúng một lần. Type system của Rust đảm bảo điều đó ở phía Rust, dù phía C
không có gì đảm bảo tương tự.

```rust
struct CBuf(*mut u8);
impl Drop for CBuf {
    fn drop(&mut self) {
        // SAFETY: self.0 was allocated by this library and never freed elsewhere.
        unsafe { free_from_c_lib(self.0); }
    }
}
```

### Sinh binding: `bindgen` và `cbindgen`
`bindgen` sinh các khai báo `extern "C"` của Rust từ một header C (Rust gọi vào C).
`cbindgen` làm ngược lại: sinh header C từ code Rust `#[repr(C)]`/`extern "C"` (C gọi
vào Rust). Điều này liên quan khi [`proxy`](../../proxy) có lúc mở ra một bề mặt plugin
theo C-ABI thay vì bề mặt `dyn Trait` thuần Rust
([`09-architecture/02-plugin.md`](../09-architecture/02-plugin.md)). Cả hai công cụ tồn
tại vì việc giữ binding luôn khớp với một header hay API đang đổi là việc tẻ nhạt, dễ sai,
và nên để máy làm.

### Độ ổn định của ABI: vì sao plugin Rust thường là `dyn Trait`, không phải `dylib`
Rust không có ABI ổn định giữa các phiên bản compiler. Một `dylib` build bằng một phiên
bản rustc không được đảm bảo load được bởi binary build bằng phiên bản khác. Đây là lý do
cụ thể khiến hệ thống plugin chạy trong cùng process
([`09-architecture/02-plugin.md`](../09-architecture/02-plugin.md)) compile plugin thẳng
vào cùng một binary dưới dạng các object `dyn Trait` (hoặc mở một ranh giới C-ABI
`#[repr(C)]` nếu thật sự cần load động), chứ không `dlopen` một file `.so` Rust bất kỳ.
Cách `dlopen` chỉ chạy ổn nếu mọi plugin và host dùng đúng cùng một bản build rustc, một
yêu cầu vận hành rất mong manh.

## Practice
1. Viết một hàm C nhỏ và gọi nó từ Rust qua một block `extern "C"` tự viết. Xác nhận nó
   chạy, rồi cố tình làm hỏng bằng cách khai báo sai kiểu tham số, và quan sát rằng đây
   là undefined behavior chứ không phải lỗi compile.
2. Trong một ví dụ nhỏ, thêm `#[repr(C)]` vào một struct dùng qua ranh giới FFI, rồi gỡ
   nó ra. Dùng `std::mem::size_of` để xác nhận layout có thể thật sự khác đi khi không có
   nó.
3. Viết một wrapper dựa trên `Drop` quanh một resource do C cấp phát (một hàm "C" giả
   lập cũng được), và xác nhận double-free/use-after-free bị chặn ngay từ cấu trúc.
4. Đọc source của crate `libc` cho một binding syscall mà bạn đã tự dùng (`epoll_ctl`,
   từ bài tập ở [`02-linux/14-epoll.md`](../02-linux/14-epoll.md)) và chỉ ra các định
   nghĩa struct `#[repr(C)]` của nó.
5. Giải thích, có trích dẫn [`09-architecture/02-plugin.md`](../09-architecture/02-plugin.md),
   vì sao một hệ sinh thái có ABI ổn định như C làm plugin kiểu `dlopen` khả thi, trong
   khi việc Rust không có ABI ổn định đẩy bạn sang hướng compile plugin vào cùng binary.

---

<!-- nav -->
← Trước: [`03-rust/13-api-design-and-modules.md`](13-api-design-and-modules.md) · [Mục lục](00-README.md) · Tiếp theo: [`03-rust/15-memory-layout.md`](15-memory-layout.md) →
