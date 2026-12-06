"""Core behaviour against a local stand-in for the phone.

The simulated phone runs the real worker with phone guards, in its own Python
environment (.phone-sim: numpy + cloudpickle only), so routing, import
fetching and fallbacks behave as they do with the device.
"""

from __future__ import annotations

import os
import sys
import tempfile
import time
from pathlib import Path

import numpy as np
import pytest

# Keep test runs out of the real config: measured install times, misses, always_mac.
os.environ["POCKETNODE_HOME"] = tempfile.mkdtemp(prefix="pn-test-home-")

import pocketnode as pn  # noqa: E402
from pocketnode.errors import PlacementError

ROOT = Path(__file__).resolve().parents[1]
SIM_PY = ROOT / ".phone-sim" / "bin" / "python"
# POCKETNODE_STANDIN_EDITION=store runs every stand-in phone as the App Store edition.
STORE = os.environ.get("POCKETNODE_STANDIN_EDITION") == "store"
fixed_set = pytest.mark.skipif(STORE, reason="App Store edition stand-in: its package set is fixed "
                                            "(tests/test_store.py checks that adding is refused)")


def store_args(tmp_path) -> list[str]:
    """In store mode: a pair file for the stand-in, with this Mac's side saved where the Mac looks."""
    if not STORE:
        return []
    from pocketnode import pairing
    c = pairing.seed_pair_file(tmp_path / "pairs.json", "this Mac")
    pairing.remember(c["phone_id"], c["pair_id"], c["token"], "stand-in")
    return ["--edition", "store", "--pair-file", str(tmp_path / "pairs.json")]


@pytest.fixture(scope="module")
def ex():
    if not SIM_PY.exists():
        pytest.skip("create the phone stand-in env: uv venv .phone-sim && uv pip install --python "
                    ".phone-sim/bin/python numpy cloudpickle")
    e = pn.connect(mac_workers=2, phone=False, simulate_phone=str(SIM_PY), notes=False, auto_add=False)
    assert e.wait_for("phone", 30)
    assert e.wait_for("mac", 30)
    yield e
    e.shutdown(wait=False)


def phone(ex):
    return next(n for n in ex.nodes.values() if n.kind == "phone")


def _result_or_dump(ex, fut, timeout=20):
    """fut.result(), but on a hang show the scheduler's view before failing."""
    import concurrent.futures
    try:
        return fut.result(timeout=timeout)
    except concurrent.futures.TimeoutError:
        lines = [ex.describe()]
        for n in ex.nodes.values():
            lines.append(f"{n.name}: state={n.state} running={[(a.task.fn_label, round(time.monotonic() - a.started, 1)) for a in n.running.values()]}")
        lines.append(f"queue={[(t.fn_label, t.queued, t.done, t.placement) for t in ex.queue]}")
        lines.append(f"tasks={[(t.fn_label, t.queued, t.done, t.placement, list(t.excluded)) for t in ex.tasks.values()]}")
        raise AssertionError("\n".join(lines))


# ------------------------------------------------------------------- basics

def test_submit_lambda_and_closure(ex):
    k = 7
    assert ex.submit(lambda x: x * k, 6).result() == 42
    assert ex.on("phone").submit(lambda x: x * k, 6).result() == 42


def test_map_matches_builtin(ex):
    assert list(ex.map(lambda a, b: a + b, range(50), range(50))) == [a + b for a in range(50) for b in [a]]
    assert list(ex.map(abs, range(-20, 20), chunksize=7)) == [abs(i) for i in range(-20, 20)]


def test_numpy_roundtrip_exact(ex):
    x = np.random.default_rng(0).normal(size=(300, 300))
    r = ex.on("phone").submit(lambda a: a @ a.T, x).result()
    assert np.array_equal(r, x @ x.T)


def test_tasks_get_private_writable_copies(ex):
    x = np.zeros(200_000)

    def mutate(a):
        a += 1
        return float(a.sum())

    assert ex.on("phone").submit(mutate, x).result() == 200_000
    assert ex.on("phone").submit(mutate, x).result() == 200_000  # cache unaffected by the mutation
    assert x.sum() == 0


def test_buffer_crosses_once(ex):
    x = np.random.default_rng(1).normal(size=2_000_000)  # 16 MB
    node = phone(ex)
    before = node.bytes_sent
    futs = [ex.on("phone").submit(lambda a, i: float(a[i]), x, i) for i in range(20)]
    assert [f.result() for f in futs] == [float(x[i]) for i in range(20)]
    sent = node.bytes_sent - before
    assert sent < x.nbytes * 1.5, f"sent {sent} bytes for a {x.nbytes}-byte array used 20 times"


def test_stdout_forwarded(ex, capfd):
    ex.on("phone").submit(lambda: print("from the phone")).result()
    time.sleep(0.1)
    assert "from the phone" in capfd.readouterr().out


