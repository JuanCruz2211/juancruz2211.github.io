"""Unified verification gate for the static GitHub Pages portfolio.

Runs in < 15s using Python 3.13+ standard library only:
1. Security hygiene (zero secrets, zero .env files, .gitignore & hook integrity).
2. Structural HTML/CSS/JS checks, SEO/OpenGraph/JSON-LD, internal links, and
   image magic-byte/budget validation (including zero static counters at "0").
3. Ephemeral HTTP server + headless Chromium/Chrome/Edge CDP browser verification
   across desktop (1440x900) and mobile (390x844) viewports.
"""

from __future__ import annotations

import argparse
import base64
from dataclasses import dataclass, field
from functools import partial
from html.parser import HTMLParser
from http.server import SimpleHTTPRequestHandler, ThreadingHTTPServer
import json
import os
from pathlib import Path
import re
import shutil
import socket
import struct
import subprocess
import sys
import tempfile
import threading
import time
from typing import Any
from urllib.parse import urlparse
import xml.etree.ElementTree as ET

ROOT = Path(__file__).resolve().parent.parent
BUDGET_SECONDS = 15.0
CANONICAL_URL = "https://juancruz2211.github.io/"
EXPECTED_H1 = "Juan Cruz Escobar"
MAX_PREVIEW_BYTES = 250 * 1024
MAX_OG_IMAGE_BYTES = 450 * 1024

FORBIDDEN_FILENAMES = frozenset({
    ".env",
    "credentials.json",
    ".npmrc",
    ".pypirc",
    ".netrc",
})
FORBIDDEN_EXTENSIONS = (".pem", ".key", ".p12", ".pfx")
ALLOWED_ENV_TEMPLATES = frozenset({".env.example", ".env.sample", ".env.template"})

SECRET_PATTERNS: tuple[tuple[str, re.Pattern[str]], ...] = (
    ("AWS Access Key", re.compile(r"\bAKIA[0-9A-Z]{16}\b")),
    ("GitHub Token", re.compile(r"\b(?:ghp_[A-Za-z0-9]{36}|github_pat_[A-Za-z0-9_]{20,})\b")),
    ("Google API Key", re.compile(r"\bAIza[0-9A-Za-z\-_]{35}\b")),
    ("Private Key Block", re.compile(r"-----BEGIN [A-Z ]*PRIVATE KEY-----")),
    ("Stripe/Slack Secret", re.compile(r"\b(?:sk_live_[A-Za-z0-9]{16,}|xox[baprs]-[A-Za-z0-9-]{10,})\b")),
)

TEXT_SCAN_DIRS = ("scripts", ".github", ".agents")
TEXT_SCAN_FILES = ("index.html", "styles.css", "script.js", "favicon.svg", "robots.txt", "sitemap.xml")
TEXT_EXTENSIONS = frozenset({".html", ".css", ".js", ".py", ".yml", ".yaml", ".json", ".md", ".txt", ".xml", ".svg"})

VOID_ELEMENTS = frozenset({
    "area", "base", "br", "col", "embed", "hr", "img", "input",
    "link", "meta", "param", "source", "track", "wbr",
})

REQUIRED_OG_PROPERTIES = (
    "og:title",
    "og:description",
    "og:type",
    "og:locale",
    "og:url",
    "og:image",
)
REQUIRED_TWITTER_NAMES = (
    "twitter:card",
    "twitter:title",
    "twitter:description",
    "twitter:image",
)

CHROME_CANDIDATES = (
    os.environ.get("CHROME_BIN", ""),
    shutil.which("google-chrome") or "",
    shutil.which("chromium") or "",
    shutil.which("chromium-browser") or "",
    r"C:\Program Files\Google\Chrome\Application\chrome.exe",
    r"C:\Program Files (x86)\Google\Chrome\Application\chrome.exe",
    r"C:\Program Files (x86)\Microsoft\Edge\Application\msedge.exe",
    r"C:\Program Files\Microsoft\Edge\Application\msedge.exe",
)


@dataclass
class CheckResult:
    name: str
    passed: bool
    details: str


@dataclass
class HtmlAuditData:
    lang: str = ""
    has_charset: bool = False
    has_viewport: bool = False
    title: str = ""
    description: str = ""
    canonical: str = ""
    favicon_href: str = ""
    og_props: dict[str, str] = field(default_factory=dict)
    twitter_names: dict[str, str] = field(default_factory=dict)
    h1_texts: list[str] = field(default_factory=list)
    hero_role_texts: list[str] = field(default_factory=list)
    stat_texts: list[str] = field(default_factory=list)
    imgs: list[dict[str, str]] = field(default_factory=list)
    links: list[dict[str, str]] = field(default_factory=list)
    scripts_src: list[str] = field(default_factory=list)
    stylesheets: list[str] = field(default_factory=list)
    ids: set[str] = field(default_factory=set)
    json_ld_blocks: list[str] = field(default_factory=list)
    project_card_links: list[list[str]] = field(default_factory=list)
    parse_errors: list[str] = field(default_factory=list)


