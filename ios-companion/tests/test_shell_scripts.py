"""Focused tests for the repository shell installer and setup scripts.

Every script runs against a disposable copy, a fake HOME, and stub commands.
No test touches the real host, real systemd, or real user data.
"""
import json
import os
from pathlib import Path
import re
import shutil
import stat
import subprocess
import sys
import tempfile
from unittest import TestCase

REPO = Path(__file__).resolve().parents[2]
ROOT_BIN = Path('/bin/bash')


def write_exec(path, text):
    path.write_text(text)
    path.chmod(0o755)
    return path


SYSTEM_COMMANDS = (
    'bash', 'sh', 'env', 'dirname', 'basename', 'mkdir', 'chmod', 'install',
    'mktemp', 'cp', 'mv', 'rm', 'cat', 'sed', 'readlink', 'ln',
)


def make_bin(folder, include=(), python_mode='record', real_python=None):
    """Create a PATH directory with coreutils symlinks and recording stubs."""
    bin_dir = Path(folder) / 'bin'
    bin_dir.mkdir()
    for name in SYSTEM_COMMANDS:
        target = shutil.which(name)
        if target:
            os.symlink(target, bin_dir / name)
    include = set(include or ())
    if 'systemctl' in include:
        write_exec(bin_dir / 'systemctl', """#!/bin/bash
printf 'systemctl' >> "$STUB_LOG"
for a in "$@"; do printf ' %s' "$a" >> "$STUB_LOG"; done
printf '\\n' >> "$STUB_LOG"
match="${SYSTEMCTL_FAIL_MATCH:-}"
if [[ -n "$match" && "$*" == *"$match"* ]]; then exit 1; fi
exit 0
""")
    if 'gh' in include:
        write_exec(bin_dir / 'gh', """#!/bin/bash
printf 'gh' >> "$STUB_LOG"
for a in "$@"; do printf ' %s' "$a" >> "$STUB_LOG"; done
printf '\\n' >> "$STUB_LOG"
if [[ "${GH_AUTH_FAIL:-0}" == "1" && "$*" == "auth status --hostname github.com" ]]; then exit 1; fi
if [[ "${1:-}" == "auth" && "${2:-}" == "status" && "$*" != "auth status --hostname github.com" ]]; then exit 2; fi
exit 0
""")
    if 'dropbox' in include:
        write_exec(bin_dir / 'dropbox', """#!/bin/bash
printf 'dropbox' >> "$STUB_LOG"
for a in "$@"; do printf ' %s' "$a" >> "$STUB_LOG"; done
printf '\\n' >> "$STUB_LOG"
exit 0
""")
    if 'xdg-open' in include:
        write_exec(bin_dir / 'xdg-open', """#!/bin/bash
printf 'xdg-open' >> "$STUB_LOG"
for a in "$@"; do printf ' %s' "$a" >> "$STUB_LOG"; done
printf '\\n' >> "$STUB_LOG"
exit 0
""")
    if 'xdg-user-dir' in include:
        write_exec(bin_dir / 'xdg-user-dir', """#!/bin/bash
printf '%s\\n' "${DESKTOP_DIR}"
exit 0
""")
    if 'python3' in include:
        if python_mode == 'record':
            write_exec(bin_dir / 'python3', """#!/bin/bash
printf 'python3' >> "$STUB_LOG"
for a in "$@"; do printf ' %s' "$a" >> "$STUB_LOG"; done
printf '\\n' >> "$STUB_LOG"
exit 0
""")
        else:
            script = """#!/bin/bash
if [[ "${1:-}" == "-" ]]; then
  input="$(cat)"
  if [[ "$input" == *"updater.probe"* ]]; then
    printf 'probe\\n' >> "${PROBE_LOG:-$STUB_LOG}"
    exit "${PROBE_RC:-0}"
  fi
  printf '%s\\n' "$input" | "__REAL_PYTHON__" "$@"
  exit $?
fi
exec "__REAL_PYTHON__" "$@"
""".replace('__REAL_PYTHON__', real_python)
            write_exec(bin_dir / 'python3', script)
    return bin_dir


def script_env(home, bin_dir, log, **extra):
    env = {
        'HOME': str(home),
        'PATH': str(bin_dir),
        'STUB_LOG': str(log),
        'PYTHONDONTWRITEBYTECODE': '1',
    }
    env.update({key: str(value) for key, value in extra.items()})
    return env


def run_bash(script, cwd, env, timeout=30):
    return subprocess.run(
        [str(ROOT_BIN), str(script)], cwd=str(cwd), env=env,
        text=True, capture_output=True, timeout=timeout,
    )


