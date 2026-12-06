"""pocketnode: your iPhone as a compute node for your Mac.

    import pocketnode as pn
    ex = pn.connect()                 # a concurrent.futures.Executor
    fut = ex.submit(fit, X, y)
    fut.result(); fut.placement       # where it ran and why

    with pn.parallel():               # joblib / scikit-learn n_jobs=-1
        GridSearchCV(model, grid, n_jobs=-1).fit(X, y)

Placement is automatic and can be overridden anywhere:
    ex.on("phone").submit(f, x)       # one call
    @pn.runs_on("mac")                # one function
    with pn.placement("phone"): ...   # a block
    pn.connect(placement="mac")       # everything
"""

from __future__ import annotations

import logging
import os

__all__ = ["connect", "current", "parallel", "enable", "disable", "placement", "runs_on", "packages", "PocketExecutor",
           "PocketFuture", "Placement", "PlacementError", "Unavailable", "NodeLost", "RemoteObject", "RemoteStream"]

# Loaded on first use, so `import pocketnode` stays cheap: workers and the
# phone's subinterpreters import the package without needing the Mac side.
_LAZY = {
    "PocketExecutor": "executor", "PocketFuture": "executor", "Placement": "executor",
    "placement": "executor", "runs_on": "executor",
    "PlacementError": "errors", "Unavailable": "errors", "NodeLost": "errors", "RemoteObject": "remote", "RemoteStream": "remote",
}


def __getattr__(name):
    if name == "__version__":  # from the installed package's metadata; a bare source tree (the phone's copy) has none
        from importlib.metadata import PackageNotFoundError, version
        try:
            return version("pocketnode")
        except PackageNotFoundError:
            return "0+unknown"
    if name == "packages":  # the selector pulls in provisioning code
        from .provision.packages import packages
        return packages
    mod = _LAZY.get(name)
    if mod is None:
        raise AttributeError(f"module 'pocketnode' has no attribute {name!r}")
    import importlib
    value = getattr(importlib.import_module(f".{mod}", __name__), name)
    globals()[name] = value
    return value


_current = None


def _register_pandas(_mod) -> None:
    from .integrations import pandas as _  # noqa: F401  (registers the .pn accessor)


from .compat import when_imported as _when_imported  # noqa: E402

_when_imported("pandas", _register_pandas)


def _setup_logging() -> None:
    log = logging.getLogger("pocketnode")
    if not log.handlers:
        h = logging.StreamHandler()
        h.setFormatter(logging.Formatter("%(message)s"))
        log.addHandler(h)
        log.setLevel(logging.INFO)
        log.propagate = False


def connect(*addresses: str, mac_workers: int | None = None, phone: bool = True, udid: str | None = None,
            placement: str = "auto", strict: bool = False, version_policy: str | None = None,
            speculate: bool = True, notes: bool = True, wait: float | None = None,
            simulate_phone: bool | str = False, auto_add: bool = True) -> "PocketExecutor":
    """Start an executor that pools this Mac's cores and the phone.

    addresses: extra workers at "host:port" (e.g. the phone over Wi-Fi).
    mac_workers: Mac worker processes (default: one per core; 0 for phone only).
    placement: "auto", "mac", "phone" or a node name. Overridable per call/function/block.
    strict: raise instead of falling back when a task can't run where it was routed.
    version_policy: how closely a compiled package on the phone must match the Mac's:
        "minor" (same major.minor), "release" (same major.minor.patch), "exact" or "any".
        None (the default) means "minor", or "release" for a phone whose package set is
        fixed (the App Store edition).
    wait: seconds to wait for the phone to connect before returning.
    simulate_phone: run a local stand-in that behaves like the phone (a path to
        a Python interpreter whose environment mimics the phone's, or True).
    auto_add: when a task needs a compiled package the phone lacks, put it on the phone
        in the background (seconds, no restart) while that task runs on the Mac.
    """
    global _current
    from .executor import PocketExecutor
    from .sources import Address, LocalWorkers, PhoneLink

    _setup_logging()
    ex = PocketExecutor(placement=placement, strict=strict, version_policy=version_policy,
                        speculate=speculate, notes=notes, auto_add=auto_add)
    n = os.cpu_count() if mac_workers is None else mac_workers
    if n:
        ex.add_source(LocalWorkers(n))
    if phone:
        ex.add_source(PhoneLink(udid=udid))
    for a in addresses:
        ex.add_source(Address(a))
    if simulate_phone:
        from .sources import SimulatedPhone
        ex.add_source(SimulatedPhone(python=simulate_phone if isinstance(simulate_phone, str) else None))
    if wait:
        ex.wait_for("phone", wait)
    _current = ex
    return ex


def current() -> "PocketExecutor":
    """The executor from the last connect(), connecting with defaults if there is none
    or it has been shut down (as leaving `with pn.connect() as ex:` does)."""
    global _current
    if _current is None or _current._shutdown:
        connect()
    return _current


def parallel(executor: "PocketExecutor | None" = None, **kwargs):
    """joblib context: `with pn.parallel(): GridSearchCV(..., n_jobs=-1).fit(X, y)`."""
    from .integrations.joblib_backend import parallel as _p
    return _p(executor or current(), **kwargs)


def enable(executor: "PocketExecutor | None" = None, **kwargs) -> "PocketExecutor":
    """Use the Mac's cores and the phone for scikit-learn (and anything else built on joblib)
    from here on, with no `with` block and no n_jobs:

        import pocketnode as pn
        pn.enable()
        RandomForestClassifier(n_estimators=500).fit(X, y)   # trees fit on every core of both
        cross_val_score(model, X, y, cv=10)                   # folds too

    Calls that pass their own n_jobs keep it. pn.disable() goes back to joblib's default.
    It applies to the thread that calls it (joblib keeps its setting per thread).
    """
    from .integrations.joblib_backend import enable as _e
    ex = executor or current()
    _e(ex, **kwargs)
    return ex


def disable() -> None:
    """Undo pn.enable()."""
    from .integrations.joblib_backend import disable as _d
    _d()


def load_ipython_extension(ip):
    from .integrations.ipython import load_ipython_extension as _load
    _load(ip)
