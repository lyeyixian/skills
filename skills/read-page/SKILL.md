---
name: read-page
description: Read a public web page as plain text, with its exact words, and get a clear warning when it was not read. Use whenever a task reads a web page from the shell, in place of curl or your own HTML parsing.
---

# Read a web page

Run the script on the address. `scripts/read-page.py` is in this skill's folder. It needs only Python 3.

```sh
python3 <skill folder>/scripts/read-page.py URL [URL ...]
python3 <skill folder>/scripts/read-page.py URL --find "free tier" --find retention
```

| Option | What it does | Default |
| --- | --- | --- |
| `--find WORD` | Shows only the passages around the word. Give it once for each word. Case does not matter. | whole page |
| `--around N` | Characters on each side of a found word | 200 |
| `--most N` | Passages shown for each word | 3 |
| `--limit N` | Characters shown of a whole page | 8000 |
| `--timeout N` | Seconds to wait for a site that sends nothing | 25 |

## Read the result

Each page starts with two lines:

```
== read 200 https://example.com/final-address
   Page title; date 2026-11-03; 5321 characters
```

The first line has `read` or `NOT READ`, the status and the address after redirects. The second has the title, the date if the page or the server gives one, and the length of the text. For `NOT READ`, it ends with the reason.

The exit code is 1 if a page was not read.

- `0 passages` means that the page loaded and its text does not hold the word.
- `NOT READ` gives no passage count. You do not know what the page says. Do not report that it says nothing about your question. Find another address or another source.

The script follows redirects, and a page that only sends you on with a meta refresh.

## Limits

- It does not read PDFs. Use `pdftotext`.
- It does not read pages behind a sign-in. Use the task's browser.
- It does not run JavaScript. The check for a page that needs JavaScript is a guess from the text length: under 200 characters, or a short page that asks for JavaScript or a human check. A page with more text can still be missing what JavaScript adds.
- It leaves out menus and footers (`nav` and `footer`), so `--find` does not search them.
- It reads the first 5,000,000 bytes of a page.
