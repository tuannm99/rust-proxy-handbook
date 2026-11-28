# API Design and Modules

## What to learn

### Module system là ranh giới của API
`mod`/`pub`/`pub(crate)`/`pub(super)` không chỉ để tổ chức code, chúng còn quyết định
cái gì thuộc về hợp đồng của bạn. Phần `pub` của một crate là thứ code downstream có
thể bị hỏng nếu phụ thuộc vào nó. Mọi thứ còn lại bạn tái cấu trúc thoải mái. Hãy mặc
định chọn mức visibility thấp nhất, và chỉ mở rộng khi có thứ gì đó bên ngoài module
thật sự cần. Thu hẹp visibility về sau là một breaking change.

```rust
pub mod pool {
    pub struct ConnectionPool { conns: Vec<Conn> } // fields private by default, even in a pub struct
    impl ConnectionPool {
        pub fn acquire(&mut self) -> Option<Conn> { self.conns.pop() } // the real API
    }
}
```

### Newtype pattern
Bọc một type nguyên thủy hoặc type ngoại lai trong một struct một field
(`struct RequestId(u64);`) cho bạn ba thứ:
- Một type riêng biệt mà compiler không cho bạn lẫn với `u64` thường. Đây là một bug
  kinh điển: truyền số lượng connection vào chỗ cần port number, vì cả hai đều là
  `usize`.
- Khả năng implement trait bạn không sở hữu cho một type bạn không sở hữu, nhờ đó né
  orphan rule ([`03-rust/07-traits-and-generics.md`](07-traits-and-generics.md)).
- Một chỗ để áp invariant trong constructor, trong khi vẫn giữ giá trị bên trong
  private.

```rust
pub struct UpstreamAddr(std::net::SocketAddr); // distinct from a raw SocketAddr used for the client's own address
```

### Builder pattern
Với một type có nhiều field tùy chọn (config cho từng route, một client builder),
builder giúp bạn tránh hai thứ: một constructor mười tham số theo vị trí (khó đọc, dễ
đổi nhầm chỗ hai tham số cùng type), và việc dùng struct literal với các field `pub`
(không có chỗ nào để validate). Mỗi method của builder nhận và trả về `self`, còn
`.build()` cuối cùng validate rồi tạo ra type thật.

```rust
RouteConfig::builder()
    .path("/api")
    .upstream_pool(pool)
    .timeout(std::time::Duration::from_secs(5))
    .build()?; // validates, e.g. rejects a route with no upstream configured
```

### Sealed trait
Một trait "sealed" đủ public để dùng làm bound, nhưng mang theo một supertrait private
(hoặc nằm sau một module không với tới được từ bên ngoài), nên không ai ngoài crate của
bạn implement được nó. Nhờ vậy sau này bạn thêm method vào trait mà không phải là
breaking change, vì không tồn tại implementation bên ngoài nào có thể xung đột.

```rust
mod private { pub trait Sealed {} }
pub trait Middleware: private::Sealed { fn handle(&self, req: Request) -> Response; }
```

### Semver và độ ổn định của API
Thêm một field `pub`, thêm một variant mới vào một enum `pub` không có
`#[non_exhaustive]`, hay thêm một method trait bắt buộc, đều là breaking change theo
semver, dù chúng chỉ "thêm" thứ gì đó. Code hiện có đang `match` đầy đủ hoặc implement
theo dạng cũ sẽ ngừng compile. `#[non_exhaustive]` trên một struct/enum mà bạn dự
định sẽ mở rộng cho phép bạn thêm field/variant mà không gây breaking change đó. Đổi
lại, caller không bao giờ construct hay `match` đầy đủ trực tiếp nó được nữa.

## Practice
1. Lấy một struct trong [`labs/06-load-balancer`](../../labs/06-load-balancer) đang có
   vài field public và tái cấu trúc để các field đó private, đứng sau một builder có
   `.build()` để validate.
2. Đưa một newtype bọc quanh một `SocketAddr` hoặc `u64` id thô ở một chỗ đang dùng
   kiểu nguyên thủy trần. Dựa vào lỗi compiler để tìm mọi nơi đang trông chờ nó hoán
   đổi được với type thô.
3. Đánh dấu một enum bạn sở hữu bằng `#[non_exhaustive]`, thêm một variant, và xác
   nhận các `match` đầy đủ hiện có ở *một crate khác* giờ không compile nữa, rồi sửa
   chúng bằng một nhánh wildcard. (`#[non_exhaustive]` không có tác dụng bên trong
   chính crate định nghĩa type, nên hãy đặt enum ở một crate trong workspace và đặt
   `match` ở crate khác, ví dụ một crate scratch phụ thuộc vào nó qua path.)
4. Viết một sealed trait cho một abstraction nhỏ kiểu `Middleware`, và xác nhận từ một
   module riêng rằng code bên ngoài không implement được nó.
5. Chọn một item `pub` trong một crate của [`labs/`](../../labs), và viết ra việc đổi
   dạng của nó sẽ làm hỏng gì cho một downstream user giả định. Từ đó quyết định xem nó
   có thật sự nên là `pub` không.

---

<!-- nav -->
← Trước: [`03-rust/12-macros.md`](12-macros.md) · [Mục lục](00-README.md) · Tiếp theo: [`03-rust/14-ffi-and-abi.md`](14-ffi-and-abi.md) →