def test_user_exception_reraised_with_remote_traceback(ex):
    def boom():
        raise ValueError("nope")

    with pytest.raises(ValueError, match="nope") as ei:
        ex.on("mac").submit(boom).result()
    assert "boom" in str(ei.value.__cause__)


# ---------------------------------------------------------------- placement

def test_placement_overrides(ex):
    assert ex.on("mac").submit(os.getpid).placement.kind in ("", "mac")
    f = ex.on("phone").submit(lambda: 1)
    f.result()
    assert f.placement.kind == "phone"

    with pn.placement("phone"):
        f = ex.submit(lambda: 2)
    f.result()
    assert f.placement.kind == "phone"

    @pn.runs_on("mac")
    def g():
        return 3

    f = ex.submit(g)
    f.result()
    assert f.placement.kind == "mac"


def test_missing_compiled_module_auto_falls_back(ex):
    def uses_pandas():
        import pandas as pd
        return int(pd.Series([1, 2, 3]).sum())

    f = ex.submit(uses_pandas)
    assert f.result() == 6
    assert f.placement.kind == "mac"


def test_missing_compiled_module_forced_raises(ex):
    def uses_pandas():
        import pandas as pd
        return int(pd.Series([1, 2, 3]).sum())

    with pytest.raises(PlacementError, match="pandas"):
        ex.on("phone").submit(uses_pandas).result()


def test_user_code_catching_missing_import_still_reroutes(ex):
    # The phone lacks pandas; code that would quietly take a fallback branch
    # there must not: it runs on the Mac, where pandas exists.
    def optional():
        try:
            import pandas  # noqa: F401
            return "pandas"
        except ImportError:
            return "fallback"

    f = ex.submit(optional)
    assert f.result() == "pandas"


def test_pure_module_fetched_from_mac(ex):
    def uses_joblib():
        import joblib  # pure Python, not installed in the phone env
        return joblib.__version__

    import joblib
    f = ex.on("phone").submit(uses_joblib)
    assert f.result() == joblib.__version__


def test_mac_file_reads_go_to_mac(ex, tmp_path):
    p = Path("/tmp") / f"pn-test-{os.getpid()}.txt"
    p.write_text("on the mac")
    try:
        f = ex.submit(lambda: open(p).read())
        assert f.result() == "on the mac"
        assert f.placement.kind == "mac"
        with pytest.raises(PlacementError, match="Mac"):
            ex.on("phone").submit(lambda: open(p).read()).result()
    finally:
        p.unlink()


def test_processes_go_to_mac(ex):
    def spawn():
        import subprocess
        return subprocess.run([sys.executable, "-c", "print(5)"], capture_output=True, text=True).stdout.strip()

    with pytest.raises(PlacementError, match="process"):
        ex.on("phone").submit(spawn).result()


def test_phone_error_confirmed_on_mac(ex):
    # An error only the phone produces must never surface: the Mac re-runs it.
    def platform_dependent():
        import sys
        if sys.prefix.endswith(".phone-sim"):
            raise MemoryError("phone ran out")
        return "ok"

    with pn.placement("auto"):
        futs = [ex.submit(platform_dependent) for _ in range(12)]
    assert all(f.result() == "ok" for f in futs)


# ------------------------------------------------------------ resilience

def test_hot_phone_gets_no_new_work(ex):
    node = phone(ex)
    node.conn.send({"t": "override_state", "state": {"thermal": "critical"}})
    try:
        deadline = time.time() + 5
        while node.effective_slots() and time.time() < deadline:
            time.sleep(0.05)
        assert node.effective_slots() == 0
        futs = [ex.submit(lambda i: i, i) for i in range(10)]
        assert [f.result() for f in futs] == list(range(10))
        assert all(f.placement.kind == "mac" for f in futs)
    finally:
        node.conn.send({"t": "override_state", "state": {}})
        time.sleep(0.3)


def test_speculation_rescues_stalled_phone(ex):
    # A task stuck on a phone that went to the background finishes on the Mac.
    node = phone(ex)

    def slow_on_phone():
        import sys
        import time
        if sys.prefix.endswith(".phone-sim"):
            time.sleep(30)
        return "done"

    f = ex.on("phone").submit(lambda: 0)
    _result_or_dump(ex, f)
    g = ex.submit(slow_on_phone)
    deadline = time.time() + 5
    while not any(a.task.future is g for a in node.running.values()) and time.time() < deadline:
        time.sleep(0.05)
    node.conn.send({"t": "override_state", "state": {"lifecycle": "background"}})
    try:
        assert g.result(timeout=20) == "done"
        assert g.placement.kind == "mac"
    finally:
        node.conn.send({"t": "override_state", "state": {}})
        time.sleep(0.3)