class WrapperScriptTests(TestCase):
    WRAPPERS = {
        'install.sh': 'install.sh',
        'setup_desktop.sh': 'setup_desktop.sh',
        'setup_updates.sh': 'setup_updates.sh',
        'setup_verification.sh': 'setup_verification.sh',
    }

    def test_wrappers_forward_arguments_to_the_naroth_script_from_any_cwd(self):
        for wrapper, target in self.WRAPPERS.items():
            with self.subTest(wrapper=wrapper), tempfile.TemporaryDirectory() as tmp:
                temp = Path(tmp)
                root = temp / 'repo'
                (root / 'naroth').mkdir(parents=True)
                shutil.copy2(REPO / wrapper, root / wrapper)
                marker = temp / 'marker.txt'
                write_exec(root / 'naroth' / target, """#!/bin/bash
printf 'cwd=%s\\n' "$PWD" > "$MARKER"
printf 'argc=%s\\n' "$#" >> "$MARKER"
for a in "$@"; do printf 'arg=[%s]\\n' "$a" >> "$MARKER"; done
exit 0
""")
                elsewhere = temp / 'elsewhere'
                elsewhere.mkdir()
                bin_dir = make_bin(temp)
                env = script_env(temp / 'home', bin_dir, temp / 'log.txt', MARKER=marker)
                (temp / 'home').mkdir()
                proc = subprocess.run(
                    [str(ROOT_BIN), str(root / wrapper), 'first', 'second with space', ''],
                    cwd=str(elsewhere), env=env, text=True, capture_output=True, timeout=20,
                )
                self.assertEqual(proc.returncode, 0, proc.stderr)
                self.assertEqual(proc.stderr, '')
                self.assertEqual(
                    marker.read_text(),
                    'cwd=%s\nargc=3\narg=[first]\narg=[second with space]\narg=[]\n' % elsewhere,
                )


class SetupVerificationScriptTests(TestCase):
    FILES = (
        'local_verification66.py', 'synthesis65.py', 'native_chat_adapter.py',
        'exploration_chat.py', 'test_synthesis65.py', 'test_chat65.py',
        'test_exploration_chat.py',
    )

    def prepare(self, temp):
        src = temp / 'src'
        src.mkdir()
        shutil.copy2(REPO / 'naroth' / 'setup_verification.sh', src / 'setup_verification.sh')
        for name in self.FILES:
            (src / name).write_text('source-content-%s\n' % name)
        home = temp / 'home'
        home.mkdir()
        bin_dir = make_bin(temp, include=('systemctl',))
        log = temp / 'log.txt'
        return src, home, bin_dir, log

    def test_installer_writes_private_bundle_and_units(self):
        with tempfile.TemporaryDirectory() as tmp:
            temp = Path(tmp)
            src, home, bin_dir, log = self.prepare(temp)
            proc = run_bash(src / 'setup_verification.sh', temp, script_env(home, bin_dir, log))
            self.assertEqual(proc.returncode, 0, proc.stderr)
            self.assertEqual(proc.stderr, '')
            base = home / '.local/share/seth-verification'
            for name in self.FILES:
                installed = base / name
                self.assertTrue(installed.exists(), name)
                self.assertEqual(installed.read_text(), 'source-content-%s\n' % name)
                self.assertEqual(stat.S_IMODE(installed.stat().st_mode), 0o600)
            units = home / '.config/systemd/user'
            self.assertEqual((units / 'seth-verification.service').read_text(), """[Unit]
Description=Seth fixed local regression and website smoke check
[Service]
Type=oneshot
ExecStart=/usr/bin/python3 -I %h/.local/share/seth-verification/local_verification66.py
TimeoutStartSec=45
Nice=10
UMask=0077
NoNewPrivileges=true
""")
            self.assertEqual((units / 'seth-verification.timer').read_text(), """[Unit]
Description=Periodic Seth local verification
[Timer]
OnStartupSec=30s
OnUnitInactiveSec=15min
AccuracySec=30s
[Install]
WantedBy=timers.target
""")
            self.assertEqual(log.read_text().splitlines(), [
                'systemctl --user daemon-reload',
                'systemctl --user enable --now seth-verification.timer',
                'systemctl --user start seth-verification.service',
            ])
            self.assertEqual(
                proc.stdout,
                'Automatic local checks installed. Results: %s\n'
                % (home / '.local/share/seth-updates/verification.json'),
            )

    def test_failed_start_prints_retry_warning_and_still_succeeds(self):
        with tempfile.TemporaryDirectory() as tmp:
            temp = Path(tmp)
            src, home, bin_dir, log = self.prepare(temp)
            env = script_env(home, bin_dir, log, SYSTEMCTL_FAIL_MATCH='start seth-verification.service')
            proc = run_bash(src / 'setup_verification.sh', temp, env)
            self.assertEqual(proc.returncode, 0, proc.stderr)
            self.assertEqual(
                proc.stdout,
                'One or more checks failed or were unavailable; see verification.json.\n'
                'Automatic local checks installed. Results: %s\n'
                % (home / '.local/share/seth-updates/verification.json'),
            )


