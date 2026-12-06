# Research notes (appended as research threads finish)

Labels: [C] confirmed from a primary source or the source code; [I] inferred.

## PyTorch / ML on iOS — finished Nov 2, 2026

### Full eager `torch` on iOS
- [C] No iOS wheels on PyPI; the tags are macOS, manylinux and Windows only. https://pypi.org/simple/torch/
- [C] BeeWare's iOS index has numpy, pandas, pillow and others, but no torch. https://pypi.anaconda.org/beeware/simple/
- [C] Chaquopy's Android torch stopped at 1.8.1.
- [C] I found no Pyto, a-Shell or Pythonista torch. Code signing of every compiled module is cited as the blocker: https://omz-software.com/forum/archive/7038_understanding-the-workload-to-have-pytonista-can-support-torch-and-cv2.html
- [C] In pytorch main `CMakeLists.txt`, an IOS build sets `INTERN_BUILD_MOBILE`. That forces `BUILD_PYTHON OFF`, `NO_API ON`, and turns autograd off unless `BUILD_MOBILE_AUTOGRAD` is set. https://raw.githubusercontent.com/pytorch/pytorch/main/CMakeLists.txt
- [C] `scripts/build_ios.sh` and `cmake/iOS.cmake` exist at v2.8.0 and are gone at v2.9.0 and main.
- [C] PyTorch Mobile / LibTorch-Lite is in maintenance mode, and ExecuTorch is its successor. https://discuss.pytorch.org/t/pytorch-mobile-current-status/192040
- [C] MPS is macOS-only (it needs macOS 15+). https://docs.pytorch.org/docs/2.15/notes/mps.html
- [I] Eager torch needs no JIT: ATen is ahead-of-time compiled, and the TorchScript interpreter is just an interpreter. `torch.compile`/Inductor needs a C++ compiler, so it is out. A custom cross-build means patching around `INTERN_BUILD_MOBILE`: a multi-week effort, CPU only.

### ExecuTorch
- [C] Latest is v1.5.1 (23 Sep 2026). https://github.com/pytorch/executorch/releases
- [C] iOS 17+, SwiftPM/xcframework. https://docs.pytorch.org/executorch/stable/using-executorch-ios.html
  - Products: `executorch`, `executorch_llm`, `backend_xnnpack`, `backend_coreml`, `backend_mlx`, `kernels_optimized`, `kernels_quantized`, `kernels_torchao`.
