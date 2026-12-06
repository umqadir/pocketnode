# pocketnode

Use a plugged-in iPhone as extra local compute for your Mac: additional CPU cores and a second GPU, from Python.

## Quick start

If you already deploy apps from Xcode to this iPhone (Xcode 26+ with an Apple ID signed in, phone trusted with Developer Mode on), plug your iPhone in and run:

```bash
uv pip install pocketnode
pocketnode setup
```

Otherwise, run the same two commands. `pocketnode setup` checks every prerequisite, waits when something needs you, and picks up where it left off if you run it again. On a first-time setup you will do these once:

* **On your Mac:** install Xcode 26+ (with the iOS platform) and sign in with an Apple ID (**Xcode › Settings › Apple Accounts**). A free Apple ID works (free profiles expire after 7 days; renew with `pocketnode app install`).
* **On your iPhone:** plug in over USB and tap **Trust**, turn on Developer Mode (**Settings › Privacy & Security › Developer Mode**), and with a free Apple ID trust your developer profile after the app installs (**Settings › General › VPN & Device Management**).

Run both commands inside the Python environment your code uses (arm64 Python 3.13–3.15 on Apple silicon), since the phone mirrors that environment's packages. In a `uv` project, use `uv add pocketnode` and `uv run pocketnode setup`. For a fresh environment, `uv pip install "pocketnode[all]"` also installs numpy, pandas, scipy, scikit-learn, Dask, and IPython.

Setup shows a checklist of the packages to put on the phone. On a first run your environment's data science packages are pre-checked (numpy, pandas, scipy, scikit-learn, statsmodels, pyarrow, polars, duckdb, matplotlib, PyTorch and MLX, whichever of them you have); untick some for a smaller app, or tick more. It then builds and signs the app, installs it over the cable, tests each package on the phone against your Mac, and gives the coding agents on your Mac a skill file. The first build takes several minutes. `pocketnode setup --yes` takes the pre-checked packages without asking, which is the form for a coding agent to run.

<details>
<summary>Requirements</summary>

