---
name: pocketnode
description: Runs Python on a Mac across the Mac's cores and a plugged-in iPhone's CPU and GPU, using the pocketnode library. Use when Python on a Mac has many independent CPU-heavy tasks (scikit-learn grid search or cross-validation, joblib, hyperparameter sweeps, bootstraps, simulations, per-group or per-row pandas functions, a loop over items), when a long step or a loaded model could run on the phone while the Mac does other work, when installing or repairing pocketnode, or when the user mentions pocketnode or using their phone for compute.
license: MIT
compatibility: Apple silicon Mac with Xcode 26 or later, an iPhone on iOS 26 or later, Python 3.13 to 3.15.
---

# pocketnode

pocketnode makes an iPhone on a USB cable a second machine for Python on a Mac: its CPU cores (six on recent iPhones), its GPU, and about 6 GB of memory. The phone runs the same package versions as the Mac's environment. Tasks from the Mac wait in one queue, and each free Mac core and phone core takes the next one.

Code written for it is safe to leave in a script. With no phone attached it runs on the Mac's cores alone, and if the phone is unplugged mid-job its tasks finish on the Mac.

## Is it ready

```
pocketnode status
```

This prints the phone, its cores and the link speed. With no phone it waits up to 20 seconds, then exits non-zero with the reason.

| It says | Do |
|---|---|
| command not found | pocketnode isn't in this Python environment. Install it there (`uv add git+https://github.com/umqadir/pocketnode`, or `uv pip install` the same URL), then run `pocketnode setup --yes`. |
| no phone attached | Ask the user to plug the phone in and unlock it. |
| app not answering | The phone is locked. Ask the user to unlock it; pocketnode starts the app itself. |
| signing has expired, or built from a different version | `pocketnode app install`, with the phone plugged in and unlocked. A free Apple ID signs for seven days, so this comes up weekly. |

`pocketnode setup` builds the phone app with Xcode, signs it with the user's Apple ID and installs it. It checks each prerequisite in turn, and where one needs the user (signing in to Xcode, tapping Trust, turning on Developer Mode, trusting the profile) it prints what to do and waits. Run it in the background and pass those lines on; running it again resumes where it stopped. `--yes` takes the default package set (the environment's data science packages) without asking. Setup installs an app on the user's phone and needs them beside it, so run it when they have asked for the phone to be used, not as a side effect of other work.

## What decides whether it helps

There are two uses. Decide from these numbers, measured with an iPhone 18 Pro and an M4 MacBook Air:

**More cores for a job made of independent tasks.** A ten-core Mac gains six, so such a job finishes 20 to 40% sooner. A library that already runs its own threads on every Mac core (XGBoost, LightGBM, polars, BLAS on large matrices) gains only the phone's share.

**A second machine for one long step.** A fit, a simulation or a model server can run on the phone while the Mac does something unrelated. Per core the phone is about as fast as the Mac. Its GPU runs MLX half-precision work about three times faster than the Air's and PyTorch `mps` work somewhat slower.

What it costs:

- The cable carries about 34 MB a second. Each distinct argument crosses once and is cached on the phone by content, so data shared by many tasks is cheap and 100 MB that is new for each task costs three seconds per task.
- A task costs about a millisecond of overhead. Batch smaller ones with `ex.map(f, items, chunksize=n)`. joblib batches by itself.
- `pn.connect()` returns at once. The Mac's worker processes take about a second to start, and the phone joins when it connects. Call it (or `pn.enable()`) at the top of the script so the start-up overlaps other work. A job that lasts under a second or two isn't worth it.
- The scheduler learns how long each function takes on each device and keeps work on the Mac when sending it would be slower. A task the phone can't run (it reads a file on the Mac, starts a process, needs a package iOS lacks) runs on the Mac without an error. So trying pocketnode is cheap, and a poor fit shows up as work staying on the Mac, not as a failure.

When the gain matters, measure it: run once with `pn.connect(phone=False)` and once with the phone, calling `ex.wait_for("phone", 20)` first so a short job doesn't finish before the phone has joined. `ex.explain()` shows where tasks went and why. Report the measured figure, not the expected one.