- [C] The MPS delegate is deprecated (since 1.2). The Metal backend is experimental.
- [C] The MLX delegate is experimental: about 90 ATen ops, transformer-inference focused, dynamic shapes supported.
  - Blog: https://pytorch.org/blog/running-pytorch-models-on-apple-silicon-gpus-with-the-executorch-mlx-delegate/
  - Docs (shipped for iOS, but device runs aren't covered by CI): https://docs.pytorch.org/executorch/stable/backends/mlx/mlx-overview.html
- [C] Training is experimental. https://raw.githubusercontent.com/pytorch/executorch/main/extension/training/README.md
  - `_export_forward_backward` captures the joint graph; the loss must be the first output.
  - SGD and AdamW only. Delegate integration is work in progress, so training is CPU only.
  - On iOS it goes through the C++ `extension/training` API.
- [C] Python bindings: `executorch.extension.pybindings._C`, plus `extension.training`. They can run without torch (`EXECUTORCH_PYBINDINGS_TENSOR_OUTPUT=executorch`). [I] An iOS build of the bindings is realistic; none is published.
- [C/I] What `torch.export` can capture:
  - Static graphs; dynamic dims via `torch.export.Dim`.
  - A Python `if` on tensor values must become `torch.cond`.
  - Data-dependent shapes need unbacked symints or `torch._check`.

### torch → MLX translation
- [C] The ExecuTorch MLX delegate is the only maintained converter, inference only. https://raw.githubusercontent.com/pytorch/executorch/main/backends/mlx/README.md
- [C] SynapticSage/torch2mlx: early stage, about 80 ops. https://github.com/SynapticSage/torch2mlx
- [C] LucasSte/MlxTorch: an experimental fork; many ops unimplemented; not iOS. https://github.com/LucasSte/MlxTorch

### MLX on iOS
- [C] MLX Swift runs on iPhone. The official examples include MNIST training, LLMs and Stable Diffusion, and they use the increased-memory-limit entitlement. https://github.com/ml-explore/mlx-swift
- [C] mlx-c is the C API. https://github.com/ml-explore/mlx-c
- [C] No MLX Python iOS wheels. The issue was opened 2026-06-12; a maintainer says the build system "appears able". https://upd.dev/ml-explore/mlx/issues/3665
- [C] Latest MLX is v0.32.4.
- [C] `is_nax_available()` requires iOS/macOS 26.2+ and phone GPU generation ≥18. https://raw.githubusercontent.com/ml-explore/mlx/main/mlx/backend/metal/device.cpp
- [I] The A20 Pro gets NAX matmul paths.
- [C] Metal kernels are precompiled in the metallib. Runtime Metal source compilation (custom kernels, `mx.compile`) is allowed on iOS. CPU `compile` needs a C++ compiler, so it falls back.

### Core ML
- [C] coremltools 9.0 converts from `torch.jit.trace`, or from `torch.export` (beta, about 70% op coverage). https://apple.github.io/coremltools/docs-guides/source/model-exporting.html
- [C] `MLModel.compileModel(at:)` works on iOS 11+. https://developer.apple.com/documentation/coreml/mlmodel/compilemodel(at:)-6442s.md
  - Alternative: compile on the Mac with `xcrun coremlcompiler`.
- [C] On-device training only via `MLUpdateTask` on legacy updatable NeuralNetwork models. https://apple.github.io/coremltools/docs-guides/source/updatable-model-examples.html

## iOS execution model — finished Nov 2, 2026 (local session)

Device facts read from this Mac: the phone is iPhone19,2 on **iOS 27.2** (24B119), paired; Xcode 27.1 with the iPhoneOS 27.1 SDK.

### Loading code signed after install (decides HANDOFF §3's unknown)
- [C] LiveContainer does it on stock iOS 15–26.x and on iOS 27 since Sept/Oct 2026. It writes a dylib to its container, signs it on the device (zsign with the .p12 of the certificate that signed the host), checks it with `fcntl(F_ADDFILESIGS_RETURN)` / `F_CHECK_LV`, then `dlopen`s it. Requirements in its error strings: a development-signed host, and the same certificate and team ID. Free and paid certificates both work. https://github.com/LiveContainer/LiveContainer (`LCUtils.m`, `LCMachOUtils.m`)
- [C] InjectionNext signs with Mac `codesign` and `dlopen`s from tmp, and gets `code signature invalid (errno=1)` on iOS 26.3 (A15, TXM). Unresolved. https://github.com/johnno1962/InjectionNext/issues/81
- [C] Apple DTS: `dlopen` only supports libraries built into the OS or embedded in the app. https://developer.apple.com/forums/thread/773210
- [I] It probably works with the right signer. The device test must try Mac `codesign`, `rcodesign`, and on-device signing with the .p12, each with `F_ADDFILESIGS_RETURN` + `F_CHECK_LV` logging.

### JIT
- [C] On TXM devices JIT is possible only through a debugger handshake (`brk #0xf00d`, debugger maps RX). StikDebug-style, works on iOS 26/27. [I] Not idiomatic for numba/llvmlite; route JIT code to the Mac.

### Background execution
- [C] BGContinuedProcessingTask (iOS 26): must start from a user action in the foreground. A Live Activity shows progress and the user can cancel. CPU-heavy work is allowed. Progress must update roughly every 30 s or the task is marked stalled. No documented duration. The GPU entitlement isn't available on iPhone. https://developer.apple.com/documentation/backgroundtasks/performing-long-running-tasks-on-ios-and-ipados, https://developer.apple.com/forums/thread/805554, https://developer.apple.com/forums/thread/807957
- [C] Audio background mode keeps an app alive, but the CPU monitor kills background apps over about 80% CPU over 60 s (EXC_RESOURCE CPU_FATAL). So silent audio plus multi-core compute will be killed.
- [C] An attached debugger prevents suspension and disables most watchdogs (DTS). https://developer.apple.com/forums/thread/796528
- [C] `beginBackgroundTask` gives about 30 s in total. Use it only to checkpoint and tell the Mac.
- [I] Plan: while cabled, the Mac attaches a debugger (no suspension); otherwise run a BGContinuedProcessingTask started from a tap; otherwise pause/resume.

### Memory
- [C] `increased-memory-limit`: about 6144 MB measured on a 12 GB iPhone 17 Pro Max; `increased-debugging-memory-limit` adds about 0.5 GB (one forum report). Free accounts appear able to get increased-memory-limit, but not extended-virtual-addressing or the debugging limit. https://developer.apple.com/forums/thread/834805, https://developer.apple.com/help/account/reference/supported-capabilities-ios
- The default limit without the entitlement is unpublished; measure it.

### Processes and threads
- [C] No fork/spawn. [C] LiveContainer starts extra processes as app extensions through private NSExtension calls. [I] Worth testing later as a way to get more GILs (each costs an App ID).
- [I] The thread limit (1024–2560) is not a real constraint.

### USB transport
- [C] usbmux protocol confirmed (pymobiledevice3 `usbmux.py`). The pure-Python client in `src/pocketnode/usbmux.py` lists devices against this Mac's usbmuxd.
- [C] No published raw usbmux throughput figure. AFC through pymobiledevice3 measured about 85 MB/s down and 25 MB/s up. iPhone over USB 3 peaks at about 215 MB/s. **The cable in the box is USB 2 (480 Mb/s).**
- [C] Backburner reaches the app's own TCP listener directly over the USB network interface (CDC-NCM, link-local 169.254/16), not through usbmux: about 1 ms round trip. [I] Probably faster than usbmux; benchmark both.
- [C] `devicectl device process launch` (with `-e` env JSON, `--console`, `--start-stopped`), `devicectl device install app` and `devicectl device copy to --domain-type appDataContainer` all work headlessly.

### Free Apple ID signing
- [C] Free accounts: 7-day profiles, 10 App IDs per 7 days, 3 apps per device. They get Background Modes and App Groups. `xcodebuild -allowProvisioningUpdates -allowProvisioningDeviceRegistration` works once the account is in Xcode. https://developer.apple.com/support/compare-memberships/
- [I] Reinstalling over an existing app keeps its data container, so cached data survives a reinstall; only the process restarts.

## Python-on-iOS ecosystem — finished Nov 2, 2026

- [C] CPython iOS support: 3.13 (`iOS/`), 3.14 (`Apple/`), 3.15+ (`Platforms/Apple/`). Official python.org iOS XCframeworks start at **3.15**. BeeWare Python-Apple-support ships 3.13-b18 (3.13.18) and 3.14-b14. Layout: `Python.xcframework/{ios-arm64, ios-arm64_x86_64-simulator}`, plus `build/utils.sh` with `install_python`, which moves every `.so` into `Frameworks/<dotted.name>.framework` and leaves a `.fwork` pointer behind. https://docs.python.org/3.15/using/ios.html
- [C] **No free-threaded iOS build exists** (cibuildwheel: "Free threading builds aren't available for iOS (yet)").
- [C] **iOS wheels exist only for numpy, pillow and cryptography.** BeeWare has numpy 2.5.2.post1, 2.5.0.post1 and 2.3.5.post1 for cp313/cp314 (2.5.x also cp315), and pandas only 1.5.3 (≤cp312). Nothing on PyPI or BeeWare for scipy, scikit-learn, pyarrow, polars, statsmodels, lightgbm, xgboost, msgpack, psutil, numexpr or bottleneck.
- [C] The BeeWare numpy uses Accelerate. The `ios_17_0` wheel uses NEWLAPACK ILP64 symbols and is the one iOS 27 picks.
- [C] scipy 1.18 is almost Fortran-free (6 ODRPACK files; experimental `_without-fortran`); main has none. scipy 1.16 (the Mac's version) still has much more Fortran.
- [C] cibuildwheel 4.3.5 builds `cp313/314/315-ios_*`, runs tests in the simulator testbed, and rejects uv as the build frontend. maturin has initial iOS support.
- [C] rubicon-objc 0.5.7 works on iOS.
- [C] Briefcase notes that stray `.a` files in wheels must be removed.

## Retagging macOS binaries, hardware, prior art — finished Nov 2, 2026

### Retagging (HANDOFF §5 option 2)
- [C] iOS dyld refuses a macOS-platform Mach-O: `incompatible platform (have 'macOS', need 'iOS')` (dyld-1378 `UnsafeHeader.cpp`). dyld does **not** enforce `minos`.
- [C] A plain-arm64 iOS process accepts arm64 and arm64e dylibs. **The host app must stay plain arm64** (no arm64e / Enhanced Security), because macOS wheels are arm64.
- [C] Pipeline, tested on numpy and the 216 MB `libtorch_cpu.dylib`:
  1. `install_name_tool -change` system framework paths from `X.framework/Versions/A/X` to `X.framework/X`.
  2. `xcrun vtool -set-build-version ios 17.0 27.1 -replace`.
  3. Re-sign.
  4. Rename `cpython-313-darwin.so` to `cpython-313-iphoneos.so`.
- [C] Static check against the iOS 27.1 SDK `.tbd` stubs (a prototype of what became `provision/symcheck.py`): 981 of 1,047 Mach-O files and 62 of 88 packages in the Mac's global env are clean.
  - Clean: **numpy, pandas, scikit-learn, statsmodels, torch, skimage, duckdb, pydantic_core, tokenizers, lxml, cryptography, mlx, numba, llvmlite**.
  - Failures:
    - scipy: its bundled `libgcc_s` imports `pthread_jit_write_protect_np`, and `cython_blas` imports `dcabs1_` from Accelerate.
    - pyarrow: Keychain APIs.
    - polars: AppKit.
    - cffi: `/usr/lib/libffi.dylib`.
- [C] macOS extensions link with `-undefined dynamic_lookup`. dyld's flat lookup searches every loaded image, so `Py*` symbols resolve against the embedded Python.framework if the minor version matches.
- [C] Known Python-level breakage on iOS: torch's `_load_global_deps` picks `.so` vs `.dylib` from `platform.system()=="Darwin"`; psutil raises on non-darwin.
- [I] MLX's metallib is built for macOS and probably needs an iOS one.

### Hardware

| | iPhone 18 Pro (A20 Pro) | MacBook Air M4 |
|---|---|---|
| CPU | 2 super + 4 efficiency cores, ~4.93 GHz | 4P + 6E |
| GB6 single / multi | ~4,720 / ~12,700 | ~3,750 / ~15,000 |
| GPU cores | 7 | 10 |
| GB6 Metal | ~64,000 | ~54,000 |
| Neural Engine | 32-core | 16-core |
| Memory bandwidth | ~115 GB/s [I] | 120 GB/s |

- 3DMark stress stability: 18 Pro 62.8% vs 18 Pro Max 79.4%.
- USB 3 at 10 Gb/s only with a USB 3 cable.

### Prior art
- [C] Backburner (iPhone + Mac LLM split): raw TCP over the USB network interface (link-local), Noise tunnel over Wi-Fi, Guided Access to stay in the foreground, increased-memory-limit (~6 GB), AltStore 7-day refresh.
- [C] TVM `ios_rpc`: new modules can't be uploaded without a custom dyld that needs JIT (debugger), so they were bundled at build time.
- [C] exo: the $1,000 bounty for the Python node on iOS was closed unsolved (Pyto dependency problems; BeeWare judged buggy).


## Local session results — Nov 2, 2026 (Mac + iOS 27.1 simulator; device runs pending)

[M] = measured or verified here.

### Retagging works, and replaces most cross-compiling
- [M] With the pipeline below, the Mac's own installed binaries load and run in the iOS 27.1 simulator. Results match the Mac.

  | Package | What was checked |
  |---|---|
  | numpy 2.3.4 | Accelerate BLAS; SVD |
  | scipy 1.16.3 | Fortran-backed modules: odeint, L-BFGS-B, ARPACK |
  | scikit-learn 1.8.0 | random forest, logistic regression, GridSearchCV |
  | pandas 2.3.3 | groupby, timezones |
  | statsmodels 0.14.6 | OLS |
  | pyarrow 22 | Parquet round trip |
  | polars 1.40 | eager and lazy |
  | torch 2.11.0 | eager autograd, Adam, Conv2d; loss equals the Mac's to ~1e-8 |

  The full eager PyTorch port (HANDOFF §8) is therefore no longer blue sky.
- [M] Pipeline:
  1. Thin to arm64.
  2. `install_name_tool`: shallow framework paths, rewrite bundled-dylib references to `@rpath/<name>.framework`, add rpath `@executable_path/Frameworks`.
  3. `vtool -set-build-version ios|iossim 17.0 <sdk>`.
  4. Two binary patches, needed because iOS dyld is stricter than macOS for old binaries:
     - zero the file offset of zero-fill sections (`__thread_bss`): error "zero-fill section type, but offset field is not zero";
     - pad the LC_SYMTAB string pool to 8-byte alignment: error "mis-aligned LINKEDIT string pool" (sklearn's libomp).
  5. Wrap every Mach-O as `Frameworks/<dotted>.framework` with a `.fwork` pointer.
  6. Xcode signs.
- [M] Symbols iOS lacks are handled per kind:
  - scipy `libgcc_s` → `pthread_jit_write_protect_np`: shim (no-op).
  - `cython_blas` → `dcabs1_`: shim (implemented).
  - pyarrow/polars Security keychain functions: auto-stubbed to `errSecUnimplemented`, because the macOS headers declare them as returning OSStatus.
  - Frameworks iOS lacks entirely (polars → AppKit `NSPasteboardTypeString`): a generated stand-in defining exactly the imported symbols. Weak-linking the dylib alone is not enough: dyld still demanded the individual symbol.
- [M] Python-level gaps on iOS, fixed in `compat.py`:
  - no `_multiprocessing` or `_posixshmem`: an in-process SemLock built on thread semaphores, so multiprocessing's thread pools, locks and queues work;
  - joblib's default backend → threading at the real core count;
  - torch ctypes-loads its relocated dylibs: redirected through a map written at staging;
  - no USER/LOGNAME env (`getpass`);
  - threadpoolctl goes down the Linux path on `ios`.
- [M] Executables (`torch_shm_manager`) are replaced by placeholders. They can't run on iOS anyway.
- [M] The iOS 27 SDK requires the UIScene lifecycle, otherwise the app is refused at launch. Its CPython 3.13 `PyConfig` has no `use_system_logger`.
- [M] Static check over the Mac's 280-package environment: most compiled packages are clean or fixable.
  - Truly blocked, because they link plain dylibs iOS lacks: pysam and pyBigWig (libcurl), cffi's backend (libffi).
  - Partially blocked: pyproj and rasterio (libcurl modules only), pyobjc's AppKit parts.

### Consequences for the design
- Provisioning order changes from HANDOFF §5:
  1. **Retag the Mac's own build.** This guarantees identical versions, so the version check always passes.
  2. A published iOS wheel.
  3. Cross-compile.
  4. Mac-only.

  A published wheel is now second because only numpy, pillow and cryptography have one, at versions different from the Mac's.
- The router's version policy (`minor` by default) matters only for packages that weren't retagged.

### Plumbing measured in the simulator (not phone numbers)
- [M] The simulator shares the Mac's network stack and CPU. The link reaches 4.3 GB/s with a 0.23 ms round trip, so throughput and compute figures must come from the device.
- [M] GridSearchCV (24 fits × 3 folds) through `pn.parallel()` with 4 Mac workers plus the simulator app: identical best params and scores, 33.8 s → 7.5 s.

### Still to settle on the device
`pocketnode experiments` runs each of these:
- post-install `dlopen` (adhoc vs team signature);
- usbmux throughput with the cable;
- background survival after switching apps;
- the `os_proc_available_memory` ceiling with increased-memory-limit;
- sustained thermal behaviour;
- device dyld accepting retagged binaries (expected, since the simulator applies the same loader checks, but signature enforcement is device-only).

### Later in the same session
- [M] Parallel pure Python without processes: Python 3.13's isolated subinterpreters (`_interpreters`, each with its own GIL) exist in the iOS build. On the stand-in, six pure-Python tasks take 3.1× the time of one, i.e. they run in parallel, and the same holds in the iOS simulator. numpy can't load in subinterpreters, so tasks that use it stay in the main interpreter on threads (BLAS releases the GIL). In 3.13 the low-level queue module needs the test-only `test.support.interpreters`, and `exec`/`call` can't return values, so results come back over a pipe.
- [M] MLX:
  - The macOS metallib can't serve iOS, so the iOS metallib is compiled from the v0.31.1 kernel sources with the Metal toolchain (a separate 839 MB Xcode component), NAX kernels included: 125 MB.
  - `libmlx` imports `MTLCopyAllDevicesWithObserver` and `MTLRemoveDeviceObserver`, which iOS lacks; they're shimmed with the single-GPU meaning.
  - In the simulator, MLX segfaults because the virtual GPU has no `architecture.name`. GPU numbers wait for the device.
- [M] A bug in the static check: with chained-fixup binaries, `dyld_info` prints an index before each import (`0x0014 _sym (from Lib)`), which the original regex skipped. Those binaries passed unchecked until this was fixed.
- [M] Verification of each function's first phone result against the Mac (tolerance-aware, with a second Mac run to tell nondeterminism from real differences) is on by default for automatically placed work.

## Device results — Nov 24, 2026 (iPhone 18 Pro, iOS 27.2.1, free Apple ID, Xcode 27.1)

[M] = measured on the phone in this session. The Mac was busy with other jobs all session, so Mac-side timings from today are not a fair reference and are left out.

### Getting onto the device
- [M] A free personal team works end to end: `xcodebuild -allowProvisioningUpdates -allowProvisioningDeviceRegistration` creates the certificate, registers the phone and issues the profile, but only when the destination names the phone (`id=<udid>`); with a generic destination it stops at "Your team has no devices".
- [M] The team ID isn't visible in Xcode's UI or to the command line until Xcode has loaded the account's teams once (Settings › Apple Accounts › click the account). After that it is in Xcode's preferences (`IDEProvisioningTeamByIdentifier`), which `pocketnode app install` reads.
- [M] Developer Mode can't be armed from the Mac when the phone has a passcode (`devmodectl`: "Device has a passcode set"). It is a one-time toggle on the phone. The first launch also needs the developer trusted once in Settings › General › VPN & Device Management.
- [M] `com.apple.developer.kernel.increased-memory-limit` is granted to a free account. The app sees about 6.1 GB available (`os_proc_available_memory`) on the 12 GB phone, and a probe allocated 5.6 GB before stopping at its safety margin.
- [M] `devicectl device process launch` fails while the phone is locked. The app keeps the phone awake while it runs, but after a crash the phone locks itself and the Mac can't relaunch the app until it's unlocked.
- [M] usbmux reaches a listener bound to loopback only, so the app doesn't need to listen on any network interface for USB.
- [M] Build and install times: first signed build 279 s (signing 328 frameworks one at a time), install 41 s. With per-framework stamps and parallel signing a rebuild that only changes pocketnode itself takes 53–130 s and the install about 30 s.

### Retagged macOS binaries on the device
- [M] The Mac's own arm64 builds load and run on the phone after retagging, with results matching the Mac: numpy 2.3.4, pandas 2.3.3, scipy 1.16.3, scikit-learn 1.8.0, torch 2.11.0 (autograd, Adam), pyarrow 22, polars 1.40. The simulator had predicted this; device code-signing enforcement didn't change it.
- [M] One device-only failure: torch's Metal backend calls `-[MTLDevice isLowPower]` while choosing a GPU. That selector exists on macOS only, and on the phone the unrecognized selector aborts the app the first time autograd runs. (The simulator's Metal device answers it, so it never showed there.) The host app now adds `isLowPower`, `isHeadless` and `isRemovable` to the device class at startup.
- [M] torch's MPS backend is compiled in (`mps.is_built()` is true). It reports unavailable because the app answers "low power"; whether it works on the phone GPU when allowed is untested.

### Code signed after install loads (HANDOFF §3's decisive unknown)
- [M] A dylib written to the app's data container loads with `dlopen` if it is signed with the app's development certificate **and its signing identifier equals the app's bundle identifier**:
  `codesign -f -s "Apple Development: …" --identifier dev.pocketnode.app --timestamp=none lib.dylib`
- [M] What doesn't work: ad-hoc signing; the same certificate with the default identifier (the file name), with any other identifier (including the bundle ID plus a suffix), with SHA-1+SHA-256 digests, with the hardened-runtime flag, or with the app's entitlements attached. Entitlements make no difference either way. The error is always `code signature invalid … (errno=1)`. This is very likely what InjectionNext hit on iOS 26.3.
- [M] No on-device signing and no copy of the private key on the phone are needed (LiveContainer's approach), and no debugger.
- [M] A real package confirmed it: kiwisolver's C++ extension, retagged in place, signed that way, unzipped into `Library/Application Support/pocketnode/site` and imported as a plain `.so`. iOS CPython's import system accepts `.cpython-313-iphoneos.so`, `.abi3.so` and `.so` outside frameworks; wrapping extensions as frameworks is an App Store rule, not a loader requirement.
- Consequence: adding a compiled package doesn't need a rebuild or a restart. Packages added this way keep their normal layout, so the libraries they bundle keep finding each other.
- [M] Built and run on the phone (`pocketnode packages add`, and automatically when a task needs a missing package):
  - duckdb 1.5.0: 38 MB, 9.5 s in total, of which 1.5 s was sending. `select 6*7` then ran on the phone.
  - matplotlib 3.10.7 with pillow, fonttools and contourpy: 37 MB, 48 s in total (3.2 s sending; the rest was the static check, an AppKit stand-in for the macOS backend, and signing, on a busy Mac).
  - regex, added automatically: the first six tasks ran on the Mac at once, the package was on the phone 4.3 s later, and 25 of the next 40 tasks ran on the phone.
  - lxml also loads. Each result matched the Mac's.
- [M] The app's data container path changed between two installs of the app in this session, and packages added before still imported afterwards, so added files should never record absolute paths.

### Subinterpreters and PyTorch
- [M] Creating any subinterpreter makes `PyGILState_Check()` return true for the rest of the process (CPython sets `gilstate.check_enabled = 0`). PyTorch's autograd engine asserts that it is *not* true, so every `backward()` afterwards fails with "The autograd engine was called while holding the GIL".
- [M] Fix: subinterpreter work runs on its own threads that never do anything else, and the host app turns the check back on (it is accurate on every other thread). torch autograd and subinterpreter tasks then coexist.
- [M] numpy must never be imported in a subinterpreter. It doesn't refuse with ImportError: it raises `RuntimeError: CPU dispatcher tracer already initlized`, and after that numpy fails to import in the main interpreter too until the app restarts. Subinterpreters now refuse every third-party extension module before its loader runs, and such tasks go to the main interpreter.
- [M] Tasks in subinterpreters can be cancelled: a watcher thread inside the subinterpreter injects an exception into the task's thread (ctypes works there). Isolated subinterpreters refuse daemon threads, so the watcher is woken and joined at the end of every task.
- [M] Each new subinterpreter spent about 0.45 s importing pocketnode. The package now imports lazily (0.05 s) and the pool is created ahead of the first task.
- [M] On the phone (2 performance + 4 efficiency cores), six 20M-iteration pure-Python loops finish in 1.15 s against 0.59 s for one: 3.1× the throughput of a single core.

### Speed (phone only)
- [M] Pure Python: 25–36 M simple loop iterations per second on one core.
- [M] `float32` matrix multiply through Accelerate (numpy): about 2,000 GFLOPS; `float64`: about 500 GFLOPS. These are far above what NEON cores deliver, so Accelerate is using the chip's matrix extension. Limiting BLAS to one thread doesn't change the figure.
- [M] scikit-learn random forest (5,000 × 40, 100 trees, `n_jobs=-1`): 0.26 s. torch MLP training step (256 × 512 → 1024 → 10): 0.55–0.65 ms.
- [M] USB with the cable in use (480 Mb/s): 34 MB/s Mac to phone, round-trip latency 1.1–1.3 ms median. A 320 MB array took 9.0 s the first time and 0.05 s from the phone's cache after that.

### Leaving the app
- [M] Without a background task: the app is reported in the background within 2 s and throughput drops at once (923 → 53 GFLOPS on the same load). After about 33 s it is suspended. When the app comes back to the front, the same tasks continue and the USB connection is still open; nothing has to be re-sent.
- [M] With a continued-processing task (`BGContinuedProcessingTask`) the app is not suspended: it kept computing for the whole 100 s it was in the background, at 108 GFLOPS against 1,649 in front (about 1/15). The request can be submitted by the app itself with no tap, as long as the app is in front at that moment, so the worker asks when work arrives and gives it back after 30 idle seconds.
- [M] The handoff's "Keep computing in the background" button crashed the app: it submitted a continued-processing request whose handler had been registered for the wildcard identifier, which iOS never matches (`_handleSubmissionWithoutRegistrationForTaskRequest` throws). Handlers have to be registered for the exact identifier, just before submitting.

### GPU on the phone
- [M] MLX 0.31.1 works on the phone GPU. Added to the running app (150 MB with the iOS metallib; 139 s in total on a busy Mac, 10 s of it sending). `mx.metal.is_available()` is true, the device is "Apple A20 Pro GPU" (`applegpu_g19p`), recommended working set 8.6 GB. A 256×256 matmul matches numpy (max abs error 1.8e-4 in float32), and a small MLP trained with Adam goes from loss 28.5 to 0.0003. Half-precision matmul: 6.2 TFLOPS at 1024², 10.4 TFLOPS at 4096², so the neural-accelerator matmul kernels are in use.
- [M] The two macOS-only Metal calls MLX imports (`MTLCopyAllDevicesWithObserver`, `MTLRemoveDeviceObserver`) work through the generated shim on the device.
- [M] torch MPS works on the phone GPU. Three things were in the way:
  1. `-[MTLDevice isLowPower]` doesn't exist on iOS (the abort described above), and torch also requires `[device supportsFamily:MTLGPUFamilyMac2]`. The host app answers both for the phone's GPU.
  2. torch finds its own Metal shaders by walking the loaded images for a path containing `/libtorch_cpu.dylib` and reading that image's `__TEXT,metal_basic` section; if none matches it reads the main executable instead and fails with "Can't find metal library section metal_basic". In the app bundle the library is therefore wrapped as `libtorch_cpu.dylib.framework/libtorch_cpu.dylib`, the one framework whose name isn't derived from its module path.
  3. That section holds a metallib built for macOS (32.3 MB). The 33 shader files (`aten/src/ATen/native/mps` and `native/sparse/mps` at the matching tag, with `c10/metal`) are compiled for iOS the way torch's own build does (`-std=metal3.1`), linked, and written over the section in place. The section can't grow: other sections follow it in `__TEXT`. Built for iOS 17 the library is 258 KB too big with the current Metal compiler, so it is built for iOS 26 and compressed (`metal-strip --compress-sections=MODULE_LIST`): 30.7 MB, all 5,867 functions.
  - Before the shaders were replaced, 13 of 15 test cases failed; only cross-entropy and an embedding+LSTM pass, which go through MPSGraph alone, worked.
  - After: all 15 agree with the phone's CPU, relative error between 0 and 1e-6: elementwise maths, activations, reductions, cross-entropy, indexing and gather, sort/topk/cumsum, Cholesky and inverse, conv + batch norm + pooling, layer norm + multi-head attention, bilinear upsampling and grid_sample, embedding + LSTM, and training with SGD, Adam and AdamW plus a small conv net.
  - torch's Metal allocator takes its ceiling from the GPU's recommended working set (8.6 GB), above the app's memory allowance (about 6 GB), so the worker sets `PYTORCH_MPS_HIGH_WATERMARK_RATIO=0.5`. The low mark has to be set below it too, or torch refuses to allocate ("invalid low watermark ratio 1.4").
  - Not measured: speed against the phone's CPU on large models. The test cases are small, where the CPU wins.

### Wi-Fi
- [M] With the app built with `wifi` on, the phone accepts the Mac at its LAN address: tasks give correct results, 16 MB transferred in 0.7–1.2 s, round trip 20 ms median (USB: about 1 ms). iOS shows its local-network permission prompt the first time.

### Acceptance check and a listener fault
- [M] `pocketnode check` on the phone with the final build: 29 passed, 0 failed, 0 skipped (libraries against the Mac's results, guards, caching and pinning, placement overrides, verification, GridSearchCV split 10 phone / 4 Mac tasks, pandas accessor, Dask, the `%%phone` magic, torch and MLX on the GPU, two sessions sharing the phone).
- [M] Once during the session the app was running but refused every connection until it was restarted. The listener loop called `accept()` with no error handling, and a client that connects and resets immediately makes `accept()` fail (the Wi-Fi test had just ended that way), which would end the loop for good. Not reproduced on purpose. The loop now survives accept errors, the app restarts its listener if it ever returns, and the Mac starts the app afresh when two launches haven't made it answer.

### Not done on the device
- Sustained heat: skipped that day; measured on Nov 29 (below).
- A USB 3 cable. All USB numbers above are from a 480 Mb/s cable.

## App Store edition: feasibility — Nov 24, 2026

Question: can pocketnode be an app the App Store would accept? Rules were read from Apple's pages on this date, not from memory. Acceptance is only certain after Apple reviews a submission, and none was made (it needs a paid Apple Developer Program membership). "Possible" below means: no rule or technical fact was found that blocks it, and comparable apps are on the store now.

**Verdict: possible, as a reduced edition.** The store edition keeps the worker, the protocol and the Mac side. It loses everything that depends on native code the Mac prepares: running the Mac's own compiled packages, adding compiled packages after install, PyTorch (no iOS build of the Python package exists), and with it torch on the GPU. Compiled packages become a fixed set built for iOS and shipped in the reviewed bundle. The largest remaining risk is review of the core idea (code arriving from a computer), which Apple enforced more strictly in 2026.

### The rules
- [C] App Review Guideline 2.5.2: apps "may not ... download, install, or execute code which introduces or changes features or functionality of the app, including other apps." The exception is for "educational apps designed to teach, develop, or allow students to test executable code", which "must make the source code provided by the app completely viewable and editable by the user." https://developer.apple.com/app-store/review/guidelines/
- [C] Developer Program License Agreement 3.3.1(B): "an Application may not download or install executable code. Interpreted code may be downloaded to an Application but only so long as such code: (a) does not change the primary purpose of the Application by providing features or functionality that are inconsistent with the intended and advertised purpose of the Application (b) does not bypass signing, sandbox, or other security features of the OS; and (c) for Applications distributed on the App Store, does not create a store or storefront for other Applications." The clause was last revised on Oct 8, 2025. https://developer.apple.com/support/terms/apple-developer-program-license-agreement/ and https://developer.apple.com/news/?id=fnkpd51y
- [C] 3.3.1(A) and guideline 2.5.1: public (documented) APIs only.
- [C] 2.4.2: apps "should not rapidly drain battery, generate excessive heat, or put unnecessary strain on device resources", and may not run "unrelated background processes, such as cryptocurrency mining". 2.5.4: background services only for their intended purposes. 4.2.3(i): "Your app should work on its own without requiring installation of another app to function." 2.1 and "Before You Submit": reviewers need full access, including "any other hardware or resources that might be needed to review your app"; a built-in demo mode is the stated alternative to a demo account. 5.1.1(i): a privacy policy linked in the app and in the store listing.
- [C] Uploads must be "built with Xcode 26 or later using an SDK for iOS 26" (since April 28, 2026) and must declare approved reasons for required-reason APIs (since May 1, 2024). https://developer.apple.com/news/upcoming-requirements/
- [C] Required-reason API categories that CPython touches: file timestamps (`stat`, `fstat`, `lstat`, `getattrlist`; reason C617.1 for files in the app's container), system boot time (`mach_absolute_time`; 35F9.1, elapsed time may leave the device, boot time may not), disk space (`statfs`, `statvfs`; E174.1, "may not be sent off-device"). "For each executable or dynamic library in an app that uses a required reason API, the bundle that includes the executable or dynamic library needs to include a privacy manifest file." https://developer.apple.com/documentation/bundleresources/describing-use-of-required-reason-api
- [C] OpenSSL is on Apple's list of commonly used third-party SDKs that need a privacy manifest (and a signature when used as a binary dependency). The embedded Python links OpenSSL 3.5.9 statically into `_ssl` and `_hashlib`. https://developer.apple.com/support/third-party-SDK-requirements/
- [C] Export compliance: `ITSAppUsesNonExemptEncryption` is `NO` only if the app "including any third-party libraries it links against" uses no encryption or only exempt forms. Encryption "limited to that within the Apple operating system" needs no documentation; "an industry standard algorithm, not provided within the Apple operating system" needs a French encryption declaration if the app is sold in France. https://developer.apple.com/documentation/security/complying-with-encryption-export-regulations and https://developer.apple.com/help/app-store-connect/reference/export-compliance-documentation-for-encryption/
- [C] Continued processing: "your app needs to run the task only in response to someone's action, such as tapping a button." Progress must be reported; the system shows a Live Activity where the person can cancel. https://developer.apple.com/documentation/backgroundtasks/performing-long-running-tasks-on-ios-and-ipados
- [C] Local network privacy (TN3179): listening for and accepting incoming TCP connections does not need local-network permission; outgoing connections and Bonjour do. https://developer.apple.com/documentation/technotes/tn3179-understanding-local-network-privacy
- [C] `com.apple.developer.kernel.increased-memory-limit` is an ordinary capability ("Increased Memory Limit") with no stated distribution restriction. https://developer.apple.com/documentation/bundleresources/entitlements/com.apple.developer.kernel.increased-memory-limit
- [C] CPython's own iOS documentation: all binary modules must be dynamic libraries in frameworks in `Frameworks/`, one binary per framework, with `.fwork`/`.origin` markers, and the standard library is patched because Apple's "automated validation rules" reject some of its code. https://docs.python.org/3.13/using/ios.html

### Enforcement in 2026
- [C] March 2026: Apple blocked updates to Replit and Vibecode and removed Anything under 2.5.2, for running generated software inside the app. Apple's position as reported: no rule against such apps as a category, but they have to follow the longstanding guidelines; Replit was expected to pass once generated apps opened in an external browser. Replit said in May that the matter was resolved after four months without updates. https://www.macrumors.com/2026/03/18/apple-blocks-updates-for-vibe-coding-apps/ and https://macrumors.com/2026/03/30/apple-pulls-vibe-coding-app/
- [C] Expo Go, the closest structural match to pocketnode (a store app that runs JavaScript pushed from the developer's computer), has had no update approved since SDK 54. On May 4, 2026 Expo wrote that the SDK 55 build "is still waiting for approval" with no timeline, and called Expo Go "first and foremost an educational tool". Its documentation now says the App Store build "stops at SDK 54". No reason from Apple is public. https://expo.dev/changelog/expo-go-and-app-store-may-2026 and https://docs.expo.dev/troubleshooting/expo-go-version-mismatch
- [C] In the same period, apps where the person can see and edit the code kept being approved, including ones driven from a computer:
  - Codea 3.20 (Nov 11, 2026). Its "Air Code" feature ("code live from your PC using WiFi") lets VS Code on a computer connect to the app by address and port, or over USB through usbmuxd, and edit and run code there. 3.17 (May 2026) added a built-in MCP server for coding agents. https://apps.apple.com/us/app/codea/id439571171 and https://twolivesleft.github.io/codea-air-code/
  - a-Shell 2.4.0 (Nov 2026): Python, pip, a C compiler targeting WebAssembly, ssh and curl. It and iSH were told in Nov 2020 they broke 2.5.2, and Apple withdrew that for iSH. https://apps.apple.com/us/app/a-shell/id1473805438 and https://ish.app/app-store-removal
  - Juno 4.4.1 (Oct 27, 2026): Python 3.13 with NumPy 2.4.6, pandas 3.0, SciPy 1.18, scikit-learn 1.9, Polars, DuckDB, Matplotlib, XGBoost, LightGBM, MLX and more, and it installs "any pure Python package". https://apps.apple.com/us/app/juno-python-and-jupyter/id1462586500
  - Pyto and Pythonista (not updated since 2024 and 2023) bundle numpy, pandas, scipy, scikit-learn and matplotlib. https://apps.apple.com/us/app/pyto-python-3/id1436650069
- [I] The line Apple drew in 2026 is between apps that present downloaded software as new apps or features, and programming tools whose user supplies, sees and controls the code. A store edition of pocketnode has to sit clearly on the second side.

### Retagged macOS binaries cannot ship
- [M] In the sideloaded build (`Debug-iphoneos`), 322 of the 397 frameworks are retagged macOS binaries and none of them has an `LC_ENCRYPTION_INFO_64` load command. The 75 built for iOS (Python and its extension modules) all have one. Apple's linker adds it only when it links for iOS, and a linked binary can't be relinked.
- [C] App Store Connect rejects such binaries at upload: ITMS-90125, "The binary is invalid. The encryption info in the LC_ENCRYPTION_INFO load command is either missing or invalid, or the binary is already encrypted. This binary does not seem to have been built with Apple's linker." https://developer.apple.com/forums/thread/730748
- [I] Passing would need a forged encryption load command on top of the rewritten platform and SDK fields, for binaries that were not built with the iOS SDK (which the upload rule requires) and that reference macOS-only selectors and frameworks through stand-ins. That is disguising binaries from the validator. It is not defensible and the store edition does not do it.
- [C] Adding compiled packages after install is impossible on two counts. The rules forbid downloading executable code (3.3.1(B), 2.5.2). And the mechanism needs the app's development certificate on the Mac; a store app is signed by Apple's distribution chain and the user has no such certificate.

### What real iOS builds exist (checked against the package indexes on this date)
- [M] cp313 iOS wheels: numpy 2.3.5, 2.5.0 and 2.5.2 (BeeWare's index), pillow 12–13, kiwisolver 1.5.1, markupsafe 3.0.4 and cffi 2.1 (PyPI), contourpy 1.3.3, cryptography 47, bcrypt and lru-dict (BeeWare). Nothing for pandas (BeeWare stops at 1.5.3 for cp312), scipy, scikit-learn, pyarrow, polars, duckdb, matplotlib, lxml, regex, torch or mlx. https://pypi.org/simple/ and https://pypi.anaconda.org/beeware/simple/
- [I] Juno shows that pandas, scipy 1.18, scikit-learn, polars, duckdb and MLX can be built for iOS on Python 3.13 and pass review. Its builds aren't published, so each is a cross-compile to do here: pandas (C and Cython, Meson) is the easy one and was done (below); scipy needs 1.18 or later (earlier versions need a Fortran compiler for iOS) linked against Accelerate; scikit-learn follows scipy; polars is a Rust cross-build; MLX needs its Python bindings built for iOS plus the iOS metallib this project already compiles. PyTorch has no iOS Python build anywhere and its build system turns the Python module off for iOS; that stays a multi-week port.

### Each capability
| Capability | Ruling | Notes |
|---|---|---|
| Run arbitrary Python sent by the user's own Mac | Allowed by the letter of 3.3.1(B); review outcome unknowable without submission | Interpreted code, consistent with the advertised purpose, no storefront, no sandbox bypass. The 2026 enforcement makes this the main risk. The app must show what is running, including its source, let the person stop it, and work as a small Python environment by itself. |
| Pure-Python packages fetched from the Mac at run time | Allowed | Interpreted code; Juno, Pyto and a-Shell install pure-Python packages from the network. |
| Compiled packages bundled at build time | Allowed, if built for iOS | As frameworks, one binary each (CPython's documented layout). |
| Compiled packages added after install | Not allowed | Rule and mechanism both fail (above). |
| Retagged macOS binaries | Not allowed | Fail upload validation (ITMS-90125) and the SDK requirement. |
| Stand-in and shim libraries for missing symbols | Not needed, not shipped | They exist only for retagged binaries. Stand-ins named after Apple frameworks would also invite a 2.5.1 question. |
| Methods added to Apple's Metal device class, patched shader section | Not shipped | Only torch needs them, and torch isn't in the store edition. |
| The CPython-internal poke in `pn_core.c` | Not shipped | It touches the app's own bundled interpreter, not an Apple API, but only torch needs it. |
| Subinterpreters, threads, the guards | Allowed | Ordinary use of the bundled interpreter. |
| Background computing (`BGContinuedProcessingTask`) | Allowed with a change | Only started by a tap on the phone, never by work arriving. |
| Keeping the screen awake | Allowed | `idleTimerDisabled` is public API; limited to while a Mac is connected, with a visible switch. |
| USB through usbmuxd to a loopback listener | Allowed | No entitlement; the pattern (PeerTalk) ships in Duet Display and is how Codea's Air Code works over USB. https://github.com/rsms/peertalk |
| Wi-Fi | Allowed | Off by default, a switch on the phone, usage string present. |
| Pairing token baked into the build | Must change | A store binary is the same for everyone. Replaced by pairing at run time (below). |
| `increased-memory-limit` | Allowed | A normal capability. The paid account's App ID has to enable it. |
| Mac-side companion from PyPI | Allowed, with a demo mode | Camo and Duet Display need desktop software from outside the App Store. 4.2.3(i) and reviewability are answered by the app doing something useful alone. https://apps.apple.com/us/app/camo-webcam-for-mac-and-pc/id1514199064 |
| TLS for tasks (bundled OpenSSL) | Owner's choice | Keeping it means declaring standard encryption (a French declaration if sold in France) and the OpenSSL privacy manifest. Dropping `_ssl` and `_hashlib` leaves hashing and HMAC only. |

### Pairing design for the store edition
- The phone holds one secret per paired Mac. Nothing is baked into the build.
- Pairing only happens over the cable (the listener only accepts a pairing request from a loopback peer, which is what a usbmuxd connection is), because the link isn't encrypted and the new secret crosses it once. Wi-Fi sessions afterwards prove knowledge of the secret without sending it, as today.
- Steps: the person taps "Pair a Mac" on the phone, which shows a six-digit code for two minutes; `pocketnode pair` on the Mac asks for the code and proves it knows it; the phone then asks "Allow <Mac name> to run Python code on this iPhone?"; on Allow it issues that Mac a random 256-bit secret. Five wrong codes end the attempt.
- The phone lists paired Macs and can forget any of them, shows who is connected and what is running, and has one switch that stops everything and refuses connections.
- What review will expect, and gets: a connection the person starts, state that is always visible, and a way to stop.

### Interaction model: how much the phone has to ask
The sideloaded app runs whatever its Mac sends, silently. That is the one thing the store edition can't keep as it is. Four designs were compared against the rule text and the 2026 cases.

- What the text requires. 3.3.1(B) puts no consent or display condition on interpreted code; all four designs meet it equally. 2.5.2's main sentence asks whether the code "introduces or changes features or functionality of the app"; no interaction design changes the answer, it only changes how plainly the app reads as a tool that runs its user's own code. Only the educational exception asks for source that is "completely viewable and editable", and pocketnode isn't an educational app (Expo repositioned Expo Go that way and its updates stayed unapproved).
- What the cases show. Approved in 2026: Codea runs code pushed from a computer at once, with no prompt per change, and that code is readable in the app; a-Shell and Juno run scripts and downloaded pure-Python packages without prompts, and the files are readable on the device. Not approved: apps that ran software the person couldn't see as code (generated apps in Replit, Vibecode and Anything; Expo Go's bundles). The dividing property is visibility and ownership of the code on the device, not a tap per run.

| Design | Meets the text | Fits the approved cases | Cost to the product |
|---|---|---|---|
| Session consent only (pair, running indicator, stop), code not shown | Yes | No: this is Expo Go's shape | None |
| Session consent, plus everything that runs is shown on the phone with its source | Yes | Yes: Codea's shape, minus editing | None at run time |
| The same, plus approval of each new piece of the user's own code before it runs | Yes | Yes, with the most margin | One tap per new function; a `%%phone` cell is new code every time it is edited |
| Source of everything editable on the phone | Yes | Only needed for the educational exception | Editing a function on the phone would make its result differ from the Mac's, which the project forbids |
| A tap on the phone for every run | Yes | Not asked for by any rule or case | Ends the product: an executor can't ask per task |

- Chosen: session consent with full visibility. Pairing is the consent ("Allow <Mac> to run Python code on this iPhone?"). The phone always shows who is connected and what is running, lists every function a Mac has sent with its source (a disassembly when no source exists), lets the person read every Python file fetched from the Mac, and has one switch that stops everything. The lighter design (no source shown) isn't defensible because nothing would distinguish the app from a loader of unseen code. The heavier ones aren't required by the text or by any approved case.
- Built in as an option, off by default: "Ask before running new code". With it on, the first task carrying a given piece of the user's own code waits until the person has read it on the phone and tapped Allow. Approval is per code (a hash of the text shown), not per call and not per argument type, so a 200-task map asks once. Code from installed packages is never asked about: scikit-learn submits its own `_fit_and_score`, not the user's function, and packages are either part of the reviewed app or pure-Python files mirrored from the Mac that are readable in the app. Until the person answers, automatically placed work runs on the Mac and work forced onto the phone waits (two minutes, then an error that says why). The build setting `store_review` makes it the default, which is the fallback if review asks for more than visibility.
- The app also runs code typed on the phone ("Try it on this iPhone"), so it is useful, and reviewable, with no Mac.

### Version policy
- The sideloaded phone runs the Mac's own binaries, so versions always match. The store phone has a fixed set, so they often won't. A compiled package is used on the store phone only when the Mac has the same release (major.minor.patch); otherwise the task runs on the Mac and the note says which version would match. (The first-result check against the Mac that then applied on top was removed on Dec 2, 2026.)

### What was built and measured (iOS 27 simulator and static checks; no device, no signing, no submission)
- [M] pandas 3.1.1 cross-compiles for iOS with cibuildwheel 4.3.5 (Python-Apple-support 3.13-b18, Cython 3.3.1, meson 1.12.1, Xcode 27.1): both wheels (device and arm64 simulator) in 249 s. Three things were in the way. cibuildwheel wants the python.org framework install; any CPython 3.13 works as the build-side interpreter. pandas' build imports numpy to find its headers, and an iOS numpy can't be imported on the Mac; the headers are located without importing it. BeeWare's iOS numpy headers pull in `MacTypes.h`, whose `nil` macro breaks a C++ struct field of that name in pandas. The recipe is `src/pocketnode/ios/Store/wheels/` (`pocketnode app wheel NAME VERSION`).
- [M] All 45 extension modules of the device wheel have platform iOS, `LC_ENCRYPTION_INFO_64`, arm64 only, and depend only on `@rpath/Python.framework/Python`, libSystem and (two of them) libc++.
- [M] The store archive (Release, unsigned) with numpy 2.5.2, pandas 3.1.1, pillow, kiwisolver, markupsafe, contourpy and cffi: 92 MB, 126 frameworks, 41 MB of `__TEXT` (the limit is 500 MB). `pocketnode app validate` passes all 33 checks: Info.plist keys, one binary per framework and none elsewhere, platform and encryption load commands, arm64 only, every dependent library in the iOS SDK or the bundle, all 14,519 imported symbols resolving against the SDK's stubs or bundled frameworks, no private frameworks, no shims or stand-ins, no Objective-C runtime patching in the executable, no `itms-services` string, privacy manifests at the app root and in the four frameworks that import required-reason symbols (Python, `_ssl`, `_hashlib`, `PIL._imaging`).
- [M] The same validator on the sideloaded device build fails 16 checks, for the reasons given above: 322 binaries without encryption info, shim and stand-in frameworks, `libtorch_cpu`, 232 symbols that only resolve through shims, the method-adding imports, no privacy manifests.
- [M] Things only an archive build showed: Xcode's default strip removes the executable's exported C functions, which Python finds through `dlsym`, so the store target strips non-global symbols only. CPython's framework template marks extension-module frameworks as `APPL`; the store build writes `FMWK`. CPython's own extension modules are `MH_DYLIB` files.
- [M] `pocketnode check` against the store app in the simulator, from a Mac environment with the same releases: 24 passed, 0 failed, 7 skipped (scipy, scikit-learn, pyarrow, polars, torch and MLX aren't in the app). numpy and pandas results match the Mac; of 40 automatically placed tasks 38 ran on the phone; pure-Python work ran in subinterpreters; adding a package is refused; the function a task ran was listed on the phone with its source. With "Ask before running new code" on, an automatically placed new function ran on the Mac and a forced one ran on the phone after Allow was tapped.
- [M] The sideloaded flavour after these changes, in another simulator with numpy and pandas: 22 passed, 0 failed, 9 skipped.
- [M] dask's scheduler function stays on the Mac for either flavour unless PyYAML's compiled build is on the phone: dask imports yaml, and the Mac's PyYAML is a compiled wheel.
- [I] From the pandas build: scipy 1.18 needs its experimental no-Fortran option, Accelerate's newer LAPACK interface (a deployment target of iOS 16.4 or later, so a different wheel tag) and pythran turned off; one to three days with real risk. scikit-learn compiles against scipy's Cython BLAS and LAPACK declarations and would be built without OpenMP; half a day to a day after scipy.
- Not verified, because each needs a paid account or a phone: signing and export of the archive, App Store Connect's own upload validation, App Review, the store app on a device (cable pairing through usbmuxd, the keychain on a device, background computing, memory limits).

## Models and state on the phone — Nov 25, 2026 (iPhone 18 Pro, iOS 27.2.1)

[M] = measured on the phone over USB. The Mac was busy with other jobs again (load average near 200), so per-call times are upper bounds and don't separate one mode from another.

### What was built
- Disk tier for the buffer cache. Buffers of 8 MB or more, and pinned ones, are written to the app's cache directory under their content hash by a writer thread. Memory and disk are evicted separately, least recently used first. The disk budget is a fifth of free space plus what the cache already holds, capped at 50 GB. After authentication the phone reports the hashes it has on disk, so the Mac doesn't resend them after an app restart. The budget stays off the wire because free disk space is a required-reason API.
- PyTorch tensors travel like NumPy arrays. torch pickles storages in band, so a model's weights were resent with every task and never cached. A CPU storage of 64 KB or more now goes out of band as a raw buffer and is rebuilt on the phone with `torch.frombuffer`. A read-only buffer is copied first, because torch writes through read-only memory and that would corrupt the cache. MPS tensors on the Mac keep torch's own pickling.
- `ex.pin(obj)` keeps the unpickled object on each node, so tasks that use it don't rebuild it. A change is picked up from torch's version counters, or from a content mismatch when a node asks for a buffer; either way every node gets the object as it is now.
- `ex.on("phone").create(Class, ...)` keeps an object on one node. Its public methods return futures, calls run one at a time in order, and after the node is lost the next call rebuilds the object from its constructor arguments (state built up since is gone, and a note says so).
- `ex.stream(fn, ...)` and `handle.method.stream(...)` return generator items as they are produced, 32 items ahead of the reader at most.
- Tasks that use pinned or kept objects run in the main interpreter, never in a subinterpreter.

### Measured
- [M] `pocketnode check`: 32 passed, 0 failed, 2 skipped (the two App Store edition items).
- [M] An 8 MB model: the first task sent 8.1 MB and the second 11 KB. Kept on the phone's GPU (`mps`), three calls matched the Mac.
- [M] A 98 MB model (six 2048×2048 linear layers) with a 256×2048 batch. The first task sent 98 MB and took 3.5 s; each later task sent 50 KB. Pinned, tasks sent under 1 KB. Kept on `mps`, the object was built in 0.44 s and calls sent nothing new; the largest difference from the Mac's CPU result was 1.4e-7. Per-call times were 0.07–0.56 s in all three modes.
- [M] Streaming from the kept object: 40 items in order, the first after 0.23 s and the last after 0.37 s. A 100,000-step stream abandoned after its sixth item was closed in 0.04 s.
- [M] App restart: a 64 MB array sent once (2.5 s) was on disk afterwards. The restarted app reported 9 cached buffers, and the same task then sent nothing and answered in 0.12 s. The kept object was rebuilt on the first call after the restart and answered in 1.4 s, with its call counter back at 1.
- [M] One device-only failure, fixed. A task whose only reference to torch is `__import__("torch")` looks pure and starts in a subinterpreter. torch loads `libtorch_global_deps` with ctypes before it imports its first extension module, the path redirect for that load exists only in the main interpreter, and the task failed with an `OSError` where an extension import would have moved it to the main interpreter. A ctypes load of a library outside the system directories now moves the task there too. After the fix the same task returned torch 2.11.0, and a pure task still ran in a subinterpreter.

## Speed with the Mac idle, and sustained heat — Nov 29, 2026 (iPhone 18 Pro, M4 MacBook Air with 10 cores)

[M] = measured with both machines idle (Mac load average 2 to 3), over USB. Two runs; ranges cover both. The second run started ten minutes after the heat test, with the phone still warm. Scripts: `benchmarks/workloads.py` and `benchmarks/everyday.py`.

### One core and the GPU, phone against Mac
- [M] Pure-Python loop on one core: phone 33.8–38.2 M iterations/s, Mac 33.3–34.3.
- [M] numpy matrix multiply through Accelerate: float32 phone 1,925–2,115 GFLOPS, Mac 1,674–1,703; float64 phone 490–522, Mac 442–444.
- [M] MLX half-precision matmul on the GPU: phone 5.3–6.3 TFLOPS at 1024² and 9.9–10.2 at 4096²; Mac 2.0–2.2 and 3.1–3.2. About three times the Mac.
- [M] PyTorch small conv net, batch of 64, training step: on the GPU the phone takes 20.1 ms and the Mac 12.6 ms; on the CPU the phone takes 71 ms and the Mac 114 ms.

### Jobs on the Mac alone and on the Mac plus the phone (same results in every case)
- [M] Grid search, 60 random-forest fits: 27.2–27.6 s alone, 20.7–22.6 s with the phone (18–24 fits on the phone).
- [M] Monte Carlo, 96 walks: 0.30–0.33 s alone, 0.24–0.25 s with the phone.
- [M] Fuzzy-matching 6,000 names: 4.7–4.8 s alone, 3.3–4.1 s with the phone. Bootstrap of a median, 600 resamples: 0.45–0.47 s alone, 0.33–0.37 s with the phone.
- [M] pandas jobs on large tables gained nothing: per-customer features over 6 million rows 4.3–4.6 s alone and 4.4–5.2 s with the phone (0–4 of about 30 tasks on the phone); a model per store 0.76 s both ways; cleaning 2 million strings 0.59 s alone, 0.63–0.69 s with the phone.
- [M] Ten-fold cross-validation with ten tasks: all ten ran on the Mac's ten cores, so the phone had nothing to take.
- [M] Against the plain single-process script, pocketnode on the Mac alone was 4 to 6 times faster on the pandas jobs and 6 times on fuzzy matching; that is the parallelism, not the phone.
- Reading: the phone adds six cores (two fast) to the Mac's ten, so the ceiling is modest. Work made of many independent CPU-bound tasks gains 20–40%. Work dominated by one large table gains nothing, and in the worst case (sub-second jobs) cost about a tenth.

### Sustained heat
- [M] Ten minutes of continuous float32 matmul on every core: 1,897 GFLOPS at the start; thermal state "fair" after 55 s (about 1,580); "serious" after 175 s (about 1,400); 1,060–1,270 at the end. The phone never stopped or dropped the connection.

### A guard fault found by the fresh install
- [M] The first `pocketnode check` after this install failed 5 of 32 items. The phone's cache held older copies of pure-Python packages that had since been updated on the Mac. Replacing one calls `shutil.rmtree`, which removes entries by name relative to an open directory (`dir_fd`). The file guard read those bare names as paths in the Mac's working directory and refused the task. Where the import being served was torch's, torch was left half imported and unusable until the app restarted.
- The same fault refused any phone task that removed a directory tree in the main interpreter, `tempfile.TemporaryDirectory` included. The guard now resolves such a name against its directory (`F_GETPATH`) and checks the full path. After the fix: 32 passed, 0 failed.

## Freshness check before release — Nov 29, 2026

Everything the project pins, links to or relies on was checked against its current state. [C] = read from the primary source on this date; [M] = measured here.

### Still current
- [C] Python-Apple-support 3.13-b18, XcodeGen 2.48.0 (2.49.0 is out; nothing in it affects this project), cibuildwheel 4.3.5 and the wheel-build pins, the App Store package set, the runtime dependency bounds, the CI runner and actions.
- [C] The App Review guideline sections, the licence agreement's interpreted-code text, the three required-reason codes, the free Apple ID limits (7-day profiles, 10 App IDs, 3 apps per device) and the continued-processing rule all read as quoted above.
- [C] Nothing released in the last two months runs Python or PyTorch on an iPhone from a Mac. PyTorch 2.15 and MLX 0.32.5 still publish no iOS wheels.

### What had moved
- [C] The phone had only been tested with the packages in one Mac environment (numpy 2.3, pandas 2.3, scipy 1.16, scikit-learn 1.8, torch 2.11, MLX 0.31). A new environment today gets numpy 2.5.5, pandas 3.1.1, scipy 1.18.1, scikit-learn 1.9.1, pyarrow 26, torch 2.15.0 and MLX 0.32.5.
- [C] torch 2.12 and later embed a second shader library, `__TEXT,metal_40` (Metal 4.0, built for OS 26.2), beside `metal_basic`. torch reads it when the OS is 26.2 or later and the GPU is Apple7 or newer, which is every phone this app runs on, so the iOS build of `metal_basic` alone was no longer enough. [M] Both libraries of torch 2.15.0 compile for iOS (53 shaders each, about 32 s) and fit their sections (110 MB in 117, 120 MB in 131). Staging now replaces every `metal_*` section the wheel has.
- [M] scipy 1.18's SuperLU imports BLAS routines from Accelerate without the Fortran underscore (`dgemm`). macOS exports both names for one function (the same address); iOS exports only `dgemm_`. The module was left out and `scipy.optimize` and scikit-learn failed to import. A shim now forwards each plain name to its underscored twin.
- [C] Before Xcode 27 the Identifier column of `devicectl list devices` held a CoreDevice identifier, not the UDID, so reading the table would find no phone on Xcode 26. Phones are now read from `--json-output`, whose fields are the same in both, with the table as a fallback. Xcode 26 itself is untested.
- [C] CPython 3.13 is in security-only maintenance; 3.15 is the current release, and iOS builds exist for 3.14 and 3.15. pocketnode was 3.13 only on this date; 3.14 and 3.15 were added on Dec 1 (below).
- [M] With the current versions in the iOS 27 simulator: 29 passed, 0 failed, 5 skipped (torch's GPU is off there, MLX isn't in the simulator build, polars wasn't in that environment). The device run with the current versions was on Dec 2 (below).

## Python 3.14 and 3.15 — Dec 1, 2026 (Mac and the iOS 27 simulator; the device run is the next section)

pocketnode supports Python 3.13 and every release after it, and a new release is added when it comes out. The phone app is built with the same minor version as the Mac environment that runs `pocketnode setup`; there is nothing to choose. A phone whose app was built for another version gets no work, and the message says to run `pocketnode app install`.

3.13 is the floor because the phone runs pure-Python tasks in parallel through `_interpreters`, which first appears there. 3.12 has an older interface and 3.11 has no per-interpreter GIL, so either would need its own code.

- [C] BeeWare's Python-Apple-support has iOS builds for 3.13 (b18), 3.14 (b14) and 3.15 (b3), and an alpha of 3.16. numpy 2.5.5, pandas 3.1.2, scipy 1.18.1, scikit-learn 1.9.1, pyarrow 26.0.1, polars 2.2.0, torch 2.15.0 and MLX 0.32.5 all install on 3.14 and 3.15. PyYAML 6.0.3 has no 3.15 wheel and installs there as pure Python.
- [M] With one table row per version and no version-specific code, the app builds and runs in the simulator on Python 3.14.10 and 3.15.2: `pocketnode check` 30 passed, 0 failed, 4 skipped on each (the GPU and App Store items). Subinterpreters are on in both.
- [M] Tests: 232 passed on 3.13 and on 3.14; 223 passed and 9 skipped on 3.15. The nine use PyYAML as their small compiled package and skip where it isn't compiled.
- [M] One fault, on 3.14 and 3.15 alike: scikit-learn with `n_jobs=-1` was refused. From 3.14, multiprocessing tries `/tmp` when the temp directory is too long for a socket path, which an app's always is, and joblib reaches that code. The file guard took the trial file for a write to the Mac. It now refuses tempfile's directory trials with a plain permission error, as iOS does, and Python falls back to the app's own directory.
- The run on the phone itself with 3.14 and 3.15 (signing, the GPU, MLX) was on Dec 2 (below).

Adding a release:
1. Add its row to `PYTHON_SUPPORTS` in `provision/tools.py` (build, size and SHA-256 of the Python-Apple-support release).
2. Raise the upper bound of `requires-python` and run `uv lock`.
3. Add it to the matrix in `.github/workflows/tests.yml` and to the README's requirements row.
4. From an environment on that Python, build for the simulator and run `pocketnode check --address 127.0.0.1:7151`; then once on a phone.

## Current packages and Python 3.13 to 3.15 on the phone — Dec 2, 2026 (iPhone 18 Pro, iOS 27.2.1, Xcode 27.1)

Three apps were built and run on the phone, one per Python version, each from a Mac environment with numpy 2.5.5, pandas 3.1.x, scipy 1.18.1, scikit-learn 1.9.1, pyarrow 26, polars 2.2, torch 2.15.0 and MLX 0.32.5.

- [M] After the fixes below, `pocketnode check` on the phone: 32 passed, 0 failed, 2 skipped (the App Store items) on Python 3.13.18, 3.14.10 and 3.15.2. Subinterpreters are on in all three; 6 pure-Python tasks run 3.1 to 3.3 times faster than one.
- [M] torch 2.15.0 on the phone's GPU: 11 forward-op cases agree with the CPU to 3e-7 relative error, and SGD, Adam, AdamW and a small conv net train to the same loss on GPU and CPU. MLX 0.32.5: half-precision matmul 6.1 TFLOPS at 1024 and 10.6 at 4096.
- [M] The normal app (the global environment's torch 2.11 and MLX 0.31.1, Python 3.13) was rebuilt afterwards and passes the same check.

Four faults, all found by the first run and fixed:

- [M] **torch 2.12 and later crash on the first matrix-times-vector on the GPU**, which a `Linear` layer's backward pass reaches. `MPSDevice::getCoreCount` reads the `gpu-core-count` property of the `AGXAccelerator` IORegistry entry and passes the result to `CFNumberGetValue` unchecked; an iOS app finds the entry but gets null for the property (crash report: `EXC_BAD_ACCESS` at 0 in `CFNumberGetValue`, called from `GemvPolicy::current`). torch's own policy code treats a count of 0 as unknown and substitutes 10. Staging now points a binary that imports `IORegistryEntryCreateCFProperty` at a shim that calls the real function and, when it returns null for that one key, returns the number 0. `shims.OVERRIDES` holds such symbols: ones iOS has, whose iOS answer the macOS code doesn't allow for.
- [M] **MLX 0.32 built into the app failed to import** (`Library not loaded: @rpath/libjaccl.dylib`). libmlx now links a second library, libjaccl, and has no search path of its own; on macOS it is found through the path of the module that loaded libmlx. Staging resolved references only through a binary's own search paths. It now also takes the neighbour of that name. MLX added to a running app was unaffected, because that keeps the package's layout.
- [M] **Packages added at run time outlive a reinstall**, in the app's Application Support directory. After a rebuild on another Python version the app listed the old copy as installed and it could not load. The app now records the Python version beside the added packages and empties the directory when it changes.
- [C] **An expired free-ID profile is reported by iOS in the same words as an untrusted developer.** pocketnode told the user to trust the developer. It now compares against the expiry recorded at build time and says to reinstall. A signed-out Xcode ("No Accounts") gets its own message. After signing in again, iOS asked for the developer to be trusted once more.

Not covered: Xcode 26, an iPhone other than the 18 Pro, a USB 3 cable.

### Outside review of the design — Dec 2, 2026

Gemini 4 Neon (high thinking) was asked three things separately: to design the system from the measurements alone, to review the code, and what a second device can do for a linear script.

- [C] Designing blind, it arrived at the same core: one queue on the Mac, every free core pulls the next task, a slow phone task is run again on the Mac, inputs cached on the phone by content, a joblib backend, subinterpreters for pure Python and threads for native code. It differed in checking packages once at install where pocketnode checks each function's first result, and in keeping timings between sessions.
- [M] Two bugs it reported were confirmed and fixed. Every `.pn` method submitted the same wrapper function, so all functions given to `groupby().apply` (or `map`, `apply`) shared one identity for timing, the first-result check and "keep it on the Mac". The identity is now the user's function. `groupby().transform` put rows back by index label, which is wrong when labels repeat; it now uses row positions.
- [C] Its reading of the numbers: ten Mac cores and six phone cores top out near 1.35 to 1.5 times, and the measured 20 to 40% is close to that. For a linear script it sees nothing to gain from loading, cleaning, joining or one fit over a 34 MB/s cable, and advises against splitting joins, sorts or gradient boosting, or parallelising a script automatically.
- Its remaining claims, checked against the code afterwards:
  - "`shutdown()` writes to the socket while the sender thread does, so frames can interleave": wrong. `Connection.send` holds a write lock for the whole frame.
  - "`Node.known` and `Node.kept` are changed from three threads with no common lock": true, and harmless as written. Each use is a single set operation, and a stale read costs a buffer sent twice or an estimate that is off for one scheduling round; a buffer the phone turns out not to have is asked for again.
  - "Futures are completed while the scheduler lock is held, so done-callbacks run under it": true for tasks that fail inside the scheduler. Not changed. A callback that waits for a lock held by a thread that is itself submitting work could deadlock; nothing in pocketnode or its integrations does that.
  - "Phone slots two to six count a shared input as unsent until the first slot's send starts": true for the scheduling round in which the first task is handed over, so those slots may pass on that function's tasks once. They take them on the next round, a quarter of a second later at most.
- Decided the same day: the first-result check is gone (next section).

### The first-result check was removed — Dec 2, 2026

Until this date the first task of every function that ran on the phone was also run on the Mac and the two results compared; a difference kept that function on the Mac. The user's decision: a compute node whose answers have to be re-checked while it works is a design failure, so correctness is established before any user code runs, errors reach the user as ordinary Python exceptions, and anything known not to work on the phone is kept on the Mac up front.

- [M] In every device run recorded in this file the check never found a difference. Every fault found on the phone was a crash or an import error.
- The phone runs the Mac's own arm64 machine code. What differs is the system libraries underneath (Accelerate, libc++, Metal), so a package either loads and computes as on the Mac or fails to load or crashes.
- What tests correctness now: `pocketnode check` compares numpy, pandas, scipy, scikit-learn, pyarrow, polars, PyTorch (CPU and GPU) and MLX on the phone with the Mac's answers. `pocketnode setup` runs it, and `pocketnode app install` runs those package comparisons after every install, since an install is when the phone's copy of a package changes. A failure prints the command that takes the package off the phone.
- Removed: `pn.connect(verify=...)`, `verify.py`, the Mac copy of each first task, and the note about functions that give a different result on every run (they used to run three times).
- Kept: an exception raised on the phone in automatic placement is run again on the Mac before the user sees it. This costs nothing when no error occurs.
- Not covered by a comparison: a compiled package outside that list. It gets the static symbol check at staging and an import on the phone, which catch what has gone wrong so far.


### Four changes from the outside review — Dec 2, 2026 (run on the phone Dec 6)

- **A function new to the phone has an estimate.** Before, the phone took a function's first tasks with no estimate, so the transfer-cost rule could not apply to them. Now its phone time is its Mac time multiplied by how the phone compares with the Mac on the functions timed on both (the median ratio in this session, else the one remembered from earlier sessions, else 1). `~/.pocketnode/pair.json` holds that ratio and each link's measured bandwidth per phone, so a session on a USB 3 cable no longer starts from the 30 MB/s guess.
- **`pn.enable()`** leaves pocketnode's joblib setting in place for the calling thread, so scikit-learn calls with no `n_jobs` and no `with` block use both devices. [C] joblib 1.6 applies a `parallel_config` when it is constructed and keeps the setting per thread; `unregister()` restores the previous one, which is what `pn.disable()` calls.
- **Inputs are shared, not copied.** Every plain task used to get its own writable copy of each input on the node, so six phone cores working on one 400 MB table held it seven times. Inputs of 1 MB or more now reach tasks as read-only views of the cached bytes (joblib tasks already worked this way). A task that fails writing to one is run again on that node with copies, and that function gets copies from then on, so code that changes its input in place behaves as it did. Objects kept on a node and streams still get copies, since they can't be run again. PyTorch tensors still get their own bytes, because PyTorch writes through a read-only buffer.
- **A skill for coding agents** ships in the package (`pocketnode skill` installs it). [C] The Agent Skills format is a folder named after the skill holding a `SKILL.md` whose frontmatter has `name` and `description` (agentskills.io/specification).
- [M] Unit suite: 242 passed.
- [M] On the iPhone 18 Pro, Dec 6, 2026, after `pocketnode app install` (its package comparison: 9 passed) and `pocketnode packages add mlx`: `pocketnode check` 32 passed, 0 failed, 2 skipped (the two App Store items). A task forced onto the phone that writes to a 32 MB input returned the right answer with a writable array, a second task of the same function did too, a reading task afterwards still saw the original values, and the Mac's array was unchanged. After `pn.enable()`, `GridSearchCV` with no `n_jobs` gave the same `best_params_` and `best_score_` as plain scikit-learn, using the phone and the Mac's ten workers. The script ran clean three times; a first attempt was stopped after three minutes with no output captured, so what it was doing is not known.

### Quick start, and the skill for every agent — Dec 6, 2026

- The README opens with a quick start (install, `pocketnode setup`, three lines of code), and the mixed overview table is replaced by three groups: ways to give it work, what the phone runs, what it handles. Compared against the READMEs of Modal's client, Kubetorch, scrcpy, exo, uv, Ollama, MLX and marimo, which all put install and a first example in the first screen.
- `pocketnode setup` now ends by copying the skill into the skills folder of every agent found in the home folder (`--no-skill` to leave it out), and `pocketnode skill` does the same by itself. [C] User-level skill folders, from the `skills` installer's agent table (github.com/vercel-labs/skills, docs/agents.md): Claude Code `~/.claude/skills`, Codex and others `~/.agents/skills`, Cursor `~/.cursor/skills`, Gemini CLI `~/.gemini/skills`, GitHub Copilot `~/.copilot/skills`, OpenCode `~/.config/opencode/skills`. `pocketnode app install` updates copies that exist.
- [M] `npx skills add <repo> --list` finds the skill in this repository as it is laid out (its search falls back to the whole tree when the standard folders hold none), the same route Modal documents for its packaged skill.
- The base install needs none of the extras: the integrations import joblib, pandas, Dask and IPython only when used, so the quick start installs plain `pocketnode`.
- **Setup chooses the packages.** A first `pocketnode setup` used to build the app with numpy alone; everything else was added the first time a task needed it, so the first tasks of each library ran on the Mac and a task forced onto the phone could fail for a package that was only missing. Setup now shows the package checklist on every interactive run, with the environment's data-science packages pre-checked on a first run (numpy, pandas, scipy, scikit-learn, statsmodels, pyarrow, polars, duckdb, matplotlib, PyTorch, MLX, and the compiled packages they depend on) and the app's current set on later runs. `--yes`, or no terminal, takes the pre-checked set. Decided by the user, Dec 6, 2026: better defaults and a selector everyone goes through.
- [M] The iOS check behind the checklist (a few `otool` and `dyld_info` calls per binary) took over two minutes for a 288-package environment one package at a time. With eight threads it takes 59 s on an empty cache and 2 s afterwards (cached by name and version).
- README: Quick start and Install are one section at the top, split into what to do on the Mac and what to tap on the iPhone; three multi-line examples follow it; the App Store edition section is gone from the README because that edition isn't released (its code and the notes on it stay).

### The skill against current skill guidance, and the outside README and docs — Dec 6, 2026

Sources read on this date: Anthropic's skill authoring best practices (platform.claude.com/docs/en/agents-and-tools/agent-skills/best-practices), the Claude Code skills page (code.claude.com/docs/en/skills), the Agent Skills specification and its best-practices and description pages (agentskills.io), and Anthropic's skill-creator skill.

- [C] What they ask for: assume the agent is already capable and add only what it lacks; give defaults, not menus; explain why where the agent has to judge; a gotchas section; a description in the third person that says what the skill does and when to use it, key use case first, 1,024 characters at most (Claude Code cuts the listing at 1,536); a body under 500 lines; references one level deep; no time-sensitive text; test with a fresh agent on real tasks and watch what it does.
- [C] Frontmatter fields in the specification: `name`, `description`, `license`, `compatibility`, `metadata`, `allowed-tools`.
- What changed in `SKILL.md`:
  - The list of jobs it "does not help with" told a capable agent what it already knows (one join is not parallel). It is replaced by the numbers the agent can't know and needs in order to judge: six cores and about 6 GB on the phone, 34 MB a second on the cable, a millisecond per task, 20 to 40% on pooled jobs, which GPU is faster for what, and that a poor fit shows up as work staying on the Mac, not as a failure.
  - The second use, one long step or a model on the phone while the Mac does other work, has equal weight with pooling.
  - "Don't start setup unasked" became what setup does, what it waits on the user for, and why to run it only when the phone was asked for. A table maps each `pocketnode status` outcome to the fix, including installing pocketnode when the command is missing.
  - A gotchas section holds the facts that are not guessable: pass data not paths, pass the whole object not slices, read-only inputs, `pn.enable()` is per thread, `PlacementError` and `pocketnode packages add`, no `__main__` guard needed, how exceptions arrive.
  - It tells the agent to measure (`pn.connect(phone=False)` against `pn.connect()`) and report the measured figure.
  - Frontmatter gained `license` and `compatibility`; the description names more of the words a user would use (sweeps, bootstraps, simulations, installing or repairing).
- [M] Facts checked for it: `pocketnode status` with no phone exits non-zero after 20 s with "no phone attached"; `pn.connect()` returns in 0.16 s and the first `map` takes 0.8 s while the Mac workers start; a function defined in `__main__` runs with no guard (Mac workers are started as their own command, not by re-importing the script); `n_jobs=-1` means every core of both devices.
- **`pn.current()` after a `with` block.** `with pn.connect() as ex:` shuts the executor down on exit, and `pn.current()` went on returning it, so `pn.enable()`, `df.pn` and the magics failed afterwards with "cannot schedule new futures after shutdown". `pn.current()` now connects again when the last executor has been shut down. This changes `__init__.py`, which is part of the version the phone app is matched against, so the app needs `pocketnode app install` once.
- The README was rewritten outside this session to the structure the user asked for: a quick start that begins "if you already deploy apps from Xcode to this iPhone", then the four parts (iOS worker and package bridge, `PocketExecutor`, integrations, command and skill), then each in detail, with reference pages in `docs/` (`api.md`, `cli.md`, `architecture.md`). Checked against the code and corrected: the setup package checklist and its defaults were missing; MLX was described as added on first use; "exceptions are re-verified" holds only under automatic placement; the pandas group-apply row (4.4 s alone, 4.4 to 5.2 s with the phone) stays out of the README's benchmark table at the user's direction (the measurement is in this file); how `pn.connect()`, `PocketExecutor` and the integrations relate is now stated in one paragraph. The three reference pages were audited line by line against the source (each had errors, among them `speculate`, `Placement.seconds`, what `bench` runs, the pairing token, what subinterpreters run), and the unreleased App Store commands were taken out of them.
- [M] The skill was tested by two fresh agents that could read only `SKILL.md`, each given a slow script and asked to use pocketnode where it helps, on the Mac alone. A Sonnet agent added `pn.enable()` and `series.pn.map` to a fuzzy-match and grid-search script and left the merge and groupby alone (grid search 127 s to 41 s, same results). An Opus agent given load, join, one gradient-boosting fit, a permutation importance and 24 simulations changed only the simulations (`ex.map`, 6.8 to 11.1 s down to 1.8 to 2.5 s on a loaded machine), and gave the reason for leaving each other stage. Both reported expectations for the phone as expectations and said to measure. What they found missing went into the skill: the workers' start-up time and where to put `pn.connect()`, that connect doesn't wait for the phone (`ex.wait_for("phone", 20)` before a timing), and that Mac workers run BLAS and OpenMP on one thread.
- **Work cut up right after connect was cut for two workers.** The Sonnet agent's pandas step barely sped up (10.0 s to 9.3 s). Cause: `df.pn` and `series.pn` chose the number of pieces from the nodes connected at that moment, and for about a second after `pn.connect()` none are, so the series was cut in two. joblib and Dask had the same undercount while workers were part-way up. `ex.total_slots()` now counts the Mac workers that are starting, and all three use it. [M] The same 3,000-name match called straight after connect: 8.4 s before, 5.0 s after, against 2.7 s once the workers are warm (machine under load; serial 11 to 15 s).
- [M] Unit suite: 248 passed.

### Publishing to PyPI — Dec 6, 2026

- The name `pocketnode` was unclaimed on PyPI (404 on this date). The reason to publish now is the name: setup's own messages already say `uv pip install pocketnode`, readers of a public post will type it, and an unclaimed name can be registered by anyone.
- [C] Releases use PyPI's Trusted Publishing: PyPI accepts an upload from a named GitHub workflow and environment (`release.yml`, environment `pypi`, in `umqadir/pocketnode`) with a short-lived identity token, so no API token is created or stored. A project that doesn't exist yet is registered as a "pending publisher" on the account. https://docs.pypi.org/trusted-publishers/
- [C] The workflow follows uv's GitHub guide (docs.astral.sh/uv/guides/integration/github): actions pinned by commit, build and publish as separate jobs so the job holding the publishing identity runs only the upload, PEP 740 attestations, `uv publish`.
- A release is a tag `vX.Y.Z` that equals `version` in `pyproject.toml` (the workflow checks). It runs the test suite, builds, runs `tests/smoke.py` against the wheel and the source archive outside the source tree (imports, data files present, `--version`, eight tasks on two Mac workers), publishes, and creates the GitHub release with generated notes.
- `pocketnode.__version__` and `pocketnode --version` read the installed package's metadata; the phone's copy of the source has none and reports `0+unknown`.
- The README's links to `docs/` and the notes are absolute URLs, because PyPI renders the README and relative links break there.
- [M] Released Dec 6, 2026: tag `v0.1.0` ran the workflow end to end (tests on 3.13 to 3.15, build, both package checks, publish, GitHub release). https://pypi.org/project/pocketnode/0.1.0/ has the wheel and source archive with a provenance attestation naming `umqadir/pocketnode`, `release.yml`, environment `pypi`. `uv pip install pocketnode` into an empty Python 3.13 environment installs it with cloudpickle, packaging and pyyaml, and `tests/smoke.py` passes against that install.

### 0.1.0 on the phone, and 0.1.1 — Dec 6, 2026

- [M] First-time setup of the released code on the iPhone 18 Pro (the repository's source fingerprint equals the PyPI install's, `69bfbc59cc9c`; the saved package list was removed so setup took its first-run path with `--yes`). It built numpy, pandas, scipy, scikit-learn, statsmodels, pyarrow, polars-runtime-32, duckdb, matplotlib with its compiled dependencies, torch and mlx into the app, and its check ended 30 passed, 0 failed, 4 skipped.
- [M] On the device afterwards: a `map` inside `with pn.connect()`, then `series.pn.map` straight after the block (reconnects; 1.2 s against 3.0 s in plain pandas, 42 of 52 pieces on the phone once it had joined), a grid search after `pn.enable()` (trees split 61 on the Mac, 59 on the phone), MLX and PyTorch `mps` forced onto the phone, and duckdb, polars, pyarrow, statsmodels and matplotlib imported there. All returned the right answers.
- An app built from older source still runs tasks; the Mac prints "built from a different version ... run `pocketnode app install`". It is a warning, not a refusal.
- Two things that run found, fixed in 0.1.1:
  - `pocketnode check` skipped the polars item with "polars isn't on the phone". polars is now Python on top of a compiled package of its own (`polars-runtime-32`), and the check looked for `polars` among the phone's compiled packages. For a pure-Python package the check now requires the compiled packages it depends on.
  - matplotlib warned on the phone that it could not create `~/.matplotlib` and used a temporary folder, so its font cache was rebuilt on every launch. An app can't write to its home folder itself. The app now sets `MPLCONFIGDIR` and `XDG_CACHE_HOME` to its cache folder before the worker starts.
- [M] After `pocketnode app install` with both: package comparison 9 passed, 0 skipped; `pocketnode check` 32 passed, 0 failed, 2 skipped (the two App Store items); a matplotlib figure rendered on the phone with its config folder under `Library/Caches/pocketnode/matplotlib` and no warning.