class PortfolioHtmlParser(HTMLParser):
    """Strict structural HTML5 collector for index.html verification."""

    def __init__(self) -> None:
        super().__init__(convert_charrefs=True)
        self.data = HtmlAuditData()
        self._stack: list[str] = []
        self._in_title = False
        self._title_parts: list[str] = []
        self._in_h1 = False
        self._h1_parts: list[str] = []
        self._hero_role_depth = 0
        self._hero_role_parts: list[str] = []
        self._stat_depth = 0
        self._stat_parts: list[str] = []
        self._in_json_ld = False
        self._json_ld_parts: list[str] = []
        self._project_card_depth = 0
        self._current_card_links: list[str] = []

    def handle_starttag(self, tag: str, attrs: list[tuple[str, str | None]]) -> None:
        attr_map = {k.lower(): (v or "") for k, v in attrs}
        elem_id = attr_map.get("id", "").strip()
        if elem_id:
            self.data.ids.add(elem_id)

        classes = set(attr_map.get("class", "").split())

        if tag == "html":
            self.data.lang = attr_map.get("lang", "").strip()
        elif tag == "meta":
            if attr_map.get("charset"):
                self.data.has_charset = True
            name = attr_map.get("name", "").lower()
            prop = attr_map.get("property", "").lower()
            content = attr_map.get("content", "").strip()
            if name == "viewport" and content:
                self.data.has_viewport = True
            elif name == "description":
                self.data.description = content
            elif prop.startswith("og:"):
                self.data.og_props[prop] = content
            elif name.startswith("twitter:"):
                self.data.twitter_names[name] = content
        elif tag == "link":
            rel = {part.lower() for part in attr_map.get("rel", "").split()}
            href = attr_map.get("href", "").strip()
            if "canonical" in rel:
                self.data.canonical = href
            if "icon" in rel and href:
                self.data.favicon_href = href
            if "stylesheet" in rel and href:
                self.data.stylesheets.append(href)
        elif tag == "img":
            self.data.imgs.append(attr_map)
        elif tag == "a":
            self.data.links.append(attr_map)
            href = attr_map.get("href", "").strip()
            if self._project_card_depth > 0 and href:
                self._current_card_links.append(href)
        elif tag == "script":
            src = attr_map.get("src", "").strip()
            if src:
                self.data.scripts_src.append(src)
            if attr_map.get("type", "").lower() == "application/ld+json":
                self._in_json_ld = True
                self._json_ld_parts = []

        if tag == "title":
            self._in_title = True
            self._title_parts = []
        elif tag == "h1":
            self._in_h1 = True
            self._h1_parts = []

        if "hero__role" in classes and self._hero_role_depth == 0:
            self._hero_role_depth = 1
            self._hero_role_parts = []
        elif self._hero_role_depth > 0 and tag not in VOID_ELEMENTS:
            self._hero_role_depth += 1

        if ("stat-card__number" in classes or "data-target" in attr_map) and self._stat_depth == 0:
            self._stat_depth = 1
            self._stat_parts = []
        elif self._stat_depth > 0 and tag not in VOID_ELEMENTS:
            self._stat_depth += 1

        if "project-card" in classes and self._project_card_depth == 0:
            self._project_card_depth = 1
            self._current_card_links = []
        elif self._project_card_depth > 0 and tag not in VOID_ELEMENTS:
            self._project_card_depth += 1

        if tag not in VOID_ELEMENTS:
            self._stack.append(tag)

    def handle_endtag(self, tag: str) -> None:
        if tag in VOID_ELEMENTS:
            return
        if not self._stack:
            self.data.parse_errors.append(f"Unexpected closing tag </{tag}>")
            return
        if self._stack[-1] != tag:
            self.data.parse_errors.append(f"Mismatched closing tag </{tag}>; expected </{self._stack[-1]}>")
        else:
            self._stack.pop()

        if tag == "title" and self._in_title:
            self._in_title = False
            self.data.title = " ".join("".join(self._title_parts).split())
        elif tag == "h1" and self._in_h1:
            self._in_h1 = False
            # Do not inject spaces across <br>; catch concatenated words like "Juan CruzEscobar".
            self.data.h1_texts.append(re.sub(r"\s+", " ", "".join(self._h1_parts)).strip())
        elif tag == "script" and self._in_json_ld:
            self._in_json_ld = False
            self.data.json_ld_blocks.append("".join(self._json_ld_parts).strip())

        if self._hero_role_depth > 0:
            self._hero_role_depth -= 1
            if self._hero_role_depth == 0:
                self.data.hero_role_texts.append(" ".join("".join(self._hero_role_parts).split()))

        if self._stat_depth > 0:
            self._stat_depth -= 1
            if self._stat_depth == 0:
                self.data.stat_texts.append(" ".join("".join(self._stat_parts).split()))

        if self._project_card_depth > 0:
            self._project_card_depth -= 1
            if self._project_card_depth == 0:
                self.data.project_card_links.append(list(self._current_card_links))

    def handle_data(self, content: str) -> None:
        if self._in_title:
            self._title_parts.append(content)
        if self._in_h1:
            self._h1_parts.append(content)
        if self._hero_role_depth > 0:
            self._hero_role_parts.append(content)
        if self._stat_depth > 0:
            self._stat_parts.append(content)
        if self._in_json_ld:
            self._json_ld_parts.append(content)

    def close(self) -> None:
        super().close()
        if self._stack:
            self.data.parse_errors.append(f"Unclosed tags remaining: {self._stack}")


