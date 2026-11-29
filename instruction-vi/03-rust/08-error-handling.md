# Error Handling

## What to learn

### `Result`, `Option`, và toán tử `?`
`Result<T, E>` biểu diễn một lỗi có thể phục hồi, còn `Option<T>` biểu diễn một
giá trị có thể không có. Toán tử `?` trả `Err`/`None` về sớm, và trong lúc đó
convert error type qua `From`. Vì vậy error type của một hàm thường là một enum tự
viết kèm `impl From<std::io::Error> for MyError`, chứ không phải `io::Error`
thô: enum đó gom mọi nguồn lỗi bên trong về một type duy nhất ở ranh giới API.

```rust
#[derive(Debug)]
enum ProxyError { Io(std::io::Error), BadUpstream(String) }
impl From<std::io::Error> for ProxyError {
    fn from(e: std::io::Error) -> Self { ProxyError::Io(e) }
}
fn connect() -> Result<std::net::TcpStream, ProxyError> {
    let s = std::net::TcpStream::connect("10.0.0.1:80")?; // io::Error auto-converted via From
    Ok(s)
}
```

### Trait `std::error::Error` và chuỗi nguyên nhân (source)
Mọi error type hợp tác tốt với hệ sinh thái đều implement `std::error::Error`. Trait này đòi `Debug + Display` và cung cấp một method tùy chọn, `source()`, trả về nguyên nhân bên dưới. Theo `source()` nhiều lần cho bạn một *chuỗi*: "upstream request failed" do "connection reset by peer" do một `io::Error`. `Display` chỉ nên mô tả đúng tầng của nó; việc in cả chuỗi là của bên báo cáo lỗi.

```rust
fn report(err: &(dyn std::error::Error + 'static)) -> String {
    let mut out = err.to_string();
    let mut cur = err.source();
    while let Some(e) = cur {
        out.push_str(": ");
        out.push_str(&e.to_string());
        cur = e.source();
    }
    out
}
```
`thiserror` điền `source()` giùm bạn từ các field `#[source]` và `#[from]` (xem bên dưới), còn `anyhow` in cả chuỗi bằng `{:#}` hoặc `{:?}`. `Box<dyn Error + Send + Sync + 'static>` là dạng đã xóa type; mọi error là `Error + Send + Sync + 'static` đều chuyển được vào nó qua `?`. Phần `Send + Sync` quan trọng với code async: một lỗi trả về từ một task đã spawn đi qua ranh giới thread ([`03-rust/19-send-and-sync.md`](19-send-and-sync.md)), và `anyhow` đòi đúng các bound này.

Gotcha: đừng vừa đưa text của source vào `Display` của mình vừa trả nó từ `source()`. Một bên báo cáo đi theo chuỗi sẽ in nó hai lần ("connection reset: connection reset"). Hoặc bọc nguyên nhân bằng `#[source]` và giữ message ngắn, hoặc format nó vào message và đừng phơi nó ra như một source.

### `thiserror` vs `anyhow`
`thiserror` derive `Display`/`Error` cho một enum cụ thể. Dùng nó ở nơi caller
cần `match` trên từng variant để quyết định hành vi (retry, hay trả `502`, hay
`503`, theo [`01-network/15-http.md`](../01-network/15-http.md)). `anyhow::Error`
là một cái hộp "lỗi nào cũng được" đã xóa type, có hỗ trợ nối thêm context. Dùng
nó trong code glue hoặc binary (`main.rs`, phần khởi tạo CLI), nơi bạn chỉ cần
log hoặc dừng chương trình mà không cần caller `match` variant. Đừng đưa
`anyhow` vào public API của một library: mọi caller phía sau cũng phải phụ thuộc
vào `anyhow` và không còn `match` được variant nữa. Đây là kiểu lạm dụng phổ
biến nhất của hai crate này.

```rust
// library-ish: concrete, matchable
#[derive(thiserror::Error, Debug)]
enum UpstreamError {
    #[error("upstream unreachable: {0}")]
    Unreachable(#[from] std::io::Error),
    #[error("upstream timed out")]
    Timeout,
}

// binary glue: just propagate + add context
fn load_config(path: &str) -> anyhow::Result<Config> {
    let text = std::fs::read_to_string(path)
        .with_context(|| format!("reading config at {path}"))?;
    Ok(toml::from_str(&text)?)
}
```