def test_phone_killed_mid_task_requeues(ex):
    src = next(s for s in ex.sources if s.describe() == "simulated phone")

    def slow():
        import time
        time.sleep(3)
        return "survived"

    f = ex.on("phone").submit(slow)
    time.sleep(1.0)
    for p in src.procs:
        p.kill()
    assert f.result(timeout=60) == "survived"  # re-run once the phone comes back
    assert ex.wait_for("phone", 30)


# ------------------------------------------------------------ integrations

def test_joblib_backend_matches_sequential(ex):
    joblib = pytest.importorskip("joblib")
    from joblib import Parallel, delayed

    X = np.random.default_rng(2).normal(size=(500, 50))
    ref = [float(np.linalg.norm(X[i:i + 10])) for i in range(0, 500, 10)]
    with pn.parallel(ex):
        got = Parallel(n_jobs=-1)(delayed(lambda a, i: float(np.linalg.norm(a[i:i + 10])))(X, i)
                                  for i in range(0, 500, 10))
    assert got == ref


def test_joblib_large_arrays_read_only_like_joblib(ex):
    pytest.importorskip("joblib")
    from joblib import Parallel, delayed

    big = np.ones(300_000)  # 2.4 MB > joblib's 1 MB memmap threshold
    with pn.parallel(ex):
        flags = Parallel(n_jobs=2)(delayed(lambda a: a.flags.writeable)(big) for _ in range(2))
    assert flags == [False, False]


def test_enable_makes_plain_joblib_calls_use_the_pool(ex):
    pytest.importorskip("joblib")
    from joblib import Parallel, delayed
    from joblib.parallel import get_active_backend

    before = type(get_active_backend()[0]).__name__
    assert pn.enable(ex) is ex
    try:
        n0 = len(ex.history)
        assert type(get_active_backend()[0]).__name__ == "PocketBackend"
        # No n_jobs and no `with`: what a scikit-learn estimator left at its defaults does.
        assert Parallel()(delayed(pow)(i, 2) for i in range(40)) == [i * i for i in range(40)]
        assert len(ex.history) > n0, "nothing went through pocketnode"
    finally:
        pn.disable()
    assert type(get_active_backend()[0]).__name__ == before


def test_big_inputs_are_shared_and_a_task_that_writes_gets_its_own_copy(ex):
    x = np.zeros(300_000)  # 2.4 MB: every task sees the one copy its node holds, read-only

    def writeable(a):
        return bool(a.flags.writeable), float(a.sum())

    def bump(a, k):
        a += k  # in place, as it may with a process pool
        return float(a.sum())

    for where in ("phone", "mac"):
        on = ex.on(where)
        assert on.submit(writeable, x).result(timeout=30) == (False, 0.0)
        # Each call starts from zeros: none sees what another wrote, and none fails.
        assert [on.submit(bump, x, k).result(timeout=30) for k in (1, 2, 3)] == [3e5, 6e5, 9e5]
        assert on.submit(writeable, x).result(timeout=30) == (False, 0.0)
    assert not x.any()


def test_read_only_write_errors_are_recognised():
    from pocketnode.worker import _wrote_to_shared
    a = np.zeros(3)
    a.flags.writeable = False
    with pytest.raises(ValueError) as e:
        a[0] = 1
    assert _wrote_to_shared(e.value)
    wrapped = RuntimeError("fit failed")
    wrapped.__cause__ = e.value
    assert _wrote_to_shared(wrapped)
    assert not _wrote_to_shared(ValueError("x and y differ in length"))
    assert not _wrote_to_shared(OSError(30, "Read-only file system"))
    assert not _wrote_to_shared(None)


def test_a_function_new_to_the_phone_is_estimated_from_its_mac_time(ex, monkeypatch):
    import types
    from pocketnode import executor as E

    s = E.FnStats()
    assert s.ratio("phone") is None
    for key, mac, ph in (("f", 1.0, 2.0), ("g", 1.0, 0.5), ("h", 1.0, 0.8)):
        s.add(key, "mac", mac)
        s.add(key, "phone", ph)
    s.add("mac-only", "mac", 1.0)
    assert s.ratio("phone") == 0.8  # the median of the functions timed on both

    node = phone(ex)
    task = types.SimpleNamespace(fn_key="never-run-on-the-phone", weight=1,
                                 packed=types.SimpleNamespace(data=b"", buffers=[], hashes=[]))
    monkeypatch.setattr(ex, "stats", s)
    assert ex._estimate(task, node) is None  # no timing anywhere yet
    s.add("never-run-on-the-phone", "mac", 2.0)
    assert ex._estimate(task, node) == pytest.approx(2.0 * 0.8 + node.latency)
    # Nothing timed on both in this session: what an earlier session found for this phone.
    fresh = E.FnStats()
    fresh.add("never-run-on-the-phone", "mac", 2.0)
    monkeypatch.setattr(ex, "stats", fresh)
    monkeypatch.setattr(E, "_remembered", lambda name, *path: 1.5 if path == ("speed",) else None)
    assert ex._estimate(task, node) == pytest.approx(2.0 * 1.5 + node.latency)


