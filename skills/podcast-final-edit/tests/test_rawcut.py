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

    def test_revision_preserves_source_and_rejects_stale_or_unrelated_edits(self):
        def cuts(a,b,c):
            return [dict(start_sample=x,end_sample=y) for x,y in
                    [(0,1000),(a,30000),(50000,b),(80000,c)]]
        base = dict(cuts=cuts(16000,60000,90000), tracks=[dict(id='speaker')],
                    source_total_samples=120000, sample_rate_hz=48000, fade_mode='fixed',
                    crossfade_samples=960, input_hashes={'project':'a'})
        original, edited = self.root/'base', self.root/'edit'
        raw.save(original,base)
        candidate = dict(base,cuts=cuts(17600,58400,86800))
        raw.save(edited,candidate)
        binding = dict(base_sha256=qc.sha(original),edl='edit',sha256=qc.sha(edited),reason='restore words')
        result, report = raw.bind_revision(base,binding,self.root,120000)
        self.assertFalse(report['derived_edl_matches_wfp'])
        self.assertEqual([x['cumulative_samples'] for x in report['changes']], [1600,3200,6400])
        self.assertEqual(report['delta_samples'],6400)
        self.assertEqual(qc.read(original),base)
        self.assertEqual(result,candidate)
        for key in ('base_sha256','sha256','reason'):
            with self.assertRaises(ValueError):
                raw.bind_revision(base,dict(binding,**{key:''}),self.root,120000)
        for bad in (base, dict(candidate,input_hashes={}), dict(candidate,crossfade_samples=720),
                    dict(candidate,cuts=cuts(31000,58400,86800)), dict(candidate,cuts=[])):
            edited.write_text(json.dumps(bad))
            with self.assertRaises(ValueError):
                raw.bind_revision(base,dict(binding,sha256=qc.sha(edited)),self.root,120000)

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
        raw.save(edl, dict(sample_rate_hz=48000, source_total_samples=96000, fade_mode='fixed',
                           cuts=[dict(start_sample=32000, end_sample=48000)]))
        mix.write_text('{}')
        raw.save(flags,dict(flags=[dict(id=k) for k in ('tail','seams','density')],edl_sha256=qc.sha(edl),
                            density=dict(body_samples=80000, join_samples=[32000], high_density_minutes=[])))
        binding = dict(samples=80000,qa_flags_path=str(flags),qa_flags_sha256=qc.sha(flags),
                       manifest_path=str(mix),manifest_sha256=qc.sha(mix))
        raw.save(report,dict(qc_status='pass',checks={'sample_accounting':True},
                            delivery_sha256=qc.sha(audio),identity=dict(mix=binding,cold_open={}),
                            sample_accounting_expected=100000,composition_timeline=dict(
                                sample_rate=48000, samples=100000, body_offset_samples=10000,
                                segments=[dict(role='body',start_sample=10000,end_sample=90000)])))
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
        with self.assertRaisesRegex(ValueError,'coverage'):
            qc.check(report,audio,receipt)
        windows = r['queue']['windows']
        self.assertEqual(windows[0]['center_sample'],42000)
        self.assertEqual([w['kind'] for w in windows],['word_boundary','goodbye_and_outro','selected_open_and_intro'])
        r['coverage'] = [dict(start_sample=a,end_sample=b,listened=True,evidence='synthetic fixture')
                         for a,b in ((0,60000),(59000,100000))]
        receipt.write_text(json.dumps(r))
        self.assertFalse(qc.check(report,audio,receipt)['publish_authorized'])
        req = dict(contract_version='2.0',source_kind='raw_recording',package_root=str(d),
                   entry_stage='transcription',target_stage='transcription',inputs=dict(audio=str(audio)))
        with self.assertRaisesRegex(ValueError,'rawcut QA'):
            workflow.plan(req)
        req['inputs'].update(master_report=str(report),qa_receipt=str(receipt))
        self.assertIn('qa_receipt', workflow.plan(req)['steps'][0]['required_inputs'])
        for bad in (dict(start_sample=60001),dict(end_sample=99999),dict(listened=False),dict(evidence='')):
            with self.assertRaises(ValueError):
                qc.verify_coverage([r['coverage'][0],dict(r['coverage'][1],**bad)],100000)
        windows.pop()
        receipt.write_text(json.dumps(r))
        with self.assertRaisesRegex(ValueError,'risk queue'):
            workflow.plan(req)
        audio.write_bytes(b'changed')
        with self.assertRaisesRegex(ValueError,'wrong delivery'):
            qc.check(report,audio,receipt)

    def test_repaired_dense_and_short_context_are_review_hints_only(self):
        cuts = [dict(start_sample=i*60000+24000,end_sample=(i+1)*60000) for i in range(9)]
        edl = dict(cuts=cuts,sample_rate_hz=48000,fade_mode='fixed',source_total_samples=564000)
        density = raw.density([(i*60000,i*60000+24000) for i in range(10)])
        flags = dict(lineage=dict(changes=[dict(cut_index=3)]),density=density,edl_sha256='fixture')
        master = dict(identity=dict(mix=dict(samples=240000)),delivery_sha256='audio',
                      sample_accounting_expected=260000,composition_timeline=dict(
                          sample_rate=48000,samples=260000,body_offset_samples=10000,
                          segments=[dict(role='body',start_sample=10000,end_sample=250000)]))
        windows = qc.listening_queue(master,flags,edl)['windows']
        self.assertEqual(len(windows),11)
        self.assertEqual(windows[3]['risks'],['possible_clipped_word','repaired','short_context','dense'])
        self.assertEqual(windows[-2]['kind'],'dense_minute')
        self.assertEqual(windows[-1]['end_sample'],260000)
        self.assertFalse(any('listened' in w for w in windows))
        edl['cuts'][1]['end_sample'] += 1
        with self.assertRaisesRegex(ValueError,'stale EDL'):
            qc.listening_queue(master,flags,edl)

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
        planned = workflow.plan(request)
        self.assertTrue(planned['outputs']['listening_template'].endswith('/listening-open.json'))
        steps = planned['steps']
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
        with self.assertRaisesRegex(ValueError,'stop at delivery'):
            workflow.plan({**request,'target_stage':'transcription'})


if __name__ == '__main__':
    unittest.main()
