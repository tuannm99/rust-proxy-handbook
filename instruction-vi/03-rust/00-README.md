# Rust

Phase 3. Đây không phải tutorial Rust: thư mục này giả định bạn đã biết syntax, và tập
trung vào những phần quyết định code proxy có đúng hay không, và có chịu được mức soi xét
của một kỹ sư systems/network/backend cấp principal hay không. Gồm: ownership xuyên qua các
task, lifetime trong buffer, unsafe ở ranh giới FFI, shared state, async, pinning, chuyện
dispatch/generics của type system, error handling, iterator/closure, smart pointer, các
concurrency pattern ngoài lock thô, macro, API design, FFI/ABI, và cách dữ liệu được biểu
diễn trong bộ nhớ.

## Cách đọc thư mục này

Thư mục này vẫn giả định bạn đã biết syntax Rust (biến, struct, enum, `match`, generic cơ
bản). Nó không phải một primer "học Rust từ số 0". Cái nó dạy từ đầu là những phần quyết định
Rust *ở mức proxy-grade* có đúng hay không. Từ đó, bạn có hai cách dùng:

- **Mới với async/unsafe/systems Rust:** đọc mọi file bên dưới theo thứ tự, từ
  [`01-ownership.md`](01-ownership.md) đến [`20-conversion-traits.md`](20-conversion-traits.md), và làm
  `## Practice` của từng file trước khi sang file kế. Sau đó dùng
  [`21-recall-and-review.md`](21-recall-and-review.md) để nhớ lâu. Hãy coi cả thư mục như một
  tutorial liên tục: mỗi nhóm xây trực tiếp trên nhóm trước (các nhóm bên dưới có nói rõ), và
  [`04-runtime/`](../04-runtime) giả định bạn đã nắm hết.
- **Đã quen với `Arc<Mutex<_>>`, `async`/`.await` và `unsafe` cơ bản:** nhảy thẳng tới nhóm
  thứ ba, "Kỹ năng kỹ thuật systems/backend"
  ([`11-concurrency-patterns.md`](11-concurrency-patterns.md) đến
  [`18-async-traits.md`](18-async-traits.md), cộng thêm [`19-send-and-sync.md`](19-send-and-sync.md) và [`20-conversion-traits.md`](20-conversion-traits.md) nếu bạn từng bị chặn bởi lỗi "cannot be sent between threads" hay một bound `From`/`AsRef`). Đó là phần một lập trình viên Rust đang đi làm
  ít có khả năng đã biết nhất, vì nó đặc thù cho việc xây production system chứ không phải kỹ
  năng Rust chung. Hai nhóm đầu chỉ cần ghé vào đúng file bạn còn thiếu (ví dụ
  [`06-pin.md`](06-pin.md) nếu `Pin` chưa bao giờ "thông", [`08-error-handling.md`](08-error-handling.md)
  nếu bạn chưa từng thiết kế error type hướng ra ngoài cho một library).

## Các file

**Ngôn ngữ cốt lõi và memory model** (lần đầu hãy đọc theo thứ tự; mọi thứ khác trong thư mục
này và trong [`04-runtime/`](../04-runtime) đều giả định bạn đã nắm các file này):
- [`01-ownership.md`](01-ownership.md) — move semantics, `Copy` vs `Clone`, quy tắc borrowing, drop order và RAII
- [`02-lifetimes.md`](02-lifetimes.md) — elision, struct giữ borrowed data, lifetime với async, HRTB
- [`03-unsafe.md`](03-unsafe.md) — `unsafe` mở ra những gì, hợp đồng bạn phải giữ, giữ nó tối thiểu và sound
- [`04-sync.md`](04-sync.md) — `Arc`, `Mutex` vs `RwLock`, atomics và `Ordering`, shared state vs message passing
- [`05-async.md`](05-async.md) — trait `Future`, async/await desugaring, cooperative scheduling, drop là cancel
- [`06-pin.md`](06-pin.md) — vì sao `Pin` tồn tại, self-referential future, `Unpin`

**Type system và idiom** (vốn từ vựng hằng ngày khi viết và đọc Rust ở mức proxy-grade):
- [`07-traits-and-generics.md`](07-traits-and-generics.md) — static vs dynamic dispatch, monomorphization, associated type, object safety
- [`08-error-handling.md`](08-error-handling.md) — `Result`/`?`, trait `Error` và chuỗi source, `thiserror` vs `anyhow`, panic vs error, mutex poisoning
- [`09-iterators-and-closures.md`](09-iterators-and-closures.md) — tính lazy, `Fn`/`FnMut`/`FnOnce`, `impl Trait` vs `Box<dyn Fn>`
- [`10-smart-pointers-and-interior-mutability.md`](10-smart-pointers-and-interior-mutability.md) — `Box`/`Rc`/`Arc`/`Weak`/`Cell`/`RefCell`/`Cow`, một dải liên tục

