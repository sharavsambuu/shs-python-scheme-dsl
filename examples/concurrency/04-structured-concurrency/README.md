# 04 · structured concurrency — `with-parallel`, a nursery in pure Scheme

```sh
shs run examples/concurrency/04-structured-concurrency/structured.scm
```

A *nursery* (Trio's shape of structured concurrency): tasks are spawned against
a scope, and the scope cannot exit until every task has. Values come back in
task order; the first error propagates **after** the join-all, so no task is
ever abandoned. The structure is a Scheme macro:

```scheme
(with-parallel
  (io-service "auth" 3)
  (io-service "billing" 5)
  ...)
```

`nursery-run` owns the threads and the join-all (`make-thread`,
`thread-start!`, `thread-join!` from `(srfi 18)`); the macro owns the
discipline — the block shape is visible in the source and checked by the
expander.

## What to notice

- **Tasks interleave at their yield points.** An `io-service` spends its time
  *waiting* — here, taking turns on the scheduler (`thread-yield!`). While one
  task waits, the next one runs.
- The failure case runs twice: the raw `LispError` surfacing from
  `thread-join!`, and the same failure caught *in Scheme* by `guard`, as data:
  `(nursery-caught billing: card declined)`.
- Every sibling still runs before the error surfaces: `thread-join!` re-raises
  what a task raised, and the nursery joins the rest first.
- The fibers are cooperative (one at a time): this is structured *cancellation
  and joining*, not a speedup — see the top-level README for the walls.
