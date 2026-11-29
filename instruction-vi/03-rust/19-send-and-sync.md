# Send, Sync, and Auto Traits

Khi bắt đầu viết code async thật, lỗi compiler bạn gặp nhiều nhất là "future cannot be sent between threads safely". File này giải thích `Send` và `Sync` hứa điều gì, vì sao `tokio::spawn` đòi chúng, và cách đọc rồi sửa lỗi đó.

## What to learn

### `Send` và `Sync` hứa điều gì
Cả hai là *marker trait*: chúng không có method nào, chỉ ghi lại một sự thật về type để compiler kiểm tra.

- `T: Send` nghĩa là ownership của một `T` có thể chuyển sang thread khác.
- `T: Sync` nghĩa là một `&T` có thể chia sẻ với thread khác. Chính xác hơn, `T: Sync` khi và chỉ khi `&T: Send`.

Chúng là *auto trait*: compiler tự implement cho struct hoặc enum khi mọi field đều có trait đó, nên trong code thông thường bạn không bao giờ viết `impl Send for MyType`. Chỉ cần một field không có trait là cả type mất nó.

| Type | `Send` | `Sync` | Vì sao |
|---|---|---|---|
| `i32`, `String`, `Vec<T>` | có (nếu `T` có) | có (nếu `T` có) | dữ liệu owned thuần |
| `Rc<T>` | không | không | reference count không atomic |
| `Arc<T>` | nếu `T: Send + Sync` | nếu `T: Send + Sync` | count atomic, nhưng `T` được mọi holder dùng chung |
| `Cell<T>`, `RefCell<T>` | nếu `T: Send` | không | interior mutability không đồng bộ |
| `Mutex<T>` | nếu `T: Send` | nếu `T: Send` | lock tuần tự hóa truy cập, nên `T` không cần `Sync` |
| `std::sync::MutexGuard<'_, T>` | không | nếu `T: Sync` | OS có thể đòi unlock trên đúng thread đã lock |
| `*const T`, `*mut T` | không | không | compiler không giả định gì về raw pointer |

Dòng `Mutex` là dòng hay làm người ta ngạc nhiên: `Arc<Mutex<RefCell<u32>>>` dùng qua nhiều thread được, vì chính mutex làm cho truy cập trở nên độc quyền. So sánh với [`03-rust/04-sync.md`](04-sync.md) và [`03-rust/10-smart-pointers-and-interior-mutability.md`](10-smart-pointers-and-interior-mutability.md).

Bạn có thể hỏi compiler về một type bằng một hàm không làm gì cả:

```rust
fn assert_send<T: Send>() {}
fn assert_sync<T: Sync>() {}

assert_send::<Arc<Mutex<Vec<u8>>>>(); // compile được
assert_send::<Rc<u8>>();              // lỗi: `Rc<u8>` cannot be sent between threads safely
```

### Vì sao `tokio::spawn` đòi `Send + 'static`
Signature là `spawn<F: Future + Send + 'static>(f: F)`. Lý do nằm ở scheduler work-stealing trong [`04-runtime/01-tokio.md`](../04-runtime/01-tokio.md): sau bất kỳ `.await` nào, task có thể được một worker thread khác chạy tiếp. Future là một state machine ([`03-rust/05-async.md`](05-async.md)), và mọi biến local còn sống qua một `.await` đều là field của state machine đó. Vậy quy tắc là: **mọi thứ được giữ qua một `.await` phải là `Send`.** Giá trị không bao giờ sống qua `.await` thì không ảnh hưởng, nên cách sửa cho phần lớn các lỗi này là thu nhỏ scope.

`'static` là một yêu cầu riêng: task có thể sống lâu hơn hàm đã spawn nó, nên nó không được mượn từ stack của hàm đó.

