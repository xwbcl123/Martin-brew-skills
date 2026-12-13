#!/usr/bin/env python3
"""Deterministic Excalidraw builder and validator for critical-thinking-truth-razor (v4.2).

Standard library only. No network access, no third-party packages.

Usage:
    python3 excalidraw_builder.py template
    python3 excalidraw_builder.py build <spec.json> <out.excalidraw>
    python3 excalidraw_builder.py validate <file.excalidraw>

`build` turns a JSON spec into a two-zone Excalidraw scene (quadrants or mindmap on
the left, System Dynamics Causal Loop Diagram on the right) and enforces:
  - clean mindmap curves from parent right-center to child left-center (no box grazing);
  - circular node-order optimization to minimize CLD chord crossings;
  - crossing-aware curved routing for single and opposite-pair CLD arrows;
  - strict CLD semantic validation: closed directed loops, R/B polarity parity,
    and strict polarity enum ("+", "-", "");
  - System Dynamics visual conventions: polarity signs near arrowheads (78%),
    auto clockwise/counter-clockwise loop markers (↻/↺) placed inside each loop,
    and optional delay marks ("delay": true -> //);
  - native Excalidraw arrow coordinates (points[0] == [0, 0]).
"""
import itertools
import json
import math
import re
import sys
import unicodedata
import zlib

FONT_FAMILY = 2            # Helvetica; CJK falls back to the system font
LINE_HEIGHT = 1.35
BOUND_PAD = 10             # gap between a container edge and its bound text
BIND_GAP = 6
UPDATED = 1733350000000    # fixed so identical specs give identical files
ADVANCE = {"wide": 1.0, "digit": 0.556, "upper": 0.667, "lower": 0.53,
           "space": 0.30, "punct": 0.36}
WIDTH_SAFETY = 1.04

PALETTE = {
    "blue": ("#1971c2", "#e7f5ff", "#d0ebff"),
    "purple": ("#6741d9", "#f3f0ff", "#e5dbff"),
    "red": ("#e03131", "#fff5f5", "#ffc9c9"),
    "green": ("#2b8a3e", "#d3f9d8", "#d3f9d8"),
    "amber": ("#e67700", "#fff3bf", "#fff3bf"),
    "gray": ("#495057", "#f8f9fa", "#e9ecef"),
}
LOOP_KIND = {"R": "增强回路", "B": "平衡回路"}
VALID_POLARITIES = {"+", "-", ""}

GENERIC_FIELDS = [
    "id", "type", "x", "y", "width", "height", "angle", "strokeColor",
    "backgroundColor", "fillStyle", "strokeWidth", "strokeStyle", "roughness",
    "opacity", "groupIds", "frameId", "roundness", "seed", "version",
    "versionNonce", "isDeleted", "boundElements", "updated", "link", "locked",
]
TYPE_FIELDS = {
    "text": ["text", "fontSize", "fontFamily", "textAlign", "verticalAlign",
             "containerId", "originalText", "lineHeight"],
    "arrow": ["points", "lastCommittedPoint", "startBinding", "endBinding",
              "startArrowhead", "endArrowhead"],
    "rectangle": [], "ellipse": [], "diamond": [], "frame": ["name"],
    "line": ["points", "lastCommittedPoint", "startBinding", "endBinding",
             "startArrowhead", "endArrowhead"],
}
OPTIONAL_FIELDS = {"text": ["autoResize"]}


# ---------------------------------------------------------------- geometry --

def is_wide(ch):
    return ord(ch) >= 0x2E80 or unicodedata.east_asian_width(ch) in ("W", "F")


def char_class(ch):
    if is_wide(ch):
        return "wide"
    if ch == " ":
        return "space"
    if ch.isdigit():
        return "digit"
    if ch.isupper():
        return "upper"
    if ch in ".,:;!|'\"`()[]{}":
        return "punct"
    return "lower"


def text_width(s, font_size):
    """Estimate rendered width. CJK and emoji are 1em; Latin is narrower."""
    return sum(ADVANCE[char_class(ch)] for ch in s) * font_size


def text_size(s, font_size):
    lines = s.split("\n") if s else [""]
    return (math.ceil(max(text_width(line, font_size) for line in lines)),
            math.ceil(len(lines) * font_size * LINE_HEIGHT))


def arrow_path(el):
    return [(el["x"] + px, el["y"] + py) for px, py in el["points"]]


def sample_curve(pts, steps=12):
    """Sample a 2-point line or 3-point quadratic curve passing through pts[1]."""
    if len(pts) == 2:
        return pts
    if len(pts) == 3:
        p0, pm, p2 = pts
        # Quadratic Bezier control point so B(0.5) == pm
        ctrl = (2 * pm[0] - 0.5 * (p0[0] + p2[0]),
                2 * pm[1] - 0.5 * (p0[1] + p2[1]))
        out = []
        for i in range(steps + 1):
            t = i / steps
            u = 1.0 - t
            out.append((u * u * p0[0] + 2 * u * t * ctrl[0] + t * t * p2[0],
                        u * u * p0[1] + 2 * u * t * ctrl[1] + t * t * p2[1]))
        return out
    return pts


def point_on_curve(pts, t):
    """Return (point, unit_tangent) at parameter t in [0, 1]."""
    sampled = sample_curve(pts, steps=20)
    dists = [0.0]
    for i in range(1, len(sampled)):
        dists.append(dists[-1] + math.hypot(sampled[i][0] - sampled[i - 1][0],
                                            sampled[i][1] - sampled[i - 1][1]))
    total = dists[-1] or 1.0
    target = t * total
    for i in range(1, len(sampled)):
        if dists[i] >= target or i == len(sampled) - 1:
            seg_len = (dists[i] - dists[i - 1]) or 1.0
            frac = max(0.0, min(1.0, (target - dists[i - 1]) / seg_len))
            p0, p1 = sampled[i - 1], sampled[i]
            pt = (p0[0] + frac * (p1[0] - p0[0]), p0[1] + frac * (p1[1] - p0[1]))
            dx, dy = p1[0] - p0[0], p1[1] - p0[1]
            ln = math.hypot(dx, dy) or 1.0
            return pt, (dx / ln, dy / ln)
    return sampled[-1], (1.0, 0.0)


def rect_of(el):
    if el.get("type") in ("arrow", "line") and el.get("points"):
        pts = sample_curve(arrow_path(el))
        xs = [p[0] for p in pts]
        ys = [p[1] for p in pts]
        return (min(xs), min(ys), max(xs), max(ys))
    return (el["x"], el["y"], el["x"] + el["width"], el["y"] + el["height"])


def center(r):
    return ((r[0] + r[2]) / 2.0, (r[1] + r[3]) / 2.0)


def overlap(a, b, pad=0):
    w = min(a[2], b[2]) - max(a[0], b[0]) + 2 * pad
    h = min(a[3], b[3]) - max(a[1], b[1]) + 2 * pad
    return w > 0 and h > 0


def inside(inner, outer, tol=5):
    return (inner[0] >= outer[0] - tol and inner[1] >= outer[1] - tol
            and inner[2] <= outer[2] + tol and inner[3] <= outer[3] + tol)


def segment_hits_rect(p1, p2, r, pad=0):
    """Liang-Barsky clip test for a segment against a padded rectangle."""
    x1, y1 = p1
    x2, y2 = p2
    xmin, ymin, xmax, ymax = r[0] - pad, r[1] - pad, r[2] + pad, r[3] + pad
    dx, dy = x2 - x1, y2 - y1
    t0, t1 = 0.0, 1.0
    for p, q in ((-dx, x1 - xmin), (dx, xmax - x1), (-dy, y1 - ymin), (dy, ymax - y1)):
        if p == 0:
            if q < 0:
                return False
        else:
            t = q / p
            if p < 0:
                if t > t1:
                    return False
                t0 = max(t0, t)
            else:
                if t < t0:
                    return False
                t1 = min(t1, t)
    return t1 > t0


def polyline_hits(path, rects, pad=6):
    pts = sample_curve(path)
    return any(segment_hits_rect(pts[i], pts[i + 1], r, pad)
               for i in range(len(pts) - 1) for r in rects)


