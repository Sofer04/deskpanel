"""DeskPanel: read-only LAN dashboard. Account setup is restricted to this PC."""
import argparse
import datetime as dt
import io
import ipaddress
import json
import os
from pathlib import Path
import queue
import secrets
import shutil
import socket
import subprocess
import threading
import time
from http.cookies import SimpleCookie
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from urllib.parse import urlparse, quote

import keyring
import psutil
import requests

ROOT = Path(__file__).resolve().parent
DATA = ROOT / "data"
DATA.mkdir(exist_ok=True)
CONFIG_PATH = DATA / "settings.json"
TOKEN_PATH = DATA / "pairing.key"
TOKEN = TOKEN_PATH.read_text().strip() if TOKEN_PATH.exists() else secrets.token_urlsafe(32)
TOKEN_PATH.write_text(TOKEN)
LOCK = threading.RLock()
CONFIG = json.loads(CONFIG_PATH.read_text(encoding="utf-8")) if CONFIG_PATH.exists() else {}
STATE = {"pc": {}, "weather": {"status": "unconfigured"}, "calendar": {"status": "unconfigured"}, "codex": {"status": "loading"}}
STOP = threading.Event()
FLAGS = getattr(subprocess, "CREATE_NO_WINDOW", 0)
HTTP = requests.Session()


def now():
    return dt.datetime.now(dt.timezone.utc).isoformat()


def publish(key, value):
    with LOCK:
        STATE[key] = value


def failed(key, message):
    with LOCK:
        old = STATE[key]
        STATE[key] = {**old, "status": "error", "error": message, "attempted_at": now()}


def metrics_loop():
    psutil.cpu_percent(percpu=True)
    previous_io = psutil.disk_io_counters(perdisk=True) or {}
    previous_net = psutil.net_io_counters()
    stamp = time.monotonic()
    while not STOP.wait(2):
        try:
            elapsed = max(time.monotonic() - stamp, .01)
            stamp = time.monotonic()
            cpu = psutil.cpu_percent(percpu=True)
            mem = psutil.virtual_memory()
            disks = []
            for part in psutil.disk_partitions():
                try:
                    if 'cdrom' in part.opts:
                        continue
                    usage = psutil.disk_usage(part.mountpoint)
                    disks.append({"name": part.device, "total": usage.total, "used": usage.used,
                                  "free": usage.free, "percent": usage.percent})
                except (OSError, PermissionError):
                    continue
            counters = psutil.disk_io_counters(perdisk=True) or {}
            disk_io = []
            for name, value in counters.items():
                old = previous_io.get(name, value)
                disk_io.append({"name": name, "read": max(0, value.read_bytes-old.read_bytes)/elapsed,
                                "write": max(0, value.write_bytes-old.write_bytes)/elapsed})
            previous_io = counters
            net = psutil.net_io_counters()
            network = {"receive": max(0, net.bytes_recv-previous_net.bytes_recv)/elapsed,
                       "send": max(0, net.bytes_sent-previous_net.bytes_sent)/elapsed}
            previous_net = net
            publish("pc", {"status": "ok", "updated_at": now(), "name": socket.gethostname(),
                          "cpu": round(sum(cpu)/len(cpu), 1) if cpu else None, "cores": cpu,
                          "memory": {"percent": mem.percent, "used": mem.total-mem.available, "total": mem.total},
                          "disks": disks, "disk_io": disk_io, "network": network,
                          "uptime": max(0, time.time()-psutil.boot_time())})
        except Exception:
            failed("pc", "Не удалось прочитать показатели Windows")


