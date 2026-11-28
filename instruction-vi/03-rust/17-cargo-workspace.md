# Cargo Workspaces, Features, and Build Scripts

## What to learn

### `Cargo.toml` của workspace
Một section `[workspace]` với `members = ["labs/*", "proxy"]` (đúng như repo này) làm cho
mọi crate được liệt kê dùng chung một `Cargo.lock` và một thư mục `target/`. Version của
mỗi dependency được resolve một lần cho cả workspace, không phải cho từng crate. Vì vậy
khi thêm `tokio` vào một crate `labs/NN-*` mới, Cargo không resolve dependency lại từ đầu;
nó dùng lại version mà phần còn lại của workspace đã chốt.

```toml
# Cargo.toml ở gốc repo
[workspace]
members = ["labs/*", "proxy"]
resolver = "2"
```
Gotcha: một *package* dùng edition 2021 tự ngầm hiểu `resolver = "2"` (edition 2024 là
`"3"`). Nhưng một workspace *virtual* như gốc repo này không có edition riêng, và nếu bạn
không set rõ thì nó lặng lẽ rơi về resolver 1. Đó là lý do dòng trên có mặt. Điều này quan
trọng cho việc hợp nhất feature (feature unification) bên dưới: resolver v1 hợp nhất
feature qua dev-dependency, build-dependency và dependency theo target theo những cách khó
đoán hơn.

### `[workspace.dependencies]`: một version, khai báo một lần
Khai báo version của một dependency một lần dưới `[workspace.dependencies]`, rồi để mỗi
crate thành viên tham chiếu nó bằng `dep.workspace = true`. Cách này giữ mọi crate ở cùng
một version, và bạn khỏi phải lặp chuỗi version qua 18 file `Cargo.toml`, nơi nó chắc chắn
sẽ lệch dần.

```toml
# workspace root
[workspace.dependencies]
tokio = { version = "1", features = ["full"] }

# labs/05-reverse-proxy/Cargo.toml
[dependencies]
tokio = { workspace = true }
```

### Feature flag mang tính cộng dồn, và điều đó có hệ quả thật
Feature của Cargo được hợp nhất trên cả *lần build*, không phải theo từng crate. Nếu crate
A bật feature `client` của `hyper` và crate B (build trong cùng lần build workspace) bật
`server`, thì `hyper` được compile sẽ có cả hai. Vì thế, bỏ một feature khỏi `Cargo.toml`
của một crate có thể không làm binary nhỏ đi, nếu một thành viên khác của workspace vẫn
bật nó. Và một library crate gần như không bao giờ nên bật một feature "cho chắc", vì nó
âm thầm trở thành bắt buộc cho mọi consumer được build cùng.

Gotcha: feature phải thuần cộng dồn, nghĩa là bật một feature không bao giờ được làm mất
chức năng. Cargo cưỡng chế điều này ngay từ thiết kế chứ không phải một gợi ý về style,
chính vì nếu không thì việc hợp nhất sẽ khiến kết quả build phụ thuộc vào việc crate nào
khác tình cờ được compile cùng crate của bạn.

### `build.rs`: sinh code trước khi `rustc` chạy
`build.rs` ở gốc một crate được compile và chạy trước chính crate đó, và có thể ghi file
vào `OUT_DIR` để code của crate `include!` vào. Handbook này cần nó cho một trường hợp cụ
thể: `tonic-build`/`prost-build` compile file `.proto` thành struct Rust để hỗ trợ gRPC
([`05-http-stack/11-grpc.md`](../05-http-stack/11-grpc.md)). Code client/server được sinh ra
không tồn tại dưới dạng source bạn viết tay; nó được sinh lại mỗi lần build từ schema
`.proto`.

```rust
// build.rs
fn main() {
    tonic_build::compile_protos("proto/health.proto").unwrap();
}
```
Gotcha: một `build.rs` làm việc nặng thật (parse schema, gọi `protoc`) sẽ cộng thêm thời
gian thật vào mỗi lần clean build và mỗi lần chạy CI. Hãy giữ nó nhanh, và nếu build time
bắt đầu khó chịu, cân nhắc commit luôn code đã sinh cho các crate mà nhiều consumer
downstream build thường xuyên.

### Conditional compilation với `cfg` và feature
`#[cfg(feature = "tls")]` đưa cả một module vào hoặc ra khỏi quá trình compile tùy theo
một feature flag. Nhờ vậy một crate hỗ trợ được chức năng tùy chọn (một backend TLS tùy
chọn, một exporter metric Prometheus tùy chọn) mà không ép mọi consumer phải kéo về và
compile dependency đó.

```toml
[features]
default = []
tls = ["dep:tokio-rustls"]
```
```rust
#[cfg(feature = "tls")]
mod tls_listener;
```
Gotcha: bản thân dependency phải được khai báo là
`tokio-rustls = { version = "...", optional = true }`, vì `dep:` chỉ hoạt động với
dependency tùy chọn. Thiếu `optional = true` thì mọi consumer vẫn phải compile
`tokio-rustls` dù feature đang tắt. Thiếu tiền tố `dep:` thì Cargo tự tạo thêm một feature
public ngầm tên `tokio-rustls`, làm lộ tên dependency ra trong feature API của crate bạn.

## Practice
1. Thêm `[workspace.dependencies]` cho `tokio` và `bytes` ở gốc workspace của repo này, và
   chuyển hai crate `labs/*` sang dùng `dep.workspace = true` thay vì lặp lại version.
2. Thêm một feature flag vào một crate `labs/*` để compile có điều kiện một module tùy
   chọn (`#[cfg(feature = "...")]`). Dùng `cargo build --no-default-features` và
   `cargo build --features ...` để xác nhận module thật sự bị loại ra hoặc đưa vào.
3. Tự quan sát feature unification: chỉ bật một feature ở dev-dependency của một crate,
   build cả workspace, rồi xác nhận (qua `cargo tree -e features` hoặc tương tự) rằng một
   crate khác dùng cùng dependency đó cũng bị bật feature này.
4. Nối `build.rs` với `tonic-build` trong crate làm bài tập
   [`05-http-stack/11-grpc.md`](../05-http-stack/11-grpc.md) để compile một file `.proto`,
   rồi xem code được sinh ra dưới `target/*/build/*/out/`.
5. Đo thời gian clean build trước và sau khi thêm bước compile schema vào `build.rs`, rồi
   quyết định xem với quy mô workspace này thì có đáng commit code đã sinh không.

---

<!-- nav -->
← Trước: [`03-rust/16-testing-idioms.md`](16-testing-idioms.md) · [Mục lục](00-README.md) · Tiếp theo: [`03-rust/18-async-traits.md`](18-async-traits.md) →
