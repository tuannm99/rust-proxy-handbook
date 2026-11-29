# Recall and Review: Making the Rust Material Stick

Rust is the directory where "I read it and it made sense" fails hardest:
the compiler will not let you fake it. This file is the retrieval kit for
`03-rust/`, the same shape as [`01-network/22-recall-and-review.md`](../01-network/22-recall-and-review.md) and
[`02-linux/22-recall-and-review.md`](../02-linux/22-recall-and-review.md): a skeleton to hold in your head,
questions per file, things to draw from memory, and predict-then-compile
experiments. It teaches nothing new; it makes you use what the other files
taught. The method (cover, answer aloud or in writing, then check; spaced
reviews at 1/3/7/21 days) is in
[`00-introduction/03-study-loop.md`](../00-introduction/03-study-loop.md).

## What to learn

### The one question that organizes everything
*Who owns this value, who may look at it or change it right now, and for how
long does that stay true?* Ownership answers "who", borrowing answers "who
may look or change", lifetimes answer "for how long", `Send`/`Sync` answer
"from which threads", `Pin` answers "may it move". When an error message
confuses you, ask which of those five it is really about.

### The skeleton: twelve facts to hold in your head
1. A value has **one owner**; assignment of a non-`Copy` value **moves** it.
   [`01-ownership.md`](01-ownership.md)
2. Borrowing is a **separate** rule: many `&T` **or** one `&mut T`, never both
   alive together. It exists to rule out use-after-free, iterator
   invalidation and data races. [`01-ownership.md`](01-ownership.md)
3. A **lifetime** is a proof that a reference does not outlive its data; most
   are inferred (**elision**). [`02-lifetimes.md`](02-lifetimes.md)
4. `unsafe` does not turn checks off; it lets you assert invariants the
   compiler cannot verify, and **you** own them. [`03-unsafe.md`](03-unsafe.md)
5. `Arc` shares ownership across threads; `Mutex`/`RwLock`/atomics make
   mutation safe; **`Send`** = may move to another thread, **`Sync`** = `&T`
   may be shared across threads. [`04-sync.md`](04-sync.md), [`19-send-and-sync.md`](19-send-and-sync.md)
6. An `async fn` is a **state machine** that does nothing until polled;
   `.await` is a suspension point; **dropping a future cancels it**.
   [`05-async.md`](05-async.md)
7. **`Pin`** exists because a future holding a reference into itself breaks
   if it is moved. [`06-pin.md`](06-pin.md)
8. Generics are **static dispatch** (monomorphized, fast, bigger binary);
   `dyn Trait` is **dynamic dispatch** (vtable, one copy, object-safety rules).
   [`07-traits-and-generics.md`](07-traits-and-generics.md)
9. Libraries return **typed errors** (`thiserror`); applications glue with
   `anyhow`; `?` converts via `From`. [`08-error-handling.md`](08-error-handling.md)
10. A closure is `Fn`, `FnMut` or `FnOnce` by **what it does with what it
    captures**; `move` is about **where the captured value lives**, and it
    is required whenever the closure must outlive its scope (`spawn`).
    [`09-iterators-and-closures.md`](09-iterators-and-closures.md), [`04-runtime/01-tokio.md`](../04-runtime/01-tokio.md)
11. Share by **message passing** when you can, by a lock when you must; never
    hold a std `Mutex` guard across `.await`. [`11-concurrency-patterns.md`](11-concurrency-patterns.md)
12. A public API is a **contract**: visibility, newtypes, builders and sealed
    traits are how you keep promises you can still change later.
    [`13-api-design-and-modules.md`](13-api-design-and-modules.md)

### Question bank, by file
Answer each without notes, then check the file. Starred (*) questions are the
ones people most often get wrong.

**01 ownership** ([`01-ownership.md`](01-ownership.md))
- What is the difference between an ownership error and a borrowing error? Give one example of each. *
- Why does `let first = &v[0]; v.push(4); use(first);` not compile? What would happen in memory if it did? *
- When is `Copy` right and when is an accidental `.clone()` a performance bug?
- In what order are locals dropped, and in what order are struct fields dropped?

**02 lifetimes** ([`02-lifetimes.md`](02-lifetimes.md))
- What does a lifetime annotation change at runtime? *
- Why does a struct that holds a `&[u8]` into a read buffer need a lifetime parameter?
- What does `'static` mean on a bound, as opposed to on a reference? *

**03 unsafe** ([`03-unsafe.md`](03-unsafe.md))
- Name the five things `unsafe` allows. What does it *not* disable?
- What invariant must you document on an `unsafe fn`, and where does it go?

**04 sync** ([`04-sync.md`](04-sync.md))
- `Arc<Mutex<T>>` vs `Arc<RwLock<T>>` vs an atomic: pick one for a request counter, a config snapshot read on every request, and a connection pool. Defend each.
- What do `Send` and `Sync` each promise? Why is `Rc` neither? *
- What does `Ordering::Relaxed` give you, and what does it not?

