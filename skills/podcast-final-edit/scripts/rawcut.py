"""Adapt a verified, delete-only WFP to the shared renderer. Local review only."""
import argparse
import csv
import hashlib
import json
import re
import subprocess
import sys
from pathlib import Path
from urllib.parse import unquote
from types import SimpleNamespace
import numpy as np
import render_routes as routes

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / 'podcast-production-workflow/scripts'))
import wfp_extract_edl as wfp
RATE = 48000
sha = routes.sha


def save(path, data):
    with path.open('x') as out:
        json.dump(data, out, ensure_ascii=False, indent=2, allow_nan=False)
        out.write('\n')


def require(test, error):
    if not test:
        raise ValueError(error)


def scan(raw, obs, temp=None):
    """Two absolute stream indices. Compare both PCM24 residuals before using either."""
    indices = obs['streams']
    require(len(indices) == 2 and all(type(i) is int for i in indices) and
            len(set(indices)) == 2, 'two distinct absolute OBS stream indices required')
    probe = json.loads(subprocess.check_output(
        ['ffprobe', '-v', 'error', '-show_streams', '-of', 'json', str(raw)]))
    streams = {s['index']: s for s in probe['streams']}
    for i in indices:
        s = streams.get(i, {})
        require(s.get('codec_name') in ('alac', 'pcm_s24le') and
                int(s.get('bits_per_raw_sample', 0)) == 24 and
                s['channels'] == 2 and int(s['sample_rate']) == RATE and
                int(s.get('start_pts', -1)) == 0,
                f'OBS stream {i} must be zero-origin stereo PCM24/ALAC 48k; inspect ffprobe')
    require(obs['layout'] in ('common_plus_pair', 'dual_mono_plus_pair'), 'unsupported OBS layout')
    names = obs['roles']
    require(len(names) == len(set(names)) == 3 and all(re.fullmatch(r'[A-Za-z0-9_-]+', n)
            for n in names), 'bind three distinct role IDs in host, left, right order')
    count = recovered = unequal = 0
    both = []
    peak = np.zeros(3)
    processes = []
    files = []
    try:
        for i in indices:
            processes.append(subprocess.Popen(
                ['ffmpeg', '-xerror', '-nostdin', '-v', 'error', '-i', str(raw), '-map',
                 f'0:{i}', '-c:a', 'pcm_s32le', '-f', 's32le', '-'], stdout=subprocess.PIPE))
        if temp:
            files = [(temp / (n + '.f32')).open('xb') for n in names]
        while True:
            buf = [p.stdout.read(8 * 131072) for p in processes]
            require(len(buf[0]) == len(buf[1]) and len(buf[0]) % 8 == 0,
                    'OBS streams differ in decoded length')
            if not buf[0]:
                break
            a, b = [np.frombuffer(v, '<i4').reshape(-1, 2).astype(np.int64) >> 8 for v in buf]
            unequal += int(np.count_nonzero(a[:, 0] != a[:, 1]))
            residual = a - b if obs['layout'] == 'common_plus_pair' else a
            clipped = np.abs(a) >= 8388607
            clean = ~clipped.any(axis=1)
            bad = clean & (residual[:, 0] != residual[:, 1])
            require(not np.any(bad), f'OBS layout conflicts with declared matrix near frame {count}; verify microphone routing')
            use_right = clipped[:, 0] & ~clipped[:, 1]
            recovered += int(use_right.sum())
            both.extend((count + np.flatnonzero(clipped.all(axis=1))).tolist())
            require(len(both) <= 4800, 'extensive two-channel saturation; source repair required')
            host = np.where(use_right, residual[:, 1], residual[:, 0])
            data = np.column_stack((host, b)).astype('<f4') / np.float32(8388608)
            peak = np.maximum(peak, np.max(np.abs(data), axis=0))
            for file, col in zip(files, data.T):
                file.write(col.tobytes())
            count += len(data)
        require(all(p.wait() == 0 for p in processes), 'FFmpeg stream decode failed')
    finally:
        for file in files:
            file.close()
        for p in processes:
            p.stdout.close()
            if p.poll() is None:
                p.terminate()
            p.wait()
    require(count and min(peak) > 0, 'empty/silent role; verify source and streams')
    require(obs['layout'] != 'common_plus_pair' or unequal, 'stereo mix witness missing')
    return dict(decoded_samples=count, clean_residual_mismatches=0,
                first_track_lr_unequal=unequal, right_recoveries=recovered,
                both_clipped_unrecovered=both, peaks=peak.tolist(), isolation_claimed=False)


