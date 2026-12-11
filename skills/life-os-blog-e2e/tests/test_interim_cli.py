"""Real isolated CLI, fixture gateway and disposable local-only Git remote."""
import json
import unittest
from pathlib import Path
import fixture_real_cli as f

VALIDATOR = '''import json,sys
p=sys.argv[sys.argv.index('--doc')+1]
dims=['分类合法性','Front Matter 完整性','结构与格式','资产路径一致性','图片 SEO 质量','Anti-AI 质量']
r={'file':p,'stage':'publish','checked_at':'2026-01-01 00:00:00','passed':False,'failed_dimensions':['Anti-AI 质量'],'dimensions':{n:{'passed':n!='Anti-AI 质量','issues':['文字模式命中'] if n=='Anti-AI 质量' else [],'warnings':[]} for n in dims},'anti_ai_checklist':[{'item':'避免机械句式','passed':False}]}
print(json.dumps(r,ensure_ascii=False)); sys.exit(2)
'''

class InterimCLI(unittest.TestCase):
    def setUp(self):
        self.e=f.V2E2E('runTest'); self.e.setUp(); self.addCleanup(self.e.doCleanups)
        f.write(self.e.blogs/'00-admin/scripts/publish_preflight.py', VALIDATOR)
        self.rid,fr=self.e.prepare(); self.digest=fr['digest']
        self.event={'session_id':'s1','message_id':'900','sender_id':f.USER,'chat_id':f.CHAT,'thread_id':f.THREAD,'kind':'direct','text':f'批准发布 {self.rid} {self.digest} 并接受本篇文字预检不通过项。'}
        self.set_event(self.event)
        self.dir=self.e.state/'runs'/self.rid
    def set_event(self,event): f.write(self.e.event_file,json.dumps(event,ensure_ascii=False))
    def confirm(self):
        return self.e.cli('approve-with-editorial','--run',self.rid,'--digest',self.digest,'--session-id','s1','--message-id','900')
    def test_real_cli_native_hexo_publishes_only_local_bare_remote(self):
        before=f.git(self.e.remote,'rev-parse','master')
        code,out=self.confirm(); self.assertEqual(code,0,out)
        self.assertEqual(self.confirm()[0],0)
        code,out=self.e.cli('validate','--run',self.rid); self.assertEqual(code,0,out)
        self.assertFalse(out['passed']); self.assertTrue(out['effective_passed'])
        code,out=self.e.cli('publish','--run',self.rid,'--publish'); self.assertEqual(code,0,out)
        self.assertNotEqual(before,f.git(self.e.remote,'rev-parse','master'))
        self.assertEqual(f.git(self.e.remote,'rev-parse','master'),f.git(self.e.repo,'rev-parse','HEAD'))
        run=json.loads((self.dir/'run.json').read_text()); self.assertFalse(run['validation']['passed']); self.assertTrue(run['validation']['effective_passed'])
    def test_exact_event_and_scope_fail_closed_before_writes(self):
        baseline={p.relative_to(self.dir):p.read_bytes() for p in self.dir.rglob('*') if p.is_file()}
        for change in [{'sender_id':'99'},{'chat_id':'bad'},{'thread_id':'bad'},{'kind':'forwarded'},{'synthetic':True},{'quoted_text':'x'}, {'text':self.event['text']+'x'}, {'text':self.event['text'].replace(self.digest,self.digest[:12])},{'text':self.event['text'].replace('批准发布','不要批准发布')}]:
            with self.subTest(change=change):
                self.set_event({**self.event,**change}); self.assertNotEqual(self.confirm()[0],0)
                self.assertEqual(baseline,{p.relative_to(self.dir):p.read_bytes() for p in self.dir.rglob('*') if p.is_file()})
        self.set_event(self.event)
        asset=self.e.blogs/'50-assets/img/posts'/f.SLUG/'panda.png'; asset.write_bytes(b'changed')
        self.assertNotEqual(self.confirm()[0],0)
        self.assertEqual(baseline,{p.relative_to(self.dir):p.read_bytes() for p in self.dir.rglob('*') if p.is_file()})
    def test_interrupted_pending_and_tampered_gateway_are_closed(self):
        self.assertEqual(self.confirm()[0],0)
        approval=self.dir/'approvals.json'; saved=approval.read_bytes(); approval.unlink()
        code,out=self.e.cli('validate','--run',self.rid); self.assertNotEqual(code,0,out)
        self.assertEqual(self.confirm()[0],0)
        old, new = json.loads(saved)[0], json.loads(approval.read_bytes())[0]
        old.pop('created_at'); new.pop('created_at'); self.assertEqual(old,new)
        self.set_event({**self.event,'sender_id':'99'})
        self.assertNotEqual(self.e.cli('validate','--run',self.rid)[0],0)
        self.assertNotEqual(self.e.cli('publish','--run',self.rid,'--publish')[0],0)
    def test_technical_failure_and_existing_journal_refused(self):
        f.write(self.e.blogs/'00-admin/scripts/publish_preflight.py', VALIDATOR.replace("'failed_dimensions':['Anti-AI 质量']", "'failed_dimensions':['Anti-AI 质量','结构与格式']"))
        before={p.relative_to(self.dir):p.read_bytes() for p in self.dir.rglob('*') if p.is_file()}
        self.assertNotEqual(self.confirm()[0],0)
        self.assertEqual(before,{p.relative_to(self.dir):p.read_bytes() for p in self.dir.rglob('*') if p.is_file()})
        f.write(self.dir/'publish.json','{}')
        self.assertNotEqual(self.confirm()[0],0)

    def test_existing_ordinary_grammar_is_not_broadened(self):
        args=('approve','--run',self.rid,'--digest',self.digest,'--session-id','s1','--message-id','900')
        self.assertNotEqual(self.e.cli(*args)[0],0)
        self.set_event({**self.event,'text':f'批准发布 {self.rid} {self.digest}'})
        self.assertEqual(self.e.cli(*args)[0],0)
        self.assertNotEqual(self.e.cli('validate','--run',self.rid)[0],0)

    def test_report_drift_after_acceptance_blocks_publish(self):
        self.assertEqual(self.confirm()[0],0)
        before=f.git(self.e.remote,'rev-parse','master')
        f.write(self.e.blogs/'00-admin/scripts/publish_preflight.py', VALIDATOR.replace('文字模式命中','不同的问题'))
        self.assertNotEqual(self.e.cli('validate','--run',self.rid)[0],0)
        self.assertNotEqual(self.e.cli('publish','--run',self.rid,'--publish')[0],0)
        self.assertEqual(before,f.git(self.e.remote,'rev-parse','master'))