def seg_intersect(a, b, c, d):
    def orient(p, q, r):
        return (q[0] - p[0]) * (r[1] - p[1]) - (q[1] - p[1]) * (r[0] - p[0])

    if min(a[0], b[0]) > max(c[0], d[0]) or min(c[0], d[0]) > max(a[0], b[0]):
        return False
    if min(a[1], b[1]) > max(c[1], d[1]) or min(c[1], d[1]) > max(a[1], b[1]):
        return False
    o1, o2 = orient(a, b, c), orient(a, b, d)
    o3, o4 = orient(c, d, a), orient(c, d, b)
    return (o1 * o2 < 0) and (o3 * o4 < 0)


def paths_cross(path_a, path_b):
    pa, pb = sample_curve(path_a), sample_curve(path_b)
    for i in range(len(pa) - 1):
        for j in range(len(pb) - 1):
            if seg_intersect(pa[i], pa[i + 1], pb[j], pb[j + 1]):
                return True
    return False


def point_segment_distance(p, a, b):
    dx, dy = b[0] - a[0], b[1] - a[1]
    length2 = dx * dx + dy * dy
    if length2 == 0:
        return math.hypot(p[0] - a[0], p[1] - a[1])
    t = max(0.0, min(1.0, ((p[0] - a[0]) * dx + (p[1] - a[1]) * dy) / length2))
    return math.hypot(p[0] - (a[0] + t * dx), p[1] - (a[1] + t * dy))


def distance_to_paths(p, paths):
    best = 999.0
    for path in paths:
        pts = sample_curve(path)
        for i in range(len(pts) - 1):
            d = point_segment_distance(p, pts[i], pts[i + 1])
            if d < best:
                best = d
    return best


def edge_point(r, target):
    """Where the line from the centre of r towards target leaves r."""
    cx, cy = center(r)
    dx, dy = target[0] - cx, target[1] - cy
    if dx == 0 and dy == 0:
        return (cx, cy)
    hw, hh = (r[2] - r[0]) / 2.0, (r[3] - r[1]) / 2.0
    sx = hw / abs(dx) if dx else float("inf")
    sy = hh / abs(dy) if dy else float("inf")
    s = min(sx, sy)
    return (cx + dx * s, cy + dy * s)


def normal(p1, p2):
    dx, dy = p2[0] - p1[0], p2[1] - p1[1]
    length = math.hypot(dx, dy) or 1.0
    return (-dy / length, dx / length)


def point_in_polygon(pt, poly):
    if len(poly) < 3:
        return False
    x, y = pt
    hit = False
    n = len(poly)
    for i in range(n):
        x1, y1 = poly[i]
        x2, y2 = poly[(i + 1) % n]
        if ((y1 > y) != (y2 > y)) and (x < (x2 - x1) * (y - y1) / (y2 - y1 + 1e-12) + x1):
            hit = not hit
    return hit


def polygon_direction(poly):
    """Return '↻' (clockwise) or '↺' (counter-clockwise) in screen coords (+y down)."""
    if len(poly) < 3:
        return "↻"
    area2 = 0.0
    for i in range(len(poly)):
        x1, y1 = poly[i]
        x2, y2 = poly[(i + 1) % len(poly)]
        area2 += (x2 - x1) * (y2 + y1)
    return "↻" if area2 < 0 else "↺"


# ---------------------------------------------------------------- elements --

def _stable(name, salt):
    return zlib.crc32(("%s:%s" % (salt, name)).encode("utf-8")) & 0x7FFFFFFF


def palette_for(color):
    return PALETTE.get(color, PALETTE["gray"])


def base(eid, etype, x, y, w, h, stroke, bg, stroke_width=2, style="solid",
         roughness=1, roundness=None):
    return {
        "id": eid, "type": etype, "x": round(x, 2), "y": round(y, 2),
        "width": round(w, 2), "height": round(h, 2), "angle": 0,
        "strokeColor": stroke, "backgroundColor": bg, "fillStyle": "solid",
        "strokeWidth": stroke_width, "strokeStyle": style, "roughness": roughness,
        "opacity": 100, "groupIds": [], "frameId": None, "roundness": roundness,
        "seed": _stable(eid, "seed"), "version": 1,
        "versionNonce": _stable(eid, "nonce"), "isDeleted": False,
        "boundElements": [], "updated": UPDATED, "link": None, "locked": False,
    }


def make_box(eid, text, x, y, w, h, color, font_size, fill="bg"):
    stroke, bg, strong = palette_for(color)
    box = base(eid, "rectangle", x, y, w, h, stroke,
               {"bg": bg, "strong": strong, "none": "transparent"}[fill],
               roundness={"type": 3})
    tw, th = text_size(text, font_size)
    tw, th = min(tw, w - 2 * BOUND_PAD), min(th, h - 2 * BOUND_PAD)
    tid = "txt_" + eid[4:] if eid.startswith("box_") else "txt_" + eid
    label = base(tid, "text", x + (w - tw) / 2.0, y + (h - th) / 2.0, tw, th,
                 "#1e1e1e", "transparent", stroke_width=1, roughness=0)
    label.update({
        "text": text, "fontSize": font_size, "fontFamily": FONT_FAMILY,
        "textAlign": "center", "verticalAlign": "middle", "containerId": eid,
        "originalText": text, "autoResize": True, "lineHeight": LINE_HEIGHT,
    })
    box["boundElements"] = [{"id": tid, "type": "text"}]
    return [box, label]


def make_free_text(eid, text, x, y, font_size, color):
    tw, th = text_size(text, font_size)
    el = base(eid, "text", x, y, tw, th, color, "transparent",
              stroke_width=1, roughness=0)
    el.update({
        "text": text, "fontSize": font_size, "fontFamily": FONT_FAMILY,
        "textAlign": "left", "verticalAlign": "top", "containerId": None,
        "originalText": text, "autoResize": True, "lineHeight": LINE_HEIGHT,
    })
    return el


def make_arrow(eid, path, color, style, start_box, end_box):
    """Create a native Excalidraw arrow with x,y at path[0] and points[0]==[0,0]."""
    x0, y0 = path[0]
    xs = [p[0] for p in path]
    ys = [p[1] for p in path]
    el = base(eid, "arrow", x0, y0, max(xs) - min(xs), max(ys) - min(ys), color,
              "transparent", style=style, roundness={"type": 2})
    el.update({
        "points": [[round(px - x0, 2), round(py - y0, 2)] for px, py in path],
        "lastCommittedPoint": None,
        "startBinding": {"elementId": start_box["id"], "focus": 0, "gap": BIND_GAP},
        "endBinding": {"elementId": end_box["id"], "focus": 0, "gap": BIND_GAP},
        "startArrowhead": None, "endArrowhead": "arrow",
    })
    for box in (start_box, end_box):
        box["boundElements"].append({"id": eid, "type": "arrow"})
    return el


def make_delay_marks(scene, path, color):
    """Draw System Dynamics double-hash delay mark (//) perpendicular to curve midpoint."""
    pt, (tx, ty) = point_on_curve(path, 0.50)
    nx, ny = -ty, tx
    half_len = 9.0
    gap = 4.5
    els = []
    for shift in (-gap, gap):
        cx = pt[0] + tx * shift
        cy = pt[1] + ty * shift
        p1 = (cx - nx * half_len, cy - ny * half_len)
        p2 = (cx + nx * half_len, cy + ny * half_len)
        el = base(scene.uid("dly"), "line", p1[0], p1[1],
                  abs(p2[0] - p1[0]), abs(p2[1] - p1[1]), color,
                  "transparent", stroke_width=2, roughness=0)
        el.update({
            "points": [[0.0, 0.0], [round(p2[0] - p1[0], 2), round(p2[1] - p1[1], 2)]],
            "lastCommittedPoint": None,
            "startBinding": None, "endBinding": None,
            "startArrowhead": None, "endArrowhead": None,
        })
        els.append(el)
    return els


# ------------------------------------------------------------------ layout --

class Scene:
    def __init__(self):
        self.elements = []
        self.count = 0

    def uid(self, prefix):
        self.count += 1
        return "%s_%04d" % (prefix, self.count)

    def add(self, items):
        for item in (items if isinstance(items, list) else [items]):
            self.elements.append(item)
        return items[0] if isinstance(items, list) else items

    def bottom(self):
        return max(rect_of(e)[3] for e in self.elements)


def wrap(text, font_size, max_width):
    lines, cur = [], ""
    for ch in text:
        if ch == "\n":
            lines.append(cur)
            cur = ""
        elif text_width(cur + ch, font_size) > max_width and cur:
            lines.append(cur)
            cur = ch
        else:
            cur += ch
    if cur:
        lines.append(cur)
    return "\n".join(lines)


