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

    # Termux dropped proot 5.1.107.105 from its archive; older upstream tags
    # still pin it, so point them at the next published build.
    runtime = root / "runtime/build-runtime.sh"
    if runtime.is_file():
        text = runtime.read_text(encoding="utf-8")
        if 'PROOT_VERSION="5.1.107.105"' in text:
            for old, new in (
                ('PROOT_VERSION="5.1.107.105"', 'PROOT_VERSION="5.1.107.106"'),
                (
                    "[proot_5.1.107.105_aarch64.deb]=da329490a50b9708d3be17357013cb3cd1c20b84c1849b51d437cb19ea2b1439",
                    "[proot_5.1.107.106_aarch64.deb]=0ac16044ed235e085e9f18ad834ae96220ef46d60a81449b60a65aa18de7c5fa",
                ),
                (
                    "[proot_5.1.107.105_x86_64.deb]=34ffe5451db21351365202c4932b0713d668628c34aad4a04046fe2dacc9e388",
                    "[proot_5.1.107.106_x86_64.deb]=e7d830fac451b3af5de9b86fb1aa593d6b63cd3c31794b794342f80347e60dfc",
                ),
                (
                    "[proot-v5.1.107.105.zip]=d41ccba799f2998b19f13b89cf1bcc756cdd1f264f8d74f41fbf6bcf77990971",
                    "[proot-v5.1.107.106.zip]=e2c0731f03a8b8812217dd51a08e3cb88586ce96d461d1fd2789050509403cda",
                ),
            ):
                if old not in text:
                    raise SystemExit(f"overlay: expected proot pin {old} in {runtime}")
                text = text.replace(old, new)
            runtime.write_text(text, encoding="utf-8", newline="\n")

            notices = root / "THIRD_PARTY_NOTICES.md"
            if notices.is_file():
                notices_text = notices.read_text(encoding="utf-8")
                notices.write_text(
                    notices_text.replace(
                        "| proot | 5.1.107.105 |", "| proot | 5.1.107.106 |"
                    ).replace("tag `v5.1.107.105`", "tag `v5.1.107.106`"),
                    encoding="utf-8",
                    newline="\n",
                )

    print(f"overlay: {repo} {version} applied to {root}")


if __name__ == "__main__":
    main()
