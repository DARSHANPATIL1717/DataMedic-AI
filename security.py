"""Shared request, upload, and spreadsheet export policies."""

import csv
import io
import time
import unicodedata
from collections import OrderedDict
from urllib.parse import urlsplit

from starlette.datastructures import Headers, MutableHeaders
from starlette.responses import JSONResponse


class UserError(ValueError):
    """Only developer-authored, non-sensitive messages may use this type."""


def check_settings(origin, key):
    parsed = urlsplit(origin)
    if (
        not parsed.hostname
        or parsed.username
        or parsed.password
        or parsed.path
        or parsed.query
        or parsed.fragment
        or "*" in origin
        or (
            parsed.scheme != "https"
            and not (
                parsed.scheme == "http"
                and parsed.hostname in ("127.0.0.1", "localhost")
            )
        )
    ):
        raise RuntimeError("APP_URL must be an HTTPS origin or HTTP loopback URL.")
    if len(key) < 43 or len(set(key)) < 10:
        raise RuntimeError("Generate a random SESSION_KEY with init_env.py.")


class Window:
    """Bounded, single-process limits. Never rely on client-supplied IP headers."""

    def __init__(self):
        self.keys = OrderedDict()

    def allow(self, key, limit, now):
        start, count = self.keys.pop(key, (now, 0))
        if now - start >= 60:
            start, count = now, 0
        self.keys[key] = (start, count + 1)
        if len(self.keys) > 4096:
            self.keys.popitem(last=False)
        return count < limit


class Boundary:
    def __init__(self, app, origin):
        self.app = app
        self.origin = origin
        self.limits = Window()
        self.running = 0
        self.auth = 0

    async def __call__(self, scope, receive, send):
        if scope["type"] != "http":
            return await self.app(scope, receive, send)
        h = Headers(scope=scope)
        path = scope["path"]
        method = scope["method"]
        mutation = method not in ("GET", "HEAD", "OPTIONS")
        api = path.startswith("/api/") or path == "/oauth2callback"
        auth = path.startswith("/api/auth/") or path in (
            "/api/password",
            "/api/google",
            "/oauth2callback",
        )
        work = path.startswith("/api/datasets") or path == "/api/inspect"
        ip = (scope.get("client") or ("unknown",))[0]
        started = False

        async def respond(msg):
            nonlocal started
            if msg["type"] == "http.response.start":
                started = True
                headers = MutableHeaders(scope=msg)
                headers.update(
                    {
                        "Cache-Control": "no-store",
                        "X-Content-Type-Options": "nosniff",
                        "X-Frame-Options": "DENY",
                        "Referrer-Policy": "no-referrer",
                        "Permissions-Policy": "camera=(), microphone=(), geolocation=(), payment=()",
                        "Cross-Origin-Resource-Policy": "same-origin",
                        "Cross-Origin-Opener-Policy": "same-origin",
                        "Content-Security-Policy": "default-src 'none'; script-src 'self'; style-src 'self'; img-src 'self' data:; connect-src 'self'; font-src 'self'; base-uri 'none'; frame-ancestors 'none'; form-action 'self'; object-src 'none'",
                    }
                )
                if self.origin.startswith("https://"):
                    headers["Strict-Transport-Security"] = "max-age=31536000"
            await send(msg)

        async def reject(status, message):
            r = JSONResponse(
                {"detail": message},
                status,
                headers={"Retry-After": "60"} if status == 429 else None,
            )
            return await r(scope, receive, respond)

        now = time.monotonic()
        if api and not self.limits.allow((ip, "api"), 240, now):
            return await reject(429, "Please wait a minute before trying again.")
        if auth and not self.limits.allow((ip, "auth"), 30, now):
            return await reject(429, "Too many account requests. Retry in one minute.")
        if work and mutation and not self.limits.allow((ip, "work"), 45, now):
            return await reject(429, "Too many changes. Retry in one minute.")
        if mutation:
            if (
                h.get("origin", self.origin) != self.origin
                or h.get("x-datamedic") != "1"
                or h.get("sec-fetch-site", "same-origin") not in ("same-origin", "none")
            ):
                return await reject(403, "Request origin rejected.")
            lengths = h.getlist("content-length")
            if method == "DELETE" and not lengths:
                lengths = ["0"]
            if (
                len(lengths) != 1
                or "transfer-encoding" in h
                or not lengths[0].isascii()
                or not lengths[0].isdigit()
            ):
                return await reject(411, "Send a single Content-Length.")
            limit = (
                21_000_000
                if method == "POST" and path in ("/api/datasets", "/api/inspect")
                else 65536
            )
            if len(lengths[0]) > 9 or int(lengths[0]) > limit:
                return await reject(413, "Request too large.")
            if method == "DELETE" and int(lengths[0]):
                return await reject(400, "Deletion does not accept a body.")
        if (work and self.running >= 2) or (auth and self.auth >= 3):
            return await reject(429, "Server busy. Retry shortly.")
        self.running += int(work)
        self.auth += int(auth)
        try:
            await self.app(scope, receive, respond)
        except Exception as exc:
            # Avoid putting data values or third-party error messages into logs.
            import logging

            logging.error("Request failed (%s)", type(exc).__name__)
            if not started:
                return await reject(500, "Unable to complete the request.")
            raise RuntimeError("Response interrupted") from None
        finally:
            self.running -= int(work)
            self.auth -= int(auth)


def check_csv(raw):
    if not raw or len(raw) > 10_000_000 or b"\0" in raw:
        raise UserError("Use a nonempty UTF-8 CSV up to 10 MB.")
    try:
        reader = csv.reader(
            io.StringIO(raw.decode("utf-8-sig"), newline=""), strict=True
        )
        headings = next(reader, [])
        width = len(headings)
        if (
            not 2 <= width <= 100
            or len(set(headings)) != width
            or any(
                not v.strip()
                or len(v) > 128
                or any(unicodedata.category(c) == "Cc" for c in v)
                for v in headings
            )
        ):
            raise UserError(
                "Use 2–100 unique, nonempty column names of at most 128 characters."
            )
        for n, row in enumerate(reader, 1):
            if not row:
                continue
            if (
                n > 50000
                or n * width > 2_000_000
                or len(row) != width
                or any(len(x) > 8192 for x in row)
            ):
                raise UserError(
                    "Check CSV row width, 8,192 character cell limit, 50,000 rows and 2 million cells."
                )
    except (UnicodeError, csv.Error):
        raise UserError("Invalid UTF-8 CSV or malformed quoting.") from None


def safe_cell(value):
    if isinstance(value, str):
        normalized = unicodedata.normalize("NFKC", value)
        stripped = normalized.lstrip(" \ufeff\t\r\n\v\f")
        if normalized.startswith(("\t", "\r", "\n")) or stripped.startswith(
            ("=", "+", "-", "@")
        ):
            return "'" + value
    return value


def spreadsheet(data):
    cleaned = data.map(safe_cell)
    cleaned.columns = [safe_cell(c) for c in data.columns]
    return cleaned.to_csv(index=False, quoting=csv.QUOTE_ALL).encode("utf-8-sig")
