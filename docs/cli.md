# CLI Reference

pocketnode installs a single command-line entry point: `pocketnode`.

`pocketnode --version` prints the installed version.

## Commands

### `pocketnode setup`

Guided first-time setup: checks Mac/Python/Xcode/iOS prerequisites, lets you choose the compiled packages to build into the app, builds and signs the iOS app, installs and launches it on the phone, runs a quick acceptance check comparing phone vs. Mac results, and, if that passes, copies the coding-agent skill to each coding agent found in your home folder. Re-running `pocketnode setup` is safe: finished steps pass straight through and the app is rebuilt incrementally.

Before the build, every interactive run shows a checklist of this environment's compiled packages. On a first run the data-science packages the environment has are pre-checked (numpy, pandas, scipy, scikit-learn, statsmodels, pyarrow, polars, duckdb, matplotlib, torch and mlx, plus the compiled packages they depend on); on later runs, what the app has now. With `--yes`, or with no terminal, the pre-checked set is used without showing the checklist. MLX and PyTorch, when installed in the environment, are built in this way, with their iOS GPU shaders compiled by Xcode's Metal toolchain (setup offers to download it); there is no separate step for them. A package left out is added the first time your code needs it.

```bash
pocketnode setup [options]
```

| Flag | Description |
|---|---|
| `--sim` | Set up against the iOS Simulator instead of a physical iPhone (no phone or Apple ID required). |
| `-y`, `--yes` | Download missing components and take the pre-checked packages without asking. |
| `--team TEAM_ID` | Select a specific Apple development team ID when Xcode has multiple teams. |
| `--bundle-id ID` | Override the iOS bundle identifier (default: derived from the team). |
| `--no-skill` | Don't copy the coding-agent skill. |

---

### `pocketnode status`

Connects to the phone and prints connected nodes, hardware model, Python version, core layout, installed package count, and cache size.

```bash
pocketnode status [--address HOST:PORT] [--wait SECONDS]
```

`--address` connects to `host:port` instead of USB (for example `127.0.0.1:7151` for the simulator); `--wait` is how many seconds to wait for the phone (default 20). `check`, `bench` and `experiments` take the same two flags.

---

### `pocketnode check`

Runs the end-to-end feature suite against the phone and prints `PASS`, `FAIL` or `SKIP` per check, validating outputs against the same function run on the Mac. An item is skipped when a package it needs is missing. Exits with status 1 if anything failed.

```bash
pocketnode check [--quick] [--address HOST:PORT] [--wait SECONDS]
```

| Flag | Description |
|---|---|
| `--quick` | Use smaller inputs and skip `GridSearchCV`. |

---

### `pocketnode bench`

Measures link latency and throughput, then runs the same work on the phone and on one Mac worker (a pure-Python loop, single-thread and all-thread matrix multiplies, a scikit-learn fit, a PyTorch training step, and MLX on the GPU). Results are printed as JSON and saved under `~/.pocketnode/experiments/`.

```bash
pocketnode bench [--address HOST:PORT] [--wait SECONDS]
```

---

### `pocketnode packages`

Inspects or modifies compiled packages on the phone (pure-Python packages are imported on demand from the Mac and do not require management).

```bash
pocketnode packages [list|select|add|remove|always-mac] [NAME...] [options]
```

| Subcommand | Description |
|---|---|
| `list` *(default)* | Compare compiled packages in the current Mac environment against what is installed on the phone. |
| `select` | Open an interactive terminal checklist to add/remove compiled packages. |
| `add NAME...` | Hot-install one or more compiled packages onto the running phone app (no restart, unless an older version was already loaded). With no phone reachable it rebuilds the app with them instead. |
| `remove NAME...` | Remove compiled packages added at runtime from the phone. Packages that are part of the app build need `--bundle`. |
| `always-mac NAME...` | Mark packages so pocketnode never auto-adds them to the phone. |

