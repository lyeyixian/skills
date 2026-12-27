#!/usr/bin/env python3
"""Tests of check-card.py. Usage: python3 check-card.test.py

The drawing tests need the Infinitary app, Node and a Chrome. The Node versions
test also needs Node 24 and Node 26 from nvm. The card bodies are cut down from
real cards, without their private words.
"""
import os
import pathlib
import subprocess
import sys
import tempfile
import unittest

SCRIPT = pathlib.Path(__file__).with_name("check-card.py")
LINUX, MAC = pathlib.Path("/opt/infinitary/resources"), pathlib.Path("/Applications/Infinitary.app/Contents/Resources")
APP = pathlib.Path(os.environ.get("INFINITARY_RESOURCES") or (MAC if MAC.is_dir() else LINUX))
NVM = pathlib.Path(os.environ.get("NVM_DIR") or pathlib.Path.home() / ".nvm")

# One fault of each kind that the wording lists report, among lines that are fine.
WORDING = """
<p>The command draws the card in dark, in light and at phone width.</p>
<p>The update moved the styles — the preview is now wrong.</p>
<p>The box says \u201cAnything to add\u201d under the options.</p>
<p>Eight tasks each built their own preview page that day, because the app gives the crew no picture of a card and the writing rules ask for a search.</p>
<p>Some banks probably email card payments.</p>
<p>Nothing you have covers bug finding.</p>
"""

PICK = """
<fieldset><legend>How should the crew check a card?</legend>
<label><input type="radio" name="check" value="script"> One script</label>
<label><input type="radio" name="check" value="steps"> Written steps</label>
</fieldset>
"""
BOX = '<p><label for="more">Anything to add? (optional)</label><textarea id="more" name="more"></textarea></p>'

# A drawing 750 units wide: its 12.5 px labels shrink to under 6 px at phone width.
DRAWING = """
<figure aria-label="Write the card, then run one command.">
<svg viewBox="0 0 750 60" width="100%">
<rect x="0" y="10" width="200" height="40" fill="var(--bg-3)"/><text x="12" y="35">Write the card</text>
<rect x="240" y="10" width="200" height="40" fill="var(--bg-3)"/><text x="252" y="35">Run one command</text>
</svg></figure>
"""

# The steps drawing whose boxes came from a style sheet, which a row leaves out.
SHEET = """
<style>.flow{display:flex;gap:8px}.step{border:1px dashed var(--fg-3);padding:8px}</style>
<figure aria-label="Write the card, build a page, take pictures.">
<div class="flow"><div class="step">Write the card</div><div class="step">Build a page</div><div class="step">Take pictures</div></div>
</figure>
"""


def run(body, app=APP, out=None, node=None):
    """Run the script on a card body. `node` is a folder with the Node to use instead of the one on PATH."""
    with tempfile.TemporaryDirectory() as tmp:
        card = pathlib.Path(tmp, "card.html")
        card.write_text(body, encoding="utf-8")
        out = pathlib.Path(out or tmp, "out")
        done = subprocess.run(
            [sys.executable, "-I", str(SCRIPT), str(card), "--out", str(out), "--app", str(app)],
            capture_output=True, text=True, timeout=240,
            env=dict(os.environ, PATH=f"{node}{os.pathsep}{os.environ['PATH']}") if node else None,
        )
        pages = {p.name: p.read_text(encoding="utf-8") for p in out.glob("*.html")}
        pictures = {p.name: p.stat().st_size for p in out.glob("*.png")}
        return done, pages, pictures


def section(text, heading):
    """The lines that the report lists under one heading."""
    lines, on = [], False
    for line in text.splitlines():
        if line.startswith(heading):
            on = True
        elif on and line.startswith("  - "):
            lines.append(line[4:])
        else:
            on = False
    return lines


