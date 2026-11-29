# Conversion Traits: From, AsRef, Borrow, Deref

Rust không có conversion ngầm giữa các type, nên một nhóm nhỏ trait gánh mọi phép chuyển đổi mà bạn viết hoặc đọc. Biết signature của một hàm đang đòi trait nào là biết nó nhận được gì và tốn gì.

## What to learn

### `From`/`Into` và `TryFrom`/`TryInto`: chuyển đổi sang giá trị owned
`impl From<A> for B` nói rằng "luôn dựng được một `B` từ một `A`", và cho bạn `Into<B> for A` miễn phí. Hãy implement `From`, rồi gọi `.into()`. Dùng `TryFrom` khi phép chuyển đổi có thể thất bại, và trả về một error type nói rõ vì sao.

```rust
struct Port(u16);

impl TryFrom<u32> for Port {
    type Error = PortError;
    fn try_from(n: u32) -> Result<Self, Self::Error> {
        match u16::try_from(n) {
            Ok(p) if p != 0 => Ok(Port(p)),
            _ => Err(PortError::OutOfRange(n)),
        }
    }
}
```
Đây là cách input không đáng tin trở thành một type đã được validate, một lần ở rìa hệ thống: sau `Port::try_from`, phần còn lại của code không thể giữ một port bằng 0 hay 70000. Nó chính là ý tưởng newtype của [`03-rust/13-api-design-and-modules.md`](13-api-design-and-modules.md), chỉ khác là constructor được viết bằng một trait chuẩn.

`?` cũng dùng `From`: `?` trên một `Result<T, E1>` trong hàm trả về `Result<_, E2>` sẽ gọi `E2::from(e1)`. Đó là cơ chế đứng sau `#[from]` của `thiserror` ([`03-rust/08-error-handling.md`](08-error-handling.md)).

Gotcha: toán tử `as` giữa các kiểu số nguyên không bao giờ fail; nó âm thầm cắt cụt hoặc wrap. `70_000usize as u16` ra `4464`. Một độ dài lấy từ header hay frame phải đi qua `u16::try_from(len)?`, và lỗi phải trở thành một error response chứ không phải một con số sai ([`07-security/05-request-smuggling.md`](../07-security/05-request-smuggling.md) đầy những bug bắt đầu từ một độ dài không được kiểm tra).

Gotcha: `.into()` cần biết type đích. `let n: u64 = small.into();` chạy được; một `x.into()` trần truyền vào hàm generic thường thì không. Hãy ghi rõ type, hoặc dùng `T::from(x)`.

### `FromStr` và `parse`
`"8080".parse::<u16>()` chính là `u16::from_str("8080")`. Hãy implement `FromStr` cho các type của bạn mà đến từ text (một giá trị config, tên method, một CIDR) để `parse` dùng được trên chúng, và giữ error type mô tả đủ rõ. Nó là `TryFrom<&str>` với một cái tên theo quy ước và cú pháp gọi tiện hơn.

### `AsRef` và `Borrow`: nhận nhiều type mà không copy
`AsRef<T>` nghĩa là "tôi đưa được cho bạn một `&T` với chi phí rẻ". Nhận `impl AsRef<[u8]>` thì một hàm duy nhất chấp nhận `&[u8]`, `Vec<u8>`, `&str`, `String` và `bytes::Bytes`, không copy:

```rust
fn count_crlf(data: impl AsRef<[u8]>) -> usize {
    data.as_ref().windows(2).filter(|w| *w == b"\r\n").count()
}
```
`Borrow<T>` trông giống nhưng mang một lời hứa mạnh hơn: dạng borrowed và dạng owned phải hành xử giống hệt nhau với `Eq`, `Ord` và `Hash`. Lời hứa đó là thứ khiến `HashMap<String, V>::get` nhận được một `&str`: nó hash `&str`, và hash đó được đảm bảo khớp với hash của `String` đã lưu.

Gotcha: đừng dùng `AsRef` để tra một entry của map, và đừng implement `Borrow` chỉ để có một `get` tiện. Một type so sánh không phân biệt hoa thường mà được lưu trong `HashMap` thì không tra được qua `Borrow<str>`, vì `"Host"` và `"host"` bằng nhau với wrapper nhưng hash khác nhau với `str`. Map theo tên header cần một key type mà `Hash` và `Eq` của chính nó bỏ qua hoa thường, và một bước tra cứu dựng hoặc hạ chữ thường cho key đó.

