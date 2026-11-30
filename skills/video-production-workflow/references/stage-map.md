# Stage Map (Stages 00-11)

| Stage | Skill | Core Commands | Key Output | Gate / Contract |
|---|---|---|---|---|
| 00 | `video-production-workflow` | `startup.py setup/check` | `preflight_report.json` | FFmpeg filters & encoders, external config |
| 01-02 | `video-script-storyboard` | `storyboard.py lint/gate1/export-broll` | `storyboard.json`, `broll_plan.json` | Fact sources, >=2 transitions in 30s |
| 03 | `video-transcription` | `transcribe.py pass1` | `pass1/*.json` | `purpose=roughcut_reference_only` |
| 04 | `video-edit-color` | `roughcut.py plan/render/measure` | `timeline.json`, `rough_cut.mp4` | Frame-quantized, `drift_frames == 0` |
| 05 | `video-edit-color` | `grade.py analyze/apply/qc` | `graded.mp4`, `grade_report.json` | Y-plane lift, `|bg_drift| <= 2.0` |
| 06 | `video-animation-broll` | `broll.py validate/safezone/lock/composite` | `composited.mp4`, `master_timeline.json` | Alpha present, safe-zone, Gate 1 30s lock |
| 07 | `video-audio-mastering` | `bgm.py`, `master.py run/mux/verify` | `delivery.mp4`, `voice_clean.wav`, `credits.txt` | `-14 LUFS`, `TP <= -1.0 dBFS`, 5-field credits |
| 03b | `video-transcription` | `transcribe.py pass2/normalize/lint` | `subtitles_clean.srt`, `reading_transcript.md` | G10 superset, `<=18` CJK graphemes |
| 08 | `video-enrichment` | `enrich.py build/thumbnail-check/chapters` | `package/`, `assemble_input.json` | `<=5000B` desc, `STAMP==chapters`, sorted tags |
| 09 | `video-release-contract` | `assemble -> validate -> seal -> render_preview` | `seal.json`, `preview.html` | G01-G14 deterministic seal (`publish_authorized=false`) |
| 10 | `video-youtube-publish` | `publish.py` (`ytpub` wrapper) | readback receipt | Hash-bound operator approval, `private` default |
| 11 | `video-production-workflow` | `learn_flywheel.py propose`, `dag.py` | `learning_proposal.md`, `flywheel_report.json` | Proposal-only; Referee gates immutable |