def decode_obs(edl, temp):
    tracks = edl['tracks']
    require([t['id'] for t in tracks] == edl['obs']['roles'] and
            len({(t['path'], t['sha256']) for t in tracks}) == 1, 'OBS track identity mismatch')
    source = Path(tracks[0]['path'])
    require(sha(source) == tracks[0]['sha256'], 'source hash mismatch')
    proof = scan(source, edl['obs'], temp)
    require(proof['decoded_samples'] == edl['source_total_samples'], 'decoded clock drift')
    return [(t, np.memmap(temp / (t['id'] + '.f32'), dtype='<f4', mode='r',
             shape=(proof['decoded_samples'], 1)), {}) for t in tracks], proof


def csv_ranges(path, video_end):
    with path.open(encoding='utf-8-sig', newline='') as f:
        rows = list(csv.DictReader(f))
    require(rows, 'empty cut CSV')
    if 'clip_id' in rows[0]:
        require(len({r['clip_id'] for r in rows}) == len(rows) and
                all(all(r[k].strip() for k in ('clip_id', 'cut_reason', 'keep_tag')) for r in rows),
                'invalid or duplicate rawcut CSV metadata')
        return [(int(r['src_in']), int(r['src_out'])) for r in rows]
    require('原片删除起点 30fps' in rows[0], 'unknown CSV format; expected 48k keeps or 30fps deletions')
    kept = []
    cursor = 0
    for row in rows:
        a, b = [1600 * int(row[k]) for k in ('起始帧', '终止帧（不含）')]
        require(cursor <= a < b <= video_end, 'invalid 30fps deletion order/range')
        if a > cursor:
            kept.append((cursor, a))
        cursor = b
    if cursor < video_end:
        kept.append((cursor, video_end))
    return kept


def geometry(project, raw, total):
    blob, digest = wfp.load_archive(project, wfp.LIMITS)
    members = wfp.read_json_members(blob, wfp.LIMITS)
    args = SimpleNamespace(track_index=None, timeline_id=None, timeline_member=None,
                           sample_rate=RATE, source_total_samples=total)
    nominal = wfp.build_report(project, digest, members, args)
    name = unquote(nominal['source']['filename'])
    if name.startswith('file://'):
        name = '/' + name[7:].lstrip('/')
    require(Path(name).resolve() == raw.resolve(), 'WFP source differs from bound raw path; relink a new revision')
    sel = nominal['selection']
    tl = members[sel['timeline_member']][0]['timelineInfos'][sel['timeline_index']]
    video = [tr['clipList'] for tr in tl['trackInfos'] if tr['trackType'] == 1 and tr.get('clipList')]
    audio = tl['trackInfos'][sel['track_index']]['clipList']
    keys = ('inPoint', 'outPoint', 'tlBegin', 'tlEnd', 'filename', 'sourceUuid')
    require(len(video) == 1 and len(video[0]) == len(audio), 'require one linked video lane matching the audio')
    for i, (a, v) in enumerate(zip(audio, video[0])):
        wfp.check_speed(v, f'video clip {i}')
        require(all(a[k] == v[k] for k in keys), f'video/audio mismatch at clip {i}; inspect Filmora edits')
    ranges = [(c['source_start_sample'], c['source_end_sample_exclusive']) for c in nominal['clips']]
    return nominal, ranges


def density(ranges):
    joins = []
    n = 0
    for i, (a, b) in enumerate(ranges):
        if i and ranges[i-1][1] != a:
            joins.append(n)
        n += b - a
    minutes = {}
    for j in joins:
        m = j // (60 * RATE)
        minutes[m] = minutes.get(m, 0) + 1
    return dict(clips=len(ranges), joins=len(joins), body_samples=n, join_samples=joins,
                joins_per_minute=len(joins) * 60 * RATE / n,
                high_density_minutes=[m for m, k in minutes.items() if k > 8],
                counts_by_minute=minutes)

