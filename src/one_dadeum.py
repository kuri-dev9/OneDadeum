#!/usr/bin/env python3
"""온다듬(one-dadeum): USB로 연결된 안드로이드 폰의 카메라 촬영음과 화면 전환 속도를 바꾼다.

  python3 one_dadeum.py                       화면(브라우저)을 띄우고 메뉴에서 골라 바꾼다
  python3 one_dadeum.py --cli                 화면 없이 촬영음만 끄고 종료
  python3 one_dadeum.py --cli --feature anim  화면 없이 화면 전환을 빠르게 하고 종료
  (--cli에 --on을 붙이면 원래대로 되돌린다)

Python 3.8 이상 기본 라이브러리만 쓴다.
"""
import argparse
import json
import os
import platform
import re
import secrets
import shutil
import socket
import subprocess
import sys
import threading
import time
import urllib.request
import webbrowser
import zipfile
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path

VERSION = "1.0.0"     # 기능을 더하면 가운데, 고치기만 하면 끝 숫자를 올린다
HERE = Path(__file__).resolve().parent
WINDOWS = os.name == "nt"
ADB_NAME = "adb.exe" if WINDOWS else "adb"
ADB_URL = "https://dl.google.com/android/repository/platform-tools-latest-%s.zip"
NO_WINDOW = {"creationflags": 0x08000000} if WINDOWS else {}


def data_dir():
    """내려받은 adb와 실행 정보를 두는 곳. 앱 폴더는 쓰기가 막혀 있을 수 있어 따로 둔다."""
    if os.environ.get("ONE_DADEUM_DATA"):
        path = Path(os.environ["ONE_DADEUM_DATA"])
    elif WINDOWS:
        path = Path(os.environ.get("LOCALAPPDATA") or Path.home() / "AppData/Local") / "one-dadeum"
    elif sys.platform == "darwin":
        path = Path.home() / "Library/Application Support/one-dadeum"
    else:
        path = Path.home() / ".local/share/one-dadeum"
    path.mkdir(parents=True, exist_ok=True)
    return path


DATA = data_dir()
RUNNING = DATA / "running.json"


# ---------- adb ----------

def find_adb():
    home = Path.home()
    candidates = [
        os.environ.get("ONE_DADEUM_ADB"),
        DATA / "platform-tools" / ADB_NAME,
        shutil.which("adb"),
        home / "Library/Android/sdk/platform-tools/adb",
        home / "AppData/Local/Android/Sdk/platform-tools/adb.exe",
    ]
    for c in candidates:
        if c and Path(c).is_file():
            return str(c)
    return None


def download_adb():
    """Google 공식 platform-tools를 데이터 폴더에 내려받는다."""
    name = {"Darwin": "darwin", "Windows": "windows"}.get(platform.system(), "linux")
    url = ADB_URL % name
    archive = DATA / "platform-tools.zip.part"
    try:
        try:
            with urllib.request.urlopen(url, timeout=60) as r, open(archive, "wb") as f:
                shutil.copyfileobj(r, f)
        except OSError:
            # Python에 인증서가 없는 경우가 있어 시스템 curl로 다시 시도한다.
            subprocess.run(["curl", "-fsSL", "-o", str(archive), url],
                           check=True, timeout=600, **NO_WINDOW)
        with zipfile.ZipFile(archive) as z:
            z.extractall(DATA)
    finally:
        if archive.exists():
            archive.unlink()
    adb = DATA / "platform-tools" / ADB_NAME
    if not WINDOWS:
        adb.chmod(0o755)
    return str(adb)


def adb_server_running():
    try:
        socket.create_connection(("127.0.0.1", 5037), timeout=0.5).close()
        return True
    except OSError:
        return False


def run(adb, *args, timeout=20):
    p = subprocess.run([adb, *args], stdin=subprocess.DEVNULL, stdout=subprocess.PIPE,
                       stderr=subprocess.STDOUT, timeout=timeout, **NO_WINDOW)
    return p.stdout.decode("utf-8", "replace").strip()