class SetupUpdatesScriptTests(TestCase):
    def prepare(self, temp, include=('gh', 'systemctl', 'xdg-open', 'python3')):
        src = temp / 'src'
        src.mkdir()
        shutil.copy2(REPO / 'naroth' / 'setup_updates.sh', src / 'setup_updates.sh')
        shutil.copy2(REPO / 'naroth' / 'release_updater.py', src / 'release_updater.py')
        home = temp / 'home'
        home.mkdir()
        bin_dir = make_bin(temp, include=include, python_mode='passthrough', real_python=sys.executable)
        log = temp / 'log.txt'
        return src, home, bin_dir, log

    def test_installer_writes_private_updater_units_and_desktop_entry(self):
        with tempfile.TemporaryDirectory() as tmp:
            temp = Path(tmp)
            src, home, bin_dir, log = self.prepare(temp)
            proc = run_bash(src / 'setup_updates.sh', temp, script_env(home, bin_dir, log))
            self.assertEqual(proc.returncode, 0, proc.stderr)
            self.assertEqual(proc.stderr, '')
            base = home / '.local/share/seth-updater'
            installed = base / 'release_updater.py'
            self.assertEqual(installed.read_bytes(), (REPO / 'naroth' / 'release_updater.py').read_bytes())
            self.assertEqual(stat.S_IMODE(installed.stat().st_mode), 0o600)
            units = home / '.config/systemd/user'
            self.assertEqual((units / 'seth-updater.service').read_text(), """[Unit]
Description=Seth update download and verification
[Service]
Type=oneshot
ExecStart=/usr/bin/python3 %h/.local/share/seth-updater/release_updater.py
TimeoutStartSec=300
Nice=10
UMask=0077
NoNewPrivileges=true
""")
            self.assertEqual((units / 'seth-updater.timer').read_text(), """[Unit]
Description=Check Seth's announced update channel
[Timer]
OnStartupSec=20s
OnUnitInactiveSec=5min
AccuracySec=15s
[Install]
WantedBy=timers.target
""")
            self.assertEqual(
                (home / '.local/share/applications/seth-updates.desktop').read_text(),
                '[Desktop Entry]\nType=Application\nName=Seth Updates\n'
                'Comment=Open staged packages and update status\n'
                'Exec=xdg-open "%s"\nIcon=system-software-update\n'
                'Terminal=false\nCategories=Utility;\n'
                % (home / '.local/share/seth-updates'),
            )
            self.assertEqual(log.read_text().splitlines(), [
                'gh auth status --hostname github.com',
                'systemctl --user daemon-reload',
                'systemctl --user enable --now seth-updater.timer',
                'systemctl --user start seth-updater.service',
            ])
            self.assertEqual(
                proc.stdout,
                'Seth Updates is in your application launcher. Packages are staged, not activated.\n',
            )

    def test_failed_first_update_prints_warning_and_still_succeeds(self):
        with tempfile.TemporaryDirectory() as tmp:
            temp = Path(tmp)
            src, home, bin_dir, log = self.prepare(temp)
            env = script_env(home, bin_dir, log, SYSTEMCTL_FAIL_MATCH='start seth-updater.service')
            proc = run_bash(src / 'setup_updates.sh', temp, env)
            self.assertEqual(proc.returncode, 0, proc.stderr)
            self.assertEqual(proc.stderr, 'First update check failed; the timer will retry.\n')
            self.assertEqual(
                proc.stdout,
                'Seth Updates is in your application launcher. Packages are staged, not activated.\n',
            )

    def test_missing_required_command_fails_before_creating_files(self):
        with tempfile.TemporaryDirectory() as tmp:
            temp = Path(tmp)
            src = temp / 'src'
            src.mkdir()
            shutil.copy2(REPO / 'naroth' / 'setup_updates.sh', src / 'setup_updates.sh')
            shutil.copy2(REPO / 'naroth' / 'release_updater.py', src / 'release_updater.py')
            home = temp / 'home'
            home.mkdir()
            bin_dir = make_bin(temp, include=('systemctl', 'xdg-open', 'python3'),
                               python_mode='passthrough', real_python=sys.executable)
            proc = run_bash(src / 'setup_updates.sh', temp, script_env(home, bin_dir, temp / 'log.txt'))
            self.assertNotEqual(proc.returncode, 0)
            self.assertEqual(proc.stderr, '')
            self.assertFalse((home / '.local/share/seth-updater').exists())

    def test_unauthenticated_github_cli_fails_before_creating_files(self):
        with tempfile.TemporaryDirectory() as tmp:
            temp = Path(tmp)
            src, home, bin_dir, log = self.prepare(temp)
            env = script_env(home, bin_dir, log, GH_AUTH_FAIL='1')
            proc = run_bash(src / 'setup_updates.sh', temp, env)
            self.assertNotEqual(proc.returncode, 0)
            self.assertEqual(proc.stderr, 'GitHub CLI is not authenticated.\n')
            self.assertFalse((home / '.local/share/seth-updater').exists())


