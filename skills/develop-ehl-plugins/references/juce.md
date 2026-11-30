# JUCE Projects

Use this reference for EHL plugins built with JUCE and CMake.

## Discovery

- Read `AGENTS.md`, `README.md`, root and nested `CMakeLists.txt`, `CMakePresets.json`, processor/editor sources, tests, `.github/workflows`, and any vendored EHL design module pointer.
- Identify JUCE source mode: in-tree `add_subdirectory`, pinned `FetchContent`, or `find_package(JUCE CONFIG REQUIRED)`.
- Extract product name, company, manufacturer code, plugin code, bundle ID, formats, MIDI flags, copy/install behavior, and artifact paths.
- Confirm the expected JUCE version or commit from CMake, lockfiles, workflow inputs, or FetchContent declarations before relying on API behavior.

## Identity

Use:

- `COMPANY_NAME "EsionHsrahLatigid"`;
- `PLUGIN_MANUFACTURER_CODE EHL_`;
- bundle prefix `jp.ehl.`;
- GitHub owner `EsionHsrahLatigid`;
- requested product name exactly;
- a stable, unique four-character `PLUGIN_CODE`.

Treat post-release changes to bundle ID, manufacturer code, plugin code, product name, parameter IDs, or preset schema as migrations.

## Build

Prefer a fast DSP/test build before plugin formats when the project supports it:

```sh
cmake -S . -B build/dsp -DPROJECT_BUILD_PLUGIN=OFF -DPROJECT_BUILD_TESTS=ON
cmake --build build/dsp --parallel 2
ctest --test-dir build/dsp --output-on-failure
```

Then build requested formats through the repository's real options and target names:

```sh
cmake -S . -B build/plugin -DPROJECT_BUILD_PLUGIN=ON -DPROJECT_BUILD_TESTS=ON
cmake --build build/plugin --parallel 2
ctest --test-dir build/plugin --output-on-failure
```

Use a fresh build directory when changing generator, compiler, architecture, JUCE revision, SDK, CMake cache shape, or plugin formats. Otherwise re-run `cmake --build --preset <name>`; it reconfigures when needed, and a fresh dir repeats the JUCE clone (~190 MB) and the full compile.

## Build Environment

Builds are local and self-contained by default: each build dir clones its pinned JUCE into `_deps/juce-src`. Nothing below may become a requirement; CI and fresh clones must keep working without it.

`scripts/ehl_juce_build_env.py` (resolve it relative to this skill) manages an opt-in, untracked workspace layer:

- `share` checks every pinned `FetchContent_Declare(JUCE GIT_TAG ...)` ref out under `<workspace>/build/externals/JUCE/<ref>` (worktrees of one bare store) and writes `<workspace>/build/ehl-juce-provider.cmake`, a CMake dependency provider.
- A configure opts in with `-DCMAKE_PROJECT_TOP_LEVEL_INCLUDES=<workspace>/build/ehl-juce-provider.cmake`, or `ehl_juce_build_env.py configure --ccache <preset>` from the repository. Omit `--ccache` to use the current compiler launcher. The provider serves the slot named by the repository's `GIT_TAG` and falls back to the normal fetch if the slot is missing. The provider setting persists in the build directory's cache.
- Never point `FETCHCONTENT_SOURCE_DIR_JUCE`, `EHL_JUCE_SOURCE_DIR`, or similar at another repository's checkout or another build dir's `_deps/juce-src`. That silently builds against an unpinned JUCE and breaks when the donor dir is deleted. `check` reports these as `MISMATCH`, `FRAGILE`, and `BROKEN`.
- Before reporting a JUCE-enabled build, test, or verification result, run `ehl_juce_build_env.py check --repo <build dir>` and cite its JUCE version line. A missing build directory, broken or unverifiable JUCE pin, or borrowed checkout fails the scoped check. A dependency-free engine build has no JUCE version to cite.
- When `GIT_TAG` changes, a cached `FETCHCONTENT_SOURCE_DIR_JUCE` keeps the old JUCE: delete the dir or configure with `-U FETCHCONTENT_SOURCE_DIR_JUCE`.
- Keep `EHL_JUCE_EXPECTED_VERSION` in sync with the pinned release when updating `GIT_TAG`. A workspace-wide `check` reports missing and drifting CMake guards as `UNGUARDED` and `GUARD-DRIFT`. For a full commit pin, the scoped check also verifies the checkout's commit.
- Slots are pristine: never edit, patch, or build inside them. `check` fails on modified slots.
- `prune` is a dry run by default (`sanitizer logs broken mismatch`; add `fragile` for dirs that borrow another build dir's JUCE, `adhoc` for non-preset dirs, `stale --older-than N` for clean repos). It never deletes a dir whose `_deps/juce-src` another surviving build compiles against. `--apply` deletes.
- Agent and IDE shells often have no locale; export `LC_ALL=en_US.UTF-8` before configuring (the `configure` subcommand does this).
- Keep one-off builds (reviews, verification, benchmarks, sanitizers) in a scratch directory outside the repo and delete them after reporting; do not create `build/<task-name>` or `build-*` dirs in the repo.

## Local Install

EHL JUCE projects should expose `EHL_COPY_PLUGIN_AFTER_BUILD`. On local macOS outside CI, default it on for VST3 and AU developer convenience; in CI and non-macOS default it off. Standalone applications remain in the build or artifact tree.

Verify installed bundles by comparing executable SHA-256 with the built/staged copy and, on macOS, by running `codesign --verify --deep --strict`.
