# Send, Sync, and Auto Traits

The compiler error you will meet most often once you write real async code is "future cannot be sent between threads safely". This file explains what `Send` and `Sync` promise, why `tokio::spawn` demands them, and how to read and fix the error.

## What to learn

### What `Send` and `Sync` promise
Both are *marker traits*: they have no methods, they only record a fact about a type that the compiler checks.

- `T: Send` means ownership of a `T` can be moved to another thread.
- `T: Sync` means a `&T` can be shared with another thread. Precisely, `T: Sync` exactly when `&T: Send`.

They are *auto traits*: the compiler implements them for a struct or enum automatically when every field has them, and you never write `impl Send for MyType` in ordinary code. A single field without the trait removes it from the whole type.

| Type | `Send` | `Sync` | Why |
|---|---|---|---|
| `i32`, `String`, `Vec<T>` | yes (if `T` is) | yes (if `T` is) | plain owned data |
| `Rc<T>` | no | no | the reference count is not atomic |
| `Arc<T>` | if `T: Send + Sync` | if `T: Send + Sync` | atomic count, but `T` is shared by every holder |
| `Cell<T>`, `RefCell<T>` | if `T: Send` | no | unsynchronized interior mutability |
| `Mutex<T>` | if `T: Send` | if `T: Send` | the lock serializes access, so `T` need not be `Sync` |
| `std::sync::MutexGuard<'_, T>` | no | if `T: Sync` | the OS may require the unlock on the locking thread |
| `*const T`, `*mut T` | no | no | the compiler assumes nothing about raw pointers |

The `Mutex` row is the one that surprises people: `Arc<Mutex<RefCell<u32>>>` is fine across threads, because the mutex is what makes access exclusive. Compare [`03-rust/04-sync.md`](04-sync.md) and [`03-rust/10-smart-pointers-and-interior-mutability.md`](10-smart-pointers-and-interior-mutability.md).

You can ask the compiler about a type with a function that does nothing:

```rust
fn assert_send<T: Send>() {}
fn assert_sync<T: Sync>() {}

assert_send::<Arc<Mutex<Vec<u8>>>>(); // compiles
assert_send::<Rc<u8>>();              // error: `Rc<u8>` cannot be sent between threads safely
```

### Why `tokio::spawn` requires `Send + 'static`
The signature is `spawn<F: Future + Send + 'static>(f: F)`. The reason is the work-stealing scheduler from [`04-runtime/01-tokio.md`](../04-runtime/01-tokio.md): after any `.await`, the task may be resumed by a different worker thread. The future is a state machine ([`03-rust/05-async.md`](05-async.md)), and every local variable that is alive across an `.await` is a field of that state machine. So the rule is: **everything held across an `.await` must be `Send`.** A value that never lives across an `.await` does not matter, which is why the fix to most of these errors is a smaller scope.

`'static` is a separate requirement: the task can outlive the function that spawned it, so it cannot borrow from that function's stack.

`tokio::task::spawn_local` and a `current_thread` runtime with a `LocalSet` ([`04-runtime/03-runtime-config.md`](../04-runtime/03-runtime-config.md)) remove the `Send` requirement, because the task never leaves its thread. You give up multi-core scheduling for those tasks.

