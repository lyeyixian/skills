#!/usr/bin/env python3
"""Read public web pages as plain text.

    read-page.py URL [URL ...]                 the text of each page
    read-page.py URL --find WORD [--find ...]  only the passages around each word

Each page starts with a line that gives its status, its address after redirects,
its title, its date when there is one, and the length of its text. A page that
did not load, is not text, or holds almost no text without JavaScript is marked
NOT READ, so a missing word is never mistaken for a page that says nothing about it.
The exit code is 1 when any page was not read.
"""
import argparse
import re
import sys
import urllib.error
import urllib.parse
import urllib.request
from concurrent.futures import ThreadPoolExecutor
from html.parser import HTMLParser

SKIP = {"script", "style", "noscript", "svg", "template", "nav", "footer", "iframe"}
BLOCK = {"p", "div", "li", "tr", "br", "section", "article", "table", "ul", "ol", "pre",
         "h1", "h2", "h3", "h4", "h5", "h6", "dt", "dd", "blockquote", "main", "header"}
DATES = {"article:modified_time", "article:published_time", "last-modified", "date",
         "datemodified", "datepublished", "citation_date"}
LIMIT = 5_000_000


class Page(HTMLParser):
    def __init__(self):
        super().__init__(convert_charrefs=True)
        self.parts, self.skip, self.title, self.date, self.in_title = [], [], "", "", False
        self.moved = ""

    def handle_starttag(self, tag, attrs):
        a = dict(attrs)
        if tag == "meta" and (a.get("http-equiv") or "").lower() == "refresh":
            m = re.search(r"url\s*=\s*['\"]?([^'\"]+)", a.get("content") or "", re.I)
            self.moved = m.group(1).strip() if m else ""
        elif tag == "meta":
            name = (a.get("property") or a.get("name") or a.get("itemprop") or "").lower()
            if name in DATES and a.get("content") and not self.date:
                self.date = a["content"][:25]
        elif tag == "time" and a.get("datetime") and not self.date:
            self.date = a["datetime"][:25]
        if tag == "title" and not self.title:
            self.in_title = True
        elif tag in SKIP:
            self.skip.append(tag)
        elif not self.skip:
            if tag in BLOCK:
                self.parts.append("\n")
            if tag in {"h1", "h2", "h3", "h4"}:
                self.parts.append("#" * int(tag[1]) + " ")
            elif tag == "li":
                self.parts.append("- ")
            elif tag in {"td", "th"}:
                self.parts.append(" | ")

    def handle_endtag(self, tag):
        if tag == "title":
            self.in_title = False
        elif tag in SKIP and tag in self.skip:
            while self.skip and self.skip.pop() != tag:
                pass
        elif tag in BLOCK and not self.skip:
            self.parts.append("\n")

    def handle_data(self, data):
        if self.in_title:
            self.title += data
        elif not self.skip:
            self.parts.append(data)

    def text(self):
        t = re.sub(r"[ \t\r\f\v\u00a0]+", " ", "".join(self.parts))
        return re.sub(r" ?\n[ \n]*", "\n", t).strip()