def test_what_a_session_measured_is_kept_for_the_next(tmp_path, monkeypatch):
    from pocketnode import executor as E
    monkeypatch.setattr(E, "_pair_file", lambda: tmp_path / "pair.json")
    assert E._remembered("iPhone19,2", "speed") is None
    E._remember("iPhone19,2", {"speed": 0.9, "link": {"PhoneLink": 210e6}})
    E._remember("iPhone19,2", {"link": {"Address": 12e6}})  # another link to the same phone
    assert E._remembered("iPhone19,2", "speed") == 0.9
    assert E._remembered("iPhone19,2", "link", "PhoneLink") == 210e6
    assert E._remembered("iPhone19,2", "link", "Address") == 12e6
    assert E._remembered("another phone", "speed") is None


def test_pandas_accessor_equals_pandas(ex):
    pd = pytest.importorskip("pandas")
    rng = np.random.default_rng(3)
    df = pd.DataFrame({"g": rng.integers(0, 20, 3000), "x": rng.normal(size=3000)})
    f = lambda d: d.x.abs().sum()  # noqa: E731
    assert df.pn.groupby("g", executor=ex).apply(f).equals(df.groupby("g").apply(f))
    assert df.x.pn.map(lambda v: v * 3, executor=ex).equals(df.x.map(lambda v: v * 3))


def test_results_held_across_disconnect(tmp_path):
    """A result finished while the link is down is delivered on reconnect."""
    import socket
    import subprocess

    tok = tmp_path / "token"
    tok.write_text("t0ken")
    s = socket.socket()
    s.bind(("127.0.0.1", 0))
    port = s.getsockname()[1]
    s.close()
    proc = subprocess.Popen([str(SIM_PY), "-m", "pocketnode.worker", "--listen", f"127.0.0.1:{port}",
                             "--token-file", str(tok), "--phone", "--kind", "phone", "--name", "held-test",
                             "--cache-dir", str(tmp_path / "cache"), *store_args(tmp_path)],
                            env={**os.environ, "PYTHONPATH": str(ROOT / "src")}, stdout=subprocess.DEVNULL)
    from pocketnode.sources import Address
    e = pn.PocketExecutor(notes=False)
    src = Address(f"127.0.0.1:{port}", token="t0ken", retry=0.5)
    e.add_source(src)
    try:
        assert e.wait_for("phone", 20)

        def slow():
            import time
            time.sleep(2)
            return "held"

        f = e.on("phone").submit(slow)
        time.sleep(0.5)
        next(iter(e.nodes.values())).conn.close()  # link drops mid-task
        assert f.result(timeout=30) == "held"
        assert len(f.placement.attempts) == 1, "delivered the held result, not a re-run"
    finally:
        src.stop()
        e.shutdown(wait=False)
        proc.kill()


def test_batches_are_identified_by_the_function_inside():
    pytest.importorskip("joblib")
    from joblib import delayed
    from joblib.parallel import BatchedCalls
    from pocketnode.executor import _fn_identity, _run_chunk, _unwrap

    def f(x):
        return x

    def g(x):
        return x + 1

    def key(batch):
        inner, weight, args = _unwrap(batch, ())
        return _fn_identity(inner, args)[0], weight

    bf = BatchedCalls([delayed(f)(1), delayed(f)(2)], ("threading", 1))
    bg = BatchedCalls([delayed(g)(1)], ("threading", 1))
    assert key(bf)[1] == 2 and key(bg)[1] == 1
    assert key(bf)[0] != key(bg)[0]
    inner, weight, args = _unwrap(_run_chunk, (f, [(1,), (2,), (3,)]))
    assert inner is f and weight == 3 and args == (1,)
    assert _fn_identity(f, (1,))[0] != _fn_identity(f, ("a",))[0]


def test_cancelled_duplicates_leave_every_phone_slot_working(ex):
    # Tasks the Mac finishes first are cancelled on the phone mid-run. The
    # cancel must never land outside the task it was meant for.
    node = phone(ex)

    def spin_on_phone(i):
        import sys
        import time
        if sys.prefix.endswith(".phone-sim"):
            t = time.time()
            while time.time() - t < 20:
                sum(range(2000))
        return i

    for _ in range(3):
        futs = [ex.submit(spin_on_phone, i) for i in range(10)]
        assert [f.result(timeout=30) for f in futs] == list(range(10))

    def nap():
        import time
        time.sleep(1.0)
        return 1

    deadline = time.time() + 10
    while node.running and time.time() < deadline:
        time.sleep(0.05)
    t0 = time.time()
    futs = [ex.on("phone").submit(nap) for _ in range(node.slots)]
    assert sum(f.result(timeout=30) for f in futs) == node.slots
    assert time.time() - t0 < 4.0, "all phone slots ran at once"


