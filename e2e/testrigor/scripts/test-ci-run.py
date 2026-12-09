"""Offline checks for CI ownership, evidence and credential boundaries."""
import copy
import io
import json
import pathlib
import os
import runpy
import tempfile
import types
import unittest
import urllib.error
import xml.etree.ElementTree as ET
from unittest.mock import patch

ci = runpy.run_path(str(pathlib.Path(__file__).with_name('ci-run.py')))
SUITE = 'fixture-suite'
TASK = 'new-task'
XML = b'''<testsuites tests="1" failures="0" errors="0" skipped="0"><testsuite tests="1" failures="0" errors="0" skipped="0"><testcase name="Test Case UUID="><properties name="taskId" value="new-task"/><properties name="testSuiteId" value="fixture-suite"/></testcase></testsuite></testsuites>'''
REMOTE = {'status': 200, 'task_id': TASK, 'run_url': 'https://app.testrigor.com/test-suites/fixture-suite/runs/new-task'}


class EvidenceTests(unittest.TestCase):
    def test_clean_filtered_report(self):
        result = ci['validate'](XML, 0, REMOTE, SUITE, 'old-task')
        self.assertEqual(result['task_id'], TASK)
        self.assertEqual(result['remote_case_flow_readback'], 'required independently')

    def test_nonpassing_and_wrong_remote(self):
        for changes in ({'status': 230}, {'status': 229}, {'status': 228}, {'task_id': 'other-task'}):
            with self.subTest(changes=changes), self.assertRaises(ValueError):
                ci['validate'](XML, 0, {**REMOTE, **changes}, SUITE, 'old-task')

    def test_stale_or_wrong_identity(self):
        for suite, previous in ((SUITE, TASK), ('wrong-suite', 'old-task')):
            with self.subTest(suite=suite, previous=previous), self.assertRaises(ValueError):
                ci['validate'](XML, 0, REMOTE, suite, previous)

    def test_cli_failure(self):
        with self.assertRaises(ValueError):
            ci['validate'](XML, 1, REMOTE, SUITE, 'old-task')

    def test_junit_failure_error_skip_and_extra_case(self):
        for tag in ('failure', 'error', 'skipped', 'testcase'):
            root = ET.fromstring(XML)
            parent = next(root.iter('testsuite' if tag == 'testcase' else 'testcase'))
            parent.append(ET.Element(tag))
            with self.subTest(tag=tag), self.assertRaises(ValueError):
                ci['validate'](ET.tostring(root), 0, REMOTE, SUITE, 'old-task')

    def test_bad_totals_or_missing_task(self):
        for xml in (XML.replace(b'failures="0"', b'failures="1"'),
                    XML.replace(b'tests="1"', b'tests="2"'),
                    XML.replace(b'name="taskId"', b'name="missing"')):
            with self.subTest(xml=xml), self.assertRaises(ValueError):
                ci['validate'](xml, 0, REMOTE, SUITE, 'old-task')

    def test_active_unknown_and_changed_run_blocked(self):
        for code in (227, 228, None, 401, 429):
            with self.subTest(code=code), self.assertRaises(ValueError):
                ci['require_idle']({**REMOTE, 'status': code})
        with self.assertRaises(ValueError):
            ci['require_idle'](REMOTE, 'different-task')

    def test_terminal_failure_does_not_mean_pass(self):
        for code in (200, 229, 230):
            ci['require_idle']({**REMOTE, 'status': code}, TASK)


class Response(io.BytesIO):
    def __init__(self, code, data):
        super().__init__(json.dumps(data).encode())
        self.status = code
        self.headers = {}