## Which call to use

Prefer the smallest change to the user's code.

| The code does | Write |
|---|---|
| scikit-learn with `n_jobs` (grid search, cross-validation, forests), or joblib `Parallel` | `pn.enable()` once at the top, or `with pn.parallel():` around one call |
| pandas `groupby(k).apply(f)`, `.agg(f)` or `.transform(f)` with a Python function | `df.pn.groupby(k).apply(f)` |
| pandas `series.map(f)` or `df.apply(f, axis=1)` with a slow Python function | `series.pn.map(f)`, `df.pn.apply(f, axis=1)` |
| a loop that calls a function for each item | `list(ex.map(f, items))` |
| several unrelated calls | `ex.submit(f, *args)` for each, then `.result()` |
| a Dask graph | `dask.compute(graph, scheduler=ex)` |
| a Jupyter cell | `%load_ext pocketnode`, then `%%phone` (run it on the phone) or `%%pocket` (either device) as the first line |

```python
import pocketnode as pn

pn.enable()                                   # scikit-learn and joblib now use both devices
GridSearchCV(model, grid).fit(X, y)           # n_jobs unset or -1 uses every core of both

ex = pn.connect()                             # a concurrent.futures.Executor; pn.current() returns the same one
matches = list(ex.map(best_match, names))
features = df.pn.groupby("customer").apply(customer_features)
```

To choose the device yourself, or to keep something loaded on the phone:

```python
ex = pn.connect()
fit = ex.on("phone").submit(train_model, X, y)   # returns at once; also ex.on("mac")
report = build_report(df)                        # the Mac is free meanwhile
model = fit.result()

with pn.placement("mac"): ...                    # a block
@pn.runs_on("mac")                               # a function
def f(...): ...

ex.pin(model)                                    # loaded once per device, reused by every task
preds = list(ex.map(lambda batch: model(batch), batches))
ex.unpin(model)

server = ex.on("phone").create(Server, model)    # an object that lives on the phone
y = server.predict(x).result()                   # each method call returns a future
for token in server.generate.stream(prompt): ... # a method that yields, item by item
server.close()
```

## Gotchas

- Pass arrays and DataFrames to tasks, not paths. A task that opens a file on the Mac runs on the Mac.
- Pass the same large object to every task and slice inside the task. One object crosses the cable once; a hundred pre-cut slices each cross.
- Inputs of 1 MB or more arrive read-only and are shared between tasks. Writing to one works (that task gets its own copy), but returning a new array is cheaper than changing the input in place.
- `pn.enable()` applies to the thread that calls it. `pn.disable()` undoes it.
- Each Mac worker runs BLAS and OpenMP on one thread, as joblib's workers do, so many tasks at once don't fight over cores. A single call that gets its speed from a library's own threads (one gradient-boosting fit, one large matrix product) is best left in the main process.
- For the GPU, choose the device inside the task: `device = "mps" if torch.backends.mps.is_available() else "cpu"`, or use MLX. The same task then uses whichever GPU it lands on. Keep GPU work on the phone under its 6 GB.
- `ex.on("phone")` raises `PlacementError` when the phone can't run the task. The usual cause is a compiled package that isn't on the phone yet: `pocketnode packages add <name>` first. Under automatic placement the package is added in the background and tasks run on the Mac until it is there.
- Lambdas, closures and functions defined in a notebook or in `__main__` all work, and a script needs no `if __name__ == "__main__":` guard.
- An exception in a task reaches the caller as the same exception with the remote traceback attached. Under automatic placement, one raised on the phone is first re-run on the Mac, so a platform difference never surfaces as an error.

## Finding out what happened

- `fut.placement` says where a task ran and why.
- `ex.describe()` shows the nodes and the queue; `ex.explain()` says why tasks went where they did; `ex.stacks("phone")` prints the phone's stack traces when a task seems stuck.
- `pocketnode packages` lists what is on the phone and what can be added.
- `pocketnode check` runs every feature against the phone and prints PASS or FAIL for each.

For every argument, `help(pn.connect)` and the other docstrings are current. The full reference is at https://github.com/umqadir/pocketnode/blob/main/docs/api.md.
