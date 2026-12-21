"""Final audio review gate. No command here performs an external mutation."""
import argparse
import hashlib
import json
from pathlib import Path


def sha(path):
    with Path(path).open('rb') as f:
        return hashlib.file_digest(f, 'sha256').hexdigest()


def read(path):
    return json.loads(Path(path).read_text())


def required(condition, reason):
    if not condition:
        raise ValueError('rawcut QA: ' + reason)


def listening_queue(master, data, edl):
    """Map risk windows to delivery samples. No inference about actual speech or review."""
    timeline = master['composition_timeline']
    rate, total = timeline['sample_rate'], timeline['samples']
    offset = timeline['body_offset_samples']
    info = data['density']
    length = info['body_samples']
    required(rate == edl['sample_rate_hz'] == 48000 and edl['fade_mode'] == 'fixed'
             and total == master['sample_accounting_expected'] and 0 <= offset < offset + length <= total
             and length == master['identity']['mix']['samples'], 'delivery or body clock mismatch')
    bodies = [s for s in timeline['segments'] if s['role'] == 'body']
    required(len(bodies) == 1 and bodies[0]['start_sample'] == offset
             and bodies[0]['end_sample'] == offset + length, 'body mapping mismatch')
    windows = []
    def add(kind, start, end, **details):
        windows.append(dict(kind=kind, start_sample=max(0,start), end_sample=min(total,end), **details))

    removed = 0
    joins = []
    source = edl['source_total_samples']
    changed = {row['cut_index'] for row in data.get('lineage', {}).get('changes', [])}
    previous_end = 0
    for i, cut in enumerate(edl['cuts']):
        a,b = cut['start_sample'],cut['end_sample']
        if a and b < source:
            pos = offset + a - removed
            next_start = edl['cuts'][i+1]['start_sample'] if i+1 < len(edl['cuts']) else source
            risks = ['possible_clipped_word']
            if i in changed:
                risks.append('repaired')
            if min(a-previous_end, next_start-b) < rate:
                risks.append('short_context')
            if (pos-offset)//(60*rate) in info['high_density_minutes']:
                risks.append('dense')
            add('word_boundary', pos-2*rate, pos+2*rate, join_index=len(joins),
                cut_index=i, center_sample=pos, source_edges=[a,b], risks=risks)
            joins.append(pos-offset)
        previous_end = b
        removed += b-a
    required(source-removed == length and joins == info['join_samples'], 'stale EDL join positions')
    for m in info['high_density_minutes']:
        add('dense_minute', offset+m*60*rate, offset+min(length,(m+1)*60*rate))
    add('goodbye_and_outro', max(offset, offset+length-10*rate), total)
    if 'cold_open' in master['identity']:
        add('selected_open_and_intro', 0, offset+2*rate)
    return dict(delivery_sha256=master['delivery_sha256'], edl_sha256=data['edl_sha256'],
                sample_rate=rate, samples=total, windows=windows)


def verify_coverage(rows, total):
    required(isinstance(rows, list) and rows, 'missing listening coverage')
    cursor = 0
    for row in rows:
        a,b = row['start_sample'],row['end_sample']
        required(type(a) is int and type(b) is int and 0 <= a <= cursor < b <= total,
                 'listening gap, duplicate or invalid range')
        required(row.get('listened') is True and isinstance(row.get('evidence'), str)
                 and row['evidence'].strip(), 'missing window evidence')
        cursor = b
    required(cursor == total, 'incomplete listening coverage')


def template(report, audio):
    report = Path(report)
    master = read(report)
    required(sha(report) == report.with_name('report.sha256').read_text().strip(),
             'master report changed')
    required(master['qc_status'] == 'pass' and all(master['checks'].values()), 'master QC failed')
    required(sha(audio) == master['delivery_sha256'], 'wrong delivery audio or stale master')
    mix = master['identity']['mix']
    required(mix and mix.get('qa_flags_sha256'), 'master missing rawcut lineage')
    flags = Path(mix['qa_flags_path'])
    required(sha(flags) == mix['qa_flags_sha256'], 'flag inventory changed')
    data = read(flags)
    required(sha(flags.with_name('shared.json')) == data['edl_sha256'], 'EDL changed')
    required(sha(mix['manifest_path']) == mix['manifest_sha256'], 'mix changed')
    queue = listening_queue(master, data, read(flags.with_name('shared.json')))
    ids = [f['id'] for f in data['flags']]
    if 'cold_open' in master['identity']:
        ids.append('cold_open_boundary')
    required({'tail','seams'} <= set(ids) and len(ids) == len(set(ids)), 'missing or duplicate flags')
    return dict(master_sha256=sha(report), delivery_sha256=master['delivery_sha256'],
                qa_flags_sha256=sha(flags), reviewer='', queue=queue, coverage=[], decisions=[
                    dict(id=k, status='open', listened=False, evidence='') for k in ids])


def check(report, audio, receipt):
    expected = template(report, audio)
    required(receipt, 'unresolved flags: ' + ', '.join(d['id'] for d in expected['decisions']))
    r = read(receipt)
    for k in ('master_sha256','delivery_sha256','qa_flags_sha256'):
        required(r[k] == expected[k], 'stale ' + k)
    required(isinstance(r['reviewer'], str) and r['reviewer'].strip(), 'reviewer required')
    pending = {d['id'] for d in expected['decisions']}
    for row in r['decisions']:
        key = row['id']
        required(key in pending, 'unknown/duplicate decision ' + key)
        required(row['status'] in ('resolved','accepted_after_listening') and
                 row['listened'] is True and isinstance(row['evidence'], str) and row['evidence'].strip(),
                 'unresolved or missing listening evidence: ' + key)
        pending.remove(key)
    required(not pending, 'unreviewed: ' + ', '.join(sorted(pending)))
    required(r.get('queue') == expected['queue'], 'stale or edited risk queue')
    verify_coverage(r.get('coverage'), expected['queue']['samples'])
    return dict(qa_status='review_record_verified', publish_authorized=False,
                receipt_sha256=sha(receipt), delivery_sha256=expected['delivery_sha256'])


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--master-report', required=True, type=Path)
    parser.add_argument('--audio', required=True, type=Path)
    choice = parser.add_mutually_exclusive_group(required=True)
    choice.add_argument('--template', type=Path)
    choice.add_argument('--receipt', type=Path)
    a = parser.parse_args()
    try:
        if a.template:
            data = template(a.master_report, a.audio)
            with a.template.open('x') as out:
                json.dump(data, out, ensure_ascii=False, indent=2)
        else:
            print(json.dumps(check(a.master_report, a.audio, a.receipt)))
    except (OSError, KeyError, TypeError, ValueError) as e:
        parser.error(str(e))


if __name__ == '__main__':
    main()
