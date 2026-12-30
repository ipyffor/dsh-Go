#!/usr/bin/env bash
# Build a fork release on a disposable GitHub-hosted Ubuntu runner.
# Run from the checked-out source tree. The fork overlay has already been
# applied; signing files are prepared by the workflow before this script.
set -euo pipefail

ROOT=$(pwd)
DEV_ROOT="${DEV_ROOT:?DEV_ROOT must point at a writable build directory}"
FLUTTER_VERSION="${FLUTTER_VERSION:?FLUTTER_VERSION is required}"
FORK_VERSION="${FORK_VERSION:?FORK_VERSION is required}"
FORK_REPO="${FORK_REPO:?FORK_REPO is required}"
UPSTREAM_TAG="${UPSTREAM_TAG:-fork}"
SOURCE_KIND="${SOURCE_KIND:-fork}"

export TZ=Asia/Shanghai
export GRADLE_OPTS="${GRADLE_OPTS:--Xmx1024m -Dorg.gradle.vfs.watch=false}"
export DSH_MAVEN_MIRRORS="${DSH_MAVEN_MIRRORS:-0}"
mkdir -p "$DEV_ROOT" "$DEV_ROOT/.downloads"

log() { printf '[fork-build %s] %s\n' "$(date +%H:%M:%S)" "$*"; }

log "preparing JDK link at $DEV_ROOT/jdk-17"
if [[ -z "${JAVA_HOME:-}" || ! -x "$JAVA_HOME/bin/java" ]]; then
  echo "fork-build: JAVA_HOME must point at a JDK 17 installation" >&2
  exit 1
fi
rm -rf "$DEV_ROOT/jdk-17"
mkdir -p "$DEV_ROOT/jdk-17"
for entry in "$JAVA_HOME"/*; do
  ln -sfn "$entry" "$DEV_ROOT/jdk-17/$(basename "$entry")"
done

if [[ ! -x "$DEV_ROOT/flutter/bin/flutter" ]]; then
  archive="$DEV_ROOT/.downloads/flutter_linux_${FLUTTER_VERSION}-beta.tar.xz"
  log "downloading Flutter beta $FLUTTER_VERSION"
  curl -fL --retry 8 --retry-delay 5 -o "$archive" \
    "https://storage.googleapis.com/flutter_infra_release/releases/beta/linux/flutter_linux_${FLUTTER_VERSION}-beta.tar.xz"
  tar -xJf "$archive" -C "$DEV_ROOT"
fi
"$DEV_ROOT/flutter/bin/flutter" --version

# The upstream toolchain script installs stable Flutter and an emulator. We
# preinstall beta Flutter (Dart 3.15) and a JDK; keep its Android SDK setup.
python3 - <<'PY'
from pathlib import Path
p = Path("tooling/setup-toolchain.sh")
s = p.read_text(encoding="utf-8")
s = s.replace('"emulator" "$SYSTEM_IMAGE"', '')
s = s.replace("https://storage.flutter-io.cn", "https://storage.googleapis.com")
s = s.replace("https://pub.flutter-io.cn", "https://pub.dev")
p.write_text(s, encoding="utf-8")
PY

log "installing Android SDK and NDK"
export DEV_ROOT
bash tooling/setup-toolchain.sh 2>&1 | tee /tmp/fork-log-setup.txt
source tooling/env.sh

export ANDROID_HOME="$DEV_ROOT/android-sdk"
export ANDROID_SDK_ROOT="$DEV_ROOT/android-sdk"
TAWC_NDK=$(python3 -c "import json; print(json.load(open('runtime/tawcroot/source.json'))['ndkVersion'])")
if [[ ! -d "$ANDROID_HOME/ndk/$TAWC_NDK" ]]; then
  log "installing tawc NDK $TAWC_NDK"
  # One prompt is enough; `yes |` trips pipefail with SIGPIPE (141) after sdkmanager exits.
  printf 'y\n' | "$ANDROID_HOME/cmdline-tools/latest/bin/sdkmanager" --sdk_root="$ANDROID_HOME" \
    "ndk;$TAWC_NDK" >/dev/null
fi
export ANDROID_NDK_HOME="$ANDROID_HOME/ndk/$TAWC_NDK"
printf 'sdk.dir=%s\nflutter.sdk=%s\n' "$ANDROID_HOME" "$DEV_ROOT/flutter" > app/android/local.properties

# GitHub's 16 GB runner needs Gradle/Kotlin heaps bounded for this app.
python3 - <<'PY'
import re
from pathlib import Path
p = Path("app/android/gradle.properties")
s = p.read_text(encoding="utf-8")
s = re.sub(r"^org\.gradle\.jvmargs=.*$",
           "org.gradle.jvmargs=-Xmx6g -XX:MaxMetaspaceSize=1g -XX:ReservedCodeCacheSize=512m",
           s, flags=re.M)
s = re.sub(r"^kotlin\.daemon\.jvmargs=.*$",
           "kotlin.daemon.jvmargs=-Xmx4g -XX:MaxMetaspaceSize=768m",
           s, flags=re.M)
p.write_text(s, encoding="utf-8")
PY

if [[ ! -f app/android/key.properties ]]; then
  echo "fork-build: app/android/key.properties is missing; signing secrets were not prepared" >&2
  exit 1
fi

log "building arm64 runtime"
for attempt in 1 2 3; do
  if bash runtime/build-runtime.sh arm64-v8a > "/tmp/fork-log-runtime-$attempt.txt" 2>&1; then
    tail -12 "/tmp/fork-log-runtime-$attempt.txt"
    break
  fi
  tail -80 "/tmp/fork-log-runtime-$attempt.txt"
  if [[ $attempt -eq 3 ]] || ! grep -qE '429|Too Many Requests|Could not (GET|resolve)' "/tmp/fork-log-runtime-$attempt.txt"; then
    exit 1
  fi
  log "runtime download throttled; retrying in 120s"
  sleep 120
done

log "building arm64 APK with flutter $FLUTTER_VERSION"
for attempt in 1 2 3; do
  if bash tooling/build-apk.sh --release --no-companion --no-star -f arm64 \
      --build-name "$FORK_VERSION" \
      -- --dart-define=DSH_UPDATE_MIRROR= --dart-define=DSH_UPDATE_FEED= --dart-define=DSH_UPDATE_MIRRORS= \
      > "/tmp/fork-log-apk-$attempt.txt" 2>&1; then
    tail -40 "/tmp/fork-log-apk-$attempt.txt"
    break
  fi
  tail -100 "/tmp/fork-log-apk-$attempt.txt"
  if [[ $attempt -eq 3 ]] || ! grep -qE '429|Too Many Requests|Could not (GET|resolve)' "/tmp/fork-log-apk-$attempt.txt"; then
    exit 1
  fi
  log "APK dependency download throttled; retrying in 120s"
  sleep 120
done

log "collecting release assets"
cat > /tmp/fork-release-notes.md <<EOF
DSH Go fork ${FORK_VERSION}

- Fork: https://github.com/${FORK_REPO}
- Upstream: ${UPSTREAM_TAG} (${SOURCE_KIND})
- Flutter ${FLUTTER_VERSION} (Dart 3.15 beta)

This build includes the fork's Dart 3.14.5+ TLS support for login to newer
servers and points in-app updates at the fork's GitHub releases.
EOF
python3 tooling/release_assets.py --delta-from 0 \
  --notes /tmp/fork-release-notes.md --out dist
ls -lh dist
