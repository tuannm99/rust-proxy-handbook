# Build and Deploy

Một proxy pass test trên laptop của bạn vẫn còn phải được build cho nhanh, đóng gói, và được khởi chạy bởi một thứ biết restart nó. File này nói về release build, container image và định nghĩa service, kèm những lỗi mà mỗi thứ gây ra.

## What to learn

### Release profile
`cargo build --release` có tối ưu, nhưng mặc định của nó ưu tiên thời gian compile. Các thiết lập quan trọng với proxy nằm trong `Cargo.toml` **ở gốc workspace**; một mục `[profile.*]` trong crate thành viên bị bỏ qua.

```toml
[profile.release]
lto = "thin"          # inline xuyên crate; "fat" build chậm hơn, đôi khi chạy nhanh hơn
codegen-units = 1     # ít unit hơn, tối ưu tốt hơn, build chậm hơn
debug = "line-tables-only"   # backtrace và flamegraph vẫn có file và số dòng
# panic giữ nguyên "unwind"
```

Đo trước và sau bằng cùng một bài load test ([`12-testing/01-load-testing.md`](../12-testing/01-load-testing.md)). Proxy tốn phần lớn thời gian cho I/O, nên phần lợi có thể nhỏ.

Gotcha: đừng đặt `panic = "abort"` để thu nhỏ binary. Với unwind, một panic chỉ giết một tokio task và các connection khác chạy tiếp ([`03-rust/08-error-handling.md`](../03-rust/08-error-handling.md)). Với abort, một request dính panic kéo sập mọi connection trong process.

Gotcha: `-C target-cpu=native` dùng các instruction của máy build. Chạy binary đó trên CPU cũ hơn thì nó chết với `SIGILL`.