def build_argument(scene, arg, ox, oy, compact=False):
    """Lay out support towards C. Shared subtrees recur with the same IDs."""
    fs, gap, wrap_at = (14, 48, 196) if compact else (16, 100, 300)
    nodes = arg["nodes"]
    incoming = {k: [] for k in nodes}
    if "C" not in nodes:
        raise SystemExit("argument needs C")
    for k, node in nodes.items():
        if not re.fullmatch(r"R[1-9]\d*|IC[1-9]\d*|C", k) or not all(
                node.get(f, "").strip() for f in ("text", "source")):
            raise SystemExit("invalid argument node or missing source: " + k)
    seen = set()
    for e in arg["edges"]:
        key, src, dst = e["id"], e["from"], e["to"]
        if (not re.fullmatch(r"E[1-9]\d*", key) or key in seen
                or dst not in nodes or dst.startswith("R")
                or not isinstance(src, list) or not src or len(set(src)) != len(src)
                or any(s not in nodes or s == "C" for s in src)):
            raise SystemExit("invalid support: " + key)
        incoming[dst].append(e)
        seen.add(key)

    # Measure columns and stack siblings in non-overlapping vertical lanes.
    used, widths = set(), {}
    def layout(text, color, col, children):
        text = wrap(text, fs, wrap_at)
        w, h = text_size(text, fs)
        w, h = w + 2 * fs + 4, h + 26
        widths[col] = max(widths.get(col, 0), w)
        span = sum(child["height"] + 26 for child in children) - 26
        return dict(text=text, color=color, w=w, h=h, height=max(h, span),
                    col=col, children=children, span=span)

    def branch(k, ancestors=(), col=0, direct=""):
        if k in ancestors or (not incoming[k] and not k.startswith("R")):
            raise SystemExit("cycle or unsupported conclusion: " + k)
        used.add(k)
        children = []
        for e in incoming[k]:
            label = (e["id"] + " " + e.get("refs", "")).strip()
            src = e["from"]
            if len(src) == 1:
                children.append(branch(src[0], ancestors + (k,), col + 1,
                                       label + " · 单独支持"))
            else:
                parts = [branch(s, ancestors + (k,), col + 2) for s in src]
                children.append(layout("＋ 联结\n" + label, "amber", col + 1, parts))
        node = nodes[k]
        text = k + " · " + node["source"] + "\n" + node["text"]
        if direct:
            text += "\n" + direct
        color = "green" if k == "C" else "purple" if k.startswith("IC") else "blue"
        return layout(text, color, col, children)

    tree = branch("C")
    if used != set(nodes):
        raise SystemExit("disconnected argument nodes: " + str(sorted(set(nodes) - used)))
    x = ox
    centers = {}
    for col in reversed(range(len(widths))):
        centers[col] = x + widths[col] / 2
        x += widths[col] + gap

    def draw(item, cy):
        w, h = item["w"], item["h"]
        box = scene.add(make_box(scene.uid("arg"), item["text"],
                                 centers[item["col"]] - w / 2, cy - h / 2,
                                 w, h, item["color"], fs, "strong"))
        children = item["children"]
        top = cy - item["span"] / 2
        for i, child in enumerate(children):
            sy = top + child["height"] / 2
            start = draw(child, sy)
            top += child["height"] + 26
            dy = h * ((i + 1) / (len(children) + 1) - 0.5)
            path = [(rect_of(start)[2] + BIND_GAP, sy), (box["x"] - BIND_GAP, cy + dy)]
            arrow = make_arrow(scene.uid("support"), path, PALETTE["gray"][0],
                               "solid", start, box)
            arrow["roughness"] = 0
            scene.add(arrow)
        return box

    draw(tree, oy + tree["height"] / 2)
    return x - gap, oy + tree["height"]



def build_mindmap(scene, mm, ox, oy):
    root_fs, branch_fs, leaf_fs = 17, 16, 14
    branches = mm.get("branches") or []
    if not branches:
        raise SystemExit("mindmap.branches must not be empty")
    for b in branches:
        if not b.get("leaves"):
            raise SystemExit("mindmap branch %r has no leaves" % b.get("text"))
    root = mm["root"]
    rw, rh = text_size(root["text"], root_fs)
    rw, rh = rw + 2 * BOUND_PAD, rh + 2 * BOUND_PAD
    bw = max(text_size(b["text"], branch_fs)[0] for b in branches) + 2 * BOUND_PAD
    bh = max(text_size(b["text"], branch_fs)[1] for b in branches) + 2 * BOUND_PAD
    lw = max(text_size(l["text"], leaf_fs)[0]
             for b in branches for l in b["leaves"]) + 2 * BOUND_PAD
    branch_x = ox + rw + 80
    leaf_x = branch_x + bw + 110

    y = oy
    placed = []
    for branch in branches:
        leaves = []
        for leaf in branch["leaves"]:
            _, th = text_size(leaf["text"], leaf_fs)
            lh = th + 2 * BOUND_PAD
            leaves.append((leaf, y, lh))
            y += lh + 22
        y += 32
        top = leaves[0][1]
        bottom = leaves[-1][1] + leaves[-1][2]
        placed.append((branch, (top + bottom) / 2.0 - bh / 2.0, leaves))

    first = placed[0][1] + bh / 2.0
    last = placed[-1][1] + bh / 2.0
    root_box = scene.add(make_box(scene.uid("box"), root["text"], ox,
                                  (first + last) / 2.0 - rh / 2.0, rw, rh,
                                  root.get("color", "gray"), root_fs, "strong"))
    root_rect = rect_of(root_box)
    r_cy = center(root_rect)[1]
    for branch, by, leaves in placed:
        b_color = branch.get("color", "blue")
        b_box = scene.add(make_box(scene.uid("box"), branch["text"], branch_x, by,
                                   bw, bh, b_color, branch_fs, "strong"))
        b_rect = rect_of(b_box)
        b_cy = center(b_rect)[1]
        # Clean right-center -> left-center curve (never grazes sibling boxes)
        p1 = (root_rect[2], r_cy)
        p2 = (b_rect[0], b_cy)
        mid = (p1[0] + 0.52 * (p2[0] - p1[0]), (p1[1] + p2[1]) / 2.0)
        scene.add(make_arrow(scene.uid("arr"), [p1, mid, p2],
                             palette_for(b_color)[0], "solid", root_box, b_box))
        for leaf, ly, lh in leaves:
            l_color = leaf.get("color", b_color)
            l_box = scene.add(make_box(scene.uid("box"), leaf["text"], leaf_x, ly,
                                       lw, lh, l_color, leaf_fs))
            l_rect = rect_of(l_box)
            l_cy = center(l_rect)[1]
            lp1 = (b_rect[2], b_cy)
            lp2 = (l_rect[0], l_cy)
            lmid = (lp1[0] + 0.45 * (lp2[0] - lp1[0]), lp2[1] * 0.72 + lp1[1] * 0.28)
            scene.add(make_arrow(scene.uid("arr"), [lp1, lmid, lp2],
                                 palette_for(l_color)[0], "solid", b_box, l_box))
    return (ox, oy, leaf_x + lw, scene.bottom())


# ----------------------------------------------------------- CLD semantics --

def validate_cld_spec(cld):
    """Validate CLD semantics (polarity enum, edge references, loop closure & parity)."""
    errors = []
    nodes = cld.get("nodes") or []
    if not nodes:
        return ["cld.nodes must not be empty"]
    node_ids = {n["id"] for n in nodes}
    edges = cld.get("edges") or []
    edge_map = {}
    for e in edges:
        u, v = e.get("from"), e.get("to")
        if u not in node_ids or v not in node_ids:
            errors.append("cld edge references unknown node: %s -> %s" % (u, v))
            continue
        pol = e.get("polarity", "")
        if pol not in VALID_POLARITIES:
            errors.append("cld edge %s -> %s has invalid polarity %r (use '+', '-' or '')"
                          % (u, v, pol))
        edge_map[(u, v)] = pol

    for lp in cld.get("loops") or []:
        lid = lp.get("id", "?")
        kind = lp.get("kind")
        lnodes = lp.get("nodes") or []
        if kind not in ("R", "B"):
            errors.append("cld loop %s has invalid kind %r (use 'R' or 'B')" % (lid, kind))
        if len(lnodes) < 2:
            errors.append("cld loop %s must list at least 2 nodes" % lid)
            continue
        missing = []
        neg_count = 0
        for i in range(len(lnodes)):
            u, v = lnodes[i], lnodes[(i + 1) % len(lnodes)]
            if (u, v) not in edge_map:
                missing.append("%s->%s" % (u, v))
            elif edge_map[(u, v)] == "-":
                neg_count += 1
        if missing:
            errors.append("cld loop %s is not a closed directed cycle (missing edges: %s)"
                          % (lid, ", ".join(missing)))
        elif kind in ("R", "B"):
            expected = "B" if (neg_count % 2 == 1) else "R"
            if expected != kind:
                errors.append("cld loop %s declared '%s' but has %d '-' edge(s) -> must be '%s'"
                              % (lid, kind, neg_count, expected))
    return errors


