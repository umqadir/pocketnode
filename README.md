# pocketnode

Use your iPhone as a second processor for your Mac. Plug it in and your Python (pandas, scikit-learn, PyTorch, your own functions) runs across both the Mac's cores and the phone's.

## Quick start

```
uv pip install git+https://github.com/umqadir/pocketnode
pocketnode setup
```

Run both in the Python environment your code uses. `pocketnode setup` builds the phone app, installs it over the cable, tests it against your Mac, and gives the coding agents on your Mac a skill file so they use the phone where it helps. It needs Xcode and an Apple ID (a free one works), and it tells you what to tap on the phone and waits. [Install](#install) has the details.

Then, with the phone plugged in:

```python
import pocketnode as pn

pn.enable()                                           # scikit-learn now uses the Mac's cores and the phone's
GridSearchCV(model, grid).fit(X, y)

df.pn.groupby("customer").apply(features)             # pandas, split across Mac and phone
```

With a coding agent (Claude Code, Codex, Cursor, Gemini CLI, Copilot, OpenCode), ask for what you want, for example "speed up this grid search with pocketnode". The skill tells it which jobs gain from the phone, which don't, and which call to use.

## What it does

**Ways to give it work.** Use the one that matches the code you already have:

| Your code | With pocketnode |
|---|---|
| scikit-learn or joblib with `n_jobs` (grid search, cross-validation, forests) | `pn.enable()` once at the top; nothing else changes |
| pandas `groupby().apply(f)`, `map(f)`, `apply(f, axis=1)` | the same call on `df.pn` |
| a loop that calls your own function | `ex = pn.connect()`, then `ex.map(f, items)` or `ex.submit(f, x)`. `ex` is a standard `concurrent.futures` executor. |
| a Dask graph | `dask.compute(graph, scheduler=ex)` |
| a Jupyter cell | `%%phone` as its first line |

**What the phone runs.**

- **Your packages.** The phone runs the same builds installed on your Mac, so there is no second environment to keep in sync: numpy, pandas, scipy, scikit-learn, PyTorch, MLX, polars, pyarrow, duckdb, matplotlib, and any pure-Python package. Others get added the first time your code needs them.
- **Its CPU and GPU.** All six CPU cores, the GPU through PyTorch (`"mps"`) and MLX, and about 6 GB of memory.
- **Models and state.** Weights cross the cable once and stay cached on the phone. Pin a model so every task reuses the loaded copy, keep an object on the phone between calls, and stream results back as they're produced.

**What it handles for you.**

- **Where each task runs.** Tasks wait in one queue and go to whichever device will finish them sooner. Tasks the phone can't run stay on the Mac.
- **The phone going away.** Unplug it, lock it or let it get hot, and its work finishes on the Mac.
- **Correctness.** Each package on the phone is compared with the Mac's when the app is installed.
- **The connection.** A USB cable, or Wi-Fi if you turn it on. Code and data stay between your Mac and your phone.

## Benchmarks

Measured on an iPhone 18 Pro beside an M4 MacBook Air, both idle:

| | iPhone 18 Pro | M4 MacBook Air |
|---|---|---|
| Pure Python, one core | 34 to 38 million loop iterations a second | 33 to 34 million |
| NumPy matrix multiply, float32 | 1,900 to 2,100 GFLOPS | 1,700 GFLOPS |
| NumPy matrix multiply, float64 | 490 to 520 GFLOPS | 440 GFLOPS |
| MLX half-precision matrix multiply, GPU | 6 to 10 TFLOPS | 2 to 3 TFLOPS |
| PyTorch small CNN, batch of 64, GPU | 20 ms a training step | 13 ms |
| PyTorch small CNN, batch of 64, CPU | 71 ms a training step | 114 ms |

The same jobs on the Mac's ten cores alone, and split between them and the phone's six:

| Job | Mac alone | Mac and phone |
|---|---|---|
| Grid search, 60 random-forest fits | 27 s | 21 to 23 s |
| Fuzzy-match 6,000 names | 4.8 s | 3.3 to 4.1 s |
| Bootstrap, 600 resamples | 0.46 s | 0.33 to 0.37 s |
| Monte Carlo, 96 random walks | 0.31 s | 0.24 s |
| pandas group-apply, 6 million rows | 4.4 s | 4.4 to 5.2 s |

A job made of many separate CPU-bound tasks finishes 20 to 40% sooner with the phone. A pandas job that is mostly moving one large table gains nothing, and the scheduler keeps most of it on the Mac. After ten minutes of continuous full load the phone runs at about two thirds of its starting speed. The scripts are in `benchmarks/`.

## Install

```
uv pip install git+https://github.com/umqadir/pocketnode
pocketnode setup
```

Install it into the Python environment your code runs in (3.13 or later), since the phone runs that environment's packages. In a uv project that is `uv add git+https://github.com/umqadir/pocketnode`, then `uv run pocketnode setup`. For a new, empty environment, `uv pip install "pocketnode[all] @ git+https://github.com/umqadir/pocketnode"` also installs numpy, pandas, scipy, scikit-learn, Dask and IPython.

`pocketnode setup` checks Xcode, builds and signs the app with your Apple ID, installs it, runs a full check against the phone, and gives your coding agents the skill. When something needs you, it tells you what to tap and waits. Run it again any time; it picks up where it left off.

Apple makes you do four things once:

1. Sign in to Xcode: Xcode › Settings › Apple Accounts.
2. Plug the phone in, unlock it, and tap Trust.
3. Turn on Developer Mode: Settings › Privacy & Security › Developer Mode.
4. With a free Apple ID, trust yourself as a developer after the app is installed: Settings › General › VPN & Device Management.

The first build takes about five minutes; later updates run from the command line.

| Requirements | |
|---|---|
| Mac | Apple silicon |
| Xcode | 26 or later, with the iOS platform. Tested with Xcode 27.1. |
| iPhone | iOS 26 or later, and a cable. Tested on iOS 27.2. MLX on the GPU needs iOS 26.2. |
| Python | 3.13, 3.14 or 3.15. The phone app is built with the same version as your Mac environment. |
| Packages | whatever your environment has. Tested on the phone with numpy 2.5, pandas 3.1, scipy 1.18, scikit-learn 1.9, PyTorch 2.15 and MLX 0.32 on all three Python versions. |
| Apple ID | free or paid. A free one signs the app for a week at a time; `pocketnode app install` renews it. |

## Usage

Connect once and submit work:

```python
import pocketnode as pn

ex = pn.connect()                       # Mac cores + the phone
fut = ex.submit(fit_model, X, y)        # lambdas, closures and notebook functions all work
fut.result()
fut.placement                           # where it ran, and why
```

**Slow `.map` over a column.** Cleaning two million addresses with a Python function:

```python
df["address"] = df["address"].pn.map(clean_address)
```

**Features per customer.** Any `groupby().apply()`; groups are never split.

```python
features = transactions.pn.groupby("customer").apply(customer_features)
```

**One model per store.**

```python
coefficients = sales.pn.groupby("store").apply(fit_store)
```

**Cross-validation and grid search.** Anything in scikit-learn that takes `n_jobs`, and anything else built on joblib. `pn.enable()` once at the top is enough: calls that leave `n_jobs` unset then use every core of both devices. `pn.disable()` undoes it.

```python
pn.enable()
scores = cross_val_score(model, X, y, cv=10)
forest = RandomForestClassifier(n_estimators=500).fit(X, y)
```

To limit it to one block, use `with pn.parallel():` around the calls.

**Your own loop.** Fuzzy-matching names or bootstrapping a statistic:

```python
matches = list(ex.map(best_match, names))
```

**Load a model once.** A model's weights are cached on the phone by content, so they cross the cable the first time a task uses them and not again. `ex.pin(model)` also keeps the model loaded on each device, and every task that uses it gets that copy.

```python
ex.pin(model)
preds = list(ex.map(lambda batch: model(batch), batches))
ex.unpin(model)
```

Tasks share the pinned copy and shouldn't modify it. After changing the model on the Mac, pin it again. PyTorch models re-pin themselves when their weights change.

**Keep a model on the phone's GPU.** `ex.on("phone").create(...)` builds an object on the phone and keeps it there, state included. Each method call returns a future, and calls on one object run in order. If the app restarts, the next call rebuilds the object from the same arguments.

```python
class Server:
    def __init__(self, model):
        self.model = model.to("mps").eval()

    def predict(self, x):
        with torch.no_grad():
            return self.model(x.to("mps")).cpu()

server = ex.on("phone").create(Server, model)   # the weights cross the cable once
y = server.predict(x).result()
server.close()
```

**Stream results.** `.stream(...)` runs a generator on the phone and yields each item on the Mac as it's produced: tokens from a model, or metrics after each epoch. Break out of the loop and the generator stops on the phone.

```python
for token in chat.generate.stream(prompt):       # a method of a kept object that yields
    print(token, end="")
for metrics in ex.on("phone").stream(train, config):
    log(metrics)
```

**Training on the phone's GPU.** Code that checks for `"mps"` picks up the phone's GPU too.

```python
def train(config):
    device = "mps" if torch.backends.mps.is_available() else "cpu"
    ...

results = list(ex.map(train, configs))  # trials run on both GPUs
```

**MLX.** `pocketnode packages add mlx`, then the same `mlx` code runs on either GPU.

**Dask.** `dask.compute(graph, scheduler=ex)`.

**Jupyter.** `%load_ext pocketnode`, then start a cell with `%%phone`. Variables the cell reads go to the phone, and ones it assigns come back.

Manual placement: `ex.on("phone").submit(...)`, `@pn.runs_on("mac")`, or `with pn.placement("phone"):`.

## Correctness

- **Packages are tested when they're installed.** `pocketnode setup` and every `pocketnode app install` run numpy, pandas, scipy, scikit-learn, pyarrow, polars, PyTorch and MLX on the phone and compare the answers with the Mac's. Nothing is run twice while your code runs. If a package fails, the output names the command that takes it off the phone, and work that needs it runs on the Mac.
- **Errors are confirmed.** Exceptions on the phone are re-run on the Mac before you see them.
- **Unsupported tasks stay on the Mac.** Tasks that read files on your Mac or start processes run locally, along with anything needing a library the phone can't load.
- **Disconnects don't drop work.** Unplug the phone, lock it, or let it get hot and its work finishes on the Mac.
- **Forced placement fails loudly.** `ex.on("phone")` raises `PlacementError` if the phone can't run the task.
- **Kept objects and streams run in one place.** They aren't moved. If the phone goes away their calls raise `NodeLost`, and the next call rebuilds the object.

## How it works

**The app.** `pocketnode setup` puts a small Python app on the phone. Open it and leave it up: it prints a status line on a black screen and keeps the phone awake while in front.

**The cable.** `pn.connect()` finds the phone over USB on its own. Round trips take about a millisecond, and a USB 2 cable moves 34 MB a second. A pairing token built into your copy of the app keeps other Macs out.

**Wi-Fi.** `pocketnode app install --wifi` lets the Mac reach the phone on your local network via `pn.connect("phone-address:7151")`. Round trips take about 20 ms, so use the cable when you can.

**Backgrounding.** Switch to another app and the phone keeps computing, slower, until you come back. If iOS pauses the app (for example, when the phone locks), unfinished work moves to the Mac and the phone picks up again when you return.

**Cable pulled or thermal throttling.** Pull the cable and the phone's tasks finish on the Mac. When the phone reports it's getting hot, it gets less work.

**Caching.** Arrays, DataFrames and PyTorch weights ship as raw buffers and cache on the phone by content, so an `X` used across 200 fits crosses the cable once. Anything 8 MB or larger is also kept on the phone's disk, so model weights and big tables survive an app restart. On an iPhone 18 Pro a 98 MB PyTorch model crossed in 3.5 s with its first task, and each task after that sent 50 KB. The disk cache uses up to a fifth of the phone's free space, capped at 50 GB, and drops the least recently used first. Tasks read an input of 1 MB or more straight from that one cached copy. A task that changes such an input in place is given a copy of its own, and so is every later task of that function.

**Scheduling.** Tasks wait in one queue, and each Mac core and each phone core takes the next one when it's free. The phone leaves a task for the Mac when it would finish sooner there, judged from how long that function's earlier tasks took on each device and the time to send its data over the link. A function that hasn't run on the phone yet is judged from its time on the Mac and how the phone has compared with the Mac on other functions, which pocketnode remembers between sessions along with the cable's speed. Nothing is run only to be timed. Memory-bound operations like filtering or merging one large table stay on the Mac. Compute-heavy work spreads out.

**Subinterpreters and threads.** iOS blocks child processes, so pure-Python tasks run in one subinterpreter per core, each with its own GIL. NumPy, scikit-learn and PyTorch release the GIL and run on threads.

**Packages.** Your Mac's compiled packages are converted for iOS and signed with your developer certificate, which is why the phone has your exact versions and can add new packages while running.

**Multiple clients.** Notebooks, scripts, and `pocketnode status` can share the phone at the same time.

## Packages

Pure-Python packages need no setup; the phone imports them from your Mac as needed.

Compiled packages install while the app is running without a rebuild or restart. The first time a task needs one, that task runs on the Mac while the package goes to the phone in the background, and later tasks use the phone. duckdb takes about ten seconds.

```
pocketnode packages              # what's on the phone, and what can be
pocketnode packages add lightgbm
pocketnode packages select       # pick from a checklist
```

A few packages depend on libraries iOS doesn't have. `pocketnode packages` lists them, and tasks needing them run on the Mac.

## Commands

```
pocketnode setup        first run: checks, build, install, full check, agent skill
pocketnode check        run every feature against the phone, pass or fail per item
pocketnode status       what's connected
pocketnode bench        speed of the link and of the phone
pocketnode app install  rebuild and reinstall (renews a free Apple ID's week)
pocketnode skill        give coding agents the pocketnode skill
```

**Coding agents.** `pocketnode setup` copies a skill file (the [Agent Skills](https://agentskills.io) format) into the skills folder of each agent it finds on your Mac: Claude Code, Codex and other agents that read `~/.agents/skills`, Cursor, Gemini CLI, GitHub Copilot and OpenCode. The skill tells an agent which jobs gain from the phone and which don't, and which call to use for each. `pocketnode skill` does that step by itself, `pocketnode skill --dir .claude/skills` puts it in one project, and `pocketnode setup --no-skill` leaves it out. `npx skills add umqadir/pocketnode` installs the same file without pocketnode. Updating the app (`pocketnode app install`) updates the copies.

## Troubleshooting

<details>
<summary>Common errors and fixes</summary>

- **"sign in to Xcode"**: Xcode › Settings › Apple Accounts › Sign In. A free Apple ID works.
- **"Xcode has your Apple ID but hasn't loaded its team yet"**: open Xcode › Settings › Apple Accounts and click the account once.
- **"several Apple development teams are available"**: `pocketnode setup --team TEAMID`. The message lists them.
- **Developer Mode is off**: Settings › Privacy & Security › Developer Mode, restart, confirm with your passcode. If the menu isn't there, connect the phone to the Mac and open Xcode once.
- **The app won't open, or "profile has not been explicitly trusted"**: Settings › General › VPN & Device Management › your Apple ID › Trust, then open the pocketnode app.
- **"the phone app's signing has expired"**: a free Apple ID signs for seven days. Run `pocketnode app install`.
- **"phone attached, app not answering"**: unlock the phone. pocketnode starts the app itself.
- **"the app on ... was built from a different version of pocketnode"**: you updated pocketnode. Run `pocketnode app install`.
- **"the bundle identifier ... is taken"**: pick your own with `--bundle-id com.yourname.pocketnode`.
- **"no iOS GPU shaders"**: `xcodebuild -downloadComponent MetalToolchain`, then `pocketnode app install`.
- **"Python 3.x" at the first setup step**: pocketnode needs Python 3.13 or later. Create an environment on one (`uv venv --python 3.13`) and install pocketnode there.
- **A task seems stuck**: `ex.stacks("phone")` shows what the phone is doing.

</details>

## App Store edition

The app `pocketnode setup` builds is signed by you and runs anything. The project also builds an App Store edition with a fixed set of packages, on-phone pairing, and a screen showing what code is running. [RESEARCH-NOTES.md](RESEARCH-NOTES.md) covers the rules it was built to.

<details>
<summary>Differences and build steps</summary>

| | The app you build | App Store edition |
|---|---|---|
| Compiled packages | your Mac's own | a fixed set built for iOS: numpy, pandas, pillow and a few more |
| Adding a compiled package | seconds, while the app runs | not possible |
| PyTorch and MLX | yes, CPU and GPU | no |
| Pure-Python packages | imported from the Mac as needed | the same |
| Pairing | built into your copy of the app | on the phone: tap Pair a Mac, type the code on the Mac, tap Allow |
| On the phone's screen | a status line | who is connected, what is running, and the source of every function sent |
| Without a Mac | nothing to do | a Python console on the phone |

The phone runs a compiled package when your Mac has the same release (`uv pip install numpy==2.5.2 pandas==3.1.1` for the default set). Other tasks run on the Mac.

```
pocketnode app wheel pandas 3.1.1          # once: build pandas for iOS, about 4 minutes
pocketnode app install --store --sim       # run it in the simulator (port 7161)
pocketnode pair --address 127.0.0.1:7161   # type the code the app shows
pocketnode check --address 127.0.0.1:7161
pocketnode app archive                     # archive for submission
pocketnode app validate                    # the checks Apple's upload runs
pocketnode app build --dev                 # back to the app you sign yourself
```

On a phone, `pocketnode pair` works over the cable. "Ask before running new code" in the app holds each new function until you read it and tap Allow.

</details>

## Development

To work on pocketnode itself:

```
uv sync
uv venv --python .venv/bin/python .phone-sim
uv pip install --python .phone-sim/bin/python cloudpickle "numpy==$(uv run python -c 'import numpy; print(numpy.__version__)')"
uv run pytest
```

Tests run against a local stand-in for the phone, so you don't need a phone or Apple ID. [RESEARCH-NOTES.md](RESEARCH-NOTES.md) has the design details and measurements.

MIT licensed.