def gpu():
    exe = shutil.which("nvidia-smi")
    if not exe:
        return {"status": "unavailable", "error": "Датчики GPU недоступны (поддерживается NVIDIA с nvidia-smi)"}
    try:
        raw = subprocess.check_output([exe, '--query-gpu=name,utilization.gpu,memory.used,memory.total,temperature.gpu',
                                       '--format=csv,noheader,nounits'], creationflags=FLAGS, timeout=8, text=True)
        rows = []
        for line in raw.strip().splitlines():
            name, util, used, total, temp = [v.strip() for v in line.split(',')]
            def number(s):
                try:
                    return float(s)
                except ValueError:
                    return None
            rows.append({"name": name, "percent": number(util), "used_mb": number(used),
                         "total_mb": number(total), "temperature": number(temp)})
        return {"status": "ok", "items": rows, "updated_at": now()}
    except Exception:
        return {"status": "unavailable", "error": "Драйвер не предоставил данные GPU"}


def weather():
    with LOCK:
        location = CONFIG.get("location")
    if not location:
        return {"status": "unconfigured"}
    response = HTTP.get("https://api.open-meteo.com/v1/forecast", params={
        "latitude": location["latitude"], "longitude": location["longitude"],
        "current": "temperature_2m,apparent_temperature,weather_code,wind_speed_10m",
        "daily": "temperature_2m_max,temperature_2m_min,weather_code", "forecast_days": 3,
        "timezone": "auto", "wind_speed_unit": "ms"}, timeout=20)
    response.raise_for_status()
    data = response.json()
    return {"status": "ok", "location": location["name"], "current": data["current"],
            "daily": data["daily"], "timezone": data["timezone"], "updated_at": now()}


def calendar():
    import caldav
    with LOCK:
        username = CONFIG.get("apple_account", "")
    if not username:
        return {"status": "unconfigured"}
    password = keyring.get_password("DeskPanel.iCloud", username)
    if not password:
        return {"status": "error", "error": "Повторно сохраните пароль приложения на ПК"}
    start = dt.datetime.now().astimezone()
    end = start + dt.timedelta(days=7)
    items = []
    with caldav.DAVClient(url="https://caldav.icloud.com/", username=username, password=password, timeout=20) as client:
        for cal in client.principal().calendars():
            for event in cal.search(start=start, end=end, event=True, expand=True):
                for component in event.icalendar_instance.walk("VEVENT"):
                    if str(component.get("STATUS", "")) == "CANCELLED":
                        continue
                    when = component.decoded("DTSTART")
                    finish = component.decoded("DTEND", None)
                    all_day = not isinstance(when, dt.datetime)
                    if finish is None:
                        duration = component.decoded("DURATION", None)
                        if duration:
                            finish = when + duration
                        elif all_day:
                            finish = when + dt.timedelta(days=1)
                    if not all_day and when.tzinfo is None:
                        when = when.astimezone()
                    if isinstance(finish, dt.datetime) and finish.tzinfo is None:
                        finish = finish.astimezone()
                    items.append({"title": str(component.get("SUMMARY", "Без названия")),
                                  "start": when.isoformat(), "end": finish.isoformat() if finish else None,
                                  "all_day": all_day, "calendar": cal.name or "iCloud"})
    def event_stamp(event):
        value = event["start"]
        return dt.datetime.fromisoformat(value + "T00:00:00" if len(value) == 10 else value).timestamp()
    items.sort(key=event_stamp)
    return {"status": "ok", "items": items[:40], "updated_at": now(), "days": 7}


