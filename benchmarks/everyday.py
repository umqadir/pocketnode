"""Everyday data work three ways: the plain script, pocketnode on the Mac alone, pocketnode with the phone.
Every result is checked against the plain one. Run it with the phone plugged in and the Mac idle.
Writes everyday.json."""
import difflib
import json
import os
import re
import sys
import time
import unicodedata

import numpy as np
import pandas as pd

import pocketnode as pn

OUT = os.path.join(os.path.dirname(os.path.abspath(__file__)), "everyday.json")
ONLY = set(sys.argv[1:])
res = {"load_at_start": os.getloadavg()}


def save():
    with open(OUT, "w") as f:
        json.dump(res, f, indent=1, default=str)


def same(a, b):
    if isinstance(a, (pd.DataFrame, pd.Series)):
        try:
            (pd.testing.assert_frame_equal if isinstance(a, pd.DataFrame) else pd.testing.assert_series_equal)(
                a, b, check_exact=False, rtol=1e-6)
            return True
        except AssertionError:
            return False
    if isinstance(a, np.ndarray):
        return bool(np.allclose(a, b, rtol=1e-6))
    return a == b


def case(name, plain, pocket):
    if ONLY and name not in ONLY:
        return
    row = {}
    t0 = time.perf_counter(); want = plain(); row["plain_s"] = round(time.perf_counter() - t0, 2)
    for label, ex in (("mac_s", mac), ("phone_s", both)):
        n0 = len(ex.history)
        t0 = time.perf_counter(); got = pocket(ex); row[label] = round(time.perf_counter() - t0, 2)
        kinds = [k for _, _, k, _ in list(ex.history)[n0:]]
        row[label.replace("_s", "_tasks")] = {"phone": kinds.count("phone"), "mac": kinds.count("mac")}
        row[label.replace("_s", "_same")] = same(want, got)
    row["phone_vs_mac"] = round(row["mac_s"] / row["phone_s"], 2)
    row["phone_vs_plain"] = round(row["plain_s"] / row["phone_s"], 2)
    res[name] = row
    save()
    print(f"{name:16} plain {row['plain_s']:7.2f}s | pocketnode mac {row['mac_s']:7.2f}s | + phone {row['phone_s']:7.2f}s "
          f"({row['phone_vs_mac']}x vs mac alone, {row['phone_vs_plain']}x vs plain) same={row['mac_same']},{row['phone_same']} "
          f"tasks={row['phone_tasks']}", flush=True)


mac = pn.connect(phone=False, notes=False)
both = pn.connect(notes=False)
assert both.wait_for("phone", 120), "no phone"
assert both.wait_for("mac", 60) and mac.wait_for("mac", 60)


def warm():
    import time
    import pandas, sklearn.ensemble, sklearn.model_selection  # noqa: F401,E401
    time.sleep(0.3)
    return 1


for ex_ in (mac, both):
    [f.result(timeout=300) for f in [ex_.on("mac").submit(warm) for _ in range(40)]]
[f.result(timeout=300) for f in [both.on("phone").submit(warm) for _ in range(6)]]


# ------------------------------------------------------------------ 1. clean a messy text column
_ws = re.compile(r"\s+")
_junk = re.compile(r"[^\w\s,#-]")
_unit = re.compile(r"\b(apt|apartment|unit|ste|suite)\.?\s*#?\s*(\w+)", re.I)


def clean_address(s):
    s = unicodedata.normalize("NFKD", s).encode("ascii", "ignore").decode()
    s = _junk.sub(" ", s)
    s = _unit.sub(lambda m: f"#{m.group(2).upper()}", s)
    s = _ws.sub(" ", s).strip().title()
    return s.replace(" Street", " St").replace(" Avenue", " Ave").replace(" Boulevard", " Blvd")


def make_addresses(n):
    rng = np.random.default_rng(0)
    streets = np.array(["Main Street", "5th  Avenue", "Ocean Boulevard", "Élm street", "MARKET st.", "Broadway", "Pine  avenue"])
    units = np.array(["", " Apt 4b", " suite #12", " unit 7", " APARTMENT 3C", ""])
    nums = rng.integers(1, 9999, n).astype(str)
    return pd.Series(np.char.add(np.char.add(np.char.add(nums, "  "), streets[rng.integers(0, len(streets), n)]),
                                 units[rng.integers(0, len(units), n)]), name="address")


addr = make_addresses(2_000_000)
case("clean_text", lambda: addr.map(clean_address), lambda ex: addr.pn.map(clean_address, executor=ex))


# ------------------------------------------------------------------ 2. fuzzy-match two lists of names
def best_matches(queries, canon):
    out = []
    for q in queries:
        m = difflib.get_close_matches(q, canon, n=1, cutoff=0.0)
        out.append(m[0])
    return out


def make_names():
    rng = np.random.default_rng(1)
    first = ["maria", "james", "wei", "fatima", "john", "aisha", "carlos", "olga", "ravi", "emma", "noah", "liam"]
    last = ["garcia", "smith", "chen", "khan", "johnson", "ali", "lopez", "ivanova", "patel", "brown", "nguyen", "kim"]
    canon = sorted({f"{f} {l} {i}" for f in first for l in last for i in range(4)})
    def typo(s):
        i = rng.integers(1, len(s) - 1)
        return s[:i] + s[i + 1:] if rng.random() < 0.5 else s[:i] + s[i] + s[i:]
    queries = [typo(canon[i]) for i in rng.integers(0, len(canon), 6000)]
    return queries, canon


