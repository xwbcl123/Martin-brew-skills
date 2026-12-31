#!/usr/bin/env python3
"""Send a context pack to the signed-in Antigravity CLI (agy) and save the answer.

agy silently cuts a single message at roughly 190 KB, so the pack goes in several turns of one
conversation. Each part carries a random code that the answer must echo; a missing code means the
model did not see that part and the run fails.
"""
import argparse, json, re, secrets, subprocess, sys, tempfile, time
from pathlib import Path

LIMIT = 150_000  # bytes per message, with headroom under the observed cut


def split(pack):
    head, sep, task = pack.rpartition("\n<task>")
    if not sep:
        head, task = pack, ""
    units = []
    for block in re.split(r"(?<=</entry>\n)|(?<=</file>\n)", head):
        if len(block.encode()) <= LIMIT:
            units.append(block)
            continue
        for line in block.splitlines(True):
            while line:
                units.append(line[:LIMIT // 4]); line = line[LIMIT // 4:]
    parts, cur, size = [], [], 0
    for u in units:
        n = len(u.encode())
        if cur and size + n > LIMIT:
            parts.append("".join(cur)); cur, size = [], 0
        cur.append(u); size += n
    parts.append("".join(cur))
    return parts, (sep + task).lstrip("\n")


def messages(pack):
    parts, task = split(pack)
    codes = [secrets.token_hex(3) for _ in parts]
    n = len(parts)
    wrap = [f"[part {i}/{n}, check code {c}]\n{p}" for i, (p, c) in enumerate(zip(parts, codes), 1)]
    end = (f"\nBefore the deliverable, write one line: CHECKS: followed by the check codes of all parts you received, "
           f"comma separated, copied from the [part …] headers. Then a blank line and the deliverable. "
           f"Answer directly from the text of this conversation. Do not use any tool.\n")
    msgs = [w + "\nMore material follows in the next message. Do not analyse yet. Do not use any tool. Reply only: OK\n" for w in wrap[:-1]]
    last = wrap[-1] + "\n" + task + end
    if len(last.encode()) > LIMIT + 30_000:
        msgs.append(wrap[-1] + "\nThe task follows in the next message. Do not use any tool. Reply only: OK\n")
        last = task + end
    return msgs + [last], codes


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("pack")
    ap.add_argument("--out", required=True)
    ap.add_argument("--model", default="gemini-4-neon-high")
    ap.add_argument("--timeout", type=int, default=1800)
    a = ap.parse_args()
    if not a.model.startswith("gemini"):
        sys.exit("only Gemini models: " + a.model)
    msgs, codes = messages(Path(a.pack).read_text())
    stdin = "".join(json.dumps({"event": "user", "message": {"content": m}}, ensure_ascii=False) + "\n" for m in msgs)
    started = time.time()
    with tempfile.TemporaryDirectory() as cwd:
        p = subprocess.run(
            ["agy", "--model", a.model, "--sandbox", "--settings", '{"toolPermission":"request-review"}',
             "--disable-slash-commands", "--input-format", "stream-json", "--output-format", "stream-json",
             "--print-timeout", f"{a.timeout}s", "-p", ""],
            input=stdin, capture_output=True, text=True, cwd=cwd, timeout=a.timeout + 60)
    tools, results = [], []
    for line in p.stdout.splitlines():
        try:
            e = json.loads(line)
        except ValueError:
            continue
        if e.get("event") == "step_update" and e["step_update"].get("step_type") == "tool":
            tools.append(e["step_update"].get("tool_name"))
        elif e.get("event") == "result":
            results.append(e["result"])
    result = results[-1] if results else {}
    answer = result.get("response") or ""
    m = re.search(r"CHECKS:(.*)", answer)
    missing = [i for i, c in enumerate(codes, 1) if not (m and c in m[1])]
    if m:
        answer = answer[m.end():].lstrip()
    meta = {"model": a.model, "status": result.get("status"), "parts": len(codes), "parts_not_seen": missing,
            "turns": len(results), "tools": tools, "usage": result.get("usage"),
            "seconds": round(time.time() - started, 1), "pack_bytes": Path(a.pack).stat().st_size,
            "error": result.get("error")}
    Path(a.out).write_text(answer)
    Path(a.out + ".meta.json").write_text(json.dumps(meta, ensure_ascii=False, indent=1))
    print(json.dumps(meta, ensure_ascii=False))
    if not answer.strip() or meta["status"] != "SUCCESS" or missing or tools or len(results) != len(msgs):
        sys.exit("run failed: " + (meta["error"] or p.stderr[-500:] or "see meta: parts not seen, tool use or missing turns"))


if __name__ == "__main__":
    main()
