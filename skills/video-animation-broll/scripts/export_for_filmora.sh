#!/usr/bin/env bash
# Lint, render, encode for Filmora V15, QA and write the recipe. See export.mjs for options.
exec node "$(dirname "$0")/export.mjs" "$@"
