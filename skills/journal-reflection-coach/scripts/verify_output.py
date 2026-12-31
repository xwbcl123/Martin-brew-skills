#!/usr/bin/env python3
"""Check a finished review against the journals: every quote, its date, every cited date, and the missing-date line.

Exit 0 only if all pass. Checks the wording and the date of quotes; it cannot tell whether a claim is true.
"""
import argparse, datetime as dt, re, sys
from pathlib import Path
sys.path.insert(0, str(Path(__file__).parent))
sys.dont_write_bytecode = True
from build_context import clean, find_journal_dir, gap_line, index, resolve

QUOTE = re.compile(r"“([^“”\n]+)”|「([^「」\n]+)」|\"([^\"\n]+)\"")
DATE = re.compile(r"\[(\d{4}-\d{2}-\d{2})\]")


def norm(s):
    return re.sub(r"[\s*`_“”‘’\"'「」『』\[\]]", "", s)


def found(quote, text):
    """Verbatim apart from spacing, markup and end punctuation; …… may skip text but keeps the order."""
    pos = 0
    for piece in re.split(r"…+|\.{3,}", quote):
        piece = norm(piece).strip("。，、；：,.;:!?！？")
        at = text.find(piece, pos)
        if at < 0:
            return False
        pos = at + len(piece)
    return True


def main():
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("output")
    ap.add_argument("--journal-dir")
    ap.add_argument("--period", required=True, help="same period as the context pack")
    ap.add_argument("--no-gap-line", action="store_true", help="blog/social: nothing about coverage in the text")
    ap.add_argument("--fix", action="store_true", help="repair in place (keeps <output>.before-fix): unquote what is not verbatim, "
                    "note the real date beside a misdated quote, add the missing-date line")
    a = ap.parse_args()
    days = index(find_journal_dir(a.journal_dir))
    start, end = resolve(a.period, max(days))
    entries = {str(d): norm(clean(p.read_text(errors="replace"))) for d, p in days.items() if start <= d <= end}
    everything = "\n".join(entries.values())
    raw = Path(a.output).read_text()
    text, cut, tail = raw.partition("---8<---")
    fails, total, lines = [], 0, text.split("\n")
    for n, line in enumerate(list(lines), 1):
        edits = []
        quotes = list(QUOTE.finditer(line))
        for i, m in enumerate(quotes):
            q = next(g for g in m.groups() if g)
            total += 1
            upto = quotes[i + 1].start() if i + 1 < len(quotes) else len(line)
            cited = DATE.findall(line[m.end():upto]) or DATE.findall(line)
            if not found(q, everything):
                fails.append(f"line {n}: NOT VERBATIM “{q}”")
                edits.append((m.start(), m.end(), q))
            elif cited and not any(found(q, entries.get(d, "")) for d in cited):
                real = [d for d, t in entries.items() if found(q, t)][:4]
                fails.append(f"line {n}: WRONG DATE “{q}” cited {','.join(cited)}; it is in {','.join(real)}")
                edits.append((m.start(), m.end(), m[0] + (f"（原文见 {''.join(f'[{d}]' for d in real)}）" if real else "")))
        for x, y, new in reversed(edits):
            line = line[:x] + new + line[y:]
        lines[n - 1] = line
    for d in sorted(set(DATE.findall(text)) - set(entries)):
        if start <= dt.date.fromisoformat(d) <= end:
            fails.append(f"NO ENTRY for cited date {d}")
    gaps = gap_line(days, start, end)
    if not a.no_gap_line and gaps not in text:
        fails.append("MISSING LINE, add it verbatim near the top: " + gaps)
    if a.fix and fails:
        backup = Path(a.output + ".before-fix")
        if not backup.exists():
            backup.write_text(raw)
        if not a.no_gap_line and gaps not in text:
            lines[:0] = [gaps, ""]
        Path(a.output).write_text("\n".join(lines) + cut + tail)
        print(f"fixed {len(fails)} findings in place; rerun without --fix. Review the lines below: a misdated claim may need rewording.")
    print(f"{Path(a.output).name}: {total} quotes, {len(set(DATE.findall(text)))} cited dates, {len(fails)} failures")
    print("\n".join(fails))
    sys.exit(1 if fails else 0)


if __name__ == "__main__":
    main()