**05 async** ([`05-async.md`](05-async.md))
- What does `async fn f()` return, and when does its body start running? *
- What happens to the rest of a function when a future is dropped at an `.await`? Give a bug this causes. *
- Why can't you hold a `std::sync::MutexGuard` across `.await` in a spawned task?

**06 pin** ([`06-pin.md`](06-pin.md))
- Explain `Pin` to a friend without the word "self-referential" on the first try. Then with it. *
- Which types are `Unpin`, and why does that make `Pin` a no-op for them?

**07 traits and generics** ([`07-traits-and-generics.md`](07-traits-and-generics.md))
- When would you choose `dyn Trait` over a generic parameter, in a proxy?
- What makes a trait not object-safe? *

**08 error handling** ([`08-error-handling.md`](08-error-handling.md))
- What does `?` do besides early return? *
- Which of `thiserror` and `anyhow` belongs in a library's public API, and why?

**09 iterators and closures** ([`09-iterators-and-closures.md`](09-iterators-and-closures.md))
- Given `|x| x + n`, `|x| { n += x; }` and `|x| drop(s)` (where `s` is captured), name the `Fn*` trait of each. *
- When is `move` required, and does it change which `Fn*` trait you get? *
- Why is an iterator chain lazy, and what finally runs it?

**10 smart pointers** ([`10-smart-pointers-and-interior-mutability.md`](10-smart-pointers-and-interior-mutability.md))
- `Box` vs `Rc` vs `Arc`: what does each add over a plain value?
- Where does `RefCell` move the borrow check, and what happens when you break it?

**11-18** (concurrency, macros, API design, FFI, layout, testing, workspace, async traits)
- Which channel type returns a reply to one caller? Which broadcasts the latest config? (`11`)
- What makes a derive macro run your code at compile time, and what does hygiene protect? (`12`)
- What does a `pub(crate)` item promise that `pub` does not? (`13`)
- Why can a Rust `dyn Trait` not cross a `dylib` boundary safely? (`14`)
- What is padding, and what does `repr(C)` change? (`15`)
- Why does `async fn` in a trait not work as `dyn Trait` for free? (`18`)

**19-20** (auto traits, conversions)
- Why does `tokio::spawn` require `Send`, and which values does the rule apply to? *
- `Arc<RefCell<T>>` is rejected but `Arc<Mutex<RefCell<T>>>` is accepted. Why? *
- What does the compiler promise you when you write `unsafe impl Send`, and what are you promising it? (`19`)
- What is the difference between `AsRef` and `Borrow`, and which one makes `HashMap<String, V>::get(&str)` work? * (`20`)
- Why is `x as u16` dangerous on a length from the network, and what replaces it? (`20`)

### Draw it from memory
Reproduce these on paper, no notes, then compare:
- A `Vec<u8>` on the stack and heap (`ptr, len, cap`) with one `&[u8]` slice into it, then what `push` does to both.
- The `Arc<Mutex<T>>` picture: handles, control block with strong count, the lock, the data.
- A future's state machine for an `async fn` with two `.await`s: which variables live across which suspension points.

### Predict, then compile
For each snippet, write your prediction first (compiles or not; which error; or
what it prints). Then run it and read the full message.
- Take the `first`/`push` example and move the `println!` above the `push`.
- Spawn a task with `tokio::spawn(async { println!("{n}") })` where `n` is a local, with and without `move`.
- Hold a `std::sync::MutexGuard` across an `.await` inside `tokio::spawn`.
- Put an `Rc` into `thread::spawn`.
- Write `70_000usize as u16` and `u16::try_from(70_000usize)` and print both.

### Gotcha: the compiler is a tutor, but only if you read it
Most beginners skim the error and try the first suggested fix. Read the whole
message (the labels under the code point at the *two* conflicting uses), say in
words what rule it enforces, and only then change code. If a fix is
`.clone()`, ask what it costs and whether the design is what is wrong.

## Practice
1. Do the question bank for `01`-`05` cold, in writing. **Done when** you have a list of every question you missed, with the file section that answers it.
2. Re-answer your missed questions after 1, 3, 7 and 21 days (see [`00-introduction/03-study-loop.md`](../00-introduction/03-study-loop.md)). **Done when** every question has been answered correctly on two consecutive reviews.
3. Run all four "Predict, then compile" snippets. **Done when** each prediction is written down *before* the run and you can say why any that were wrong were wrong.
4. Draw the three diagrams from memory. **Done when** a second pass against the files finds no structural mistake.
5. In [`labs/00-tcp-server`](../../labs/00-tcp-server), annotate every `move`, `&`, `&mut` and `.clone()` in your own code with one comment saying which of the twelve skeleton facts forced it. **Done when** you cannot find one you cannot justify.

---

<!-- nav -->
← Previous: [`03-rust/20-conversion-traits.md`](20-conversion-traits.md) · [Index](00-README.md)
