#!/bin/sh
# 온다듬.app 실행부: 터미널 창 없이 프로그램을 띄우고 바로 끝난다.
RES="$(cd "$(dirname "$0")/../Resources" && pwd)"
DATA="${ONE_DADEUM_DATA:-$HOME/Library/Application Support/one-dadeum}"
mkdir -p "$DATA"
RELEASE=20261215
VERSION=3.13.18

usable() { [ -x "$1" ] && "$1" -c 'import sys, ssl; sys.exit(sys.version_info < (3, 8))' >/dev/null 2>&1; }

PY=
if [ -z "$ONE_DADEUM_OWN_PYTHON" ]; then
  for p in /opt/homebrew/bin/python3 /usr/local/bin/python3 /Library/Frameworks/Python.framework/Versions/Current/bin/python3; do
    if usable "$p"; then PY=$p; break; fi
  done
fi
if [ -z "$PY" ] && usable "$DATA/python/bin/python3"; then PY="$DATA/python/bin/python3"; fi

# 쓸 수 있는 Python이 없으면 처음 한 번만 내려받는다.
if [ -z "$PY" ]; then
  osascript -e 'display notification "처음 한 번만 필요한 파일을 받습니다. 잠시 뒤 화면이 열립니다." with title "온다듬"' >/dev/null 2>&1 &
  case "$(uname -m)" in arm64) ARCH=aarch64 ;; *) ARCH=x86_64 ;; esac
  URL="https://github.com/astral-sh/python-build-standalone/releases/download/$RELEASE/cpython-$VERSION%2B$RELEASE-$ARCH-apple-darwin-install_only_stripped.tar.gz"
  TMP="$DATA/python.$$"
  mkdir -p "$TMP"
  if curl -fsSL --retry 2 -o "$TMP/python.tar.gz" "$URL" && tar -xzf "$TMP/python.tar.gz" -C "$TMP" && usable "$TMP/python/bin/python3"; then
    rm -rf "$DATA/python"
    mv "$TMP/python" "$DATA/python"
  fi
  rm -rf "$TMP"
  PY="$DATA/python/bin/python3"
  if ! usable "$PY"; then
    osascript -e 'display alert "온다듬" message "필요한 파일을 받지 못했습니다. 인터넷 연결을 확인하고 다시 실행해 주세요."' >/dev/null 2>&1
    exit 1
  fi
fi

nohup "$PY" -B "$RES/one_dadeum.py" >"$DATA/log.txt" 2>&1 </dev/null &
