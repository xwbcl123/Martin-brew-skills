"""Separate authenticated editorial binding with an existing revision instruction.

All gateways, validators, repositories and approvals are isolated test fixtures.
"""
import copy
import json
from test_unchanged_instruction import TestUnchangedInstruction, TEXT, DIM
from test_blog_e2e import write, git, SLUG


class TestExistingInstructionRepair(TestUnchangedInstruction):
    def existing(self):
        run = self.e.state(self.rid)
        run['stages']['visuals'][-1]['instruction'] = {'input': 123, 'message_id': 'original'}
        write(self.rd / 'run.json', json.dumps(run))
        self.previous = copy.deepcopy(run['stages']['visuals'][-1]['instruction'])

    def bind_separate(self, mid=70, base=None, text=TEXT, session='s1'):
        return self.e.cli('revise', *self.e.origin(mid), '--run', self.rid,
                          '--stage', 'visuals', '--file', str(self.article),
                          '--context-id', self.ctx['context_id'], '--base-revision', str(self.base if base is None else base),
                          '--session-id', session, '--text', text)

    def test_existing_instruction_full_acceptance_preserves_approval(self):
        self.existing()
        approvals = json.loads(self.original_approvals)
        self.assertEqual(approvals[0]['state'], 'valid')
        self.assertEqual(approvals[0]['uses'], 0)
        self.assertEqual(approvals[0]['digest'], self.digest)
        code, result = self.bind_separate()
        self.assertEqual((code, result['status']), (0, 'unchanged_editorial_instruction_bound'), result)
        self.assertFalse(result['grants_publish'])
        cur = self.e.state(self.rid)
        self.assertEqual(cur['stages']['visuals'][-1]['instruction'], self.previous)
        self.assertEqual(cur['revision'], self.base)
        self.assertEqual(cur['article'], self.before['article'])
        self.assertEqual(cur['frozen'], self.before['frozen'])
        self.assertEqual(self.article.read_bytes(), self.original_article)
        self.assertEqual(git(self.e.blogs, 'rev-parse', 'HEAD'), self.original_head)
        self.assertEqual((self.rd / 'approvals.json').read_bytes(), self.original_approvals)
        self.assertEqual(self.accept()[0], 0)
        self.assertEqual(self.e.cli('validate', '--run', self.rid)[0], 0)
        self.assertFalse(self.e.state(self.rid)['validation']['passed'])
        self.assertTrue(self.e.state(self.rid)['validation']['effective_passed'])
        self.assertEqual(self.e.state(self.rid)['stages']['visuals'][-1]['instruction'], self.previous)
        self.assertEqual((self.rd / 'approvals.json').read_bytes(), self.original_approvals)
        self.assertEqual(self.e.pushes, 0)
        self.assertEqual(self.bind_separate()[1]['status'], 'duplicate_event')
        self.assertEqual(self.accept()[1]['status'], 'already_accepted_editorial')

    def test_existing_no_approval_granted(self):
        self.existing()
        write(self.rd / 'approvals.json', '[]')
        self.assertEqual(self.bind_separate()[0], 0)
        self.assertEqual(self.accept()[0], 0)
        self.assertEqual(self.e.cli('publish', '--run', self.rid, '--publish')[1]['error'], 'approval_missing_or_stale')
        self.assertEqual(self.e.pushes, 0)

    def test_gateway_authentication_and_input_identity(self):
        self.existing()
        original = self.e.gw[('s1', '70')]
        for mutation in [{'sender_id': '999'}, {'chat_id':'wrong'}, {'thread_id':'wrong'},
                         {'kind':'quoted'}, {'forwarded':True}, {'quote':'text'},
                         {'text':'“本篇文字预检不通过项可以忽略。”'},
                         {'text':'不要忽略文字预检不通过项。'}, {'text':'不同意'}]:
            with self.subTest(mutation=mutation):
                self.e.gw[('s1', '70')] = {**original, **mutation}
                self.assertNotEqual(self.bind_separate()[0], 0)
                self.assertNotIn('editorial_instruction', self.e.state(self.rid))
        self.e.gw[('s1', '70')] = original
        self.assertNotEqual(self.bind_separate(text='本篇文字预检不通过项可以忽略！')[0], 0)
        self.assertNotEqual(self.bind_separate(session='unknown')[0], 0)
        self.assertEqual(self.e.state(self.rid)['stages']['visuals'][-1]['instruction'], self.previous)

    def test_stale_scope_assets_and_second_event_refused(self):
        self.existing()
        self.assertNotEqual(self.bind_separate(base=self.base-1)[0], 0)
        asset = self.e.blogs / '50-assets/img/posts' / SLUG / 'panda.webp'
        saved = asset.read_bytes()
        write(asset, b'changed')
        self.assertNotEqual(self.bind_separate()[0], 0)
        write(asset, saved)
        self.assertEqual(self.bind_separate()[0], 0)
        self.e.say(71, self.digest, text=TEXT)
        self.assertEqual(self.bind_separate(mid=71)[1]['error'], 'editorial_instruction_already_bound')
        self.assertEqual(self.e.state(self.rid)['stages']['visuals'][-1]['instruction'], self.previous)
        self.assertEqual((self.rd / 'approvals.json').read_bytes(), self.original_approvals)

    def test_event_and_binding_scope_rechecked_on_acceptance(self):
        self.existing()
        self.assertEqual(self.bind_separate()[0], 0)
        original = self.e.gw[('s1', '70')]
        self.e.gw[('s1', '70')] = {**original, 'forwarded': True}
        self.assertNotEqual(self.accept()[0], 0)
        self.e.gw[('s1', '70')] = original
        run = self.e.state(self.rid)
        run['editorial_instruction']['revision'] += 1
        write(self.rd / 'run.json', json.dumps(run))
        self.assertNotEqual(self.accept()[0], 0)
        self.assertFalse(self.record.exists())

    def test_session_option_only_supports_existing_unchanged_instruction(self):
        self.assertEqual(self.bind_separate()[1]['error'], 'editorial_binding_requires_unchanged_instruction')
        self.existing()
        self.article.write_bytes(self.original_article + b'\n')
        self.assertEqual(self.bind_separate()[1]['error'], 'editorial_binding_requires_unchanged_instruction')
        self.assertEqual(self.e.state(self.rid)['revision'], self.base)
        self.assertEqual((self.rd / 'approvals.json').read_bytes(), self.original_approvals)

    def test_technical_failure_not_waived(self):
        self.existing()
        self.assertEqual(self.bind_separate()[0], 0)
        self.report['failed_dimensions'].append('结构与格式')
        self.report['dimensions']['结构与格式'] = {'passed': False, 'issues': ['issue'], 'warnings': []}
        self.assertNotEqual(self.accept()[0], 0)
        self.assertFalse(self.record.exists())
