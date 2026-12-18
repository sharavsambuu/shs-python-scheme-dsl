# 05 · parallel map — a chunked map over cooperative workers

```sh
shs run examples/concurrency/05-parallel-map/parallel_map.scm
```

The data-parallel sibling of 04's nursery: `par-map` splits the input into
contiguous chunks, runs one fiber per chunk, and joins the results back in
input order.

```scheme
(par-map count-primes ranges 8)
```

The workload counts the primes in eight ranges of `[2, 3000)` with a
trial-division `prime?` written in Scheme. Each chunk yields every 64
candidates — that is what lets the fibers interleave: a cooperative fiber runs
until it yields or parks.

## What to notice

- **Same answer, same order.** The `par-map` column equals the sequential one,
  element for element — chunk order is preserved by the join.
- **Same work.** These fibers take turns on one scheduler: there is no wall-clock
  speedup, and the example claims none. True CPU parallelism needs host
  processes, which is a host concern, not a language feature.
- `par-map` is ~20 lines of Scheme: `chunks` + `make-thread` per chunk +
  `map thread-join!` — the same join discipline as 04.

The dynamic-work sibling — workers pulling tasks from a channel until it
closes — is `06-worker-pool`.
