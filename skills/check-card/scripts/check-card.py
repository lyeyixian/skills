#!/usr/bin/env python3
"""Draw an Infinitary card body and list its faults before it is sent.

Usage: check-card.py BODY.html [--out DIR] [--title TEXT] [--actions JSON|@FILE]

It lists faults and blocks nothing. The exit code is 0 when it drew the card
and 2 when it could not.
"""
import argparse
import json
import os
import pathlib
import re
import shutil
import struct
import subprocess
import sys
import tempfile
from html.parser import HTMLParser

PICTURES = ("dark", "light", "phone", "row-dark", "row-light", "row-phone", "open")
BOX = "Anything to add? (optional)"
RESOURCES = (
    "/opt/infinitary/resources",
    "/Applications/Infinitary.app/Contents/Resources",
)
CLAIM = re.compile(
    r"\b([Nn]othing|[Nn]one|[Nn]obody|[Nn]owhere|[Nn]ever|[Cc]annot|[Cc]an't|[Cc]ould not|[Ii]mpossible|"
    r"[Uu]nable|[Mm]issing|[Nn]o way|[Nn]o such|[Nn]ot found|[Nn]ot connected|[Dd]oes not|[Dd]oesn't|[Tt]here is no|"
    r"[Nn]o \w+ (?:has|have|does|exists|is|can)|[Pp]robably|[Ll]ikely|[Uu]nlikely|[Pp]ossibly|[Pp]erhaps|"
    r"[Mm]aybe|might|may|[Ss]eems|[Aa]ppears)\b"
)
# Elements whose words are a block of their own: a sentence does not run across one.
BLOCKS = set(
    "p li td th h1 h2 h3 h4 h5 h6 summary label legend figcaption div blockquote details ul ol table tr "
    "fieldset figure pre dt dd br option select button textarea text title desc section article".split()
)


class Card(HTMLParser):
    """The words of a card body, one block each, and what its form holds."""

    def __init__(self):
        super().__init__()
        self.blocks = [""]
        self.hidden = 0
        self.picks = False
        self.style = False
        self.fields = []  # (id, the label around it) of each text field
        self.labels = []  # [for, text] of each label
        self.open_labels = []

    def handle_starttag(self, tag, attrs):
        attrs = dict(attrs)
        if tag in BLOCKS:
            self.blocks.append("")
        if tag in ("style", "script", "template"):
            self.hidden += 1
            self.style |= tag == "style"
        kind = (attrs.get("type") or "text").lower()
        if tag == "select" or (tag == "input" and kind in ("radio", "checkbox")):
            self.picks = True
        if tag == "label":
            self.labels.append([attrs.get("for"), ""])
            self.open_labels.append(self.labels[-1])
        if tag == "textarea" or (tag == "input" and kind == "text"):
            self.fields.append((attrs.get("id"), self.open_labels[-1] if self.open_labels else None))
        for name in ("alt", "aria-label", "title", "placeholder"):
            if attrs.get(name):
                self.blocks += [attrs[name], ""]

    def handle_endtag(self, tag):
        if tag in BLOCKS:
            self.blocks.append("")
        if tag in ("style", "script", "template"):
            self.hidden -= 1
        if tag == "label" and self.open_labels:
            self.open_labels.pop()

    def handle_data(self, data):
        if self.hidden:
            return
        self.blocks[-1] += data
        for label in self.open_labels:
            label[1] += data

    def has_box(self):
        def says_box(label):
            return label is not None and " ".join(label[1].split()) == BOX

        return any(
            says_box(around) or any(says_box(each) for each in self.labels if each[0] and each[0] == ident)
            for ident, around in self.fields
        )

    def sentences(self):
        for block in self.blocks:
            # A body with no tags is plain text, where a new line ends a paragraph.
            for part in re.split(r"(?<=[.?!])\s+|\n\s*\n", block):
                sentence = " ".join(part.split())
                if sentence:
                    yield sentence


