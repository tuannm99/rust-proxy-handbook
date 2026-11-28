# Async Trait Methods and Dyn-Compatibility

## What to learn

### Vì sao `trait Foo { async fn bar(&self); }` không tự dùng được như `dyn Foo`
`async fn` viết thẳng trong trait (stable từ Rust 1.75) được compiler biến thành một
method trả về một type `impl Future` mờ, do compiler sinh ra. Type mờ này khác nhau ở
mỗi implementor. Một trait object (`dyn Foo`) cần một layout vtable cố định, dùng chung
cho mọi implementor. Nhưng "mỗi impl một concrete future type khác nhau" chính là thứ
vtable không tự xóa đi được. Kết quả là `async fn` trong trait compile ổn với static
dispatch (`impl Foo`, generic), nhưng trait đó không dùng được như `dyn Foo` nếu không
làm thêm gì.

```rust
trait Middleware {
    async fn handle(&self, req: Request) -> Response; // ổn với `impl Middleware`, không ổn với `dyn Middleware`
}
```

### Cách sửa bằng tay: trả về một boxed future rõ ràng
Thay vì `async fn`, hãy viết method trả về trực tiếp
`Pin<Box<dyn Future<Output = Response> + Send + '_>>`, và implement nó bằng một block
`async move` bọc trong `Box::pin`. Như vậy return type trở nên cụ thể và giống nhau ở mọi
implementor, đúng thứ vtable cần.

```rust
trait Middleware: Send + Sync {
    fn handle<'a>(&'a self, req: Request) -> Pin<Box<dyn Future<Output = Response> + Send + 'a>>;
}

impl Middleware for LoggingMiddleware {
    fn handle<'a>(&'a self, req: Request) -> Pin<Box<dyn Future<Output = Response> + Send + 'a>> {
        Box::pin(async move {
            tracing::info!("request in");
            self.inner.handle(req).await
        })
    }
}
```
Đây chính là `Pin<Box<dyn Future>>` trong
[`03-rust/10-smart-pointers-and-interior-mutability.md`](10-smart-pointers-and-interior-mutability.md),
và là lý do `Pin` tồn tại trong [`03-rust/06-pin.md`](06-pin.md), chỉ khác là được áp dụng ở
ranh giới của một trait thay vì bên trong một executor tự viết.

### Crate `async-trait`: cùng cách sửa, làm bằng macro
`#[async_trait]` trên một trait (và trên từng `impl`) tự viết lại các method `async fn`
thành đúng dạng boxed-future ở trên. Hãy dùng nó thay vì tự viết signature đã box khi trait
có nhiều method async: chữ ký viết tay dài đến mức lặp lại nó qua năm method còn tệ hơn
việc chấp nhận một allocation mỗi lần gọi do macro sinh ra. Điều này nối với
[`03-rust/12-macros.md`](12-macros.md): biết một derive/attribute macro expand ra gì giúp
việc dùng `async-trait` là một lựa chọn có chủ đích, chứ không phải "đoạn code ai đó paste
từ Stack Overflow".

### Chi phí thật: một allocation mỗi lần gọi
Mỗi lần gọi qua một trait method trả về boxed future đều allocate một `Box` cho future của
lần gọi đó, kể cả khi caller chỉ dùng một implementor cụ thể và ở chỗ gọi đó không cần
dynamic dispatch. Với một chuỗi middleware/plugin
([`09-architecture/02-plugin.md`](../09-architecture/02-plugin.md)) chạy trên mỗi request,
đây là chi phí thật, đo được ở tốc độ request cao, không phải sai số làm tròn. Hãy profile
([`08-observability/04-profiling.md`](../08-observability/04-profiling.md)) trước khi cho là
nó ổn. Nếu tập plugin thực ra cố định từ lúc compile, hãy cân nhắc một enum các middleware đã
biết, dispatch bằng `match` (static dispatch), thay vì `Vec<Box<dyn Middleware>>`.

### Khi bạn hoàn toàn không cần `dyn`
Nếu mọi implementor của trait đều biết trước lúc compile (một tập cố định các chiến lược
load-balancing chọn từ config, không phải plugin load động), một hàm generic hoặc một enum
dispatch bằng `match` tránh hẳn vấn đề này. `async fn` trong trait chạy ổn ở đó, vì không có
gì cần đến trait object `dyn`. Chỉ dùng pattern boxed-future khi bạn thật sự cần
polymorphism lúc chạy (một plugin nạp từ config, một `Vec` các handler khác loại). Đây vẫn là
quyết định static-vs-dynamic dispatch như trong
[`03-rust/07-traits-and-generics.md`](07-traits-and-generics.md), chỉ thêm async lên trên.

## Practice
1. Viết một trait có một method `async fn` gốc, implement nó cho hai type, rồi xác nhận
   `dyn YourTrait` không compile vì lỗi object-safety. Đọc kỹ thông báo lỗi.
2. Viết lại trait đó bằng tay để trả về `Pin<Box<dyn Future<Output = T> + Send + '_>>`,
   implement cho cùng hai type, và xác nhận `Box<dyn YourTrait>` giờ compile và chạy được.
3. Làm lại cùng trait đó với `#[async_trait]`, và dùng `cargo expand` (từ
   [`03-rust/12-macros.md`](12-macros.md)) để so signature macro sinh ra với bản bạn tự viết.
4. Trong [`labs/14-plugin`](../../labs/14-plugin), thiết kế trait middleware theo cả hai
   cách: `Vec<Box<dyn Middleware>>` với boxed future, và một enum cố định các middleware đã
   biết dispatch bằng `match`. Benchmark (phần `criterion` trong
   [`03-rust/16-testing-idioms.md`](16-testing-idioms.md)) một call path nặng allocation của
   cách này so với cách kia.
5. Quyết định, và viết ra, xem việc chọn strategy của
   [`06-proxy/02-load-balancer.md`](../06-proxy/02-load-balancer.md) trong
   [`labs/06-load-balancer`](../../labs/06-load-balancer) có thật sự cần `dyn LoadBalancer`
   (cấu hình được lúc chạy), hay một enum lúc compile cũng đúng và nhanh hơn. Giải thích câu
   trả lời bằng những gì format config thật sự cho phép.

---

<!-- nav -->
← Trước: [`03-rust/17-cargo-workspace.md`](17-cargo-workspace.md) · [Mục lục](00-README.md) · Tiếp theo: [`03-rust/19-recall-and-review.md`](19-recall-and-review.md) →