def optimize_ring_order(nodes, edges):
    """Order CLD nodes around the ring to minimize chord crossings and edge spans."""
    n = len(nodes)
    if n <= 3:
        return list(nodes)
    ids = [nd["id"] for nd in nodes]
    by_id = {nd["id"]: nd for nd in nodes}
    # Undirected unique edges for crossing count
    u_edges = sorted({tuple(sorted((e["from"], e["to"]))) for e in edges if e["from"] != e["to"]})

    def score(order):
        pos = {nid: i for i, nid in enumerate(order)}
        spans = []
        total_span = 0
        for u, v in u_edges:
            a, b = pos[u], pos[v]
            if a > b:
                a, b = b, a
            spans.append((a, b))
            d = b - a
            total_span += min(d, n - d)
        crossings = 0
        for i in range(len(spans)):
            a, b = spans[i]
            for j in range(i + 1, len(spans)):
                c, d = spans[j]
                if a == c or a == d or b == c or b == d:
                    continue
                if (a < c < b < d) or (c < a < d < b):
                    crossings += 1
        return (crossings, total_span)

    if n <= 8:
        fixed = ids[0]
        rest = ids[1:]
        best_order = ids
        best_score = score(ids)
        for perm in itertools.permutations(rest):
            if perm[0] > perm[-1]:
                continue  # skip mirror duplicates
            cand = [fixed] + list(perm)
            sc = score(cand)
            if sc < best_score:
                best_score = sc
                best_order = cand
        return [by_id[nid] for nid in best_order]

    # Deterministic 2-opt for n > 8
    cur = list(ids)
    cur_sc = score(cur)
    improved = True
    while improved:
        improved = False
        for i in range(1, n - 1):
            for j in range(i + 1, n):
                cand = cur[:]
                cand[i], cand[j] = cand[j], cand[i]
                sc = score(cand)
                if sc < cur_sc:
                    cur, cur_sc = cand, sc
                    improved = True
    return [by_id[nid] for nid in cur]


def route_edge(a_rect, b_rect, obstacles, existing_paths):
    """Choose a clean straight or gently curved 3-point path minimizing hits & crossings."""
    a_c, b_c = center(a_rect), center(b_rect)
    p1 = edge_point(a_rect, b_c)
    p2 = edge_point(b_rect, a_c)
    nx, ny = normal(p1, p2)
    mid = ((p1[0] + p2[0]) / 2.0, (p1[1] + p2[1]) / 2.0)

    candidates = [[p1, p2]]
    for k in (36, 70, 115, 165, 225, 290):
        for side in (1, -1):
            apex = (mid[0] + nx * k * side, mid[1] + ny * k * side)
            candidates.append([edge_point(a_rect, apex), apex, edge_point(b_rect, apex)])

    best, best_cost = None, None
    for idx, path in enumerate(candidates):
        hits = sum(1 for r in obstacles if polyline_hits(path, [r], pad=10))
        crosses = sum(1 for ep in existing_paths if paths_cross(path, ep))
        # Prefer zero hits, then zero crossings, then gentler bend
        cost = hits * 10000 + crosses * 500 + idx
        if best_cost is None or cost < best_cost:
            best, best_cost = path, cost
        if hits == 0 and crosses == 0:
            return path
    return best


def route_pair(a_rect, b_rect, obstacles, existing_paths):
    """Two opposite arrows bent cleanly to opposite sides of the chord."""
    a_c, b_c = center(a_rect), center(b_rect)
    nx, ny = normal(a_c, b_c)
    mid = ((a_c[0] + b_c[0]) / 2.0, (a_c[1] + b_c[1]) / 2.0)
    best, best_cost = None, None
    for idx, k in enumerate((55, 85, 120, 165, 220)):
        for side in (1, -1):
            apex_f = (mid[0] + nx * k * side, mid[1] + ny * k * side)
            apex_b = (mid[0] - nx * k * side, mid[1] - ny * k * side)
            fwd = [edge_point(a_rect, apex_f), apex_f, edge_point(b_rect, apex_f)]
            bwd = [edge_point(b_rect, apex_b), apex_b, edge_point(a_rect, apex_b)]
            hits = sum(1 for r in obstacles
                       if polyline_hits(fwd, [r], pad=10) or polyline_hits(bwd, [r], pad=10))
            crosses = sum(1 for ep in existing_paths
                          if paths_cross(fwd, ep) or paths_cross(bwd, ep))
            cost = hits * 10000 + crosses * 500 + idx
            if best_cost is None or cost < best_cost:
                best, best_cost = (fwd, bwd), cost
            if hits == 0 and crosses == 0:
                return fwd, bwd
    return best


def place_loop_label(centroid, poly, size, node_rects, paths, bounds):
    """Place loop label strictly inside its loop polygon whenever possible."""
    w, h = size
    best_in, score_in = None, None
    best_out, score_out = None, None
    step = 10
    y = bounds[1]
    while y + h <= bounds[3]:
        x = bounds[0]
        while x + w <= bounds[2]:
            cand = (x, y, x + w, y + h)
            if (not any(overlap(cand, r, 5) for r in node_rects)
                    and not any(polyline_hits(p, [cand], pad=4) for p in paths)):
                c = center(cand)
                dist = math.hypot(c[0] - centroid[0], c[1] - centroid[1])
                clearance = min(distance_to_paths(c, paths), 55.0)
                sc = clearance * 0.8 - dist * 1.2
                if len(poly) >= 3 and point_in_polygon(c, poly):
                    if score_in is None or sc > score_in:
                        best_in, score_in = cand, sc
                else:
                    if score_out is None or sc > score_out:
                        best_out, score_out = cand, sc
            x += step
        y += step
    if best_in is not None:
        return best_in
    if best_out is not None:
        return best_out
    return (centroid[0] - w / 2.0, centroid[1] - h / 2.0,
            centroid[0] + w / 2.0, centroid[1] + h / 2.0)


def place_sign(sign, path, font_size, rects, paths):
    """Place polarity sign near the arrowhead (78% along curve) per CLD convention."""
    tw, th = text_size(sign, font_size)
    for t in (0.78, 0.72, 0.84, 0.65, 0.55):
        pt, (tx, ty) = point_on_curve(path, t)
        nx, ny = -ty, tx
        for off in (22, 30, 40, 52):
            for side in (1, -1):
                cx = pt[0] + nx * off * side
                cy = pt[1] + ny * off * side
                cand = (cx - tw / 2.0, cy - th / 2.0, cx + tw / 2.0, cy + th / 2.0)
                if any(overlap(cand, r, 4) for r in rects):
                    continue
                if any(polyline_hits(p, [cand], pad=3) for p in paths):
                    continue
                return cand
    pt, (tx, ty) = point_on_curve(path, 0.78)
    cx, cy = pt[0] - ty * 28, pt[1] + tx * 28
    return (cx - tw / 2.0, cy - th / 2.0, cx + tw / 2.0, cy + th / 2.0)



def make_frame(fid, name, x, y, w, h):
    el = base(fid, "frame", x, y, w, h, "#adb5bd", "transparent", stroke_width=2, roughness=0)
    el["name"] = name
    return el


