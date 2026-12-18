"""Offline CLI lifecycle tests: a second state directory must never mutate a stack."""
import hashlib
import os
import pathlib
import shutil
import subprocess
import tempfile
import unittest

SCRIPT = pathlib.Path(__file__).with_name('install-metasfresh.sh')
BASH = 'C:/Program Files/Git/bin/bash.exe' if os.name == 'nt' else shutil.which('bash')
SOURCE = 'f' * 40
INSTALLATION = 'a' * 32
SET_PATH = ('if command -v cygpath >/dev/null 2>&1; then '
            'export PATH="$(cygpath -u "$FIXTURE_BIN"):$PATH"; '
            'else export PATH="$FIXTURE_BIN:$PATH"; fi; ')


class OwnershipTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        self.folder = pathlib.Path(self.temp.name)
        self.bin = self.folder / 'bin'
        self.bin.mkdir()
        self.log = self.folder / 'docker-calls.txt'
        git = self.bin / 'git'
        git.write_text('#!/usr/bin/env bash\nif [[ "$*" == *rev-parse* ]]; then printf "%s\\n" "' + SOURCE + '"; fi\n')
        docker = self.bin / 'docker'
        docker.write_text('''#!/usr/bin/env bash
printf '%s\n' "$*" >> "$FIXTURE_CALLS"
if [[ "$1" == inspect || ( "$1" == volume && "$2" == inspect && "$*" == *--format* ) ]]; then
  [[ "$1" != volume || "${FIXTURE_INSPECT_ERROR:-0}" == 0 ]] || exit 1
  printf '%s\n' "$FIXTURE_OWNER"
elif [[ "$1" == volume && "$2" == ls ]]; then
  [[ "${FIXTURE_VOLUME_ERROR:-0}" == 0 ]] || exit 1
  [[ "${FIXTURE_EMPTY:-0}" == 1 ]] || printf '%s\n' "metasfresh-testrigor-$FIXTURE_EXPECTED_ID"_testrigor-db
elif [[ "$1" == compose && "$*" == *"ps --all --quiet"* ]]; then
  [[ "${FIXTURE_EMPTY:-0}" == 0 && "${FIXTURE_VOLUME_ONLY:-0}" == 0 ]] || exit 0
  printf '%s\n' fixture-container
elif [[ "$1" == compose && "$*" == *pg_restore* ]]; then
  cat >/dev/null
fi
''')
        git.chmod(0o755)
        docker.chmod(0o755)

    def call(self, command, installation=INSTALLATION, owner=None, state_name='A', extra_env=None, receipt=True):
        state = self.folder / state_name
        state.mkdir(exist_ok=True)
        (state / 'installation-id').write_text(installation + '\n')
        if receipt:
            (state / 'deployment-source').write_text(SOURCE + '\n')
        baseline = state / ('baseline-' + SOURCE + '.pgdump')
        baseline.write_bytes(b'synthetic archive fixture; fake pg_restore only')
        baseline.with_suffix('.pgdump.sha256').write_text(hashlib.sha256(baseline.read_bytes()).hexdigest() + '\n')
        self.log.write_text('')
        env = {**os.environ, 'METASFRESH_E2E_STATE_DIR': state.as_posix(),
               'FIXTURE_CALLS': self.log.as_posix(),
               'FIXTURE_OWNER': owner or 'installer|' + INSTALLATION + '|' + SOURCE,
               'FIXTURE_EXPECTED_ID': installation,
               'PATH': self.bin.as_posix() + os.pathsep + os.environ['PATH']}
        # Bash on Windows expects a Unix PATH for a script-based fake executable.
        command_text = SET_PATH + 'bash "$FIXTURE_SCRIPT" "$FIXTURE_COMMAND"'
        env.update(FIXTURE_BIN=self.bin.as_posix(), FIXTURE_SCRIPT=SCRIPT.as_posix(), FIXTURE_COMMAND=command)
        env.update(extra_env or {})
        result = subprocess.run([BASH, '--noprofile', '--norc', '-c', command_text],
                                env=env, capture_output=True, text=True)
        return result, self.log.read_text().splitlines()

    def test_second_state_cannot_up_restart_restore_or_reset_first_stack(self):
        for command in ('up', 'restart', 'restore', 'reset'):
            with self.subTest(command=command):
                result, calls = self.call(command, installation='b' * 32, state_name='B')
                self.assertNotEqual(result.returncode, 0, result.stdout)
                self.assertIn('another installation/source', result.stderr)
                for call in calls:
                    self.assertFalse(any(' ' + action + ' ' in ' ' + call + ' '
                                         for action in ('up', 'restart', 'stop', 'rm', 'down', 'run', 'pg_restore')), call)

    def test_matching_installation_allows_lifecycle_commands(self):
        for command in ('up', 'restart', 'restore', 'reset'):
            with self.subTest(command=command):
                result, calls = self.call(command)
                self.assertEqual(result.returncode, 0, result.stderr)
                self.assertTrue(calls)
                if command == 'restore':
                    self.assertTrue(any('pg_restore --clean' in call for call in calls))
                if command == 'reset':
                    self.assertTrue(any('down --volumes' in call for call in calls))

    def test_wrong_source_and_legacy_generic_labels_are_refused(self):
        for owner in ('installer|' + INSTALLATION + '|' + 'e' * 40, 'installer'):
            with self.subTest(owner=owner):
                result, calls = self.call('reset', owner=owner)
                self.assertNotEqual(result.returncode, 0)
                self.assertFalse(any('down' in call for call in calls))

    def test_wrong_receipt_blocks_restart_before_any_restart(self):
        # The matching resource identity does not waive the state source receipt.
        state = self.folder / 'A'
        state.mkdir()
        result, _ = self.call('restart')
        self.assertEqual(result.returncode, 0)
        (state / 'deployment-source').write_text('e' * 40)
        env = {**os.environ, 'METASFRESH_E2E_STATE_DIR': state.as_posix(),
               'FIXTURE_OWNER': 'installer|' + INSTALLATION + '|' + SOURCE,
               'FIXTURE_CALLS': self.log.as_posix(), 'FIXTURE_BIN': self.bin.as_posix(),
               'FIXTURE_EXPECTED_ID': INSTALLATION,
               'FIXTURE_SCRIPT': SCRIPT.as_posix()}
        self.log.write_text('')
        result = subprocess.run([BASH, '--noprofile', '--norc', '-c',
                                 SET_PATH + 'bash "$FIXTURE_SCRIPT" restart'],
                                env=env, capture_output=True, text=True)
        self.assertNotEqual(result.returncode, 0)
        self.assertNotIn(' restart ', self.log.read_text())

    def test_distinct_fresh_states_use_distinct_project_and_volume_names(self):
        projects = []
        for state, identity in (('A', 'a' * 32), ('B', 'b' * 32)):
            result, calls = self.call('up', installation=identity, state_name=state,
                                      owner='installer|' + identity + '|' + SOURCE)
            self.assertEqual(result.returncode, 0, result.stderr)
            projects.append(next(call.split('--project-name ')[1].split()[0] for call in calls if '--project-name ' in call))
            self.assertTrue(any('metasfresh-testrigor-' + identity + '_testrigor-db' in call for call in calls))
        self.assertNotEqual(*projects)

    def test_foreign_volume_without_containers_and_failed_inventory_are_not_absence(self):
        for extra in ({'FIXTURE_VOLUME_ONLY': '1'}, {'FIXTURE_VOLUME_ONLY': '1', 'FIXTURE_VOLUME_ERROR': '1'},
                      {'FIXTURE_VOLUME_ONLY': '1', 'FIXTURE_INSPECT_ERROR': '1'}):
            result, calls = self.call('reset', installation='b' * 32, extra_env=extra)
            self.assertNotEqual(result.returncode, 0)
            self.assertFalse(any('down' in call for call in calls))

    def test_confirmed_empty_project_reset_is_a_noop(self):
        result, calls = self.call('reset', extra_env={'FIXTURE_EMPTY': '1'}, receipt=False)
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertIn('nothing to remove', result.stdout)
        self.assertFalse(any('down' in call for call in calls))


if __name__ == '__main__':
    unittest.main()