def test_looking_for_a_temp_directory_off_the_phone_is_not_a_mac_file(ex):
    # Python 3.14's multiprocessing tries /tmp when the app's temp directory is too long for
    # a socket path (it always is on iOS); scikit-learn with n_jobs reaches that through joblib.
    def probe():
        import tempfile
        import numpy  # noqa: F401 - an extension module: the task runs in the main interpreter
        try:
            tempfile._get_default_tempdir(["/tmp", "/var/tmp"])
        except FileNotFoundError:
            return tempfile.gettempdir()
        return "found one"

    assert ex.on("phone").submit(probe).result(timeout=30) not in ("found one", "/tmp")


def test_temporary_directory_inside_a_task(ex):
    # shutil.rmtree removes entries by name relative to an open directory (dir_fd);
    # those names aren't relative to the working directory, so they aren't the Mac's.
    def scratch_work():
        import os
        import shutil
        import tempfile
        import numpy  # noqa: F401 - an extension module: the task runs in the main interpreter
        with tempfile.TemporaryDirectory() as d:
            os.makedirs(os.path.join(d, "a", "b"))
            with open(os.path.join(d, "a", "b", "x.txt"), "w") as f:
                f.write("hello")
            n = len(os.listdir(os.path.join(d, "a", "b")))
            shutil.rmtree(os.path.join(d, "a"))
            left = os.listdir(d)
        return n, left, os.path.exists(d)

    assert ex.on("phone").submit(scratch_work).result(timeout=30) == (1, [], False)


def test_native_library_loaded_by_path_runs_in_the_main_interpreter(ex):
    # torch loads a library with ctypes before its first extension module; a task
    # that only reaches it through __import__("torch") starts in a subinterpreter.
    def load():
        import _interpreters
        import ctypes
        import glob
        import os
        import sys
        libs = (glob.glob(os.path.join(sys.base_prefix, "lib", "libpython*.dylib"))
                or glob.glob(os.path.join(sys.base_prefix, "lib", "python3*", "lib-dynload", "*.so")))
        if not libs:
            return None
        ctypes.CDLL(libs[0])
        return _interpreters.get_current()[0] == _interpreters.get_main()[0]

    got = ex.on("phone").submit(load).result(timeout=30)
    if got is None:
        pytest.skip("no native library to load by path in the stand-in's Python")
    assert got is True


def test_cancelling_a_subinterpreter_task_frees_its_slot(ex):
    # Pure-Python tasks run in subinterpreters on the phone; a cancel must stop
    # them there too, not leave them spinning in a slot the Mac thinks is free.
    node = phone(ex)

    def spin():
        import time
        t = time.time()
        while time.time() - t < 15:
            pass
        return "finished"

    f = ex.on("phone").submit(spin)
    deadline = time.time() + 10
    att = None
    while att is None and time.time() < deadline:
        att = next((a for a in list(node.running.values()) if a.task.future is f), None)
        time.sleep(0.05)
    assert att is not None
    time.sleep(0.5)  # well inside the loop
    with ex._cv:  # what the scheduler does when another copy wins
        ex.attempts.pop(att.id, None)
        node.running.pop(att.id, None)
        node.post({"t": "cancel", "id": att.id})

    def nap():
        import time
        time.sleep(2.0)
        return 1

    # One round of naps takes about 2.5 s; a lost slot forces a second round.
    t0 = time.time()
    futs = [ex.on("phone").submit(nap) for _ in range(node.slots)]
    assert sum(_result_or_dump(ex, g) for g in futs) == node.slots
    assert time.time() - t0 < 3.5, "the cancelled task still holds a phone slot"
    deadline = time.time() + 5
    while time.time() < deadline:
        _result_or_dump(ex, ex.on("phone").submit(lambda: 0))
        if node.state.get("running") == 0:
            break
        time.sleep(0.1)
    assert node.state.get("running") == 0


def test_c_level_relative_write_goes_to_mac(ex):
    # A relative path written from C (pyarrow, HDF5, ...) bypasses the Python
    # guards. The phone's working directory refuses it, so the Mac runs it.
    def write_from_c():
        import ctypes
        import os
        libc = ctypes.CDLL(None, use_errno=True)
        fd = libc.open(b"pn-c-write.bin", os.O_CREAT | os.O_WRONLY, 0o644)
        if fd < 0:
            raise OSError(ctypes.get_errno(), "open failed")
        os.close(fd)
        return "written"

    try:
        f = ex.submit(write_from_c)
        assert f.result(timeout=30) == "written"
        assert f.placement.kind == "mac"
        assert Path("pn-c-write.bin").exists(), "the file is on the Mac, where the user asked for it"
    finally:
        Path("pn-c-write.bin").unlink(missing_ok=True)