| Flag | Description |
|---|---|
| `-y`, `--yes` | Don't ask before rebuilding the app. |
| `--when-idle` | When rebuilding the app, wait until the phone has no running tasks first. |
| `--bundle` | Rebuild and reinstall the iOS app with the package changes baked into the bundle instead of hot-installing. |
| `--sim` | Rebuild for the iOS Simulator. |
| `--fast` | Skip static iOS symbol compatibility checks when listing. |

---

### `pocketnode app`

Builds, installs, or launches the iOS worker app directly (also used to renew a free Apple ID's 7-day signing profile).

```bash
pocketnode app <build|install|launch> [options]
```

`install` also brings any copies of the coding-agent skill that agents already have up to date with this version, and, on an iPhone, compares the phone's freshly installed packages with the Mac's (exiting with status 1 if any comparison fails).

| Flag | Description |
|---|---|
| `--sim` | Build/install for the iOS Simulator. |
| `--team TEAM_ID` | Apple development team ID. |
| `--bundle-id ID` | Custom bundle identifier. |
| `--device ID` | Target simulator name/UDID or iPhone UDID. |
| `--port PORT` | Listening port when installing on a simulator (default `7151`). |
| `--no-stage` | Reuse previously staged packages without re-staging. |
| `--wifi` / `--no-wifi` | Allow connections over the local network in addition to USB (default: USB only). |
| `--torch-mps` / `--no-torch-mps` | Enable or disable PyTorch's Metal GPU (`mps`) backend on the phone (default: enabled, unless the bundled torch couldn't get its iOS shaders; always off in the simulator). |

---

### `pocketnode skill`

Installs or updates the [Agent Skills](https://agentskills.io) file (`SKILL.md`) so coding agents know when and how to use pocketnode. This is the same step `pocketnode setup` ends with, run on its own.

```bash
pocketnode skill [--dir DIR]
```

By default, copies the skill into the skills folder of every supported agent found in your home folder (Claude Code, Codex and other agents that read `~/.agents/skills`, Cursor, Gemini CLI, GitHub Copilot, and OpenCode). Pass `--dir PATH` (for example `--dir .claude/skills`) to install into a single directory instead. Exits with status 1 if no agent is found.

---

### `pocketnode experiments`

Runs device characterization experiments (loading native code signed after install, link speed, memory ceiling, background throttling, sustained thermal load). Results are saved under `~/.pocketnode/experiments/`.

```bash
pocketnode experiments [--only dlopen link memory background thermal] [--background-s 120] [--thermal-s 600]
```

---

### `pocketnode worker`

Starts a standalone pocketnode worker process on the current machine (used internally by the phone app, local Mac worker pool, and simulator stand-in).

---

## Configuration & local files

By default, pocketnode stores its state under `~/.pocketnode` (override with the `POCKETNODE_HOME` environment variable):

| Path | Contents |
|---|---|
| `~/.pocketnode/app.json` | Saved build settings (team ID, bundle ID, Wi-Fi and torch-MPS flags, packages built into the app, `always-mac` packages, signing expiration). |
| `~/.pocketnode/token` | This Mac's pairing token, baked into each app build. |
| `~/.pocketnode/ios/` | Generated Xcode project and build products for the iOS app. |
| `~/.pocketnode/build/` | Packages staged (retagged for iOS) for the app build. |
| `~/.pocketnode/cache/` | Downloaded Python-Apple-support and XcodeGen, compiled Metal shader libraries, and PyTorch / MLX source checkouts. |
| `~/.pocketnode/check-cache.json` | Cached static iOS compatibility results for installed packages. |
| `~/.pocketnode/misses.json` | Record of compiled packages requested by tasks that were missing on the phone. |
| `~/.pocketnode/pair.json` | Measured per-phone speed relative to this Mac and link bandwidth, reused by the scheduler in later sessions. |
| `~/.pocketnode/experiments/` | Saved results of `pocketnode bench` and `pocketnode experiments`. |
