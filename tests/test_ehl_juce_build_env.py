from __future__ import annotations

import argparse
import importlib.util
import json
import subprocess
import tempfile
import unittest
from pathlib import Path

SCRIPT = Path(__file__).resolve().parents[1] / "skills" / "develop-ehl-plugins" / "scripts" / "ehl_juce_build_env.py"
spec = importlib.util.spec_from_file_location("ehl_juce_build_env", SCRIPT)
env = importlib.util.module_from_spec(spec)
spec.loader.exec_module(env)

CMAKE = """cmake_minimum_required(VERSION 3.24)
project(Demo)
include(FetchContent)
FetchContent_Declare(
    JUCE
    GIT_REPOSITORY https://github.com/juce-framework/JUCE.git
    GIT_TAG {tag}
)
FetchContent_MakeAvailable(JUCE)
juce_add_plugin(Demo)
"""
PRESETS = {"configurePresets": [{"name": "plugin-release", "binaryDir": "${sourceDir}/build/plugin-release"}]}


def make_repo(root: Path, name: str, tag: str = "8.0.15") -> Path:
    repo = root / name
    repo.mkdir()
    (repo / "CMakeLists.txt").write_text(CMAKE.format(tag=tag))
    (repo / "CMakePresets.json").write_text(json.dumps(PRESETS))
    return repo


def make_juce(path: Path, version: str) -> Path:
    path.mkdir(parents=True)
    (path / "CMakeLists.txt").write_text(f"project(JUCE VERSION {version} LANGUAGES C CXX)\n")
    return path


def make_build(path: Path, juce_source: Path) -> Path:
    path.mkdir(parents=True, exist_ok=True)
    (path / "CMakeCache.txt").write_text(f"JUCE_SOURCE_DIR:STATIC={juce_source}\n")
    return path


def prune_args(*kinds: str) -> argparse.Namespace:
    return argparse.Namespace(kind=list(kinds), older_than=30, apply=False)


