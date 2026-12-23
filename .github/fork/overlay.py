#!/usr/bin/env python3
"""Apply the fork's release settings to a DSH Go checkout.

Usage: overlay.py <checkout> <fork-version> <fork-repo>

The script is idempotent and also serves as the build-time overlay for
upstream release tags. It fails loudly when an upstream file no longer has
the small set of anchors we depend on.
"""

from __future__ import annotations

import pathlib
import re
import sys


def replace_once(path: pathlib.Path, pattern: str, replacement: str, label: str) -> None:
    text = path.read_text(encoding="utf-8")
    new_text, count = re.subn(pattern, replacement, text, count=1, flags=re.M)
    if count != 1:
        raise SystemExit(f"overlay: expected exactly one {label} in {path}, found {count}")
    path.write_text(new_text, encoding="utf-8", newline="\n")


def main() -> None:
    if len(sys.argv) != 4:
        raise SystemExit("usage: overlay.py <checkout> <fork-version> <fork-repo>")
    root = pathlib.Path(sys.argv[1]).resolve()
    version = sys.argv[2]
    repo = sys.argv[3]
    if not re.fullmatch(r"[0-9]+\.[0-9]+\.[0-9]+(?:-[0-9A-Za-z.-]+)?", version):
        raise SystemExit(f"overlay: invalid fork version name: {version}")
    if not re.fullmatch(r"[A-Za-z0-9_.-]+/[A-Za-z0-9_.-]+", repo):
        raise SystemExit(f"overlay: invalid fork repo: {repo}")

    pubspec = root / "app/pubspec.yaml"
    replace_once(pubspec, r"^version:[ \t]*[^\n]+$", f"version: {version}+1", "version line")
    replace_once(pubspec, r"^  sdk:[ \t]*[^\n]+$", "  sdk: ^3.14.5", "Dart SDK constraint")

    update_config = root / "app/lib/update/update_config.dart"
    replace_once(
        update_config,
        r"^const updateRepo = '[^']+';$",
        f"const updateRepo = '{repo}';",
        "updateRepo declaration",
    )

    release_assets = root / "tooling/release_assets.py"
    replace_once(
        release_assets,
        r'^REPO = "[^"]+"$',
        f'REPO = "{repo}"',
        "release_assets REPO",
    )

    # Flutter beta 3.52 requires AGP >= 9.1.1; upstream still pins 9.1.0.
    android_settings = root / "app/android/settings.gradle.kts"
    replace_once(
        android_settings,
        r'^(\s*id\("com\.android\.application"\) version )"[^"]+"(\s+apply\s+false.*)$',
        r'\1"9.1.1"\2',
        "Android Gradle Plugin version",
    )

    print(f"overlay: {repo} {version} applied to {root}")


if __name__ == "__main__":
    main()