def read(url, timeout=25, hops=2):
    """Return a dict: url, status, final, date, title, text, problem."""
    out = {"url": url, "status": 0, "final": url, "date": "", "title": "", "text": "", "problem": ""}
    if not re.match(r"https?://", url):
        return out | {"problem": "only http and https addresses"}
    ask = urllib.request.Request(url, headers={
        "User-Agent": "Mozilla/5.0 (compatible; read-page)", "Accept": "text/html,text/markdown,text/plain,*/*"})
    try:
        with urllib.request.urlopen(ask, timeout=timeout) as r:
            body, kind = r.read(LIMIT), (r.headers.get_content_type() or "")
            out |= {"status": r.status, "final": r.url, "date": r.headers.get("Last-Modified", "")}
            charset = r.headers.get_content_charset()
    except urllib.error.HTTPError as e:
        return out | {"status": e.code, "final": e.url, "problem": f"the site answered {e.code}"}
    except Exception as e:  # DNS, TLS, timeout: one line, never a traceback
        return out | {"problem": f"{type(e).__name__}: {e}"[:160]}
    if kind == "application/pdf" or body[:5] == b"%PDF-":
        return out | {"problem": "a PDF; use pdftotext"}
    if not charset:  # a page may name its charset only in its own head
        m = re.search(rb"<meta[^>]+charset\s*=\s*['\"]?([\w-]+)", body[:2048], re.I)
        charset = m.group(1).decode() if m else "utf-8"
    # An image or an archive would decode to noise that reads as a page. UTF-16 text holds zero bytes too.
    if b"\0" in body[:4096] and not charset.lower().startswith("utf-16"):
        return out | {"problem": f"{kind} is not text"}
    try:
        raw = body.decode(charset, "replace")
    except LookupError:
        raw = body.decode("utf-8", "replace")
    if "html" not in kind and not re.match(r"\s*<(!doctype|html)", raw[:200], re.I):
        out["text"] = raw.strip()
    else:
        p = Page()
        p.feed(raw)
        if p.moved and hops and len(p.text()) < 500:  # a page that only sends you on
            return read(urllib.parse.urljoin(out["final"], p.moved), timeout, hops - 1) | {"url": url}
        out |= {"title": " ".join(p.title.split()), "date": p.date or out["date"], "text": p.text()}
    if re.search(r"just a moment|enable javascript|verify you are human|access denied", (out["title"] + out["text"][:600]), re.I) and len(out["text"]) < 3000:
        out["problem"] = "the site shows a check or needs JavaScript"
    elif len(out["text"]) < 200:
        out["problem"] = f"only {len(out['text'])} characters of text; the page may need JavaScript"
    return out


def passages(text, word, around):
    found, last = [], -1
    # The text keeps the source's line breaks, so a space in the search also matches one.
    for m in re.finditer(r"\s+".join(map(re.escape, word.split())), text, re.I):
        if m.start() < last:
            continue
        a, last = max(0, m.start() - around), m.end() + around
        found.append(" ".join(text[a:last].split()))
    return found


def show(page, words, around, most, limit):
    mark = "NOT READ" if page["problem"] else "read"
    lines = [f"== {mark} {page['status'] or '-'} {page['final']}"]
    lines.append("   " + "; ".join(x for x in (page["title"], page["date"] and f"date {page['date']}",
                                               f"{len(page['text'])} characters", page["problem"]) if x))
    if words and not page["problem"]:
        for w in words:
            hits = passages(page["text"], w, around)
            lines.append(f"-- {w}: {len(hits)} passage{'' if len(hits) == 1 else 's'}")
            lines += [f"   {h}" for h in hits[:most]]
    elif page["text"]:
        t = page["text"]
        lines.append(t[:limit] + (f"\n[cut: {len(t) - limit} more characters; use --find or --limit]" if len(t) > limit else ""))
    return "\n".join(lines)


def main(argv=None):
    p = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    p.add_argument("urls", nargs="+", metavar="URL")
    p.add_argument("--find", action="append", default=[], metavar="WORD")
    p.add_argument("--around", type=int, default=200, help="characters each side of a word (200)")
    p.add_argument("--most", type=int, default=3, help="passages shown for each word (3)")
    p.add_argument("--limit", type=int, default=8000, help="characters shown for a whole page (8000)")
    p.add_argument("--timeout", type=float, default=25, help="seconds to wait for a silent site (25)")
    a = p.parse_args(argv)
    with ThreadPoolExecutor(4) as pool:
        pages = list(pool.map(lambda url: read(url, a.timeout), a.urls))
    print("\n\n".join(show(x, a.find, a.around, a.most, a.limit) for x in pages))
    return 1 if any(x["problem"] for x in pages) else 0


if __name__ == "__main__":
    sys.exit(main())
