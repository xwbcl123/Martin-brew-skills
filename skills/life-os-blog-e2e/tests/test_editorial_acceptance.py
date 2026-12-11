"""Article-scoped acceptance: fake authoritative gateway, real isolated Git, no services.
Run with the unchanged original suite. Fake report fixtures are explicitly synthetic.
"""
import copy
import json
import os
import shutil
import subprocess
import sys
from pathlib import Path
from unittest import mock

from test_blog_e2e import Base, ARTICLE, SLUG, CHAT, THREAD, USER, be, write, git

TEXT = ('挺好的。文字预检不通过项可以忽略。然后建议增加一个appendix，'
        '就是feynman的历史作业网站：https://history.feynmanxie.cc/, '
        '并顺便介绍一下这个网站的逻辑和视频，算是本博客的一个扩展阅读。')
DIM = 'Anti-AI 质量'


class TestEditorialAcceptance(Base):
    def setUp(self):
        super().setUp()
        self.rid = self.e.to_enhance()
        # Bind a genuine revise operation to a new article revision in the synthetic environment.
        run = self.e.state(self.rid)
        _, ctx = self.e.cli('stage-context', '--run', self.rid, '--stage', 'enhance')
        self.article = self.e.blogs / run['article']['path']
        write(self.article, ARTICLE + '\n附录：项目扩展阅读。\n')
        code, out = self.e.cli('revise', *self.e.origin(70), '--run', self.rid, '--stage', 'enhance',
                               '--file', str(self.article), '--context-id', ctx['context_id'],
                               '--base-revision', str(run['article']['rev']), '--text', TEXT)
        self.assertEqual(code, 0, out)
        code, fr = self.e.cli('freeze', '--run', self.rid)
        self.assertEqual(code, 0, fr)
        self.digest = fr['digest']
        self.e.say(70, self.digest, text=TEXT)
        self.record = self.e.tmp / 'state/runs' / self.rid / 'editorial-acceptance-v1.json'
        self.report = {
            'file': str(self.article), 'stage': 'publish', 'checked_at': '2026-10-25 12:00:00',
            'passed': False, 'failed_dimensions': [DIM],
            'dimensions': {name: {'passed': name != DIM, 'issues': ['文字模式命中'] if name == DIM else [], 'warnings': []}
                           for name in sorted(be.EDITORIAL_DIMENSIONS)},
            'anti_ai_checklist': [{'item': '避免机械句式', 'passed': False}],
        }
        self.rc, self.err, self.stdout = 2, '', None
        original = self.e.fake_run
        def run_cmd(argv, **kw):
            if any(str(a).endswith('publish_preflight.py') for a in argv):
                self.e.calls.append(list(argv))
                return self.rc, self.stdout if self.stdout is not None else json.dumps(self.report, ensure_ascii=False), self.err
            return original(argv, **kw)
        be.run_cmd = run_cmd

    def accept(self, **over):
        vals = {'run': self.rid, 'digest': self.digest, 'session-id': 's1', 'message-id': '70'}
        vals.update(over)
        args = ['accept-editorial']
        for k, v in vals.items():
            args += ['--' + k, v]
        return self.e.cli(*args)

    def accepted(self):
        code, out = self.accept()
        self.assertEqual((code, out.get('status')), (0, 'accepted_editorial'), out)
        return json.loads(self.record.read_text())

    def validate(self, expected=2):
        code, out = self.e.cli('validate', '--run', self.rid)
        self.assertEqual(code, expected, out)
        return self.e.state(self.rid)['validation']

    def test_valid_acceptance_preserves_raw_failure_and_is_idempotent(self):
        before_run = (self.record.parent / 'run.json').read_bytes()
        before_article = self.article.read_bytes()
        rec = self.accepted()
        first = self.record.read_bytes()
        raw_path = self.record.parent / rec['original_raw']['path']
        raw_bytes = raw_path.read_bytes()
        raw = json.loads(raw_bytes)
        self.assertEqual(raw['rc'], 2)
        self.assertIs(raw['report']['passed'], False)
        self.assertEqual(before_run, (self.record.parent / 'run.json').read_bytes())
        self.assertEqual(before_article, self.article.read_bytes())
        self.assertEqual(self.accept()[1]['status'], 'already_accepted_editorial')
        self.assertEqual(self.record.read_bytes(), first)
        result = self.validate(0)
        self.assertFalse(result['passed'])
        self.assertTrue(result['effective_passed'])
        self.assertEqual(result['editorial_acceptance']['state'], 'author_accepted')
        self.assertEqual(result['issues'][0]['failed'], [DIM])
        self.assertEqual(raw_path.read_bytes(), raw_bytes)
        self.assertEqual(self.e.cli('validate', '--run', self.rid)[1]['status'], 'author_accepted_editorial')
        self.assertEqual(self.e.cli('status', '--run', self.rid)[1]['approvals'], [])

    def test_missing_exact_publish_approval_remains_blocked(self):
        self.accepted()
        self.assertEqual(self.e.cli('publish', '--run', self.rid, '--publish')[1]['error'], 'approval_missing_or_stale')
        self.e.say(71, self.digest, text='ok了，发布！')
        code, _ = self.e.cli('approve', '--run', self.rid, '--digest', self.digest,
                             '--session-id', 's1', '--message-id', '71')
        self.assertEqual(code, 3)
        self.assertEqual(self.e.pushes, 0)

    def test_exact_publish_approval_still_exercises_build_and_git_guards(self):
        self.accepted()
        self.e.approve(self.rid)
        self.e.build_fail = True
        code, out = self.e.cli('publish', '--run', self.rid, '--publish')
        self.assertEqual(code, 5, out)
        self.assertEqual(self.e.pushes, 0)
        self.e.build_fail = False
        code, out = self.e.cli('publish', '--run', self.rid, '--publish')
        self.assertEqual(code, 0, out)
        self.assertEqual(self.e.pushes, 1)  # fixture local bare remote ONLY
        self.assertFalse(self.e.state(self.rid)['validation']['passed'])

    def test_unaccepted_and_boolean_sidecar_do_not_clear_failure(self):
        self.validate()
        write(self.record.parent / 'editorial-acceptance.json', json.dumps({'author_accepted': True}))
        self.validate()
        write(self.record, json.dumps({'author_accepted': True, 'passed': True, 'effective_passed': True}))
        result = self.validate()
        self.assertFalse(result['effective_passed'])

    def test_gateway_rejects_spoofed_identity_and_non_direct_provenance(self):
        original = self.e.gw[('s1', '70')]
        mutations = [{'sender_id': '999'}, {'chat_id': '-999'}, {'thread_id': '999'},
                     {'session_id': 'other'}, {'message_id': '999'},
                     *({'kind': k} for k in ('forwarded', 'quoted', 'web', 'voice')),
                     {'forward_origin': {'sender_id': USER}}, {'quoted_text': TEXT},
                     {'voice_ref': 'fake.ogg'}, {'synthetic': True}]
        for delta in mutations:
            with self.subTest(delta=delta):
                self.e.gw[('s1', '70')] = {**original, **delta}
                self.assertEqual(self.accept()[0], 3)
                self.assertFalse(self.record.exists())
        self.e.gw[('s1', '70')] = original

    def test_gateway_missing_interface_missing_event_and_caller_identity_flags(self):
        original = self.e.gw.pop(('s1', '70'))
        self.assertEqual(self.accept()[0], 3)
        self.e.gw[('s1', '70')] = original
        cfg = json.loads(self.e.cfg_path.read_text())
        cfg.pop('gateway_events_cmd')
        write(self.e.cfg_path, json.dumps(cfg))
        self.assertEqual(self.accept()[0], 3)
        with self.assertRaises(SystemExit) as caught, mock.patch('sys.stderr'):
            self.e.cli('accept-editorial', '--run', self.rid, '--digest', self.digest,
                       '--session-id', 's1', '--message-id', '70', '--user-id', USER)
        self.assertEqual(caught.exception.code, 2)

    def test_quoted_negative_conditional_and_contradictory_text_rejected(self):
        original = self.e.gw[('s1', '70')]
        texts = ['不要忽略文字预检不通过项。', '文字预检不通过项不可以忽略。',
                 '“文字预检不通过项可以忽略。”', '> 文字预检不通过项可以忽略。',
                 '他说文字预检不通过项可以忽略。', '如果文字预检不通过项可以忽略。',
                 '文字预检不通过项可以忽略。但是不要当成我的接受。',
                 '文字预检不通过项可以忽略。其实我并没有同意。',
                 '文字预检不通过项可以忽略。\n撤回这个意见。', 'ok了，发布！']
        for text in texts:
            with self.subTest(text=text):
                self.e.gw[('s1', '70')] = {**original, 'text': text}
                self.assertEqual(self.accept()[0], 3)
        self.e.gw[('s1', '70')] = original

    def test_event_must_bind_exact_run_and_article_revision(self):
        cfg, store = be.load_config(), be.Store(be.load_config())
        idx = store.index()
        idx['messages'][be.msg_key(cfg, '70')] = 'r-000000000000'
        store.save_index(idx)
        self.assertEqual(self.accept()[0], 3)
        idx['messages'][be.msg_key(cfg, '70')] = self.rid
        store.save_index(idx)
        run = store.load(self.rid)
        run['stages']['enhance'][-1]['instruction']['message_id'] = '69'
        store.save(run)
        self.assertEqual(self.accept()[0], 3)

    def test_wrong_old_digest_and_malformed_digest_rejected(self):
        self.assertEqual(self.accept(digest='0' * 64)[0], 2)
        self.assertEqual(self.accept(digest=self.digest[:12])[1]['error'], 'bad_digest')
        self.assertEqual(self.accept(digest=self.digest.upper())[1]['error'], 'bad_digest')

    def test_article_asset_and_revision_changes_invalidate(self):
        self.accepted()
        old = self.article.read_bytes()
        self.article.write_bytes(old + b'\nchanged\n')
        self.assertFalse(self.validate()['effective_passed'])
        self.article.write_bytes(old)
        asset = self.e.blogs / '50-assets/img/posts' / SLUG / 'panda.webp'
        asset.write_bytes(b'new-image')
        self.assertFalse(self.validate()['effective_passed'])
        asset.write_bytes(b'panda-bytes')
        self.validate(0)
        cfg = be.load_config()
        store = be.Store(cfg)
        run = store.load(self.rid)
        run['revision'] += 1
        store.save(run)
        self.assertFalse(self.validate()['effective_passed'])

    def test_old_acceptance_cannot_be_reused_after_fresh_freeze(self):
        self.accepted()
        self.article.write_text(self.article.read_text() + '\n新的内容。\n')
        self.e.cli('freeze', '--run', self.rid)
        self.assertFalse(self.validate()['effective_passed'])

    def test_copy_to_other_run_or_moved_state_directory_rejected(self):
        self.accepted()
        other = 'r-000000000000'
        shutil.copytree(self.record.parent, self.record.parent.parent / other)
        rp = self.record.parent.parent / other / 'run.json'
        r = json.loads(rp.read_text())
        r['run_id'] = other
        write(rp, json.dumps(r))
        self.assertEqual(self.e.cli('validate', '--run', other)[0], 2)
        moved = self.e.tmp / 'moved-state'
        shutil.copytree(self.e.tmp / 'state', moved)
        cfg = json.loads(self.e.cfg_path.read_text())
        cfg['state_dir'] = str(moved)
        write(self.e.cfg_path, json.dumps(cfg))
        self.assertEqual(self.e.cli('validate', '--run', self.rid)[0], 2)

    def test_all_other_preflight_dimensions_still_block(self):
        self.accepted()
        original = copy.deepcopy(self.report)
        for name in be.EDITORIAL_DIMENSIONS - {DIM}:
            with self.subTest(dimension=name):
                self.report = copy.deepcopy(original)
                self.report['failed_dimensions'].append(name)
                self.report['dimensions'][name]['passed'] = False
                self.report['dimensions'][name]['issues'] = ['technical failure']
                self.assertFalse(self.validate()['effective_passed'])
        self.report = original
        self.validate(0)

    def test_unknown_incomplete_inconsistent_reports_and_exit_codes_fail_closed(self):
        self.accepted()
        original = copy.deepcopy(self.report)
        reports = [None, [], {}, {'passed': False, 'failed_dimensions': [DIM]},
                   {**original, 'unknown': True}, {**original, 'passed': True},
                   {**original, 'stage': 'enhance'}, {**original, 'failed_dimensions': [DIM, 'new unknown check']}]
        for report in reports:
            with self.subTest(report=report):
                self.report = report
                self.assertFalse(self.validate()['effective_passed'])
        self.report = original
        for rc, stdout, err in [(0, None, ''), (99, None, ''), (2, 'not JSON', ''),
                                (2, 'warning\n' + json.dumps(original), ''), (2, None, 'warning')]:
            with self.subTest(rc=rc, stdout=stdout, err=err):
                self.rc, self.stdout, self.err = rc, stdout, err
                self.assertFalse(self.validate()['effective_passed'])
        self.rc, self.stdout, self.err = 2, None, ''
        self.validate(0)

    def test_timestamp_only_changes_allowed_but_report_content_change_rejected(self):
        self.accepted()
        self.report['checked_at'] = '2026-10-25 12:00:01'
        self.validate(0)
        self.report['dimensions'][DIM]['issues'].append('new editorial issue')
        self.assertFalse(self.validate()['effective_passed'])

    def test_duplicate_json_keys_and_nonboolean_dimension_fail_closed(self):
        self.accepted()
        self.stdout = '{"passed":true,' + json.dumps(self.report)[1:]
        self.assertFalse(self.validate()['effective_passed'])
        self.stdout = None
        self.report['dimensions']['结构与格式']['passed'] = 1
        self.assertFalse(self.validate()['effective_passed'])

    def test_validator_source_or_local_dependency_change_invalidates(self):
        self.accepted()
        p = self.e.blogs / '00-admin/scripts/publish_preflight.py'
        before = p.read_bytes()
        p.write_bytes(before + b'\n# changed validator\n')
        self.assertFalse(self.validate()['effective_passed'])
        p.write_bytes(before)
        write(p.parent / 'common.py', '# new dependency\n')
        self.assertFalse(self.validate()['effective_passed'])

    def test_gateway_rechecked_on_every_validate_and_original_input_preserved(self):
        self.accepted()
        ev = self.e.gw[('s1', '70')]
        self.e.gw[('s1', '70')] = {**ev, 'sender_id': '999'}
        self.assertFalse(self.validate()['effective_passed'])
        self.e.gw[('s1', '70')] = ev
        run = self.e.state(self.rid)
        inp = run['inputs'][-1]
        write(self.e.tmp / 'state' / inp['text_file'], 'tampered input')
        self.assertFalse(self.validate()['effective_passed'])

    def test_original_raw_report_and_acceptance_record_tamper_cannot_clear_fail(self):
        rec = self.accepted()
        orig = self.record.parent / rec['original_raw']['path']
        # Different checked_at produces a distinct current raw file, so original integrity is checked separately.
        self.report['checked_at'] = '2026-10-25 12:00:01'
        raw = json.loads(orig.read_text())
        raw['rc'] = 0
        write(orig, json.dumps(raw))
        self.assertFalse(self.validate()['effective_passed'])
        write(self.record, json.dumps({'author_accepted': True, 'scope': rec['scope']}))
        self.assertFalse(self.validate()['effective_passed'])

    def test_other_controller_failures_still_block_even_with_fresh_scope(self):
        self.accepted()
        # Do not alter frozen bytes: inject an independently returned controller failure into validation.
        original = be.require_publishable
        def fail(text):
            raise be.Refuse('technical-safety-failure')
        with mock.patch.object(be, 'require_publishable', fail):
            result = self.validate()
        self.assertIn('technical-safety-failure', json.dumps(result))
        self.assertFalse(result['effective_passed'])

    def test_initial_acceptance_refuses_technical_failure_and_bad_report(self):
        self.report['failed_dimensions'].append('结构与格式')
        self.assertEqual(self.accept()[0], 2)
        self.assertFalse(self.record.exists())
        self.report = {'passed': False, 'failed_dimensions': [DIM]}
        self.assertEqual(self.accept()[0], 2)
        self.assertFalse(self.record.exists())

    def test_publish_fresh_validation_does_not_trust_previous_effective_result(self):
        self.accepted()
        self.validate(0)
        self.e.approve(self.rid)
        self.report['dimensions'][DIM]['issues'].append('changed report before publish')
        head = git(self.e.blogs, 'rev-parse', 'HEAD')
        code, out = self.e.cli('publish', '--run', self.rid, '--publish')
        self.assertEqual((code, out['error']), (2, 'validation_failed'))
        self.assertEqual(git(self.e.blogs, 'rev-parse', 'HEAD'), head)
        self.assertEqual(self.e.pushes, 0)

    def test_cli_process_smoke_with_actual_fake_gateway_and_validator_subprocesses(self):
        # This smoke is real subprocess execution; the gateway/report are declared fixtures, not real authorization.
        fixture_dir = self.e.tmp / 'fixtures'
        gateway = fixture_dir / 'gateway.py'
        event_file = fixture_dir / 'event.json'
        report_file = fixture_dir / 'report.json'
        write(event_file, json.dumps(self.e.gw[('s1', '70')]))
        write(report_file, json.dumps(self.report))
        write(gateway, 'import json,sys\ne=json.load(open(sys.argv[1]))\n'
              'assert e["session_id"] == sys.argv[2] and e["message_id"] == sys.argv[3]\nprint(json.dumps(e))\n')
        write(self.e.blogs / '00-admin/scripts/publish_preflight.py',
              f'import pathlib,sys\nprint(pathlib.Path({str(report_file)!r}).read_text())\nsys.exit(2)\n')
        cfg = json.loads(self.e.cfg_path.read_text())
        cfg['gateway_events_cmd'] = [sys.executable, str(gateway), str(event_file), '{session_id}', '{message_id}']
        write(self.e.cfg_path, json.dumps(cfg))
        script = Path(be.__file__).resolve()
        env = {**os.environ, 'BLOG_E2E_CONFIG': str(self.e.cfg_path), 'PYTHONDONTWRITEBYTECODE': '1'}
        log = []
        def call(*args):
            proc = subprocess.run([sys.executable, '-I', str(script), *args], env=env,
                                  cwd=self.e.tmp, capture_output=True, text=True, timeout=60)
            log.append({'args': list(args), 'rc': proc.returncode, 'stdout': proc.stdout, 'stderr': proc.stderr})
            return proc.returncode, json.loads(proc.stdout)
        self.assertEqual(call('validate', '--run', self.rid)[0], 2)
        code, out = call('accept-editorial', '--run', self.rid, '--digest', self.digest,
                          '--session-id', 's1', '--message-id', '70')
        self.assertEqual(code, 0, out)
        code, out = call('validate', '--run', self.rid)
        self.assertEqual(code, 0, out)
        self.assertEqual(out['status'], 'author_accepted_editorial')
        self.assertFalse(out['passed'])
        self.assertTrue(out['effective_passed'])
        self.assertEqual(call('publish', '--run', self.rid, '--publish')[1]['error'], 'approval_missing_or_stale')
        output = os.environ.get('EDITORIAL_ACCEPTANCE_SMOKE_OUTPUT')
        if output:
            write(output, json.dumps({'fixture_only': True, 'production_touched': False, 'calls': log}, ensure_ascii=False, indent=2))

    def test_acceptance_with_native_hexo_still_requires_exact_approval_and_render_readback(self):
        from test_native_hexo import MODULES, TestNativeHexo
        if not (MODULES / 'hexo/bin/hexo').is_file() or not shutil.which('node'):
            self.skipTest('native Hexo not installed; never install')
        TestNativeHexo.native_site(self)
        self.accepted()
        self.assertEqual(self.e.cli('publish', '--run', self.rid, '--publish')[1]['error'], 'approval_missing_or_stale')
        self.e.approve(self.rid)
        before = be.run_cmd
        commands = []
        def actual_run(argv, **kw):
            if argv == self.cmd:
                result = self.e._real_run(argv, **kw)
                commands.append({'argv': argv, 'cwd': kw.get('cwd'), 'rc': result[0], 'stdout': result[1], 'stderr': result[2]})
                return result
            return before(argv, **kw)
        with mock.patch.object(be, 'run_cmd', actual_run):
            code, published = self.e.cli('publish', '--run', self.rid, '--publish')
        self.assertEqual(code, 0, published)
        code, evidence = self.e.cli('render-check', '--run', self.rid, '--site-dir', str(self.e.repo))
        self.assertEqual((code, evidence['status']), (0, 'render_verified'))
        self.assertEqual(self.e.pushes, 1)  # local bare fixture only
        self.assertTrue(commands)
        self.assertTrue(all(c['rc'] == 0 for c in commands))
        self.assertFalse(self.e.state(self.rid)['validation']['passed'])
        output = os.environ.get('EDITORIAL_ACCEPTANCE_NATIVE_OUTPUT')
        if output:
            write(output, json.dumps({'fixture_only': True, 'production_touched': False,
                                     'real_hexo_commands': commands, 'render_readback': evidence}, ensure_ascii=False, indent=2))
