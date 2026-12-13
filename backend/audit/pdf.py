import io
import time
from urllib.parse import urlparse, unquote
from pypdf import PdfReader

PDF_PAGES = 10  # spec sheets only (D47); bigger catalogs are the paid plan
PDF_CHARS = 5000  # about one average HTML page of extraction text, so a PDF costs <= one page of quota


def read_pdf(data, url, end=float("inf"), clock=time.monotonic):
    """PDF bytes -> {"title", "lines"}: text of the first PDF_PAGES pages, whole lines, at most PDF_CHARS chars."""
    def check(*_):
        if clock() > end:
            raise TimeoutError

    try:
        reader = PdfReader(io.BytesIO(data))
        if reader.is_encrypted:
            raise ValueError("encrypted")
        # shortcut: one page's content-stream parse runs before the first visitor check (pypdf caps it at 2M tokens, ~1 s measured); move parsing to a killable subprocess if crawls are seen overrunning CRAWL_SECONDS
        texts = []
        for page in reader.pages[:PDF_PAGES]:
            check()
            texts.append(page.extract_text(visitor_text=check) or "")
        title = reader.metadata.title if reader.metadata else None
    except Exception:  # untrusted bytes: pypdf raises many types on malformed files; one bad PDF must not end the crawl
        raise ValueError("pdf (unreadable)")
    lines, total = [], 0
    for line in (l.strip() for text in texts for l in text.splitlines()):
        if not line:
            continue
        if total + len(line) > PDF_CHARS:
            break
        lines.append(line)
        total += len(line)
    if sum(c.isprintable() and not c.isspace() for t in texts for c in t) < 20:
        raise ValueError("pdf (no text)")
    if sum(c.isprintable() and not c.isspace() for l in lines for c in l) < 20:
        raise ValueError("pdf (unreadable)")  # a text layer exists, but its first line alone is over PDF_CHARS (D49)
    if not (isinstance(title, str) and title.strip()):
        title = unquote(urlparse(url).path.rsplit("/", 1)[-1])
    return {"title": title.strip(), "lines": lines}
