# Macros

## What to learn

### Declarative macro: `macro_rules!`
`macro_rules!` so khớp pattern trên token stream tại chỗ gọi, rồi expand thành một
template cố định. Nó hữu ích khi thứ lặp đi lặp lại là cú pháp (lặp lại *dạng* của
code), chứ không phải logic (lặp lại *hành vi*, thứ mà một hàm hay generic bình
thường đã lo được). Hãy thử hàm hoặc generic trước. Chỉ dùng macro khi chúng thật sự
không diễn đạt được điều bạn cần.

```rust
macro_rules! metric_counter {
    ($name:ident) => {
        static $name: std::sync::atomic::AtomicU64 = std::sync::atomic::AtomicU64::new(0);
    };
}
metric_counter!(REQUESTS_TOTAL);
metric_counter!(ERRORS_TOTAL);
```

### Hygiene
Các identifier do macro sinh ra không vô tình bắt hay đụng tên với identifier tại
chỗ gọi: macro của Rust có hygiene, khác với `#define` thay chữ thuần túy của C. Vì
thế chúng an toàn hơn preprocessor macro rất nhiều. Cũng vì thế chúng khó debug hơn:
bạn không thể chỉ thay chữ trong đầu để đoán kết quả expand. `cargo expand` (một
subcommand cài thêm) là công cụ để thật sự thấy macro đã sinh ra gì.

### Proc-macro xuất hiện ở đâu trong dự án này
Bạn sẽ dùng derive macro và attribute macro liên tục mà không cần tự viết cái nào:
`#[derive(Serialize, Deserialize)]` (serde, parse config,
[`09-architecture/03-config.md`](../09-architecture/03-config.md)),
`#[derive(thiserror::Error)]` ([`03-rust/08-error-handling.md`](08-error-handling.md)),
`#[tokio::main]`/`#[tokio::test]` (attribute macro viết lại `fn main()` thành phần
thiết lập runtime cộng với thân hàm của bạn). Tự viết một proc-macro từ đầu (một
loại crate riêng, dùng `syn`/`quote` để parse và sinh lại token stream) là một kỹ năng
có thật nhưng hiếm: phần lớn kỹ sư, kể cả senior, làm cả năm không viết cái nào.
Trong công việc hằng ngày, quan trọng hơn nhiều là biết một derive/attribute macro
expand ra cái gì.

```rust
#[tokio::main] // attribute macro: expands to runtime setup + calls your async body
async fn main() { /* ... */ }
```

### Khi nào không nên dùng macro
Nếu một hàm generic, một trait hoặc một builder
([`03-rust/13-api-design-and-modules.md`](13-api-design-and-modules.md)) diễn đạt
được điều bạn muốn, hãy chọn chúng. IDE xử lý macro kém hơn xử lý generics
(autocomplete yếu hơn, lỗi compiler trỏ vào chỗ expand thay vì source của bạn). Macro
cũng khó đọc hơn một lời gọi hàm có tên, cho cả người đọc sau này, kể cả chính bạn.

## Practice
1. Cài `cargo expand` và chạy nó trên một struct nhỏ có
   `#[derive(Serialize, Deserialize)]`. Đọc `impl` được sinh ra và nói đại khái derive
   của serde đã tạo ra những gì.
2. Viết một `macro_rules!` sinh ra một hàm kiểm tra boolean cho mỗi variant của một
   enum (ví dụ `is_502!(status)`). Sau đó viết lại đúng thứ đó dưới dạng hàm hoặc
   trait method thường, và quyết định bản nào dễ đọc hơn.
3. Chủ động đặt một tên biến trùng với biến ở chỗ gọi, bên trong một expansion
   `macro_rules!`. Dùng `cargo expand` hoặc một test nhanh để xác nhận chúng không đụng
   nhau. Đó chính là hygiene đang làm việc.
4. Tìm một attribute macro có sẵn trong workspace này (`#[tokio::main]` trong bất kỳ
   `labs/*/src/main.rs` nào) và chạy `cargo expand --bin <name>` để xem đoạn khởi tạo
   runtime nó sinh ra.
5. Viết ra, bằng lời của bạn, vì sao bạn sẽ không dùng proc-macro để giải quyết một
   vấn đề boilerplate trong [`proxy`](../../proxy) trước khi đã loại trừ các lời giải
   bằng `macro_rules!`, generic hoặc trait.

---

<!-- nav -->
← Trước: [`03-rust/11-concurrency-patterns.md`](11-concurrency-patterns.md) · [Mục lục](00-README.md) · Tiếp theo: [`03-rust/13-api-design-and-modules.md`](13-api-design-and-modules.md) →
