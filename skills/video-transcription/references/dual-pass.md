# Dual-Pass Transcription Architecture

- **Pass 1 (Pre-Cut)**: Downmix raw takes to 16 kHz mono WAV -> invoke `whisper-cli` -> save `<stem>.json` + `.txt` strictly for `video-edit-color` rough-cut planning and NG identification.
- **Pass 2 (Post-Master)**: Consume dry `voice_clean.wav` (no BGM, no intro/outro music) -> optional `--trim-start-ms` -> 16 kHz mono WAV -> invoke `whisper-cli` -> shift cues by `trim_start_ms + offset_ms` -> 4-stage normalization:
  1. Strip fillers and universal Whisper hallucination phrases + out-of-speech-window phantom cues;
  2. Apply exact glossary/contract replacements and insert single ASCII spaces at CJK/Latin boundaries;
  3. Normalize SRT vs Reading punctuation (strip trailing `，。、；：` on SRT lines; preserve `？！` and punctuated paragraphs in `reading_transcript.md`);
  4. Split long cues to `<= 16` target / `<= 18` hard graphemes cleanly on punctuation/word boundaries and merge micro-cues `< 1.5s` when combined length fits `<= 18`.
