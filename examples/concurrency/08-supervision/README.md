# 08 · supervision — let it crash, restart with fresh state, give up

```sh
shs run examples/concurrency/08-supervision/supervision.scm
```

Erlang's one big idea: an actor that hits an error does not patch itself up
mid-flight — it **crashes**, its supervisor notices, and the actor comes back
fresh: same behavior, **clean state**. This is 07's actor loop with one
addition: the supervisor joins the actor's fiber and catches what
`thread-join!` re-raises with `guard`, so the interpreter's own error object
*is* the crash signal — no new vocabulary. The supervisor's decision is
data-driven (`last words: ...`).

## The transcript's story

```
[supervisor] starting count (life 1)
[count] count -> 42
[count] count -> 142
[supervisor] crashed — restarting 1/3, state reset
... three restarts, each life starting from 0 ...
[supervisor] used all 3 restarts — giving up, actor declared dead
[supervisor] last words: counter: poisoned state detected
```

## What to notice

- The behavior contains **no error handling at all** — crashing is its whole
  strategy; recovery is the supervisor's job. Business logic and error policy
  never touch.
- "State reset" is visible: after every restart the count climbs from 0 again,
  because state was never meant to survive a crash.
- A restart gets a **fresh mailbox** too — the new life starts clean in every
  sense.
- If a behavior wants to handle a *specific* failure itself, `guard` composes:
  handle what you can, crash on the rest (04 shows `guard` catching nursery
  errors as data).
