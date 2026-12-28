# DSH Go fork builds

This fork publishes Android builds with a newer Dart/Flutter runtime so the
client uses the ML-KEM-capable TLS stack. The server itself is unchanged.

## Install

The current release is:

https://github.com/ipyffor/dsh-Go/releases/tag/v2.3.3-ipyffor

The APK is signed with a new fork signing key. Because Android will not replace
an app signed by a different key, uninstall the upstream DSH Go app once before
installing this APK. Uninstalling clears the app's local data; make sure you can
sign in again before doing so. Later fork builds use the same fork key and can
be installed as in-app updates. Builds named `2.3.4-ipyffor` predate the current
versioning rule and must be replaced manually once.

## Build requirements

- Flutter `3.52.0-0.2.pre` (Dart `3.15.0-235.1.beta`), which satisfies the fork's
  `sdk: ^3.14.5` requirement.
- Android release signing secrets:
  `ANDROID_KEYSTORE_BASE64`, `ANDROID_KEYSTORE_PASSWORD`,
  `ANDROID_KEY_ALIAS`, `ANDROID_KEY_PASSWORD`.
- The APK is built with `--no-companion --no-star -f arm64`. The proprietary
  companion pack is not shipped by this fork.

## Version and update feed

The current fork source version is `2.3.3-ipyffor`. Fork versions keep the
upstream version unchanged and add the `-ipyffor` suffix: for an upstream release
tag `vX.Y.Z` the fork version is `X.Y.Z-ipyffor`, and release tags are
`v<fork-version>`. Because `X.Y.Z-ipyffor` sorts before upstream's stable
`X.Y.Z`, the app defaults to GitHub-only fork releases (no upstream feed or
mirror) even in local builds; the release build keeps the explicit Dart defines
as a second line of defense. The app's update repository is `ipyffor/dsh-Go`;
its release contains the arm64 APK, `update.json`, and `SHA256SUMS`.

## Automatic builds

The fork polls the original upstream repository
`ccch1mneyyy/dsh-Go`. GitHub Actions schedules on forks did not fire reliably in
testing, so an external cron on a small always-on host pushes an empty commit to
the `release-trigger` branch every five minutes. That push runs
`.github/workflows/fork-release.yml`:

1. Resolve the latest upstream stable release/tag.
2. If the upstream is unreachable (it is currently returning 404), skip
   cleanly.
3. Otherwise check out the upstream tag, apply `.github/fork/overlay.py`, build
   on an Ubuntu GitHub-hosted runner, push the fork tag, and publish the GitHub
   release with the APK, `update.json`, and checksums.

The workflow is idempotent: if a release for the computed fork version already
exists, it does not rebuild it. Manual runs can choose `source=fork` or
`source=upstream`, and can supply a version/tag.