class WireTests(unittest.TestCase):
    def read(self, code=200, url=REMOTE['run_url'], error=None, branch=None, label=None):
        class Client:
            def open(inner, request, timeout):
                self.assertEqual(request.get_header('Auth-token'), 'DUMMY_SECRET')
                self.assertNotIn('DUMMY_SECRET', request.full_url)
                if branch:
                    self.assertEqual(ci['urllib'].parse.parse_qs(ci['urllib'].parse.urlsplit(request.full_url).query),
                                     {'branchName': [branch], 'labels': [label]})
                if error:
                    raise urllib.error.HTTPError(request.full_url, error, 'synthetic', {}, io.BytesIO())
                return Response(code, {'detailsUrl': url, 'unwanted': 'DUMMY_SECRET'})
        with patch.object(ci['urllib'].request, 'build_opener', return_value=Client()):
            return ci['status'](SUITE, 'DUMMY_SECRET', branch, label)

    def test_branch_status_uses_the_owned_label_context(self):
        self.assertEqual(self.read(branch='trial/branch', label='unique label')['task_id'], TASK)
        with self.assertRaises(ValueError):
            self.read(branch='trial/branch')

    def test_sanitize_query_and_extra_values(self):
        result = self.read(url=REMOTE['run_url'] + '?capability=DUMMY_SECRET')
        self.assertNotIn('DUMMY_SECRET', json.dumps(result))
        self.assertEqual(result['task_id'], TASK)

    def test_http_status_is_authoritative(self):
        for code in (200, 227, 228, 229, 230):
            self.assertEqual(self.read(code=code)['status'], code)

    def test_suite_result_url_aliases_preserve_identity(self):
        for prefix in ('test-suites', 'suites'):
            url = 'https://app.testrigor.com/' + prefix + '/' + SUITE + '/runs/' + TASK
            with self.subTest(prefix=prefix):
                result = self.read(url=url + '?capability=DUMMY_SECRET')
                self.assertEqual(result['task_id'], TASK)
                self.assertEqual(result['run_url'], url)
                self.assertNotIn('DUMMY_SECRET', json.dumps(result))

    def test_wrong_suite_host_scheme_path(self):
        for url in ('https://evil.invalid/test-suites/fixture-suite/runs/new-task',
                    'http://app.testrigor.com/test-suites/fixture-suite/runs/new-task',
                    REMOTE['run_url'].replace(SUITE, 'other-suite'), 'https://app.testrigor.com/runs/new-task',
                    'https://app.testrigor.com/suites/other-suite/runs/new-task',
                    'https://app.testrigor.com/suites/fixture-suite/runs/',
                    'https://app.testrigor.com/suites/fixture-suite/runs/new-task/extra',
                    'https://app.testrigor.com/suites/fixture-suite/runs/new%2Ftask'):
            with self.subTest(url=url), self.assertRaises(ValueError):
                self.read(url=url)

    def test_auth_limit_and_redirect_fail_closed(self):
        for code in (302, 401, 403, 429):
            with self.subTest(code=code), self.assertRaises(ValueError):
                self.read(error=code)


class OrchestrationTests(unittest.TestCase):
    def simulate(self, cli_exit=0, cleanup_exit=0, task='new-task'):
        with tempfile.TemporaryDirectory() as temp:
            folder = pathlib.Path(temp)
            manifest = {'suite': SUITE, 'target': 'http://localhost:18300/login',
                        'branch': 'fixture', 'harness_sha': 'f' * 40, 'expected_cases_per_run': 1,
                        'root_replacement': False, 'cases': [{'prefix': 'TC-' + str(n), 'name': 'fixture',
                        'label': 'fixture', 'case_path': 'fixture.yaml', 'rules_pattern': 'rules/*.txt',
                        'hashes': {}} for n in range(8)]}
            (folder / 'intended.json').write_text(json.dumps(manifest))
            calls = []
            def command(args, **kwargs):
                calls.append(args)
                if args[0] == 'testrigor':
                    self.assertNotIn('DUMMY_SECRET', ' '.join(args))
                    self.assertNotIn('--explicit-mutations', args)
                    self.assertEqual(kwargs['env']['TESTRIGOR_API_KEY'], 'DUMMY_SECRET')
                    pathlib.Path(args[-1]).write_bytes(XML)
                    return types.SimpleNamespace(returncode=cli_exit)
                return types.SimpleNamespace(returncode=cleanup_exit)
            namespace = ci['execute'].__globals__
            with patch.dict(os.environ, {'TESTRIGOR_SUITE_ID': SUITE, 'TESTRIGOR_API_KEY': 'DUMMY_SECRET',
                                         'EXPECTED_BASELINE_TASK_ID': 'old-task'}), \
                 patch.dict(namespace, {'verify_inputs': lambda c: None, 'baseline': lambda f: None,
                     'global_idle': lambda suite, token, expected: {'latest_task_id': expected, 'all_terminal': True},
                     'status': unittest.mock.Mock(side_effect=[{**REMOTE, 'task_id': 'old-task'},
                                                               {**REMOTE, 'task_id': task}])}), \
                 patch.object(ci['subprocess'], 'run', side_effect=command):
                with self.assertRaises((ValueError, StopIteration)):
                    ci['execute'](folder)
            return calls, (folder / 'remote-safe').exists()

    def test_browser_failure_restores_then_stops(self):
        calls, safe = self.simulate(cli_exit=1)
        self.assertEqual(len(calls), 2)
        self.assertEqual(calls[1][-1], 'restore')
        self.assertTrue(safe)

    def test_cleanup_failure_stops_next_case_and_disposal(self):
        calls, safe = self.simulate(cleanup_exit=1)
        self.assertEqual(len(calls), 2)
        self.assertFalse(safe)

    def test_unrelated_terminal_task_never_restored(self):
        calls, safe = self.simulate(task='unrelated-task')
        self.assertEqual(len(calls), 1)
        self.assertFalse(safe)


