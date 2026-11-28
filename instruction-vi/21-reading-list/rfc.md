# RFC
- RFC 9110 — HTTP Semantics (method, status code, header). Đọc song song
  với [`01-network/15-http.md`](../01-network/15-http.md).
- RFC 9112 — HTTP/1.1 message syntax and routing (định dạng thực tế trên
  dây). Đọc song song với [`05-http-stack/01-parser.md`](../05-http-stack/01-parser.md) và
  [`05-http-stack/05-keepalive.md`](../05-http-stack/05-keepalive.md).
- RFC 7540 / RFC 9113 — HTTP/2 (frame, stream, HPACK; 9113 thay thế
  7540). Đọc song song với [`01-network/17-http2.md`](../01-network/17-http2.md).
- RFC 9000 — QUIC transport, nền tảng bên dưới HTTP/3. Đọc song song với
  [`01-network/18-http3.md`](../01-network/18-http3.md).
- RFC 9114 — HTTP/3 semantics trên QUIC. Đọc song song với
  [`01-network/18-http3.md`](../01-network/18-http3.md).
- RFC 7541 — nén header HPACK, được tham chiếu bởi RFC 7540/9113.
- RFC 8446 — TLS 1.3 (handshake, 0-RTT, session resumption). Đọc song
  song với [`01-network/19-tls.md`](../01-network/19-tls.md).
- RFC 6455 — Giao thức WebSocket. Đọc song song với
  [`05-http-stack/10-websocket.md`](../05-http-stack/10-websocket.md).
- RFC 9111 — HTTP Caching (thay thế RFC 7234). Đọc song song
  với [`05-http-stack/08-cache.md`](../05-http-stack/08-cache.md).
- RFC 1035 — định dạng message DNS, vẫn là nền tảng cho
  [`01-network/14-dns.md`](../01-network/14-dns.md).
- RFC 5077 — TLS session ticket (session resumption không cần lưu state phía
  server), được tham chiếu từ [`01-network/19-tls.md`](../01-network/19-tls.md).

Lưu ý: protocol PROXY dùng trong [`01-network/20-proxy-protocol.md`](../01-network/20-proxy-protocol.md)
**không phải** một RFC — đó là một spec de facto do HAProxy công bố và
duy trì (xem `proxy-protocol.txt` của họ).