def list_devices(adb):
    devices = []
    for line in run(adb, "devices", "-l", timeout=40).splitlines():
        m = re.match(r"^(\S+)\s+(device|unauthorized|offline|authorizing|connecting|"
                     r"no permissions|recovery|sideload)\b(.*)$", line)
        if m:
            model = re.search(r"model:(\S+)", m.group(3))
            devices.append({"serial": m.group(1), "state": m.group(2),
                            "model": model.group(1).replace("_", " ") if model else "안드로이드 폰"})
    return devices


# ---------- 기능 ----------

# 갤럭시 전용 설정. 1이면 촬영음을 강제로 내고, 0이면 폰의 소리 모드·음량을 따른다.
SHUTTER_KEY = "csc_pref_camera_forced_shuttersound_key"
# 화면 전환 배율. 1이 기본이고 작을수록 빠르다.
ANIM_KEYS = ("window_animation_scale", "transition_animation_scale", "animator_duration_scale")
FEATURES = ("shutter", "anim")
# 갤럭시의 "보안 위험 자동 차단". 삼성이 공개한 이름은 아니라서, 폰에 이미 있을 때만 바꾼다.
BLOCKER_KEY = "rampart_main_switch_enabled"


def read_features(adb, serial):
    """폰의 현재 상태를 읽는다. 기능별 True(적용됨) / False(기본) / None(지원 안 함)"""
    commands = ["getprop ro.product.manufacturer", "settings get system " + SHUTTER_KEY]
    commands += ["settings get global " + k for k in ANIM_KEYS]
    lines = [x.strip() for x in run(adb, "-s", serial, "shell", "; ".join(commands)).splitlines()]
    if len(lines) != len(commands):
        raise OSError("폰의 상태를 읽지 못했습니다")

    def scale(text):
        try:
            return float(text)
        except ValueError:
            return 1.0      # 값이 없으면(null) 기본 속도다
    return {"shutter": lines[1] == "0" if lines[0].lower() == "samsung" else None,
            "anim": all(scale(x) < 1 for x in lines[2:])}


def set_feature(adb, serial, feature, on):
    """설정한 뒤 다시 읽어 확인한다. (읽은 상태, 오류 문구)를 돌려준다."""
    if read_features(adb, serial)[feature] is None:
        return read_features(adb, serial), "이 폰에서는 지원하지 않습니다"
    if feature == "shutter":
        command = "settings put system %s %s" % (SHUTTER_KEY, "0" if on else "1")
    else:
        command = "; ".join("settings put global %s %s" % (k, "0.5" if on else "1.0") for k in ANIM_KEYS)
    out = run(adb, "-s", serial, "shell", command)
    now = read_features(adb, serial)
    if now[feature] == on:
        return now, ""
    return now, "설정하지 못했습니다 (%s)" % (out.splitlines()[0][:120] if out else "값이 바뀌지 않음")


def finish_phone(adb, serial):
    """개발자 옵션과 USB 디버깅을 끄고 보안 위험 자동 차단을 켠다. (끝낸 일 목록, 오류 문구)를 돌려준다.

    USB 디버깅을 끄면 연결이 끊기므로 반드시 마지막에 끈다.
    """
    def shell(command, timeout=20):
        return run(adb, "-s", serial, "shell", command, timeout=timeout)

    read_scales = "; ".join("settings get global " + k for k in ANIM_KEYS)
    scales = shell(read_scales).split()
    out = shell("settings put global development_settings_enabled 0; "
                "settings get global development_settings_enabled").split()
    if out[-1:] != ["0"]:
        return [], "개발자 옵션을 끄지 못했습니다. 나머지는 바꾸지 않았습니다"
    done = [{"text": "개발자 옵션을 껐습니다", "ok": True}]
    # 개발자 옵션을 끌 때 화면 전환 속도가 초기화되는 폰이 있어 원래 값으로 맞춘다.
    if len(scales) == len(ANIM_KEYS) and shell(read_scales).split() != scales:
        shell("; ".join("settings put global %s %s" % (k, v) for k, v in zip(ANIM_KEYS, scales) if v != "null"))

    blocker = shell("settings get secure " + BLOCKER_KEY)
    if blocker == "0":
        try:
            blocker = shell("settings put secure %s 1; settings get secure %s" % (BLOCKER_KEY, BLOCKER_KEY), 8)
        except subprocess.TimeoutExpired:
            blocker = ""
    if blocker == "1":
        done.append({"text": "보안 위험 자동 차단을 켰습니다", "ok": True})
    else:
        done.append({"text": "보안 위험 자동 차단은 폰에서 직접 켜 주세요", "ok": False})

    try:
        shell("settings put global adb_enabled 0", 8)
    except subprocess.TimeoutExpired:
        pass        # 명령이 끝나기 전에 연결이 끊길 수 있다
    for _ in range(16):
        if not any(d["serial"] == serial and d["state"] == "device" for d in list_devices(adb)):
            return done + [{"text": "USB 디버깅을 껐습니다", "ok": True}], ""
        time.sleep(0.5)
    return done, "USB 디버깅이 아직 켜져 있습니다. 다시 시도하거나 폰에서 직접 꺼 주세요"