def _standalone_phone(tmp_path, *extra):
    import socket
    import subprocess
    tok = tmp_path / "token"
    tok.write_text("t0ken")
    s = socket.socket()
    s.bind(("127.0.0.1", 0))
    port = s.getsockname()[1]
    s.close()
    proc = subprocess.Popen([str(SIM_PY), "-m", "pocketnode.worker", "--listen", f"127.0.0.1:{port}",
                             "--token-file", str(tok), "--phone", "--kind", "phone", "--name", "standalone",
                             "--cache-dir", str(tmp_path / "cache"), *extra, *store_args(tmp_path)],
                            env={**os.environ, "PYTHONPATH": str(ROOT / "src")}, stdout=subprocess.DEVNULL)
    return proc, port


def test_two_sessions_share_the_phone(tmp_path):
    from pocketnode.sources import Address
    proc, port = _standalone_phone(tmp_path)
    a, b = pn.PocketExecutor(notes=False), pn.PocketExecutor(notes=False)
    srcs = []
    try:
        for e in (a, b):
            srcs.append(Address(f"127.0.0.1:{port}", token="t0ken", retry=0.5))
            e.add_source(srcs[-1])
        assert a.wait_for("phone", 20) and b.wait_for("phone", 20)

        def work(tag, i):
            import time
            time.sleep(0.05)
            return tag, i

        fa = [a.on("phone").submit(work, "a", i) for i in range(20)]
        fb = [b.on("phone").submit(work, "b", i) for i in range(20)]
        assert [f.result(timeout=30) for f in fa] == [("a", i) for i in range(20)]
        assert [f.result(timeout=30) for f in fb] == [("b", i) for i in range(20)]
        assert a.nodes and b.nodes, "neither session was kicked off"
    finally:
        for s in srcs:
            s.stop()
        a.shutdown(wait=False)
        b.shutdown(wait=False)
        proc.kill()


def test_input_bigger_than_the_phone_cache(tmp_path):
    from pocketnode.sources import Address
    proc, port = _standalone_phone(tmp_path, "--store-budget", str(1 << 20))
    e = pn.PocketExecutor(notes=False)
    src = Address(f"127.0.0.1:{port}", token="t0ken", retry=0.5)
    e.add_source(src)
    try:
        assert e.wait_for("phone", 20)
        x = np.arange(1_000_000, dtype="float64")  # 8 MB against a 1 MB cache
        futs = [e.on("phone").submit(lambda a, i: float(a[i]), x, i) for i in range(4)]
        assert [f.result(timeout=30) for f in futs] == [0.0, 1.0, 2.0, 3.0]
    finally:
        src.stop()
        e.shutdown(wait=False)
        proc.kill()


def test_input_sent_again_to_a_phone_cache_too_small_for_it(tmp_path):
    from pocketnode import serialize
    from pocketnode.sources import Address
    proc, port = _standalone_phone(tmp_path, "--store-budget", str(1 << 20))
    e = pn.PocketExecutor(notes=False)
    src = Address(f"127.0.0.1:{port}", token="t0ken", retry=0.5)
    e.add_source(src)
    try:
        assert e.wait_for("phone", 20)
        x = np.arange(1_000_000, dtype="float64")  # 8 MB against a 1 MB cache
        assert e.on("phone").submit(lambda a: float(a[0]), x).result(timeout=30) == 0.0
        # The phone dropped the array when that task ended. A task already on its way
        # doesn't carry it, so the phone asks for it again and must hold on to it.
        node = next(n for n in e.nodes.values() if n.kind == "phone")
        with e._cv:
            node.known.update(serialize.dumps(x).hashes)
        assert e.on("phone").submit(lambda a: float(a[1]), x).result(timeout=30) == 1.0
    finally:
        src.stop()
        e.shutdown(wait=False)
        proc.kill()


def _uses_yaml(pause=0.0):
    import time
    import yaml
    time.sleep(pause)
    return yaml.__version__


