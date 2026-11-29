# Smart Pointers and Interior Mutability

## What to learn

### `Box<T>`: một owner, nằm trên heap
`Box<T>` là một vùng allocate trên heap, tuân theo cùng quy tắc move/borrow như
mọi giá trị owned khác, chỉ khác là dữ liệu nằm trên heap thay vì stack. Bạn cần
nó trong ba trường hợp: giá trị quá lớn để di chuyển cho rẻ; type đệ quy (một type
không thể chứa chính nó theo giá trị, nhưng chứa một `Box` của chính nó thì được);
và trait object (`Box<dyn Trait>`), vì `dyn Trait` không có kích thước biết trước
lúc compile.

```rust
struct Recursive { child: Box<Recursive> } // needs Box: without it, the type has infinite size
```

### `Rc<T>` vs `Arc<T>`: shared ownership, một thread hay nhiều thread
`Rc<T>` là shared ownership dùng reference count, cho code chạy trên một thread.
Bản thân bộ đếm không atomic nên rẻ hơn, nhưng `Rc` không phải `Send`/`Sync`.
`Arc<T>` là cùng ý tưởng với bộ đếm atomic, nên chia sẻ giữa các thread được.
Trong một proxy async, hầu như mọi thứ đều đi qua ranh giới thread nhờ
`tokio::spawn`, nên `Rc` hiếm khi xuất hiện. Nó chủ yếu nằm trong các future
single-thread có chủ đích, trên runtime `current_thread` hoặc `LocalSet`
([`04-runtime/03-runtime-config.md`](../04-runtime/03-runtime-config.md)). Thói
quen an toàn hơn là mặc định dùng `Arc`, và chỉ hạ xuống `Rc` khi một giá trị cố
tình được ghim vào một thread duy nhất.

### `Cell<T>` và `RefCell<T>`: interior mutability, một thread
Cả hai cho bạn sửa dữ liệu qua một shared reference (`&T`), điều mà borrow checker
thường cấm. `Cell<T>` dùng cho các type `Copy` qua `get`/`set`. Nó không cần
bookkeeping nào lúc chạy, chỉ là hoán đổi bộ nhớ thông thường. `RefCell<T>` dùng
được với mọi type qua `.borrow()`/`.borrow_mut()`. Nó áp dụng quy tắc aliasing của
Rust (một mutable *hoặc* nhiều immutable borrow) ngay lúc chạy thay vì lúc compile,
và vi phạm thì panic chứ không báo lỗi compile.

```rust
use std::cell::RefCell;
let cache: RefCell<std::collections::HashMap<String, String>> = RefCell::new(Default::default());
cache.borrow_mut().insert("k".into(), "v".into()); // fine
// let a = cache.borrow(); let b = cache.borrow_mut(); // panics at runtime: already borrowed
```
Gotcha: giữ một borrow của `RefCell` qua điểm `.await` là nguồn rất hay gặp của
panic "already borrowed" trong code async. Lý do là một task khác có thể chạy, và
cũng thử borrow, trong lúc task đầu đang tạm dừng. `Mutex`/`Arc<Mutex<_>>`
([`03-rust/04-sync.md`](04-sync.md)) được thiết kế đúng cho tình huống này: thay vì
panic lúc chạy, chúng buộc task sau phải chờ.

### `Mutex<T>`/`RwLock<T>`: cùng một dải, nhưng giữa nhiều thread
`RefCell` kiểm tra aliasing lúc chạy cho code một thread. `Mutex<T>`/`RwLock<T>`
làm việc tương đương cho nhiều thread: khi có tranh chấp, chúng chặn (block) chứ
không panic. [`03-rust/04-sync.md`](04-sync.md) đã bàn kỹ về chúng. Ý của file này
là bốn type đó nằm trên cùng một dải: kiểm tra lúc compile (`&`/`&mut` thuần),
kiểm tra lúc chạy cho một thread (`Cell`/`RefCell`), và chặn cho nhiều thread
(`Mutex`/`RwLock`).

### `Weak<T>`: một reference không giữ giá trị sống
`Arc::downgrade(&arc)` tạo ra một `Weak<T>`. Nó không được tính vào strong count, thứ quyết định khi nào giá trị bị drop, và `weak.upgrade()` trả về `Option<Arc<T>>`: `Some` khi giá trị còn sống, `None` sau khi `Arc` cuối cùng đã mất. `Rc` cũng có cặp tương tự.

