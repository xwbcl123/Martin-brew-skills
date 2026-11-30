# Three-Separation Evidence Rule (Facts / Experience / Opinions)

Before drafting spoken lines or visual claims, classify every claim into exactly one `kind`:

1. **`fact`**: Objective, verifiable statement (benchmarks, API limits, release dates, specs, quotes).
   - **Rule**: Must carry `source` (`https://...` or `ref:<doc-id>`). Missing `source` triggers `fact_without_source` (`exit 1`).
2. **`experience`**: Direct first-hand observation by the speaker during production or testing.
   - **Rule**: Ground in actual measurements/artifacts rather than extrapolated universal truths.
3. **`opinion`**: Editorial viewpoint, advice, or thesis statement.
   - **Rule**: Beats citing only `opinion` claims should use first-person/hedged framing cleanly (`opinion_presented_as_fact` warning when flagged as unqualified assertion).