def make_shape(eid, etype, text, x, y, w, h, color, font_size=14,
               align="center", style="solid", fill="bg", frame_id=None, stroke_width=2):
    stroke, bg, strong = palette_for(color)
    bg_val = {"bg": bg, "strong": strong, "none": "transparent"}[fill]
    rnd = {"type": 3} if etype == "rectangle" else ({"type": 2} if etype == "diamond" else None)
    box = base(eid, etype, x, y, w, h, stroke, bg_val,
               stroke_width=stroke_width, style=style, roughness=1, roundness=rnd)
    box["frameId"] = frame_id
    tw, th = text_size(text, font_size)
    pad_x = 14 if etype == "rectangle" else 18
    tw_fit = min(tw, max(20, w - 2 * pad_x))
    th_fit = min(th, max(20, h - 14))
    tx = x + pad_x if align == "left" else x + (w - tw_fit) / 2.0
    ty = y + (h - th_fit) / 2.0
    tid = "txt_" + eid
    lbl = base(tid, "text", tx, ty, tw_fit, th_fit, "#1e1e1e", "transparent",
               stroke_width=1, roughness=0)
    lbl["frameId"] = frame_id
    lbl.update({
        "text": text, "fontSize": font_size, "fontFamily": FONT_FAMILY,
        "textAlign": align, "verticalAlign": "middle", "containerId": eid,
        "originalText": text, "autoResize": True, "lineHeight": LINE_HEIGHT,
    })
    box["boundElements"] = [{"id": tid, "type": "text"}]
    return [box, lbl]


def make_free_arrow(aid, p1, p2, color, style="solid", stroke_width=4):
    x0, y0 = p1
    dx, dy = round(p2[0] - x0, 2), round(p2[1] - y0, 2)
    el = base(aid, "arrow", x0, y0, abs(dx), abs(dy), palette_for(color)[0], "transparent",
              stroke_width=stroke_width, style=style, roughness=0, roundness={"type": 2})
    el.update({
        "points": [[0.0, 0.0], [dx, dy]],
        "lastCommittedPoint": None,
        "startBinding": None, "endBinding": None,
        "startArrowhead": None, "endArrowhead": "arrow",
    })
    return el


def build_legacy_p1(scene, p1, x_l, y_t):
    h1 = make_free_text("p1_hdr", "显性理由 (Ch.1-2) ⇢ 隐性 CoT 假设 (Ch.3 虚线桥梁) ⇢ 核心结论", x_l + 28, y_t + 18, 14, palette_for("blue")[0])
    h1["frameId"] = "frame_p1"
    scene.add(h1)

    reasons = p1.get("reasons", [])[:3]
    assumps = p1.get("assumptions", [])[:3]
    ys = [y_t + 64, y_t + 224, y_t + 384]
    r_boxes, a_boxes = [], []
    for i, txt in enumerate(reasons):
        r_boxes.append(scene.add(make_shape("p1_r%d" % (i + 1), "rectangle", txt, x_l + 28, ys[i], 268, 124, "blue", 14, "left", "solid", "bg", "frame_p1")))
    for i, txt in enumerate(assumps):
        a_boxes.append(scene.add(make_shape("p1_a%d" % (i + 1), "rectangle", txt, x_l + 356, ys[i], 232, 124, "purple", 14, "center", "dashed", "bg", "frame_p1")))
    c_box = scene.add(make_shape("p1_conclusion", "rectangle", p1["conclusion"], x_l + 650, y_t + 194, 242, 184, "blue", 15, "center", "solid", "strong", "frame_p1", stroke_width=3))
    c_rect = rect_of(c_box)
    for idx, (rb, ab) in enumerate(zip(r_boxes, a_boxes)):
        rr, ar = rect_of(rb), rect_of(ab)
        a1 = make_arrow("arr_p1_ra_%d" % (idx + 1), [(rr[2], center(rr)[1]), (ar[0], center(ar)[1])], palette_for("purple")[0], "dashed", rb, ab)
        a1["frameId"] = "frame_p1"
        scene.add(a1)
        ay = center(ar)[1]
        cy_t = c_rect[1] + 34 if idx == 0 else (c_rect[3] - 34 if idx == 2 else center(c_rect)[1])
        a2 = make_arrow("arr_p1_ac_%d" % (idx + 1), [(ar[2], ay), ((ar[2] + c_rect[0]) / 2.0, ay * 0.4 + cy_t * 0.6), (c_rect[0], cy_t)], palette_for("purple")[0], "dashed", ab, c_box)
        a2["frameId"] = "frame_p1"
        scene.add(a2)


def build_quadrants(scene, q, ox, oy):
    """Build spacious 2x2 Quadrant Presentation Left Zone (920x560 minimum, clockwise Q2->Q1->Q4->Q3)."""
    fw, fh, gx, gy = 920, 560, 90, 90
    p1 = q["p1"]
    graph = None
    pw, ph = fw, fh
    if "argument" in p1:
        graph = Scene()
        width, height = build_argument(graph, p1["argument"], 0, 0, compact=True)
        pw, ph = max(fw, width + 48), max(fh, height + 72)
    x_l, x_r = ox, ox + pw + gx
    y_t, y_b = oy, oy + ph + gy

    f_names = q.get("frame_names") or [
        "1 · 论证骨架 (Ch.1-3)",
        "2 · 三轨判定 (Ch.4-6)",
        "3 · 审计结论",
        "4 · 读者反问",
    ]
    scene.add(make_frame("frame_p1", f_names[0], x_l, y_t, pw, ph))
    scene.add(make_frame("frame_p2", f_names[1], x_r, y_t, fw, fh))
    scene.add(make_frame("frame_p3", f_names[2], x_r, y_b, fw, fh))
    scene.add(make_frame("frame_p4", f_names[3], x_l, y_b, fw, fh))

    scene.add(make_free_arrow("flow_1_2", (x_l + pw + 14, y_t + fh / 2), (x_r - 14, y_t + fh / 2), "blue", "solid", 4))
    scene.add(make_free_arrow("flow_2_3", (x_r + fw / 2, y_t + fh + 14), (x_r + fw / 2, y_b - 14), "amber", "solid", 4))
    scene.add(make_free_arrow("flow_3_4", (x_r - 14, y_b + fh / 2), (x_l + fw + 14, y_b + fh / 2), "green", "solid", 4))
    scene.add(make_free_arrow("flow_4_1", (x_l + fw / 2, y_b - 14), (x_l + fw / 2, y_t + ph + 14), "purple", "dashed", 3))
    scene.add(make_free_text("flow_4_1_lbl", "人机迭代校准", x_l + fw / 2 + 14, y_t + ph + 34, 14, palette_for("purple")[0]))

    if graph is not None:
        header = make_free_text("p1_hdr", "论证支持 →   蓝 R 理由   紫 IC 中间结论   绿 C 主结论   ＋ 联结   单线独立   E 推理 / A 假设 / G 类比见 Notes",
                                x_l + 24, y_t + 18, 14, palette_for("blue")[0])
        header["frameId"] = "frame_p1"
        scene.add(header)
        for el in graph.elements:
            el["x"] += x_l + (pw - width) / 2
            el["y"] += y_t + 48 + (ph - 48 - height) / 2
            el["frameId"] = "frame_p1"
            scene.add(el)
    else:
        # Retain the v4 presentation for already saved specs.
        build_legacy_p1(scene, p1, x_l, y_t)

    p2 = q["p2"]
    g_in = scene.add(make_shape("p2_gate_in", "diamond", p2.get("gate_in", "三轨审计门\n论据能否通关？"), x_r + 350, y_t + 18, 220, 102, "amber", 14, "center", "solid", "strong", "frame_p2"))
    gi_r = rect_of(g_in)
    tracks = p2.get("tracks", [])[:3]
    t_xs = [x_r + 24, x_r + 322, x_r + 620]
    t_boxes = []
    for i, tr in enumerate(tracks):
        col = tr.get("color", ["red", "amber", "green"][i])
        t_boxes.append((scene.add(make_shape("p2_t%d" % (i + 1), "rectangle", tr["text"], t_xs[i], y_t + 174, 276, 212, col, 14, "left", "solid", "bg", "frame_p2")), col))
    g_out = scene.add(make_shape("p2_gate_out", "rectangle", p2.get("gate_out", "AND / OR 综合逻辑收敛门\n三轨全过→成立 ｜ 任一破缺→降级或否决"), x_r + 170, y_t + 444, 580, 86, "amber", 14, "center", "solid", "strong", "frame_p2"))
    go_r = rect_of(g_out)
    top_anc = [(gi_r[0], center(gi_r)[1]), (center(gi_r)[0], gi_r[3]), (gi_r[2], center(gi_r)[1])]
    bot_tgt = [(go_r[0] + 90, go_r[1]), (center(go_r)[0], go_r[1]), (go_r[2] - 90, go_r[1])]
    for i, ((tb, col), p_st, p_eb) in enumerate(zip(t_boxes, top_anc, bot_tgt)):
        tr = rect_of(tb)
        tcx = center(tr)[0]
        pts_in = [p_st, (tcx, p_st[1] + 28), (tcx, tr[1])] if i != 1 else [p_st, (tcx, tr[1])]
        ai = make_arrow("arr_p2_in_%d" % (i + 1), pts_in, palette_for(col)[0], "solid", g_in, tb)
        ai["frameId"] = "frame_p2"
        scene.add(ai)
        pts_out = [(tcx, tr[3]), (tcx, go_r[1] - 28), p_eb] if i != 1 else [(tcx, tr[3]), p_eb]
        ao = make_arrow("arr_p2_out_%d" % (i + 1), pts_out, palette_for(col)[0], "solid", tb, g_out)
        ao["frameId"] = "frame_p2"
        scene.add(ao)

    p3 = q["p3"]
    h3 = make_free_text("p3_hdr", "原文/市场主流说法  ──[三轨判定裁决]──▶  独立审计结论（非事实复述）", x_r + 28, y_b + 18, 14, palette_for("green")[0])
    h3["frameId"] = "frame_p3"
    scene.add(h3)
    v_ys = [y_b + 70, y_b + 228, y_b + 386]
    for i, row in enumerate(p3.get("verdicts", [])[:3]):
        col = row.get("color", ["blue", "amber", "green"][i])
        cb = scene.add(make_shape("p3_c%d" % (i + 1), "rectangle", row["claim"], x_r + 28, v_ys[i], 240, 124, "gray", 14, "center", "solid", "strong", "frame_p3"))
        vb = scene.add(make_shape("p3_v%d" % (i + 1), "rectangle", row["verdict"], x_r + 408, v_ys[i], 484, 124, col, 14, "left", "solid", "bg", "frame_p3"))
        cr, vr = rect_of(cb), rect_of(vb)
        cy = center(cr)[1]
        av = make_arrow("arr_p3_%d" % (i + 1), [(cr[2], cy), (vr[0], cy)], palette_for(col)[0], "solid", cb, vb)
        av["strokeWidth"] = 3
        av["frameId"] = "frame_p3"
        scene.add(av)
        if row.get("basis"):
            bl = make_free_text("lbl_p3_%d" % (i + 1), row["basis"], (cr[2] + vr[0]) / 2.0 - 34, cy - 28, 13, palette_for(col)[0])
            bl["frameId"] = "frame_p3"
            scene.add(bl)

    p4 = q["p4"]
    h4 = make_free_text("p4_hdr", "Ch.7 放射思考脑图：AI 辅助审视拆解 ↔ 交还给人独立判断", x_l + 28, y_b + 18, 14, palette_for("purple")[0])
    h4["frameId"] = "frame_p4"
    scene.add(h4)
    hub = scene.add(make_shape("p4_hub", "ellipse", p4.get("hub", "🧭 人机互练\nAI 审视 ↔ 人做判断\n你会修正哪条？"), x_l + 335, y_b + 225, 250, 130, "purple", 14, "center", "solid", "strong", "frame_p4", stroke_width=3))
    hr = rect_of(hub)
    q_pos = [
        (x_l + 28,  y_b + 66,  (hr[0], hr[1] + 28), (x_l + 314, y_b + 150)),
        (x_l + 606, y_b + 66,  (hr[2], hr[1] + 28), (x_l + 606, y_b + 150)),
        (x_l + 28,  y_b + 402, (hr[0], hr[3] - 28), (x_l + 314, y_b + 436)),
        (x_l + 606, y_b + 402, (hr[2], hr[3] - 28), (x_l + 606, y_b + 436)),
    ]
    for i, qtxt in enumerate(p4.get("questions", [])[:4]):
        qx, qy, ps, pe = q_pos[i]
        qb = scene.add(make_shape("p4_q%d" % (i + 1), "rectangle", qtxt, qx, qy, 286, 124, "purple", 14, "left", "solid", "bg", "frame_p4"))
        aq = make_arrow("arr_p4_%d" % (i + 1), [ps, pe], palette_for("purple")[0], "solid", hub, qb)
        aq["frameId"] = "frame_p4"
        scene.add(aq)

    return (x_l, y_t, x_r + fw, y_b + fh)


