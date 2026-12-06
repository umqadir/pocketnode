# API Reference

Public symbols are exported from the top-level `pocketnode` package (`import pocketnode as pn`), except `PocketnodeError`, `TaskCancelled` and `RemoteTraceback`, which live in `pocketnode.errors`.

## Connection & global helpers

### `pn.connect(...) -> PocketExecutor`

```python
pn.connect(
    *addresses: str,
    mac_workers: int | None = None,
    phone: bool = True,
    udid: str | None = None,
    placement: str = "auto",
    strict: bool = False,
    version_policy: str | None = None,
    speculate: bool = True,
    notes: bool = True,
    wait: float | None = None,
    simulate_phone: bool | str = False,
    auto_add: bool = True,
) -> PocketExecutor
```

Starts a `PocketExecutor` pooling local Mac worker processes and connected iPhone workers, and sets it as the active executor returned by `pn.current()`.

| Parameter | Default | Description |
|---|---|---|
| `*addresses` | `()` | Extra worker endpoints as `"host:port"` (for example, the phone over Wi-Fi on port `7151`, or the simulator on `127.0.0.1:7151`). |
| `mac_workers` | `None` | Number of local Mac worker processes (`None` = `os.cpu_count()`, `0` = phone/remote only). |
| `phone` | `True` | Automatically discover and connect to an iPhone over USB (`usbmux`). |
| `udid` | `None` | Connect to a specific iPhone UDID when multiple devices are attached. |
| `placement` | `"auto"` | Default placement policy: `"auto"`, `"mac"`, `"phone"`, or a specific node name. |
| `strict` | `False` | If `True`, raise `PlacementError` instead of falling back when a task cannot run on its chosen node. |
| `version_policy` | `None` | Compiled package version matching between Mac and phone: `"minor"` (same `major.minor`), `"release"` (same `major.minor.patch`), `"exact"`, or `"any"`. `None` defaults to `"minor"`. |
| `speculate` | `True` | Once the queue drains, let idle Mac slots run a duplicate of a task stuck on a slow, paused, hot or vanished phone; the first result wins. |
| `notes` | `True` | Log one-time informational notes (e.g. missing packages, phone disconnects). |
| `wait` | `None` | Seconds to wait for a phone node to connect before returning. |
| `simulate_phone` | `False` | Start a local stand-in worker mimicking the phone (`True` or path to a Python interpreter). |
| `auto_add` | `True` | Automatically hot-install missing compiled packages (up to 1,500 MB) onto the phone in the background while the task that needed it runs on the Mac. Larger ones get a note suggesting `pn.packages.add`. |

### `pn.current() -> PocketExecutor`

Returns the executor created by the most recent `pn.connect()` call. If there is none yet, or that one has been shut down, it calls `pn.connect()` with defaults and returns the new one.

### `pn.enable(executor=None, **kwargs) -> PocketExecutor`

Makes pocketnode (on `executor`, default `pn.current()`) the `joblib` backend for the calling thread, with no `with` block, and returns the executor. Scikit-learn estimators and `joblib.Parallel` calls that omit `n_jobs` automatically use all cores across Mac and phone; calls that pass an explicit `n_jobs` keep it. Extra `**kwargs` (such as `n_jobs`) are passed to joblib's `parallel_config`.

### `pn.disable() -> None`

Undoes `pn.enable()` and restores joblib's default backend on the calling thread.

### `pn.parallel(executor=None, **kwargs)`

Context manager scoping the pocketnode joblib backend to a single `with` block:

```python
with pn.parallel():
    GridSearchCV(model, grid, n_jobs=-1).fit(X, y)
```

### `pn.placement(where: str)`

Context manager overriding default placement (`"auto"`, `"mac"`, `"phone"`, or a node name) for all `submit` / `map` calls within the block.

### `pn.runs_on(where: str)`

Decorator pinning a specific function to `"mac"`, `"phone"`, or a node name:

```python
@pn.runs_on("mac")
def read_local_csv(path):
    ...
```

### `pn.packages`

Interactive/programmatic package helper for the phone:

* `pn.packages(check=True)` — print compiled packages in this environment vs. on the phone.
* `pn.packages.add(*names, yes=False, when_idle=False, sdk=None, bundle=False, executor=None)` — hot-install compiled packages onto the running phone app. With `bundle=True`, or when no phone is reachable, it rebuilds the app with them instead (asking first unless `yes=True`).
* `pn.packages.remove(*names, yes=False, sdk=None, bundle=False, executor=None)` — remove packages added at runtime from the phone; `bundle=True` rebuilds the app without them (needed for packages that are part of the app build).
* `pn.packages.always_mac(*names)` — mark packages to never auto-add to the phone.
* `pn.packages.select(sdk=None, bundle=False, executor=None)` — open the terminal package checklist.