def listing(heading, lines):
    print(f"{heading}: {len(lines)}")
    for line in lines:
        print(f"  - {line}")


def list_words(body, extra):
    card = Card()
    card.feed(body)
    card.close()
    sentences = list(card.sentences()) + extra
    words = {s: sum(1 for w in s.split() if re.search(r"\w", w)) for s in sentences}
    listing("Dashes or curly quotes", [s for s in sentences if re.search("[\u2013\u2014\u2018\u2019\u201c\u201d]", s)])
    listing("Sentences over 25 words", [f"{words[s]} words: {s}" for s in sentences if words[s] > 25])
    listing(
        "Says something is missing, impossible or probable (check it at the source)",
        [s for s in sentences if CLAIM.search(s)],
    )
    listing(f'Pick without the "{BOX}" box', ["add the box under the options"] if card.picks and not card.has_box() else [])
    if card.style:
        print("The automation row leaves out this card's <style>. Look at the row pictures.")


class Moved(Exception):
    """The app's files are not where an earlier version had them."""


def find_app(given):
    for each in [given] if given else RESOURCES:
        if (pathlib.Path(each) / "self-source/src").is_dir():
            return pathlib.Path(each)
    raise Moved(f"no app source under {given or ' or '.join(RESOURCES)}")


class Asar:
    """The app's packed node modules, unpacked one package at a time."""

    def __init__(self, path, cache):
        self.path = path
        with open(path, "rb") as f:
            _, pickle, _, size = struct.unpack("<4I", f.read(16))
            header = json.loads(f.read(size))
        self.base = 8 + pickle
        self.modules = header["files"]["node_modules"]["files"]
        stat = path.stat()
        self.out = cache / f"{stat.st_size}-{int(stat.st_mtime)}" / "node_modules"

    def unpack(self, name):
        """Unpack a package and what it depends on. A bundled package is not there to unpack."""
        node = {"files": self.modules}
        for part in name.split("/"):
            node = node.get("files", {}).get(part)
            if node is None:
                return False
        target = self.out / name
        if target.is_dir():
            return True
        target.parent.mkdir(parents=True, exist_ok=True)
        # Unpack aside and rename, so a second run never reads half a package.
        aside = pathlib.Path(tempfile.mkdtemp(dir=target.parent))
        with open(self.path, "rb") as f:
            self._write(f, node, aside)
        try:
            aside.rename(target)
        except OSError:
            shutil.rmtree(aside)
        manifest = json.loads((target / "package.json").read_text(encoding="utf-8"))
        for dependency in manifest.get("dependencies", {}):
            self.unpack(dependency)
        return True

    def _write(self, f, node, path):
        if "files" in node:
            path.mkdir(exist_ok=True)
            for name, child in node["files"].items():
                self._write(f, child, path / name)
        elif "offset" in node:
            f.seek(self.base + int(node["offset"]))
            path.write_bytes(f.read(node["size"]))


def find_chrome():
    if os.environ.get("CHROME"):
        return os.environ["CHROME"]
    home = pathlib.Path.home()
    for cache in (home / ".cache/ms-playwright", home / "Library/Caches/ms-playwright"):
        found = sorted(cache.glob("chromium_headless_shell-*/*/*headless*shell"))
        if found:
            return str(found[-1])
    for name in ("chromium", "chromium-browser", "google-chrome"):
        if shutil.which(name):
            return shutil.which(name)
    mac = "/Applications/Google Chrome.app/Contents/MacOS/Google Chrome"
    if os.path.exists(mac):
        return mac
    raise RuntimeError("no Chrome found. Set CHROME to the path of one.")