def _resolve_local_path(raw_ref: str) -> Path | None:
    clean = raw_ref.split("#", 1)[0].split("?", 1)[0].strip()
    if not clean:
        return None
    if clean.startswith(("http://", "https://", "mailto:", "tel:", "data:", "javascript:")):
        return None
    if clean.startswith("/"):
        clean = clean.lstrip("/")
    candidate = (ROOT / clean).resolve()
    try:
        candidate.relative_to(ROOT.resolve())
    except ValueError:
        return ROOT / "__outside_root__"
    return candidate


def check_security_hygiene() -> CheckResult:
    issues: list[str] = []

    for dirpath, dirnames, filenames in os.walk(ROOT):
        dirnames[:] = [d for d in dirnames if d not in {".git", "__pycache__"}]
        for fname in filenames:
            lower = fname.lower()
            rel = (Path(dirpath) / fname).relative_to(ROOT)
            if lower in ALLOWED_ENV_TEMPLATES:
                continue
            if lower == ".env" or lower.startswith(".env."):
                issues.append(f"Forbidden env file present: {rel}")
            elif lower in FORBIDDEN_FILENAMES or lower.endswith(FORBIDDEN_EXTENSIONS):
                issues.append(f"Forbidden credential file present: {rel}")

    gitignore = ROOT / ".gitignore"
    if not gitignore.exists():
        issues.append("Missing .gitignore")
    else:
        gi_text = gitignore.read_text(encoding="utf-8")
        for required in (".env", "__pycache__/"):
            if required not in gi_text:
                issues.append(f".gitignore missing pattern '{required}'")

    files_to_scan: list[Path] = [ROOT / name for name in TEXT_SCAN_FILES if (ROOT / name).is_file()]
    for folder in TEXT_SCAN_DIRS:
        base = ROOT / folder
        if base.is_dir():
            for path in base.rglob("*"):
                if path.is_file() and "__pycache__" not in path.parts and path.suffix.lower() in TEXT_EXTENSIONS:
                    files_to_scan.append(path)

    for file_path in files_to_scan:
        rel = file_path.relative_to(ROOT)
        text = file_path.read_text(encoding="utf-8", errors="replace")
        for label, pattern in SECRET_PATTERNS:
            if pattern.search(text):
                issues.append(f"Potential {label} detected in {rel}")

    hooks_file = ROOT / ".agents" / "hooks.json"
    if not hooks_file.exists():
        issues.append("Missing .agents/hooks.json")
    else:
        hooks_text = hooks_file.read_text(encoding="utf-8")
        if "python ./scripts/pre_tool_guard.py" not in hooks_text:
            issues.append(".agents/hooks.json must invoke 'python ./scripts/pre_tool_guard.py' (cwd=.agents/)")

    plugin_file = ROOT / ".agents" / "plugins" / "integrations-template" / "plugin.json"
    if plugin_file.exists():
        plugin_data = json.loads(plugin_file.read_text(encoding="utf-8"))
        if plugin_data.get("disabled") is not True:
            issues.append(".agents/plugins/integrations-template/plugin.json must stay disabled: true")

    if issues:
        return CheckResult("security_hygiene", False, "; ".join(issues))
    return CheckResult("security_hygiene", True, f"Scanned {len(files_to_scan)} files, 0 secrets, hooks intact")