# ---------- 화면 ----------

class App:
    def __init__(self):
        self.lock = threading.Lock()
        self.adb = None
        self.phase = "준비 중"
        self.error = ""
        self.devices = []
        self.features = {}     # serial -> {기능: True/False/None}
        self.busy = set()      # (serial, 기능)
        self.errors = {}       # (serial, 기능) -> 오류 문구
        self.finished = None   # 마무리한 폰의 {serial, model, steps}. 연결이 끊긴 뒤에도 보여 준다
        self.changes = 0       # 설정을 바꿀 때마다 늘어난다
        self.idle = 0          # 화면에서 소식이 없는 시간(초)
        self.closing_at = None
        self.stop = threading.Event()

    def apply(self, serial, feature, on):
        key = (serial, feature)
        with self.lock:
            if key in self.busy:
                return
            self.busy.add(key)
            self.errors.pop(key, None)
        now, error = None, ""
        try:
            now, error = set_feature(self.adb, serial, feature, on)
        except (OSError, subprocess.SubprocessError):
            error = "폰과 통신하지 못했습니다. 케이블을 확인해 주세요"
        with self.lock:
            self.changes += 1
            self.busy.discard(key)
            if now:
                self.features[serial] = now
            if error:
                self.errors[key] = error

    def finish(self, serial):
        key = (serial, "finish")
        with self.lock:
            if any(k[0] == serial for k in self.busy):
                return
            self.busy.add(key)
            self.errors.pop(key, None)
            model = next((d["model"] for d in self.devices if d["serial"] == serial), "")
        steps, error = [], ""
        try:
            steps, error = finish_phone(self.adb, serial)
        except (OSError, subprocess.SubprocessError):
            error = "폰과 통신하지 못했습니다. 케이블을 확인해 주세요"
        with self.lock:
            self.changes += 1
            self.busy.discard(key)
            if error:
                self.errors[key] = error
            else:
                self.finished = {"serial": serial, "model": model, "steps": steps}
                self.devices = [d for d in self.devices if d["serial"] != serial]
                self.features.pop(serial, None)

    def worker(self):
        try:
            self.adb = find_adb()
            if not self.adb:
                self.phase = "처음 한 번만 연결 도구(adb)를 내려받는 중"
                self.adb = download_adb()
        except Exception as e:
            self.error = "연결 도구(adb)를 받지 못했습니다. 인터넷 연결을 확인하고 다시 실행해 주세요. (%s)" % e
            return
        while not self.stop.is_set():
            before, found, error = self.changes, {}, ""
            try:
                devices = list_devices(self.adb)
            except (OSError, subprocess.SubprocessError) as e:
                devices, error = [], "adb 실행에 실패했습니다. (%s)" % e
            for d in devices:
                if d["state"] == "device":
                    try:
                        found[d["serial"]] = read_features(self.adb, d["serial"])
                    except (OSError, subprocess.SubprocessError):
                        pass    # 연결 직후에는 실패할 수 있다. 다음 번에 다시 읽는다.
            with self.lock:
                self.phase, self.error = "", error
                if before == self.changes:
                    self.devices = devices
                    if found:
                        self.finished = None    # 다시 연결하면 지난 결과는 지운다
                # 읽는 사이에 설정을 바꿨다면 읽은 값이 옛것이므로 버린다.
                if before == self.changes and not self.busy:
                    self.features = found
                    self.errors = {k: v for k, v in self.errors.items() if k[0] in found}
            self.stop.wait(1.5)

    def state(self):
        with self.lock:
            devices = []
            for d in self.devices:
                values = self.features.get(d["serial"])
                devices.append(dict(d, features=values and {
                    f: {"on": values.get(f), "busy": (d["serial"], f) in self.busy,
                        "error": self.errors.get((d["serial"], f), "")} for f in FEATURES + ("finish",)}))
            return {"phase": self.phase, "error": self.error, "devices": devices, "finished": self.finished}

    def watch_page(self):
        """화면을 닫으면 프로그램도 끝낸다."""
        while not self.stop.wait(1):
            # 시계 대신 횟수를 세어, 컴퓨터가 잠들었다 깨어나도 바로 꺼지지 않게 한다.
            # 가려진 탭은 브라우저가 요청을 늦추므로 넉넉히 기다린다.
            self.idle += 1
            if (self.closing_at and time.time() > self.closing_at) or self.idle > 600:
                self.stop.set()


