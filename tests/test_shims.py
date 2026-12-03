"""Shims for symbols a macOS binary imports and iOS doesn't export."""

from __future__ import annotations

import shutil
import subprocess

import pytest

from pocketnode.provision import shims

ACCELERATE = "/System/Library/Frameworks/Accelerate.framework/Versions/A/Accelerate"


def _ios_sdk() -> bool:
    if shutil.which("xcrun") is None:
        return False
    try:
        import yaml  # noqa: F401
    except ImportError:
        return False
    return subprocess.run(["xcrun", "--sdk", "iphoneos", "--show-sdk-path"], capture_output=True).returncode == 0


needs_sdk = pytest.mark.skipif(not _ios_sdk(), reason="needs the iOS SDK and PyYAML")


@needs_sdk
def test_blas_name_without_the_fortran_underscore():
    # scipy 1.18's SuperLU imports `dgemm`; macOS exports it beside `dgemm_`, iOS exports only `dgemm_`.
    from pocketnode.provision import symcheck
    symcheck.use_sdk("iphoneos")
    code = shims.implementation("_dgemm", ACCELERATE)
    assert code and "b _dgemm_" in code
    assert shims.can_shim(["_dgemm", "_caxpy", "_idamax", "_dcabs1_"], ACCELERATE)
    assert shims.implementation("_not_a_blas_routine", ACCELERATE) is None
    assert shims.implementation("_dgemm", "/usr/lib/libSystem.B.dylib") is None


@needs_sdk
def test_blas_shim_builds(tmp_path):
    from pocketnode.provision import symcheck
    symcheck.use_sdk("iphoneos")
    name = shims.build(ACCELERATE, ["_dgemm", "_dcabs1_"], "iphoneos", "17.0", tmp_path)
    exported = subprocess.run(["nm", "-gU", str(tmp_path / f"{name}.framework" / name)],
                              capture_output=True, text=True, check=True).stdout
    assert " _dgemm\n" in exported and " _dcabs1_\n" in exported


@needs_sdk
def test_gpu_core_count_override_builds(tmp_path):
    # torch 2.12+ reads "gpu-core-count" from the IORegistry unchecked; an iOS app gets null there.
    iokit = "/System/Library/Frameworks/IOKit.framework/Versions/A/IOKit"
    sym = "_IORegistryEntryCreateCFProperty"
    assert sym in shims.OVERRIDES and "gpu-core-count" in shims.implementation(sym, iokit)
    name = shims.build(iokit, [sym], "iphoneos", "17.0", tmp_path)
    exported = subprocess.run(["nm", "-gU", str(tmp_path / f"{name}.framework" / name)],
                              capture_output=True, text=True, check=True).stdout
    assert f" {sym}\n" in exported


@needs_sdk
def test_an_overridden_symbol_is_reported_when_imported(tmp_path):
    from pocketnode.provision import symcheck
    symcheck.use_sdk("iphoneos")
    src = tmp_path / "t.c"
    src.write_text("extern void *IORegistryEntryCreateCFProperty(unsigned, void *, void *, unsigned);\n"
                   "void *f(void) { return IORegistryEntryCreateCFProperty(0, 0, 0, 0); }\n")
    lib = tmp_path / "libt.dylib"
    subprocess.run(["xcrun", "--sdk", "macosx", "clang", "-arch", "arm64", "-dynamiclib", "-framework", "IOKit",
                    str(src), "-o", str(lib)], check=True, capture_output=True)
    r = symcheck.analyze(str(lib), watch=shims.OVERRIDES)
    assert [s for s, _ in r["watched"]] == ["_IORegistryEntryCreateCFProperty"]
    assert symcheck.analyze(str(lib))["watched"] == []
