# Architecture

pocketnode is structured as four layers:

```
┌─────────────────────────────────────────────────────────────┐
│  Integrations: joblib/sklearn, pandas (.pn), Dask, Jupyter  │
├─────────────────────────────────────────────────────────────┤
│  PocketExecutor: scheduling, failover, pins, create, stream │
├─────────────────────────────────────────────────────────────┤
│  Transport & Protocol: usbmux (USB) / TCP, HMAC auth, PN01  │
├─────────────────────────────────────────────────────────────┤
│  iOS Worker & Package Bridge: subinterpreters, threads,     │
│  binary retagging/shimming, Metal shaders, content cache    │
└─────────────────────────────────────────────────────────────┘
```

For chronological measurements, edge-case investigations, and Apple platform notes, see [RESEARCH-NOTES.md](../RESEARCH-NOTES.md).

---

## 1. Wire protocol & transport

Defined in `src/pocketnode/wire.py` and `src/pocketnode/usbmux.py`.

* **Transport:** By default, the Mac discovers USB-attached iPhones via macOS's `usbmuxd` daemon and opens a local TCP tunnel to port `7151` inside the iOS app (~1 ms round trip; ~34 MB/s sustained over a USB 2 cable). An app built with `--wifi` also accepts the Mac over the local network (~20 ms round trip). Multiple Mac clients (scripts, notebooks, CLI tools) can connect concurrently as long as they use the same Python environment; the phone turns away a session from a different environment while another is connected.
* **Framing (`PN01`):** Every message is a fixed binary prefix followed by a JSON header and zero or more raw byte buffers:
  ```
  magic("PN01", 4B) | header_len(u32) | nbuf(u32) | nbuf * buf_len(u64) | header JSON | raw buffers...
  ```
  Buffers are sent via scatter-gather I/O and read straight into pre-allocated `bytearray` objects to avoid redundant copies of large NumPy arrays, DataFrames, and PyTorch tensors.
* **Authentication:** Connections open with a mutual HMAC-SHA256 challenge-response over a pairing token that is generated once per Mac (`~/.pocketnode/token`) and baked into each build of the developer-signed iOS app; neither side sends the token itself. Pre-authentication frames are JSON-only (no buffers) and size-capped (4 MiB headers, 15 s handshake timeout); no pickle payloads are ever parsed prior to authentication.

---

## 2. iOS worker execution model

Defined in `src/pocketnode/worker.py`, `src/pocketnode/subinterp.py`, `src/pocketnode/ios/`.

* **Subinterpreters for pure Python:** iOS prohibits child processes (`fork`/`posix_spawn`), so tasks that use only the standard library and pure-Python packages execute across a pool of isolated Python 3.13+ subinterpreters (one per slot, a slot per CPU core), each with its own GIL. A task that fails to run there twice moves to the main interpreter for good.
* **Threads for native code:** Extension modules (NumPy, SciPy, scikit-learn, pandas, PyTorch, MLX) cannot load across subinterpreters and release the GIL internally, so tasks referencing compiled modules run on worker threads in the main interpreter.
* **Static capability routing:** `src/pocketnode/router.py` inspects the modules referenced by each task before dispatch. Tasks importing `subprocess`/`multiprocessing`/`pty`, needing a compiled package the phone lacks or has at a version that doesn't match the Mac's under `version_policy` (same `major.minor` by default), or running on a phone whose Python version differs from the Mac's, are routed directly to the Mac (missing or mismatched compiled packages also trigger background `auto_add`).
* **Runtime platform guards:** `src/pocketnode/guards.py` wraps filesystem and process-creation entry points on the phone worker. If a task tries to read/write a Mac-local path (relative paths or macOS prefixes such as `/Users/`, `/Volumes/`, `/tmp/`) or spawn a process, the guard records an `Unavailable` against the task and aborts it with an internal `BaseException` that `except Exception:` does not catch (and even if a bare `except:` does, the recorded trip still counts), so automatically placed tasks transparently re-run on the Mac rather than returning silently wrong results.
* **Backgrounding & thermals:** The iOS app requests a `BGContinuedProcessingTask` while active work is running so switching apps does not immediately suspend the worker (throughput drops while backgrounded and recovers on foreground). The phone's thermal state throttles concurrency (half the slots at `serious`, none at `critical`), and unplugging or locking the phone causes automatically placed tasks to fail over to the Mac.

---

## 3. Package bridge (zero-sync environment)

Defined in `src/pocketnode/provision/stage.py`, `shims.py`, `hot.py`, `torch_metal.py`, `mlx_metal.py`, `validate.py`.

