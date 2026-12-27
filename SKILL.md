---
name: can-you-read-it
description: Use after changing colours, themes, pictures or backgrounds on a web page, and before calling a page finished. Opens it in a browser, measures the pixels behind every text and lists what is too pale, with a colour that would do.
---

# Can you read it?

Looking at a screenshot is not enough to see pale text. Measure it:

```bash
python readit.py http://localhost:3000/ http://localhost:3000/pricing \
  --size 1440x900,390x844 --theme light,dark --picture /tmp/pale.png
```

- The site keeps its theme in localStorage: add `--set theme={theme}`.
- Look at the picture as well. It shows where the text is.

For each line it prints:

1. Find the rule that sets the colour. Most pale texts share one variable, so change that one
   and not twenty places.
2. Take the colour it proposes, or a stronger one that fits the design. The proposal has the
   same hue and only just passes.
3. "Change the background" means no text colour can do it: put a darker layer between picture and
   text, or move the text off the picture.
4. Run it again, in both themes and both sizes. On a phone lines break elsewhere, and a text that
   was on the dark side of a picture lands on the bright one.

Don't switch the check off for "decoration". If it is words, somebody tries to read it.
