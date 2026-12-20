# Visual–text composition contract

Read for explanatory visuals or changes to composition. Reuse approved content and template/Design.md/Style.md; narrow edits update only affected decisions. Corporate imagery defaults to formal, restrained and topic-specific, using the deck's palette.

## 1. Visual-First Mandate ("图文并茂") & ImageGen Toolchain

- **Iron Law**: Dry text-only body slides fail acceptance by default (only explicitly justified legal/formal exceptions may omit visuals). Visuals must carry genuine explanatory weight—not tiny `0.5–1.9%` decorative thumbnails. Keep at least `≥ 60%` of body content slides equipped with a substantive primary visual: a native chart, table or SmartArt; a structured diagram (`≥ 3` named timeline / flow / node / step / stage / hub / chain / radar parts, or `≥ 2` real connectors); or content pictures. Cards, header bars, takeaway bands, icons, glyphs, logos and badges never count. Size primary generated visuals meaningfully (one picture `≥ 6%` of the slide, or several summing to `≥ 8%`; typically `≥ 12%` when the picture anchors the page). Smaller pictures still count but `eval_deck_quality.py` reports them as **thumbnail-light**, and the QC log must justify them.
- **Asset naming (needed by the evaluator)**: name generated assets explicitly — `luna_*`, `gen_*`, `visual_<id>`, `cover_visual` — and evidence images `evidence_*` / `photo_*` / `screenshot_*`. Generated assets are checked for transparent cut-outs; a bare `visual` or `Picture N` has unknown provenance and is not judged.
- **Toolchain Routing by Content Scenario**: Invoke **`Codex` (`codex exec -m gpt-6-luna`)** or **`Anti-Gravity` (`image-generator` / Nano Banana)** according to the slide's communication form, then pair with concise native editable text:

| Visual Form (`visual_form`) | Best Used For | Recommended Route & Composition |
|---|---|---|
| `icon` / icon cluster | Header bars, bullet anchors, capability cards | Vector SVG line icons (recolored at insert) or consistent ImageGen icon vignette set |
| `illustration` | Cover art, conceptual metaphors, lifecycle actors | Textless `Codex` (`gpt-6-luna`) or `Anti-Gravity` (`image-generator`) transparent cutout + native headings/labels |
| `infographic` | Multi-stage mechanisms, before/after contrasts, summary visuals | `integrated_native` (textless visual + anchored native labels) or `embedded_text` (exact approved strings + QA) |
| `diagram` / `architecture_diagram` | Hub-and-spoke, regulatory-to-system flow, 3-tier architecture | Native shapes/connectors or textless ImageGen backbone + native `component_label_map` |
| `chart` | Quantitative comparisons, budgets, timelines, breakdowns | Native data-driven PPTX chart (`XL_CHART_TYPE`) by default; raster chart only with declared noneditable scope |
| `text_list_visual` | Structured multi-item lists that would otherwise read as dry prose | Visual card/column/pill-badge scaffold with icon anchors or illustrated left/right split (no bare text walls) |
| `evidence` | Authentic report covers, screenshots, source figures | Original high-res evidence image (`embedded_text`, preserve classification marks; never fabricate evidence photos) |

## 2. Asset Hygiene & Technical Guardrails (Promoted from Production Runs)

- **Default Transparent Cutout**: Generated (Luna / AGY) illustrations placed on template panels or colored/gradient cards **must be transparent cutouts** (RGBA with background removed), never white rectangular stickers.
  - Use **boundary flood-fill** around threshold `~247` (call `.copy()` first on NumPy-backed PIL arrays because `Image.fromarray(..., "L")` returns a read-only buffer; follow up to clean large enclosed pure-white gaps without eating silver highlights or white document motifs).
  - Verify cutouts against a dark/tinted preview surface to catch white halos or eroded highlights.
- **Parallel ImageGen Integrity**:
  - When running parallel image generation jobs, **compare SHA-256 hashes** of all generated outputs immediately; rerun any byte-identical duplicate one by one.
  - Fully decode every PNG with `Image.open(p).load()` before assembly to catch truncated base64 writes.
- **Aspect & Framing Discipline**:
  - 21:9 wide strips often carry ~40% bottom whitespace; **deterministically crop empty margins first** before placement, and record derived crops in the contract.
  - Never request `"calm white space for labels"` inside a prompt if it causes ImageGen to draw fake empty white boxes; either place native pills directly over clean image regions (`integrated_native`) or crop edge slots and place labels cleanly beside the frame. Never let a native label pill straddle an image border.