---

## `PocketExecutor`

Subclasses `concurrent.futures.Executor`, so `with pn.connect() as ex:` works and leaving the block calls `ex.shutdown()`. Helpers that use `pn.current()` (`pn.parallel()`, `pn.enable()`, the `.pn` pandas accessor, the Jupyter magics) connect again with default arguments after that, so in a notebook or a long session it is simpler to keep one executor open: `ex = pn.connect()`.

### Task submission

* **`ex.submit(fn, /, *args, **kwargs) -> PocketFuture`**
  Schedules `fn(*args, **kwargs)` on the pool. Supports lambdas, closures, and notebook-defined functions.
* **`ex.map(fn, *iterables, timeout=None, chunksize=1, placement=None, buffersize=None)`**
  Standard `Executor.map` with optional `chunksize` (batch multiple items per task to amortize overhead) and per-call `placement`. `buffersize` is accepted for compatibility and ignored: every item is submitted at once.
* **`ex.on(placement: str) -> PlacedExecutor`**
  Returns a scoped view forcing placement to `"phone"`, `"mac"`, or a node name. Supports `.submit(...)`, `.map(...)`, `.create(...)`, and `.stream(...)`. Forced placement raises `PlacementError` rather than falling back if the target cannot run the task.

### Shared models, stateful objects & streaming

* **`ex.pin(obj, on: str = "phone")`**
  Ships `obj` once and keeps a loaded copy in memory on the connected nodes matching `on` (any other node gets it the first time a task using it runs there), so tasks referencing `obj` reuse it without re-deserializing. The copy is a shared snapshot whose large arrays are read-only. Returns `obj`; raises `PlacementError` if no connected node matches `on`. PyTorch tensors and modules changed in place on the Mac are re-pinned automatically; other objects need `ex.pin(obj)` again after a change.
* **`ex.unpin(obj) -> None`**
  Releases a pinned object from worker memory.
* **`ex.create(factory, /, *args, recreate: bool = True, **kwargs) -> RemoteObject`**
  Instantiates `factory(*args, **kwargs)` on one node and returns a `RemoteObject` handle once it is built (raising what the constructor raised). With automatic placement the node is the first phone able to run it, else a Mac worker; `ex.on("phone").create(...)` insists on the phone. If the node goes away, calls in flight raise `NodeLost`; with `recreate=True` the next method call rebuilds the instance from the original arguments (its state starts over), with `recreate=False` later calls raise `NodeLost`.
* **`ex.stream(fn, /, *args, **kwargs) -> RemoteStream`**
  Runs a generator function on a worker and yields each produced item back to the Mac as it arrives.

### Inspection & lifecycle

* **`ex.wait_for(what: str = "phone", timeout: float | None = None) -> bool`**
  Blocks until a node matching `what` (kind or name) connects, or returns `False` on timeout.
* **`ex.describe() -> str`**
  Returns one line per connected node: its slots (effective/total), running tasks, thermal state and lifecycle state.
* **`ex.explain() -> str`**
  Explains why recent tasks were placed on each node.
* **`ex.stacks(what: str = "phone", timeout: float = 10.0) -> str`**
  Captures live thread stack traces from the specified worker (useful for debugging stuck tasks).
* **`ex.total_slots() -> int`**
  How many tasks can run at once: the connected nodes' slots plus the Mac workers that are still starting. The integrations use it to decide how many pieces to cut work into.

* **`ex.shutdown(wait=True, *, cancel_futures=False)`**
  Shuts down the executor, stops local worker processes, and frees pinned and created objects on the nodes.

---

## `PocketFuture` and `Placement`

`PocketFuture` subclasses `concurrent.futures.Future` and attaches a `Placement` dataclass at `fut.placement`:

| Attribute | Type | Description |
|---|---|---|
| `node` | `str` | Name of the node that produced the result. |
| `kind` | `str` | Node kind (`"mac"` or `"phone"`). |
| `reason` | `str` | Why this node was selected (or why fallback occurred). |
| `suggestion` | `str \| None` | Actionable hint if a phone capability or package was missing. |
| `attempts` | `list[str]` | The nodes that ran an attempt at the task, speculative ones marked. |
| `seconds` | `float` | Time from submission to completion. |
| `transfer_bytes` | `int` | Bytes sent to nodes for this task (payload, inputs they lacked, pinned objects), over all attempts. |

