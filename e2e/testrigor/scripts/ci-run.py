"""Run independent synthetic cases serially; never replace or cancel a suite."""
import hashlib
import json
import os
import pathlib
import re
import subprocess
import sys
import time
import urllib.error
import urllib.parse
import urllib.request
import xml.etree.ElementTree as ET

TERMINAL = {200, 229, 230}


def write(path, value):
    path.write_text(json.dumps(value, indent=2), encoding='utf-8')


def status(suite, token, branch=None, label=None):
    if not re.fullmatch(r'[A-Za-z0-9_-]+', suite):
        raise ValueError('Invalid suite identity')

    class NoRedirect(urllib.request.HTTPRedirectHandler):
        def redirect_request(self, *args, **kwargs):
            return None

    endpoint = 'https://app.testrigor.com/api/v1/apps/' + suite + '/status'
    if branch is not None:
        if not branch or not label:
            raise ValueError('Incomplete branch status context')
        endpoint += '?' + urllib.parse.urlencode({'branchName': branch, 'labels': label})
    request = urllib.request.Request(
        endpoint,
        headers={'Accept': 'application/json', 'auth-token': token,
                 'User-Agent': 'metasfresh-e2e-ci/1.0'})
    try:
        with urllib.request.build_opener(NoRedirect()).open(request, timeout=30) as response:
            code = response.status
            data = json.load(response)
        url = urllib.parse.urlsplit(data.get('detailsUrl', ''))
        parts = url.path.rstrip('/').split('/')
        if (url.scheme != 'https' or url.netloc != 'app.testrigor.com'
                or len(parts) != 5 or parts[1] not in ('test-suites', 'suites')
                or parts[2:4] != [suite, 'runs']
                or not re.fullmatch(r'[A-Za-z0-9_-]+', parts[-1])):
            raise ValueError('Invalid remote run identity')
        return {'status': code, 'task_id': parts[-1],
                'run_url': urllib.parse.urlunsplit((url.scheme, url.netloc, url.path, '', ''))}
    except urllib.error.HTTPError as error:
        raise ValueError('Status read failed: HTTP ' + str(error.code)) from None


def mcp_reader(suite, token):
    """Read global run history using the existing CLI personal-access token."""
    session = None
    protocol = '2025-03-26'
    sequence = 0

    class NoRedirect(urllib.request.HTTPRedirectHandler):
        def redirect_request(self, *args, **kwargs):
            return None

    client = urllib.request.build_opener(NoRedirect())

    def rpc(method, params=None, notification=False):
        nonlocal session, sequence
        sequence += 1
        body = {'jsonrpc': '2.0', 'method': method}
        if not notification:
            body['id'] = sequence
        if params is not None:
            body['params'] = params
        headers = {'personal-access-token': token, 'Content-Type': 'application/json',
                   'Accept': 'application/json, text/event-stream'}
        if session:
            headers.update({'mcp-session-id': session, 'MCP-Protocol-Version': protocol})
        request = urllib.request.Request('https://api2.testrigor.com/api/v1/mcp',
                                         data=json.dumps(body).encode(), headers=headers, method='POST')
        try:
            with client.open(request, timeout=30) as response:
                session = response.headers.get('mcp-session-id', session)
                raw = response.read().decode()
        except (urllib.error.URLError, TimeoutError):
            raise ValueError('Global run-history connection failed; no retry') from None
        if notification:
            return None
        messages = ([json.loads(raw)] if raw.lstrip().startswith('{') else
                    [json.loads(line[5:].strip()) for line in raw.splitlines() if line.startswith('data:')])
        reply = next((item for item in messages if item.get('id') == sequence), None)
        if not reply or 'error' in reply or 'result' not in reply:
            raise ValueError('Global run-history protocol failure')
        return reply['result']

    initialized = rpc('initialize', {'protocolVersion': protocol, 'capabilities': {},
                                    'clientInfo': {'name': 'metasfresh-ci-read-only-guard', 'version': '1'}})
    protocol = initialized.get('protocolVersion', protocol)
    rpc('notifications/initialized', notification=True)

    def page(number):
        result = rpc('tools/call', {'name': 'list_runs', 'arguments':
                     {'testSuiteId': suite, 'page': number, 'pageSize': 100}})
        if result.get('isError'):
            raise ValueError('Global run-history read rejected')
        return json.loads(next(item['text'] for item in result['content'] if item.get('type') == 'text'))

    return page


