---
name: check-card
description: Draw an Infinitary card body as the app does and list its faults before you send it. Use before every `infinitary-card-axi emit`, when you write or revise a card body, and when you check how a card looks in dark, in light, on a phone or as a row of an automation card.
---

# Check a card

Run the script on the card body before you send the card. `scripts/check-card.py` is in this skill's folder.

```sh
python3 <skill folder>/scripts/check-card.py BODY.html --title "Card title" --actions @actions.json
```

`--title` and `--actions` are optional. Give the same values as for `infinitary-card-axi emit`, so that the script checks their words too. Run the command from your working copy if the body names pictures by a relative path.

1. Open each picture that the script names, and look at it.
2. Fix the faults in the body.
3. Run the script again.

## What it draws

| Picture | What it shows |
| --- | --- |
| `dark.png`, `light.png` | The card at 750 px |
| `phone.png` | The card at 340 px, in dark |
| `row-dark.png`, `row-light.png`, `row-phone.png` | The card as a row of an automation card |
| `open.png` | The card at 750 px, in dark, with every fold open. Only for a card with a closed fold. |

A tall picture is in columns at full size. Read them from left to right. The cut between two columns can go through a line. A very tall picture comes as more than one file, such as `dark-1.png` and `dark-2.png`.

A row leaves out the card's own `<style>` block. Put each style on its element, or draw an SVG.

The script does not draw a row if the app gives the card a place of its own, for example when the body has a picture or a script.

A script in the body does not run, so a figure shows its resting markup.

The other pictures show the folds closed. No picture shows what the app adds after you send the card, such as the footer buttons.

## What it lists

- Dashes and curly quotes.
- Sentences with more than 25 words.
- Each sentence that says something is missing, impossible or probable. Check each one at its source.
- A pick without the "Anything to add? (optional)" box.
- Text under 11 px, for each width. It leaves out the app's own trade-off chart.

The script lists faults and blocks nothing. Some lines that it lists are correct as they are. The exit code is 0 when it drew the card.

## If it cannot draw

The exit code is 2, and the word lists still print.

- "The app's files have moved or changed": an app update broke the script. Do not use an old picture. Report it, and fix `scripts/app-pages.mjs`.
- Chrome or Node is missing: the message says which. Set `CHROME` to use a different Chrome.

The script needs Python 3, Node 24 or later, and a Chrome. It runs the app's own drawing code from the app's `resources` folder. `--app` or `INFINITARY_RESOURCES` names a different folder. It keeps the app's packages that it unpacks in `~/.cache/check-card`.