class GlobalHistoryTests(unittest.TestCase):
    def read(self, pages):
        namespace = ci['global_runs'].__globals__
        with patch.dict(namespace, {'mcp_reader': lambda suite, token: lambda number: pages[number]}), \
             patch.object(ci['time'], 'sleep'):
            return ci['global_runs'](SUITE, 'DUMMY_SECRET')

    def test_complete_two_page_history(self):
        pages = [{'total_pages': 2, 'total_elements': 2, 'runs': [{'task_id': TASK, 'status': 'Finished'}]},
                 {'total_pages': 2, 'runs': [{'task_id': 'older', 'status': 'Failed'}]}]
        self.assertEqual(len(self.read(pages)), 2)

    def test_duplicate_shifted_and_incomplete_history_rejected(self):
        first = {'total_pages': 2, 'total_elements': 2, 'runs': [{'task_id': TASK, 'status': 'Finished'}]}
        for following in ({'total_pages': 2, 'runs': first['runs']},
                          {'total_pages': 3, 'runs': [{'task_id': 'older'}]},
                          {'total_pages': 2, 'runs': []}):
            with self.subTest(following=following), self.assertRaises(ValueError):
                self.read([first, following])

    def test_older_active_and_unexpected_latest_run_block_effects(self):
        namespace = ci['global_idle'].__globals__
        for rows in ([{'task_id': TASK, 'status': 'Finished'}, {'task_id': 'older', 'status': 'In progress'}],
                     [{'task_id': 'unexpected', 'status': 'Finished'}],
                     [{'task_id': TASK, 'status': 'Unknown'}], []):
            with self.subTest(rows=rows), patch.dict(namespace, {'global_runs': lambda *args: rows}), self.assertRaises(ValueError):
                ci['global_idle'](SUITE, 'DUMMY_SECRET', TASK)

    def test_root_and_owned_branch_status_are_checked_separately(self):
        with tempfile.TemporaryDirectory() as temp:
            folder = pathlib.Path(temp)
            (folder / 'remote-context.json').write_text(json.dumps({'branch': 'trial', 'label': 'owned'}))
            mock = unittest.mock.Mock(side_effect=[{**REMOTE, 'task_id': 'root-task'}, REMOTE])
            with patch.dict(ci['owned_status'].__globals__, {'status': mock}):
                self.assertEqual(ci['owned_status'](folder, SUITE, 'DUMMY_SECRET', TASK, 'root-task')['task_id'], TASK)
            self.assertEqual(mock.call_args_list, [unittest.mock.call(SUITE, 'DUMMY_SECRET'),
                                                 unittest.mock.call(SUITE, 'DUMMY_SECRET', 'trial', 'owned')])

    def test_read_only_mcp_transport(self):
        methods = []
        class Client:
            def open(inner, request, timeout):
                self.assertEqual(request.get_header('Personal-access-token'), 'DUMMY_SECRET')
                self.assertNotIn('DUMMY_SECRET', request.full_url)
                body = json.loads(request.data);methods.append(body['method'])
                if body['method'] == 'initialize':
                    result = {'protocolVersion': '2025-03-26'}
                elif body['method'] == 'notifications/initialized':
                    return Response(200, {})
                else:
                    self.assertEqual(body['params'], {'name': 'list_runs', 'arguments':
                                     {'testSuiteId': SUITE, 'page': 0, 'pageSize': 100}})
                    result = {'content': [{'type': 'text', 'text': json.dumps(
                              {'total_pages': 1, 'total_elements': 1, 'runs': [{'task_id': TASK, 'status': 'Finished'}]})}]}
                return Response(200, {'jsonrpc': '2.0', 'id': body['id'], 'result': result})
        with patch.object(ci['urllib'].request, 'build_opener', return_value=Client()):
            result = ci['global_idle'](SUITE, 'DUMMY_SECRET', TASK)
        self.assertTrue(result['all_terminal'])
        self.assertEqual(methods, ['initialize', 'notifications/initialized', 'tools/call'])


if __name__ == '__main__':
    unittest.main()