def global_runs(suite, token):
    page = mcp_reader(suite, token)
    first = page(0)
    pages = int(first.get('total_pages', 1))
    if not 1 <= pages <= 20:
        raise ValueError('Unexpected global run-history pagination')
    runs = list(first['runs'])
    for number in range(1, pages):
        time.sleep(3)
        following = page(number)
        if int(following.get('total_pages', pages)) != pages:
            raise ValueError('Global run history shifted while reading')
        runs.extend(following['runs'])
    if (len({item['task_id'] for item in runs}) != len(runs)
            or ('total_elements' in first and len(runs) != first['total_elements'])):
        raise ValueError('Duplicate or incomplete global run history')
    return runs


def global_idle(suite, token, expected):
    runs = global_runs(suite, token)
    if (not runs or runs[0]['task_id'] != expected
            or any(item.get('status') not in ('Finished', 'Failed', 'Canceled', 'Cancelled') for item in runs)):
        raise ValueError('Suite advanced or has an active/unknown global run')
    return {'latest_task_id': expected, 'all_terminal': True, 'run_count': len(runs)}


def owned_status(folder, suite, token, expected, root_task):
    """The unfiltered REST status is root-scoped, not a global latest-run feed."""
    root = status(suite, token)
    require_idle(root, root_task)
    context_path = folder / 'remote-context.json'
    context = json.loads(context_path.read_text()) if context_path.exists() else None
    remote = status(suite, token, context['branch'], context['label']) if context else root
    if context:
        require_idle(remote, expected)
    return remote


def require_idle(remote, expected_task=None):
    if remote['status'] not in TERMINAL:
        raise ValueError('Suite active or unknown; no launch/restore/disposal')
    if expected_task and remote['task_id'] != expected_task:
        raise ValueError('Suite advanced outside this execution; stop without cancellation')


def validate(junit, cli_exit, remote, suite, previous_task):
    root = ET.fromstring(junit)
    tests = list(root.iter('testcase'))
    if cli_exit != 0 or len(tests) != 1:
        raise ValueError('CLI failed or unexpected execution count')
    if any(list(root.iter(tag)) for tag in ('failure', 'error', 'skipped')):
        raise ValueError('JUnit is not clean')
    for element in root.iter():
        if element.tag in ('testsuite', 'testsuites'):
            for key in ('failures', 'errors', 'skipped'):
                if int(element.get(key, '0')) != 0:
                    raise ValueError('Nonzero JUnit totals')
            if 'tests' in element.attrib and int(element.get('tests')) != 1:
                raise ValueError('JUnit total mismatch')
    properties = list(root.iter('properties')) + list(root.iter('property'))
    def values(name):
        return [p.get('value') for p in properties if p.get('name') == name]
    tasks = values('taskId')
    if (values('testSuiteId') != [suite] or len(tasks) != 1 or not tasks[0]
            or tasks[0] == previous_task or remote['status'] != 200
            or remote['task_id'] != tasks[0]):
        raise ValueError('Suite/task identity mismatch or non-passing remote run')
    return {'task_id': tasks[0], 'run_url': remote['run_url'], 'cli_exit': 0,
            'junit': {'tests': 1, 'failures': 0, 'errors': 0, 'skipped': 0},
            'remote_status': 200, 'verification': 'provisional',
            'remote_case_flow_readback': 'required independently'}


def infrastructure_env():
    """Database lifecycle commands never need the cloud credential."""
    return {key: value for key, value in os.environ.items()
            if not any(word in key.upper() for word in ('TOKEN', 'KEY', 'SECRET', 'PASSWORD', 'CREDENTIAL'))}


