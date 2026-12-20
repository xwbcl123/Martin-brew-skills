"""Network-free regressions for the rawcut handoff and release review boundary."""
import json
from pathlib import Path
import sys
import tempfile
import unittest
from unittest.mock import patch

import numpy as np

SKILLS = Path(__file__).resolve().parents[2]
for name in ('podcast-production-workflow', 'podcast-final-edit', 'podcast-mastering'):
    sys.path.insert(0, str(SKILLS / name / 'scripts'))
import rawcut as raw
import rawcut_qc as qc
import render_routes as rr
import series_audio as series
from v2 import workflow


class RawcutTests(unittest.TestCase):
    def setUp(self):
        td = tempfile.TemporaryDirectory()
        self.addCleanup(td.cleanup)
        self.root = Path(td.name)

    def test_exact_minute_threshold_and_contiguous_split(self):
        spans = [(i*400000, i*400000+320000) for i in range(9)]
        self.assertEqual(raw.density(spans)['high_density_minutes'], [])
        spans[-1] = (3200000, 3400000)
        spans += [(3400000, 3450000), (3600000, 3700000)]
        info = raw.density(spans)
        self.assertEqual((info['clips'],info['joins'],info['high_density_minutes']), (11,9,[0]))

    def test_deletion_and_keep_formats(self):
        p = self.root/'cuts.csv'
        p.write_text('\ufeff原片删除起点 30fps,起始帧,终止帧（不含）\n0,0,1\n2,2,4\n')
        expected = [(1600,3200),(6400,8000)]
        self.assertEqual(raw.csv_ranges(p,8000), expected)
        p.write_text('clip_id,src_in,src_out,cut_reason,keep_tag\na,1600,3200,reason,body\nb,6400,8000,reason,body\n')
        self.assertEqual(raw.csv_ranges(p,8000), expected)

    def test_stale_csv_never_drives_geometry(self):
        paths = {k:self.root/k for k in ('raw','project','csv','review','meta')}
        for p in paths.values():
            p.write_text('input')
        paths['csv'].write_text('clip_id,src_in,src_out,cut_reason,keep_tag\na,1,5000,r,body\n')
        cfg = dict(**{k:str(v) for k,v in paths.items()}, sha256={k:rr.sha(v) for k,v in paths.items()},
                   obs=dict(evidence='matrix',roles=['h','l','r'],streams=[1,2]),listening='unavailable',qa_flags=[])
        req = self.root/'request'
        out = self.root/'out'
        with patch.object(raw,'scan',return_value=dict(decoded_samples=10000,both_clipped_unrecovered=[])), \
             patch.object(raw,'geometry',return_value=({'summary':dict(timeline_samples=5000)},[(100,5100)])), \
             patch.object(raw.subprocess,'check_output',return_value=b'{"streams":[{"time_base":"1/48000","duration_ts":10000,"start_pts":0}]}'):
            req.write_text(json.dumps(cfg))
            with self.assertRaisesRegex(ValueError,'CSV differs'):
                raw.build(req,out,True)
            self.assertFalse(out.exists())
            cfg['conflict_policy']='wfp_after_review'
            req.write_text(json.dumps(cfg))
            raw.build(req,out,True)
            self.assertEqual(qc.read(out/'shared.json')['cuts'][0]['end_sample'],100)
            ids = [row['id'] for row in qc.read(out/'qa_flags.json')['flags']]
            self.assertIn('csv_conflict',ids)
            self.assertIn('listening',ids)

    def test_fixed_fades_never_leak_deleted_samples_or_shorten(self):
        spans = [(i*3000, i*3000+2200) for i in range(200)]
        x = np.zeros((600000,1),dtype='<f4')
        x[:] = 9
        for i,(a,b) in enumerate(spans):
            x[a:b] = (-1)**i
        for n in (720,960,1920):
            p = self.root/str(n)
            r = rr.render_float(x,spans,n,p,True)
            y = np.fromfile(p,dtype='<f4').reshape(-1,1)
            self.assertEqual(r['frames'],440000)
            self.assertLessEqual(np.max(abs(y)),1)
            self.assertLess(np.max(abs(np.diff(y[:,0]))),0.005)
            m = rr.fixed_mapping(spans,n)
            self.assertEqual(rr.verify_retained(x,y,m)['non_transition_frames_compared'],440000-199*n)

    def test_reject_invalid_fade_or_nominal_report(self):
        with self.assertRaisesRegex(ValueError,'nominal'):
            rr.geometry(dict(source={},clips=[]))
        for n in (0,719,1922):
            with self.assertRaisesRegex(ValueError,'fixed fade'):
                rr.geometry(dict(source_total_samples=48000,sample_rate_hz=48000,fade_mode='fixed',crossfade_samples=n))

    def test_hook_bounds_approval_and_binding(self):
        h = dict(approved=True,quality='pass',reviewer='test',evidence='fixture',
                 start_sample=0,end_sample=720000,body_sha256='body')
        for change in (dict(approved=False),dict(quality='poor'),dict(end_sample=719999),
                       dict(end_sample=1200001),dict(body_sha256='changed'),dict(evidence='')):
            with self.assertRaises(ValueError):
                series.approved_hook({**h,**change},'body',1500000)
        self.assertEqual(series.approved_hook(h,'body',1500000),(0,720000))
        self.assertIsNone(series.approved_hook(None,'body',1500000))

    def test_qa_is_bound_to_flags_delivery_and_master(self):
        d = self.root
        audio,flags,edl,mix,report,receipt = [d/n for n in
            ('a','qa_flags.json','shared.json','mix.json','report.json','review')]
        audio.write_bytes(b'fixture')
        edl.write_text('{}')
        mix.write_text('{}')
        raw.save(flags,dict(flags=[dict(id=k) for k in ('tail','seams','density')],edl_sha256=qc.sha(edl)))
        binding = dict(qa_flags_path=str(flags),qa_flags_sha256=qc.sha(flags),
                       manifest_path=str(mix),manifest_sha256=qc.sha(mix))
        raw.save(report,dict(qc_status='pass',checks={'sample_accounting':True},
                            delivery_sha256=qc.sha(audio),identity=dict(mix=binding,cold_open={})))
        (d/'report.sha256').write_text(qc.sha(report))
        r = qc.template(report,audio)
        r['reviewer']='fixture'
        self.assertEqual(len(r['decisions']),4)
        raw.save(receipt,r)
        with self.assertRaisesRegex(ValueError,'unresolved'):
            qc.check(report,audio,receipt)
        for row in r['decisions']:
            row.update(status='resolved',listened=True,evidence='test-only')
        receipt.write_text(json.dumps(r))
        self.assertFalse(qc.check(report,audio,receipt)['publish_authorized'])
        audio.write_bytes(b'changed')
        with self.assertRaisesRegex(ValueError,'wrong delivery'):
            qc.check(report,audio,receipt)

    def test_legacy_recovery_cannot_relabel_a_rawcut_mix(self):
        audio,report = self.root/'audio',self.root/'report.json'
        audio.write_bytes(b'fixture')
        request = dict(contract_version='2.0',source_kind='raw_recording',package_root=str(self.root),
                       entry_stage='enrichment',target_stage='enrichment',
                       inputs=dict(audio=str(audio),content=str(report),transcript=str(audio),
                                   legacy_master_report=str(report)))
        for mix in (None, {'qa_flags_sha256':'test'}):
            report.write_text(json.dumps(dict(qc_status='pass',delivery_sha256=qc.sha(audio),
                identity=dict(mix=mix,audio_sha256='original'))))
            (self.root/'report.sha256').write_text(qc.sha(report))
            if mix is None:
                self.assertEqual(workflow.plan(request)['stages'],['enrichment'])
            else:
                with self.assertRaisesRegex(ValueError,'legacy fallback'):
                    workflow.plan(request)

    def test_v2_rawcut_routes_and_review_stop(self):
        p = self.root/'input.json'
        p.write_text('{}')
        request = dict(contract_version='2.0',source_kind='raw_recording',package_root=str(self.root),
                       entry_stage='final_edit',target_stage='delivery',inputs=dict(rawcut=str(p),series_profile=str(p)))
        steps = workflow.plan(request)['steps']
        old = Path(steps[0]['output_dir'])
        old.mkdir(parents=True)
        (old/'stage-report.json').write_text('preserve')
        with self.assertRaisesRegex(ValueError,'existing rawcut checkpoint'):
            workflow.build(request)
        self.assertEqual((old/'stage-report.json').read_text(),'preserve')
        self.assertIn('rawcut',steps[0]['command'])
        self.assertIn('--mix-manifest',steps[1]['command'])
        self.assertIn('--series-profile',steps[1]['command'])
        self.assertIsNone(steps[2]['command'])
        with self.assertRaisesRegex(ValueError,'stop at delivery'):
            workflow.plan({**request,'target_stage':'publish'})


if __name__ == '__main__':
    unittest.main()
