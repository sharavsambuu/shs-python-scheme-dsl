# 03 · channels — competing consumers on a shared channel

```sh
shs run examples/concurrency/03-channels/channels.scm
```

Two worker fibers pull orders from one shared work channel, process them, and
push results to a results channel that the main fiber drains. Everything is
Scheme: a **channel** is a queue, a mutex and a condition variable from
`(srfi 18)`; a **worker** is a cooperative thread from the same library.

## What to notice

- The transcript interleaves: worker-a and worker-b take turns at the channel.
- `ch-get!` on an empty channel **parks** the fiber on the condition variable,
  and the scheduler hands the baton to the next runnable fiber — waiting is a
  scheduling decision, not a busy loop.
- No lock protects the *work*: each worker's state is its own local bindings;
  the channel is the only thing the two fibers share. Cooperative fibers run one
  at a time, so even the log needs no lock.
- Poison pills (`'done`) shut the workers down; `thread-join!` proves no fiber
  is left behind.
- The fibers are **cooperative**: they interleave, they never run at the same
  instant — see the top-level `examples/concurrency/README.md` for the walls.