def publish(folder):
    """Export controlled JSON only; raw CLI, JUnit and infrastructure logs stay private."""
    results = json.loads((folder / 'results.json').read_text()) if (folder / 'results.json').exists() else []
    fields = ('case', 'task_id', 'run_url', 'cli_exit', 'junit', 'remote_status',
              'cleanup_exit', 'verification', 'remote_case_flow_readback')
    summary = {'verification': 'provisional; independent case/flow readback required',
               'completed_cases': [{k: row[k] for k in fields if k in row} for row in results],
               'expected_cases': 8, 'raw_logs_included': False}
    text = json.dumps(summary, indent=2)
    token = os.environ.get('TESTRIGOR_API_KEY', '')
    if token:
        for secret in (token, urllib.parse.quote(token, safe=''), urllib.parse.quote_plus(token)):
            text = text.replace(secret, '[REDACTED]')
    def safe_url(match):
        url = urllib.parse.urlsplit(match.group(0))
        if url.scheme != 'https' or url.netloc != 'app.testrigor.com':
            return '[URL OMITTED]'
        return urllib.parse.urlunsplit((url.scheme, url.netloc, url.path, '', ''))
    text = re.sub(r'https?://[^\s"<>]+', safe_url, text)
    public = folder / 'public'
    public.mkdir(exist_ok=True)
    write(public / 'summary.json', json.loads(text))


def verify_inputs(case):
    for path, digest in case['hashes'].items():
        if hashlib.sha256(pathlib.Path(path).read_bytes()).hexdigest() != digest:
            raise ValueError('Frozen input changed')


def baseline(folder):
    sql = ("select count(*) from c_bpartner where value ~ '^E2E[a-z]{16}$' or name like 'TR customer %' "
           "union all select count(*) from m_product where name like 'E2E item %' or name like 'E2E other %' "
           "union all select count(*) from ad_user where name ~ '^user_[0-9]{8}T[0-9]+$' "
           "union all select count(*) from c_order where c_order_id=1000000;")
    installation = (pathlib.Path(os.environ['METASFRESH_E2E_STATE_DIR']) / 'installation-id').read_text().strip()
    if not re.fullmatch('[0-9a-f]{32}', installation):
        raise ValueError('Invalid installation identity')
    container = 'metasfresh-testrigor-' + installation + '-db-1'
    result = subprocess.run(['docker', 'exec', container, 'psql',
                             '-U', 'metasfresh', '-d', 'metasfresh', '-Atc', sql],
                            capture_output=True, env=infrastructure_env())
    if result.returncode or result.stdout.decode().splitlines() != ['0'] * 4:
        raise ValueError('Synthetic baseline is not clean')
    write(folder / 'baseline-verification.json', {'synthetic_counts': [0] * 4})


