# Testing Idioms

## What to learn

### Unit test: `#[cfg(test)] mod tests`
Idiom chuẩn là đặt một `mod tests` ở cuối file, gắn `#[cfg(test)]` để nó chỉ được
compile khi chạy `cargo test`. Module này truy cập được các item private của module cha,
điều mà code bên ngoài crate không làm được. Vì thế unit test của Rust nằm ngay cạnh
code, chứ không nằm trong một cây thư mục test song song như ở nhiều ngôn ngữ khác.

```rust
fn parse_content_length(s: &str) -> Option<u64> { s.trim().parse().ok() }

#[cfg(test)]
mod tests {
    use super::*;
    #[test]
    fn rejects_negative() {
        assert_eq!(parse_content_length("-1"), None);
    }
}
```

### Integration test: thư mục `tests/`
Mỗi file nằm trực tiếp dưới `tests/` được compile thành một crate riêng, và chỉ link với
`pub` API của library. Nó dùng crate đúng như một consumer bên ngoài sẽ dùng, nên bắt
được loại lỗi "bên trong crate compile ổn, nhưng public API lại không làm được việc này"
mà unit test bỏ sót. Gotcha: code setup dùng chung phải nằm trong một submodule
(`tests/common/mod.rs`), không phải `tests/common.rs` ở top-level. Nếu không, cargo coi nó
là một test binary riêng không có test nào và đưa ra cảnh báo.

### Doctest: ví dụ trong tài liệu luôn phải compile được
Một block code Rust trong doc comment `///` được `cargo test` compile và chạy như một
test. Đây là loại test duy nhất của Rust đảm bảo các ví dụ trong tài liệu của bạn không
bao giờ âm thầm lỗi thời. Một lỗi rất hay gặp ở ngôn ngữ khác đơn giản là không thể xảy ra
ở đây, vì ví dụ được compiler kiểm tra.

````rust
/// Parses a CIDR prefix length.
///
/// ```
/// assert_eq!(my_crate::prefix_len("/24"), Some(24));
/// ```
pub fn prefix_len(s: &str) -> Option<u8> { s.strip_prefix('/')?.parse().ok() }
````
Gotcha: một doctest chỉ "chạy được" mà không assert gì sẽ tạo cảm giác an toàn giả. Hãy
viết doctest thật sự kiểm tra một giá trị, đừng viết loại chỉ chứng minh code không panic.

### Mock qua trait, không cần framework mocking
Cách mock idiomatic của Rust là viết một implementation thứ hai, chỉ dùng cho test, của
chính trait mà code production đã phụ thuộc vào. Không cần framework nào, vì ranh giới
trait vốn đã là chỗ để cắm vào. Thiết kế cho dễ test nghĩa là code đang được test phụ
thuộc vào `dyn UpstreamPool` (hoặc một generic `P: UpstreamPool`), chứ không phải một
`HyperUpstreamPool` cụ thể. Đó là cùng quyết định dispatch như ở
[`03-rust/07-traits-and-generics.md`](07-traits-and-generics.md), chỉ khác lý do.

```rust
trait Clock { fn now(&self) -> std::time::Instant; }
struct FixedClock(std::time::Instant);
impl Clock for FixedClock { fn now(&self) -> std::time::Instant { self.0 } }
// code production nhận `impl Clock` / `Arc<dyn Clock>`; test inject FixedClock
```
Gotcha: đừng thêm một trait chỉ để mock cho dễ, nếu nó chỉ có một implementation thật và
sẽ không bao giờ có cái thứ hai. Đó là trừu tượng hóa quá sớm. Hãy dùng nó khi thứ bạn mock
vốn không xác định được trong test (thời gian, network, số ngẫu nhiên), chứ đừng coi nó là
pattern mặc định.

