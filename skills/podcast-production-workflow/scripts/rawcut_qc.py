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
    ids = [f['id'] for f in data['flags']]
    if 'cold_open' in master['identity']:
        ids.append('cold_open_boundary')
    required({'tail','seams'} <= set(ids) and len(ids) == len(set(ids)), 'missing or duplicate flags')
    return dict(master_sha256=sha(report), delivery_sha256=master['delivery_sha256'],
                qa_flags_sha256=sha(flags), reviewer='', decisions=[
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
