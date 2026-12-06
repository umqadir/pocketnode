"""Give coding agents the pocketnode skill.

The skill is one folder (`skills/pocketnode`, an Agent Skills `SKILL.md`). Each
agent reads skills from a folder of its own in the user's home, so installing is
a copy into the folder of every agent this Mac has.
"""
from __future__ import annotations

import shutil
from pathlib import Path

SKILL = Path(__file__).resolve().parent.parent / "skills" / "pocketnode"

# (agent, folders whose presence shows it is installed, its skills folder), all under the home folder.
# The folders are each agent's documented user-level skills location.
AGENTS = [
    ("Claude Code", [".claude"], ".claude/skills"),
    ("Codex and other agents that read ~/.agents", [".agents", ".codex"], ".agents/skills"),
    ("Cursor", [".cursor"], ".cursor/skills"),
    ("Gemini CLI", [".gemini"], ".gemini/skills"),
    ("GitHub Copilot", [".copilot"], ".copilot/skills"),
    ("OpenCode", [".config/opencode"], ".config/opencode/skills"),
]


def _copy(folder: Path) -> Path:
    dest = folder / SKILL.name
    shutil.copytree(SKILL, dest, dirs_exist_ok=True)
    return dest / "SKILL.md"


def install(folder: str | Path | None = None, home: Path | None = None) -> list[tuple[str, Path]]:
    """Copy the skill into `folder`, or into the skills folder of every agent found
    in the home folder. Returns (agent, path of the installed SKILL.md) for each copy."""
    if folder is not None:
        return [("", _copy(Path(folder).expanduser()))]
    home = home or Path.home()
    return [(agent, _copy(home / skills)) for agent, signs, skills in AGENTS
            if any((home / s).is_dir() for s in signs)]


def refresh(home: Path | None = None) -> list[Path]:
    """Bring copies that are already installed up to date with this version of pocketnode."""
    home = home or Path.home()
    return [_copy(home / skills) for _, _, skills in AGENTS
            if (home / skills / SKILL.name / "SKILL.md").is_file()]
