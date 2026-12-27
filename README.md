# Can You Read It

![A web page on which every text that is too pale has a red frame with its contrast](docs/picture.jpg)

Finds the text on a web page that is too pale to read, and tells you a colour that would do.

Most checkers compare two colours from the stylesheet. That works until a text stands on a
gradient, on a photo, on frosted glass, or is half see-through. This one opens the page in a real
browser, makes the letters invisible, takes a picture and measures the pixels that were behind
them.

```
$ python readit.py demo.html --picture pale.png

demo.html  1440x900 light: 13 pieces of text, 6 kinds too pale
   1.58 of 4.5  “Buy it”
                div.row > div.card > a.buy
                #ffffff on #ffc53d, #575757 would do
   1.60 of 4.5  “White on the yellow side is not, in the very”
                main > section.hero > p
                #ffffff on #e4ca8b, #545454 would do
```

`pale.png` is the page with every one of them marked.

## Start

```
pip install playwright pillow numpy
playwright install chromium
python readit.py demo.html
python readit.py https://your-site.example --size 1440x900,390x844 --theme light,dark
```

| | |
| --- | --- |
| `--size 1440x900,390x844` | computer and phone. Lines break elsewhere on a phone, so a text can land on the bright side of a picture |
| `--theme light,dark` | for pages that follow the system |
| `--set theme={theme}` | for pages that keep the theme in localStorage |
| `--picture pale.png` | the page with the pale texts marked |
| `--fail` | ends with an error, for a build |
| `--json` | for programs |

The limits are those of WCAG 2.2, level AA: 4.5 to 1, and 3 to 1 for large text. On a picture the
worst tenth of the pixels decides.

## As a skill for Claude and other agents

`SKILL.md` tells an agent when to run it and what to do with the result. For Claude Code, put the
folder at `.claude/skills/can-you-read-it/`.

## What it can't see

Text inside pictures and SVG, text that only shows on hover or after a click, and pages behind a
log-in. It looks at up to eight screens of a page. And good contrast alone doesn't make a page
usable for everybody.

`python test_readit.py` runs the tests. MIT licence, see [LICENSE](LICENSE).

## Also on the market

[![Get it on codetrademarket](https://codetrademarket.com/badge.svg)](https://codetrademarket.com/listing/9c5a5eb4-d0df-40b4-aaba-9974175211db)

The same thing as one download, and the place for a question that isn't a bug. Made by
[codetrademarket](https://codetrademarket.com), where people sell and [swap code](https://codetrademarket.com/swap).

An AI helped to make this. What was tried, and what wasn't, stands above.
