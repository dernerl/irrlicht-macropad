#!/bin/zsh
# Rebuild the README's "How it works" diagram (assets/how-it-works.svg) from
# its source docs/diagrams/how-it-works.json with archify
# (https://github.com/tt-a1i/archify, 3.3 or newer).
#
#   tools/make_diagram.sh
#
# Edit the JSON, not the SVG. archify validates the layout and checks it in a
# headless Chromium, then exports one SVG that follows the reader's light or
# dark mode. ARCHIFY points to the archify folder (default: the Claude Code
# skill location); ARCHIFY_CHROME may name the Chromium browser to use.

set -eu

REPO=${0:A:h:h}
ARCHIFY=${ARCHIFY:-$HOME/.claude/skills/archify}
[[ -f $ARCHIFY/bin/export-svg.mjs ]] || { print -r -- "archify 3.3+ not found: set ARCHIFY" >&2; exit 1 }

cd "$REPO"
evidence=$(mktemp -d)
trap 'rm -rf "$evidence"' EXIT
node "$ARCHIFY/bin/archify.mjs" finalize architecture docs/diagrams/how-it-works.json \
    docs/diagrams/how-it-works.html --quality showcase --out-dir "$evidence"
# export-svg.mjs never overwrites, so export next to the evidence and move.
node "$ARCHIFY/bin/export-svg.mjs" docs/diagrams/how-it-works.html "$evidence/how-it-works.svg" auto
mv "$evidence/how-it-works.svg" assets/how-it-works.svg
print -r -- "Wrote assets/how-it-works.svg"
