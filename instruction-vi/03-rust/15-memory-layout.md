# Memory Layout and Representation

## What to learn

### `repr(Rust)` vs. `repr(C)`: compiler có thể sắp xếp lại field của bạn
Khi không có `#[repr(...)]` rõ ràng, compiler được tự do sắp xếp lại field của struct để
giảm padding. Hai struct có cùng danh sách field vẫn có thể có layout khác nhau, và thứ tự
field trong bộ nhớ không cần trùng thứ tự khai báo. Với code Rust thuần, điều này phần lớn
không quan trọng, vì field được truy cập theo tên. Nó chỉ quan trọng khi bạn cần một layout
ổn định: FFI ([`03-rust/14-ffi-and-abi.md`](14-ffi-and-abi.md)), hoặc khi tính toán việc
nhét struct nóng vào một cache line
([`17-performance/01-cpu-cache.md`](../17-performance/01-cpu-cache.md)).

```rust
struct A { a: u8, b: u64, c: u8 }              // repr(Rust): compiler may pack tighter than declared order
#[repr(C)] struct B { a: u8, b: u64, c: u8 }   // fields stay in declared order, C-style padding rules
```

### Size và alignment: `size_of`, `align_of`, và padding
Mọi type đều có kích thước và yêu cầu alignment. Tổng kích thước của một struct thường
được làm tròn lên thành bội số của alignment lớn nhất trong các field. Vì vậy *thứ tự* field
ảnh hưởng tới tổng kích thước, kể cả dưới `repr(C)`: gom các field cùng kích thước lại với
nhau sẽ giảm padding lãng phí.

```rust
use std::mem::size_of;
#[repr(C)] struct Bad { a: u8, b: u64, c: u8 }  // u64's 8-byte alignment forces padding around both u8s
#[repr(C)] struct Good { b: u64, a: u8, c: u8 } // both u8s pack together after the u64
assert!(size_of::<Good>() < size_of::<Bad>());
```
Với một struct được cấp phát cho từng connection ở quy mô lớn (một proxy có thể giữ hàng
chục nghìn connection cùng lúc), chênh lệch padding kiểu này là bộ nhớ thật, không phải
micro-optimization. Xem [`17-performance/01-cpu-cache.md`](../17-performance/01-cpu-cache.md)
và [`17-performance/04-memory-layout.md`](../17-performance/04-memory-layout.md) cho phần
bàn sâu hơn về việc xếp cache line, mà file này là điều kiện tiên quyết.

### Niche optimization: vì sao `Option<&T>` có cùng kích thước với `&T`
Compiler tận dụng các bit pattern không hợp lệ của một type (một reference không bao giờ
null) để biểu diễn `None` bằng chính pattern không thể xảy ra đó. Nhờ vậy `Option<&T>`,
`Option<Box<T>>` và `Option<NonZeroU32>` đều không tốn thêm byte nào so với type không bọc
Option. Đây là một tối ưu có tác dụng thật, không phải chuyện lặt vặt: nó là lý do cụ thể
vì sao Rust idiomatic dùng `Option<NonZeroU32>` thay vì `Option<u32>` cho một id không bao
giờ bằng không.

```rust
assert_eq!(size_of::<Option<&u8>>(), size_of::<&u8>()); // niche-optimized: zero extra cost
assert_eq!(size_of::<Option<std::num::NonZeroU32>>(), size_of::<u32>());
```

### Layout của enum: tag cũng tốn chỗ
Một enum thông thường có các variant mang dữ liệu sẽ có kích thước bằng variant lớn nhất
cộng thêm một tag để phân biệt. Một `Result<SmallOk, HugeErr>` phải trả giá bằng kích thước
của `HugeErr` ngay cả trên đường thành công. Nếu variant lỗi của một `Result` trên hot path
mang thứ gì đó lớn (cả một struct request), box nó lại (`Result<T, Box<HugeErr>>`) sẽ làm
type nhỏ đi cho trường hợp phổ biến.

```rust
enum Small { A, B(u8) }              // small
enum Mixed { A, B([u8; 256]) }       // sized for the 256-byte variant even when it's A
```

