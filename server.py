from __future__ import annotations

import html
import math
import random
import sys
from http import HTTPStatus
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from string import Template
from typing import Any
from urllib.parse import parse_qs, urlparse


ROOT = Path(__file__).resolve().parent
TEMPLATES = ROOT / "templates"
HOST = "127.0.0.1"
PORT = int(sys.argv[1]) if len(sys.argv) > 1 else 8000


def esc(value: Any) -> str:
    return html.escape(str(value), quote=True)


def form_value(form: dict[str, list[str]], name: str, default: str) -> str:
    return form.get(name, [default])[0]


def fmt(value: float, digits: int = 6) -> str:
    return f"{value:.{digits}f}"


def render_template(name: str, **context: Any) -> str:
    template = Template((TEMPLATES / name).read_text(encoding="utf-8"))
    return template.safe_substitute({key: str(value) for key, value in context.items()})


def render_page(title: str, active: str, content: str) -> str:
    return render_template(
        "base.html",
        title=esc(title),
        active_home="is-active" if active == "home" else "",
        active_channel="is-active" if active == "channel" else "",
        active_rsa="is-active" if active == "rsa" else "",
        content=content,
    )


def binary_entropy(x: float) -> float:
    if x <= 0 or x >= 1:
        return 0.0
    return -x * math.log2(x) - (1 - x) * math.log2(1 - x)


def calculate_channel(n: float, p: float, m: float) -> dict[str, float]:
    if n < 0:
        raise ValueError("N должно быть неотрицательным.")
    if not 0 <= p <= 1 or not 0 <= m <= 1:
        raise ValueError("P и M должны быть в диапазоне от 0 до 1.")
    if p + m > 1:
        raise ValueError("Некорректная модель: сумма P + M не может быть больше 1.")

    recognized = 1 - m
    conditional_error = 0.0 if recognized == 0 else p / recognized
    capacity_symbol = 0.0 if recognized == 0 else recognized * (1 - binary_entropy(conditional_error))

    return {
        "recognized": recognized,
        "conditional_error": conditional_error,
        "capacity_symbol": capacity_symbol,
        "capacity_time": n * capacity_symbol,
    }


def gcd(a: int, b: int) -> int:
    while b:
        a, b = b, a % b
    return abs(a)


