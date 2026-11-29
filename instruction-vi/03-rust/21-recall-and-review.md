# Recall and Review: Making the Rust Material Stick

Rust là thư mục mà kiểu "đọc xong thấy hiểu" lộ ra nhanh nhất, vì compiler
không cho bạn giả vờ. File này là bộ câu hỏi ôn tập cho `03-rust/`, cùng dạng
với [`01-network/22-recall-and-review.md`](../01-network/22-recall-and-review.md) và
[`02-linux/22-recall-and-review.md`](../02-linux/22-recall-and-review.md): một bộ khung để nhớ, câu hỏi theo
từng file, hình vẽ lại từ trí nhớ, và các thí nghiệm "đoán trước rồi compile".
File này không dạy thêm gì mới; nó bắt bạn dùng lại những gì các file khác đã dạy.
Phương pháp (che đáp án, tự trả lời thành tiếng hoặc bằng chữ, rồi mới kiểm
tra; ôn lại sau 1/3/7/21 ngày) nằm ở
[`00-introduction/03-study-loop.md`](../00-introduction/03-study-loop.md).

## What to learn

### Một câu hỏi gom mọi thứ lại
*Giá trị này thuộc về ai, ai được xem hoặc sửa nó ngay lúc này, và điều đó đúng
trong bao lâu?* Ownership trả lời "ai sở hữu", borrowing trả lời "ai được xem
hoặc sửa", lifetime trả lời "trong bao lâu", `Send`/`Sync` trả lời "từ những
thread nào", `Pin` trả lời "nó có được di chuyển không". Khi một thông báo lỗi
làm bạn rối, hãy hỏi xem nó thật sự đang nói về cái nào trong năm cái đó.

### Bộ khung: mười hai điều cần nhớ
1. Một giá trị có **đúng một owner**; gán một giá trị không phải `Copy` là
   **move** nó. [`01-ownership.md`](01-ownership.md)
2. Borrowing là quy tắc **riêng**: nhiều `&T` **hoặc** một `&mut T`, không bao
   giờ cùng sống một lúc. Quy tắc này có để loại bỏ use-after-free, iterator
   invalidation và data race. [`01-ownership.md`](01-ownership.md)
3. **Lifetime** là bằng chứng rằng một reference không sống lâu hơn dữ liệu nó
   trỏ tới; phần lớn được compiler tự suy ra (**elision**). [`02-lifetimes.md`](02-lifetimes.md)
4. `unsafe` không tắt các kiểm tra; nó cho phép bạn tự khẳng định những
   invariant mà compiler không kiểm chứng được, và **bạn** chịu trách nhiệm cho
   chúng. [`03-unsafe.md`](03-unsafe.md)
5. `Arc` chia sẻ ownership giữa các thread; `Mutex`/`RwLock`/atomic làm cho việc
   sửa dữ liệu an toàn; **`Send`** = được chuyển sang thread khác, **`Sync`** =
   `&T` được chia sẻ giữa các thread. [`04-sync.md`](04-sync.md), [`19-send-and-sync.md`](19-send-and-sync.md)
6. Một `async fn` là một **state machine** không làm gì cho tới khi được poll;
   `.await` là điểm tạm dừng; **drop một future là hủy nó**. [`05-async.md`](05-async.md)
7. **`Pin`** tồn tại vì một future giữ reference vào chính nó sẽ hỏng nếu bị
   di chuyển. [`06-pin.md`](06-pin.md)
8. Generic là **static dispatch** (monomorphization, nhanh, binary lớn hơn);
   `dyn Trait` là **dynamic dispatch** (vtable, chỉ một bản code, có luật
   object safety). [`07-traits-and-generics.md`](07-traits-and-generics.md)
9. Library trả về **error có kiểu** (`thiserror`); application thì dùng `anyhow`
   để nối các phần lại; `?` chuyển đổi error qua `From`. [`08-error-handling.md`](08-error-handling.md)
10. Một closure là `Fn`, `FnMut` hay `FnOnce` tùy **nó làm gì với thứ nó bắt
    được**; `move` nói về việc **giá trị được bắt nằm ở đâu**, và bắt buộc khi
    closure phải sống lâu hơn scope tạo ra nó (như `spawn`).
    [`09-iterators-and-closures.md`](09-iterators-and-closures.md), [`04-runtime/01-tokio.md`](../04-runtime/01-tokio.md)
