#!/usr/bin/env python3
"""Check the lesson pages for the mistakes that creep in when they are edited.

    python3 scripts/check_docs.py

Checks: every relative link and image exists; every repository path named in the text
exists; every page in _quarto.yml exists; code fences and ':::' blocks are balanced; no
placeholders are left; every agent prompt is followed by its "why" block; the minutes of
the steps add up to each episode's hands-on time, and the episodes add up to 378 + 42
minutes. Exits with code 1 and a list of problems if anything is wrong.
"""

import re
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
PAGES = sorted(ROOT.glob("*.qmd")) + sorted(ROOT.glob("sessions/*.qmd")) + sorted(ROOT.glob("bonus/*.qmd")) + [ROOT / "README.md"]
EPISODES = sorted(ROOT.glob("sessions/*.qmd")) + sorted(ROOT.glob("bonus/0*.qmd"))
PLACEHOLDER = re.compile(r"EXAMPLE_[A-Z_0-9]+|TODO|FIXME|PLACEHOLDER")
REPO_PATH = re.compile(r"`((?:labs|scripts|hpc_sandbox|gcp|tests|sessions|bonus|assets)/[\w./-]+)`")  # `labs/x/y.py` in prose
problems = []

for page in PAGES:
    name = page.relative_to(ROOT).as_posix()
    text = page.read_text()

    # Links and images: [text](target) where target is a file in this repository.
    prose = re.sub(r"```.*?```", "", text, flags=re.S)             # ignore code blocks
    for target in re.findall(r"\]\(([^)\s]+)\)", prose):
        if re.match(r"(https?:|mailto:|#)", target):
            continue
        if not (page.parent / target.split("#")[0]).exists():
            problems.append(f"{name}: broken link -> {target}")

    # Paths named in running text, such as `labs/pipeline/check_results.py`, must exist.
    for target in set(REPO_PATH.findall(prose)):
        if not (ROOT / target).exists():
            problems.append(f"{name}: names a path that does not exist -> {target}")

    # Every "Copy this prompt to your agent" block is followed by "Why this prompt is shaped this way".
    blocks = re.findall(r"^::: \{\.(agent-prompt|prompt-why)\}", text, flags=re.M)
    if name != "prompts.qmd":
        for kind, following in zip(blocks, blocks[1:] + ["end"]):
            if kind == "agent-prompt" and following != "prompt-why":
                problems.append(f"{name}: an agent prompt has no 'why' block after it")

    # Fences and divs must close.
    in_code, depth = False, 0
    for line in text.splitlines():
        if line.lstrip().startswith("```"):
            in_code = not in_code
        elif not in_code and line.startswith(":::"):
            depth += 1 if line.strip() != ":::" else -1
    if in_code:
        problems.append(f"{name}: a code fence is not closed")
    if depth != 0:
        problems.append(f"{name}: ':::' blocks are not balanced (depth {depth})")

    for found in PLACEHOLDER.findall(text):
        problems.append(f"{name}: placeholder left in the text: {found}")

# Every page named in the site configuration exists.
for target in re.findall(r"(?:href|- ):?\s*([\w/.-]+\.qmd)", (ROOT / "_quarto.yml").read_text()):
    if not (ROOT / target).exists():
        problems.append(f"_quarto.yml: missing page {target}")

# Time budget: steps add up to the episode, episodes add up to the day.
total_hands_on = total_demo = 0
for episode in EPISODES:
    name = episode.relative_to(ROOT).as_posix()
    text = episode.read_text()
    hands_on = int(re.search(r"Hands-on: (\d+) min", text).group(1))
    demo = int(re.search(r"Demo: (\d+) min", text).group(1))
    steps = sum(int(m) for m in re.findall(r"^### Step \d+ \((\d+) min\)", text, re.M))
    if steps != hands_on:
        problems.append(f"{name}: steps add up to {steps} min, the header says {hands_on} min hands-on")
    total_hands_on += hands_on
    total_demo += demo
if (total_hands_on, total_demo) != (378, 42):
    problems.append(f"episodes add up to {total_hands_on} hands-on + {total_demo} demo minutes, expected 378 + 42")

if problems:
    print("\n".join(problems))
    sys.exit(1)
print(f"Docs OK: {len(PAGES)} pages, {total_hands_on} hands-on + {total_demo} demo minutes.")
