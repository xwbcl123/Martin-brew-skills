# Martin PPTX Skill Evaluation Suite

Standardized regression benchmark and deterministic grading harness for `martin-pptx-skill`.

## Files

- `evals.json`: 6 benchmark cases (compatible with `skill-creator` schemas) covering:
  1. `eval-01-short-regulatory-synergy` — ≤12p structure loop, zero chapter dividers, `advise-not-decide`, `①②③` numbering.
  2. `eval-02-long-strategy-deck` — >20p mandatory chapter dividers (`Icon + Separation Line + Text`), breadcrumbs, `Model + Original Figure`.
  3. `eval-03-language-logic-defect-remediation` — fixing missing subjects/verbs, count jumps, misaligned grids, vague attribution, process leakage, and text walls.
  4. `eval-04-visual-first-infographic-routing` — routing `Codex` (`gpt-6-luna`) / `Anti-Gravity` (`image-generator`) across visual forms + transparent cutouts.
  5. `eval-05-mid-length-decision-deck` — Fact & Boundary Table resolving oral-vs-source conflicts, single decision summary page, native editable charts.
  6. `eval-06-data-authority-and-ownership` — Opus thread audit top blind spots: next-steps group ownership boundary, lexicon verification, Knowledge-before-Application regulatory skeleton.
  Every case carries an `expectations` array (natural-language assertions for the grader), its `audience_role`, and deterministic `checks`.
- `regression-matrix.json`: Optional local regression matrix mapping accepted finals vs pre-rework drafts (omitted from the public repo when binary fixtures live outside Git; `test_regression_matrix` skips cleanly when absent).
- `../scripts/eval_deck_quality.py`: Deterministic evaluator for built `.pptx` decks (14 checks with stable ids) and Markdown Outlines / specs, emitting `skill-creator`-compatible `grading.json` with non-failing `warnings`.
- `../tests/test_eval_deck_quality.py`: Unit tests for every rule (synthetic decks and optional template builder patterns) plus the optional regression matrix.

## Running Checks

```bash
# 1. Unit & contract test suite
python3 -B -m unittest discover -s skills/martin-pptx-skill/tests -v

# 2. Evaluate a built PPTX deck
python3 skills/martin-pptx-skill/scripts/eval_deck_quality.py \
  --pptx <path/to/deck.pptx> --audience-role advisor --out <qa/deck-eval.json>

# 3. Evaluate a Deck Outline markdown
python3 skills/martin-pptx-skill/scripts/eval_deck_quality.py \
  --outline <path/to/outline.md> --audience-role advisor --out <qa/outline-eval.json>
```

## Regression & Before/After Policy

Whenever `martin-pptx-skill` rules, patterns, or scripts change:
1. Run `unittest discover` across `tests/` (must pass 100%).
2. Run `eval_deck_quality.py` on accepted and historical regression fixtures (without modifying issued `vN` artifacts); `test_regression_matrix` does this automatically where the fixtures exist. When a rule changes on purpose, update the affected `expect` entries in `regression-matrix.json` with a one-line reason.
3. For major revisions, run controlled Before-vs-After comparisons on representative `evals.json` cases under identical model/prompt settings and record real commands, timings, and `grading.json` results inside the Task Session.