class JuceBuildEnvTests(unittest.TestCase):
    def setUp(self) -> None:
        self.tmp = tempfile.TemporaryDirectory()
        self.root = Path(self.tmp.name).resolve()

    def tearDown(self) -> None:
        self.tmp.cleanup()

    def test_declared_ref_reads_fetchcontent_tag(self) -> None:
        repo = make_repo(self.root, "A", "91ad83ae34a81e0833b1a2b0866f54846370ae53")
        self.assertEqual(env.declared_ref(repo), "91ad83ae34a81e0833b1a2b0866f54846370ae53")
        self.assertEqual(env.preset_dirs(repo), {"plugin-release"})

    def test_check_classifies_mismatch_fragile_broken(self) -> None:
        a = make_repo(self.root, "A")
        b = make_repo(self.root, "B")
        own = make_juce(a / "build" / "plugin-release" / "_deps" / "juce-src", "8.0.15")
        make_build(a / "build" / "plugin-release", own)
        make_build(b / "build" / "plugin-release", own)
        old = make_juce(self.root / "Other" / "external" / "JUCE", "8.0.13")
        make_build(b / "build" / "review", old)
        make_build(b / "build" / "gone", self.root / "missing" / "_deps" / "juce-src")

        dirs = {d.path.name if d.repo.name == "A" else "B/" + d.path.name: d for d in env.build_dirs(self.root)}
        env.analyse(self.root, list(dirs.values()))
        self.assertEqual(dirs["plugin-release"].problems, [])
        self.assertTrue(dirs["B/plugin-release"].problems[0].startswith("FRAGILE"))
        self.assertTrue(dirs["B/review"].problems[0].startswith("MISMATCH"))
        self.assertTrue(dirs["B/gone"].problems[0].startswith("BROKEN"))

    def test_check_rejects_unconfigured_build_path(self) -> None:
        repo = make_repo(self.root, "Demo")
        args = argparse.Namespace(root=str(self.root), repo=repo / "build" / "missing", verbose=False)
        self.assertEqual(env.cmd_check(args), 1)

    def test_check_finds_nested_plugin_and_rejects_borrowing_its_juce(self) -> None:
        hyper = self.root / "HyperField4D"
        hyper.mkdir()
        (hyper / "CMakeLists.txt").write_text("add_subdirectory(Source/JUCEPlugins)\n")
        juce = make_juce(hyper / "external" / "JUCE", "8.0.15")
        own = make_build(hyper / "build" / "plugin-release", juce)
        consumer = make_repo(self.root, "Consumer")
        borrowed = make_build(consumer / "build" / "plugin-release", juce)
        for path, expected in ((own, 0), (borrowed, 1)):
            args = argparse.Namespace(root=str(self.root), repo=path, verbose=False)
            self.assertEqual(env.cmd_check(args), expected)

    def test_check_rejects_unreadable_build_version_or_sha(self) -> None:
        tag = make_repo(self.root, "Tag")
        missing_version = make_juce(tag / "JUCE", "8.0.15")
        (missing_version / "CMakeLists.txt").write_text("project(NotJUCE)\n")
        sha = make_repo(self.root, "SHA", "91ad83ae34a81e0833b1a2b0866f54846370ae53")
        missing_head = make_juce(sha / "JUCE", "8.0.15")
        for repo, juce in ((tag, missing_version), (sha, missing_head)):
            build = make_build(repo / "build" / "plugin-release", juce)
            args = argparse.Namespace(root=str(self.root), repo=build, verbose=False)
            self.assertEqual(env.cmd_check(args), 1)

    def test_prune_keeps_juce_donor_of_surviving_build(self) -> None:
        a = make_repo(self.root, "A")
        b = make_repo(self.root, "B")
        donor = a / "build" / "verify-release"
        make_build(donor, make_juce(donor / "_deps" / "juce-src", "8.0.15"))
        make_build(b / "build" / "plugin-release", donor / "_deps" / "juce-src")
        lone = a / "build" / "codex-check"
        make_build(lone, make_juce(lone / "_deps" / "juce-src", "8.0.15"))

        found, kept = env.collect(self.root, prune_args("adhoc"))
        paths = {c.path for c in found}
        self.assertIn(lone, paths)
        self.assertNotIn(donor, paths)
        self.assertTrue(any("A/build/verify-release" in k for k in kept))

    def test_prune_releases_donor_when_its_users_go_too(self) -> None:
        a = make_repo(self.root, "A")
        donor = a / "build" / "release"
        make_build(donor, make_juce(donor / "_deps" / "juce-src", "8.0.15"))
        make_build(a / "build" / "asan", donor / "_deps" / "juce-src")
        found, kept = env.collect(self.root, prune_args("adhoc", "sanitizer"))
        self.assertEqual({c.path.name for c in found}, {"release", "asan"})
        self.assertEqual(kept, [])

    def test_prune_mismatch_and_fragile_kinds(self) -> None:
        a = make_repo(self.root, "A")
        b = make_repo(self.root, "B")
        own = make_juce(a / "build" / "plugin-release" / "_deps" / "juce-src", "8.0.15")
        make_build(a / "build" / "plugin-release", own)
        make_build(b / "build" / "plugin-release", own)
        old = make_juce(self.root / "Other" / "external" / "JUCE", "8.0.13")
        make_build(b / "build" / "engine-debug", old)

        found, _ = env.collect(self.root, prune_args("mismatch"))
        self.assertEqual({str(c.path.relative_to(self.root)) for c in found}, {"B/build/engine-debug"})
        found, _ = env.collect(self.root, prune_args("fragile"))
        self.assertEqual({str(c.path.relative_to(self.root)) for c in found}, {"B/build/plugin-release"})

    def test_guard_problems_report_missing_and_drift(self) -> None:
        make_repo(self.root, "Unguarded")
        drift = make_repo(self.root, "Drift", "8.0.16")
        (drift / "CMakeLists.txt").write_text(
            (drift / "CMakeLists.txt").read_text() + "set(EHL_JUCE_EXPECTED_VERSION 8.0.15)\n")
        good = make_repo(self.root, "Good")
        (good / "CMakeLists.txt").write_text(
            (good / "CMakeLists.txt").read_text() + "set(EHL_JUCE_EXPECTED_VERSION 8.0.15) # note\n")
        problems = env.guard_problems(self.root)
        self.assertEqual(len(problems), 2)
        self.assertTrue(any(p.startswith("Unguarded: UNGUARDED") for p in problems))
        self.assertTrue(any(p.startswith("Drift: GUARD-DRIFT") for p in problems))

    def test_share_offline_from_local_donor_and_unshare(self) -> None:
        a = make_repo(self.root, "A")
        build = a / "build" / "plugin-release"
        src = make_juce(build / "_deps" / "juce-src", "8.0.15")
        git = ["git", "-C", str(src), "-c", "user.name=t", "-c", "user.email=t@example.invalid"]
        subprocess.run([*git[:3], "init", "-q"], check=True)
        subprocess.run([*git, "add", "."], check=True)
        subprocess.run([*git, "commit", "-qm", "juce"], check=True)
        subprocess.run([*git, "tag", "8.0.15"], check=True)
        make_build(build, src)

        env.cmd_share(argparse.Namespace(root=str(self.root), ref=None, refresh=False, offline=True))
        slot = self.root / "build" / "externals" / "JUCE" / "8.0.15"
        self.assertEqual(env.slot_problems(slot), [])
        self.assertTrue((self.root / "build" / "ehl-juce-provider.cmake").is_file())

        (slot / "CMakeLists.txt").write_text("tampered\n")
        self.assertTrue(any("modified" in p for p in env.slot_problems(slot)))

        env.cmd_unshare(argparse.Namespace(root=str(self.root), ref=None, apply=True))
        self.assertFalse(slot.exists())
        self.assertFalse((self.root / "build" / "externals" / "JUCE" / ".store.git").exists())


if __name__ == "__main__":
    unittest.main()