@fixed_set
def test_add_compiled_package_to_running_phone(tmp_path):
    # PyYAML is compiled, installed here and absent from the stand-in's environment.
    yaml = pytest.importorskip("yaml")
    from pocketnode.provision import hot
    from pocketnode.sources import Address
    proc, port = _standalone_phone(tmp_path)
    e = pn.PocketExecutor(notes=False, auto_add=False)
    src = Address(f"127.0.0.1:{port}", token="t0ken", retry=0.5)
    e.add_source(src)
    try:
        assert e.wait_for("phone", 20)
        with pytest.raises(PlacementError, match="PyYAML"):
            e.on("phone").submit(_uses_yaml).result(timeout=30)
        r = hot.add(e, ["PyYAML"])
        assert "PyYAML" in r["added"] and not r["failed"], r
        assert e.on("phone").submit(_uses_yaml).result(timeout=30) == yaml.__version__
        assert "PyYAML" in hot.remove(e, ["PyYAML"])["removed"]
    finally:
        src.stop()
        e.shutdown(wait=False)
        proc.kill()


@fixed_set
def test_missing_package_is_added_automatically(tmp_path):
    yaml = pytest.importorskip("yaml")
    from pocketnode.sources import Address, LocalWorkers
    proc, port = _standalone_phone(tmp_path)
    e = pn.PocketExecutor(notes=False, auto_add=True)
    srcs = [LocalWorkers(1), Address(f"127.0.0.1:{port}", token="t0ken", retry=0.5)]
    for s in srcs:
        e.add_source(s)
    try:
        assert e.wait_for("phone", 20) and e.wait_for("mac", 30)
        # The one Mac slot is busy with the first, so the phone considers the rest.
        futs = [e.submit(_uses_yaml, 0.3) for _ in range(3)]
        assert [f.result(timeout=60) for f in futs] == [yaml.__version__] * 3
        deadline = time.time() + 60
        while time.time() < deadline and not any("pyyaml" in n.packages for n in e.nodes.values()
                                                 if n.kind == "phone"):
            time.sleep(0.2)
        assert any("pyyaml" in n.packages for n in e.nodes.values() if n.kind == "phone")
        assert e.on("phone").submit(_uses_yaml).result(timeout=30) == yaml.__version__
    finally:
        for s in srcs:
            s.stop()
        e.shutdown(wait=False)
        proc.kill()


def test_ctypes_so_guess_finds_the_dylib(tmp_path):
    # torch guesses `.so` when platform.system() isn't "Darwin", as on iOS.
    from pocketnode import compat
    lib = tmp_path / "pkg" / "lib"
    lib.mkdir(parents=True)
    (lib / "libfoo.dylib").write_bytes(b"")
    resolve = compat._resolver(tmp_path)
    assert resolve(str(lib / "libfoo.so")) == str(lib / "libfoo.dylib")
    assert resolve(str(lib / "libbar.so")) == str(lib / "libbar.so")
    assert resolve("libfoo.so") == "libfoo.so"


def test_large_buffers_hash_the_same_in_pieces():
    from pocketnode.wire import digest
    x = np.random.default_rng(5).integers(0, 255, 20_000_003, dtype="uint8")
    assert digest(x) == digest(bytes(x)) == digest(memoryview(x))
    y = x.copy()
    y[12_345_678] ^= 1
    assert digest(x) != digest(y)


def test_pure_means_no_compiled_code_underneath():
    from pocketnode import envinfo, router
    assert router.is_pure({"json", "joblib"})
    assert not router.is_pure({"numpy"})
    assert envinfo.needs_native("pandas")
    assert not envinfo.needs_native("joblib")
    if "dask" in envinfo.manifest():  # pure Python itself, built on compiled packages
        assert envinfo.manifest()["dask"]["kind"] == "pure" and not router.is_pure({"dask"})


def test_task_that_kills_the_phone_app(ex):
    def dies_on_phone():
        import os
        import sys
        if sys.prefix.endswith(".phone-sim"):
            os._exit(3)
        return "fine"

    # Automatic placement: the Mac runs it instead.
    assert ex.submit(dies_on_phone).result(timeout=60) == "fine"
    assert ex.wait_for("phone", 30)
    # Forced onto the phone: an error after the second crash, not an endless loop.
    with pytest.raises(PlacementError, match="twice"):
        ex.on("phone").submit(dies_on_phone).result(timeout=90)
    assert ex.wait_for("phone", 30)
    assert ex.on("phone").submit(lambda: 7).result(timeout=30) == 7


def test_acceptance_check_runs_against_the_stand_in():
    if not SIM_PY.exists():
        pytest.skip("no phone stand-in env (.phone-sim)")
    from pocketnode import check
    prev = pn._current
    e = pn.connect(mac_workers=2, phone=False, simulate_phone=str(SIM_PY), notes=False, auto_add=False)
    try:
        assert e.wait_for("phone", 30) and e.wait_for("mac", 30)
        results = check.run(e, quick=True)
    finally:
        e.shutdown(wait=False)
        pn._current = prev
    failed = [(name, detail) for name, ok, detail in results if ok is False]
    assert not failed, failed
    assert sum(ok is True for _, ok, _ in results) >= 12


