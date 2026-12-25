#!/bin/bash
# 맥에서 실행: dist/에 맥용 앱과 윈도우용 폴더, 나눠 줄 zip을 만든다.
# 윈도우용 exe를 만드는 zig와 윈도우용 Python은 .cache/에 한 번만 내려받는다.
set -euo pipefail
cd "$(dirname "$0")"
CACHE=.cache; PYVER=3.13.5
VERSION=$(sed -n 's/^VERSION = "\(.*\)".*/\1/p' src/one_dadeum.py)
mkdir -p $CACHE; rm -rf dist; mkdir -p dist

[ -x $CACHE/venv/bin/python ] || python3 -m venv $CACHE/venv
$CACHE/venv/bin/python -c 'import ziglang' 2>/dev/null || $CACHE/venv/bin/pip -q install --disable-pip-version-check ziglang
[ -f $CACHE/python-$PYVER.zip ] || { curl -fsSL -o $CACHE/part https://www.python.org/ftp/python/$PYVER/python-$PYVER-embed-amd64.zip && mv $CACHE/part $CACHE/python-$PYVER.zip; }

# 맥
APP=dist/온다듬.app/Contents
mkdir -p $APP/MacOS $APP/Resources
sed "s/__VERSION__/$VERSION/" packaging/Info.plist > $APP/Info.plist
install -m 755 packaging/mac-launch.sh $APP/MacOS/one-dadeum
cp src/one_dadeum.py src/page.html packaging/icon.icns $APP/Resources/
codesign --force -s - dist/온다듬.app 2>/dev/null
ditto -c -k --keepParent dist/온다듬.app dist/OneDadeum-mac-v$VERSION.zip

# 윈도우
WIN=dist/온다듬-윈도우
mkdir -p $WIN/app/python
unzip -q $CACHE/python-$PYVER.zip -d $WIN/app/python
cp src/one_dadeum.py src/page.html $WIN/app/
(cd packaging && ../$CACHE/venv/bin/python -m ziglang rc /:auto-includes none /fo ../$CACHE/icon.res icon.rc >/dev/null)
$CACHE/venv/bin/python -m ziglang cc -target x86_64-windows-gnu -Os -s -Wl,--subsystem,windows \
  packaging/launcher.c $CACHE/icon.res -o $WIN/온다듬.exe
rm -f $WIN/*.pdb
python3 -c 'import shutil, sys; shutil.make_archive(sys.argv[1], "zip", "dist", "온다듬-윈도우")' "dist/OneDadeum-windows-v$VERSION"
ls -lh dist