class SetupDesktopScriptTests(TestCase):
    FILES = ('collaboration_room.py', 'collaboration_mailbox.py',
             'activity_monitor.py', 'report_bridge.py')

    def prepare(self, temp, include=('dropbox', 'systemctl', 'xdg-open', 'xdg-user-dir', 'python3', 'gh')):
        home = temp / 'home'
        root = home / 'Downloads/seth-native-v49/naroth'
        root.mkdir(parents=True)
        shutil.copy2(REPO / 'naroth' / 'setup_desktop.sh', root / 'setup_desktop.sh')
        for name in self.FILES:
            (root / name).write_text('# %s\n' % name)
        desktop = home / 'Desktop'
        desktop.mkdir()
        bin_dir = make_bin(temp, include=include)
        log = temp / 'log.txt'
        env = script_env(home, bin_dir, log, DESKTOP_DIR=desktop)
        return root, home, desktop, bin_dir, log, env

    def test_installer_writes_units_launcher_and_desktop_entry(self):
        with tempfile.TemporaryDirectory() as tmp:
            temp = Path(tmp)
            root, home, desktop, bin_dir, log, env = self.prepare(temp)
            proc = run_bash(root / 'setup_desktop.sh', temp, env)
            self.assertEqual(proc.returncode, 0, proc.stderr)
            self.assertEqual(proc.stderr, '')
            units = home / '.config/systemd/user'
            self.assertEqual((units / 'seth-room.service').read_text(), """[Unit]
Description=Seth Collaboration Room
PartOf=seth-stack.target

[Service]
Type=simple
ExecStart=/usr/bin/python3 %h/Downloads/seth-native-v49/naroth/collaboration_room.py
Restart=on-failure
RestartSec=5
Nice=10
UMask=0077

[Install]
WantedBy=default.target
""")
            self.assertEqual((units / 'seth-mailbox.service').read_text(), """[Unit]
Description=Seth GitHub Mailbox
PartOf=seth-stack.target

[Service]
Type=oneshot
ExecStart=/usr/bin/python3 %h/Downloads/seth-native-v49/naroth/collaboration_mailbox.py --destination %h/Dropbox/Seth-Bridge
TimeoutStartSec=40
Nice=10
UMask=0077
""")
            self.assertEqual((units / 'seth-activity.service').read_text(), """[Unit]
Description=Seth Activity Collector
PartOf=seth-stack.target

[Service]
Type=oneshot
ExecStart=/usr/bin/python3 %h/Downloads/seth-native-v49/naroth/activity_monitor.py collect
TimeoutStartSec=20
Nice=10
UMask=0077
""")
            self.assertEqual((units / 'seth-bridge.service').read_text(), """[Unit]
Description=Seth Selected Anubis Report Bridge
PartOf=seth-stack.target
ConditionPathExists=%h/Downloads/Anubis-V28-Retest.log

[Service]
Type=simple
ExecStart=/usr/bin/python3 %h/Downloads/seth-native-v49/naroth/report_bridge.py --project anubis --log %h/Downloads/Anubis-V28-Retest.log --destination %h/Dropbox/Seth-Bridge --watch 30
Restart=on-failure
RestartSec=10
Nice=10
UMask=0077

[Install]
WantedBy=default.target
""")
            self.assertEqual((units / 'seth-verification.service').exists(), False)
            self.assertEqual(log.read_text().splitlines(), [
                'dropbox start',
                'dropbox autostart y',
                'systemctl --user daemon-reload',
                'systemctl --user enable seth-stack.target',
                'systemctl --user start seth-stack.target',
                'systemctl --user restart seth-room.service seth-mailbox.timer seth-activity.timer seth-bridge.service',
                'systemctl --user start seth-mailbox.service seth-activity.service',
                'dropbox start',
                'systemctl --user start seth-stack.target seth-room.service seth-mailbox.timer seth-activity.timer seth-bridge.service',
                'xdg-open http://127.0.0.1:8766/',
            ])
            launcher = home / '.local/bin/seth-launch'
            self.assertEqual(stat.S_IMODE(launcher.stat().st_mode), 0o700)
            self.assertEqual(launcher.read_text(), """#!/usr/bin/env bash
dropbox start >/dev/null 2>&1 || true
systemctl --user start seth-stack.target seth-room.service seth-mailbox.timer seth-activity.timer seth-bridge.service || exit 1
exec xdg-open http://127.0.0.1:8766/
""")
            app_desktop = home / '.local/share/applications/seth.desktop'
            self.assertEqual(stat.S_IMODE(app_desktop.stat().st_mode), 0o644)
            expected_desktop = """[Desktop Entry]
Type=Application
Name=Seth
Comment=Open the local Seth collaboration room
Exec="%s/.local/bin/seth-launch"
Icon=applications-development
Terminal=false
Categories=Development;Utility;
StartupNotify=false
""" % home
            self.assertEqual(app_desktop.read_text(), expected_desktop)
            copied = desktop / 'Seth.desktop'
            self.assertEqual(copied.read_text(), expected_desktop)
            self.assertEqual(stat.S_IMODE(copied.stat().st_mode), 0o755)
            lines = proc.stdout.splitlines()
            self.assertEqual(lines[0].startswith('Seth installed. Previous service settings: '), True)
            backup = Path(lines[0].split(': ', 1)[1])
            self.assertEqual(backup.parent, units)
            self.assertTrue(backup.is_dir())
            self.assertEqual(lines[1:], ['Search for Seth in the application launcher, or open http://127.0.0.1:8766/.'])

    def test_collector_failure_prints_warning_and_still_launches(self):
        with tempfile.TemporaryDirectory() as tmp:
            temp = Path(tmp)
            root, home, desktop, bin_dir, log, env = self.prepare(temp)
            env['SYSTEMCTL_FAIL_MATCH'] = 'start seth-mailbox.service seth-activity.service'
            proc = run_bash(root / 'setup_desktop.sh', temp, env)
            self.assertEqual(proc.returncode, 0, proc.stderr)
            self.assertEqual(proc.stderr, '')
            lines = proc.stdout.splitlines()
            self.assertEqual(len(lines), 3)
            self.assertEqual(lines[0], 'A collector failed; check the room status.')
            self.assertTrue(lines[1].startswith('Seth installed. Previous service settings: '))
            backup = Path(lines[1].split(': ', 1)[1])
            self.assertEqual(backup.parent, home / '.config/systemd/user')
            self.assertTrue(backup.is_dir())
            self.assertEqual(lines[2], 'Search for Seth in the application launcher, or open http://127.0.0.1:8766/.')
            self.assertIn('xdg-open http://127.0.0.1:8766/', log.read_text().splitlines())

    def test_missing_required_command_fails_with_message(self):
        with tempfile.TemporaryDirectory() as tmp:
            temp = Path(tmp)
            root, home, desktop, bin_dir, log, env = self.prepare(
                temp, include=('systemctl', 'xdg-open', 'xdg-user-dir', 'python3', 'gh'))
            proc = run_bash(root / 'setup_desktop.sh', temp, env)
            self.assertNotEqual(proc.returncode, 0)
            self.assertEqual(proc.stderr, 'Missing dropbox\n')
            self.assertFalse((home / '.config/systemd/user/seth-room.service').exists())

    def test_wrong_checkout_location_is_rejected(self):
        with tempfile.TemporaryDirectory() as tmp:
            temp = Path(tmp)
            home = temp / 'home'
            wrong = temp / 'elsewhere'
            home.mkdir()
            wrong.mkdir()
            shutil.copy2(REPO / 'naroth' / 'setup_desktop.sh', wrong / 'setup_desktop.sh')
            for name in self.FILES:
                (wrong / name).write_text('# %s\n' % name)
            bin_dir = make_bin(temp, include=('dropbox', 'systemctl', 'xdg-open', 'xdg-user-dir', 'python3', 'gh'))
            proc = run_bash(wrong / 'setup_desktop.sh', temp, script_env(home, bin_dir, temp / 'log.txt'))
            self.assertNotEqual(proc.returncode, 0)
            self.assertEqual(proc.stderr, 'Run from the existing ~/Downloads/seth-native-v49 checkout.\n')
            self.assertFalse((home / '.config/systemd/user/seth-room.service').exists())