def codex():
    exe = shutil.which("codex")
    if not exe:
        return {"status": "unavailable", "error": "Codex CLI не найден. Установите CLI и войдите в тот же аккаунт"}
    process = subprocess.Popen([exe, "app-server"], stdin=subprocess.PIPE, stdout=subprocess.PIPE,
                               stderr=subprocess.DEVNULL, text=True, encoding="utf-8", creationflags=FLAGS)
    messages = queue.Queue()
    def reader():
        for line in process.stdout:
            try:
                messages.put(json.loads(line))
            except ValueError:
                pass
        messages.put({"error": {"message": "Codex завершился"}})
    threading.Thread(target=reader, daemon=True).start()
    def send(value):
        process.stdin.write(json.dumps(value) + "\n")
        process.stdin.flush()
    def receive(request_id):
        deadline = time.monotonic()+25
        while time.monotonic() < deadline:
            message = messages.get(timeout=max(.01, deadline-time.monotonic()))
            if message.get("id") == request_id:
                if "error" in message:
                    raise RuntimeError("Codex отклонил запрос лимитов. Проверьте вход в CLI")
                return message["result"]
        raise TimeoutError()
    try:
        send({"id": 1, "method": "initialize", "params": {"clientInfo": {"name": "deskpanel", "title": "DeskPanel", "version": "1.0.0"}}})
        receive(1)
        send({"method": "initialized", "params": {}})
        send({"id": 2, "method": "account/rateLimits/read", "params": {}})
        result = receive(2)
        buckets = result.get("rateLimitsByLimitId") or {}
        if not buckets and result.get("rateLimits"):
            buckets = {"codex": result["rateLimits"]}
        if not buckets:
            return {"status": "unavailable", "error": "Аккаунт не предоставил данные о лимитах"}
        # Whitelist quota fields: no authentication or account details leave this process.
        clean = []
        for bucket_id, bucket in buckets.items():
            row = {"id": bucket_id, "name": bucket.get("limitName") or bucket_id, "windows": []}
            for key in ("primary", "secondary"):
                value = bucket.get(key)
                if value and isinstance(value.get("usedPercent"), (float, int)):
                    row["windows"].append({"used": value["usedPercent"],
                                           "remaining": max(0, min(100, 100-value["usedPercent"])),
                                           "minutes": value.get("windowDurationMins"), "resets_at": value.get("resetsAt")})
            if row["windows"]:
                clean.append(row)
        return {"status": "ok" if clean else "unavailable", "buckets": clean, "updated_at": now()}
    finally:
        process.terminate()
        try:
            process.wait(timeout=5)
        except subprocess.TimeoutExpired:
            process.kill()
            process.wait()
        process.stdin.close()
        process.stdout.close()


def worker(key, callback, interval, error):
    while not STOP.is_set():
        with LOCK:
            settings_snapshot = dict(CONFIG)
        try:
            value = callback()
            with LOCK:
                if key not in ("weather", "calendar") or settings_snapshot == CONFIG:
                    publish(key, value)
        except Exception:
            with LOCK:
                if key not in ("weather", "calendar") or settings_snapshot == CONFIG:
                    failed(key, error)
        STOP.wait(interval)


def local_ip():
    candidates = []
    for entries in psutil.net_if_addrs().values():
        for item in entries:
            if item.family == socket.AF_INET:
                ip = ipaddress.ip_address(item.address)
                if ip.is_private and not ip.is_loopback and not ip.is_link_local:
                    candidates.append(item.address)
    return sorted(set(candidates), key=lambda s: (not s.startswith("192.168."), s))