11. Chia sẻ bằng **message passing** khi có thể, bằng lock khi buộc phải; đừng
    bao giờ giữ guard của `Mutex` trong std qua một `.await`.
    [`11-concurrency-patterns.md`](11-concurrency-patterns.md)
12. Một public API là một **hợp đồng**: visibility, newtype, builder và sealed
    trait là cách bạn giữ lời hứa mà vẫn còn sửa được về sau.
    [`13-api-design-and-modules.md`](13-api-design-and-modules.md)

### Bộ câu hỏi, theo từng file
Trả lời từng câu mà không xem ghi chú, rồi mới mở file kiểm tra. Câu có dấu sao
(*) là những câu mọi người hay sai nhất.

**01 ownership** ([`01-ownership.md`](01-ownership.md))
- Lỗi ownership và lỗi borrowing khác nhau thế nào? Cho một ví dụ mỗi loại. *
- Vì sao `let first = &v[0]; v.push(4); use(first);` không compile? Nếu compile được thì chuyện gì xảy ra trong bộ nhớ? *
- Khi nào `Copy` là đúng, và khi nào một `.clone()` vô tình là bug hiệu năng?
- Biến local bị drop theo thứ tự nào, còn field của struct thì theo thứ tự nào?

**02 lifetimes** ([`02-lifetimes.md`](02-lifetimes.md))
- Một lifetime annotation thay đổi gì lúc chạy? *
- Vì sao struct giữ một `&[u8]` trỏ vào read buffer cần một lifetime parameter?
- `'static` nghĩa là gì khi nằm trong một bound, so với khi nằm trên một reference? *

**03 unsafe** ([`03-unsafe.md`](03-unsafe.md))
- Kể tên năm việc `unsafe` cho phép. Nó *không* tắt cái gì?
- Bạn phải ghi tài liệu invariant nào cho một `unsafe fn`, và ghi ở đâu?

**04 sync** ([`04-sync.md`](04-sync.md))
- `Arc<Mutex<T>>` vs `Arc<RwLock<T>>` vs atomic: chọn một cái cho bộ đếm request, một cho config snapshot đọc trên mọi request, và một cho connection pool. Bảo vệ lựa chọn của bạn.
- `Send` và `Sync` mỗi cái hứa điều gì? Vì sao `Rc` không phải cả hai? *
- `Ordering::Relaxed` cho bạn điều gì, và không cho điều gì?

**05 async** ([`05-async.md`](05-async.md))
- `async fn f()` trả về gì, và thân hàm bắt đầu chạy khi nào? *
- Khi một future bị drop ở một `.await`, phần còn lại của hàm sẽ ra sao? Cho một bug do điều này gây ra. *
- Vì sao không thể giữ một `std::sync::MutexGuard` qua `.await` trong một task đã spawn?

**06 pin** ([`06-pin.md`](06-pin.md))
- Giải thích `Pin` cho một người bạn mà lần đầu không dùng từ "self-referential". Rồi giải thích lại có dùng từ đó. *
- Những type nào là `Unpin`, và vì sao điều đó làm `Pin` thành vô nghĩa với chúng?

**07 traits and generics** ([`07-traits-and-generics.md`](07-traits-and-generics.md))
- Trong một proxy, khi nào bạn chọn `dyn Trait` thay vì generic parameter?
- Điều gì làm một trait không object-safe? *

**08 error handling** ([`08-error-handling.md`](08-error-handling.md))
- Ngoài việc return sớm, `?` còn làm gì? *
- `thiserror` và `anyhow`, cái nào nên nằm trong public API của một library, và vì sao?

**09 iterators and closures** ([`09-iterators-and-closures.md`](09-iterators-and-closures.md))
- Với `|x| x + n`, `|x| { n += x; }` và `|x| drop(s)` (`s` là biến được bắt), mỗi cái là trait `Fn*` nào? *
- Khi nào bắt buộc dùng `move`, và nó có đổi trait `Fn*` bạn nhận được không? *
- Vì sao một iterator chain là lazy, và cái gì cuối cùng chạy nó?

**10 smart pointers** ([`10-smart-pointers-and-interior-mutability.md`](10-smart-pointers-and-interior-mutability.md))
- `Box` vs `Rc` vs `Arc`: mỗi cái thêm gì so với một giá trị thường?
- `RefCell` dời việc kiểm tra borrow sang đâu, và chuyện gì xảy ra khi bạn vi phạm?