def build_cld(scene, cld, ox, oy):
    spec_errors = validate_cld_spec(cld)
    if spec_errors:
        raise SystemExit("CLD spec error:\n  " + "\n  ".join(spec_errors))

    start = len(scene.elements)
    edges = cld["edges"]
    nodes = optimize_ring_order(cld["nodes"], edges)
    n = len(nodes)
    fs = 16
    sizes = []
    for node in nodes:
        tw, th = text_size(node["text"], fs)
        sizes.append((tw + 2 * BOUND_PAD, th + 2 * BOUND_PAD))
    max_w = max(s[0] for s in sizes)
    max_h = max(s[1] for s in sizes)
    rx = max(max_w * 1.75, (max_w + 170) * n / (2 * math.pi) * 1.35)
    ry = max(max_h * 3.4, (max_h + 230) * n / (2 * math.pi) * 1.35)
    cx = ox + rx + max_w / 2.0
    cy = oy + ry + max_h / 2.0

    boxes, rects = {}, {}
    for i, node in enumerate(nodes):
        ang = -math.pi / 2 + 2 * math.pi * i / n
        w, h = sizes[i]
        box = scene.add(make_box(scene.uid("box"), node["text"],
                                 cx + rx * math.cos(ang) - w / 2.0,
                                 cy + ry * math.sin(ang) - h / 2.0, w, h,
                                 node.get("color", "blue"), fs, "strong"))
        boxes[node["id"]] = box
        rects[node["id"]] = rect_of(box)

    edge_index = {(e["from"], e["to"]): e for e in edges}
    routed, done, paths = [], set(), []
    for e in edges:
        key = (e["from"], e["to"])
        if key in done:
            continue
        obstacles = [r for k, r in rects.items() if k not in key]
        reverse = edge_index.get((e["to"], e["from"]))
        if reverse and (e["to"], e["from"]) not in done:
            fwd, bwd = route_pair(rects[e["from"]], rects[e["to"]], obstacles, paths)
            routed.append((e, fwd))
            routed.append((reverse, bwd))
            paths.extend([fwd, bwd])
            done.add((e["to"], e["from"]))
        else:
            p = route_edge(rects[e["from"]], rects[e["to"]], obstacles, paths)
            routed.append((e, p))
            paths.append(p)
        done.add(key)

    routed_by_pair = {}
    for e, path in routed:
        color = palette_for(e.get("color", "gray"))[0]
        scene.add(make_arrow(scene.uid("arr"), path, color,
                             e.get("style", "solid"), boxes[e["from"]], boxes[e["to"]]))
        routed_by_pair[(e["from"], e["to"])] = path
        if e.get("delay"):
            scene.add(make_delay_marks(scene, path, color))

    taken = list(rects.values())
    bounds = (ox - 60, oy - 60, ox + 2 * rx + max_w + 60, oy + 2 * ry + max_h + 60)
    for loop in cld.get("loops", []):
        lnodes = loop["nodes"]
        pts = [center(rects[k]) for k in lnodes if k in rects]
        if not pts:
            continue
        centroid = (sum(p[0] for p in pts) / len(pts), sum(p[1] for p in pts) / len(pts))
        if len(lnodes) == 2:
            # Determine visual rotation of 2-node lens from forward edge apex
            fwd = routed_by_pair.get((lnodes[0], lnodes[1]))
            if fwd and len(fwd) == 3:
                a, b = pts[0], pts[1]
                cross = (b[0] - a[0]) * (fwd[1][1] - a[1]) - (b[1] - a[1]) * (fwd[1][0] - a[0])
                arrow_sym = "↻" if cross < 0 else "↺"
            else:
                arrow_sym = "↻"
        else:
            arrow_sym = polygon_direction(pts)
        color = loop.get("color", "red" if loop["kind"] == "R" else "blue")
        text = "%s %s %s\n%s" % (arrow_sym, loop["id"], LOOP_KIND[loop["kind"]], loop["text"])
        tw, th = text_size(text, 14)
        w, h = tw + 2 * BOUND_PAD, th + 2 * BOUND_PAD
        spot = place_loop_label(centroid, pts, (w, h), taken, paths, bounds)
        scene.add(make_box(scene.uid("box"), text, spot[0], spot[1], w, h, color, 14))
        taken.append(spot)

    for e, path in routed:
        pol = e.get("polarity", "")
        if not pol:
            continue
        sign = "+" if pol == "+" else "−"
        if e.get("note"):
            sign += " (%s)" % e["note"]
        color = palette_for(e.get("color", "gray"))[0]
        spot = place_sign(sign, path, 18, taken, paths)
        scene.add(make_free_text(scene.uid("txt"), sign, spot[0], spot[1], 18, color))
        taken.append(spot)

    own = scene.elements[start:]
    left = min(rect_of(e)[0] for e in own)
    right = max(rect_of(e)[2] for e in own)
    bottom = max(rect_of(e)[3] for e in own)
    if cld.get("diagnosis"):
        width = right - left
        text = wrap(cld["diagnosis"], 15, width - 2 * BOUND_PAD)
        tw, th = text_size(text, 15)
        scene.add(make_box(scene.uid("box"), text, left, bottom + 50,
                           width, th + 2 * BOUND_PAD, "gray", 15))
        bottom = bottom + 50 + th + 2 * BOUND_PAD
    return (left, oy, right, bottom)