`tokio::task::spawn_local`, hoặc runtime `current_thread` kèm `LocalSet` ([`04-runtime/03-runtime-config.md`](../04-runtime/03-runtime-config.md)), bỏ yêu cầu `Send` vì task không bao giờ rời thread của nó. Đổi lại, các task đó mất khả năng được schedule trên nhiều core.

### Lỗi kinh điển: giữ guard qua `.await`
```rust
tokio::spawn(async move {
    let mut stats = shared.lock().unwrap();   // std::sync::MutexGuard
    stats.requests += 1;
    upstream.write_all(&buf).await?;          // guard vẫn còn sống ở đây
    Ok::<_, std::io::Error>(())
});
// lỗi: future cannot be sent between threads safely
//   within `impl Future`, the trait `Send` is not implemented for `MutexGuard<'_, Stats>`
//   note: future is not `Send` as this value is used across an await
```
Hãy đọc dòng note, đừng chỉ đọc dòng đầu: nó gọi tên type và cái `.await` mà type đó đi qua. Có ba lối thoát, theo thứ tự nên ưu tiên:

1. **Thu nhỏ scope** để guard biến mất trước `.await`: đặt đoạn code lock vào một block `{ ... }` riêng, copy ra thứ bạn cần, rồi await sau block. Đừng chỉ dựa vào `drop(guard)`: phân tích của compiler từ trước đến nay dựa trên scope chứ không dựa trên move, nên block rõ ràng mới là dạng đáng tin.
2. **Dùng `tokio::sync::Mutex`** khi bạn thật sự phải giữ lock qua `.await`. Guard của nó là `Send`. Nó đắt hơn mutex của std, và giữ bất kỳ lock nào qua một `.await` chậm sẽ chặn mọi task khác muốn lock đó, nên hãy coi đây là dấu hiệu thiết kế có vấn đề chứ không phải cách sửa miễn phí.
3. **Cấu trúc lại** để shared state thuộc về một task duy nhất, các task khác nói chuyện với nó qua channel ([`03-rust/11-concurrency-patterns.md`](11-concurrency-patterns.md)).

Gotcha: `MutexGuard` của std là `!Send` dù dữ liệu bên trong có thể là `Send`. Lỗi nói về guard, không phải về dữ liệu của bạn.

### `Sync` và shared reference
`Arc<T>` chỉ là `Send` khi `T: Send + Sync`, vì mỗi thread giữ một bản clone đều nhận được `&T`. Đó là lý do `Arc<RefCell<T>>` bị từ chối (`RefCell` không `Sync`) còn `Arc<Mutex<T>>` được chấp nhận. Khi thấy "`RefCell<_>` cannot be shared between threads safely", câu trả lời gần như luôn là đổi loại interior mutability, chứ đừng cố cãi với compiler.

### `unsafe impl Send`: hứa điều compiler không kiểm tra được
Một struct giữ raw pointer, ví dụ một handle do thư viện C trả về ([`03-rust/14-ffi-and-abi.md`](14-ffi-and-abi.md)), mặc định là `!Send` và `!Sync`. Nếu tài liệu của thư viện nói handle được phép chuyển giữa các thread, bạn nói điều đó cho compiler:

```rust
struct Handle(*mut ffi::Ctx);
// SAFETY: thư viện ghi rõ một Ctx được dùng từ một thread tại một thời điểm,
// và Handle không có reference nào khác; chuyển nó giữa các thread là ổn.
unsafe impl Send for Handle {}
```
Đây chính là hợp đồng unsafe của [`03-rust/03-unsafe.md`](03-unsafe.md): một `unsafe impl` sai là một data race mà compiler không còn nhìn thấy. Hãy viết comment `SAFETY` trước, và chỉ implement `Send` mà không implement `Sync` trừ khi bạn cũng chứng minh được việc truy cập chia sẻ là an toàn. Bọc handle trong một `Mutex` thường tốt hơn một `unsafe impl Sync` trần.

### Trait object, closure, và async trait
Trait object không mang auto trait trừ khi bạn nêu tên chúng: `Box<dyn Handler>` không `Send`, còn `Box<dyn Handler + Send + Sync>` thì có. Hai cách để khỏi lặp lại:

- Biến chúng thành supertrait: `trait Handler: Send + Sync { ... }`, nên mọi `dyn Handler` đều có chúng.
- Nêu tên ở chỗ lưu object: `Arc<dyn Fn(Request) -> Response + Send + Sync>`.

Closure là `Send` khi mọi thứ nó capture là `Send`, nên một closure capture `Rc` không đưa được vào `std::thread::spawn` ([`03-rust/09-iterators-and-closures.md`](09-iterators-and-closures.md)).

`async fn` viết thẳng trong trait ([`03-rust/18-async-traits.md`](18-async-traits.md)) không hứa rằng future trả về là `Send`. Khi một hàm generic gọi method như vậy rồi đưa future cho `tokio::spawn`, bạn gặp đúng lỗi "cannot be sent" nhưng với một nguyên nhân khác. Cách sửa là đòi điều đó một cách rõ ràng, ví dụ khai báo method là `fn handle(&self, req: Request) -> impl Future<Output = Response> + Send`, hoặc dùng crate `trait_variant`.

## Practice
Làm theo thứ tự này.

1. Viết `assert_send` và `assert_sync` như trên rồi thử với `i32`, `Rc<i32>`, `Arc<Mutex<i32>>`, `Arc<RefCell<i32>>`, `std::sync::MutexGuard<i32>`, và `*mut u8`. Hãy viết dự đoán cho tất cả trước khi compile. **Done when** bảng của bạn khớp câu trả lời của compiler ở mọi dòng, và bạn giải thích được từng dòng mình đoán sai.
2. Trong một crate nháp có `tokio`, spawn một task giữ `std::sync::MutexGuard` qua một `.await` và đọc toàn bộ lỗi. **Done when** bạn chỉ ra được `.await` và type mà dòng note gọi tên, rồi sửa nó bằng cách thu nhỏ scope.
3. Sửa cùng chương trình đó theo cách thứ hai với `tokio::sync::Mutex`. **Done when** nó compile và bạn nói được trong một câu khi nào dùng mutex nào là đúng.
4. Chia sẻ một counter giữa các task bằng `Arc<RefCell<u64>>` và đọc lỗi. Thay bằng `Arc<Mutex<u64>>`, rồi riêng bản gốc thì chạy trên một `LocalSet` với `spawn_local`. **Done when** cả ba phiên bản đều compile được hoặc fail vì những lý do bạn giải thích được, và bạn nói được phiên bản `LocalSet` đã từ bỏ quyền tự do scheduling nào.
5. Trong [`labs/00-tcp-server`](../../labs/00-tcp-server), liệt kê mọi type đi qua ranh giới `tokio::spawn` và đánh dấu nó `Send`, `Sync` hay không theo auto-derive. **Done when** danh sách đã được viết ra và kiểm tra bằng `assert_send` cho ít nhất ba type.
6. Viết một struct giữ một buffer `*mut u8` và cho nó một `unsafe impl Send`. **Done when** comment `SAFETY` nêu đúng bất biến làm cho impl đó đúng, và bạn không dựng được phản ví dụ nào bằng safe code làm nó unsound.
7. Định nghĩa `trait Handler { async fn handle(&self, req: Request) -> Response; }`, rồi viết `fn run<H: Handler + Send + Sync + 'static>(h: Arc<H>)` có spawn `h.handle(...)`. **Done when** bạn đã thấy lỗi "future cannot be sent" và sửa nó bằng bound `+ Send` rõ ràng trên method.

---

<!-- nav -->
← Trước: [`03-rust/18-async-traits.md`](18-async-traits.md) · [Mục lục](00-README.md) · Tiếp theo: [`03-rust/20-conversion-traits.md`](20-conversion-traits.md) →