### The classic error: a guard held across `.await`
```rust
tokio::spawn(async move {
    let mut stats = shared.lock().unwrap();   // std::sync::MutexGuard
    stats.requests += 1;
    upstream.write_all(&buf).await?;          // guard still alive here
    Ok::<_, std::io::Error>(())
});
// error: future cannot be sent between threads safely
//   within `impl Future`, the trait `Send` is not implemented for `MutexGuard<'_, Stats>`
//   note: future is not `Send` as this value is used across an await
```
Read the note, not the headline: it names the type and the `.await` that it crosses. Three ways out, in order of preference:

1. **Shrink the scope** so the guard is gone before the `.await`: put the locking code in its own `{ ... }` block, copy out what you need, and await after the block. Do not rely on `drop(guard)` alone: the compiler's analysis has historically been based on scopes, not on moves, so an explicit block is the reliable form.
2. **Use `tokio::sync::Mutex`** when you really must hold the lock across an `.await`. Its guard is `Send`. It costs more than the std mutex, and holding any lock across a slow `.await` blocks every other task that wants it, so treat it as a design smell and not a free fix.
3. **Restructure** so the shared state is owned by one task and others talk to it over a channel ([`03-rust/11-concurrency-patterns.md`](11-concurrency-patterns.md)).

Gotcha: the std `MutexGuard` is `!Send` even though the data inside may be `Send`. The error is about the guard, not about your data.

### `Sync` and shared references
`Arc<T>` is `Send` only if `T: Send + Sync`, because every thread holding a clone gets `&T`. That is why `Arc<RefCell<T>>` is rejected (a `RefCell` is not `Sync`) and `Arc<Mutex<T>>` is accepted. When you see "`RefCell<_>` cannot be shared between threads safely", the answer is almost always to swap the interior-mutability type, not to fight the compiler.

### `unsafe impl Send`: promising what the compiler cannot check
A struct that holds a raw pointer, for example a handle returned by a C library ([`03-rust/14-ffi-and-abi.md`](14-ffi-and-abi.md)), is `!Send` and `!Sync` automatically. If the library's documentation says the handle may move between threads, you tell the compiler so:

```rust
struct Handle(*mut ffi::Ctx);
// SAFETY: the library documents that a Ctx may be used from one thread at a time,
// and Handle has no other references; moving it between threads is fine.
unsafe impl Send for Handle {}
```
This is the unsafe contract from [`03-rust/03-unsafe.md`](03-unsafe.md): a wrong `unsafe impl` is a data race the compiler can no longer see. Write the `SAFETY` comment first, and implement `Send` but not `Sync` unless you can also justify shared access. Wrapping the handle in a `Mutex` is usually better than a bare `unsafe impl Sync`.

### Trait objects, closures, and async traits
A trait object does not carry auto traits unless you name them: `Box<dyn Handler>` is not `Send`, `Box<dyn Handler + Send + Sync>` is. Two common ways to avoid repeating this:

- Make them supertraits: `trait Handler: Send + Sync { ... }`, so every `dyn Handler` has them.
- Name them where the object is stored: `Arc<dyn Fn(Request) -> Response + Send + Sync>`.

Closures are `Send` when everything they capture is, which is why a closure that captures an `Rc` cannot be passed to `std::thread::spawn` ([`03-rust/09-iterators-and-closures.md`](09-iterators-and-closures.md)).

Native `async fn` in a trait ([`03-rust/18-async-traits.md`](18-async-traits.md)) does not promise that the returned future is `Send`. When a generic function calls such a method and then passes the future to `tokio::spawn`, you get the same "cannot be sent" error with a different cause. The fix is to require it explicitly, for example by declaring the method as `fn handle(&self, req: Request) -> impl Future<Output = Response> + Send`, or by using the `trait_variant` crate.

## Practice
Build these in order.

1. Write `assert_send` and `assert_sync` as above and test `i32`, `Rc<i32>`, `Arc<Mutex<i32>>`, `Arc<RefCell<i32>>`, `std::sync::MutexGuard<i32>`, and `*mut u8`. Write your prediction for all of them first. **Done when** your table matches the compiler's answer on every row, and you can explain each row you got wrong.
2. In a scratch crate with `tokio`, spawn a task that holds a `std::sync::MutexGuard` across an `.await` and read the whole error. **Done when** you can point to the `.await` and the type the note names, and then fix it by shrinking the scope.
3. Fix the same program a second way with `tokio::sync::Mutex`. **Done when** it compiles and you can state in one sentence when each of the two mutexes is the right choice.
4. Share a counter between tasks using `Arc<RefCell<u64>>` and read the error. Replace it with `Arc<Mutex<u64>>`, then separately run the original on a `LocalSet` with `spawn_local`. **Done when** all three versions compile or fail for reasons you can explain, and you can say what scheduling freedom the `LocalSet` version gives up.
5. In [`labs/00-tcp-server`](../../labs/00-tcp-server), list every type that crosses a `tokio::spawn` boundary and mark whether it is `Send` and `Sync` by auto-derivation. **Done when** the list is written down and checked with `assert_send` for at least three of the types.
6. Write a struct holding a `*mut u8` buffer and give it an `unsafe impl Send`. **Done when** the `SAFETY` comment states the exact invariant that makes the impl true, and you cannot build a counter-example in safe code that makes it unsound.
7. Define `trait Handler { async fn handle(&self, req: Request) -> Response; }`, then write `fn run<H: Handler + Send + Sync + 'static>(h: Arc<H>)` that spawns `h.handle(...)`. **Done when** you have seen the "future cannot be sent" error and fixed it with an explicit `+ Send` bound on the method.

---

<!-- nav -->
← Previous: [`03-rust/18-async-traits.md`](18-async-traits.md) · [Index](00-README.md) · Next: [`03-rust/20-conversion-traits.md`](20-conversion-traits.md) →