def build_scene(spec):
    scene = Scene()
    pad, header_h = 40, 70
    if "quadrants" in spec:
        left = build_quadrants(scene, spec["quadrants"], pad, pad + header_h)
        right = build_cld(scene, spec["cld"], left[2] + 90, pad + header_h + 20)
        div_x = left[2] + 45
        height = max(left[3], right[3]) + pad
        header_els = []
        if spec.get("main_title"):
            header_els.append(make_free_text("main_title", spec["main_title"], pad, 20, 24, "#1e1e1e"))
        if spec.get("left_title"):
            header_els.append(make_free_text("left_title", spec["left_title"], pad, 64, 16, "#495057"))
        if spec.get("right_title"):
            header_els.append(make_free_text("right_title", spec["right_title"], div_x + 45, 64, 18, "#2b8a3e"))
        div = base("zone_divider", "line", div_x, 60, 0, height - 60, "#adb5bd", "transparent", stroke_width=2, style="dashed", roughness=0)
        div.update({"points": [[0.0, 0.0], [0.0, round(height - 60, 2)]], "lastCommittedPoint": None,
                    "startBinding": None, "endBinding": None, "startArrowhead": None, "endArrowhead": None})
        header_els.append(div)
        scene.elements = header_els + scene.elements
    else:
        ox, oy = pad + 20, pad + header_h + 20
        if "argument" in spec:
            ax, ay = build_argument(scene, spec["argument"], ox, oy)
            start = len(scene.elements)
            mm = build_mindmap(scene, spec["mindmap"], ox, ay + 64)
            # The index is navigational. Only support and CLD links have arrowheads.
            for el in scene.elements[start:]:
                if el["type"] == "arrow":
                    el["endArrowhead"] = None
            left = (ox, oy, max(ax, mm[2]), mm[3] + 28)
        else:
            left = build_mindmap(scene, spec["mindmap"], ox, oy)
        right = build_cld(scene, spec["cld"], left[2] + pad + 60, pad + header_h + 10)
        left_zone = (pad, pad, left[2] + pad)
        right_zone = (right[0] - 40, pad, right[2] + pad)
        height = max(left[3], right[3]) + pad
        zone_elements = []
        for x0, x1, title, stroke in ((left_zone[0], left_zone[2], spec.get("left_title", ""), "#1971c2"),
                                      (right_zone[0], right_zone[2], spec.get("right_title", ""), "#2b8a3e")):
            zone_elements.append(base("zone_%d" % x0, "rectangle", x0, pad, x1 - x0,
                                      height - 2 * pad, stroke, "#f8f9fa", style="dashed",
                                      roughness=0, roundness={"type": 3}))
            if title:
                zone_elements.append(make_free_text("title_%d" % x0, title, x0 + 24,
                                                    pad + 18, 22, "#1e1e1e"))
        scene.elements = zone_elements + scene.elements
    return {
        "type": "excalidraw", "version": 2, "elements": scene.elements,
        "appState": {"gridSize": None, "viewBackgroundColor": "#ffffff"}, "files": {},
    }


# ---------------------------------------------------------------- validate --

def path_within(a, b, tol=12):
    pa, pb = sample_curve(a), sample_curve(b)
    return all(distance_to_paths(point, [pb]) <= tol for point in pa)


def same_path(a, b, tol=12):
    if math.hypot(a[0][0] - b[0][0], a[0][1] - b[0][1]) > tol and \
            math.hypot(a[0][0] - b[-1][0], a[0][1] - b[-1][1]) > tol:
        return False
    return path_within(a, b, tol) and path_within(b, a, tol)


def validate(scene):
    errors, warnings = [], []
    absent = {}
    for key in ("type", "version", "elements", "appState", "files"):
        if key not in scene:
            errors.append("top level: missing '%s'" % key)
    if scene.get("type") != "excalidraw":
        errors.append("top level: type must be 'excalidraw'")
    elements = scene.get("elements") or []
    by_id = {}
    for el in elements:
        if el.get("id") in by_id:
            errors.append("%s: duplicate id" % el.get("id"))
        by_id[el.get("id")] = el
    zones = [el for el in elements if el.get("type") == "rectangle" and str(el.get("id", "")).startswith("zone_")]
    for i in range(len(zones)):
        for j in range(i + 1, len(zones)):
            if overlap(rect_of(zones[i]), rect_of(zones[j]), -1):
                errors.append("zone %s overlaps zone %s" % (zones[i]["id"], zones[j]["id"]))
    if zones:
        for el in elements:
            if el in zones:
                continue
            c = center(rect_of(el))
            if not any(inside((c[0], c[1], c[0], c[1]), rect_of(z), 0) for z in zones):
                errors.append("%s is outside every zone" % el.get("id"))
    frames = {el["id"]: rect_of(el) for el in elements if el.get("type") == "frame"}
    for el in elements:
        fid = el.get("frameId")
        if fid:
            if fid not in frames:
                errors.append("%s: unknown frameId %s" % (el.get("id"), fid))
            elif not inside(rect_of(el), frames[fid], tol=2):
                errors.append("%s: sticks out of frame %s" % (el.get("id"), fid))
    solid = [el for el in elements
             if el.get("type") in ("rectangle", "ellipse", "diamond")
             and not str(el.get("id", "")).startswith("zone_")]
    for el in elements:
        etype = el.get("type")
        missing = [f for f in GENERIC_FIELDS + TYPE_FIELDS.get(etype, []) if f not in el]
        if missing:
            errors.append("%s (%s): missing fields %s" % (el.get("id"), etype, ", ".join(missing)))
        for f in OPTIONAL_FIELDS.get(etype, []):
            if f not in el:
                absent[f] = absent.get(f, 0) + 1
        if etype == "text":
            for line in el.get("text", "").split("\n"):
                if text_width(line, el.get("fontSize", 16)) > el.get("width", 0) * WIDTH_SAFETY + 1:
                    warnings.append("%s: line may overflow its box: %r" % (el["id"], line))
            cid = el.get("containerId")
            if cid:
                box = by_id.get(cid)
                if not box:
                    errors.append("%s: containerId %s not found" % (el["id"], cid))
                else:
                    if not any(b.get("id") == el["id"] and b.get("type") == "text"
                               for b in (box.get("boundElements") or [])):
                        errors.append("%s: container %s does not list it in boundElements" % (el["id"], cid))
                    if not inside(rect_of(el), rect_of(box)):
                        errors.append("%s: text sticks out of container %s" % (el["id"], cid))
        if etype in ("arrow", "line"):
            pts = el.get("points") or []
            if pts and (abs(pts[0][0]) > 1e-3 or abs(pts[0][1]) > 1e-3):
                warnings.append("%s: points[0] is %r instead of [0, 0]" % (el["id"], pts[0]))
            path = arrow_path(el)
            bound = set()
            for side in ("startBinding", "endBinding"):
                b = el.get(side)
                if not b:
                    continue
                target = by_id.get(b.get("elementId"))
                bound.add(b.get("elementId"))
                if not target:
                    errors.append("%s: %s target %s not found" % (el["id"], side, b.get("elementId")))
                    continue
                if not any(x.get("id") == el["id"] and x.get("type") == etype
                           for x in (target.get("boundElements") or [])):
                    errors.append("%s: target %s does not list it in boundElements" % (el["id"], target["id"]))
                end = path[0] if side == "startBinding" else path[-1]
                r = rect_of(target)
                near = (r[0] - 8 <= end[0] <= r[2] + 8 and r[1] - 8 <= end[1] <= r[3] + 8)
                on_edge = (abs(end[0] - r[0]) <= 8 or abs(end[0] - r[2]) <= 8
                           or abs(end[1] - r[1]) <= 8 or abs(end[1] - r[3]) <= 8)
                if not (near and on_edge):
                    errors.append("%s: %s endpoint is not on the edge of %s" % (el["id"], side, target["id"]))
            if etype == "arrow":
                for other in solid:
                    if other["id"] not in bound and polyline_hits(path, [rect_of(other)], pad=2):
                        errors.append("%s: arrow cuts through %s" % (el["id"], other["id"]))

    arrows = [el for el in elements if el.get("type") == "arrow"]
    for i in range(len(arrows)):
        for j in range(i + 1, len(arrows)):
            a1, a2 = arrows[i], arrows[j]
            p1, p2 = arrow_path(a1), arrow_path(a2)
            if same_path(p1, p2):
                errors.append("%s and %s follow the same path and hide each other" % (a1["id"], a2["id"]))
                continue
            b1 = {(a1.get("startBinding") or {}).get("elementId"), (a1.get("endBinding") or {}).get("elementId")} - {None}
            b2 = {(a2.get("startBinding") or {}).get("elementId"), (a2.get("endBinding") or {}).get("elementId")} - {None}
            if not (b1 & b2) and paths_cross(p1, p2):
                warnings.append("%s crosses %s" % (a1["id"], a2["id"]))

    free_texts = [el for el in elements if el.get("type") == "text"
                  and not el.get("containerId") and el.get("fontSize", 0) < 22]
    items = [("box", el) for el in solid] + [("label", el) for el in free_texts]
    for i in range(len(items)):
        for j in range(i + 1, len(items)):
            if overlap(rect_of(items[i][1]), rect_of(items[j][1]), -1):
                warnings.append("%s %s overlaps %s %s" % (items[i][0], items[i][1]["id"],
                                                          items[j][0], items[j][1]["id"]))
    for label in free_texts:
        r = rect_of(label)
        for arrow in arrows:
            if polyline_hits(arrow_path(arrow), [r], pad=0):
                warnings.append("label %s sits on arrow %s" % (label["id"], arrow["id"]))
    for field, count in sorted(absent.items()):
        warnings.append("%d elements lack the optional field '%s'" % (count, field))
    return errors, warnings


