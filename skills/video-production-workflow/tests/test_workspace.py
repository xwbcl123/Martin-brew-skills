from datetime import datetime, timedelta, timezone
from pathlib import Path
from tempfile import mkdtemp
import sys
sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts"))
from workspace import init, reviewable

def test_workspace():
    root = Path(mkdtemp()).resolve()
    rd = init(root, "test", "r1")
    (rd / "keep").write_text("ok")
    assert rd == init(root, "test", "r1")
    assert (rd / "keep").read_text() == "ok"
    assert init(root, "test", "r2") != rd
    assert init(root, "test", "r1", film="bonus") != rd
    (root / "alias").symlink_to(rd)
    for project in ("alias", "../outside", "/abs", ""):
        try:
            init(root, project, "r2")
        except ValueError:
            continue
        raise AssertionError(project)

def test_cache():
    now = datetime.now(timezone.utc)
    item = dict(kind="rebuildable-cache", references=[], sha256="a"*64,
                current_sha256="a"*64, replay_sha256="a"*64,
                released_at=(now-timedelta(days=38)).isoformat(),
                accepted_at=(now-timedelta(days=30)).isoformat(),
                graph_complete=True, inputs_retained=True, release_verified=True,
                scope_verified=True, no_writers=True, path_verified=True, unshared=True)
    assert reviewable(item, now)
    assert not reviewable(item, now-timedelta(seconds=1))
    for key in item:
        assert not reviewable({k:v for k,v in item.items() if k != key}, now)
    for key, val in (("kind","master"),("kind","source"),("references",["other"]),
                     ("replay_sha256","b"*64),("accepted_at","unknown"),("unshared",False)):
        assert not reviewable(dict(item, **{key:val}), now)


import hashlib
import json
import os
import subprocess
import wave
from workspace import resolve_asset, verify_receipt, cache_candidate, managed_identity
import pytest


def asset(roots, role, path, owner="video"):
    p = roots[owner] / path
    return dict(root=owner, path=path, bytes=p.stat().st_size, role=role,
                sha256=hashlib.sha256(p.read_bytes()).hexdigest())


def fixture(tmp_path):
    roots = {"video": tmp_path/"studio", "podcast": tmp_path/"audio"}
    for p in roots.values():
        p.mkdir()
    with wave.open(str(roots["podcast"]/"source.wav"), "wb") as wav:
        wav.setparams((1, 2, 8000, 0, "NONE", ""))
        wav.writeframes(b"\x11\x00"*8000)
    for name in ("lock","subtitles","acceptance","seal"):
        (roots["video"]/name).write_text(name)
    source = asset(roots, "podcast-source", "source.wav", "podcast")
    def render(out):
        subprocess.run(["ffmpeg","-v","error","-nostdin","-f","lavfi","-i",
                        "color=c=blue:s=160x90:d=1:r=12","-i",str(resolve_asset(roots,source)),
                        "-threads","1","-c:v","libx264","-c:a","aac","-shortest",str(out)],check=True)
    render(roots["video"]/"main.mp4")
    rows = [asset(roots, s, s) for s in ("lock","subtitles","acceptance","seal")]
    rows += [asset(roots, s, "main.mp4") for s in ("master","playback")]
    when = (datetime.now(timezone.utc)-timedelta(days=40)).isoformat()
    receipt = dict(schema="workspace-receipt/1",project="p",episode="one",film="main",
                   run="r1",revision="v1",audience="private",destination="fixture",
                   external_id="test-only",released_at=when,accepted_at=when,kind="podcast",
                   assets=rows+[source])
    return roots, receipt, render