def extended_gcd(a: int, b: int) -> tuple[int, int, int]:
    if b == 0:
        return a, 1, 0
    divisor, x, y = extended_gcd(b, a % b)
    return divisor, y, x - (a // b) * y


def mod_inverse(value: int, modulus: int) -> int:
    divisor, x, _ = extended_gcd(value, modulus)
    if divisor != 1:
        raise ValueError("Обратный элемент не существует: e и φ(n) не взаимно простые.")
    return x % modulus


def is_prime(value: int) -> bool:
    if value < 2:
        return False
    if value in (2, 3):
        return True
    if value % 2 == 0:
        return False

    divisor = 3
    while divisor * divisor <= value:
        if value % divisor == 0:
            return False
        divisor += 2
    return True


def generate_prime() -> int:
    candidate = random.randrange(1001, 9000, 2)
    while not is_prime(candidate):
        candidate += 2
        if candidate > 9000:
            candidate = 1001
    return candidate


def generate_rsa_inputs() -> tuple[int, int, int]:
    while True:
        p, q, e = generate_prime(), generate_prime(), 65537
        if p != q and gcd(e, (p - 1) * (q - 1)) == 1:
            return p, q, e


def build_rsa_keys(p: int, q: int, e: int) -> dict[str, int]:
    if p == q:
        raise ValueError("p и q должны быть разными простыми числами.")
    if not is_prime(p) or not is_prime(q):
        raise ValueError("p и q должны быть простыми числами.")

    n = p * q
    phi = (p - 1) * (q - 1)

    if n <= 255:
        raise ValueError("n должно быть больше 255, чтобы шифровать байты текста.")
    if e <= 1 or e >= phi or gcd(e, phi) != 1:
        raise ValueError("e должно быть больше 1, меньше φ(n) и взаимно просто с φ(n).")

    return {"n": n, "phi": phi, "e": e, "d": mod_inverse(e, phi)}


def run_rsa(p: int, q: int, e: int, message: str) -> dict[str, Any]:
    keys = build_rsa_keys(p, q, e)
    message_bytes = message.encode("utf-8")
    encrypted = [pow(byte, keys["e"], keys["n"]) for byte in message_bytes]
    decrypted = bytes(pow(block, keys["d"], keys["n"]) for block in encrypted).decode("utf-8")
    return {**keys, "encrypted": encrypted, "decrypted": decrypted, "byte_count": len(message_bytes)}


def result_box(kind: str, text: str) -> str:
    return f'<div class="notice notice--{kind}">{esc(text)}</div>'


def render_home() -> str:
    return render_page("Главная", "home", render_template("home.html"))


def render_channel(form: dict[str, list[str]] | None = None) -> str:
    form = form or {}
    n = form_value(form, "n", "1000")
    p = form_value(form, "p", "0.05")
    m = form_value(form, "m", "0.10")
    result_html = result_box("muted", "Введите параметры и нажмите кнопку расчета.")

    if form:
        try:
            result = calculate_channel(float(n), float(p), float(m))
            result_html = render_template(
                "channel_result.html",
                capacity_symbol=esc(f'{fmt(result["capacity_symbol"])} бит/сигнал'),
                capacity_time=esc(f'{fmt(result["capacity_time"])} бит/ед. времени'),
                recognized=esc(f'{fmt(result["recognized"] * 100, 3)}%'),
                conditional_error=esc(fmt(result["conditional_error"])),
            )
        except ValueError as error:
            result_html = result_box("error", str(error))

    content = render_template("channel.html", n=esc(n), p=esc(p), m=esc(m), result=result_html)
    return render_page("Канал связи", "channel", content)


def render_rsa(form: dict[str, list[str]] | None = None) -> str:
    form = form or {}
    action = form_value(form, "action", "")

    if action == "generate":
        p_value, q_value, e_value = generate_rsa_inputs()
        p, q, e = str(p_value), str(q_value), str(e_value)
    else:
        p = form_value(form, "p", "3557")
        q = form_value(form, "q", "2579")
        e = form_value(form, "e", "65537")

    message = form_value(form, "message", "Привет, RSA!")
    result_html = result_box("muted", "Введите сообщение и запустите RSA.")

    if form:
        try:
            result = run_rsa(int(p), int(q), int(e), message)
            result_html = render_template(
                "rsa_result.html",
                n=esc(result["n"]),
                phi=esc(result["phi"]),
                public_key=esc(f'({result["e"]}, {result["n"]})'),
                private_key=esc(f'({result["d"]}, {result["n"]})'),
                encrypted=esc(" ".join(str(block) for block in result["encrypted"])),
                decrypted=esc(result["decrypted"]),
                byte_count=esc(result["byte_count"]),
            )
        except ValueError as error:
            result_html = result_box("error", str(error))

    content = render_template(
        "rsa.html",
        p=esc(p),
        q=esc(q),
        e=esc(e),
        message=esc(message),
        result=result_html,
    )
    return render_page("RSA", "rsa", content)


class AppHandler(BaseHTTPRequestHandler):
    def do_GET(self) -> None:
        parsed = urlparse(self.path)
        if parsed.path in ("/", "/index.html"):
            self.send_html(render_home())
        elif parsed.path == "/channel":
            self.send_html(render_channel())
        elif parsed.path == "/rsa":
            self.send_html(render_rsa())
        elif parsed.path == "/styles.css":
            self.send_css()
        else:
            self.send_error(HTTPStatus.NOT_FOUND, "Страница не найдена")

    def do_POST(self) -> None:
        form = self.read_form()
        if self.path == "/channel":
            self.send_html(render_channel(form))
        elif self.path == "/rsa":
            self.send_html(render_rsa(form))
        else:
            self.send_error(HTTPStatus.NOT_FOUND, "Страница не найдена")

    def read_form(self) -> dict[str, list[str]]:
        length = int(self.headers.get("Content-Length", 0))
        return parse_qs(self.rfile.read(length).decode("utf-8"), keep_blank_values=True)

    def send_html(self, markup: str) -> None:
        encoded = markup.encode("utf-8")
        self.send_response(HTTPStatus.OK)
        self.send_header("Content-Type", "text/html; charset=utf-8")
        self.send_header("Cache-Control", "no-store")
        self.send_header("Content-Length", str(len(encoded)))
        self.end_headers()
        self.wfile.write(encoded)

    def send_css(self) -> None:
        css_path = ROOT / "styles.css"
        if not css_path.exists():
            self.send_error(HTTPStatus.NOT_FOUND, "CSS не найден")
            return

        encoded = css_path.read_bytes()
        self.send_response(HTTPStatus.OK)
        self.send_header("Content-Type", "text/css; charset=utf-8")
        self.send_header("Cache-Control", "no-store")
        self.send_header("Content-Length", str(len(encoded)))
        self.end_headers()
        self.wfile.write(encoded)


def main() -> None:
    try:
        server = ThreadingHTTPServer((HOST, PORT), AppHandler)
    except OSError as error:
        print(f"Не удалось запустить сервер на порту {PORT}: {error}", flush=True)
        print("Остановите старый процесс Ctrl+C или запустите на другом порту: python server.py 8001", flush=True)
        raise SystemExit(1) from error

    print(f"Сервер запущен: http://{HOST}:{PORT}", flush=True)
    print("Для остановки нажмите Ctrl+C", flush=True)
    server.serve_forever()


if __name__ == "__main__":
    main()