- **Mail Attachment Pre-Flight**: When exporting lighter review copies for email, derive uniform-resolution JPEG (`q=90`) variants only for opaque full-bleed photos (never strip alpha from transparent cutouts).

## 3. Workflow and authority

For new/material visual work, use [Deck Outline](deck-outline.md), inherit the selected template and existing Design/Style, and save production decisions in `visual-contract.json` under [verification](verification.md). Use one authority for palette/font/logo/grid; every asset prompt and builder consumes the same resolved style. A separate prose Design.md is optional when this information already exists. A narrow correction reuses unaffected records.

Keep two independent classifications: expression form (`infographic/chart/diagram/illustration/photo/background/evidence/architecture_diagram/text_list_visual`) and assembly responsibility (`background, structure/frame, subjects/icons, text`). Layers are responsibilities, not four mandatory image files. An infographic can be native, generated, or a composite. Authentic screenshots/report covers retain their original evidence text; generated photos must not masquerade as real event evidence.

Generate/acquire assets for their target region and inspect them before the dependent builder. Existing accepted assets may be reused with placement QA. Asset review must bind actual file hashes and the current contract. Run `verify_visual_contract.py --stage assets` successfully before assembly; final stage also checks the exported package and recorded rendered reviews. Consult `verification.md` for exact arguments and limitations.

## 4. Design image and words together

The outline specifies content and visual composition. Choose the communication form, then the text mode. Textless describes an asset, not a completed infographic: the finished diagram consists of image, labels and relationships together.

| Text mode | Composition | Acceptance |
|---|---|---|
| `integrated_native` | Textless artwork with native editable labels inside reserved image regions or immediately beside/below corresponding components. Share reading direction, grouping, alignment and connectors where useful. | Every semantic component has an unambiguous nearby label at final slide size. A detached list that forces readers to infer correspondence fails. |
| `embedded_text` | A self-contained infographic (or authentic evidence image) with explanatory words, including when the visual stands apart from narrative copy. Supply exact approved strings in the image prompt. | Check every rendered label, name, number and unit against source; omissions, duplicates, spelling, legibility, arrows, grouping and label-to-object meaning. Repair/regenerate and recheck. Disclose baked text as noneditable. |

Real quantitative charts default to native data-driven geometry; raster charts require source-to-mark/axis/unit checks and a declared noneditable scope. A data update must change the geometry, not merely its overlaid number.

Choose by communication and editability needs, not a blanket ban on generated text. Explicitly required editable text/data stays native: use `integrated_native` or a self-contained hybrid with native labels anchored in the diagram. A model's expected text accuracy does not replace inspecting its actual output. Editable numbers over a raster chart do not make chart geometry editable.

Image-and-text columns remain appropriate for atmospheric photos, evidence, or an already self-contained labeled graphic. Do not place a textless explanatory diagram beside a detached text list and call it an integrated infographic. Narrative copy may be separate; labels needed to understand the visual belong with it.

## 5. Record before asset production

- Bind the content/outline revision and template/style. Use the same resolved palette and treatment in image prompts and assembly.
- Record `visual_form`, `text_mode`, image region, reading direction, title/footer protected zones and exact source strings.
- For `integrated_native`, define `component_label_map`: component ID/anchor or region, exact label, native label box, relative placement and connector endpoint if needed. Reserve quiet overlay regions; changed composition invalidates affected anchors.
- For `embedded_text`, map each exact embedded string to its intended object and state the baked/native boundary.
- Size the target region first. Check actual subject size, not just image bounds: internal whitespace can make subjects tiny. Preserve aspect ratio; do not stretch.

## 6. Accept the composition

Finish content and visual planning, acquire/generate the real asset, then inspect it with the planned label placement at final page size before writing the dependent deck builder. Reuse suitable accepted assets and record hashes plus acceptance of revised placement. Proof overlays can precede assembly. Reuse current approval for the stated correction.

For `integrated_native`, check proximity, alignment, contrast, shared reading order and unambiguous correspondence. Native words may sit safely inside the image or immediately adjacent to their objects without obscuring meaning. For `embedded_text`, verify words **and** meaning: correct text attached to the wrong object fails.

Render the actual exported PPTX and repeat composition checks. Edit and rerender a representative native label when editability is promised. Asset QA and final-slide QA are separate; hashes and overflow checks alone cannot prove semantic integration. Record concise evidence in the existing manifest; repair only affected components.
