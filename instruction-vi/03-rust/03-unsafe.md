# Unsafe Rust

## What to learn

### `unsafe` thực sự mở ra những gì
`unsafe` không tắt borrow checker hay type checker. Nó chỉ mở thêm đúng năm
khả năng: dereference raw pointer, gọi `unsafe` fn (kể cả FFI), implement
`unsafe` trait, sửa một biến `static` mutable, và truy cập field của union.
Mọi quy tắc khác của Rust vẫn áp dụng bên trong block `unsafe`. Khi viết
`unsafe`, bạn đang hứa với compiler rằng *chính bạn* đã tự kiểm tra một
invariant mà nó không thể kiểm tra được.

```rust
let x = 5;
let p = &x as *const i32;
unsafe {
    println!("{}", *p); // dereferencing a raw pointer requires unsafe
}
```

### Hợp đồng của unsafe
Mỗi `unsafe fn` có những tiền điều kiện ngầm (gọi là safety invariant) mà
caller phải giữ đúng. Chúng thuộc về một comment `// SAFETY:` ngay tại chỗ gọi,
giải thích *vì sao* invariant đó đúng, chứ không phải code đang làm gì. Một
proxy xây cho throughput sớm muộn cũng cần `unsafe` (buffer pool tự viết, FFI
vào `epoll`/`io_uring` qua `libc`). Thói quen viết rõ lập luận về an toàn là thứ
giữ cho code vẫn sound khi phần code xung quanh thay đổi.

```rust
// SAFETY: `len` bytes were just initialized by the read_exact call above,
// and buf.capacity() >= len was checked on the line before it.
unsafe { buf.set_len(len); }
```

### Các pattern unsafe phổ biến trong code networking hiệu năng cao
- Tính toán con trỏ thô trên một byte buffer để bỏ chi phí bounds-check trong
  vòng lặp parsing nóng. Thường chưa đáng làm trước khi profiling cho thấy nó
  cần thiết.
- FFI vào `libc` cho `epoll_ctl`/`epoll_wait`, các socket option thô
  (`setsockopt` cho `SO_REUSEPORT`, `TCP_NODELAY`), hoặc `io_uring`. Xem
  [`02-linux/14-epoll.md`](../02-linux/14-epoll.md),
  [`02-linux/15-io_uring.md`](../02-linux/15-io_uring.md).
- `Vec::set_len` sau khi ghi vào spare capacity (lấy qua `spare_capacity_mut`),
  để khỏi phải zero-initialize read buffer trước khi syscall `read()` điền vào
  nó.
- `unsafe impl Send`/`Sync` cho một wrapper type, khi bạn đã tự chứng minh được
  tính thread-safety mà compiler không suy ra được (ví dụ một ring buffer
  lock-free tự viết).

Gotcha: một `unsafe impl Send` sai, trên một type thực ra không an toàn để
chuyển giữa các thread, vẫn compile bình thường. Nó chỉ gây data race hoặc UB
khi timing rơi vào đúng thế. Loại bug này không bao giờ hiện ra trong test
single-thread, nhưng sẽ hiện ra dưới tải trên production.

### Giữ unsafe tối thiểu và sound
Bọc mỗi thao tác `unsafe` trong một hàm safe nhỏ nhất có thể, với tên và
signature khiến việc dùng sai trở nên khó. Đặt phần kiểm tra invariant ngay cạnh
code unsafe (một `assert!` ngay trước block `unsafe` phụ thuộc vào nó là loại
bảo hiểm rẻ). Hãy chạy `cargo miri test` trên các module dùng nhiều unsafe: Miri
bắt được cả một lớp lớn undefined behavior (truy cập ngoài giới hạn, pointer
provenance không hợp lệ, data race) mà `cargo test` thường vẫn compile và cho
chạy qua như không có gì.

## Practice
1. Viết một hàm wrapper safe quanh `Vec::set_len`, nhận một closure ghi vào
   `spare_capacity_mut` và trả về `Vec` có độ dài đúng. Đừng bao giờ để
   `set_len` trở thành API public.
2. Cài và chạy `cargo miri test` trên một type buffer-pool unsafe nhỏ. Cố tình
   đưa vào một lỗi ghi ngoài giới hạn và kiểm tra Miri bắt được nó.
3. Trong bài raw-epoll echo server ở [`02-linux/14-epoll.md`](../02-linux/14-epoll.md),
   liệt kê mọi lời gọi `unsafe` bạn cần (tạo socket, `epoll_ctl`, `epoll_wait`
   qua `libc`) và viết một comment `// SAFETY:` cho từng cái trước khi chạy code.
4. Tìm (trên docs.rs hoặc trong source) một `unsafe impl Send` thật trong một
   crate bạn đang dùng (tokio hoặc hyper), rồi giải thích bằng lời của bạn vì
   sao nó sound.

---

<!-- nav -->
← Trước: [`03-rust/02-lifetimes.md`](02-lifetimes.md) · [Mục lục](00-README.md) · Tiếp theo: [`03-rust/04-sync.md`](04-sync.md) →
