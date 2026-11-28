# Arc, Mutex, RwLock, Atomics

## What to learn

### `Arc<T>`: shared ownership giữa các thread
`Arc` (atomic reference count) cho phép nhiều owner cùng chia sẻ một vùng heap
allocation giữa các thread một cách an toàn. Clone một `Arc` chỉ tăng một
refcount, không copy `T`. Đây là cách chuẩn để chia sẻ upstream pool, config
snapshot hay connection registry của proxy cho mọi task xử lý connection, mà
không phải copy nó trên từng request.

```rust
let pool: Arc<UpstreamPool> = Arc::new(build_pool());
let pool2 = pool.clone(); // cheap: one atomic increment
tokio::spawn(async move { pool2.pick_upstream(); });
```

Gotcha: bản thân `Arc<T>` chỉ cho quyền truy cập chia sẻ ở dạng *đọc* (`&T`).
Muốn sửa giá trị dùng chung, bạn cần interior mutability (`Mutex`/`RwLock`,
hoặc atomic). Ngoài ra `Arc<T>` đòi `T: Send + Sync` thì mới đi qua ranh giới
thread được, và compiler tự kiểm tra điều đó cho bạn.

### `Mutex<T>` vs `RwLock<T>`
`Mutex<T>` chỉ cho một thread truy cập tại một thời điểm, kể cả khi thread đó
chỉ đọc. `RwLock<T>` cho phép nhiều reader cùng lúc, HOẶC một writer. Lấy bảng
health của upstream làm ví dụ: nó được đọc trên mỗi request và chỉ thỉnh thoảng
được một health-checker chạy nền ghi vào. Với `RwLock`, hàng nghìn task request
đọc đồng thời mà không chặn nhau, đúng là kiểu truy cập bạn muốn. Dùng `Mutex`
khi tần suất đọc và ghi gần bằng nhau, hoặc khi sự đơn giản quan trọng hơn việc
cho nhiều reader chạy song song.

```rust
struct HealthTable(RwLock<HashMap<UpstreamId, bool>>);

impl HealthTable {
    fn is_healthy(&self, id: UpstreamId) -> bool {
        *self.0.read().unwrap().get(&id).unwrap_or(&false)
    }
}
```

Gotcha: nếu giữ một `std::sync::MutexGuard` qua một điểm `.await`, future sẽ
thành `!Send` (guard không phải `Send`, mà nó vẫn còn sống qua lúc await), và
`tokio::spawn` sẽ không nhận nó. Có hai cách xử lý: dùng `tokio::sync::Mutex`
(giữ qua `.await` được, đổi lại chậm hơn ngay cả khi không có tranh chấp), hoặc
tái cấu trúc code để guard bị drop trước khi await.

### Atomics và `Ordering`
Atomic (`AtomicU64`, `AtomicBool`, ...) cho phép đọc/ghi lock-free trên một giá
trị đơn lẻ. Chúng hợp với counter (số connection đang hoạt động,
request-per-second) trên hot path, nơi dùng `Mutex` là tốn không cần thiết.
`Ordering` quy định compiler và CPU được phép sắp xếp lại các thao tác quanh
thao tác atomic đó đến mức nào:
- `Relaxed` cho các counter độc lập với nhau.
- `Acquire`/`Release` khi thao tác atomic cần tạo quan hệ happens-before với
  vùng nhớ khác (ví dụ publish một con trỏ).
- `SeqCst` khi bạn muốn thứ tự toàn cục dễ suy luận nhất, và chấp nhận nó chậm
  nhất.

```rust
static ACTIVE_CONNS: std::sync::atomic::AtomicU64 = std::sync::atomic::AtomicU64::new(0);
ACTIVE_CONNS.fetch_add(1, std::sync::atomic::Ordering::Relaxed);
```

### Shared state vs message-passing
Có một câu nói nổi tiếng: "Đừng giao tiếp bằng cách chia sẻ bộ nhớ; hãy chia sẻ
bộ nhớ bằng cách giao tiếp." Với các channel `mpsc`/`broadcast`/`watch` của
tokio, bạn có thể bỏ `Mutex<State>` dùng chung, và thay bằng một task duy nhất
sở hữu state, còn mọi nơi khác gửi message cho nó. Cách này không có lock
contention và không có rủi ro deadlock do thứ tự lock. `tokio::sync::watch` đặc
biệt hợp với dữ liệu kiểu "giá trị mới nhất, nhiều reader", ví dụ một config
được reload trực tiếp ([`09-architecture/03-config.md`](../09-architecture/03-config.md)).
Còn khi dữ liệu lớn và clone nó mỗi lần cập nhật là phí (ví dụ một routing table
lớn), hãy dùng `RwLock`/`Arc` chia sẻ.

Gotcha: dưới tải thật, lock contention trên một `Mutex<Vec<Upstream>>` dùng
chung cho mọi task request là một nút thắt cổ chai rất hay tự gây ra. Hãy đo
trước khi nhảy sang cấu trúc lock-free, nhưng nhớ rằng `RwLock` và `watch` là
hai lối thoát nên thử đầu tiên.

## Practice
1. Xây một `HealthTable` như trên với `Arc<RwLock<HashMap<...>>>`. Spawn 8 task
   đọc nó trong vòng lặp và 1 task ghi vào nó mỗi 100ms, rồi kiểm tra các
   reader không chặn nhau.
2. Tạo ra lỗi "future cannot be sent between threads" bằng cách giữ một
   `std::sync::MutexGuard` qua một `.await`. Sửa nó bằng `tokio::sync::Mutex`,
   rồi sửa lại một lần nữa bằng cách tái cấu trúc để drop guard trước.
3. Thay một counter dùng `Mutex<u64>` bằng `AtomicU64`, rồi dùng một benchmark
   nhanh để xác nhận nó nhanh hơn khi có contention.
4. Trong [`labs/05-reverse-proxy`](../../labs/05-reverse-proxy), quyết định
   upstream pool của bạn là `Arc<RwLock<Vec<Upstream>>>`, hay do một task sở
   hữu và truy cập qua channel `tokio::sync::watch`. Implement một trong hai, và
   viết một câu giải thích vì sao bạn không chọn cái còn lại.
5. Cố tình tạo một deadlock giữa hai lock (task A lock X rồi Y, task B lock Y
   rồi X), rồi sửa bằng cách đặt một thứ tự lock nhất quán. Muốn hiểu lý thuyết
   đằng sau vì sao cách này hiệu quả, và các bài toán kinh điển
   (producer-consumer, readers-writers) mà `Mutex`/`RwLock`/channel đang giải,
   xem [`22-theory/01-deadlock.md`](../22-theory/01-deadlock.md) và
   [`22-theory/02-sync-classics.md`](../22-theory/02-sync-classics.md).

---

<!-- nav -->
← Trước: [`03-rust/03-unsafe.md`](03-unsafe.md) · [Mục lục](00-README.md) · Tiếp theo: [`03-rust/05-async.md`](05-async.md) →