def bind_revision(base, revision, directory, video_end):
    """Only boundary repairs on the same approved deletion inventory are supported."""
    original = (json.dumps(base, ensure_ascii=False, indent=2, allow_nan=False) + '\n').encode()
    digest = hashlib.sha256(original).hexdigest()
    report = dict(wfp_edl_sha256=digest, derived_edl_matches_wfp=True, changes=[], delta_samples=0)
    if revision is None:
        return base, report
    require(isinstance(revision, dict) and set(revision) == {'base_sha256', 'edl', 'sha256', 'reason'}
            and isinstance(revision['reason'], str) and revision['reason'].strip(),
            'revision requires base_sha256, edl, sha256 and reason')
    require(digest == revision['base_sha256'], 'stale WFP base EDL')
    payload = (directory / revision['edl']).read_bytes()
    require(hashlib.sha256(payload).hexdigest() == revision['sha256'], 'stale revised EDL')
    candidate = json.loads(payload)
    before, after = base['cuts'], candidate['cuts']
    require({**candidate, 'cuts': before} == base and isinstance(after, list)
            and len(after) == len(before), 'only existing deletion boundaries may change')
    spans, _, _, samples = routes.geometry(candidate)
    require(spans[-1][1] <= video_end, 'revised timeline exceeds video')
    for i, (old, new) in enumerate(zip(before, after)):
        require(set(old) == set(new), 'unexpected deletion fields')
        if old == new:
            continue
        a, b = old['start_sample'], old['end_sample']
        x, y = new['start_sample'], new['end_sample']
        require(max(a, x) < min(b, y) and (a == 0) == (x == 0)
                and (b == base['source_total_samples']) == (y == base['source_total_samples']),
                'repair must preserve deletion identity and edge trims')
        delta = (b - a) - (y - x)
        report['delta_samples'] += delta
        report['changes'].append(dict(cut_index=i, before=[a,b], after=[x,y],
                                      delta_samples=delta, cumulative_samples=report['delta_samples']))
    require(report['changes'] and samples == routes.geometry(base)[3] + report['delta_samples'],
            'empty or inconsistent repair')
    report.update(derived_edl_matches_wfp=False, revision_sha256=revision['sha256'],
                  reason=revision['reason'])
    return candidate, report