def check_html_seo_and_assets() -> CheckResult:
    index_path = ROOT / "index.html"
    if not index_path.exists():
        return CheckResult("html_seo_assets", False, "Missing index.html")

    html_text = index_path.read_text(encoding="utf-8")
    parser = PortfolioHtmlParser()
    parser.feed(html_text)
    parser.close()
    d = parser.data
    issues: list[str] = list(d.parse_errors)

    if d.lang != "es":
        issues.append(f"<html lang> expected 'es', got {d.lang!r}")
    if not d.has_charset or not d.has_viewport:
        issues.append("Missing charset or viewport meta tag")
    if not d.title:
        issues.append("Missing <title>")
    if len(d.description) < 50:
        issues.append("Missing or too-short meta description")
    if d.canonical != CANONICAL_URL:
        issues.append(f"Canonical expected {CANONICAL_URL!r}, got {d.canonical!r}")

    for prop in REQUIRED_OG_PROPERTIES:
        if not d.og_props.get(prop):
            issues.append(f"Missing OpenGraph meta '{prop}'")
    for name in REQUIRED_TWITTER_NAMES:
        if not d.twitter_names.get(name):
            issues.append(f"Missing Twitter meta '{name}'")

    og_img = d.og_props.get("og:image", "")
    if og_img.startswith(CANONICAL_URL):
        og_rel = og_img[len(CANONICAL_URL):]
        if not (ROOT / og_rel).is_file():
            issues.append(f"Missing local og:image target: {og_rel}")

    if not d.favicon_href or d.favicon_href.startswith("data:"):
        issues.append("Expected file-based favicon (e.g. favicon.svg), not inline data URI")
    else:
        fav_path = _resolve_local_path(d.favicon_href)
        if not fav_path or not fav_path.is_file():
            issues.append(f"Broken favicon href: {d.favicon_href}")

    if len(d.h1_texts) != 1 or d.h1_texts[0] != EXPECTED_H1:
        issues.append(f"Expected single <h1> == {EXPECTED_H1!r}, got {d.h1_texts!r}")
    if not d.hero_role_texts or len(d.hero_role_texts[0]) < 20:
        issues.append("Missing non-empty SSR hero value proposition (.hero__role)")

    for val in d.stat_texts:
        if re.fullmatch(r"0[%+]?", val):
            issues.append(f"Static counter rendered as zero in HTML: {val!r}")

    if not d.json_ld_blocks:
        issues.append("Missing JSON-LD structured data")
    else:
        try:
            ld = json.loads(d.json_ld_blocks[0])
            if ld.get("@type") != "Person" or ld.get("name") != EXPECTED_H1:
                issues.append("JSON-LD must describe @type=Person for Juan Cruz Escobar")
        except json.JSONDecodeError as exc:
            issues.append(f"Invalid JSON-LD: {exc}")

    if not d.imgs:
        issues.append("Expected <img> elements for project previews, found 0")
    for img in d.imgs:
        src = img.get("src", "")
        alt = img.get("alt", "").strip()
        if not alt:
            issues.append(f"Image missing alt text: {src}")
        if not img.get("width") or not img.get("height"):
            issues.append(f"Image missing explicit width/height: {src}")
        target = _resolve_local_path(src)
        if target is None or not target.is_file():
            issues.append(f"Broken <img> src: {src}")

    for link in d.links:
        href = link.get("href", "").strip()
        if not href:
            issues.append("Anchor tag with empty href")
            continue
        if href.startswith("javascript:"):
            issues.append(f"Disallowed javascript: href: {href}")
        elif href.startswith("#"):
            target_id = href[1:]
            if target_id and target_id not in d.ids:
                issues.append(f"Broken internal anchor link: {href}")
        else:
            target = _resolve_local_path(href)
            if target is not None and not target.exists():
                issues.append(f"Broken local link: {href}")
        if link.get("target") == "_blank":
            rel_tokens = set(link.get("rel", "").lower().split())
            if not {"noopener", "noreferrer"}.issubset(rel_tokens):
                issues.append(f"External target=_blank missing rel='noopener noreferrer': {href}")

    for idx, card_links in enumerate(d.project_card_links, start=1):
        ext_links = [u for u in card_links if u.startswith("http")]
        if len(ext_links) != len(set(ext_links)):
            issues.append(f"Project card #{idx} has duplicate external action URLs: {ext_links}")

    for ref in [*d.stylesheets, *d.scripts_src]:
        target = _resolve_local_path(ref)
        if target is not None and not target.is_file():
            issues.append(f"Broken asset reference: {ref}")

    robots = ROOT / "robots.txt"
    if not robots.is_file() or "sitemap.xml" not in robots.read_text(encoding="utf-8").lower():
        issues.append("Missing or incomplete robots.txt")

    sitemap = ROOT / "sitemap.xml"
    if not sitemap.is_file():
        issues.append("Missing sitemap.xml")
    else:
        try:
            sm_root = ET.fromstring(sitemap.read_text(encoding="utf-8"))
            locs = [el.text.strip() for el in sm_root.iter() if el.tag.endswith("loc") and el.text]
            if CANONICAL_URL not in locs:
                issues.append(f"sitemap.xml missing canonical URL {CANONICAL_URL}")
        except ET.ParseError as exc:
            issues.append(f"Invalid sitemap.xml: {exc}")

    images_dir = ROOT / "assets" / "images"
    if not images_dir.is_dir():
        issues.append("Missing assets/images directory")
    else:
        for img_file in sorted(images_dir.iterdir()):
            if not img_file.is_file():
                continue
            raw = img_file.read_bytes()
            ext = img_file.suffix.lower()
            size = len(raw)
            if ext == ".png" and not raw.startswith(b"\x89PNG\r\n\x1a\n"):
                issues.append(f"File {img_file.name} has .png extension but invalid PNG signature")
            elif ext in {".jpg", ".jpeg"} and not raw.startswith(b"\xff\xd8\xff"):
                issues.append(f"File {img_file.name} has JPEG extension but invalid JPEG signature")
            elif ext == ".webp" and not (raw[:4] == b"RIFF" and raw[8:12] == b"WEBP"):
                issues.append(f"File {img_file.name} has .webp extension but invalid WebP signature")
            max_bytes = MAX_OG_IMAGE_BYTES if img_file.name.startswith("og-") else MAX_PREVIEW_BYTES
            if size > max_bytes:
                issues.append(f"Image {img_file.name} exceeds size budget ({size // 1024} KiB > {max_bytes // 1024} KiB)")

    if issues:
        return CheckResult("html_seo_assets", False, "; ".join(issues))
    return CheckResult("html_seo_assets", True, f"HTML/SEO/JSON-LD valid, {len(d.imgs)} imgs verified, 0 broken links")


def _check_balanced_syntax(text: str, filename: str, *, allow_css_comments_only: bool) -> list[str]:
    issues: list[str] = []
    stack: list[tuple[str, int]] = []
    pairs = {"{": "}", "(": ")", "[": "]"}
    closing = {v: k for k, v in pairs.items()}
    i, n, line = 0, len(text), 1
    in_string: str | None = None
    in_line_comment = False
    in_block_comment = False

    while i < n:
        ch = text[i]
        nxt = text[i + 1] if i + 1 < n else ""
        if ch == "\n":
            line += 1
            in_line_comment = False
            i += 1
            continue
        if in_line_comment:
            i += 1
            continue
        if in_block_comment:
            if ch == "*" and nxt == "/":
                in_block_comment = False
                i += 2
                continue
            i += 1
            continue
        if in_string:
            if ch == "\\":
                i += 2
                continue
            if ch == in_string:
                in_string = None
            i += 1
            continue

        if ch == "/" and nxt == "*":
            in_block_comment = True
            i += 2
            continue
        if not allow_css_comments_only and ch == "/" and nxt == "/":
            in_line_comment = True
            i += 2
            continue
        if ch in {"'", '"'} or (not allow_css_comments_only and ch == "`"):
            in_string = ch
            i += 1
            continue
        if ch in pairs:
            stack.append((ch, line))
        elif ch in closing:
            if not stack or stack[-1][0] != closing[ch]:
                issues.append(f"{filename}:{line} unmatched '{ch}'")
                return issues
            stack.pop()
        i += 1

    if in_block_comment:
        issues.append(f"{filename}: unclosed block comment")
    if in_string:
        issues.append(f"{filename}: unclosed string literal")
    if stack:
        opener, open_line = stack[-1]
        issues.append(f"{filename}:{open_line} unclosed '{opener}'")
    return issues


