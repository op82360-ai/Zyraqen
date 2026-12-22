#!/usr/bin/env python3
"""Zyraqen: маленький локальный сервер. Нужен только Python 3.8+, без установки библиотек."""
import getpass
import hmac
import json
import os
import time
import urllib.error
import urllib.parse
import urllib.request
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path

PORT = int(os.environ.get("PORT", 8000))
PASSWORD = os.environ.get("APP_PASSWORD", "")  # задайте для запуска в интернете
MODEL = os.environ.get("ZYRAQEN_MODEL", "claude-sonnet-5-6")
API_URL = "https://api.anthropic.com/v1/messages"
MAX_BODY = 30 * 1024 * 1024
SYSTEM = (
    "Ты Zyraqen, дружелюбный и умный ИИ-помощник. Отвечай на языке пользователя, "
    "ясно и по делу. Если чего-то не знаешь, честно скажи об этом. "
    "Пиши простым текстом без Markdown-разметки."
)
PAGE = Path(__file__).with_name("index.html")
API_KEY = ""


class Handler(BaseHTTPRequestHandler):
    def send(self, code, body, ctype="application/json; charset=utf-8"):
        if isinstance(body, dict):
            body = json.dumps(body, ensure_ascii=False).encode()
        self.send_response(code)
        self.send_header("Content-Type", ctype)
        self.send_header("Content-Length", str(len(body)))
        self.end_headers()
        self.wfile.write(body)

    def local_only(self):
        if PASSWORD:  # в интернете вместо этого проверяется пароль
            return True
        # Чужие сайты не должны тратить ваш ключ через этот сервер
        return self.headers.get("Host") in (f"localhost:{PORT}", f"127.0.0.1:{PORT}")

    def do_GET(self):
        if self.local_only() and self.path == "/":
            self.send(200, PAGE.read_bytes(), "text/html; charset=utf-8")
        else:
            self.send(404, {"error": "Не найдено"})

    def do_POST(self):
        if (not self.local_only() or self.path != "/chat"
                or self.headers.get("Content-Type") != "application/json"):
            return self.send(403, {"error": "Запрещено"})
        given = self.headers.get("X-Password", "")
        if PASSWORD and not hmac.compare_digest(urllib.parse.unquote(given).encode(), PASSWORD.encode()):
            time.sleep(2)  # замедляем подбор пароля
            self.close_connection = True
            return self.send(401, {"error": "Неверный пароль"})
        try:
            size = int(self.headers.get("Content-Length", 0))
            if size > MAX_BODY:
                return self.send(413, {"error": "Слишком большой разговор или файл. Начните новый чат."})
            messages = json.loads(self.rfile.read(size))["messages"]
            payload = {"model": MODEL, "max_tokens": 4096, "system": SYSTEM, "messages": messages}
            request = urllib.request.Request(API_URL, json.dumps(payload).encode(), {
                "x-api-key": API_KEY,
                "anthropic-version": "2023-06-01",
                "content-type": "application/json",
            })
            with urllib.request.urlopen(request, timeout=180) as response:
                data = json.load(response)
            text = "".join(b["text"] for b in data["content"] if b["type"] == "text")
            self.send(200, {"reply": text or "Пустой ответ, попробуйте ещё раз."})
        except urllib.error.HTTPError as e:
            detail = e.read().decode(errors="replace")[:500]
            self.send(502, {"error": f"Ошибка API {e.code}: {detail}"})
        except Exception as e:
            self.send(500, {"error": f"Ошибка: {e}"})


if __name__ == "__main__":
    API_KEY = (os.environ.get("ANTHROPIC_API_KEY")
               or getpass.getpass("Вставьте API-ключ (его не будет видно) и нажмите Enter: ")).strip()
    print(f"Zyraqen запущен. Откройте в браузере: http://localhost:{PORT}")
    ThreadingHTTPServer(("0.0.0.0" if PASSWORD else "127.0.0.1", PORT), Handler).serve_forever()