def make_handler(app, token):
    html = (HERE / "page.html").read_text(encoding="utf-8").replace("__VERSION__", VERSION)

    class Handler(BaseHTTPRequestHandler):
        def log_message(self, *args):
            pass

        def reply(self, code, body=b"", kind="application/json"):
            self.send_response(code)
            self.send_header("Content-Type", kind + "; charset=utf-8")
            self.send_header("Content-Length", str(len(body)))
            self.send_header("Cache-Control", "no-store")
            self.end_headers()
            self.wfile.write(body)

        def allowed(self):
            return secrets.compare_digest(self.headers.get("X-Token", ""), token)

        def seen(self):
            app.idle, app.closing_at = 0, None

        def do_GET(self):
            if self.path == "/?t=" + token:
                self.seen()
                self.reply(200, html.replace("__TOKEN__", token).encode(), "text/html")
            elif self.path == "/ping" and self.allowed():
                self.seen()
                self.reply(200)
            elif self.path == "/state" and self.allowed():
                self.seen()
                self.reply(200, json.dumps(app.state(), ensure_ascii=False).encode())
            else:
                self.reply(403)

        def do_POST(self):
            body = self.rfile.read(min(int(self.headers.get("Content-Length") or 0), 4096))
            if self.path == "/bye?t=" + token:
                app.closing_at = time.time() + 5   # 새로고침이면 곧 다시 요청이 온다
                return self.reply(204)
            if not self.allowed():
                return self.reply(403)
            if self.path == "/quit":
                self.reply(204)
                app.stop.set()
            elif self.path == "/set":
                try:
                    req = json.loads(body)
                    serial, feature, on = req["serial"], req["feature"], bool(req["on"])
                except (ValueError, KeyError, TypeError):
                    return self.reply(400)
                if feature not in FEATURES or serial not in [d["serial"] for d in app.devices if d["state"] == "device"]:
                    return self.reply(404)
                app.apply(serial, feature, on)
                self.reply(204)
            elif self.path == "/finish":
                try:
                    serial = json.loads(body)["serial"]
                except (ValueError, KeyError, TypeError):
                    return self.reply(400)
                if serial not in [d["serial"] for d in app.devices if d["state"] == "device"]:
                    return self.reply(404)
                app.finish(serial)
                self.reply(204)
            else:
                self.reply(404)
    return Handler


def show(url):
    if sys.platform == "darwin":
        subprocess.run(["open", url], check=False)
    else:
        webbrowser.open(url)


def alert(text):
    """화면을 띄우지 못했을 때 알림창으로 알린다."""
    if WINDOWS:
        import ctypes
        ctypes.windll.user32.MessageBoxW(None, text, "온다듬", 0x10)
    elif sys.platform == "darwin":
        subprocess.run(["osascript", "-e", "on run a", "-e",
                        'display alert "온다듬" message (item 1 of a)', "-e", "end run", text], check=False)
    else:
        print(text)


def reopen_running():
    """이미 실행 중이면 새로 띄우지 않고 그 화면을 다시 연다."""
    try:
        info = json.loads(RUNNING.read_text(encoding="utf-8"))
        base = "http://127.0.0.1:%d" % info["port"]
        req = urllib.request.Request(base + "/ping", headers={"X-Token": info["token"]})
        direct = urllib.request.build_opener(urllib.request.ProxyHandler({}))
        with direct.open(req, timeout=2):
            pass
    except (OSError, ValueError, KeyError, TypeError):
        return False
    show(base + "/?t=" + info["token"])
    return True