Lý do cần nó là vòng tham chiếu. Nếu một pool sở hữu các connection qua `Arc<Conn>` và mỗi connection giữ một `Arc<Pool>` trỏ ngược lại, thì không count nào về 0 và cả hai bị leak. Hãy làm cho tham chiếu ngược trở nên yếu:

```rust
struct Pool { conns: Mutex<Vec<Arc<Conn>>> }
struct Conn { pool: Weak<Pool> }          // một Arc<Pool> ở đây sẽ tạo ra vòng

impl Conn {
    fn release(self: &Arc<Self>) {
        if let Some(pool) = self.pool.upgrade() {   // None nếu pool đã biến mất
            pool.give_back(self.clone());
        }
    }
}
```
Những chỗ khác proxy dùng nó: một task observer hoặc health-check không được giữ một upstream sống, và các cache entry trỏ tới một giá trị dùng chung mà không sở hữu nó. Luôn xử lý trường hợp `None` từ `upgrade()`: đó là một kết quả bình thường, không phải lỗi.

Gotcha: với `Arc::new`, giá trị và các bộ đếm nằm chung một allocation. Drop `Arc` cuối cùng chạy destructor của giá trị, nhưng bộ nhớ chỉ được giải phóng sau khi `Weak` cuối cùng cũng biến mất. Một `Weak` sống lâu trỏ tới một giá trị lớn sẽ giữ allocation đó lại.

### `Cow<'a, T>`: chỉ clone khi thật sự cần
`Cow` ("clone on write") giữ hoặc một borrowed reference hoặc một giá trị owned, và
chỉ clone khi thật sự phải sửa. Trên đường header-normalization
([`07-security/04-normalization.md`](../07-security/04-normalization.md)), phần
lớn request không cần sửa gì. Trả về `Cow::Borrowed` cho trường hợp phổ biến, và
chỉ allocate (`Cow::Owned`) khi một header thật sự phải viết lại, nhờ vậy gần như
mọi request đều không tốn allocation nào trên hot path.

```rust
fn normalize_header(v: &str) -> std::borrow::Cow<str> {
    if v.bytes().all(|b| !b.is_ascii_uppercase()) {
        std::borrow::Cow::Borrowed(v) // already normalized, zero allocation
    } else {
        std::borrow::Cow::Owned(v.to_ascii_lowercase())
    }
}
```

## Practice
1. Xây một `enum`/`struct` đệ quy nhỏ (ví dụ một config AST, xem
   [`15-parser/03-ast.md`](../15-parser/03-ast.md)) cần `Box` mới compile được. Bỏ
   `Box` đi và đọc lỗi "infinite size" của compiler.
2. Thử chia sẻ một `Rc<RefCell<T>>` qua ranh giới `tokio::spawn` và đọc lỗi `Send`
   hiện ra. Sửa bằng cách chuyển sang `Arc<Mutex<T>>` (hoặc
   `Arc<parking_lot::Mutex<T>>`).
3. Chủ động giữ một borrow `RefCell` qua `.await` trong một ví dụ async nhỏ để tái
   tạo panic "already borrowed". Rồi giải thích vì sao bản dùng `Mutex` tương đương
   sẽ deadlock thay vì panic, và vì sao điều đó cũng không hẳn tốt hơn. Liên hệ với
   [`03-rust/04-sync.md`](04-sync.md).
4. Viết một hàm header-normalization trả về `Cow<str>` (trong
   [`labs/01-http-parser`](../../labs/01-http-parser) hoặc trong bài tập
   normalization của [`07-security`](../07-security)), và assert rằng đường đã
   normalize không bao giờ allocate (ví dụ `matches!(result, Cow::Borrowed(_))`).
5. Đọc docs của `Arc::get_mut` và giải thích khi nào nó thành công (nó cần quyền
   truy cập độc quyền). Từ đó, nói vì sao nó hiếm khi được dùng trong một proxy mà
   các `Arc` được chia sẻ giữa nhiều task.
6. Dựng vòng pool/connection bằng hai `Arc` và quan sát strong count (`Arc::strong_count`) vẫn lớn hơn 0 sau khi cả hai bị drop. Phá vòng bằng `Weak`, rồi in `upgrade().is_some()` trước và sau khi pool bị drop.

---

<!-- nav -->
← Trước: [`03-rust/09-iterators-and-closures.md`](09-iterators-and-closures.md) · [Mục lục](00-README.md) · Tiếp theo: [`03-rust/11-concurrency-patterns.md`](11-concurrency-patterns.md) →