| Requirement | Details |
|---|---|
| Mac | Apple silicon (arm64 Python; not Rosetta) |
| Xcode | 26 or later with the iOS platform (tested on Xcode 27.1) |
| iPhone | iOS 26 or later over USB (tested on iOS 27.2; MLX GPU requires iOS 26.2) |
| Python | 3.13, 3.14, or 3.15 (phone app matches your Mac environment's minor version) |
| Packages | Whatever your environment has; tested with numpy 2.5, pandas 3.1, scipy 1.18, scikit-learn 1.9, PyTorch 2.15, and MLX 0.32 on all three Python versions |
| Apple ID | Free or paid |

</details>

---

## How pocketnode is structured

pocketnode has four parts. The first makes the phone able to run your code, the second is the Python object everything goes through, and the other two sit on top of it:

1. **The iOS worker and package bridge.** An app that turns a plugged-in iPhone into a Python worker with a Metal GPU, over USB or Wi-Fi. Your Mac's own compiled packages (NumPy, pandas, SciPy, scikit-learn, PyTorch, MLX, polars, pyarrow, duckdb and others) are converted and signed for iOS, so the phone runs the same versions as your Mac and there is no second environment to manage.
2. **`PocketExecutor`, returned by `pn.connect()`.** A `concurrent.futures.Executor` over your Mac's cores and the phone, with one queue behind it. It decides where each task runs, finishes the phone's tasks on the Mac if the phone is unplugged, and adds explicit placement (`ex.on("phone")`), models shared by every task (`ex.pin`), objects that live on the phone (`create`) and generators that stream results back (`stream`).
3. **Integrations.** Adapters that send standard data science APIs through the executor: joblib and scikit-learn (`pn.enable()`), pandas (`df.pn`, `series.pn`), Dask (`scheduler=ex`) and Jupyter (`%%phone`, `%%pocket`). They all use the same executor, so scheduling, caching and unplug handling are the same in each.
4. **The `pocketnode` command and the agent skill.** The command builds, signs and tests the phone app and manages the packages on the phone. The skill file tells coding agents (Claude Code, Codex, Cursor, Gemini CLI, Copilot, OpenCode) when the phone helps and which call to use.

---

## `PocketExecutor`: the core Python interface

Everything in pocketnode runs through one object. `pn.connect()` starts the Mac's worker processes, attaches the phone and returns a `PocketExecutor` (the `ex` in `ex = pn.connect()`), much as `sqlite3.connect()` returns a connection. The executor owns the queue, the scheduler, the cache and the links to both devices, and `submit`, `map`, `on`, `pin`, `create` and `stream` are its methods. The integrations in the next section submit work to it for you, and connect by themselves if you haven't, so `pn.enable()` or `df.pn` works with no `pn.connect()` before it. The full reference is [docs/api.md](https://github.com/umqadir/pocketnode/blob/main/docs/api.md).

### 1. Pooled execution (`submit` and `map`)

Submit independent functions or map over an iterable. Tasks wait in one queue across your Mac's cores and the phone's cores; the scheduler places each task where it will finish sooner, keeps unsupported tasks (Mac file I/O, subprocesses) on the Mac, and finishes pooled tasks on the Mac if the phone is unplugged.

```python
import random
import pocketnode as pn

def max_drawdown(seed):
    rng = random.Random(seed)
    pos = peak = 0
    for _ in range(400_000):
        pos += 1 if rng.random() < 0.5 else -1
        peak = max(peak, pos)
    return peak

with pn.connect() as ex:
    peaks = list(ex.map(max_drawdown, range(96)))

    fut = ex.submit(max_drawdown, 0)
    val = fut.result()
    print(fut.placement)   # where the task ran, and why
```

Lambdas, closures, and notebook-defined functions all work.

### 2. Explicit placement (`ex.on("phone")`, `ex.on("mac")`)

Override automatic placement to send a long CPU or GPU step straight to the phone while your Mac stays free for other work:

```python
import pocketnode as pn

with pn.connect() as ex:
    # Returns immediately; training runs on the phone while your Mac keeps working
    training = ex.on("phone").submit(train_model, X_train, y_train)
    report = build_local_report(df)
    model = training.result()
```

You can also scope placement to a function (`@pn.runs_on("mac")`) or a block (`with pn.placement("phone"):`). Automatic placement never fails for where a task can run: a task the phone can't run goes to the Mac. Forced placement raises `PlacementError` instead (for example when a compiled package the task needs isn't on the phone yet).

### 3. Shared models, persistent GPU objects, and streaming

Model weights and large arrays are cached on the phone by content so they only cross the cable once. On top of that, `PocketExecutor` provides three primitives for stateful or long-running work:

* **Pin a shared read-only model (`ex.pin`):** keeps one loaded copy in memory on each device across tasks (PyTorch models re-pin automatically if weights change):

  ```python
  ex.pin(model)
  preds = list(ex.map(lambda batch: model(batch), batches))
  ex.unpin(model)
  ```

* **Keep a stateful object on the phone (`ex.on("phone").create`):** builds an instance on the phone and keeps its state (such as a model on `"mps"`) alive between method calls. Method calls return futures and run in order; if the app restarts, the next call rebuilds the object from the original arguments:

  ```python
  import torch
  import pocketnode as pn

  class InferenceServer:
      def __init__(self, model):
          self.model = model.to("mps").eval()

      def predict(self, x):
          with torch.no_grad():
              return self.model(x.to("mps")).cpu()

  with pn.connect() as ex:
      server = ex.on("phone").create(InferenceServer, model)
      preds = server.predict(batch).result()
      server.close()
  ```

* **Stream results from a generator (`.stream`):** yields items (tokens, per-epoch metrics) back to your Mac as the phone produces them. Breaking out of the loop stops the generator on the phone:

  ```python
  for token in chat.generate.stream(prompt):
      print(token, end="")

  for metrics in ex.on("phone").stream(train, config):
      log(metrics)
  ```

---

## Integrations built on `PocketExecutor`

Each integration sends a standard API through the executor, so existing code changes by a line:

| Library | How you use it | What it routes through `PocketExecutor` |
|---|---|---|
| scikit-learn / joblib | `pn.enable()` or `with pn.parallel():` | Any `n_jobs` call (grid search, cross-validation, ensembles, `joblib.Parallel`) |
| pandas | `df.pn` / `series.pn` | `groupby().apply/agg/transform`, `apply`, `map`, `map_partitions` |
| PyTorch / MLX | Standard `"mps"` or `mlx` code inside tasks | Runs on both the Mac's GPU and the phone's GPU |
| Dask | `dask.compute(graph, scheduler=ex)` | Every task in a Dask graph |
| Jupyter | `%load_ext pocketnode`, then `%%phone` or `%%pocket` | Ships free variables to the executor and writes assigned names back |

### scikit-learn and joblib

`pn.enable()` makes the executor joblib's backend. A call with `n_jobs` unset or `-1` uses every core of both devices, and a positive `n_jobs` caps it. `pn.disable()` restores joblib's default, and `with pn.parallel():` applies it to one block:

```python
import pocketnode as pn
from sklearn.ensemble import RandomForestClassifier
from sklearn.model_selection import GridSearchCV

pn.enable()

grid = {"n_estimators": [100, 300, 500], "max_depth": [10, 20, None]}
search = GridSearchCV(RandomForestClassifier(random_state=0), grid, cv=5)
search.fit(X_train, y_train)
```

### pandas

Importing `pocketnode` registers `.pn` on DataFrames and Series. Group-wise calls never split a group across workers, and outputs preserve pandas' index and ordering:

```python
df["address"] = df["address"].pn.map(clean_address)
features = transactions.pn.groupby("customer").apply(customer_features)
summary = transactions.pn.map_partitions(summarize_chunk)
```

### PyTorch and MLX on both GPUs

Code that checks `torch.backends.mps.is_available()` picks up the phone's GPU automatically:

```python
def train_trial(config):
    device = "mps" if torch.backends.mps.is_available() else "cpu"
    ...

with pn.connect() as ex:
    results = list(ex.map(train_trial, configs))   # runs across both GPUs
```

MLX code runs on either GPU the same way. Setup puts PyTorch and MLX on the phone when your environment has them (they are pre-checked in its package list).

### Dask and Jupyter

* **Dask:** pass an executor directly: `dask.compute(graph, scheduler=ex)`.
* **Jupyter:** load `%load_ext pocketnode`, then start a cell with `%%phone` (always run on the phone) or `%%pocket` (automatic placement across Mac and phone).

---

## Benchmarks

Measured with an iPhone 18 Pro beside an M4 MacBook Air over USB, both idle (scripts in [`benchmarks/`](https://github.com/umqadir/pocketnode/tree/main/benchmarks)):

### Single-device: iPhone 18 Pro vs. M4 MacBook Air

| Benchmark | iPhone 18 Pro | M4 MacBook Air |
|---|---|---|
| Pure Python, one core | 34 to 38M iter/s | 33 to 34M iter/s |
| NumPy matmul, float32 | 1,900 to 2,100 GFLOPS | 1,700 GFLOPS |
| NumPy matmul, float64 | 490 to 520 GFLOPS | 440 GFLOPS |
| MLX fp16 matmul, GPU | 6 to 10 TFLOPS | 2 to 3 TFLOPS |
| PyTorch small CNN (batch 64), CPU | 71 ms / step | 114 ms / step |
| PyTorch small CNN (batch 64), GPU | 20 ms / step | 13 ms / step |

### Pooled multi-core: Mac alone (10 cores) vs. Mac + phone (+6 cores)

| Job | Mac alone | Mac + phone |
|---|---|---|
| Grid search, 60 random-forest fits | 27 s | 21 to 23 s |
| Fuzzy-match 6,000 names | 4.8 s | 3.3 to 4.1 s |
| Bootstrap, 600 resamples | 0.46 s | 0.33 to 0.37 s |
| Monte Carlo, 96 random walks | 0.31 s | 0.24 s |

Jobs made of many independent CPU-bound tasks finish 20 to 40% sooner with the phone. Running one long step on the phone leaves the Mac free, and for MLX half-precision work and PyTorch on the CPU the phone is also the faster of the two. After ten minutes of continuous full load the phone runs at about two thirds of its starting speed.

---

## How the iOS worker and package bridge work

* **Compiled packages without a second environment.** Your Mac's compiled wheels are retagged for iOS, shimmed where macOS/iOS symbols differ, and signed with your developer certificate, so the phone matches your Mac's exact package versions. Pure-Python packages import from the Mac on demand. `pocketnode setup` builds the packages you tick in its checklist into the app. A compiled package you left out is added to the running app in the background the first time a pooled task needs it, with no rebuild or restart (`duckdb` takes about 10 s), or you can manage the set yourself:
  ```bash
  pocketnode packages              # installed and available packages
  pocketnode packages add lightgbm
  pocketnode packages select       # the checklist again
  ```
  Packages that depend on frameworks absent from iOS are listed by `pocketnode packages`, and tasks needing them stay on the Mac.
* **Subinterpreters and threads.** iOS forbids child processes, so pure-Python tasks run across one subinterpreter per core (Python 3.13+ per-interpreter GIL). Native libraries (NumPy, scikit-learn, PyTorch) release the GIL and run on threads.
* **Adaptive scheduling.** Tasks share one queue across Mac and phone cores. The scheduler estimates compute time plus cable transfer time from observed runs (remembered across sessions), so compute-heavy tasks spread out while memory-bound single-table operations stay on the Mac.
* **Content-addressed caching.** Arrays, DataFrames, and model weights ship as raw buffers and cache on the phone by content, so a dataset reused across 200 fits crosses the cable once. Objects ≥ 8 MB persist on the phone's disk (up to 20% of free space, capped at 50 GB, LRU-evicted) across restarts. Inputs ≥ 1 MB are shared read-only across tasks; a function that mutates an input gets its own copy automatically.
* **Transport.** USB is auto-discovered (~1 ms round trip, ~34 MB/s over a USB 2 cable) and locked to your Mac via a pairing token baked into your app build. Wi-Fi is optional via `pocketnode app install --wifi` and `pn.connect("phone-address:7151")` (~20 ms round trip). Multiple notebooks, scripts, and `pocketnode status` can share the phone concurrently.
* **Correctness and failure handling.**
  * Every installed package is checked against your Mac's outputs during `pocketnode setup` and `pocketnode app install`.
  * Unplugging or locking the phone, the app going to the background, or the phone getting hot never loses pooled work: unfinished tasks finish on the Mac.
  * Under automatic placement, a task that raises on the phone is run again on the Mac before the exception reaches you, so a platform difference never shows up as an error.
  * Tasks that access Mac-local files, spawn subprocesses, or need unsupported libraries stay on the Mac.
  * A `create` object or a stream lives on one node and raises `NodeLost` if that node disconnects. The object is rebuilt from its original arguments on the next call.

For full architectural details and wire protocol notes, see [docs/architecture.md](https://github.com/umqadir/pocketnode/blob/main/docs/architecture.md).

---

## The command line and coding agents

```bash
pocketnode setup        # first run: checks, package checklist, build, install, full check, agent skill
pocketnode check        # test every feature against the phone
pocketnode status       # connected nodes and link info
pocketnode bench        # measure link and phone throughput
pocketnode app install  # rebuild and reinstall (also renews a free Apple ID's 7-day signature)
pocketnode skill        # install/update the agent skill
```

`pocketnode setup` installs an [Agent Skills](https://agentskills.io) file into each coding agent it finds on your Mac (Claude Code, Codex / `~/.agents/skills`, Cursor, Gemini CLI, GitHub Copilot, and OpenCode). Use `pocketnode skill --dir .claude/skills` to target a single project, `pocketnode setup --no-skill` to skip it, or `npx skills add umqadir/pocketnode` without installing pocketnode. See [docs/cli.md](https://github.com/umqadir/pocketnode/blob/main/docs/cli.md) for all subcommands and flags.

## Documentation

* [API reference](https://github.com/umqadir/pocketnode/blob/main/docs/api.md): `pn.connect`, `PocketExecutor`, `RemoteObject`, `RemoteStream`, integrations, and exceptions
* [Command reference](https://github.com/umqadir/pocketnode/blob/main/docs/cli.md): all `pocketnode` commands, flags, and local config paths
* [Architecture](https://github.com/umqadir/pocketnode/blob/main/docs/architecture.md): wire protocol, wheel conversion, Metal shaders, subinterpreters, caching, and scheduling
* [Research notes](https://github.com/umqadir/pocketnode/blob/main/RESEARCH-NOTES.md): design log and raw device measurements

## Troubleshooting

<details>
<summary>Common errors and fixes</summary>

- **"sign in to Xcode"**: Xcode › Settings › Apple Accounts › Sign In. A free Apple ID works.
- **"Xcode has your Apple ID but hasn't loaded its team yet"**: open Xcode › Settings › Apple Accounts and click the account once.
- **"several Apple development teams are available"**: `pocketnode setup --team TEAMID` (the message lists them).
- **Developer Mode is off**: Settings › Privacy & Security › Developer Mode, restart, confirm with your passcode. If the menu isn't there, plug the phone into the Mac and open Xcode once.
- **The app won't open, or "profile has not been explicitly trusted"**: Settings › General › VPN & Device Management › your Apple ID › Trust, then open the pocketnode app.
- **"the phone app's signing has expired"**: a free Apple ID signs for seven days. Run `pocketnode app install`.
- **"phone attached, app not answering"**: unlock the phone; pocketnode starts the app itself.
- **"the app on ... was built from a different version of pocketnode"**: run `pocketnode app install`.
- **"the bundle identifier ... is taken"**: pass `--bundle-id com.yourname.pocketnode`.
- **"no iOS GPU shaders"**: `xcodebuild -downloadComponent MetalToolchain`, then `pocketnode app install`.
- **"Python 3.x" at the first setup step**: pocketnode requires Python 3.13+. Create an environment (`uv venv --python 3.13`) and install there.
- **A task seems stuck**: `ex.stacks("phone")` prints stack traces from the phone.

</details>

## Development

```bash
uv sync
uv venv --python .venv/bin/python .phone-sim
uv pip install --python .phone-sim/bin/python cloudpickle "numpy==$(uv run python -c 'import numpy; print(numpy.__version__)')"
uv run pytest
```

Tests run against a local phone stand-in, so no physical iPhone or Apple ID is required.

A release is a version tag: set `version` in `pyproject.toml`, commit, then `git tag v0.1.1 && git push origin v0.1.1`. The release workflow runs the tests, builds the package, publishes it to PyPI and creates the GitHub release.

MIT licensed.