class NarothInstallScriptTests(TestCase):
    def prepare(self, temp):
        src = temp / 'src'
        src.mkdir()
        shutil.copy2(REPO / 'naroth' / 'install.sh', src / 'install.sh')
        for path in (REPO / 'naroth').glob('*.py'):
            shutil.copy2(path, src / path.name)
        for path in (REPO / 'naroth').glob('*.jsonl'):
            shutil.copy2(path, src / path.name)
        shutil.copytree(REPO / 'naroth' / 'tests', src / 'tests')
        seed = src / 'seed'
        seed.mkdir()
        seed_files = {
            'best.pt': b'dev-best-bytes\n',
            'latest.pt': b'dev-latest-bytes\n',
            'reading.pt': b'reading-bytes\n',
            'metrics.jsonl': b'{"metric":1}\n',
            'composition-best.pt': b'composition-best-bytes\n',
            'composition-latest.pt': b'composition-latest-bytes\n',
            'composition-metrics.jsonl': b'{"composition":2}\n',
        }
        for name, data in seed_files.items():
            (seed / name).write_bytes(data)
        home = temp / 'home'
        home.mkdir()
        bin_dir = make_bin(temp, include=('python3',), python_mode='record')
        log = temp / 'log.txt'
        env = script_env(home, bin_dir, log,
                         SETH_USE_SYSTEM_PYTHON='1',
                         SETH_NATIVE_HOME=home / '.local/share/seth-native')
        return src, home, bin_dir, log, env, seed_files

    def test_installer_copies_files_sets_private_seeds_and_installs_launcher(self):
        with tempfile.TemporaryDirectory() as tmp:
            temp = Path(tmp)
            src, home, bin_dir, log, env, seed_files = self.prepare(temp)
            proc = run_bash(src / 'install.sh', temp, env)
            self.assertEqual(proc.returncode, 0, proc.stderr)
            self.assertEqual(proc.stderr, '')
            app = home / '.local/share/seth-native-v49/app'
            state = home / '.local/share/seth-native'
            latest = app / 'seed/latest.pt'
            self.assertEqual(latest.read_bytes(), seed_files['latest.pt'])
            self.assertEqual(stat.S_IMODE(latest.stat().st_mode), 0o600)
            self.assertEqual((app / 'seed/reading.pt').read_bytes(), seed_files['reading.pt'])
            self.assertEqual(stat.S_IMODE((app / 'seed/reading.pt').stat().st_mode), 0o600)
            self.assertEqual((app / 'acorn.py').read_bytes(), (src / 'acorn.py').read_bytes())
            self.assertEqual(stat.S_IMODE((app / 'acorn.py').stat().st_mode), 0o644)
            self.assertTrue((app / 'test_acorn.py').is_file())
            self.assertEqual((app / '.system-python').read_text(), str(bin_dir / 'python3') + '\n')
            for name in ('best.pt', 'latest.pt', 'metrics.jsonl'):
                self.assertEqual((state / 'development-v49' / name).read_bytes(), seed_files[name])
            expected_composition = {
                'best.pt': seed_files['composition-best.pt'],
                'latest.pt': seed_files['composition-latest.pt'],
                'metrics.jsonl': seed_files['composition-metrics.jsonl'],
            }
            for name, data in expected_composition.items():
                installed = state / 'composition-v49' / name
                self.assertEqual(installed.read_bytes(), data)
                self.assertEqual(stat.S_IMODE(installed.stat().st_mode), 0o600)
            launcher = home / '.local/bin/seth-native49'
            self.assertEqual(stat.S_IMODE(launcher.stat().st_mode) & 0o111, 0o111)
            calls = log.read_text().splitlines()
            self.assertEqual(calls[-1], 'python3 %s info' % (app / 'native.py'))
            self.assertEqual(
                proc.stdout,
                'Installed: %s\n' % (home / '.local/bin/seth-native49'),
            )

    def test_launcher_maps_adaptive_and_composition_train_arguments(self):
        with tempfile.TemporaryDirectory() as tmp:
            temp = Path(tmp)
            src, home, bin_dir, log, env, seed_files = self.prepare(temp)
            proc = run_bash(src / 'install.sh', temp, env)
            self.assertEqual(proc.returncode, 0, proc.stderr)
            app = home / '.local/share/seth-native-v49/app'
            state = home / '.local/share/seth-native'
            launcher = home / '.local/bin/seth-native49'
            log.write_text('')
            first = subprocess.run([str(launcher), 'info'], cwd=str(temp), env=env,
                                   text=True, capture_output=True, timeout=20, check=True)
            self.assertEqual(first.stderr, '')
            self.assertEqual(
                log.read_text().splitlines()[-1],
                'python3 %s info' % (app / 'native.py'),
            )
            log.write_text('')
            second = subprocess.run([str(launcher), 'adaptive', '--check'], cwd=str(temp), env=env,
                                    text=True, capture_output=True, timeout=20, check=True)
            self.assertEqual(second.stderr, '')
            self.assertEqual(
                log.read_text().splitlines()[-1],
                'python3 %s --check' % (app / 'adaptive.py'),
            )
            log.write_text('')
            third = subprocess.run([str(launcher), 'composition-train', '--epochs', '2'], cwd=str(temp), env=env,
                                   text=True, capture_output=True, timeout=20, check=True)
            self.assertEqual(third.stderr, '')
            self.assertEqual(
                log.read_text().splitlines()[-1],
                'python3 %s train --output %s --model %s --epochs 2'
                % (app / 'intelligence.py', state / 'composition-v49', state / 'development-v49/best.pt'),
            )

    def test_incomplete_existing_specialist_directory_is_preserved(self):
        with tempfile.TemporaryDirectory() as tmp:
            temp = Path(tmp)
            src, home, bin_dir, log, env, seed_files = self.prepare(temp)
            specialist = home / '.local/share/seth-native/composition-v49'
            specialist.mkdir(parents=True)
            (specialist / 'best.pt').write_bytes(b'preserved-best\n')
            proc = run_bash(src / 'install.sh', temp, env)
            self.assertNotEqual(proc.returncode, 0)
            self.assertEqual(proc.stderr, 'Existing specialist directory incomplete; preserved.\n')
            self.assertEqual((specialist / 'best.pt').read_bytes(), b'preserved-best\n')
            self.assertEqual(sorted(path.name for path in specialist.iterdir()), ['best.pt'])


