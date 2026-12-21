# Native Raw Cut v1

Use with Python 3.11+, NumPy, FFmpeg and FFprobe. Keep all media and review records local under the host's storage policy. Host intake, rights, independent review, package seal and publication rules still apply. The adapter only prepares review candidates.

## Stage 01

Listen to original audio in overlapping sections, record exact coverage and stream choices, then re-listen to edited contexts. Keep laughter, replies, meaningful hesitation and breathing room. Prefer the completed, approved edit when supplied. A waveform, ASR result or earlier listener's report cannot establish that you listened. Without audio input, record unavailable and route listening to an audio-capable reviewer. The legacy ASR, human-restore and external finished-file routes remain available. Never upload media for calibration without specific authority.

Produce a versioned trio in a fresh directory.

1. An editable, reopened `*_rawcut_v1.wfp` with linked source audio and video. Preserve the previous revision. Recheck after any manual changes.
2. UTF-8 `*_rawcut_v1.csv` with ordered **kept** rows `clip_id,src_in,src_out,cut_reason,keep_tag`. Use half-open 48 kHz source sample integers. The adapter also understands the original Chinese 30 fps deletion list with columns `原片删除起点 30fps`, `起始帧`, `终止帧（不含）`. Leading prep and trailing trim are not internal joins.
3. `*_试听与验收.md` recording source identities, listener and limitations, coverage, before/after, choices, uncertainties and actual playback evidence. Carry every remaining risk into the intake JSON under qa_flags. Include a tail impact or dense run with its timestamp when observed.

The verified WFP owns geometry. Resolve source identity and re-freeze changed hashes. A disagreeing CSV stops the run. Only after comparing revisions, use `"conflict_policy":"wfp_after_review"` to ignore stale geometry and require conflict review. A CSV cannot overwrite an edit. Unsupported speed changes, multiple video lanes, source conflicts or unequal clocks require a separately verified route. Effects are not reconstructed.

## Local adapter

Create an intake JSON with paths relative to that file or absolute, and actual SHA-256 values for the same five inputs. Example structure follows. Replace the sample identities, layout, gains and evidence from the episode.

```json
{
  "raw":"source.mp4","project":"edit.wfp","csv":"cuts.csv","review":"review.md","meta":"_meta.md",
  "sha256":{"raw":"…","project":"…","csv":"…","review":"…","meta":"…"},
  "listening":"native",
  "obs":{"streams":[1,2],"roles":["host","left","right"],"layout":"common_plus_pair","evidence":"Record role declarations and measured channel checks here"},
  "gains":[0.4,0.4,0.4],"fade_samples":960,
  "qa_flags":[{"id":"tail_contact","detail":"Review contact noise after goodbye"}]
}
```

The example shows the supported two-stream OBS layout with three roles. Bind **absolute** container indices of aligned zero-origin 24-bit stereo ALAC/PCM at 48 kHz. The first stream can be a verified common signal plus the second stereo pair, or use `dual_mono_plus_pair` for a true duplicated host. Clean residuals must agree sample-for-sample. Saturated left samples use a clean right witness when possible. Dual clipping remains unrecovered and flagged if retained. Neither inference nor subtraction proves microphone isolation. Use explicit linear gains and listen for bleed or imbalance. Other confirmed stems can use the existing shared EDL renderer directly.

From the directory containing the sibling skills, run the preflight with a fresh output directory. It streams the complete original and checks linked A/V, sample geometry, CSV and risks. It writes JSON only. Omit `--audit-only` for the individual rendering command that emits stems and mix.json.

```sh
python3 -B podcast-final-edit/scripts/final_edit.py rawcut --request intake.json --output-dir audit --audit-only
```

For a boundary repair, preserve the original audit. In a copy of shared.json change only the endpoints of existing, overlapping deletion intervals. Add `"revision":{"base_sha256":"…","edl":"repaired.json","sha256":"…","reason":"…"}` to a fresh intake. Use the original WFP-derived shared.json digest for base_sha256, even after several repairs. Bind the exact repaired file as sha256. Re-audit before rendering. Resolve CSV conflicts first. A different cut inventory or changed source requires a new approved project.