class Handler(BaseHTTPRequestHandler):
    def log_message(self, *_):
        pass  # URLs and pairing tokens are never logged.

    def is_local(self):
        host = urlparse("http://"+self.headers.get("Host", "")).hostname
        return self.client_address[0] in ("127.0.0.1", "::1") and host in ("127.0.0.1", "localhost", "::1")

    def authorized(self):
        try:
            cookie = SimpleCookie(self.headers.get("Cookie", ""))
            return "deskpanel" in cookie and secrets.compare_digest(cookie["deskpanel"].value, TOKEN)
        except Exception:
            return False

    def reply(self, body, status=200, mime="application/json; charset=utf-8", cookie=None):
        if not isinstance(body, bytes):
            body = json.dumps(body, ensure_ascii=False, allow_nan=False).encode("utf-8")
        self.send_response(status)
        for key, value in {"Content-Type": mime, "Content-Length": str(len(body)), "Cache-Control": "no-store",
                           "X-Content-Type-Options": "nosniff", "Referrer-Policy": "no-referrer",
                           "Content-Security-Policy": "default-src 'self'; style-src 'self' 'unsafe-inline'; img-src 'self' data:; connect-src 'self'; frame-ancestors 'none'"}.items():
            self.send_header(key, value)
        if cookie:
            self.send_header("Set-Cookie", cookie)
        self.end_headers()
        self.wfile.write(body)

    def do_GET(self):
        path = urlparse(self.path).path
        if path == "/api/android-link":
            if not self.authorized():
                return self.reply({"error": "Сначала подключите браузер к панели"}, 401)
            host = self.headers.get("Host", "")
            try:
                address = urlparse("http://" + host)
                ip = ipaddress.ip_address(address.hostname or "")
                if ip.version != 4 or not (ip in ipaddress.ip_network("192.168.0.0/16")
                    or ip in ipaddress.ip_network("10.0.0.0/8") or ip in ipaddress.ip_network("172.16.0.0/12")):
                    raise ValueError()
                if address.port != self.server.server_port or address.username or address.password or address.path:
                    raise ValueError()
            except ValueError:
                return self.reply({"error": "Откройте панель по домашнему IP-адресу ПК"}, 400)
            target = f"http://{address.hostname}:{address.port}/#key={TOKEN}"
            return self.reply({"url": "deskpanel://connect?url=" + quote(target, safe="")})
        if path == "/api/state":
            if not self.authorized():
                return self.reply({"error": "Откройте ссылку подключения с ПК"}, 401)
            with LOCK:
                value = {**STATE, "server_time": now(), "local": self.is_local(),
                         "configured": {"calendar": bool(CONFIG.get("apple_account")), "weather": bool(CONFIG.get("location"))}}
                return self.reply(value)
        if path in ("/api/pairing", "/api/qr"):
            if not self.is_local():
                return self.reply({"error": "Только на ПК"}, 403)
            ips = local_ip()
            links = [f"http://{ip}:{self.server.server_port}/#key={TOKEN}" for ip in ips]
            if path == "/api/pairing":
                return self.reply({"links": links})
            import qrcode
            buffer = io.BytesIO()
            qrcode.make(links[0] if links else f"http://127.0.0.1:{self.server.server_port}/#key={TOKEN}").save(buffer, format="PNG")
            return self.reply(buffer.getvalue(), mime="image/png")
        if path == "/api/settings":
            if not self.is_local() or not self.authorized():
                return self.reply({"error": "Настройки доступны только на ПК"}, 403)
            with LOCK:
                return self.reply(CONFIG)
        if path.startswith("/api/"):
            return self.reply({"error": "Не найдено"}, 404)
        target = (ROOT / "dist" / path.lstrip("/")).resolve()
        if path in ("/", "/setup"):
            target = ROOT / "dist/index.html"
        if not target.is_relative_to((ROOT / "dist").resolve()) or not target.is_file():
            return self.reply({"error": "Файл не найден. Выполните сборку интерфейса"}, 404)
        import mimetypes
        return self.reply(target.read_bytes(), mime=mimetypes.guess_type(str(target))[0] or "application/octet-stream")

    def do_POST(self):
        origin = self.headers.get("Origin")
        if origin and origin != "http://"+self.headers.get("Host", ""):
            return self.reply({"error": "Недопустимый источник"}, 403)
        if self.headers.get("Content-Type", "").split(";")[0] != "application/json":
            return self.reply({"error": "Ожидается JSON"}, 415)
        try:
            length = int(self.headers.get("Content-Length", 0))
            if not 0 < length < 8192:
                return self.reply({"error": "Неверный размер"}, 400)
            body = json.loads(self.rfile.read(length))
            if not isinstance(body, dict):
                raise ValueError()
        except (ValueError, json.JSONDecodeError):
            return self.reply({"error": "Неверные данные"}, 400)
        path = urlparse(self.path).path
        if path == "/api/pair":
            value = body.get("key", "")
            if not isinstance(value, str) or not secrets.compare_digest(value, TOKEN):
                return self.reply({"error": "Неверная ссылка подключения"}, 403)
            return self.reply({"ok": True}, cookie=f"deskpanel={TOKEN}; HttpOnly; SameSite=Strict; Path=/; Max-Age=31536000")
        if path == "/api/stop":
            if not self.is_local() or not self.authorized():
                return self.reply({"error": "Остановка доступна только на ПК"}, 403)
            self.reply({"ok": True})
            threading.Thread(target=self.server.shutdown, daemon=True).start()
            return
        if path != "/api/settings":
            return self.reply({"error": "Не найдено"}, 404)
        if not self.is_local() or not self.authorized():
            return self.reply({"error": "Настройки доступны только на ПК"}, 403)
        try:
            with LOCK:
                updated = dict(CONFIG)
            if "city" in body and body["city"].strip():
                response = HTTP.get("https://geocoding-api.open-meteo.com/v1/search", params={"name": body["city"].strip(), "count": 1, "language": "ru"}, timeout=15)
                response.raise_for_status()
                results = response.json().get("results", [])
                if not results:
                    return self.reply({"error": "Город не найден"}, 400)
                place = results[0]
                updated["location"] = {"name": ", ".join(filter(None, [place["name"], place.get("admin1"), place.get("country")])),
                                       "latitude": place["latitude"], "longitude": place["longitude"]}
            if body.get("disconnect_calendar"):
                account = updated.pop("apple_account", "")
                if account:
                    try:
                        keyring.delete_password("DeskPanel.iCloud", account)
                    except keyring.errors.PasswordDeleteError:
                        pass
            elif body.get("apple_account"):
                account = body["apple_account"].strip()
                password = body.get("password", "").strip()
                if not password and account != updated.get("apple_account"):
                    return self.reply({"error": "Введите пароль приложения Apple"}, 400)
                if password:
                    keyring.set_password("DeskPanel.iCloud", account, password)
                updated["apple_account"] = account
            temporary = CONFIG_PATH.with_suffix(".tmp")
            temporary.write_text(json.dumps(updated, ensure_ascii=False), encoding="utf-8")
            temporary.replace(CONFIG_PATH)
            with LOCK:
                CONFIG.clear()
                CONFIG.update(updated)
                STATE["calendar"] = {"status": "loading" if updated.get("apple_account") else "unconfigured"}
                STATE["weather"] = {"status": "loading" if updated.get("location") else "unconfigured"}
            # Refresh happens in separate threads so the settings request stays responsive.
            for key, fn in (("calendar", calendar), ("weather", weather)):
                def refresh(k=key, f=fn):
                    try:
                        value = f()
                        with LOCK:
                            if updated == CONFIG:
                                publish(k, value)
                    except Exception:
                        with LOCK:
                            if updated == CONFIG:
                                failed(k, "Не удалось подключиться. Проверьте настройки и интернет")
                threading.Thread(target=refresh, daemon=True).start()
            return self.reply({"ok": True, "location": updated.get("location")})
        except Exception:
            return self.reply({"error": "Не удалось сохранить настройки. Проверьте интернет и хранилище паролей Windows"}, 400)


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--port", type=int, default=8765)
    parser.add_argument("--bind", default="0.0.0.0")
    parser.add_argument("--open", action="store_true")
    args = parser.parse_args()
    jobs = [("pc", metrics_loop, 0, ""),
            ("gpu", gpu, 10, "Нет данных GPU"),
            ("weather", weather, 900, "Не удалось обновить погоду"),
            ("calendar", calendar, 300, "Не удалось обновить iCloud. Проверьте пароль приложения и интернет"),
            ("codex", codex, 60, "Нет ответа Codex. Проверьте вход в CLI и интернет")]
    for key, fn, interval, error in jobs:
        target = fn if key == "pc" else lambda k=key, f=fn, i=interval, e=error: worker(k, f, i, e)
        threading.Thread(target=target, daemon=True).start()
    server = ThreadingHTTPServer((args.bind, args.port), Handler)
    print(f"DeskPanel: http://127.0.0.1:{args.port}/setup", flush=True)
    print("Остановить: Ctrl+C. Подключение телефона — на странице настройки.", flush=True)
    if args.open:
        import webbrowser
        webbrowser.open(f"http://127.0.0.1:{args.port}/setup#key={TOKEN}")
    try:
        server.serve_forever()
    except KeyboardInterrupt:
        pass
    finally:
        STOP.set()
        server.server_close()


if __name__ == "__main__":
    main()
