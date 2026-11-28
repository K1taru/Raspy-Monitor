"""Archive only explicit build outputs, plus a marker for the tested commit."""
import io
import os
from pathlib import Path
import sys
import tarfile

root = Path.cwd()
with tarfile.open(Path(os.environ['RUNNER_TEMP']) / 'release.tgz', 'w:gz') as archive:
    marker = os.environ['GITHUB_SHA'].encode() + b'\n'
    info = tarfile.TarInfo('PI_BUILD_SHA')
    info.size = len(marker)
    archive.addfile(info, io.BytesIO(marker))
    for entry in sys.argv[1].split():
        path = Path(entry)
        if path.is_absolute() or '..' in path.parts or not path.parts or not path.exists():
            raise ValueError('invalid or missing build output')
        for item in path.rglob('*') if path.is_dir() else [path]:
            if item.is_symlink() or not item.resolve().is_relative_to(root):
                raise ValueError('build output links are unsupported')
            if item.is_file():
                archive.add(item, arcname=str(item), recursive=False)