**Kỹ năng kỹ thuật systems/backend** (thứ phân biệt "biết syntax Rust" với "xây được production system bằng Rust"):
- [`11-concurrency-patterns.md`](11-concurrency-patterns.md) — channel (`mpsc`/`oneshot`/`broadcast`/`watch`), actor pattern so với shared state
- [`12-macros.md`](12-macros.md) — `macro_rules!`, hygiene, những chỗ proc-macro derive/attribute đã âm thầm chạy code thay bạn
- [`13-api-design-and-modules.md`](13-api-design-and-modules.md) — visibility như một hợp đồng, newtype, builder, sealed trait, semver
- [`14-ffi-and-abi.md`](14-ffi-and-abi.md) — `repr(C)`, `extern "C"`, ownership qua ranh giới FFI, vì sao plugin là `dyn Trait` chứ không phải `dylib`
- [`15-memory-layout.md`](15-memory-layout.md) — `repr(Rust)` vs `repr(C)`, size/align/padding, niche optimization, layout của enum, zero-sized type và `PhantomData`
- [`16-testing-idioms.md`](16-testing-idioms.md) — cấu trúc unit/integration/doctest, mock qua trait, table-driven test, `proptest`, `criterion`
- [`17-cargo-workspace.md`](17-cargo-workspace.md) — `Cargo.toml` của workspace, `[workspace.dependencies]`, hợp nhất feature flag, codegen bằng `build.rs`
- [`18-async-traits.md`](18-async-traits.md) — vì sao `async fn` trong trait không tự `dyn`-compatible, cách sửa boxed-future, `async-trait`, chi phí allocation mỗi lần gọi

**Bổ sung cho type system** (đánh số sau cùng để các link cũ không đổi; đọc mỗi file cùng file được nêu bên cạnh):
- [`19-send-and-sync.md`](19-send-and-sync.md) — `Send`/`Sync` và auto trait, vì sao `tokio::spawn` cần chúng, lỗi giữ guard qua `.await`, `unsafe impl Send` (đi cùng [`05-async.md`](05-async.md))
- [`20-conversion-traits.md`](20-conversion-traits.md) — `From`/`TryFrom`/`FromStr`, `AsRef` vs `Borrow`, `Deref` và vì sao newtype không nên implement nó (đi cùng [`08-error-handling.md`](08-error-handling.md) và [`13-api-design-and-modules.md`](13-api-design-and-modules.md))

**Bộ ôn tập** (dùng theo lịch 1/3/7/21 ngày, đừng chỉ dùng một lần):
- [`21-recall-and-review.md`](21-recall-and-review.md) — bộ khung mười hai điều cần nhớ, câu hỏi theo từng file, hình vẽ lại từ trí nhớ, các thí nghiệm đoán trước rồi compile

## Đi tiếp đến đâu

Nhóm ngôn ngữ cốt lõi là nền cho [`04-runtime/`](../04-runtime). Ngữ nghĩa cancellation của
[`05-async.md`](05-async.md) đặc biệt quay lại như một bug thật trong
[`06-proxy/01-upstream.md`](../06-proxy/01-upstream.md) (một future bị drop làm bỏ qua bước giảm
counter) và trong [`08-observability/03-tracing.md`](../08-observability/03-tracing.md) (một span
guard bị giữ qua `.await`). [`04-runtime/04-structured-concurrency.md`](../04-runtime/04-structured-concurrency.md)
đưa chính ý tưởng đó vào các API tokio thật (`JoinSet`, tính cancellation-safety của `select!`).

Nhóm type system và nhóm kỹ năng kỹ thuật systems là đầu vào trực tiếp cho
[`05-http-stack/`](../05-http-stack), [`06-proxy/`](../06-proxy) và [`09-architecture/`](../09-architecture):
- [`07-traits-and-generics.md`](07-traits-and-generics.md) là nền cho mọi thiết kế
  pluggable-strategy (load balancer, plugin system).
- [`11-concurrency-patterns.md`](11-concurrency-patterns.md) là nền cho connection pool trong
  [`06-proxy/01-upstream.md`](../06-proxy/01-upstream.md) và rate limiter trong
  [`07-security/07-ratelimit.md`](../07-security/07-ratelimit.md).
- [`15-memory-layout.md`](15-memory-layout.md) là điều kiện tiên quyết cho các thiết kế
  allocator/arena/slab trong [`14-memory/`](../14-memory) và phần cache-layout trong
  [`17-performance/`](../17-performance).
- [`16-testing-idioms.md`](16-testing-idioms.md) là phần kỹ năng Rust tương ứng với công việc
  hạ tầng load/fuzz/chaos trong [`12-testing/`](../12-testing).
- [`17-cargo-workspace.md`](17-cargo-workspace.md) giải thích chính cấu trúc `Cargo.toml` của
  repo này, và là nền cho bước codegen `build.rs` của
  [`05-http-stack/11-grpc.md`](../05-http-stack/11-grpc.md).
- [`18-async-traits.md`](18-async-traits.md) là gotcha cụ thể đằng sau trait middleware của
  [`09-architecture/02-plugin.md`](../09-architecture/02-plugin.md) và trait strategy của
  [`06-proxy/02-load-balancer.md`](../06-proxy/02-load-balancer.md), ngay khi một trong hai
  cần vừa async vừa `dyn` dispatch.

---

<!-- nav -->
Tiếp theo: [`03-rust/01-ownership.md`](01-ownership.md) →