class InstallServiceScriptTests(TestCase):
    def prepare(self, temp):
        src = temp / 'src'
        shutil.copytree(REPO / 'ios-companion', src, ignore=shutil.ignore_patterns('tests'))
        home = temp / 'home'
        home.mkdir()
        bin_dir = make_bin(temp, include=('systemctl', 'python3'),
                           python_mode='passthrough', real_python=sys.executable)
        log = temp / 'log.txt'
        env = script_env(home, bin_dir, log)
        return src, home, bin_dir, log, env

    def make_prior(self, home, sequence):
        prior = home / '.local/share/seth-ios/releases/prior'
        prior.mkdir(parents=True)
        manifest = json.loads((REPO / 'ios-companion/update-manifest.json').read_text())
        manifest['sequence'] = sequence
        allowed = [name for name in manifest['files']]
        for name in allowed:
            shutil.copy2(REPO / 'ios-companion' / name, prior / name)
        (prior / 'update-manifest.json').write_text(json.dumps(manifest))
        current = home / '.local/share/seth-ios/current'
        current.symlink_to(prior)
        return prior

    def release_path(self, home):
        return home / '.local/share/seth-ios/releases/0.7.2-initial'

    def assert_installed_release(self, home, src):
        release = self.release_path(home)
        self.assertTrue(release.is_dir())
        for name in ('server.py', 'monitor.py', 'updater.py', 'index.html', 'app.js',
                     'style.css', 'sw.js', 'manifest.webmanifest', 'icon.svg',
                     'icon-192.png', 'icon-512.png', 'update-manifest.json'):
            installed = release / name
            self.assertEqual(installed.read_bytes(), (src / name).read_bytes(), name)
            self.assertEqual(stat.S_IMODE(installed.stat().st_mode), 0o600, name)
        current = home / '.local/share/seth-ios/current'
        self.assertTrue(current.is_symlink())
        self.assertEqual(current.resolve(), release.resolve())

    def test_fresh_install_creates_private_release_units_and_service(self):
        with tempfile.TemporaryDirectory() as tmp:
            temp = Path(tmp)
            src, home, bin_dir, log, env = self.prepare(temp)
            proc = run_bash(src / 'install_service.sh', temp, env)
            self.assertEqual(proc.returncode, 0, proc.stderr)
            self.assertEqual(proc.stderr, '')
            app = home / '.local/share/seth-ios'
            for folder in (app, app / 'releases', app / 'updates', home / '.config/seth-ios'):
                self.assertEqual(stat.S_IMODE(folder.stat().st_mode), 0o700, folder)
            self.assert_installed_release(home, src)
            units = home / '.config/systemd/user'
            self.assertEqual((units / 'seth-ios.service').read_text(), """[Unit]
Description=Seth.iOS v0.7.2 private bridge + host telemetry collector
After=network.target

[Service]
Type=simple
ExecStart=/usr/bin/python3 %h/.local/share/seth-ios/current/server.py --host 127.0.0.1 --port 8787
WorkingDirectory=%h/.local/share/seth-ios/current
Restart=on-failure
RestartSec=5
UMask=0077
NoNewPrivileges=true
PrivateTmp=true

[Install]
WantedBy=default.target
""")
            self.assertEqual((units / 'seth-ios-updater.service').read_text(), """[Unit]
Description=Seth.iOS pinned GitHub update check and atomic activation
After=network-online.target

[Service]
Type=oneshot
ExecStart=/usr/bin/python3 %h/.local/share/seth-ios/current/updater.py
UMask=0077
NoNewPrivileges=true
PrivateTmp=true
TimeoutStartSec=200
""")
            self.assertEqual((units / 'seth-ios-updater.timer').read_text(), """[Unit]
Description=Check for Seth.iOS updates every 15 minutes

[Timer]
OnBootSec=2min
OnUnitActiveSec=15min
RandomizedDelaySec=30s
Persistent=true
Unit=seth-ios-updater.service

[Install]
WantedBy=timers.target
""")
            self.assertEqual(log.read_text().splitlines(), [
                'systemctl --user daemon-reload',
                'systemctl --user enable --now seth-ios.service',
                'systemctl --user restart seth-ios.service',
                'systemctl --user enable --now seth-ios-updater.timer',
                'probe',
            ])
            self.assertEqual(proc.stdout, """Seth.iOS v0.7.2 installed on 127.0.0.1:8787; local host telemetry collects every 2s.
A private HTTPS proxy is required for the iPhone; service worker updates its UI after host activation.
GitHub source updates run via gh authentication and a 15-minute user timer.
Pairing token: cat ~/.config/seth-ios/token (do not publish).
""")

    def test_unmanaged_current_entry_is_preserved(self):
        with tempfile.TemporaryDirectory() as tmp:
            temp = Path(tmp)
            src, home, bin_dir, log, env = self.prepare(temp)
            app = home / '.local/share/seth-ios'
            (app / 'releases').mkdir(parents=True)
            (app / 'current').write_text('unmanaged\n')
            proc = run_bash(src / 'install_service.sh', temp, env)
            self.assertNotEqual(proc.returncode, 0)
            self.assertEqual(proc.stderr, 'Existing unmanaged installation preserved; refusing to replace.\n')
            self.assertEqual((app / 'current').read_text(), 'unmanaged\n')
            self.assertFalse(self.release_path(home).exists())

    def test_probe_failure_removes_new_current_link_and_stops_service(self):
        with tempfile.TemporaryDirectory() as tmp:
            temp = Path(tmp)
            src, home, bin_dir, log, env = self.prepare(temp)
            env['PROBE_RC'] = '1'
            proc = run_bash(src / 'install_service.sh', temp, env)
            self.assertNotEqual(proc.returncode, 0)
            self.assertEqual(proc.stderr, 'Seth.iOS startup verification failed; previous installation restored.\n')
            self.assertFalse((home / '.local/share/seth-ios/current').exists())
            self.assertEqual(log.read_text().splitlines(), [
                'systemctl --user daemon-reload',
                'systemctl --user enable --now seth-ios.service',
                'systemctl --user restart seth-ios.service',
                'systemctl --user enable --now seth-ios-updater.timer',
                'probe',
                'systemctl --user stop seth-ios.service',
            ])

    def test_older_installed_sequence_is_replaced_by_new_release(self):
        with tempfile.TemporaryDirectory() as tmp:
            temp = Path(tmp)
            src, home, bin_dir, log, env = self.prepare(temp)
            prior = self.make_prior(home, 10)
            proc = run_bash(src / 'install_service.sh', temp, env)
            self.assertEqual(proc.returncode, 0, proc.stderr)
            self.assert_installed_release(home, src)
            self.assertNotEqual((home / '.local/share/seth-ios/current').resolve(), prior.resolve())
            self.assertIn('systemctl --user restart seth-ios.service', log.read_text().splitlines())

    def test_newer_installed_sequence_refuses_downgrade(self):
        with tempfile.TemporaryDirectory() as tmp:
            temp = Path(tmp)
            src, home, bin_dir, log, env = self.prepare(temp)
            prior = self.make_prior(home, 12)
            proc = run_bash(src / 'install_service.sh', temp, env)
            self.assertNotEqual(proc.returncode, 0)
            self.assertEqual(proc.stderr, 'Refusing to downgrade Seth.iOS\n')
            self.assertEqual((home / '.local/share/seth-ios/current').resolve(), prior.resolve())
            self.assertFalse(self.release_path(home).exists())


if __name__ == '__main__':
    import unittest
    unittest.main()