# -------------------------------------------------------------------- main --

TEMPLATE = {
    "main_title": "Truth-Razor 七章全景剖析：核心议题标题",
    "left_title": "左区：四象限递进架构（Q2 论证骨架 → Q1 三轨判定 → Q4 审计结论 → Q3 读者脑图）",
    "right_title": "右区：系统动力学因果回路图 (CLD)",
    "quadrants": {
        "frame_names": [
            "1 · 论证骨架 (Ch.1-3)",
            "2 · 三轨判定 (Ch.4-6)",
            "3 · 审计结论",
            "4 · 读者反问"
        ],
        "p1": {
            "argument": {
                "nodes": {
                    "R1": {"text": "全班均已报名", "source": "P1"},
                    "R2": {"text": "小林在该班", "source": "P2"},
                    "IC1": {"text": "小林已报名", "source": "P3"},
                    "R3": {"text": "报名者可入场", "source": "P4"},
                    "R4": {"text": "小林另持有效通行证", "source": "P5"},
                    "C": {"text": "小林可入场", "source": "P6"},
                },
                "edges": [
                    {"id": "E1", "from": ["R1", "R2"], "to": "IC1", "refs": "A1"},
                    {"id": "E2", "from": ["IC1", "R3"], "to": "C", "refs": "A2"},
                    {"id": "E3", "from": ["R4"], "to": "C", "refs": "A3"},
                ],
            }
        },
        "p2": {
            "gate_in": "三轨审计门\n论据能否通关？",
            "tracks": [
                {"color": "red", "text": "⚠️ 轨① 谬误排雷 (Ch.4 红队)\n• 草率概括：局部工况外推全局\n• 不当类比：忽视机制差异\n• 滑坡谬误：忽略调节回路"},
                {"color": "amber", "text": "⚖️ 轨② 强度测试 (Ch.5 蓝队)\n• 强：一手公告与可核查数据\n• 中弱：缺少对照组或基准期\n• 弱：单凭匿名传言做强推论"},
                {"color": "green", "text": "🧪 轨③ 证据五维 (Ch.6 验真)\n• 🟢 高：独立一手机构数据\n• 🟡 中：权威但有口径限定\n• 🔴 低：利益相关方自述传言"}
            ],
            "gate_out": "AND / OR 综合逻辑收敛门\n三轨全部通过 (AND) → 结论成立 ｜ 任一轨道破缺 (OR) → 降级或否决"
        },
        "p3": {
            "verdicts": [
                {"claim": "主流说法 ①\n「原文主张 A」", "basis": "证词/数据矛盾", "verdict": "❌ 否决：独立审计裁决说明\n指出关键漏洞与边界条件", "color": "blue"},
                {"claim": "主流说法 ②\n「原文主张 B」", "basis": "受限条件成立", "verdict": "⚠️ 部分成立：核心机制可验\n但仍受外部调节回路约束", "color": "amber"},
                {"claim": "主流说法 ③\n「原文主张 C」", "basis": "短期过度外推", "verdict": "❌ 否决：属长期慢变量\n市场短期情绪定价过头", "color": "green"}
            ]
        },
        "p4": {
            "hub": "🧭 人机互练\nAI 审视 ↔ 人做判断\n你会修正哪条结论？",
            "questions": [
                "❓ 反问 1 · 工况边界\n抽掉最有利的隐含前提后，\n核心结论是否依然成立？",
                "❓ 反问 2 · 二阶传导\n这一变化会如何反向影响\n上下游关键参与方的决策？",
                "❓ 反问 3 · 主导回路\n未来一年真正决定格局的，\n是增强回路 R1 还是平衡回路 B1？",
                "🧭 反问 4 · 个人立场校准\n经 AI 辅助审视证据与假设后，\n你会修正原本的哪条判断？"
            ]
        }
    },
    "cld": {
        "nodes": [
            {"id": "a", "text": "变量 A"},
            {"id": "b", "text": "变量 B"},
            {"id": "c", "text": "变量 C"}
        ],
        "edges": [
            {"from": "a", "to": "b", "polarity": "+", "color": "blue"},
            {"from": "b", "to": "c", "polarity": "+", "color": "blue", "delay": True},
            {"from": "c", "to": "a", "polarity": "-", "color": "blue"}
        ],
        "loops": [{"id": "B1", "kind": "B", "text": "负反馈纠偏回路", "nodes": ["a", "b", "c"], "color": "blue"}],
        "diagnosis": "一句话诊断：哪条回路主导，延迟如何影响结果。"
    }
}


def main(argv):
    if len(argv) >= 2 and argv[1] == "template":
        print(json.dumps(TEMPLATE, ensure_ascii=False, indent=2))
        return 0
    if len(argv) == 4 and argv[1] == "build":
        with open(argv[2], encoding="utf-8") as fh:
            spec = json.load(fh)
        scene = build_scene(spec)
        with open(argv[3], "w", encoding="utf-8") as fh:
            json.dump(scene, fh, ensure_ascii=False, indent=2)
            fh.write("\n")
        errors, warnings = validate(scene)
        print("wrote %s: %d elements, %d errors, %d warnings"
              % (argv[3], len(scene["elements"]), len(errors), len(warnings)))
        for line in errors + warnings:
            print("  " + line)
        return 1 if errors else 0
    if len(argv) == 3 and argv[1] == "validate":
        with open(argv[2], encoding="utf-8") as fh:
            scene = json.load(fh)
        errors, warnings = validate(scene)
        print("%s: %d elements, %d errors, %d warnings"
              % (argv[2], len(scene.get("elements") or []), len(errors), len(warnings)))
        for line in errors:
            print("  ERROR   " + line)
        for line in warnings:
            print("  WARNING " + line)
        return 1 if errors else 0
    print(__doc__)
    return 2


if __name__ == "__main__":
    sys.exit(main(sys.argv))