class Wording(unittest.TestCase):
    """Intent: list dashes, curly quotes, long sentences and claims to check."""

    @classmethod
    def setUpClass(cls):
        cls.done = run(WORDING)[0]

    def test_lists_dashes_and_curly_quotes(self):
        self.assertEqual(section(self.done.stdout, "Dashes or curly quotes"), [
            "The update moved the styles \u2014 the preview is now wrong.",
            "The box says \u201cAnything to add\u201d under the options.",
        ])

    def test_lists_a_sentence_over_25_words(self):
        found = section(self.done.stdout, "Sentences over 25 words")
        self.assertEqual(len(found), 1)
        self.assertTrue(found[0].startswith("29 words: Eight tasks"), found[0])

    def test_lists_missing_and_probable_claims(self):
        found = section(self.done.stdout, "Says something is missing")
        self.assertIn("Some banks probably email card payments.", found)
        self.assertIn("Nothing you have covers bug finding.", found)
        self.assertNotIn("The command draws the card in dark, in light and at phone width.", found)

    def test_faults_do_not_block(self):
        self.assertEqual(self.done.returncode, 0, self.done.stderr)


class TextBox(unittest.TestCase):
    """Intent: each card with a pick has the optional text box."""

    def test_lists_a_pick_without_the_box(self):
        self.assertIn('Pick without the "Anything to add? (optional)" box: 1', run(PICK)[0].stdout)

    def test_accepts_a_pick_with_the_box(self):
        self.assertIn('Pick without the "Anything to add? (optional)" box: 0', run(PICK + BOX)[0].stdout)


class Drawing(unittest.TestCase):
    """Intent: draw dark, light, phone width and the automation row with the app's files."""

    def test_draws_the_card_and_its_row(self):
        done, _, pictures = run(DRAWING)
        self.assertEqual(done.returncode, 0, done.stdout + done.stderr)
        self.assertEqual(sorted(pictures), [
            "dark.png", "light.png", "phone.png",
            "row-dark.png", "row-light.png", "row-phone.png",
        ])

    def test_lists_labels_too_small_at_phone_width_only(self):
        found = section(run(DRAWING)[0].stdout, "Labels under 11 px")
        self.assertTrue(any("phone" in line and "Write the card" in line for line in found), found)
        self.assertFalse(any(line.startswith("at full width") for line in found), found)

    def test_row_leaves_out_the_style_sheet(self):
        done, pages, _ = run(SHEET)
        self.assertIn(".step{", pages["dark.html"])
        self.assertNotIn(".step{", pages["row-dark.html"])
        self.assertIn("The automation row leaves out this card's <style>", done.stdout)


class NodeVersions(unittest.TestCase):
    """Intent: a card draws on Node 26 as it does on Node 24. Node 26 stopped with
    "bad option: --experimental-transform-types", so it drew nothing."""

    def test_node_26_draws_what_node_24_draws(self):
        folders = {major: sorted(NVM.glob(f"versions/node/v{major}.*/bin")) for major in (24, 26)}
        absent = [f"Node {major}" for major, found in folders.items() if not found]
        if absent:
            self.skipTest(f"nvm has no {' and no '.join(absent)}")
        pages = {}
        for major, found in folders.items():
            done, pages[major], pictures = run(DRAWING, node=found[-1])
            self.assertEqual(done.returncode, 0, f"Node {major}: {done.stdout}{done.stderr}")
            self.assertEqual(sorted(pictures), [
                "dark.png", "light.png", "phone.png",
                "row-dark.png", "row-light.png", "row-phone.png",
            ], f"Node {major}")
        self.assertEqual(pages[26], pages[24])


class MovedApp(unittest.TestCase):
    """Intent: after an app update, say so and draw nothing wrong."""

    def test_says_so_and_leaves_no_picture(self):
        with tempfile.TemporaryDirectory() as tmp:
            # The installed app, but for one file that an update has renamed.
            app = pathlib.Path(tmp, "app")
            source = APP / "self-source/src"
            gone = source / "renderer/src/cards/prototypeSrcdoc.ts"
            copy = app / "self-source/src"
            copy.parent.mkdir(parents=True)
            subprocess.run(["cp", "-r", str(source), str(copy)], check=True)
            (copy / gone.relative_to(source)).rename(copy / "renderer/src/cards/moved.ts")
            (app / "app.asar").symlink_to(APP / "app.asar")
            stale = pathlib.Path(tmp, "out")
            stale.mkdir()
            (stale / "dark.png").write_bytes(b"old picture")
            done, _, pictures = run(WORDING, app=app, out=tmp)
        self.assertEqual(done.returncode, 2, done.stdout + done.stderr)
        self.assertIn("The app's files have moved or changed", done.stdout)
        self.assertEqual(pictures, {})
        self.assertEqual(len(section(done.stdout, "Dashes or curly quotes")), 2)


if __name__ == "__main__":
    unittest.main()
