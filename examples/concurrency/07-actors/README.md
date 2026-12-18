# 07 · actors — private state, mailboxes, request/reply

```sh
shs run examples/concurrency/07-actors/actors.scm
```

The actor pattern, in pure Scheme:

- an **actor** is a mailbox (a channel: queue + mutex + condition variable from
  `(srfi 18)`) plus a behavior loop on its own cooperative fiber;
- messages are the only traffic in or out — plain Scheme lists like `(add 5)`,
  dispatched on their head (`case`, or `match` from SRFI 241 if you want
  exhaustive dispatch);
- **state is private and lives in the loop's argument** — nothing else can
  reach it, which is why the transcript needs zero locks around the work.

The demo runs three actors: a counter (messages mutate only its own state), a
request/reply exchange with the main fiber (`(get 'main)` sends the answer back
to an address, like Erlang's `!` with self()), and a five-round ping-pong
conversation between two actors, printed as an interleaved transcript.

## What to notice

- The actor loop is six lines of Scheme — the whole runtime is the registry
  (`name -> mailbox`), `send!` / `recv!` and `spawn!`.
- Sending is **fire-and-forget**: `(send! 'counter ...)` returns before the
  counter processes the message; the request/reply exchange shows how
  asynchrony becomes a conversation anyway.
- All actors stop via the one message every actor understands — `'stop` — and
  the joins prove the fibers end.