### Table-driven test
Một danh sách các cặp `(input, expected)` được duyệt qua trong một hàm `#[test]` giữ cho
danh sách case dài vẫn dễ đọc, và thêm một case mới chỉ là diff một dòng. Đây là cách
idiomatic của Rust để khỏi viết N hàm test gần giống nhau.

```rust
#[test]
fn parses_hop_by_hop_headers() {
    let cases = [("Connection", true), ("Content-Type", false)];
    for (header, expected) in cases {
        assert_eq!(is_hop_by_hop(header), expected, "header={header}");
    }
}
```
Gotcha: luôn đưa input thật của dòng bị fail vào message của assertion (`"header={header}"`
ở trên). Thiếu nó, một table-driven test fail chỉ cho bạn biết *có* thứ gì đó hỏng, chứ
không cho biết *dòng nào*.

### Property-based testing với `proptest`
Thay vì tự chọn tay vài input mẫu, `proptest` sinh hàng trăm input ngẫu nhiên theo một dạng
bạn mô tả, rồi kiểm tra một invariant đúng với tất cả. Khi một case fail, nó tự thu nhỏ
(shrink) input về dạng nhỏ nhất mà vẫn còn fail. Cách này quan trọng nhất với parser và
encoder ([`05-http-stack/01-parser.md`](../05-http-stack/01-parser.md),
[`labs/01-http-parser`](../../labs/01-http-parser)), nơi những bug thú vị nằm ở các input
mà không ai nghĩ ra để tự viết.

```rust
proptest::proptest! {
    #[test]
    fn roundtrips_through_encode_decode(n in 0u64..u64::MAX) {
        let encoded = encode_varint(n);
        prop_assert_eq!(decode_varint(&encoded), Some(n));
    }
}
```

### Benchmark với `criterion`
`#[bench]` chỉ chạy được trên nightly, nên không phải lựa chọn mặc định thực tế.
`criterion` chạy benchmark đủ nhiều lần để có số đo có ý nghĩa thống kê, và theo dõi
regression so với lần chạy trước. Đây là công cụ bạn dùng trước khi tuyên bố một thay đổi
"nhanh hơn". Tự đo bằng `Instant::now()` quanh một vòng lặp thì quá nhiễu, chỉ tin được
như một lần kiểm tra thô.

## Practice
1. Thêm một `#[cfg(test)] mod tests` cho một hàm parse private trong
   [`labs/01-http-parser`](../../labs/01-http-parser), và viết một test gọi trực tiếp một
   helper private. Xác nhận rằng từ bên ngoài crate thì nó không compile.
2. Viết một integration test trong `tests/` cho [`labs/03-router`](../../labs/03-router),
   chỉ dùng `pub` API của crate, và cố tình chạm vào một field private từ đó để xác nhận
   compiler ngăn bạn.
3. Viết một doctest cho một hàm public, có `assert_eq!` thật bên trong. Rồi phá hàm đó và
   xác nhận `cargo test` fail ở doctest.
4. Định nghĩa một trait `Clock` (hoặc một dependency không xác định tương tự) trong
   [`labs/11-rate-limit`](../../labs/11-rate-limit), inject một `FixedClock` trong test, và
   viết một test mà nếu không có nó thì sẽ flaky.
5. Viết một test round-trip bằng `proptest` cho một cặp encode/decode trong workspace của
   bạn (hàm normalize giá trị header, một varint encoder), và để nó tìm ra một edge case mà
   bạn không tự nghĩ ra được.
6. Cài `criterion` cho một hàm trên hot path (một lượt tra routing, một lần parse header),
   và ghi lại baseline trước khi thay đổi hiệu năng, để sau đó bạn chứng minh được thay đổi
   đó thật sự có tác dụng.

---

<!-- nav -->
← Trước: [`03-rust/15-memory-layout.md`](15-memory-layout.md) · [Mục lục](00-README.md) · Tiếp theo: [`03-rust/17-cargo-workspace.md`](17-cargo-workspace.md) →
