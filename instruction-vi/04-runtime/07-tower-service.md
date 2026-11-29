# Tower: `Service` and `Layer`

Tower là vốn từ vựng chung của hệ sinh thái Rust cho "một thứ biến request thành response" và "một lớp bọc thêm hành vi quanh nó". axum, tonic và tower-http đều xây trên tower, và nó là mô hình đứng sau thiết kế middleware trong [`09-architecture/02-plugin.md`](../09-architecture/02-plugin.md). File này giải thích trait, vì sao `poll_ready` tồn tại, và gotcha về clone mà ai cũng vấp.

## What to learn

### Trait `Service`
```rust
pub trait Service<Request> {
    type Response;
    type Error;
    type Future: Future<Output = Result<Self::Response, Self::Error>>;

    fn poll_ready(&mut self, cx: &mut Context<'_>) -> Poll<Result<(), Self::Error>>;
    fn call(&mut self, req: Request) -> Self::Future;
}
```
Một service là một hàm async cộng thêm hai ý tưởng. `poll_ready` là **backpressure được gắn vào type**: một service có thể nói "chưa sẵn sàng" (concurrency limit đã đầy, pool không còn connection rảnh) trước khi bạn đưa nó một request. Sau đó `call` bắt đầu công việc và trả về một future. Hợp đồng là bạn chỉ gọi `call` sau khi `poll_ready` trả về `Ready(Ok(()))`.

`Response`, `Error` và `Future` là associated type chứ không phải tham số generic, vì với một service và một request type cho trước chỉ có đúng một đáp án ([`03-rust/07-traits-and-generics.md`](../03-rust/07-traits-and-generics.md)). Request type là tham số generic để một service có thể nhận nhiều loại request.

Gotcha: **hyper 1.x có trait `Service` riêng, đơn giản hơn** (`hyper::service::Service`): `fn call(&self, req: Request) -> Self::Future`, dùng `&self` và không có `poll_ready`. `hyper_util::service::TowerToHyperService` chuyển một tower service sang nó, và `service_fn` dựng một hyper service từ một closure. Trộn hai thứ này trong một codebase là nguồn của hầu hết lỗi "trait bound not satisfied". Hãy biết một signature đang nói tới `Service` nào ([`05-http-stack/02-hyper.md`](../05-http-stack/02-hyper.md)).

### `Layer`: bọc một service
Một `Layer` nhận một service và trả về một service mới bọc nó:

```rust
pub trait Layer<S> {
    type Service;
    fn layer(&self, inner: S) -> Self::Service;
}
```
`tower::ServiceBuilder` xếp chồng các layer. Layer bạn thêm đầu tiên là **ngoài cùng**; một request đi qua các layer theo thứ tự bạn viết, tới service bên trong, và response quay lại qua chúng theo thứ tự ngược:

```rust
let svc = tower::ServiceBuilder::new()
    .layer(TraceLayer)                                   // ngoài cùng: thấy mọi thứ
    .timeout(Duration::from_secs(5))                     // mỗi lời gọi phải xong trong 5 s
    .concurrency_limit(100)                              // tối đa 100 request đang bay
    .service(upstream_client);
```
Thứ tự có ý nghĩa. `.timeout(5s).retry(policy)` đặt ngân sách 5 giây cho *toàn bộ* chuỗi retry; `.retry(policy).timeout(5s)` cho *mỗi lần thử* 5 giây, nên ba lần thử có thể mất 15 giây. Một điểm tinh tế hơn: timeout của một layer chỉ bao future do `call` trả về. Thời gian chờ trong `poll_ready` để có concurrency permit nằm ngoài nó, ở thứ tự nào cũng vậy, nên nếu muốn tính cả thời gian xếp hàng, bạn phải đặt `tokio::time::timeout` quanh `svc.ready().await` và lời gọi, cùng nhau, ở chỗ gọi. Các layer có sẵn ánh xạ thẳng sang mối quan tâm của proxy: `timeout` ([`06-proxy/01-upstream.md`](../06-proxy/01-upstream.md)), `retry` ([`06-proxy/05-retry.md`](../06-proxy/05-retry.md)), `limit` (concurrency và rate, [`07-security/07-ratelimit.md`](../07-security/07-ratelimit.md)), và `load_shed` ([`07-security/11-load-shedding.md`](../07-security/11-load-shedding.md)). `tower-http` thêm tracing, compression và CORS.

### Tự viết một middleware
Một middleware là một struct giữ service bên trong và implement `Service` bằng cách ủy quyền:

