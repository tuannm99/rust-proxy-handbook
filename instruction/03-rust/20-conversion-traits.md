# Conversion Traits: From, AsRef, Borrow, Deref

Rust has no implicit conversions between types, so a small family of traits carries every conversion you write or read. Knowing which one a function signature asks for tells you what it will accept and what it costs.

## What to learn

### `From`/`Into` and `TryFrom`/`TryInto`: owned conversions
`impl From<A> for B` says "a `B` can always be built from an `A`", and gives you `Into<B> for A` for free. Implement `From`, call `.into()`. Use `TryFrom` when the conversion can fail, and return an error type that says why.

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
This is how untrusted input becomes a validated type once, at the edge: after `Port::try_from`, the rest of the code cannot hold a port of 0 or 70000. It is the newtype idea from [`03-rust/13-api-design-and-modules.md`](13-api-design-and-modules.md) with the constructor spelled as a standard trait.

`?` uses `From` too: `?` on a `Result<T, E1>` inside a function returning `Result<_, E2>` calls `E2::from(e1)`. That is the mechanism behind `#[from]` in `thiserror` ([`03-rust/08-error-handling.md`](08-error-handling.md)).

Gotcha: the `as` operator between integer types never fails; it silently truncates or wraps. `70_000usize as u16` is `4464`. A length that came from a header or a frame should go through `u16::try_from(len)?`, and the failure should become an error response, not a wrong number ([`07-security/05-request-smuggling.md`](../07-security/05-request-smuggling.md) is full of bugs that start with an unchecked length).

Gotcha: `.into()` needs to know its target. `let n: u64 = small.into();` works; a bare `x.into()` passed to a generic function often does not. Write the type, or use `T::from(x)`.

### `FromStr` and `parse`
`"8080".parse::<u16>()` is `u16::from_str("8080")`. Implement `FromStr` for your own types that come out of text (a config value, a method name, a CIDR) so `parse` works on them, and keep the error type descriptive. It is `TryFrom<&str>` with a conventional name and a convenient call syntax.

### `AsRef` and `Borrow`: accepting many types without copying
`AsRef<T>` means "I can give you a `&T` cheaply". Taking `impl AsRef<[u8]>` accepts `&[u8]`, `Vec<u8>`, `&str`, `String`, and `bytes::Bytes` with one function and no copy:

```rust
fn count_crlf(data: impl AsRef<[u8]>) -> usize {
    data.as_ref().windows(2).filter(|w| *w == b"\r\n").count()
}
```
`Borrow<T>` looks similar but carries a stronger promise: the borrowed and the owned form must behave identically for `Eq`, `Ord`, and `Hash`. That promise is what lets `HashMap<String, V>::get` accept a `&str`: it hashes the `&str`, and the hash is guaranteed to match the one of the stored `String`.

Gotcha: do not use `AsRef` to look up a map entry, and do not implement `Borrow` just to get a convenient `get`. A type that compares case-insensitively but is stored in a `HashMap` cannot be looked up through `Borrow<str>`, because `"Host"` and `"host"` are equal for the wrapper but hash differently for `str`. Header-name maps need a key type whose own `Hash` and `Eq` ignore case, and a lookup that builds or lowercases that key.

### `Deref` and `DerefMut`: smart pointers, not inheritance
`Deref` is what makes `Box<T>`, `Arc<T>`, `String` (to `str`), `Vec<T>` (to `[T]`), and `MutexGuard<T>` behave like the thing they wrap. Two compiler features sit on top of it:

- *Deref coercion*: `&String` converts to `&str`, `&Vec<u8>` to `&[u8]`, `&Arc<T>` to `&T` automatically where a reference is expected. This is why `fn f(s: &str)` accepts `&owned_string`.
- *Auto-deref in method calls*: `arc.method()` finds the method on `T` without writing `(*arc).method()`.

Gotcha: do not implement `Deref` on your own newtype to "inherit" the inner type's methods. It exposes the entire inner API, including methods that break your invariants (`Headers(Vec<(String, String)>)` with `Deref<Target = Vec<_>>` and `DerefMut` lets callers call `clear()` and `push()`), and it defeats the reason for having a newtype. Write the few methods you want, or implement `AsRef` for read access.

### Choosing the right trait
| You want | Use |
|---|---|
| a new owned value, cannot fail | `From` / `Into` |
| a new owned value, can fail | `TryFrom` / `TryInto`, or `FromStr` for text |
| to read a value as another type, cheaply | `AsRef` |
| a borrowed form that hashes and compares the same | `Borrow` |
| a value that is cloned only if you mutate it | `Cow` ([`03-rust/10-smart-pointers-and-interior-mutability.md`](10-smart-pointers-and-interior-mutability.md)) |
| to print a value | implement `Display`; `ToString` comes for free, so do not implement it directly |
| a pointer-like wrapper | `Deref` |

## Practice
Build these in order.

1. Print `u16::try_from(70_000usize)` and `70_000usize as u16`. **Done when** you can state both results and explain why the second one is dangerous for a length read from the network.
2. Write a `Port(u16)` newtype with `TryFrom<u32>` and `FromStr` that rejects 0 and anything above 65535. **Done when** a unit test shows `"0"` and `"70000"` are errors and `"8080"` is accepted, and the error type says which rule failed. Use it for the listen port in the config of [`labs/13-hot-reload`](../../labs/13-hot-reload).
3. Write one function that takes `impl AsRef<[u8]>` and call it with a `&str`, a `String`, a `Vec<u8>`, and a `bytes::Bytes`. **Done when** all four calls compile against a single function without a `.to_vec()` anywhere.
4. Build a `HashMap<String, Upstream>` and look entries up with `&str` without allocating. Then wrap the key in a `CaseInsensitive(String)` type and try to make `get("host")` work through `Borrow<str>`. **Done when** you can say which of `Eq` and `Hash` disagrees, and what key design fixes it.
5. Implement `Headers(Vec<(String, String)>)` with `Deref` and `DerefMut` to `Vec<(String, String)>` and observe that callers can call `clear()`. Replace both with the three methods you actually want. **Done when** code outside the module can no longer remove entries.
6. In [`labs/01-http-parser`](../../labs/01-http-parser), find every `as` cast between integer types and mark each as safe or lossy. **Done when** each lossy cast is replaced by `try_from` with an error return, and a test feeds a `Content-Length` of `18446744073709551615` and gets a clean error.

---

<!-- nav -->
← Previous: [`03-rust/19-send-and-sync.md`](19-send-and-sync.md) · [Index](00-README.md) · Next: [`03-rust/21-recall-and-review.md`](21-recall-and-review.md) →