### Zero-sized type và `PhantomData`
Một type không có dữ liệu, như `()` hay `struct Idle;`, có kích thước 0 và không tốn gì lúc chạy. Nhờ vậy nó là cách miễn phí để đặt thông tin vào *type* thay vì vào giá trị: typestate pattern trong [`13-algorithms/fsm.md`](../13-algorithms/fsm.md) là `Conn<Idle>` so với `Conn<Closed>` với cùng một layout.

`PhantomData<T>` là một marker kích thước 0, nói với compiler "hãy coi struct này như đang giữ một `T`" mà không lưu `T` nào. Bạn cần nó khi một tham số generic không được field nào dùng:

```rust
struct Id<T> { index: u32, _kind: PhantomData<fn() -> T> } // một Id<Upstream> không phải một Id<Route>

struct Conn<State> { fd: i32, _state: PhantomData<State> }
```
Cả hai dạng có kích thước bằng các field thật của chúng, và `size_of::<PhantomData<T>>()` là 0. Marker này còn quyết định struct nhận auto trait nào ([`03-rust/19-send-and-sync.md`](19-send-and-sync.md)): `PhantomData<T>` làm struct hành xử như thể nó sở hữu một `T` (chỉ `Send` nếu `T` là `Send`), còn `PhantomData<fn() -> T>` nhắc tới `T` mà không ảnh hưởng `Send`/`Sync`, thường là thứ một handle kiểu index cần. Một wrapper quanh raw pointer hay dùng `PhantomData<T>` để nói rằng nó sở hữu giá trị được trỏ tới.

Gotcha: một tham số generic mà không field nào và không `PhantomData` nào nhắc tới là lỗi compile ("parameter `T` is never used"), và chính lỗi đó thường là lý do bạn tìm đến nó.

### Vì sao điều này liên quan tới buffer pool và arena
Các thiết kế arena/slab/object-pool trong [`14-memory/`](../14-memory) đều giả định bạn biết
chính xác kích thước và alignment của thứ cần lưu. Bạn không thiết kế được một slab
allocator ([`14-memory/05-slab-allocator.md`](../14-memory/05-slab-allocator.md)) nếu không
biết mỗi slot cần lớn bao nhiêu, và đó chính là `size_of`/`align_of` áp lên struct
connection-state thực tế của bạn.

## Practice
1. Lấy một struct state theo từng connection trong
   [`labs/05-reverse-proxy`](../../labs/05-reverse-proxy), in `std::mem::size_of::<T>()`,
   sắp xếp lại field theo kích thước giảm dần, và đo xem nó có nhỏ đi không. Dưới
   `repr(Rust)`, compiler có thể đã tự sắp xếp lại giúp bạn, nên hãy thêm `#[repr(C)]` rồi
   so sánh, để thấy một thứ tự khai báo tệ sẽ tốn bao nhiêu.
2. Tự kiểm chứng tuyên bố về niche optimization: so sánh `size_of::<Option<u32>>()` với
   `size_of::<Option<std::num::NonZeroU32>>()` và với `size_of::<Option<&u32>>()`.
3. Dựng một `Result<T, E>` với `E` là một struct lớn, đo `size_of::<Result<T, E>>()`, rồi
   box `E` lại và đo lần nữa.
4. Đọc [`14-memory/05-slab-allocator.md`](../14-memory/05-slab-allocator.md) và nối cách nó
   tính kích thước slot với phần bàn về `size_of`/`align_of` trong file này, bằng lời của
   bạn.
5. Thêm `#[repr(C)]` vào một struct hiện đang là `repr(Rust)`, rồi dùng `size_of` (hoặc
   `std::mem::offset_of!` nếu toolchain của bạn có) để kiểm tra xem layout có thật sự đổi
   không.
6. Tạo `Id<T>` như trên và assert `size_of::<Id<u8>>() == size_of::<u32>()`. Sau đó viết một hàm nhận `Id<Upstream>` và xác nhận một `Id<Route>` bị từ chối lúc compile. Dùng nó cho các slab handle trong [`13-algorithms/slab.md`](../13-algorithms/slab.md).

---

<!-- nav -->
← Trước: [`03-rust/14-ffi-and-abi.md`](14-ffi-and-abi.md) · [Mục lục](00-README.md) · Tiếp theo: [`03-rust/16-testing-idioms.md`](16-testing-idioms.md) →
