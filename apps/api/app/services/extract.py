"""Turn uploaded files and web pages into plain text for the knowledge base."""

import csv
import io
import ipaddress
import re
import socket
import zipfile
from html.parser import HTMLParser
from urllib.parse import urlparse
from xml.etree import ElementTree

import httpx
from pypdf import PdfReader

MAX_BYTES = 10 * 1024 * 1024
TEXT_TYPES = {".txt", ".md", ".markdown"}
IMAGE_TYPES = {".png", ".jpg", ".jpeg", ".webp", ".gif"}
SUPPORTED = TEXT_TYPES | IMAGE_TYPES | {".csv", ".html", ".htm", ".pdf", ".docx"}


class ExtractError(Exception):
    """The file or page could not be read; the message is shown to staff."""


class _Text(HTMLParser):
    SKIP = {"script", "style", "noscript", "svg", "nav", "footer", "header", "form"}
    BLOCK = {"p", "div", "li", "br", "tr", "h1", "h2", "h3", "h4", "h5", "h6", "section"}

    def __init__(self) -> None:
        super().__init__()
        self.parts: list[str] = []
        self.title = ""
        self._skip = 0
        self._in_title = False

    def handle_starttag(self, tag: str, attrs: list[tuple[str, str | None]]) -> None:
        if tag in self.SKIP:
            self._skip += 1
        if tag == "title":
            self._in_title = True
        if tag in self.BLOCK:
            self.parts.append("\n")
        if tag in {"h1", "h2", "h3"}:
            self.parts.append("## ")

    def handle_endtag(self, tag: str) -> None:
        if tag in self.SKIP and self._skip:
            self._skip -= 1
        if tag == "title":
            self._in_title = False
        if tag in self.BLOCK:
            self.parts.append("\n")

    def handle_data(self, data: str) -> None:
        if self._in_title:
            self.title += data
        elif not self._skip:
            self.parts.append(data)


def html_to_text(html: str) -> tuple[str, str]:
    parser = _Text()
    parser.feed(html)
    text = re.sub(r"[ \t]+", " ", "".join(parser.parts))
    text = re.sub(r"\n\s*\n+", "\n\n", text).strip()
    return parser.title.strip(), text


def _docx(data: bytes) -> str:
    ns = "{http://schemas.openxmlformats.org/wordprocessingml/2006/main}"
    with zipfile.ZipFile(io.BytesIO(data)) as z:
        root = ElementTree.fromstring(z.read("word/document.xml"))
    paragraphs = []
    for p in root.iter(f"{ns}p"):
        text = "".join(t.text or "" for t in p.iter(f"{ns}t"))
        if text.strip():
            paragraphs.append(text)
    return "\n\n".join(paragraphs)


def _csv(data: bytes) -> str:
    rows = list(csv.reader(io.StringIO(data.decode("utf-8-sig", errors="replace"))))
    if not rows:
        return ""
    header, body = rows[0], rows[1:]
    lines = ["; ".join(f"{h}: {v}" for h, v in zip(header, row, strict=False) if v) for row in body]
    return "\n".join(line for line in lines if line)


def extension(file_name: str) -> str:
    match = re.search(r"\.[A-Za-z0-9]+$", file_name)
    return match.group(0).lower() if match else ""


def extract_file(file_name: str, data: bytes) -> str:
    if len(data) > MAX_BYTES:
        raise ExtractError("File is larger than 10 MB.")
    ext = extension(file_name)
    try:
        if ext in TEXT_TYPES:
            return data.decode("utf-8-sig", errors="replace")
        if ext == ".csv":
            return _csv(data)
        if ext in {".html", ".htm"}:
            return html_to_text(data.decode("utf-8", errors="replace"))[1]
        if ext == ".pdf":
            reader = PdfReader(io.BytesIO(data))
            return "\n\n".join((page.extract_text() or "") for page in reader.pages).strip()
        if ext == ".docx":
            return _docx(data)
    except ExtractError:
        raise
    except Exception as exc:
        raise ExtractError(f"Could not read this {ext or 'file'}: {exc}") from exc
    raise ExtractError(f"Unsupported file type {ext or '(none)'}. Use PDF, DOCX, TXT, MD or CSV.")


def _public_host(host: str) -> bool:
    try:
        infos = socket.getaddrinfo(host, None)
    except socket.gaierror:
        return False
    for info in infos:
        ip = ipaddress.ip_address(info[4][0])
        if ip.is_private or ip.is_loopback or ip.is_link_local or ip.is_reserved:
            return False
    return True


async def fetch_url(url: str, client: httpx.AsyncClient | None = None) -> tuple[str, str]:
    """Fetch a public web page and return (title, text). Refuses private addresses."""
    parsed = urlparse(url)
    if parsed.scheme not in ("http", "https") or not parsed.hostname:
        raise ExtractError("Use a full http(s) address.")
    if client is None and not _public_host(parsed.hostname):
        raise ExtractError("That address is not a public website.")
    own = client is None
    client = client or httpx.AsyncClient(follow_redirects=False, timeout=15)
    try:
        for _ in range(4):  # follow redirects ourselves so each hop is checked
            response = await client.get(url, headers={"User-Agent": "KnowledgeBaseFetcher/1.0"})
            if response.status_code not in (301, 302, 303, 307, 308):
                break
            url = str(response.url.join(response.headers.get("location", "")))
            hop = urlparse(url)
            if hop.scheme not in ("http", "https") or not hop.hostname:
                raise ExtractError("The page redirected somewhere unsupported.")
            if own and not _public_host(hop.hostname):
                raise ExtractError("The page redirected to an address that is not public.")
        else:
            raise ExtractError("Too many redirects.")
    except httpx.HTTPError as exc:
        raise ExtractError(f"Could not fetch the page: {exc}") from exc
    finally:
        if own:
            await client.aclose()
    if response.status_code >= 400:
        raise ExtractError(f"The page returned HTTP {response.status_code}.")
    if len(response.content) > MAX_BYTES:
        raise ExtractError("The page is larger than 10 MB.")
    kind = response.headers.get("content-type", "")
    if "html" in kind:
        return html_to_text(response.text)
    if "text/" in kind:
        return "", response.text
    if "pdf" in kind:
        return "", extract_file("page.pdf", response.content)
    raise ExtractError(f"Unsupported content type {kind or 'unknown'}.")