---

## `RemoteObject` and `RemoteStream`

### `RemoteObject`

Returned by `ex.create(...)` or `ex.on("phone").create(...)`:

* Calling any method (`obj.predict(x)`) executes that method on the node holding the object and returns a `PocketFuture`. Calls on a single object execute serially in submission order; calls on different objects run concurrently.
* Calling `.stream(...)` on a generator method (`obj.generate.stream(prompt)`) returns a `RemoteStream`.
* `obj.node -> str | None` / `obj.kind -> str | None` — current host node ID and kind.
* `obj.close() -> None` — drops the object from the remote worker (also supports `with` context management).

### `RemoteStream`

Iterable returned by `ex.stream(...)` or `obj.method.stream(...)`:

* Iterating (`for item in stream:`) yields items as they arrive.
* Calling `stream.close()`, or dropping the iterator (for example by breaking out of `for item in ex.stream(...)`), stops the remote generator.
* `stream.placement` — `Placement` metadata for the stream, filled in once it has finished.
* `stream.max_buffered` — peak items buffered on the Mac side.
* Supports `with` context management.

---

## Integrations

### pandas (`.pn` accessor)

Importing `pocketnode` automatically registers `.pn` on `pandas.DataFrame` and `pandas.Series` once pandas is imported:

* **`df.pn.groupby(by, *, executor=None, npartitions=None, **groupby_kwargs)`**
  Supports `.apply(func, *args, **kwargs)`, `.agg(func, ...)` / `.aggregate(...)`, and `.transform(func, ...)`. Groups are never split across partitions, and output index/sort order matches pandas.
* **`df.pn.apply(func, axis=0, args=(), *, executor=None, npartitions=None, **kwargs)`**
  Splits rows (`axis=1`/`"columns"`) or columns (`axis=0`) across the executor.
* **`df.pn.map_partitions(func, *args, executor=None, npartitions=None, **kwargs)`**
  Applies `func(chunk, *args, **kwargs)` to row chunks and concatenates the results.
* **`series.pn.map(func, na_action=None, *, executor=None, npartitions=None)`**
* **`series.pn.apply(func, args=(), *, executor=None, npartitions=None, **kwargs)`**
* **`series.pn.map_partitions(func, *args, executor=None, npartitions=None, **kwargs)`**

### Dask

Pass any `PocketExecutor` directly as Dask's `scheduler`:

```python
import dask
import pocketnode as pn

ex = pn.current()
result = dask.compute(graph, scheduler=ex)
```

### Jupyter / IPython magics

Load with `%load_ext pocketnode`:

* **`%%phone [--node NAME] [-v|--verbose]`** — runs the cell on the phone (or `--node`).
* **`%%pocket [--node NAME] [-v|--verbose]`** — runs the cell with automatic placement across Mac and phone.

Free variables read by the cell are shipped from the notebook namespace; variables assigned by the cell are written back, stdout is forwarded, and the last expression is displayed as normal.

---

## Exceptions

All custom runtime exceptions inherit from `PocketnodeError` (except `TaskCancelled`, which inherits from `BaseException`, and `RemoteTraceback`, which inherits from `Exception`):

| Exception | When it is raised |
|---|---|
| `PocketnodeError` | Base class for pocketnode runtime errors. |
| `Unavailable` | Raised inside a phone worker when a task attempts an operation unsupported on iOS (e.g. starting a process or accessing a Mac-local file). It is not raised to your code on the Mac: under automatic placement the task re-runs on the Mac, under forced or `strict=True` placement you get `PlacementError` with its reason. Attributes: `.kind`, `.detail`, `.module`. |
| `PlacementError` | Forced (`ex.on(...)`, `pn.placement`, `pn.runs_on`) or `strict=True` placement requested a node that cannot run the task. Also raised by `ex.pin` and `ex.stacks` when no connected node matches. |
| `NodeLost` | The node holding a `RemoteObject` or running a `RemoteStream` disconnected mid-call. Attributes: `.node`, `.obj`. |
| `TaskCancelled` | Internal `BaseException` injected into a worker thread to cancel a superseded speculative attempt. |
| `RemoteTraceback` | Wraps a worker-side traceback attached as the cause of a re-raised user exception. |

When the phone disconnects, an ordinary task forced onto it (`ex.on("phone").submit(...)`) is queued again and waits for the phone to come back; it fails with `PlacementError` only if the app went away while running it twice (a crash or running out of memory). Work held on one node, `ex.create` objects and `ex.stream` generators, fails with `NodeLost` instead.
