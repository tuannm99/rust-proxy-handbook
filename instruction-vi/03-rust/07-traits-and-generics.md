# Traits and Generics

## What to learn

### Static dispatch (generics) vs dynamic dispatch (trait object)
Một hàm generic được monomorphize: compiler sinh ra một bản chuyên biệt cho từng
type cụ thể được dùng ở mỗi call site. Cách này không tốn chi phí lúc chạy và
inline được hoàn toàn, nhưng đổi lại là code bloat (binary lớn dần theo số lần
instantiate). Một lời gọi `dyn Trait` đi qua vtable. Chỉ có một bản code được
compile, dù có bao nhiêu concrete type implement trait đó. Nhưng lời gọi không
inline được qua lớp gián tiếp của vtable, và trait phải object-safe.

```rust
trait LoadBalancer {
    fn pick(&self, key: &str) -> usize;
}

fn route_generic<T: LoadBalancer>(lb: &T, key: &str) -> usize { lb.pick(key) } // monomorphized per T
fn route_dyn(lb: &dyn LoadBalancer, key: &str) -> usize { lb.pick(key) }       // one vtable call
```
Gotcha: một plugin system ([`09-architecture/02-plugin.md`](../09-architecture/02-plugin.md))
hoặc một chiến lược load-balancing chọn từ config lúc khởi động gần như luôn cần
`Box<dyn Trait>`. Concrete type chỉ được biết lúc chạy, nên generics không diễn
đạt được lựa chọn đó.

### Trait bound và where clause
`T: Send + Sync + 'static` xuất hiện liên tục quanh `tokio::spawn`. Future được
spawn phải là `Send` để di chuyển giữa các worker thread, và phải là `'static`
vì task có thể sống lâu hơn stack frame đã spawn nó. `where` clause chỉ tồn tại
để dễ đọc khi bound trở nên dài.

```rust
fn spawn_handler<F>(fut: F) where F: std::future::Future<Output = ()> + Send + 'static {
    tokio::spawn(fut);
}
```
Gotcha: nếu một async fn giữ một giá trị không phải `Send` (một `Rc`, hoặc một
`MutexGuard` của `std::sync::Mutex` giữ qua `.await`) qua một điểm suspension,
future sinh ra sẽ không phải `Send`. Lỗi chỉ hiện ở chỗ gọi `tokio::spawn`, thường
cách xa nguyên nhân thật. Hãy liên hệ với phần desugaring trong
[`03-rust/05-async.md`](05-async.md): các field của future được sinh ra chính là
những gì còn sống qua mỗi `.await`, nên chỉ cần một giá trị không phải `Send` ở
bất kỳ đâu trong tập đó là cả future "nhiễm" theo.

### Associated type vs generic parameter
Dùng associated type (như `Iterator::Item`) khi mỗi implementor chỉ có đúng một
output type hợp lý. Dùng generic parameter khi một type thật sự implement trait
theo nhiều cách, ứng với các type argument khác nhau (như `From<T>` với nhiều
`T`).

```rust
trait UpstreamPool {
    type Conn;
    fn acquire(&self) -> Self::Conn;
}
```

### Blanket impl và orphan rule
Orphan rule: bạn chỉ được `impl` một trait cho một type nếu bạn sở hữu trait đó
hoặc type đó. Luật này ngăn hai crate viết hai impl xung đột nhau cho cùng một
type ngoại lai. Khi cần "thêm method" cho một type không thuộc về mình, cách
thực tế là extension trait: tự định nghĩa một trait, rồi blanket-impl nó cho mọi
type thỏa một bound mà bạn *có thể* tham chiếu.

```rust
trait ResponseExt {
    fn is_upstream_error(&self) -> bool;
}
impl ResponseExt for http::Response<hyper::body::Incoming> {
    fn is_upstream_error(&self) -> bool { self.status().is_server_error() }
}
```

### Object safety
Không phải trait nào cũng `dyn`-dispatch được. Một method có generic type
parameter, hoặc trả về `Self` theo giá trị, sẽ phá object safety, vì vtable không
thể được dựng nếu không biết concrete type tại call site. Method của
`dyn Trait` bị giới hạn ở receiver `&self`/`&mut self`/`Box<Self>` và không có
generics. Đây là kiểm tra lúc compile, không phải chuyện sở thích về style.

## Practice
1. Viết cả bản generic lẫn bản `dyn Trait` cho một hàm load-balancer
   `pick(&self, key: &str) -> usize`. Build cả hai ở chế độ release rồi so sánh
   kích thước binary (`cargo bloat` hoặc `size` thông thường) để thấy chi phí của
   monomorphization.
2. Chủ động viết một async fn giữ một `Rc<RefCell<_>>` qua một `.await`, thử
   `tokio::spawn` nó, và đọc lỗi compiler đủ kỹ để chỉ ra chính xác bound nào bị
   fail.
3. Trong [`labs/06-load-balancer`](../../labs/06-load-balancer), định nghĩa một
   trait `LoadBalancer` và implement nó cho các chiến lược round-robin,
   least-conn và consistent-hash. Chọn chiến lược cụ thể lúc chạy từ một chuỗi
   config, qua `Box<dyn LoadBalancer>`.
4. Viết một extension trait cho một type bạn không sở hữu (ví dụ
   `http::HeaderMap`), rồi giải thích vì sao orphan rule sẽ chặn việc implement
   trực tiếp một trait ngoại lai lên type đó.
5. Thêm một generic method vào một trait rồi thử dùng nó như `dyn Trait`. Đọc lỗi
   object-safety và xác định chính xác nó vi phạm quy tắc nào.

---

<!-- nav -->
← Trước: [`03-rust/06-pin.md`](06-pin.md) · [Mục lục](00-README.md) · Tiếp theo: [`03-rust/08-error-handling.md`](08-error-handling.md) →