### Linking và `Cargo.lock`
Build Linux mặc định link động với glibc. Binary build với glibc mới hơn glibc ở máy đích sẽ không khởi động được (``version `GLIBC_2.xx' not found``), nên hãy build trên cùng bản distro mà bạn sẽ chạy. Cách khác là một static binary với target `x86_64-unknown-linux-musl`. Nó chạy ở đâu cũng được, nhưng allocator của musl chậm khi nhiều thread, nên hãy đặt `#[global_allocator]` là jemalloc hoặc mimalloc rồi benchmark ([`14-memory/01-allocator.md`](../14-memory/01-allocator.md)). Kiểm tra thứ bạn vừa build bằng `file` và `ldd`.

Với một chương trình đem đi deploy, hãy commit `Cargo.lock` và build với `--locked`, để bản build đem chạy dùng đúng các version bạn đã test. Repo này đang ignore `Cargo.lock` trong `.gitignore`; hãy đổi điều đó trước khi deploy [`proxy`](../../proxy).

### Container image
Build ở một stage, chạy ở stage khác, để image chỉ mang binary chứ không mang toolchain.

```dockerfile
FROM rust:1-bookworm AS build
WORKDIR /src
COPY . .
RUN cargo build --release --locked -p proxy

FROM gcr.io/distroless/cc-debian12:nonroot
COPY --from=build /src/target/release/proxy /usr/local/bin/proxy
ENTRYPOINT ["/usr/local/bin/proxy"]
```

Cả hai stage đều là Debian 12 nên version glibc khớp nhau. Thêm một `.dockerignore` chứa `target/`, không thì mỗi lần build lại copy hàng GB artifact vào build context.

Có bốn điểm khác với khi chạy trên máy bạn:

- **PID 1 và signal.** Dùng dạng JSON của `ENTRYPOINT`. Dạng shell chạy proxy của bạn dưới `sh`, mà `sh` không chuyển tiếp `SIGTERM`. Vẫn phải cài handler, vì lý do nêu trong [`09-architecture/04-graceful-shutdown.md`](04-graceful-shutdown.md).
- **Giới hạn descriptor.** Container có `ulimit -n` riêng. Đặt nó ở chỗ bạn khởi chạy container (`docker run --ulimit nofile=65536:65536`) và log giá trị lúc khởi động ([`02-linux/20-limits-and-proc.md`](../02-linux/20-limits-and-proc.md)).
- **Port và user.** Image chạy bằng user không phải root. Hãy listen ở 8080 và 8443 rồi map 80 và 443 vào, thay vì chạy bằng root.
- **Không có shell.** Image distroless không có `sh` hay `curl`, nên health check phải là một HTTP probe từ bên ngoài.

Gotcha: giới hạn CPU trên container không làm thay đổi số core của máy. Hãy kiểm tra số worker mà runtime thực sự chọn ([`02-linux/13-containers.md`](../02-linux/13-containers.md), [`04-runtime/03-runtime-config.md`](../04-runtime/03-runtime-config.md)) và đặt `worker_threads` khớp với giới hạn nếu chúng lệch nhau, không thì các thread bị throttle và p99 latency tăng vọt.

### Chạy dưới systemd
Trên một host thường, systemd là bên giám sát ([`02-linux/21-systemd-and-services.md`](../02-linux/21-systemd-and-services.md)).

```ini
[Service]
ExecStart=/usr/local/bin/proxy
ExecReload=/bin/kill -HUP $MAINPID
Restart=on-failure
DynamicUser=yes
AmbientCapabilities=CAP_NET_BIND_SERVICE
LimitNOFILE=65536
TimeoutStopSec=40
```

`CAP_NET_BIND_SERVICE` cho một user không đặc quyền bind port 80 và 443. `ExecReload` ánh xạ `systemctl reload` sang cơ chế reload bằng SIGHUP của [`09-architecture/03-config.md`](03-config.md). `TimeoutStopSec` phải dài hơn deadline drain của bạn, không thì systemd gửi `SIGKILL` giữa lúc đang drain.

Gotcha: `DynamicUser=yes` không đọc được private key thuộc root với mode `0600`. Hãy truyền nó bằng `LoadCredential=` rồi đọc từ `$CREDENTIALS_DIRECTORY`, thay vì nới quyền của file.

### Biết cái gì đang chạy
In version và git commit lúc khởi động, và export chúng thành một metric có giá trị cố định bằng 1 ([`08-observability/02-metrics.md`](../08-observability/02-metrics.md)). Trong lúc rollout ([`09-architecture/06-canary-deploy.md`](06-canary-deploy.md)), đó là cách bạn biết instance nào đang chạy bản mới. Giữ image hoặc binary trước đó cho tới khi bản mới đã phục vụ traffic thật, để rollback chỉ cần một lệnh.

## Practice
Làm theo thứ tự này.

1. Thêm release profile ở trên vào workspace rồi load-test [`proxy`](../../proxy) (hoặc [`labs/05-reverse-proxy`](../../labs/05-reverse-proxy)) trước và sau. **Done when** bạn đã ghi lại thời gian build, kích thước binary, throughput và p99 của cả hai.
2. Gây một panic bên trong một request handler với `panic = "unwind"`, rồi với `panic = "abort"`, trong khi một client thứ hai đang download chậm. **Done when** bạn đã thấy client thứ hai sống sót ở trường hợp đầu và bị cắt ở trường hợp sau.
3. Build container image và so kích thước của nó với build stage. **Done when** image khởi động được, phục vụ được một request, và `docker stop` xong trước khi hết grace period với các request đang dở đã hoàn tất.
4. Chạy container với `--ulimit nofile=256:256` và giới hạn 1 CPU. **Done when** bạn chỉ ra được từ log hoặc `/proc` giới hạn descriptor và số worker mà process thực sự có.
5. Viết unit file cho proxy trên một máy hoặc VM Linux. **Done when** nó bind port 443 không cần root, `systemctl reload` áp dụng được thay đổi config, và `systemctl stop` lúc đang có tải không làm fail request nào đang dở.
6. Thêm version và commit vào log khởi động và thành một metric. **Done when** chỉ nhìn `/metrics` là bạn phân biệt được hai bản build đang chạy.

---

<!-- nav -->
← Trước: [`09-architecture/06-canary-deploy.md`](06-canary-deploy.md) · [Mục lục](00-README.md)