**11-18** (concurrency, macros, API design, FFI, layout, testing, workspace, async traits)
- Loại channel nào trả một reply về cho đúng một caller? Loại nào broadcast config mới nhất? (`11`)
- Điều gì khiến một derive macro chạy code của bạn lúc compile, và hygiene bảo vệ điều gì? (`12`)
- Một item `pub(crate)` hứa điều gì mà `pub` không hứa? (`13`)
- Vì sao một `dyn Trait` của Rust không thể an toàn đi qua ranh giới `dylib`? (`14`)
- Padding là gì, và `repr(C)` thay đổi điều gì? (`15`)
- Vì sao `async fn` trong một trait không tự dùng được như `dyn Trait`? (`18`)

**19-20** (auto trait, conversion)
- Vì sao `tokio::spawn` đòi `Send`, và quy tắc đó áp dụng cho những giá trị nào? *
- `Arc<RefCell<T>>` bị từ chối nhưng `Arc<Mutex<RefCell<T>>>` được chấp nhận. Vì sao? *
- Khi bạn viết `unsafe impl Send`, compiler hứa gì với bạn, và bạn hứa gì với nó? (`19`)
- `AsRef` và `Borrow` khác nhau thế nào, và cái nào làm cho `HashMap<String, V>::get(&str)` chạy được? * (`20`)
- Vì sao `x as u16` nguy hiểm với một độ dài lấy từ network, và nên thay bằng gì? (`20`)

### Vẽ lại từ trí nhớ
Vẽ các hình sau ra giấy, không xem ghi chú, rồi so lại:
- Một `Vec<u8>` trên stack và heap (`ptr, len, cap`) cùng một slice `&[u8]` trỏ vào nó, rồi vẽ `push` làm gì với cả hai.
- Hình `Arc<Mutex<T>>`: các handle, control block với strong count, cái lock, và dữ liệu.
- State machine của một future cho một `async fn` có hai `.await`: biến nào sống qua điểm tạm dừng nào.

### Đoán trước, rồi compile
Với mỗi đoạn code, viết dự đoán trước (compile được hay không; lỗi gì; hoặc in ra
gì). Rồi chạy và đọc hết thông báo.
- Lấy ví dụ `first`/`push` và dời `println!` lên trước `push`.
- Spawn một task bằng `tokio::spawn(async { println!("{n}") })` với `n` là biến local, có và không có `move`.
- Giữ một `std::sync::MutexGuard` qua một `.await` bên trong `tokio::spawn`.
- Đưa một `Rc` vào `thread::spawn`.
- Viết `70_000usize as u16` và `u16::try_from(70_000usize)` rồi in cả hai.

### Gotcha: compiler là người thầy, nhưng chỉ khi bạn chịu đọc
Phần lớn người mới lướt qua lỗi rồi thử luôn cách sửa đầu tiên được gợi ý. Hãy
đọc hết thông báo (các nhãn dưới đoạn code chỉ ra *hai* chỗ dùng xung đột nhau),
nói bằng lời xem nó đang bảo vệ quy tắc nào, rồi mới sửa code. Nếu cách sửa là
`.clone()`, hãy hỏi nó tốn bao nhiêu và liệu thiết kế mới là chỗ sai.

## Practice
1. Làm bộ câu hỏi `01`-`05` mà không xem tài liệu, viết ra giấy. **Done when** bạn có một danh sách mọi câu đã sai, kèm mục trong file trả lời câu đó.
2. Trả lời lại các câu đã sai sau 1, 3, 7 và 21 ngày (xem [`00-introduction/03-study-loop.md`](../00-introduction/03-study-loop.md)). **Done when** mỗi câu được trả lời đúng ở hai lần ôn liên tiếp.
3. Chạy cả bốn đoạn trong "Đoán trước, rồi compile". **Done when** mỗi dự đoán được viết ra *trước* khi chạy, và với câu nào đoán sai bạn giải thích được vì sao sai.
4. Vẽ lại ba hình từ trí nhớ. **Done when** lần đối chiếu với các file không tìm ra lỗi cấu trúc nào.
5. Trong [`labs/00-tcp-server`](../../labs/00-tcp-server), chú thích mọi `move`, `&`, `&mut` và `.clone()` trong code của bạn bằng một comment nói rõ điều nào trong mười hai điều của bộ khung buộc bạn viết như vậy. **Done when** không còn chỗ nào bạn không giải thích được.

---

<!-- nav -->
← Trước: [`03-rust/18-async-traits.md`](18-async-traits.md) · [Mục lục](00-README.md)