def build(request, out, audit=False):
    cfg = json.loads(request.read_text())
    inputs = {k: (request.parent / cfg[k]).resolve() for k in ('raw', 'project', 'csv', 'review', 'meta')}
    hashes = {k: sha(p) for k, p in inputs.items()}
    require(hashes == cfg['sha256'], 'input digest changed; inspect revisions and rebind all five files')
    for key in ('review', 'meta'):
        require(inputs[key].read_text().strip(), 'empty ' + key)
    raw, obs = inputs['raw'], cfg['obs']
    require(obs['evidence'].strip(), 'document role mapping and any metadata corrections')
    require(cfg['listening'] in ('native', 'human', 'unavailable'), 'declare actual listening capability')
    proof = scan(raw, obs)
    total = proof['decoded_samples']
    nominal, ranges = geometry(inputs['project'], raw, total)
    video = json.loads(subprocess.check_output(['ffprobe', '-v', 'error', '-select_streams',
        'v:0', '-show_streams', '-of', 'json', str(raw)]))['streams'][0]
    from fractions import Fraction
    video_end = round(Fraction(video['time_base']) * int(video['duration_ts']) * RATE)
    require(video.get('start_pts') == 0 and video_end >= ranges[-1][1], 'source video origin/end conflict')
    if '原片删除起点 30fps' in inputs['csv'].read_text(encoding='utf-8-sig').splitlines()[0]:
        require(video['avg_frame_rate'] == video['r_frame_rate'] == '30/1' and
                int(video['nb_frames']) * 1600 == video_end, 'legacy deletion CSV requires CFR 30')
    matches = csv_ranges(inputs['csv'], video_end) == ranges
    require(matches or cfg.get('conflict_policy') == 'wfp_after_review',
            'CSV differs from WFP; inspect revision and explicitly choose wfp_after_review, never overwrite WFP')
    info = density(ranges)
    require(info['body_samples'] == nominal['summary']['timeline_samples'], 'A/V timeline drift')
    cuts = []
    cursor = 0
    for a, b in ranges + [(total, total)]:
        if a > cursor:
            cuts.append(dict(start_sample=cursor, end_sample=a))
        cursor = b
    edl = dict(sample_rate_hz=RATE, source_total_samples=total, crossfade_samples=cfg.get('fade_samples', 960),
               fade_mode='fixed', cuts=cuts, obs=obs, input_hashes=hashes,
               tracks=[dict(id=n, path=str(raw), sha256=hashes['raw'], stream_index=i)
                       for n, i in zip(obs['roles'], [obs['streams'][0], obs['streams'][1], obs['streams'][1]])])
    require(routes.geometry(edl)[3] == info['body_samples'], 'renderer clock differs from approved timeline')
    edl, lineage = bind_revision(edl, cfg.get('revision'), request.parent, video_end)
    if not lineage['derived_edl_matches_wfp']:
        require(matches, 'reconcile conflicting CSV before a boundary repair')
        ranges = routes.geometry(edl)[0]
        info = density(ranges)
    flags = {'tail': 'Listen through the complete goodbye, any impact and outro',
             'seams': 'Listen for clicks, clipped phonemes, repeated speech and breath loss'}
    if info['high_density_minutes'] or info['joins_per_minute'] > 8:
        flags['density'] = '过度碎切风险区 · review dense runs at body minutes ' + str(info['high_density_minutes'])
    if lineage['changes']:
        flags['boundary_repair'] = 'Compare repaired words and cumulative offsets against original audio'
    if not matches:
        flags['csv_conflict'] = 'WFP chosen; recheck all changed points, risks and candidate offsets'
    if cfg['listening'] == 'unavailable':
        flags['listening'] = 'No native review; obtain actual audio-capable review'
    for f in cfg['qa_flags']:
        require(f['id'] not in flags and re.fullmatch('[a-z0-9_-]+', f['id']) and f['detail'].strip(),
                'duplicate or invalid qa flag')
        flags[f['id']] = f['detail']
    unsafe = [v for v in proof['both_clipped_unrecovered'] if any(a <= v < b for a,b in ranges)]
    if unsafe:
        flags['clipping'] = f'Unrecoverable dual clipping retained at {unsafe[:10]} ({len(unsafe)} samples)'
    require(all(sha(p) == hashes[k] for k,p in inputs.items()), 'source changed during intake')
    out.mkdir(parents=True, exist_ok=False)
    save(out/'nominal.json', nominal)
    save(out/'shared.json', edl)
    qa = dict(schema_version='1.0', input_hashes=hashes, edl_sha256=sha(out/'shared.json'),
              source_of_truth='revised_edl' if lineage['changes'] else 'wfp',
              input_csv_matches_wfp=matches, lineage=lineage, proof=proof, density=info,
              listening_declared=cfg['listening'], flags=[dict(id=k, detail=v, status='open')
              for k,v in flags.items()], publish_authorized=False)
    save(out/'qa_flags.json', qa)
    if not audit:
        result = routes.run(out/'shared.json', out/'stems')
        require(result['status'] == 'review_required', result.get('error', 'stem render failed'))
        require(result['obs_proof'] == proof, 'source proof changed during render')
        gains = cfg['gains']
        require(len(gains) == 3 and all(type(g) in (float,int) and 0 < g <= 1 for g in gains),
                'explicit three mono gains required')
        mix = dict(schema_version='1.0', qa_flags_sha256=sha(out/'qa_flags.json'),
                   tracks=[dict(path=x['path'], sha256=x['sha256'], role=x['id'], matrix=[[g],[g]])
                           for x,g in zip(result['routes'], gains)])
        save(out/'mix.json', mix)
    print(json.dumps(dict(output=str(out), audit_only=audit, clips=info['clips'], joins=info['joins'],
                     samples=info['body_samples'], input_csv_matches_wfp=matches,
                     edl_sha256=qa['edl_sha256'], lineage=lineage, open_flags=list(flags))))


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument('--request', type=Path, required=True)
    ap.add_argument('--output-dir', type=Path, required=True)
    ap.add_argument('--audit-only', action='store_true')
    a = ap.parse_args(argv)
    try:
        build(a.request.resolve(), a.output_dir.resolve(), a.audit_only)
    except (OSError, KeyError, TypeError, IndexError, ValueError, wfp.Unsupported, subprocess.CalledProcessError) as exc:
        ap.error(f'rawcut: {exc}; verify bindings, layout and clock, use a fresh output directory')


if __name__ == '__main__':
    main()