* **Same Python minor version:** The embedded iOS Python runtime is built from BeeWare's `Python-Apple-support` matching the Mac environment's exact minor release (3.13, 3.14, or 3.15).
* **Pure-Python packages:** Fetched on demand from the Mac (`src/pocketnode/importer.py`) and cached on the phone; no staging required.
* **Compiled packages:** On Apple silicon, the Mac's installed `arm64` binaries share the same CPU architecture as the iPhone, so the phone runs exactly the Mac's versions. Staging copies the packages from the Mac's environment and retags every Mach-O binary for iOS (thinned to `arm64`, system framework paths rewritten to the iOS layout, the build-version load command set to iOS), wraps each as a framework the way CPython's iOS loader expects, and points symbols iOS lacks at generated shim libraries (e.g., forwarding Accelerate BLAS names to their underscored forms, and stubs for macOS-only calls such as IORegistry lookups). Each binary is also checked statically against the iOS SDK; one that can't load is left out with the reason reported. Xcode signs the frameworks when it builds the app.
* **Choosing packages:** `pocketnode setup` shows a checklist of the environment's compiled packages before each interactive build, with the data-science stack (`DEFAULT_STACK` in `provision/packages.py`, plus the compiled packages it depends on) pre-checked on a first run and the app's current set on later runs.
* **Metal GPU shaders (PyTorch & MLX):** macOS wheels ship macOS-targeted `.metallib` shaders that iOS rejects. Staging compiles matching iOS Metal shaders from the corresponding PyTorch / MLX git tag using Xcode's iOS Metal toolchain and embeds them into the staged package (cached locally under `~/.pocketnode/cache/`). PyTorch's are written into the sections of `libtorch_cpu.dylib` that hold them; MLX's become an `mlx.metallib` next to `libmlx`.
* **Hot-adding at runtime:** Because iOS allows `dlopen` of binaries in the app's data container when they are signed with the same development certificate as the app and with the app's bundle identifier as their signing identifier, `hot.py` converts, signs, and pushes newly needed compiled packages over the active connection without rebuilding the app (the app restarts only when an older version of the package was already loaded).
* **Validation:** Packages are compared with the Mac at install time, not while code runs. `pocketnode setup` ends with a quick acceptance check comparing phone results against the Mac, and `pocketnode app install` on an iPhone runs the package comparisons (`PACKAGE_OF` in `check.py`).

---

## 4. Content-addressed cache & serialization

Defined in `src/pocketnode/serialize.py` and `src/pocketnode/store.py`.

* **Out-of-band buffer extraction:** Buffers of 64 KiB and more (NumPy arrays, pandas DataFrames, PyTorch tensors) are extracted from `cloudpickle` payloads (pickle protocol 5), hashed (tree-hashed in 4 MiB chunks for buffers ≥ 8 MiB), and referenced by digest. If the worker already holds a digest, only the hash crosses the cable.
* **Two-tier LRU store:** Workers maintain an in-memory LRU cache plus a persistent on-disk cache on the phone for buffers ≥ 8 MiB and pinned objects (budgeted at 20% of free space, capped at 50 GB). Weights and large datasets survive app restarts and are hash-verified when reloaded from disk.
* **Shared read-only inputs & copy-on-write detection:** For ordinary tasks, inputs ≥ 1 MiB are shared read-only across concurrent tasks on a worker (objects made with `create` and streams get their own copies). If a function mutates such an input in place, pocketnode detects the write, retries with a private copy, and marks that function to receive private copies on subsequent calls.

---

## 5. Adaptive scheduler & failover

Defined in `src/pocketnode/executor.py`.

* **Single shared queue:** Local Mac worker processes and remote phone nodes pull from one queue inside `PocketExecutor`.
* **Cost-based placement:** For each function (and the types of its first arguments), the executor tracks exponential moving averages of runtime per device kind (`FnStats`) plus measured link bandwidth; the bandwidth and the phone's speed relative to the Mac persist across sessions in `~/.pocketnode/pair.json`. A function not yet timed on the phone is estimated from its Mac time scaled by that ratio. Before dispatching a task to the phone, the scheduler estimates `transfer_time + phone_compute_time` against waiting for a Mac core—so CPU-bound tasks spread across all cores while transfer-dominated single-table jobs remain on the Mac.
* **Error confirmation & speculative execution:** Under automatic placement, a user exception raised on the phone is re-run on the Mac before being raised to the caller, so platform differences never surface as errors the Mac wouldn't produce; if the Mac runs it fine, that function stays on the Mac from then on. Tasks on a phone that disconnects are queued again and run elsewhere. When `speculate=True` and the queue has drained, idle Mac slots also run duplicates of tasks stuck on a slow, paused, hot or vanished phone; the first result wins and `TaskCancelled` stops the superseded copy.
* **Stateful objects & streams:** `RemoteObject` (`create`) and `RemoteStream` (`stream`) stay pinned to a single node rather than migrating. Disconnects raise `NodeLost`; when `recreate=True`, the next method call on a `RemoteObject` reconstructs it from the saved constructor arguments.