Read `input_csv_matches_wfp` separately from `lineage.derived_edl_matches_wfp` in qa_flags.json. Changes list zero-based deletion indices, before/after half-open source intervals, signed body lengths gained and cumulative shifts in 48 kHz samples. Check video conform separately. A leading trim is a deletion, not a join. The master binds the flags and the emitted EDL by digest.

For the actual workflow use a separate v2 request. Paths in v2 resolve from the shell working directory. Use a fresh, existing package root for each render revision.

```json
{"contract_version":"2.0","source_kind":"raw_recording","entry_stage":"final_edit","target_stage":"delivery","package_root":"run01","inputs":{"rawcut":"intake.json","series_profile":"series/series-profile.json"}}
```

```sh
python3 -B podcast-production-workflow/scripts/v2/workflow.py --request v2.json --mode plan
python3 -B podcast-production-workflow/scripts/v2/workflow.py --request v2.json --mode build
```

Read outputs.audio, master_report, qa_flags and mix from the result. Check retained PCM, exact samples per role, all seam mappings and series offsets. Compare a few dense runs, laughter, overlaps, mid/late sentinels, high-risk joins and the complete goodbye against the source. Aim for 3–6 joins/min as listening guidance. More than 8 overall or within a body minute triggers a warning, never an automatic deletion. Counts distinguish clips from actual discontinuities. The fixed 15–40 ms even-sample raised-cosine crossfade uses reflected kept handles, with no deleted audio or clock shrink. Reflection can color voiced edges. Adjust only on evidence and re-audition. The legacy overlap mode still shortens the output.

## Optional cold open and final review

Mark at most one coherent, engaging 15–25 second excerpt in the review alongside the trio. Store a separate JSON sidecar using 48 kHz **body** samples, start_sample, end_sample, body_sha256 of mixed-body.wav, reviewer, evidence, quality, approved. Default to approved=false. Omit it if repetitive, weak, out of context, unreviewed or rejected. After listening and authorized selection, only quality=pass and approved=true can enter via v2 inputs.cold_open or mastering --cold-open. Reuse an existing mix for another master revision. The order is excerpt → intro → unaltered body → outro. Verify transitions, repetition and mapped offsets on the decoded MP3. Rebuild release transcript and chapters from the final audio.

Stop at delivery. Use outputs.listening_template or generate a blank receipt as below. The queue gives half-open 48 kHz delivery windows around every discontinuity, dense minutes and the goodbye through the outro. Compare word onsets and endings with the original at source_edges, prioritizing repairs, short contexts and dense runs. These are risks, never automatic defect findings. An existing master without a repair log still gets every join.

Listen to the full delivery, including any intro or optional excerpt. In a separate copy keep the queue and digests unchanged. Fill coverage with ordered objects containing integer start_sample and end_sample, listened=true and specific evidence from each actual window. Start at zero, overlap if helpful, advance without gaps through queue.samples. A new audio or EDL revision needs fresh evidence. Without listening capability leave the template open and seek review. Verify the completed copy before transcription. Legacy receipts without coverage cannot authorize a new run. Each decision needs the original ID, status resolved or accepted_after_listening, listened=true and specific timestamped evidence. Set reviewer truthfully. An unresolved defect requires repair in a new revision or an explicit acceptable listening judgment. A fade or technical QC pass cannot clear a flag by itself.

```sh
python3 -B podcast-production-workflow/scripts/rawcut_qc.py --master-report "$REPORT" --audio "$MP3" --template open.json
python3 -B podcast-production-workflow/scripts/rawcut_qc.py --master-report "$REPORT" --audio "$MP3" --receipt reviewed.json
```

Keep these files local, outside public copy. Pass audio, master_report and qa_receipt as v2 inputs when resuming a raw recording from transcription through publication. Direct enrich.py accepts --master-report and --qa-receipt. Preserve the master identity even if the delivery is copied. Verify chapter-tagged derivatives separately with the existing media proof. Never relabel a raw cut as an imported finished file to skip a gate. The receipt validates declared evidence only. Independent listening, experience, implementation, release permissions and the sole publisher remain separate.

For the legacy single-WAV v2 fallback, resume downstream with audio and legacy_master_report bound to the original passing single-input master. This route rejects mixed or flagged masters. A repeated rawcut build requires a new package root to preserve existing evidence.
