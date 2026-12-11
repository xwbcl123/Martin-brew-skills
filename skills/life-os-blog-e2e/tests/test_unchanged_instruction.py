"""No-op editorial instruction binding; synthetic gateways and local Git only."""
import copy
import json
from unittest import mock

from test_blog_e2e import Base, be, git, write, SLUG

TEXT = '本篇文字预检不通过项可以忽略。'
DIM = 'Anti-AI 质量'


class TestUnchangedInstruction(Base):
    def setUp(self):
        super().setUp()
        self.rid = self.e.to_enhance()
        run = self.e.state(self.rid)
        self.article = self.e.blogs / run['article']['path']
        result, self.ctx = self.e.stage(self.rid, 'visuals', self.article.read_text())
        self.assertEqual(result[0], 0, result)
        self.digest = self.e.approve(self.rid)
        self.before = self.e.state(self.rid)
        self.base = self.before['revision']
        self.rd = self.e.tmp / 'state/runs' / self.rid
        self.record = self.rd / 'editorial-acceptance-v1.json'
        self.original_article = self.article.read_bytes()
        self.original_head = git(self.e.blogs, 'rev-parse', 'HEAD')
        self.original_approvals = (self.rd / 'approvals.json').read_bytes()
        self.e.say(70, self.digest, text=TEXT)
        self.report = {
            'file': str(self.article), 'stage': 'publish', 'checked_at': '2026-10-26 12:00:00',
            'passed': False, 'failed_dimensions': [DIM],
            'dimensions': {name: {'passed': name != DIM, 'issues': ['synthetic lexical warning'] if name == DIM else [], 'warnings': []}
                           for name in sorted(be.EDITORIAL_DIMENSIONS)},
            'anti_ai_checklist': [{'item': 'synthetic lexical check', 'passed': False}],
        }
        original = self.e.fake_run
        def runner(argv, **kwargs):
            if any(str(a).endswith('publish_preflight.py') for a in argv):
                return 2, json.dumps(self.report, ensure_ascii=False), ''
            return original(argv, **kwargs)
        be.run_cmd = runner

    def bind(self, mid=70, base=None):
        return self.e.cli('revise', *self.e.origin(mid), '--run', self.rid,
                          '--stage', 'visuals', '--file', str(self.article),
                          '--context-id', self.ctx['context_id'], '--base-revision', str(self.base if base is None else base),
                          '--text', TEXT)

    def accept(self):
        return self.e.cli('accept-editorial', '--run', self.rid, '--digest', self.digest,
                          '--session-id', 's1', '--message-id', '70')

    def test_approved_unchanged_article_bind_accept_validate_publish(self):
        self.assertEqual(self.accept()[1]['error'], 'editorial_event_not_bound_to_revision')
        code, result = self.bind()
        self.assertEqual((code, result['status']), (0, 'unchanged_instruction_bound'), result)
        current = self.e.state(self.rid)
        self.assertEqual(current['revision'], self.base)
        self.assertEqual(current['article'], self.before['article'])
        self.assertEqual(current['frozen'], self.before['frozen'])
        self.assertEqual(self.article.read_bytes(), self.original_article)
        self.assertEqual(git(self.e.blogs, 'rev-parse', 'HEAD'), self.original_head)
        self.assertEqual((self.rd / 'approvals.json').read_bytes(), self.original_approvals)
        self.assertEqual(current['stages']['visuals'][-1]['instruction']['message_id'], '70')
        self.assertEqual(self.e.cli('validate', '--run', self.rid)[0], 2)
        self.assertEqual(self.accept()[0], 0)
        self.assertEqual(self.e.cli('validate', '--run', self.rid)[0], 0)
        validation = self.e.state(self.rid)['validation']
        self.assertFalse(validation['passed'])
        self.assertTrue(validation['effective_passed'])
        original = json.loads((self.rd / json.loads(self.record.read_text())['original_raw']['path']).read_text())
        self.assertEqual(original['rc'], 2)
        self.assertFalse(original['report']['passed'])
        code, result = self.e.cli('publish', '--run', self.rid, '--publish')
        self.assertEqual(code, 0, result)
        self.assertEqual(self.e.pushes, 1)
        self.assertEqual(json.loads((self.rd / 'approvals.json').read_text())[0]['uses'], 1)

    def test_repeated_direct_event_is_idempotent(self):
        self.assertEqual(self.bind()[0], 0)
        before = (self.rd / 'run.json').read_bytes()
        self.assertEqual(self.bind()[1]['status'], 'duplicate_event')
        self.assertEqual((self.rd / 'run.json').read_bytes(), before)
        self.assertEqual(self.accept()[0], 0)
        self.assertEqual(self.accept()[1]['status'], 'already_accepted_editorial')

    def test_metadata_binding_never_grants_publication(self):
        write(self.rd / 'approvals.json', '[]')  # declared isolated fixture only
        self.assertEqual(self.bind()[0], 0)
        self.assertEqual(self.accept()[0], 0)
        self.assertEqual(self.e.cli('publish', '--run', self.rid, '--publish')[1]['error'], 'approval_missing_or_stale')
        self.assertEqual(self.e.pushes, 0)

    def test_noop_without_instruction_preserves_original_behavior(self):
        before = (self.rd / 'run.json').read_bytes()
        code, result = self.e.cli('record-stage', '--run', self.rid, '--stage', 'visuals',
                                 '--file', str(self.article), '--context-id', self.ctx['context_id'])
        self.assertEqual((code, result['status']), (0, 'unchanged'))
        self.assertEqual((self.rd / 'run.json').read_bytes(), before)

    def test_stale_base_rejected_without_approval_or_run_change(self):
        before = (self.rd / 'run.json').read_bytes()
        self.assertEqual(self.bind(base=self.base - 1)[1]['error'], 'unchanged_instruction_scope_mismatch')
        self.assertEqual((self.rd / 'run.json').read_bytes(), before)
        self.assertEqual((self.rd / 'approvals.json').read_bytes(), self.original_approvals)

    def test_scope_mutations_and_old_instruction_cannot_be_rebound(self):
        changes = [
            lambda r: r.update(revision=self.base + 1),
            lambda r: r['article'].update(stage='enhance'),
            lambda r: r['stages']['visuals'][-1].update(stale=True),
            lambda r: r.update(frozen=None),
            lambda r: r.update(published={'done': True}),
            lambda r: r['stages']['visuals'][-1].update(instruction={'input': 1, 'message_id': 'old'}),
            lambda r: r['frozen'].update(digest='0' * 64),
            lambda r: r['frozen']['body']['target'].update(branch='other'),
        ]
        for index, change in enumerate(changes):
            with self.subTest(index=index):
                run = copy.deepcopy(self.before)
                change(run)
                write(self.rd / 'run.json', json.dumps(run))
                before = (self.rd / 'run.json').read_bytes()
                self.assertEqual(self.bind(mid=80 + index)[0], 2)
                self.assertEqual((self.rd / 'run.json').read_bytes(), before)
                self.assertEqual((self.rd / 'approvals.json').read_bytes(), self.original_approvals)
        write(self.rd / 'run.json', json.dumps(self.before))

    def test_asset_drift_blocks_unchanged_instruction_binding(self):
        write(self.e.blogs / '50-assets/img/posts' / SLUG / 'panda.webp', b'changed')
        self.assertEqual(self.bind()[1]['error'], 'unchanged_instruction_frozen_changed')
        self.assertEqual((self.rd / 'approvals.json').read_bytes(), self.original_approvals)

    def test_existing_acceptance_or_publish_journal_is_immutable(self):
        for name, error in [('editorial-acceptance-v1.json', 'editorial_acceptance_already_bound'),
                            ('publish.json', 'unchanged_instruction_scope_mismatch')]:
            with self.subTest(name=name):
                path = self.rd / name
                write(path, '{}')
                self.assertEqual(self.bind()[1]['error'], error)
                self.assertEqual(path.read_text(), '{}')
                path.unlink()
        self.assertEqual((self.rd / 'approvals.json').read_bytes(), self.original_approvals)

    def test_gateway_and_grammar_still_rechecked_after_binding(self):
        self.assertEqual(self.bind()[0], 0)
        original = self.e.gw[('s1', '70')]
        for mutation in [{'sender_id': '999'}, {'kind': 'quoted'}, {'forwarded': True},
                         {'text': '不要忽略文字预检不通过项。'}, {'text': '本篇文字预检不通过项可以忽略。但是我不同意。'}]:
            with self.subTest(mutation=mutation):
                self.e.gw[('s1', '70')] = {**original, **mutation}
                self.assertEqual(self.accept()[0], 3)
                self.assertFalse(self.record.exists())
        self.e.gw[('s1', '70')] = original
        self.assertEqual(self.accept()[0], 0)

    def test_other_technical_failure_still_blocks(self):
        self.assertEqual(self.bind()[0], 0)
        self.report['failed_dimensions'].append('结构与格式')
        self.report['dimensions']['结构与格式'] = {'passed': False, 'issues': ['synthetic technical issue'], 'warnings': []}
        self.assertEqual(self.accept()[0], 2)
        self.assertFalse(self.record.exists())
        self.assertEqual(self.e.cli('validate', '--run', self.rid)[0], 2)
        self.assertEqual(self.e.pushes, 0)
