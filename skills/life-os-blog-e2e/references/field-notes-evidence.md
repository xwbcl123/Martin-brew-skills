# Field-note evidence and draft-only photo coverage

## Author-confirmed recording transcripts

- Distinguish independent audio review from author attestation. When the author confirms that a field note's quotations come from their real on-site recording transcribed with an AI tool, treat the supplied quotations as author-attested primary material; do not keep excluding them solely because the worker did not listen independently.
- Preserve source quotations exactly, allowing only removal of Markdown emphasis, and compare the actual quotation text programmatically. Context outside an inline quotation may itself contain an earlier quoted phrase, so isolate the intended quotation rather than assuming the first opening quote begins it.
- Keep attestation, transport-verification limitations and independent-review boundaries in private research/QA material. Never claim independent listening or interpret writing guidance as publication authority.
- Apply the author's stated narrative hierarchy directly: if field reporting is primary and reflection is closing material, verify event details and quotations in the main sections and personal themes in the final section rather than merely changing the introduction.

## Photo-first draft evidence

- Reconcile the source note's actual image references, unique source hashes and actual draft image references. Count cover reuse separately from body coverage; preserve existing optimized photo bytes when no transformation is needed.
- Check the installed controller's stage path behavior before assuming a draft commit includes assets. When only visuals auto-commits referenced assets, retain ordinary research/draft records and make separate explicit-path draft-assets and audit commits without advancing stages.
- Retain legacy image-title parser warnings, and independently verify actual URL paths, raster decoding and hashes. Do not remove useful Markdown image titles to silence a parser that includes the title in the filename.
- Compare rendered article-body text after normalizing Markdown blockquote/emphasis syntax and whitespace, rather than searching raw Markdown substrings in HTML. Keep an initial failed probe when correcting the test.
- Preserve a source manifest whose embedded note hash differs from the current note; record both versions' actual hashes separately and verify image hashes independently. A stale embedded note hash does not by itself invalidate matching photos.

## Additive backup evidence

- Snapshot mutable run state and event logs before backup instead of backing up files the controller itself will mutate during the command, then read back every returned destination and compare actual bytes.
- Back up final delivery files and the first backup's receipt/readback report in a second additive pass. Keep later verification evidence local without attempting an infinite self-hashing receipt cycle.
- Report mounted-directory readback separately from remote cloud synchronization, preserving partial or conflict outcomes instead of clearing them.

This reference records workflow evidence; it changes no validator, approval gate, controller behavior or source-vault record.
