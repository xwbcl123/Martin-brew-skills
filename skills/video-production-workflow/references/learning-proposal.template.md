# Learning Proposal ({episode_key})

- **Generated**: {generated_at}
- **Run Kind**: `{run_kind}`
- **Applied Changes**: `[]` (proposal-only; zero Skill files modified)

## Summary

- Signals observed: {signal_count}
- Proposals generated: {proposal_count}
- Observations only: {observation_count}

{proposals_section}

## Observations

{observations_section}

## Verification Gate After Any Accepted Proposal

```bash
python3 -m unittest discover -s skills/<target-skill>/tests -v
python3 skills/video-production-workflow/scripts/smoke_e2e.py
```