def run_ui(open_browser=True):
    app, token = App(), secrets.token_urlsafe(16)
    server = ThreadingHTTPServer(("127.0.0.1", 0), make_handler(app, token))
    server.daemon_threads = True
    for target in (server.serve_forever, app.worker, app.watch_page):
        threading.Thread(target=target, daemon=True).start()
    port = server.server_address[1]
    url = "http://127.0.0.1:%d/?t=%s" % (port, token)
    if open_browser:
        RUNNING.touch(mode=0o600)
        RUNNING.write_text(json.dumps({"port": port, "token": token}), encoding="utf-8")
        show(url)
    else:
        print(url, flush=True)
    try:
        while not app.stop.wait(0.5):
            pass
    except KeyboardInterrupt:
        app.stop.set()
    if open_browser:
        try:
            RUNNING.unlink()
        except OSError:
            pass
    time.sleep(0.3)
    return app.adb, 0


def run_cli(feature, on, wait):
    adb = find_adb()
    if not adb:
        print("연결 도구(adb)를 내려받는 중...", flush=True)
        adb = download_adb()
    print("폰을 찾는 중...", flush=True)
    end, asked = time.time() + wait, False
    while True:
        devices = list_devices(adb)
        ready = [d for d in devices if d["state"] == "device"]
        if ready:
            break
        if not asked and any(d["state"] == "unauthorized" for d in devices):
            print("폰 화면에 뜬 'USB 디버깅 허용'을 눌러 주세요.", flush=True)
            asked = True
        if time.time() > end:
            print("연결된 폰이 없습니다. 케이블과 USB 디버깅 설정을 확인해 주세요.")
            return adb, 1
        time.sleep(1)
    code = 0
    for d in ready:
        now, error = set_feature(adb, d["serial"], feature, on)
        label = {"shutter": ("촬영음 켜짐", "촬영음 꺼짐 (폰을 진동이나 무음으로 두세요)"),
                 "anim": ("화면 전환 기본 속도", "화면 전환 빠름")}[feature][bool(now[feature])]
        print("%s: %s" % (d["model"], error or label))
        code = 1 if error else code
    return adb, code


def main():
    for stream in (sys.stdout, sys.stderr):
        if stream and hasattr(stream, "reconfigure"):
            stream.reconfigure(errors="replace")
    p = argparse.ArgumentParser(description="USB로 연결된 안드로이드 폰의 설정을 바꾼다")
    p.add_argument("--cli", action="store_true", help="화면 없이 설정만 하고 끝낸다")
    p.add_argument("--on", action="store_true", help="--cli와 함께: 원래대로 되돌린다")
    p.add_argument("--feature", choices=FEATURES, default="shutter",
                   help="--cli와 함께: shutter(촬영음 끄기, 기본값) 또는 anim(화면 전환 빠르게)")
    p.add_argument("--wait", type=int, default=30, help="--cli에서 폰을 기다리는 시간(초)")
    p.add_argument("--no-browser", action="store_true", help="브라우저를 열지 않고 주소만 출력한다")
    a = p.parse_args()
    if a.on and not a.cli:
        p.error("--on은 --cli와 함께 써야 합니다")
    if not a.cli and not a.no_browser and reopen_running():
        return
    was_running = adb_server_running()
    adb, code = None, 1
    try:
        adb, code = run_cli(a.feature, not a.on, a.wait) if a.cli else run_ui(not a.no_browser)
    except KeyboardInterrupt:
        pass
    except (OSError, subprocess.SubprocessError, zipfile.BadZipFile) as e:
        if a.cli:
            print("실패했습니다: %s" % e)
        else:
            alert("실행하지 못했습니다. (%s)" % e)
    finally:
        # 이 프로그램이 띄운 adb만 정리한다. 원래 떠 있던 것은 그대로 둔다.
        adb = adb or find_adb()
        if adb and not was_running:
            try:
                run(adb, "kill-server", timeout=5)
            except (OSError, subprocess.SubprocessError):
                pass
    sys.exit(code)


if __name__ == "__main__":
    main()