### `Deref` và `DerefMut`: smart pointer, không phải kế thừa
`Deref` là thứ khiến `Box<T>`, `Arc<T>`, `String` (thành `str`), `Vec<T>` (thành `[T]`) và `MutexGuard<T>` hành xử như thứ chúng bọc. Hai tính năng của compiler nằm trên nó:

- *Deref coercion*: `&String` tự chuyển thành `&str`, `&Vec<u8>` thành `&[u8]`, `&Arc<T>` thành `&T` ở những chỗ đang cần một reference. Đó là lý do `fn f(s: &str)` nhận được `&owned_string`.
- *Auto-deref khi gọi method*: `arc.method()` tìm method trên `T` mà không cần viết `(*arc).method()`.

Gotcha: đừng implement `Deref` cho newtype của chính bạn để "thừa kế" method của type bên trong. Nó phơi ra toàn bộ API bên trong, kể cả những method phá bất biến của bạn (`Headers(Vec<(String, String)>)` với `Deref<Target = Vec<_>>` và `DerefMut` cho phép caller gọi `clear()` và `push()`), và làm mất lý do có newtype. Hãy viết vài method bạn thực sự muốn, hoặc implement `AsRef` để cho đọc.

### Chọn đúng trait
| Bạn muốn | Dùng |
|---|---|
| một giá trị owned mới, không thể fail | `From` / `Into` |
| một giá trị owned mới, có thể fail | `TryFrom` / `TryInto`, hoặc `FromStr` cho text |
| đọc một giá trị như một type khác, chi phí rẻ | `AsRef` |
| một dạng borrowed hash và so sánh giống dạng owned | `Borrow` |
| một giá trị chỉ bị clone khi bạn sửa nó | `Cow` ([`03-rust/10-smart-pointers-and-interior-mutability.md`](10-smart-pointers-and-interior-mutability.md)) |
| in một giá trị | implement `Display`; `ToString` có sẵn nên đừng implement trực tiếp |
| một wrapper giống pointer | `Deref` |

## Practice
Làm theo thứ tự này.

1. In `u16::try_from(70_000usize)` và `70_000usize as u16`. **Done when** bạn nêu được cả hai kết quả và giải thích vì sao cái thứ hai nguy hiểm với một độ dài đọc từ network.
2. Viết newtype `Port(u16)` với `TryFrom<u32>` và `FromStr`, từ chối 0 và mọi giá trị lớn hơn 65535. **Done when** một unit test cho thấy `"0"` và `"70000"` là lỗi còn `"8080"` được chấp nhận, và error type nói rõ quy tắc nào bị vi phạm. Dùng nó cho listen port trong config của [`labs/13-hot-reload`](../../labs/13-hot-reload).
3. Viết một hàm nhận `impl AsRef<[u8]>` và gọi nó với `&str`, `String`, `Vec<u8>` và `bytes::Bytes`. **Done when** cả bốn lời gọi compile với một hàm duy nhất và không có `.to_vec()` nào.
4. Dựng một `HashMap<String, Upstream>` và tra entry bằng `&str` mà không allocate. Sau đó bọc key trong type `CaseInsensitive(String)` và thử làm `get("host")` chạy qua `Borrow<str>`. **Done when** bạn nói được `Eq` hay `Hash` bị lệch, và thiết kế key nào sửa được nó.
5. Implement `Headers(Vec<(String, String)>)` với `Deref` và `DerefMut` tới `Vec<(String, String)>` và quan sát việc caller gọi được `clear()`. Thay cả hai bằng ba method bạn thực sự muốn. **Done when** code bên ngoài module không còn xóa được entry nào.
6. Trong [`labs/01-http-parser`](../../labs/01-http-parser), tìm mọi phép cast `as` giữa các kiểu số nguyên và đánh dấu mỗi cái là an toàn hay có mất mát. **Done when** mọi cast có mất mát được thay bằng `try_from` kèm trả về lỗi, và một test đưa `Content-Length` bằng `18446744073709551615` vào và nhận một lỗi sạch.

---

<!-- nav -->
← Trước: [`03-rust/19-send-and-sync.md`](19-send-and-sync.md) · [Mục lục](00-README.md) · Tiếp theo: [`03-rust/21-recall-and-review.md`](21-recall-and-review.md) →