def check_css_and_js() -> CheckResult:
    issues: list[str] = []
    css_path = ROOT / "styles.css"
    js_path = ROOT / "script.js"

    if not css_path.is_file() or not js_path.is_file():
        return CheckResult("css_js_syntax", False, "Missing styles.css or script.js")

    css_text = css_path.read_text(encoding="utf-8")
    issues.extend(_check_balanced_syntax(css_text, "styles.css", allow_css_comments_only=True))

    for match in re.finditer(r"url\([\"']?([^\"')]+)[\"']?\)", css_text):
        ref = match.group(1).strip()
        target = _resolve_local_path(ref)
        if target is not None and not target.is_file():
            issues.append(f"Broken CSS url(): {ref}")

    js_text = js_path.read_text(encoding="utf-8")
    issues.extend(_check_balanced_syntax(js_text, "script.js", allow_css_comments_only=False))

    for forbidden in ("alert(", "confirm(", "prompt(", "eval(", "document.write("):
        if forbidden in js_text:
            issues.append(f"Forbidden blocking/unsafe call '{forbidden}' in script.js")

    node_bin = shutil.which("node")
    if node_bin:
        proc = subprocess.run([node_bin, "--check", str(js_path)], capture_output=True, text=True, timeout=5)
        if proc.returncode != 0:
            issues.append(f"node --check script.js failed: {proc.stderr.strip()}")

    if issues:
        return CheckResult("css_js_syntax", False, "; ".join(issues))
    mode = "node --check + stdlib syntax" if node_bin else "stdlib syntax"
    return CheckResult("css_js_syntax", True, f"styles.css & script.js valid ({mode})")


class CdpWebSocketClient:
    """Minimal RFC 6455 WebSocket client over loopback for Chrome DevTools Protocol."""

    def __init__(self, host: str, port: int, path: str) -> None:
        self._sock = socket.create_connection((host, port), timeout=10.0)
        self._sock.settimeout(10.0)
        key = base64.b64encode(os.urandom(16)).decode("ascii")
        handshake = (
            f"GET {path} HTTP/1.1\r\n"
            f"Host: {host}:{port}\r\n"
            "Upgrade: websocket\r\n"
            "Connection: Upgrade\r\n"
            f"Sec-WebSocket-Key: {key}\r\n"
            "Sec-WebSocket-Version: 13\r\n\r\n"
        )
        self._sock.sendall(handshake.encode("ascii"))
        buf = b""
        while b"\r\n\r\n" not in buf:
            chunk = self._sock.recv(4096)
            if not chunk:
                raise RuntimeError("WebSocket handshake closed prematurely")
            buf += chunk
        status_line = buf.split(b"\r\n", 1)[0].decode("ascii", errors="replace")
        if "101" not in status_line:
            raise RuntimeError(f"Unexpected WebSocket status: {status_line}")
        self._extra = buf.split(b"\r\n\r\n", 1)[1]
        self._cmd_id = 0
        self.events: list[dict[str, Any]] = []

    def _read_exact(self, n: int) -> bytes:
        out = bytearray()
        if self._extra:
            take = min(n, len(self._extra))
            out.extend(self._extra[:take])
            self._extra = self._extra[take:]
        while len(out) < n:
            chunk = self._sock.recv(n - len(out))
            if not chunk:
                raise RuntimeError("WebSocket connection closed")
            out.extend(chunk)
        return bytes(out)

    def _send_frame(self, opcode: int, payload: bytes) -> None:
        mask = os.urandom(4)
        length = len(payload)
        header = bytearray([0x80 | opcode])
        if length < 126:
            header.append(0x80 | length)
        elif length < 65536:
            header.append(0x80 | 126)
            header.extend(struct.pack("!H", length))
        else:
            header.append(0x80 | 127)
            header.extend(struct.pack("!Q", length))
        header.extend(mask)
        masked = bytes(b ^ mask[i % 4] for i, b in enumerate(payload))
        self._sock.sendall(bytes(header) + masked)

    def _recv_message(self) -> str:
        fragments: list[bytes] = []
        while True:
            b1, b2 = self._read_exact(2)
            fin = bool(b1 & 0x80)
            opcode = b1 & 0x0F
            masked = bool(b2 & 0x80)
            length = b2 & 0x7F
            if length == 126:
                length = struct.unpack("!H", self._read_exact(2))[0]
            elif length == 127:
                length = struct.unpack("!Q", self._read_exact(8))[0]
            mask_key = self._read_exact(4) if masked else b""
            payload = self._read_exact(length)
            if masked:
                payload = bytes(b ^ mask_key[i % 4] for i, b in enumerate(payload))

            if opcode == 0x8:
                raise RuntimeError("WebSocket closed by browser")
            if opcode == 0x9:
                self._send_frame(0xA, payload)
                continue
            if opcode == 0xA:
                continue
            fragments.append(payload)
            if fin:
                return b"".join(fragments).decode("utf-8")

    def call(self, method: str, params: dict[str, Any] | None = None, session_id: str | None = None) -> dict[str, Any]:
        self._cmd_id += 1
        cid = self._cmd_id
        msg: dict[str, Any] = {"id": cid, "method": method}
        if params:
            msg["params"] = params
        if session_id:
            msg["sessionId"] = session_id
        self._send_frame(0x1, json.dumps(msg).encode("utf-8"))

        while True:
            raw = self._recv_message()
            data = json.loads(raw)
            if data.get("id") == cid:
                if "error" in data:
                    raise RuntimeError(f"CDP error on {method}: {data['error']}")
                return data.get("result", {})
            self.events.append(data)

    def drain_events(self, wait_s: float = 0.25) -> None:
        self._sock.settimeout(wait_s)
        try:
            while True:
                raw = self._recv_message()
                self.events.append(json.loads(raw))
        except (TimeoutError, socket.timeout):
            pass
        finally:
            self._sock.settimeout(10.0)

    def close(self) -> None:
        try:
            self._send_frame(0x8, b"")
        except OSError:
            pass
        self._sock.close()