```rust
struct Logging<S> { inner: S }

impl<S, Req> Service<Req> for Logging<S>
where S: Service<Req>, Req: std::fmt::Debug {
    type Response = S::Response;
    type Error = S::Error;
    type Future = S::Future;                 // dùng lại future bên trong khi bạn chỉ làm việc trước nó

    fn poll_ready(&mut self, cx: &mut Context<'_>) -> Poll<Result<(), Self::Error>> {
        self.inner.poll_ready(cx)            // luôn ủy quyền readiness
    }
    fn call(&mut self, req: Req) -> Self::Future {
        tracing::info!(?req, "request");
        self.inner.call(req)
    }
}
```
Nếu middleware phải làm gì đó *sau khi* future bên trong xong, bạn cần một future type mới. Trên Rust stable bạn không gọi tên được type của một block `async` trong một associated type, nên hoặc viết một future có tên nhỏ (thường dùng `pin-project`), hoặc trả về `Pin<Box<dyn Future<...>>>` và trả chi phí allocation đã mô tả trong [`03-rust/18-async-traits.md`](../03-rust/18-async-traits.md).

### Gotcha về `poll_ready` và `Clone`
`call` nhận `&mut self` nhưng trả về một future thường sống lâu hơn lần borrow đó, nên future không giữ được `self`. Cách sửa hấp dẫn là `let mut inner = self.inner.clone();` rồi move bản clone vào một block `async move`. Cách này sai một cách tinh vi: bạn đã gọi `poll_ready` trên bản *gốc*, mà một bản clone mới không đảm bảo đã sẵn sàng (clone của một service đã giữ chỗ concurrency permit thì bắt đầu mà không có permit). Pattern trong tài liệu tower là hoán đổi, để instance đã sẵn sàng chính là instance chạy:

```rust
fn call(&mut self, req: Req) -> Self::Future {
    let clone = self.inner.clone();
    let mut inner = std::mem::replace(&mut self.inner, clone);  // `inner` là bản đã sẵn sàng
    Box::pin(async move { inner.call(req).await })
}
```

### Quan hệ với hyper, `pingora`, và thiết kế plugin của bạn
Tower là cách ghép hành vi *quanh* một thư viện protocol; hyper lo HTTP và một tower stack nằm ở chỗ của service. Pingora không dùng tower: trait `ProxyHttp` của nó là một tập callback mà framework gọi ở những điểm cố định trong vòng đời request ([`19-reading-source/pingora/reading-guide.md`](../19-reading-source/pingora/reading-guide.md)). Hai thiết kế đánh đổi khác nhau. Một tower stack được dựng từ các generic type, nên là static dispatch và không allocate cho mỗi request, nhưng type của stack lớn dần theo từng layer và không chọn layer lúc runtime được. Một `Vec<Box<dyn Middleware>>` ([`09-architecture/02-plugin.md`](../09-architecture/02-plugin.md)) có thể được lắp từ config lúc runtime, với giá là một allocation boxed-future cho mỗi lần gọi.

## Practice
Làm theo thứ tự này.

1. Đọc song song tài liệu của `hyper::service::Service` và `tower::Service`. **Done when** bạn đã ghi ra ba điểm khác nhau và mỗi thiết kế bắt caller chịu trách nhiệm điều gì.
2. Viết `Logging<S>` như trên và bọc một `tower::service_fn` trả về một response. **Done when** mỗi lời gọi có một dòng log và toàn bộ compile với `tower = { version = "0.5", features = ["util", "timeout", "limit"] }`.
3. Dựng `ServiceBuilder::new().timeout(1s).concurrency_limit(2).service(slow_service)` với `slow_service` mất 2 s, và gọi năm lần cùng lúc, mỗi lần làm `svc.ready().await?` rồi `call`. **Done when** bạn thấy hai lời gọi chạy trong khi ba lời gọi còn lại chờ ở `poll_ready`, và những lời gọi đang chạy fail với lỗi elapsed.
4. Đo thời gian các lời gọi phải chờ, từ lúc bắt đầu `ready()` tới khi có kết quả, rồi bọc `ready().await` và `call` cùng nhau trong `tokio::time::timeout`. **Done when** bạn chứng minh được bằng số đo rằng timeout của layer không tính thời gian chờ permit còn timeout ở chỗ gọi thì có.
5. Implement một middleware mà future của nó phải làm gì đó sau lời gọi bên trong, dùng pattern `mem::replace`. **Done when** bạn nói được trong một câu điều gì sẽ hỏng nếu dùng `clone()` thông thường với một service giữ permit trong `poll_ready`.
6. Trong [`labs/14-plugin`](../../labs/14-plugin), implement cùng hai hoặc ba middleware dưới dạng một tower stack và dưới dạng `Vec<Box<dyn Middleware>>`. **Done when** một benchmark `criterion` ([`03-rust/16-testing-idioms.md`](../03-rust/16-testing-idioms.md)) cho thấy chi phí mỗi request của từng cách, và bạn đã viết ra cách nào bạn sẽ ship và vì sao.

---

<!-- nav -->
← Trước: [`04-runtime/06-async-io.md`](06-async-io.md) · [Mục lục](00-README.md)
