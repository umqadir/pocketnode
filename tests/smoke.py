"""Run against a built wheel or source archive, outside the source tree:

    uv run --isolated --no-project --with dist/pocketnode-*.whl tests/smoke.py

It passes when the installed package imports, the files that are not Python came
along (the phone app's sources, the agent skill), the command line answers, and a
few tasks run on Mac workers. The release workflow runs it before publishing.
"""
import importlib.metadata
import pathlib
import sys

import pocketnode as pn

root = pathlib.Path(pn.__file__).parent
assert pathlib.Path.cwd() / "src" not in root.parents, f"imported the source tree, not the built package: {root}"
assert pn.__version__ == importlib.metadata.version("pocketnode"), pn.__version__
for rel in ("py.typed", "skills/pocketnode/SKILL.md", "ios/project.yml", "ios/App", "ios/scripts"):
    assert (root / rel).exists(), f"missing from the package: {rel}"

from pocketnode import cli  # noqa: E402

try:
    cli.main(["--version"])
except SystemExit as e:
    assert e.code == 0, e.code

ex = pn.connect(mac_workers=2, phone=False, notes=False)
try:
    assert list(ex.map(pow, range(8), [2] * 8)) == [i * i for i in range(8)]
finally:
    ex.shutdown(wait=False)
print(f"pocketnode {pn.__version__} from {root}: ok", file=sys.stderr)