def test_a_failed_package_comparison_says_how_to_keep_it_on_the_mac(monkeypatch, capsys):
    from pocketnode import check

    def differs(ex, quick):
        raise AssertionError("phone 1.0 != Mac 2.0")

    monkeypatch.setattr(check, "CHECKS", [("numpy linear algebra", differs), ("map equals builtin map", differs)])
    assert check.packages(None) == 1
    out = capsys.readouterr().out
    assert "FAIL  numpy linear algebra" in out and "pocketnode packages remove --bundle numpy" in out
    assert "map equals builtin map" not in out  # only the package comparisons run after an install


def test_cell_task_needs_no_ipython():
    """The %%phone task's module must not import IPython: the phone would need IPython's
    dependencies, and some (wcwidth >= 0.9) are compiled."""
    import subprocess
    code = ("import sys, pocketnode.integrations.cells as c; "
            "assert c.run_cell('y = x * 2\\ny + 1', {'x': 3}, ['y'], True) == ({'y': 6}, 7); "
            "assert 'IPython' not in sys.modules")
    subprocess.run([sys.executable, "-c", code], check=True)
    from pocketnode.integrations import ipython
    assert ipython._run_cell.__module__ == "pocketnode.integrations.cells"


def test_added_packages_from_another_python_are_dropped(tmp_path):
    """The added-packages directory outlives a reinstall; an app on another Python must not see it."""
    from pocketnode import worker
    here = "%d.%d" % sys.version_info[:2]
    site = tmp_path / "site"
    site.mkdir()
    (site / "mlx").mkdir()
    (site / "mlx-0.1.dist-info").mkdir()
    (site / ".python").write_text("3.1")
    worker._keep_site_for_this_python(site)
    assert [p.name for p in site.iterdir()] == [".python"] and (site / ".python").read_text() == here
    (site / "kept").mkdir()
    worker._keep_site_for_this_python(site)
    assert (site / "kept").exists()
    (site / ".python").unlink()  # filled before the marker existed: that was always 3.13
    worker._keep_site_for_this_python(site)
    assert (site / "kept").exists() == (here == "3.13")


def test_pandas_functions_are_told_apart(ex):
    """Each function given to a .pn method is its own work: timed, checked and kept on the Mac by itself."""
    from pocketnode.executor import _fn_identity
    from pocketnode.integrations import pandas as pnp
    import pandas as pd
    df = pd.DataFrame({"g": [1, 1, 2], "x": [1.0, 2.0, 3.0]})

    def f(d):
        return d.x.sum()

    def g(d):
        return d.x.max()

    key = lambda w, fn: _fn_identity(w, (df, "g", fn) if w is pnp._apply_groups else (df, fn))[0]  # noqa: E731
    assert key(pnp._apply_groups, f) != key(pnp._apply_groups, g)
    assert key(pnp._call, f) != key(pnp._apply_rows, f)
    assert key(pnp._apply_groups, "mean") != key(pnp._apply_groups, "sum")
    assert "f (" in _fn_identity(pnp._apply_groups, (df, "g", f))[1]


def test_pandas_transform_keeps_rows_in_place(ex):
    import numpy as np
    import pandas as pd
    df = pd.DataFrame({"g": [2, 1, 2, 1, 3, 3, 1], "x": [1.0, 2, 3, 4, 5, 6, 7]}, index=[0, 0, 1, 1, 0, 5, 5])
    want = df.groupby("g").transform("mean")
    got = df.pn.groupby("g", executor=ex, npartitions=3).transform("mean")
    assert got.equals(want), (got, want)
    df2 = pd.DataFrame({"g": [1.0, np.nan, 2.0, 1.0], "x": [1.0, 2, 3, 4]})
    want2 = df2.groupby("g").transform("sum")
    got2 = df2.pn.groupby("g", executor=ex, npartitions=2).transform("sum")
    assert got2.equals(want2), (got2, want2)


def test_current_connects_again_after_the_executor_was_shut_down(monkeypatch):
    monkeypatch.setattr(pn, "_current", None)
    with pn.connect(mac_workers=1, phone=False, notes=False) as e:
        assert pn.current() is e
    again = pn.current()  # leaving the block shut `e` down; work after it gets a live executor
    try:
        assert again is not e
        assert again.submit(abs, -3).result(timeout=30) == 3
    finally:
        again.shutdown(wait=False)


def test_work_is_cut_for_every_worker_even_before_they_have_connected():
    from pocketnode.integrations.pandas import _nparts
    e = pn.connect(mac_workers=3, phone=False, notes=False)
    try:
        assert e.total_slots() == 3 and _nparts(e, None, 1000) == 6  # asked at once, while the workers start
        assert e.wait_for("mac", 30) and e.submit(abs, -1).result(timeout=30) == 1
        assert e.total_slots() == 3
    finally:
        e.shutdown(wait=False)
