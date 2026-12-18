# examples/concurrency — nine concurrent shapes in pure Scheme

Each folder is a self-contained, runnable **Scheme** program — there is no host
Python in any of them. The concurrency vocabulary is the language's own:

- `(srfi 158)` generators and `(srfi 190)` `yield` coroutines (prelude),
- `(srfi 226)` delimited prompts and one-shot composable continuations,
- `(srfi 18)` cooperative threads: `make-thread`, `thread-yield!`,
  `thread-join!`, `make-mutex`, `make-condition-variable`.

Run any example from the repository root:

```sh
shs run examples/concurrency/01-generator-pipelines/log_pipeline.scm
shs run examples/concurrency/03-channels/channels.scm
```

(`python -m shslisp run FILE` is the same door.)

| # | Folder | Shape | Mechanism |
|---|--------|-------|-----------|
| 01 | `01-generator-pipelines` | lazy producer→filter→map→consume | SRFI 158 generators (prelude) |
| 02 | `02-fibers` | cooperative fibers + round-robin scheduler | generator protocol, pure Scheme |
| 03 | `03-channels` | competing consumers over a shared channel | channel = queue + mutex + cv (SRFI 18) |
| 04 | `04-structured-concurrency` | `with-parallel` nursery: join-all, first-error-wins | macro over SRFI 18 threads |
| 05 | `05-parallel-map` | chunked `par-map`: one fiber per chunk | SRFI 18 threads, results in input order |
| 06 | `06-worker-pool` | a pool of workers pulling Mandelbrot rows from one channel | SRFI 18 threads + a work channel |
| 07 | `07-actors` | actors: mailboxes, typed messages, request/reply | SRFI 18 threads + a mailbox per actor |
| 08 | `08-supervision` | supervision: let it crash, restart, give up | 07 + `guard` on `thread-join!` |
| 09 | `09-srfi-coroutines-and-fibers` | `yield` generators, delimited prompts, threads + mutex/cv | `(srfi 190)`, `(srfi 226)`, `(srfi 18)` |

## How to read the set

01→02 are the single-fiber foundations: *independent activities joined by lazy
flow* (01) and *a scheduler interleaving parked generators* (02). 03→06 build
the cooperative-thread layer on `(srfi 18)`: a channel (03), a nursery that
joins every task (04), a chunked map (05), and a worker pool (06). 07→08 are
the capstone: the actor pattern, whose private state and mailboxes fall out of
the same channel.

## The walls (stated once, honored everywhere)

1. **The fibers are cooperative.** `(srfi 18)` threads are baton-scheduled: one
   runs at a time, and it runs until it yields (`thread-yield!`) or parks on a
   mutex, a condition variable or `thread-join!`. Concurrency here is
   *interleaving*, never simultaneous execution — 06 shows a worker pool where
   a missing `thread-yield!` would let one worker take every task.
2. **No shared-memory parallelism in the language.** A CPU-bound speedup needs
   host processes (`multiprocessing`) — a host concern, not a language
   feature; the examples make no speedup claims.
3. **`call/cc` is escape-only** (`docs/r7rs.md`); suspending control flow uses
   `(srfi 226)`, `(srfi 190)` and `(srfi 18)` — see `09`.

Everything here is buildable without touching the interpreter: the examples
differ only in the macros and the small libraries their own Scheme files define.
