#!/usr/bin/env python3
"""Hash-bound series bookends and explicit, synchronized channel matrices."""
import hashlib
import json
import math
from pathlib import Path
import subprocess
import tempfile

RATE = 48000

def sha(path):
    h = hashlib.sha256()
    with Path(path).open('rb') as f:
        for block in iter(lambda: f.read(8 * 1024 * 1024), b''):
            h.update(block)
    return h.hexdigest()

def run(argv):
    return subprocess.run(list(map(str, argv)), capture_output=True, check=True, text=True)

def observe(path, stream=0):
    if type(stream) is not int or stream < 0:
        raise ValueError('invalid audio stream index')
    s = json.loads(run(['ffprobe', '-v', 'error', '-select_streams', f'a:{stream}',
                       '-show_streams', '-of', 'json', path]).stdout)['streams'][0]
    channels = int(s['channels'])
    with tempfile.TemporaryFile() as f:
        subprocess.run(['ffmpeg', '-v', 'error', '-i', str(path), '-map', f'0:a:{stream}',
                        '-c:a', 'pcm_s32le', '-f', 's32le', '-'], stdout=f,
                       stderr=subprocess.PIPE, check=True)
        frames = f.tell() // (4 * channels)
    return dict(sample_rate=int(s['sample_rate']), samples=frames, channels=channels)

def relative_asset(profile, value):
    p = Path(value)
    if p.is_absolute() or '..' in p.parts:
        raise ValueError('series asset must be a bounded relative path')
    resolved = (profile.parent / p).resolve()
    if not resolved.is_relative_to(profile.parent.resolve()):
        raise ValueError('series asset escapes profile directory')
    return resolved

def load_series(path):
    path = Path(path).resolve()
    data = json.loads(path.read_text())
    if data.get('schema_version') != '1.0' or not data.get('series_id'):
        raise ValueError('invalid series profile')
    if data.get('intro_required') is not True or data.get('outro_required') is not True:
        raise ValueError('series mastering requires both intro and outro')
    assets = {}
    for role in ('intro', 'outro'):
        entry = data[role]
        asset = relative_asset(path, entry['path'])
        if sha(asset) != entry['sha256']:
            raise ValueError(role + ' asset hash mismatch')
        info = observe(asset)
        if info['sample_rate'] != RATE or info['channels'] != 2:
            raise ValueError(role + ' must be 48 kHz stereo')
        if info['samples'] != entry['samples'] or entry['sample_rate'] != RATE:
            raise ValueError(role + ' observed sample count mismatch')
        if not 3 * RATE <= info['samples'] <= 5 * RATE:
            raise ValueError(role + ' must last 3-5 seconds')
        gain = entry.get('gain_db', 0)
        if not isinstance(gain, (int, float)) or not math.isfinite(gain):
            raise ValueError('invalid music gain')
        assets[role] = dict(path=str(asset), sha256=entry['sha256'], gain_db=gain, **info)
    return dict(profile_path=str(path), profile_sha256=sha(path),
                series_id=data['series_id'], assets=assets)

def load_mix(path):
    path = Path(path).resolve()
    data = json.loads(path.read_text())
    if data.get('schema_version') != '1.0' or not data.get('tracks'):
        raise ValueError('invalid mix manifest')
    tracks = []
    for entry in data['tracks']:
        source = Path(entry['path'])
        source = source.resolve() if source.is_absolute() else (path.parent / source).resolve()
        if sha(source) != entry['sha256']:
            raise ValueError('mix input hash mismatch')
        stream = entry.get('audio_stream', 0)
        info = observe(source, stream)
        matrix = entry['matrix']
        if len(matrix) != 2 or any(len(row) != info['channels'] for row in matrix):
            raise ValueError('matrix must map observed input channels to stereo')
        if any(not isinstance(x, (float, int)) or not math.isfinite(x)
               for row in matrix for x in row):
            raise ValueError('non-finite matrix coefficient')
        if info['sample_rate'] != RATE:
            raise ValueError('mix tracks must share the 48 kHz sample clock')
        if tracks and info['samples'] != tracks[0]['samples']:
            raise ValueError('mix tracks have unequal decoded sample counts')
        tracks.append(dict(path=str(source), sha256=entry['sha256'], audio_stream=stream,
                           matrix=matrix, role=entry.get('role', 'unspecified'), **info))
    if not any(x for track in tracks for row in track['matrix'] for x in row):
        raise ValueError('mix matrix is entirely muted')
    result = dict(manifest_path=str(path), manifest_sha256=sha(path), tracks=tracks,
                  sample_rate=RATE, samples=tracks[0]['samples'])
    if 'qa_flags_sha256' in data:
        flags = path.with_name('qa_flags.json')
        if sha(flags) != data['qa_flags_sha256']:
            raise ValueError('rawcut QA file changed')
        result.update(qa_flags_sha256=sha(flags), qa_flags_path=str(flags))
    return result