queries, canon = make_names()
chunks = [queries[i:i + 100] for i in range(0, len(queries), 100)]
case("fuzzy_match", lambda: best_matches(queries, canon),
     lambda ex: [m for part in ex.map(best_matches, chunks, [canon] * len(chunks)) for m in part])


# ------------------------------------------------------------------ 3. features per customer
def customer_features(g):
    x = g["amount"]
    d = x.diff()
    return pd.Series({"n": len(x), "mean": x.mean(), "p90": x.quantile(0.9),
                      "longest_run_up": int((d > 0).astype(int).groupby((d <= 0).cumsum()).sum().max()),
                      "roll_max": x.rolling(20, min_periods=1).mean().max(),
                      "big_share": float((x > 2 * x.median()).mean())})


rng = np.random.default_rng(2)
tx = pd.DataFrame({"customer": rng.integers(0, 60_000, 6_000_000), "amount": rng.gamma(2.0, 30.0, 6_000_000)})
case("group_features", lambda: tx.groupby("customer").apply(customer_features, include_groups=False),
     lambda ex: tx.pn.groupby("customer", executor=ex).apply(customer_features, include_groups=False))


# ------------------------------------------------------------------ 4. one model per store
def fit_store(g):
    X = np.column_stack([np.ones(len(g)), g["price"], g["promo"], g["week"], np.sin(g["week"] / 8.3)])
    beta, *_ = np.linalg.lstsq(X, g["units"].to_numpy(), rcond=None)
    boot = []
    r = np.random.default_rng(int(g["store"].iloc[0]))
    for _ in range(40):  # bootstrap the price elasticity
        i = r.integers(0, len(g), len(g))
        boot.append(np.linalg.lstsq(X[i], g["units"].to_numpy()[i], rcond=None)[0][1])
    return pd.Series({"price_coef": beta[1], "promo_coef": beta[2], "price_se": float(np.std(boot))})


n_store, per = 3000, 400
rng = np.random.default_rng(3)
sales = pd.DataFrame({"store": np.repeat(np.arange(n_store), per), "week": np.tile(np.arange(per), n_store),
                      "price": rng.normal(10, 2, n_store * per), "promo": rng.integers(0, 2, n_store * per)})
sales["units"] = 50 - 2.5 * sales["price"] + 8 * sales["promo"] + rng.normal(0, 5, len(sales))
case("model_per_store", lambda: sales.groupby("store").apply(fit_store),
     lambda ex: sales.pn.groupby("store", executor=ex).apply(fit_store))


# ------------------------------------------------------------------ 5. bootstrap a statistic
values = np.random.default_rng(4).lognormal(3, 1, 400_000)


def boot_medians(seeds, x):
    out = []
    for s in seeds:
        r = np.random.default_rng(s)
        out.append(float(np.median(x[r.integers(0, len(x), len(x))])))
    return out


seed_chunks = [list(range(i, i + 10)) for i in range(0, 600, 10)]
case("bootstrap", lambda: boot_medians(range(600), values),
     lambda ex: [m for part in ex.map(boot_medians, seed_chunks, [values] * len(seed_chunks)) for m in part])


# ------------------------------------------------------------------ 6. filter + merge + aggregate on one big table
lookup = pd.DataFrame({"customer": np.arange(60_000), "region": np.random.default_rng(5).integers(0, 50, 60_000)})


def filter_merge(df, lk):
    d = df[df["amount"] > 40].merge(lk, on="customer")
    return d.groupby("region")["amount"].agg(["sum", "count"])


def filter_merge_parts(ex):
    parts = tx.pn.map_partitions(filter_merge, lookup, executor=ex)
    return parts.groupby(level=0).sum()


case("filter_merge", lambda: filter_merge(tx, lookup), filter_merge_parts)


# ------------------------------------------------------------------ 7. cross-validate a model
def cv_plain():
    from sklearn.ensemble import HistGradientBoostingClassifier  # noqa: F401
    from sklearn.ensemble import RandomForestClassifier
    from sklearn.model_selection import cross_val_score
    return np.round(cross_val_score(RandomForestClassifier(200, random_state=0, n_jobs=1), Xc, yc, cv=10, n_jobs=-1), 6)


def cv_pocket(ex):
    from sklearn.ensemble import RandomForestClassifier
    from sklearn.model_selection import cross_val_score
    with pn.parallel(ex):
        return np.round(cross_val_score(RandomForestClassifier(200, random_state=0, n_jobs=1), Xc, yc, cv=10, n_jobs=-1), 6)


if not ONLY or "cross_validate" in ONLY:
    from sklearn.datasets import make_classification
    Xc, yc = make_classification(30_000, 40, n_informative=12, random_state=0)
    cv_plain()  # joblib's own worker processes import sklearn once before timing
    case("cross_validate", cv_plain, cv_pocket)

res["load_at_end"] = os.getloadavg()
save()
print("saved", OUT, flush=True)
os._exit(0)
