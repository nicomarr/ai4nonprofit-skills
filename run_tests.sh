#!/usr/bin/env bash
# Run both skills' test suites, each in its own pytest process.
#
# The two quarto-*-companion skills deliberately mirror each other's
# module names (a design decision: duplicated machinery, no shared
# library), so their suites cannot share one Python process. Two
# invocations sidestep every import collision.
set -e
python -m pytest quarto-revealjs-companion/tests -q "$@"
python -m pytest quarto-website-companion/tests -q "$@"
echo "Both suites passed."