def render_mix(mix, output):
    argv = ['ffmpeg', '-v', 'error', '-nostdin', '-n']
    filters = []
    for i, track in enumerate(mix['tracks']):
        argv += ['-i', track['path']]
        rows = ['c%d=' % j + '+'.join(f'{float(v)}*c{k}' for k, v in enumerate(row))
                for j, row in enumerate(track['matrix'])]
        filters.append(f"[{i}:a:{track['audio_stream']}]aformat=sample_fmts=fltp,pan=stereo|" + '|'.join(rows) + f'[t{i}]')
    labels = ''.join(f'[t{i}]' for i in range(len(mix['tracks'])))
    filters.append(labels + f"amix=inputs={len(mix['tracks'])}:duration=longest:normalize=0[out]")
    run(argv + ['-filter_complex', ';'.join(filters), '-map', '[out]', '-c:a', 'pcm_f32le', output])
    if observe(output)['samples'] != mix['samples']:
        raise ValueError('mixed sample accounting mismatch')

def approved_hook(hook, body_hash, samples):
    if hook is None:
        return None
    if hook.get('approved') is not True or hook.get('quality') != 'pass':
        raise ValueError('unapproved/low-quality cold open; omit it or obtain a reviewed selection')
    if hook.get('body_sha256') != body_hash:
        raise ValueError('cold open refers to a different body')
    start, end = hook['start_sample'], hook['end_sample']
    if (type(start) is not int or type(end) is not int or not 0 <= start < end <= samples
            or not 15 * RATE <= end - start <= 25 * RATE):
        raise ValueError('cold open must be 15–25 seconds within this body')
    if not all(isinstance(hook.get(k), str) and hook[k].strip() for k in ('reviewer','evidence')):
        raise ValueError('cold open needs actual listening and selection evidence')
    return start, end


def compose(body, series, output, hook=None):
    info = observe(body)
    if info['sample_rate'] != RATE:
        raise ValueError('series body must be 48 kHz; resample explicitly before composition')
    intro, outro = (series['assets'][role] for role in ('intro', 'outro'))
    filters = (f"[0:a:0]aformat=sample_fmts=fltp,volume={intro['gain_db']}dB:precision=double[i];"
               '[1:a:0]aformat=sample_fmts=fltp:channel_layouts=stereo[b];'
               f"[2:a:0]aformat=sample_fmts=fltp,volume={outro['gain_db']}dB:precision=double[o];"
               '[i][b][o]concat=n=3:v=0:a=1[out]')
    span = approved_hook(hook, sha(body), info['samples']) if hook is not None else None
    extra = 0
    if span:
        start, end = span
        extra = end - start
        # The excerpt is repeated intentionally. Leave all body samples in place.
        filters = filters.replace('[b];', '[st];[st]asplit=2[b][excerpt];'
            f'[excerpt]atrim=start_sample={start}:end_sample={end},asetpts=PTS-STARTPTS,'
            f'afade=t=in:ss=0:ns=960,afade=t=out:ss={extra-960}:ns=960[h];')
        filters = filters.replace('[i][b][o]concat=n=3', '[h][i][b][o]concat=n=4')
    run(['ffmpeg', '-v', 'error', '-nostdin', '-n', '-i', intro['path'], '-i', body,
         '-i', outro['path'], '-filter_complex', filters, '-map', '[out]',
         '-ar', RATE, '-c:a', 'pcm_f32le', output])
    expected = extra + intro['samples'] + info['samples'] + outro['samples']
    if observe(output)['samples'] != expected:
        raise ValueError('composed sample accounting mismatch')
    timeline = dict(sample_rate=RATE, samples=expected, body_offset_samples=intro['samples'] + extra,
                segments=[dict(role='intro', start_sample=0, end_sample=intro['samples']),
                          dict(role='body', start_sample=intro['samples'],
                               end_sample=intro['samples'] + info['samples']),
                          dict(role='outro', start_sample=intro['samples'] + info['samples'],
                               end_sample=expected)],
                overlap_samples=0, mapping_kind='concatenation-with-slope-one-body',
                final_asr_required=True, final_chapters_required=True)

    if extra:
        for seg in timeline['segments']:
            seg['start_sample'] += extra
            if seg['role'] != 'outro':
                seg['end_sample'] += extra
        timeline['segments'].insert(0, dict(role='cold_open', start_sample=0, end_sample=extra,
            body_start_sample=start, body_end_sample=end, edge_fade_samples=960))
    return timeline


def recheck(contract):
    if not contract:
        return
    if 'qa_flags_path' in contract and sha(contract['qa_flags_path']) != contract['qa_flags_sha256']:
        raise ValueError('rawcut QA file changed during mastering')
    for key in ('profile_path', 'manifest_path'):
        if key in contract and sha(contract[key]) != contract[key.replace('_path', '_sha256')]:
            raise ValueError('configuration changed during rendering')
    entries = contract.get('tracks', list(contract.get('assets', {}).values()))
    for entry in entries:
        if sha(entry['path']) != entry['sha256']:
            raise ValueError('audio asset changed during rendering')