def test_fresh_restore_podcast(tmp_path):
    roots, rec, render = fixture(tmp_path)
    text = json.dumps(rec)
    assert str(tmp_path) not in text
    for key in roots:
        new = tmp_path / ("fresh-" + key)
        roots[key].rename(new)
        roots[key] = new
    files = verify_receipt(roots, json.loads(text))
    assert files[-1].samefile(roots["podcast"]/"source.wav")
    assert not any(p.is_symlink() for p in tmp_path.rglob("*"))
    assert not list(roots["video"].rglob("*.wav"))
    render(tmp_path/"again.mp4")
    assert (tmp_path/"again.mp4").read_bytes() == files[-2].read_bytes()
    with pytest.raises(ValueError):
        verify_receipt(roots, dict(rec,assets=rec["assets"][:-1]))
    with pytest.raises(ValueError):
        resolve_asset(roots,dict(rec["assets"][-1],root="video"))
    for key in ("audience","external_id","revision"):
        with pytest.raises(ValueError):
            verify_receipt(roots,dict(rec,**{key:""}))
    for bad in (dict(rec,project="../test"), dict(rec,kind="")):
        with pytest.raises(ValueError):
            verify_receipt(roots,bad)
    with pytest.raises(ValueError):
        verify_receipt(dict(roots,podcast=roots["video"]),rec)
    (roots["video"]/"seal").write_text("drift")
    with pytest.raises(ValueError):
        verify_receipt(roots,rec)


def test_two_releases(tmp_path):
    roots, one, _ = fixture(tmp_path)
    shared = roots["video"]/"cache"
    shared.write_bytes(b"shared clip")
    row = asset(roots,"cache","cache")
    one["assets"].append(row)
    two = json.loads(json.dumps(dict(one,film="bonus",external_id="second")))
    now = datetime.now(timezone.utc)
    item = dict(row,kind="rebuildable-cache",references=[],inputs_retained=True,
                graph_complete=True,release_verified=True,scope_verified=True,
                no_writers=True,path_verified=True,unshared=True,
                replay_sha256=row["sha256"],current_sha256=row["sha256"],
                released_at=one["released_at"],accepted_at=one["accepted_at"])
    item.update({k:one[k] for k in ("project","episode","film","run","revision","destination","external_id")})
    item["release_kind"] = one["kind"]
    assert not cache_candidate(item,now,roots,[one,two])
    (roots["video"]/"replacement").write_bytes(b"new clip")
    one["assets"][-1] = asset(roots,"cache","replacement")
    assert verify_receipt(roots,two)[-1].samefile(shared)
    assert not cache_candidate(item,now,roots,[one,two])
    assert not cache_candidate(item,now,roots,[])
    assert cache_candidate(item,now,roots,[one])
    assert not cache_candidate(item,now,roots,[dict(one,accepted_at=now.isoformat())])
    assert not cache_candidate(item,now,roots,[dict(one,revision="other")])
    assert not cache_candidate(item,now,roots,[one,one])
    other = roots["video"]/"other"
    other.write_bytes(shared.read_bytes())
    two["assets"][-1] = asset(roots,"cache","other")
    assert not cache_candidate(item,now,roots,[one,two])
    alias = roots["video"]/"alias"
    alias.hardlink_to(shared)
    assert not cache_candidate(item,now,roots,[one])
    assert shared.stat().st_ino == alias.stat().st_ino
    for p in ("../cache","/outside","x//y","./cache"):
        with pytest.raises(ValueError):
            resolve_asset(roots,dict(row,path=p))


def test_managed_and_legacy(tmp_path):
    root = tmp_path.resolve()
    runner = Path(__file__).resolve().parents[1]/"scripts"/"run.py"
    old = root/"legacy"
    old.mkdir()
    assert managed_identity(old) == {}
    rd = init(root,"work","r1")
    key = managed_identity(rd)["episode_key"]
    assert managed_identity(init(root,"work","r2"))["episode_key"] == key
    for path in (old,rd):
        subprocess.run([sys.executable,str(runner),"status","--run-dir",str(path)],check=True)
    (rd/"workflow_run.json").write_text('{"episode_key":"other"}')
    with pytest.raises(ValueError):
        managed_identity(rd)
    assert subprocess.run([sys.executable,str(runner),"status","--run-dir",str(rd)]).returncode != 0
    other = init(root,"work","r3")
    f = other/"workspace-id.json"
    f.rename(other/"renamed")
    f.symlink_to("renamed")
    with pytest.raises(ValueError):
        managed_identity(other)
