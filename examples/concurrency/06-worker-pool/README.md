# 06 · worker pool — N workers pulling tasks from one channel

```sh
shs run examples/concurrency/06-worker-pool/worker_pool.scm
```

A pool of long-lived worker fibers pulls row tasks from a shared work channel
and pushes finished rows to a results channel; the main fiber puts the tasks,
drains the results and assembles the picture. That is the fan-out / fan-in
shape: the number of workers is independent of the number of tasks, and a
worker that finishes early simply takes the next task.

Everything is Scheme: the channel is a queue + mutex + condition variable from
`(srfi 18)`, the workers are cooperative threads from the same library, and the
Mandelbrot arithmetic (`mandelbrot-char`, `mandelbrot-row`) is Scheme float
arithmetic.

## What to notice

- Rows come back **out of order** — the results channel is a queue of finished
  work, not a table — so the driver writes each row into its slot of a vector
  and prints the picture in row order.
- **The yield is the pool.** A cooperative fiber runs until it yields or parks:
  without `thread-yield!` in the worker loop the first worker would take every
  row. With it, the four workers take turns (row 0 by worker-0, row 1 by
  worker-1, ...).
- `'done` per worker closes the pool; `thread-join!` proves the workers ended.
- Cooperative fibers interleave, they do not run simultaneously: the example
  shows the *shape* of a pool, not a speedup — see the top-level README for the
  walls.

The chunked-map sibling — one fiber per fixed chunk of the input — is
`05-parallel-map`.
