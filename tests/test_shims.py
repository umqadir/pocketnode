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