class _QuietHttpServer(ThreadingHTTPServer):
    daemon_threads = True

    def handle_error(self, request: Any, client_address: Any) -> None:
        exc = sys.exc_info()[1]
        if isinstance(exc, (ConnectionResetError, BrokenPipeError)):
            return
        super().handle_error(request, client_address)


class _QuietHandler(SimpleHTTPRequestHandler):
    def log_message(self, format: str, *args: Any) -> None:
        return


DEVTOOLS_WS_RE = re.compile(r"DevTools listening on ws://(?:127\.0\.0\.1|localhost):(\d+)(/devtools/browser/\S+)")


def _find_browser() -> str | None:
    for candidate in CHROME_CANDIDATES:
        if candidate and Path(candidate).is_file():
            return candidate
    return None


def _drain_stderr(
    stream: Any,
    lines: list[str],
    lock: threading.Lock,
) -> None:
    """Collect browser stderr without blocking pipe buffers."""
    try:
        for raw_line in stream:
            cleaned = raw_line.rstrip("\r\n")
            if cleaned:
                with lock:
                    lines.append(cleaned)
    except (OSError, ValueError):
        pass


def _read_cdp_endpoint(
    port_file: Path,
    stderr_lines: list[str],
    lock: threading.Lock,
) -> tuple[int, str] | None:
    """Resolve CDP port and WebSocket path from DevToolsActivePort or stderr."""
    if port_file.is_file():
        try:
            parts = [ln.strip() for ln in port_file.read_text(encoding="utf-8").splitlines() if ln.strip()]
            if len(parts) >= 2 and parts[0].isdigit():
                return int(parts[0]), parts[1]
        except OSError:
            pass

    with lock:
        snapshot = list(stderr_lines)
    for line in snapshot:
        match = DEVTOOLS_WS_RE.search(line)
        if match:
            return int(match.group(1)), match.group(2)
    return None


def _is_external_font_offline_error(url: str, err_text: str, ci_mode: bool) -> bool:
    if ci_mode:
        return False
    host = urlparse(url).hostname or ""
    if host not in {"fonts.googleapis.com", "fonts.gstatic.com"}:
        return False
    return any(tok in err_text for tok in ("ERR_NAME_NOT_RESOLVED", "ERR_INTERNET_DISCONNECTED", "ERR_CONNECTION_TIMED_OUT", "ERR_FAILED"))


