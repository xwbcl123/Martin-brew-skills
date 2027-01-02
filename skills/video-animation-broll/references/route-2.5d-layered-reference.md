# Route 2: layered 2.5D (optional)

Use when one still picture needs depth. Not tested end to end in this skill yet.

1. Make 2–4 layers as transparent PNG or SVG (back, middle, subject, foreground). Draw them, or cut them from a picture you have the right to use.
2. In `seek(t)`, move each layer by its own small offset and scale; the nearest moves most. Keep total travel under about 4% of the width.
3. Paint enough behind each cut that no hole shows at the extremes. Check the first and last frame for edges.
4. Text is not a layer of the picture: keep it still, on a card, above all layers.

Do not: warp a person's face or limbs, require a special renderer, or render large tiled frames for a normal 1080p shot.