### Panic là bug, không phải lỗi bạn lường trước
Một panic nghĩa là có một invariant mà code cho là đúng nhưng thực tế sai: index
ngoài giới hạn, một `.unwrap()` trên `None` mà "lẽ ra không bao giờ xảy ra", hay
tràn số nguyên ở debug mode. Một proxy tuyệt đối không được để input sai dạng do
attacker kiểm soát chạm tới `.unwrap()`/`.expect()`, vì đó là một lỗ DoS có thể
kích hoạt từ xa. Hãy dành panic cho lỗi của lập trình viên, nơi bạn muốn có stack
trace lúc phát triển. Mọi thứ đến từ input mạng thì trả về `Result`.

Gotcha: một panic bên trong task chạy bằng `tokio::spawn` không làm sập process.
Nó bị bắt lại và hiện ra dưới dạng một `Err` trên `JoinHandle` của task đó. Nhưng
nếu không có ai await handle đó, panic bị nuốt mất, và connection chỉ biến mất mà
không để lại dòng log nào. Cả phần bàn về spawn trong
[`03-rust/04-sync.md`](04-sync.md) lẫn
[`08-observability/01-logging.md`](../08-observability/01-logging.md) đều quay lại
điểm này: luôn theo dõi đường panic của task được spawn.

### Mutex poisoning và `catch_unwind`
Một `std::sync::Mutex` bị "poisoned" nếu một thread panic khi đang giữ lock. Từ đó
mọi lần `.lock()` đều trả về `Err`, thay vì lặng lẽ chạy tiếp với state có thể đã
hỏng. `parking_lot::Mutex` (một lựa chọn thay thế hay gặp trong code proxy) không
bao giờ poison. Đổi lại, bạn không phải xử lý đường lỗi poisoned-lock ở khắp nơi.
Nhiều codebase chọn cách này như một thỏa hiệp thực dụng, khi các critical section
đủ nhỏ và đã được audit. `std::panic::catch_unwind` bắt được panic tại một ranh
giới FFI hoặc bên trong một executor tự viết, nhưng nó không phải công cụ xử lý
lỗi đa dụng. Phần lớn code nên để ranh giới panic theo từng task của
`tokio::spawn` lo việc này, thay vì rắc `catch_unwind` khắp nơi.

## Practice
1. Thiết kế các enum `ProxyError`/`UpstreamError` bằng `thiserror`. Trong
   [`labs/05-reverse-proxy`](../../labs/05-reverse-proxy), ánh xạ mỗi variant sang
   đúng HTTP status (`502`/`503`/`504`) theo
   [`01-network/15-http.md`](../01-network/15-http.md).
2. Viết một `main.rs` nhỏ dùng `anyhow::Result` và `.context()` để load config, rồi
   so chuỗi lỗi in ra với một phiên bản dùng `Result<_, io::Error>` thô.
3. Chủ động panic trong một task chạy bằng `tokio::spawn` và xác nhận process vẫn
   chạy tiếp. Sau đó thêm code await `JoinHandle` và log panic đó, thay vì để nó
   biến mất âm thầm.
4. Trong một ví dụ nhỏ, thay `std::sync::Mutex` bằng `parking_lot::Mutex`. Ở bản
   dùng std, panic khi đang giữ lock và quan sát `Err` poisoned-lock. Rồi để ý
   rằng `parking_lot` không có cơ chế nào tương đương.
5. Tìm một `.unwrap()` trong code [`labs/01-http-parser`](../../labs/01-http-parser)
   của chính bạn đang chạy trên input do attacker kiểm soát, và chuyển nó thành
   một đường `Result` trả về lỗi parse thay vì panic.
6. Thêm một chuỗi `source()` vào `UpstreamError` của bạn (bên dưới là một `io::Error`), rồi viết hàm `report` in cả chuỗi. Xác nhận mỗi tầng xuất hiện đúng một lần, và việc chuyển lỗi của bạn thành `Box<dyn Error + Send + Sync>` rồi trả ra khỏi một task `tokio::spawn` compile được.

---

<!-- nav -->
← Trước: [`03-rust/07-traits-and-generics.md`](07-traits-and-generics.md) · [Mục lục](00-README.md) · Tiếp theo: [`03-rust/09-iterators-and-closures.md`](09-iterators-and-closures.md) →