def draw(app, job):
    """Run the app's own drawing code under Node, and unpack each package it asks for."""
    cache = pathlib.Path(os.environ.get("XDG_CACHE_HOME") or pathlib.Path.home() / ".cache") / "check-card"
    if not (app / "app.asar").is_file():
        raise Moved(f"no app.asar under {app}")
    try:
        asar = Asar(app / "app.asar", cache)
    except (KeyError, ValueError, struct.error) as error:
        raise Moved(f"app.asar has a new shape: {error!r}") from error
    node = shutil.which("node")
    if not node:
        raise RuntimeError("no node on PATH. Node 24 or later runs the app's code.")
    job = dict(job, app=str(app), modules=str(asar.out), chrome=find_chrome())
    program = pathlib.Path(__file__).resolve().with_name("app-pages.mjs")
    if not asar.unpack("typescript"):
        raise Moved("app.asar no longer holds the typescript package")
    for package in ("htmlparser2", "zod", "typebox", "@earendil-works/pi-ai"):
        asar.unpack(package)
    asked = set()
    while True:
        done = subprocess.run(
            [node, "--no-warnings", str(program)],
            input=json.dumps(job), capture_output=True, text=True, timeout=180,
        )
        missing = re.search(r"Cannot find package '([^']+)'", done.stderr)
        if done.returncode and missing and missing[1] not in asked and asar.unpack(missing[1]):
            asked.add(missing[1])
            continue
        break
    if done.returncode == 3:
        raise Moved(done.stderr.strip())
    if done.returncode:
        raise RuntimeError(done.stderr.strip()[-2000:])
    return json.loads(done.stdout)


def main():
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("body", type=pathlib.Path)
    parser.add_argument("--out", type=pathlib.Path, help="folder for the pictures (default: a new temp folder)")
    parser.add_argument("--title", default="Card title", help="the card's title, as you will send it")
    parser.add_argument("--actions", help="the card's buttons, as you will send them: JSON or @file")
    parser.add_argument("--app", default=os.environ.get("INFINITARY_RESOURCES"), help="the app's resources folder")
    args = parser.parse_args()

    body = args.body.read_text(encoding="utf-8")
    actions = args.actions
    if actions and actions.startswith("@"):
        actions = pathlib.Path(actions[1:]).read_text(encoding="utf-8")
    actions = json.loads(actions) if actions else [
        {"id": "first", "label": "First button", "default": True},
        {"id": "second", "label": "Second button"},
    ]
    extra = [a["label"] for a in actions] if args.actions else []
    if args.title != parser.get_default("title"):
        extra.append(args.title)
    list_words(body, extra)

    # Chrome draws a blank picture from a relative path.
    # The app removes CLAUDE_CODE_TMPDIR when its work ends, so pictures there do not pile up.
    # mkdtemp takes "" as the working folder and fails on a missing one, so both get None,
    # the system's temp folder.
    task = os.environ.get("CLAUDE_CODE_TMPDIR", "")
    folder = task if os.path.isdir(task) else None
    out = (args.out or pathlib.Path(tempfile.mkdtemp(prefix="check-card-", dir=folder))).resolve()
    out.mkdir(parents=True, exist_ok=True)
    # A tall picture comes as name-1.png, name-2.png and so on.
    ours = re.compile(rf"({'|'.join(PICTURES)})((-\d+)?\.png|\.html)")
    for old in out.iterdir():
        if ours.fullmatch(old.name):
            old.unlink()

    try:
        drawn = draw(find_app(args.app), {
            "body": body, "title": args.title, "actions": actions, "out": str(out), "base": os.getcwd(),
        })
    except Moved as error:
        print(f"The app's files have moved or changed, so nothing was drawn and no label was measured: {error}")
        return 2
    except (RuntimeError, OSError, subprocess.TimeoutExpired) as error:
        print(f"Could not draw the card, so no label was measured: {error}")
        return 2
    listing("Labels under 11 px, by view", drawn["labels"])
    if drawn["row"]:
        print(f"Automation row: not drawn. {drawn['row']}")
    print("Pictures (folds closed, except in the open pictures). Open and look at each one:")
    for name in drawn["pictures"]:
        print(f"  {out / name}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
