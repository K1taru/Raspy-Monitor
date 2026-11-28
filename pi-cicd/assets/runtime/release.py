"""Manage deployment state and unpack a commit-bound hosted artifact."""
import json
import os
from pathlib import Path, PurePosixPath
import re
import sys
import tarfile


def check(condition, message):
    if not condition:
        raise ValueError(message)


def write(path, sha, image):
    check(re.fullmatch(r'[0-9a-f]{40}', sha), 'invalid state SHA')
    check(not image or re.fullmatch(r'ghcr.io/k1taru/[a-z0-9_.-]+@sha256:[0-9a-f]{64}', image), 'invalid state digest')
    temporary = path.with_suffix('.tmp')
    with temporary.open('w') as handle:
        json.dump({'sha': sha, 'image': image}, handle)
        handle.flush()
        os.fsync(handle.fileno())
    temporary.replace(path)
    fd = os.open(path.parent, os.O_DIRECTORY)
    try:
        os.fsync(fd)
    finally:
        os.close(fd)


def unpack(archive, destination, sha):
    destination = Path(destination).resolve()
    with tarfile.open(archive) as bundle:
        members = bundle.getmembers()
        marker = bundle.getmember('PI_BUILD_SHA')
        check(marker.isfile() and marker.size == 41, 'invalid artifact marker')
        check(bundle.extractfile(marker).read().decode().strip() == sha, 'artifact SHA mismatch')
        check(len(members) < 50000 and sum(m.size for m in members) < 1024**3, 'artifact too large')
        seen = set()
        for member in members:
            path = PurePosixPath(member.name)
            check(not path.is_absolute() and '..' not in path.parts, 'invalid archive path')
            check(member.isfile() and path not in seen and path.parts, 'unexpected member type or duplicate')
            check(not {'.git', '.venv', 'node_modules', '.github'}.intersection(path.parts), 'forbidden archive path')
            target = destination / path
            check(target.resolve() == target, 'archive would follow a symlink')
            seen.add(path)
        bundle.extractall(destination, filter='data')


if __name__ == '__main__':
    command, *args = sys.argv[1:]
    if command == 'unpack':
        unpack(*args)
    elif command == 'write':
        write(Path(args[0]), *args[1:])
    elif command == 'read':
        value = json.loads(Path(args[0]).read_text())[args[1]]
        pattern = r'[0-9a-f]{40}' if args[1] == 'sha' else r'(?:ghcr.io/k1taru/[a-z0-9_.-]+@sha256:[0-9a-f]{64})?'
        check(re.fullmatch(pattern, value), 'invalid stored version')
        print(value)
    else:
        raise SystemExit('unknown release command')