def check_browser_e2e(*, ci_mode: bool) -> CheckResult:
    browser = _find_browser()
    if not browser:
        return CheckResult("browser_e2e", False, "No Chromium/Chrome/Edge executable found")

    handler = partial(_QuietHandler, directory=str(ROOT))
    server = _QuietHttpServer(("127.0.0.1", 0), handler)
    port = server.server_address[1]
    srv_thread = threading.Thread(target=server.serve_forever, daemon=True)
    srv_thread.start()

    issues: list[str] = []
    offline_external_notes = 0
    proc: subprocess.Popen[str] | None = None
    cdp: CdpWebSocketClient | None = None
    stderr_lines: list[str] = []
    stderr_lock = threading.Lock()
    stderr_thread: threading.Thread | None = None

    with tempfile.TemporaryDirectory(ignore_cleanup_errors=True) as user_dir:
        try:
            cmd = [
                browser,
                "--headless=new",
                "--no-sandbox",
                "--disable-setuid-sandbox",
                "--disable-dev-shm-usage",
                "--disable-gpu",
                "--disable-extensions",
                "--no-first-run",
                "--no-default-browser-check",
                "--disable-background-networking",
                "--disable-component-update",
                "--disable-default-apps",
                "--disable-sync",
                "--metrics-recording-only",
                "--mute-audio",
                "--remote-debugging-port=0",
                "--remote-allow-origins=*",
                f"--user-data-dir={user_dir}",
                "about:blank",
            ]
            proc = subprocess.Popen(
                cmd,
                stdout=subprocess.DEVNULL,
                stderr=subprocess.PIPE,
                text=True,
                encoding="utf-8",
                errors="replace",
            )
            if proc.stderr is not None:
                stderr_thread = threading.Thread(
                    target=_drain_stderr,
                    args=(proc.stderr, stderr_lines, stderr_lock),
                    daemon=True,
                )
                stderr_thread.start()

            port_file = Path(user_dir) / "DevToolsActivePort"
            startup_timeout = 10.0 if ci_mode else 8.0
            deadline = time.monotonic() + startup_timeout
            endpoint: tuple[int, str] | None = None
            while endpoint is None:
                endpoint = _read_cdp_endpoint(port_file, stderr_lines, stderr_lock)
                if endpoint is not None:
                    break
                exit_code = proc.poll()
                if time.monotonic() > deadline or exit_code is not None:
                    with stderr_lock:
                        tail = " | ".join(stderr_lines[-10:])
                    raise RuntimeError(
                        "Headless browser failed to expose DevToolsActivePort "
                        f"(exit_code={exit_code}, stderr={tail or '<empty>'})"
                    )
                time.sleep(0.05)

            cdp_port, cdp_path = endpoint

            cdp = CdpWebSocketClient("127.0.0.1", cdp_port, cdp_path)
            target_res = cdp.call("Target.createTarget", {"url": "about:blank"})
            attach_res = cdp.call("Target.attachToTarget", {"targetId": target_res["targetId"], "flatten": True})
            sid = attach_res["sessionId"]

            cdp.call("Page.enable", session_id=sid)
            cdp.call("Runtime.enable", session_id=sid)
            cdp.call("Log.enable", session_id=sid)
            cdp.call("Network.enable", session_id=sid)

            viewports = [
                ("desktop", 1440, 900, 1.0, False),
                ("mobile", 390, 844, 2.0, True),
            ]
            url = f"http://127.0.0.1:{port}/index.html"

            for vp_name, width, height, scale, is_mobile in viewports:
                cdp.events.clear()
                cdp.call(
                    "Emulation.setDeviceMetricsOverride",
                    {
                        "width": width,
                        "height": height,
                        "deviceScaleFactor": scale,
                        "mobile": is_mobile,
                    },
                    session_id=sid,
                )
                cdp.call("Page.navigate", {"url": url}, session_id=sid)

                for _ in range(40):
                    cdp.drain_events(0.1)
                    ready = cdp.call(
                        "Runtime.evaluate",
                        {"expression": "document.readyState", "returnByValue": True},
                        session_id=sid,
                    )
                    if ready.get("result", {}).get("value") == "complete":
                        break

                cdp.drain_events(0.35)

                request_urls: dict[str, str] = {}
                for ev in cdp.events:
                    method = ev.get("method", "")
                    params = ev.get("params", {})
                    if method == "Network.requestWillBeSent":
                        req_id = params.get("requestId", "")
                        req_url = params.get("request", {}).get("url", "")
                        request_urls[req_id] = req_url
                    elif method == "Runtime.exceptionThrown":
                        desc = params.get("exceptionDetails", {}).get("text", "Uncaught JS error")
                        issues.append(f"[{vp_name}] JS exception: {desc}")
                    elif method == "Runtime.consoleAPICalled" and params.get("type") == "error":
                        args_txt = " ".join(str(a.get("value", a.get("description", ""))) for a in params.get("args", []))
                        issues.append(f"[{vp_name}] console.error: {args_txt}")
                    elif method == "Log.entryAdded":
                        entry = params.get("entry", {})
                        if entry.get("level") == "error":
                            entry_url = entry.get("url", "")
                            entry_txt = entry.get("text", "")
                            if _is_external_font_offline_error(entry_url, entry_txt, ci_mode):
                                offline_external_notes += 1
                            else:
                                issues.append(f"[{vp_name}] browser log error ({entry_url}): {entry_txt}")
                    elif method == "Network.loadingFailed":
                        req_url = request_urls.get(params.get("requestId", ""), "")
                        err_txt = params.get("errorText", "")
                        if _is_external_font_offline_error(req_url, err_txt, ci_mode):
                            offline_external_notes += 1
                        else:
                            issues.append(f"[{vp_name}] network failure ({req_url}): {err_txt}")
                    elif method == "Network.responseReceived":
                        resp = params.get("response", {})
                        status = int(resp.get("status", 200))
                        resp_url = resp.get("url", "")
                        if status >= 400 and resp_url.startswith(f"http://127.0.0.1:{port}"):
                            issues.append(f"[{vp_name}] HTTP {status} on {resp_url}")

                dom_audit_js = """
                (async () => {
                  const h1 = document.querySelector('h1');
                  const h1Text = h1 ? h1.textContent.replace(/\\s+/g, ' ').trim() : '';
                  const role = document.querySelector('.hero__role');
                  const roleText = role ? role.textContent.replace(/\\s+/g, ' ').trim() : '';
                  const stats = [...document.querySelectorAll('.stat-card__number')].map(el => el.textContent.trim());
                  const overflow = document.documentElement.scrollWidth > window.innerWidth;
                  const h1Visible = h1 ? parseFloat(getComputedStyle(h1).opacity) > 0.9 : false;

                  // Scroll through sections & lazy images so IntersectionObserver + lazy loading fire naturally
                  const imgs = [];
                  for (const img of document.querySelectorAll('img')) {
                    img.scrollIntoView({ behavior: 'instant', block: 'center' });
                    if (!img.complete) {
                      await new Promise((resolve) => {
                        const t = setTimeout(resolve, 1500);
                        img.addEventListener('load', () => { clearTimeout(t); resolve(); }, { once: true });
                        img.addEventListener('error', () => { clearTimeout(t); resolve(); }, { once: true });
                      });
                    }
                    imgs.push({
                      src: img.getAttribute('src') || '',
                      ok: img.complete && img.naturalWidth > 0,
                      alt: (img.getAttribute('alt') || '').trim()
                    });
                  }
                  window.scrollTo({ top: 0, behavior: 'instant' });

                  // Smoke test empty form validation (inline error, zero alerts/exceptions)
                  const form = document.querySelector('#contactForm');
                  let formErrors = 0;
                  if (form) {
                    form.dispatchEvent(new Event('submit', { cancelable: true, bubbles: true }));
                    formErrors = form.querySelectorAll('.form-group.has-error').length;
                  }

                  let menuOpened = true;
                  const toggle = document.querySelector('#navToggle');
                  const menu = document.querySelector('#navMenu');
                  if (toggle && menu && window.innerWidth < 768) {
                    toggle.click();
                    menuOpened = menu.classList.contains('open');
                    toggle.click();
                  }

                  return { h1Text, h1Visible, roleText, stats, imgs, overflow, formErrors, menuOpened };
                })()
                """
                eval_res = cdp.call(
                    "Runtime.evaluate",
                    {"expression": dom_audit_js, "returnByValue": True, "awaitPromise": True},
                    session_id=sid,
                )
                probe = eval_res.get("result", {}).get("value", {})
                if probe.get("h1Text") != EXPECTED_H1:
                    issues.append(f"[{vp_name}] Rendered <h1> mismatch: {probe.get('h1Text')!r}")
                if not probe.get("h1Visible"):
                    issues.append(f"[{vp_name}] <h1> not immediately visible (opacity <= 0.9)")
                if len(probe.get("roleText", "")) < 20:
                    issues.append(f"[{vp_name}] Hero SSR subtitle missing/empty")
                if any(re.fullmatch(r"0[%+]?", s) for s in probe.get("stats", [])):
                    issues.append(f"[{vp_name}] Rendered zero metric: {probe.get('stats')}")
                if probe.get("overflow"):
                    issues.append(f"[{vp_name}] Horizontal overflow detected")
                if probe.get("formErrors", 0) < 3:
                    issues.append(f"[{vp_name}] Contact form inline validation failed ({probe.get('formErrors')} errors)")
                if not probe.get("menuOpened"):
                    issues.append(f"[{vp_name}] Mobile drawer failed to open")
                for img in probe.get("imgs", []):
                    if not img.get("ok") or not img.get("alt"):
                        issues.append(f"[{vp_name}] Image broken or missing alt: {img}")
        finally:
            if cdp is not None:
                cdp.close()
            if proc is not None and proc.poll() is None:
                proc.terminate()
                try:
                    proc.wait(timeout=2)
                except subprocess.TimeoutExpired:
                    proc.kill()
                    try:
                        proc.wait(timeout=2)
                    except subprocess.TimeoutExpired:
                        pass
            if proc is not None and proc.stderr is not None:
                try:
                    proc.stderr.close()
                except OSError:
                    pass
            if stderr_thread is not None:
                stderr_thread.join(timeout=0.5)
            server.shutdown()
            server.server_close()

    if issues:
        return CheckResult("browser_e2e", False, "; ".join(issues))
    note = f", offline_external_fonts={offline_external_notes}" if offline_external_notes else ""
    return CheckResult("browser_e2e", True, f"Desktop (1440x900) & Mobile (390x844) passed: 0 JS/local errors{note}")


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Verify static portfolio integrity and browser E2E.")
    parser.add_argument("--ci", action="store_true", help="Strict CI mode (enforces external asset checks).")
    parser.add_argument("--json", action="store_true", help="Print structured JSON telemetry.")
    args = parser.parse_args(argv)

    start = time.monotonic()
    results = [
        check_security_hygiene(),
        check_html_seo_and_assets(),
        check_css_and_js(),
        check_browser_e2e(ci_mode=args.ci),
    ]
    duration = round(time.monotonic() - start, 3)

    all_passed = all(r.passed for r in results) and duration < BUDGET_SECONDS
    verdict = "PASS" if all_passed else "FAIL"

    if args.json:
        payload = {
            "verdict": verdict,
            "duration_sec": duration,
            "budget_sec": BUDGET_SECONDS,
            "ci": args.ci,
            "checks": [
                {"name": r.name, "passed": r.passed, "details": r.details}
                for r in results
            ],
        }
        print(json.dumps(payload, indent=2))
    else:
        for res in results:
            tag = "PASS" if res.passed else "FAIL"
            print(f"[{tag}] {res.name}: {res.details}")
        if duration >= BUDGET_SECONDS:
            print(f"[FAIL] time_budget: {duration}s >= {BUDGET_SECONDS}s")
        print(f"VERDICT: {verdict}")
        print(f"DURATION_SEC: {duration}")

    return 0 if verdict == "PASS" else 1


if __name__ == "__main__":
    raise SystemExit(main())
