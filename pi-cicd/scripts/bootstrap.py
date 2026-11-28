#!/usr/bin/env python3
"""Install a reviewed release and user unit from inside a project clone."""
import argparse
import pwd
import os
from pathlib import Path
import re
import shlex
import shutil
import subprocess

RUNTIME = Path(__file__).resolve().parents[1] / 'assets/runtime'


def run(*args, **kwargs):
    return subprocess.run(args, check=True, text=True, **kwargs)


def unit_arg(value):
    return '"' + value.replace('\\', '\\\\').replace('"', '\\"').replace('%', '%%').replace('$', '$$') + '"'


def unit_path(path):
    value = str(path)
    if not path.is_absolute() or any(ord(char) < 32 or ord(char) == 127 for char in value):
        raise ValueError(f'invalid systemd path: {value!r}')
    return value.replace('%', '%%')


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--app-id', required=True)
    parser.add_argument('--type', choices=('node', 'python'), required=True)
    parser.add_argument('--health-url', required=True)
    parser.add_argument('--artifact', type=Path, required=True)
    parser.add_argument('--env-file', type=Path)
    parser.add_argument('--prepare-command', type=Path, help='Reviewed executable run in each prepared release')
    parser.add_argument('--exec', nargs=argparse.REMAINDER, required=True,
                        help='Command and args. Use {current}, {config}, {data}, {logs} for absolute paths.')
    args = parser.parse_args()
    repo = Path.cwd().resolve()
    expected = Path.home() / 'srv/source'
    if repo.parent != expected or not (repo / '.git').is_dir():
        parser.error(f'run from a Git clone directly under {expected}')
    for value in (args.app_id, repo.name):
        if not re.fullmatch(r'[A-Za-z0-9][A-Za-z0-9_.-]{0,99}', value):
            parser.error('invalid app ID or clone name')
    if args.app_id != args.app_id.lower() or not args.exec:
        parser.error('use a lowercase app ID and supply a start command')
    if not re.fullmatch(r'http://127\.0\.0\.1:[0-9]+/[^\s]*', args.health_url):
        parser.error('provide a localhost HTTP probe URL with an explicit port')
    if os.geteuid() == 0:
        parser.error('run as the application user')
    user_unit_dir = Path(os.environ.get('XDG_CONFIG_HOME', Path.home() / '.config')) / 'systemd/user'
    unit_name = f'{args.app_id}.service'
    unit_file = user_unit_dir / unit_name
    index = expected.parent / 'systemd'
    state = repo / '.deploy'
    paths = {name: state / name for name in ('current', 'config', 'data', 'logs', 'releases', 'tools')}
    env_file = paths['config'] / '.env'
    os.umask(0o077)
    for path in (state, *(p for n, p in paths.items() if n != 'current'), index, user_unit_dir):
        if path.is_symlink():
            parser.error(f'refusing to use a symlink as a directory: {path}')
        path.mkdir(mode=0o700, parents=True, exist_ok=True)
    exclude = repo / '.git/info/exclude'
    exclude.parent.mkdir(exist_ok=True)
    with exclude.open('a+') as stream:
        stream.seek(0)
        if '/.deploy/' not in stream.read().splitlines():
            stream.write('\n/.deploy/\n')
    if env_file.is_symlink():
        parser.error('production .env must be a regular file')
    if not env_file.exists():
        if args.env_file:
            with env_file.open('xb') as output, args.env_file.open('rb') as source:
                shutil.copyfileobj(source, output)
        else:
            env_file.touch(mode=0o600, exist_ok=False)
            print(f'Created {env_file}. Fill in required settings and rerun bootstrap.')
            return
    env_file.chmod(0o600)
    run('systemctl', '--user', 'show-environment', stdout=subprocess.DEVNULL)
    if (state / 'last-good.json').is_file():
        run('systemctl', '--user', 'is-active', '--quiet', unit_name)
        print(f'{unit_name} already bootstrapped. Deploy new versions through the release workflow.')
        return
    if unit_file.exists() or unit_file.is_symlink() or paths['current'].is_symlink():
        parser.error('existing unit or release pointer requires review before bootstrap')
    sha = run('git', 'rev-parse', 'HEAD', capture_output=True).stdout.strip()
    release = paths['releases'] / sha
    tools = paths['tools']
    if args.prepare_command:
        shutil.copyfile(args.prepare_command, tools / 'prepare')
        (tools / 'prepare').chmod(0o700)
    shutil.copytree(RUNTIME, tools, dirs_exist_ok=True)
    config = {
        'PROJECT': args.app_id, 'REPO_NAME': repo.name, 'KIND': args.type,
        'DEPLOY_USER': pwd.getpwuid(os.getuid()).pw_name,
        'REPO_PATH': str(repo), 'SERVICE': unit_name, 'HEALTH_URL': args.health_url,
        'HEALTH_COMMAND': '', 'PREPARE_COMMAND': str(tools / 'prepare') if args.prepare_command else '',
        'RUNNER_ROOT': str(Path.home() / 'actions-runner'),
        'BACKUP_DIR': str(expected.parent / 'backups' / args.app_id), 'MIN_FREE_KB': '2097152',
    }
    (tools / 'config.env').write_text(''.join(f'{key}={shlex.quote(value)}\n' for key, value in config.items()))
    argv = [part.format_map({key: str(value) for key, value in paths.items()}) for part in args.exec]
    # The executable is an absolute path in this app's release.
    if not argv[0].startswith(str(paths['current']) + '/'):
        parser.error('start command must use an executable under {current}')
    command = ' '.join(map(unit_arg, argv))
    unit = (
        f'[Unit]\nDescription={args.app_id}\n\n[Service]\nType=simple\n'
        f'WorkingDirectory={unit_path(paths["current"])}\n'
        f'EnvironmentFile={unit_path(env_file)}\nExecStart={command}\n'
        'Restart=on-failure\nRestartSec=5\nNoNewPrivileges=yes\nUMask=0077\n'
        '\n[Install]\nWantedBy=default.target\n'
    )
    link = index / unit_name
    if os.path.lexists(link):
        parser.error(f'unit index entry already exists: {link}')
    added = installed = linked = False
    try:
        run('git', '-c', 'core.hooksPath=/dev/null', 'worktree', 'add', '--detach', str(release), sha)
        added = True
        run('python3', str(tools / 'release.py'), 'unpack', str(args.artifact.resolve()), str(release), sha)
        run('bash', '-c', 'source "$1"; deps "$2"; switch_release "$3"', 'bootstrap',
            str(tools / 'common.sh'), str(release), sha)
        with unit_file.open('x') as stream:
            installed = True
            stream.write(unit)
        run('systemctl', '--user', 'daemon-reload')
        run('systemctl', '--user', 'enable', '--now', unit_name)
        run('bash', '-c', 'source "$1"; health', 'bootstrap', str(tools / 'common.sh'))
        link.symlink_to(unit_file)
        linked = True
        run('python3', str(tools / 'release.py'), 'write', str(state / 'last-good.json'), sha, '')
    except (OSError, subprocess.CalledProcessError):
        if installed:
            stopped = subprocess.run(['systemctl', '--user', 'disable', '--now', unit_name]).returncode == 0
            if not stopped:
                raise RuntimeError(f'Could not stop {unit_name}; inspect it before retrying')
            unit_file.unlink(missing_ok=True)
            subprocess.run(['systemctl', '--user', 'daemon-reload'])
        if linked:
            link.unlink()
        paths['current'].unlink(missing_ok=True)
        if added:
            run('git', 'worktree', 'remove', '--force', str(release))
        raise
    print(f'{unit_name} is healthy at {args.health_url}')


if __name__ == '__main__':
    main()
