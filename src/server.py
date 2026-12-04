import os
import re
import time
from http.server import BaseHTTPRequestHandler, HTTPServer
from urllib.parse import urlparse, parse_qs

from prometheus_client import CONTENT_TYPE_LATEST, Counter, Histogram, generate_latest

TRANSLIT = {
    "а": "a", "б": "b", "в": "v", "г": "g", "д": "d", "е": "e", "ё": "e",
    "ж": "zh", "з": "z", "и": "i", "й": "y", "к": "k", "л": "l", "м": "m",
    "н": "n", "о": "o", "п": "p", "р": "r", "с": "s", "т": "t", "у": "u",
    "ф": "f", "х": "kh", "ц": "ts", "ч": "ch", "ш": "sh", "щ": "shch",
    "ъ": "", "ы": "y", "ь": "", "э": "e", "ю": "yu", "я": "ya",
    # казахские буквы
    "ә": "a", "ғ": "g", "қ": "k", "ң": "n", "ө": "o", "ұ": "u",
    "ү": "u", "һ": "h", "і": "i",
}


GREETING = os.environ.get("GREETING", "hello")

REQUESTS = Counter("http_requests_total", "Requests served, by method, route and status code.",
                   ["method", "route", "code"])
DURATION = Histogram("http_request_duration_seconds", "Time to answer a request, in seconds.",
                     ["method", "route"])
# A small fixed set: any other path is "unmatched", so random URLs cannot create new series.
ROUTES = {"/", "/healthz", "/slug", "/metrics"}


def slugify(text):
    text = text.lower()
    text = "".join(TRANSLIT.get(ch, ch) for ch in text)
    text = re.sub(r"[^a-z0-9]+", "-", text)
    return text.strip("-")


class Handler(BaseHTTPRequestHandler):
    def do_GET(self):
        start = time.perf_counter()
        url = urlparse(self.path)
        code = self._route(url)
        route = url.path if url.path in ROUTES else "unmatched"
        REQUESTS.labels("GET", route, str(code)).inc()
        DURATION.labels("GET", route).observe(time.perf_counter() - start)

    def _route(self, url):
        if url.path == "/healthz":
            return self._send(200, "ok")
        elif url.path == "/":
            return self._send(200, f"{GREETING} from slug generator")
        elif url.path == "/slug":
            text = parse_qs(url.query).get("text", [""])[0]
            if not text.strip():
                return self._send(400, "text is required")
            else:
                return self._send(200, slugify(text))
        elif url.path == "/metrics":
            return self._send(200, generate_latest(), CONTENT_TYPE_LATEST)
        else:
            return self._send(404, "not found")

    def _send(self, code, text, ctype="text/plain; charset=utf-8"):
        body = text if isinstance(text, bytes) else text.encode("utf-8")
        self.send_response(code)
        self.send_header("Content-Type", ctype)
        self.send_header("Content-Length", str(len(body)))
        self.end_headers()
        self.wfile.write(body)
        return code

    def log_message(self, *args):
        pass


def make_server(port):
    return HTTPServer(("0.0.0.0", port), Handler)


if __name__ == "__main__":
    make_server(int(os.environ.get("PORT", "8080"))).serve_forever()