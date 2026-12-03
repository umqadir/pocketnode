---
name: pocketnode
description: Run Python on a Mac across the Mac's cores and a plugged-in iPhone with the pocketnode library. Use when Python work on a Mac is many independent CPU-heavy tasks (scikit-learn grid search or cross-validation, joblib, per-group pandas work, a loop over items, hyperparameter trials), when a long step could run on the phone while the Mac does something else, or when the user mentions pocketnode or using their phone for compute.
---

# pocketnode

pocketnode makes an iPhone on a USB cable a second set of cores (and a second GPU) for Python on an Apple silicon Mac. The phone runs the same packages as the Mac's environment. Work is cut into tasks, the tasks wait in one queue, and each free Mac core and phone core takes the next one. Unplugging the phone loses nothing: its tasks finish on the Mac.

Check that it is set up before writing code that uses it:

```
pocketnode status     # the phone, its cores, the link
```

If that reports no phone, tell the user. First-time setup (`pocketnode setup`) and renewing the app's signing (`pocketnode app install`, needed every 7 days with a free Apple ID) need the user at the phone, so don't start them unasked.

## What it speeds up, and what it doesn't

It helps when the job is many separate tasks that each use a core for a while. A Mac with ten cores gains six more, so expect a job like that to finish 20 to 40% sooner, not several times sooner.

It does not help with, and you should not restructure code to force it onto:

- one big table operation: a join, a sort, a `groupby().agg()` with built-in aggregations
- loading, cleaning or writing data, and anything that waits on disk or network
- one fit of a model that is not parallel inside, and libraries that run their own threads (XGBoost, LightGBM)
- tasks that each need a large input of their own. The cable carries about 34 MB a second, so a task with 100 MB of new data spends three seconds in transit. Data shared by many tasks is different: it crosses once and stays on the phone.
- tasks shorter than a few milliseconds each, unless they are batched (`ex.map(..., chunksize=...)`, and joblib batches by itself)

If the user's script is a straight line of load, clean, join, one fit, say that the phone has nothing to add, and leave it alone.

## Which call to use

| The code does | Write |
|---|---|
| scikit-learn with `n_jobs` (grid search, cross-validation, random forests) | `pn.enable()` once at the top, or `with pn.parallel():` around the call |
| joblib `Parallel(...)` | same as above |
| pandas `groupby(k).apply(f)` with a Python function | `df.pn.groupby(k).apply(f)` |
| pandas `series.map(f)` or `df.apply(f, axis=1)` with a slow Python function | `series.pn.map(f)`, `df.pn.apply(f, axis=1)` |
| a loop over items calling a function | `list(ex.map(f, items))` |
| several unrelated calls | `ex.submit(f, *args)` for each, then `.result()` |
| a Dask graph | `dask.compute(graph, scheduler=ex)` |
| a Jupyter cell to run on the phone | `%load_ext pocketnode`, then `%%phone` as the cell's first line |

```python
import pocketnode as pn

pn.enable()                                   # scikit-learn now uses the Mac and the phone
GridSearchCV(model, grid).fit(X, y)

ex = pn.connect()                             # or pn.current(); a concurrent.futures executor
matches = list(ex.map(best_match, names))
features = df.pn.groupby("customer").apply(customer_features)
```

After `pn.enable()`, a call that leaves `n_jobs` unset uses every core of both devices, and a call that passes a number runs that many tasks at once. It applies to the thread that calls it. `pn.disable()` undoes it.

## Running one long step on the phone

A single long task gains nothing from being split, but it can run on the phone while the Mac carries on with something else:

```python
fit = ex.on("phone").submit(train_model, X, y)   # returns at once
report = build_report(df)                        # the Mac is free meanwhile
model = fit.result()
```

## Writing task functions

- Pass data in as arguments and return results. Lambdas, closures and functions defined in a notebook all work.
- Pass arrays and DataFrames, not paths. A task that opens a file on the Mac is run on the Mac.
- Pass the same large object to every task instead of pre-slicing it. One object crosses the cable once and is cached on the phone; a hundred different slices each cross.
- Inputs of 1 MB or more arrive read-only and shared between tasks. Writing to one still works (that task is given its own copy), but it is cheaper to compute a new array than to change the input in place.
- A task can't start processes on the phone. One that tries is run on the Mac.
- For the GPU, write `device = "mps" if torch.backends.mps.is_available() else "cpu"` inside the task, or use MLX. The same code then uses the Mac's GPU or the phone's, wherever the task lands.

## Choosing where work runs

By default pocketnode decides. To decide yourself:

```python
ex.on("phone").submit(f, x)          # also ex.on("mac")
with pn.placement("mac"): ...
@pn.runs_on("mac")
def f(...): ...
```

Forcing a task onto the phone raises `PlacementError` if the phone can't run it. Automatic placement never raises for that: the task runs on the Mac.

## Models and state on the phone

```python
ex.pin(model)                                    # loaded once per device, reused by every task
preds = list(ex.map(lambda batch: model(batch), batches))
ex.unpin(model)

server = ex.on("phone").create(Server, model)    # an object that lives on the phone
y = server.predict(x).result()                   # each method call returns a future
for token in server.generate.stream(prompt): ... # a method that yields, item by item
server.close()
```

## Finding out what happened

- `fut.placement` says where a task ran and why.
- `ex.describe()` shows the nodes and the queue. `ex.explain()` says why tasks went where they did.
- `pocketnode check` runs every feature against the phone and prints PASS or FAIL for each.
- An exception inside a task reaches the caller as the same exception, with the remote traceback attached.
- A package the phone lacks is added to it the first time a task needs it. `pocketnode packages` lists what is on the phone.