def execute(folder):
    intended = json.loads((folder / 'intended.json').read_text(encoding='utf-8'))
    suite = os.environ['TESTRIGOR_SUITE_ID']
    if (suite != intended['suite'] or len(intended['cases']) != 8
            or intended['expected_cases_per_run'] != 1 or intended['root_replacement']):
        raise ValueError('Unapproved execution scope')
    token = os.environ['TESTRIGOR_API_KEY']
    expected = os.environ['EXPECTED_BASELINE_TASK_ID']
    root_task = (folder / 'root-task.txt').read_text(encoding='utf-8').strip()
    results = []
    for case in intended['cases']:
        expected_previous = expected
        out = folder / case['prefix']
        out.mkdir()
        verify_inputs(case)
        baseline(out)
        before = owned_status(folder, suite, token, expected, root_task)
        write(out / 'before-status.json', before)
        write(out / 'before-global-idle.json', global_idle(suite, token, expected))
        args = ['testrigor', 'test-suite', 'run', suite, '--localhost', '--url', intended['target'],
                '--branch', intended['branch'], '--commit', intended['harness_sha'],
                '--labels', case['label'], '--test-cases-path', case['case_path'],
                '--rules-path', case['rules_pattern'], '--junit-report-save-path', str(out / 'junit.xml')]
        write(out / 'manifest.json', {**case, 'suite': suite, 'target': intended['target'],
                                     'argv': args, 'expected_previous_task': expected})
        env = os.environ.copy()
        for key in ('TR_BRANCH', 'TR_COMMIT', 'TESTRIGOR_AUTH_TOKEN', 'TESTRIGOR_TOKEN'):
            env.pop(key, None)
        # Never infer that a failed CLI launch means no remote run was created.
        (folder / 'remote-safe').unlink(missing_ok=True)
        (folder / 'cloud-attempted').touch()
        with (out / 'cli.log').open('wb') as log:
            cli = subprocess.run(args, env=env, stdout=log, stderr=subprocess.STDOUT)
        (out / 'cli.exit').write_text(str(cli.returncode) + '\n')
        after = status(suite, token, intended['branch'], case['label'])
        write(out / 'after-status.json', after)
        require_idle(after)
        # Bind terminal state to this CLI's report before restoring its environment.
        xml = ET.fromstring((out / 'junit.xml').read_bytes())
        tasks = [p.get('value') for p in list(xml.iter('properties')) + list(xml.iter('property'))
                 if p.get('name') == 'taskId']
        if len(tasks) != 1 or tasks[0] == expected or tasks[0] != after['task_id']:
            raise ValueError('Cannot establish ownership of terminal run; preserve environment')
        write(out / 'after-global-idle.json', global_idle(suite, token, after['task_id']))
        require_idle(status(suite, token), root_task)
        with (out / 'cleanup.log').open('wb') as log:
            cleanup = subprocess.run(['bash', 'e2e/testrigor/scripts/install-metasfresh.sh', 'restore'],
                                     stdout=log, stderr=subprocess.STDOUT, env=infrastructure_env())
        (out / 'cleanup.exit').write_text(str(cleanup.returncode) + '\n')
        if cleanup.returncode:
            raise ValueError('Cleanup failed; no next case')
        baseline(out)
        (folder / 'remote-safe').write_text(after['task_id'], encoding='utf-8')
        write(folder / 'remote-context.json', {'branch': intended['branch'], 'label': case['label']})
        expected = after['task_id']
        result = validate((out / 'junit.xml').read_bytes(), cli.returncode, after, suite, expected_previous)
        result.update({'case': case['name'], 'cleanup_exit': 0})
        write(out / 'result.json', result)
        results.append(result)
        write(folder / 'results.json', results)
        print(case['prefix'] + ' completed and restored; case/flow reconciliation required', flush=True)


def main():
    folder = pathlib.Path(os.environ['CI_REPORT_DIR'])
    if sys.argv[1] == 'access':
        remote = status(os.environ['TESTRIGOR_SUITE_ID'], os.environ['TESTRIGOR_API_KEY'])
        write(folder / 'access-status.json', remote)
        require_idle(remote)
        expected = os.environ['EXPECTED_BASELINE_TASK_ID']
        write(folder / 'access-global-idle.json', global_idle(
            os.environ['TESTRIGOR_SUITE_ID'], os.environ['TESTRIGOR_API_KEY'], expected))
        (folder / 'root-task.txt').write_text(remote['task_id'], encoding='utf-8')
        (folder / 'remote-safe').write_text(expected, encoding='utf-8')
    elif sys.argv[1] == 'run':
        execute(folder)
    elif sys.argv[1] == 'dispose':
        if not (folder / 'remote-safe').exists():
            raise ValueError('No proven terminal/no-run state; preserve environment')
        expected = (folder / 'remote-safe').read_text(encoding='utf-8')
        remote = owned_status(folder, os.environ['TESTRIGOR_SUITE_ID'], os.environ['TESTRIGOR_API_KEY'],
                              expected, (folder / 'root-task.txt').read_text(encoding='utf-8').strip())
        write(folder / 'dispose-global-idle.json', global_idle(
            os.environ['TESTRIGOR_SUITE_ID'], os.environ['TESTRIGOR_API_KEY'], expected))
        subprocess.run(['bash', 'e2e/testrigor/scripts/install-metasfresh.sh', 'reset'],
                       check=True, env=infrastructure_env())
    elif sys.argv[1] == 'publish':
        publish(folder)
    else:
        raise ValueError('Unknown operation')


if __name__ == '__main__':
    try:
        main()
    except Exception as error:
        print('CI stopped: ' + type(error).__name__, file=sys.stderr)
        sys.exit(1)
