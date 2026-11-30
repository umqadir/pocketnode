"""One core and the GPU, phone against Mac, then three jobs on the Mac alone and on the Mac plus the phone,
with results checked. Run it with the phone plugged in and the Mac idle. Writes workloads.json."""
import json
import os
import time

import numpy as np
import pandas as pd

import pocketnode as pn
from pocketnode import bench

OUT = os.path.join(os.path.dirname(os.path.abspath(__file__)), "workloads.json")
res = {"load_at_start": os.getloadavg(), "mac_cores": os.cpu_count()}


def save():
    with open(OUT, "w") as f:
        json.dump(res, f, indent=1, default=str)


def note(*a):
    print(*a, flush=True)


# ---------------------------------------------------------------- workloads

def grid_search(ex):
    from sklearn.datasets import make_classification
    from sklearn.ensemble import RandomForestClassifier
    from sklearn.model_selection import GridSearchCV
    X, y = make_classification(12000, 40, n_informative=12, random_state=0)
    grid = {"n_estimators": [80, 160], "max_depth": [8, 16, None], "min_samples_leaf": [1, 4]}
    gs = GridSearchCV(RandomForestClassifier(random_state=0, n_jobs=1), grid, cv=5, n_jobs=-1)
    t0 = time.perf_counter()
    with pn.parallel(ex):
        gs.fit(X, y)
    return time.perf_counter() - t0, (gs.best_params_, round(float(gs.best_score_), 6))


def features(g):
    x = g["amount"]
    return pd.Series({"n": len(x), "mean": x.mean(), "p90": x.quantile(0.9),
                      "longest_run_up": int((x.diff() > 0).astype(int).groupby((x.diff() <= 0).cumsum()).sum().max()),
                      "roll_max": x.rolling(20, min_periods=1).mean().max()})


def group_apply(ex):
    rng = np.random.default_rng(0)
    n = 1_500_000
    df = pd.DataFrame({"user": rng.integers(0, 6000, n), "amount": rng.gamma(2.0, 30.0, n)})
    t0 = time.perf_counter()
    out = df.pn.groupby("user", executor=ex).apply(features)
    dt = time.perf_counter() - t0
    return dt, (round(float(out["mean"].sum()), 4), int(out["n"].sum()), out.shape)


def walk(seed):
    import random
    r = random.Random(seed)
    pos = peak = 0
    for _ in range(400_000):
        pos += 1 if r.random() < 0.5 else -1
        if pos > peak:
            peak = pos
    return peak


def monte_carlo(ex):
    t0 = time.perf_counter()
    out = list(ex.map(walk, range(96)))
    return time.perf_counter() - t0, sum(out)


def torch_train(device, steps=60):
    import time
    import torch
    torch.manual_seed(0)
    net = torch.nn.Sequential(
        torch.nn.Conv2d(3, 32, 3, padding=1), torch.nn.ReLU(), torch.nn.MaxPool2d(2),
        torch.nn.Conv2d(32, 64, 3, padding=1), torch.nn.ReLU(), torch.nn.MaxPool2d(2),
        torch.nn.Conv2d(64, 128, 3, padding=1), torch.nn.ReLU(), torch.nn.AdaptiveAvgPool2d(1),
        torch.nn.Flatten(), torch.nn.Linear(128, 10)).to(device)
    x = torch.randn(64, 3, 64, 64, generator=torch.Generator().manual_seed(0)).to(device)
    y = torch.randint(0, 10, (64,), generator=torch.Generator().manual_seed(1)).to(device)
    opt = torch.optim.AdamW(net.parameters(), lr=1e-3)
    for i in range(steps + 5):
        if i == 5:
            float(loss)  # finish warm-up work before timing
            t0 = time.perf_counter()
        opt.zero_grad()
        loss = torch.nn.functional.cross_entropy(net(x), y)
        loss.backward()
        opt.step()
    last = float(loss)
    return {"s_per_step": round((time.perf_counter() - t0) / steps, 4), "final_loss": round(last, 4)}


def run_pair(name, fn):
    """fn(executor) -> (seconds, checkable result), Mac alone then Mac plus phone."""
    row = {}
    for label, ex in (("mac_only", mac), ("mac_plus_phone", both)):
        n0 = len(ex.history)
        fn(ex) if name not in warmed.setdefault(label, set()) and not warmed[label].add(name) and name == "grid_search" else None
        n0 = len(ex.history)
        dt, check = fn(ex)
        kinds = [k for _, _, k, _ in list(ex.history)[n0:]]
        row[label] = {"seconds": round(dt, 2), "check": check, "phone_tasks": kinds.count("phone"), "mac_tasks": kinds.count("mac")}
        note(f"{name:14} {label:15} {dt:7.2f}s  phone {kinds.count('phone'):4d}  mac {kinds.count('mac'):4d}  {check}")
    row["same_result"] = row["mac_only"]["check"] == row["mac_plus_phone"]["check"]
    row["speedup"] = round(row["mac_only"]["seconds"] / row["mac_plus_phone"]["seconds"], 2)
    res[name] = row
    save()


warmed = {}
mac = pn.connect(phone=False, notes=False)
both = pn.connect(notes=False)
assert both.wait_for("phone", 120), "no phone"
assert both.wait_for("mac", 60) and mac.wait_for("mac", 60)
time.sleep(3)
node = next(n for n in both.nodes.values() if n.kind == "phone")
res["phone"] = {"model": node.hello["model"], "cores": node.hello["cores"], "packages": len(node.hello["packages"])}
note("phone:", res["phone"], "load:", res["load_at_start"])

# single-core and BLAS, phone vs one Mac worker
single = {}
for label, fn, args in (("python_Mloops_per_s", bench._python_loop, ()),
                        ("matmul_f32_gflops", bench._matmul_gflops, (2048, "float32", None)),
                        ("matmul_f64_gflops", bench._matmul_gflops, (1024, "float64", None))):
    single[label] = {w: round(max(both.on(w).submit(fn, *args).result(timeout=300) for _ in range(2)), 1) for w in ("phone", "mac")}
    note(label, single[label])
res["single"] = single
save()

run_pair("monte_carlo", monte_carlo)
run_pair("group_apply", group_apply)
run_pair("grid_search", grid_search)

gpu = {}
for where in ("phone", "mac"):
    for dev in ("mps", "cpu"):
        try:
            gpu[f"torch_{where}_{dev}"] = both.on(where).submit(torch_train, dev).result(timeout=900)
        except Exception as e:
            gpu[f"torch_{where}_{dev}"] = f"error: {type(e).__name__}: {str(e)[:150]}"
        note(f"torch {where} {dev}:", gpu[f"torch_{where}_{dev}"])
    try:
        gpu[f"mlx_{where}"] = both.on(where).submit(bench._mlx_gpu).result(timeout=600)
    except Exception as e:
        gpu[f"mlx_{where}"] = f"error: {type(e).__name__}: {str(e)[:150]}"
    note(f"mlx {where}:", gpu[f"mlx_{where}"])
res["gpu"] = gpu
res["load_at_end"] = os.getloadavg()
save()
note("saved", OUT)
os._exit(0)
