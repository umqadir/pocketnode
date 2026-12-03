import os

import pytest

# Progress lines go to the terminal running the tests; keep the suite's output as it was.
# (tests/test_progress.py turns them on for the reporters it checks.)
os.environ["POCKETNODE_QUIET"] = "1"
# Nothing the tests learn or save goes into the real ~/.pocketnode.
import tempfile  # noqa: E402

os.environ.setdefault("POCKETNODE_HOME", tempfile.mkdtemp(prefix="pn-test-home-"))


# PyYAML is the tests' small compiled package. On a Python it has no binary wheel for yet
# it installs as pure Python, and the tests that add a compiled package have nothing to add.
_NEED_COMPILED_YAML = {
    "test_add_compiled_package_to_running_phone", "test_missing_package_is_added_automatically",
    "test_pure_means_no_compiled_code_underneath", "test_hot_estimate_uses_measured_rate",
    "test_table_status_from_the_phone", "test_add_and_remove_on_running_phone",
    "test_select_applies_the_difference", "test_stager_reports_increasing_counts",
    "test_simulated_store_phone_end_to_end",
}


def pytest_collection_modifyitems(items):
    try:
        import yaml
        compiled = bool(yaml.__with_libyaml__)
    except ImportError:
        compiled = False
    if not compiled:
        skip = pytest.mark.skip(reason="PyYAML has no compiled wheel for this Python")
        for item in items:
            if item.name in _NEED_COMPILED_YAML:
                item.add_marker(skip)
