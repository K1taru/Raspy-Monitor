#!/usr/bin/env python3
"""Zip the skill's source, assets, and tests without caches or deployment fixtures."""
import argparse
from pathlib import Path
import zipfile

parser = argparse.ArgumentParser(description=__doc__)
parser.add_argument('output', type=Path)
args = parser.parse_args()
root = Path(__file__).resolve().parents[1]
paths = [root / 'SKILL.md']
for directory in ('agents', 'assets', 'references', 'scripts', 'tests'):
    paths.extend(path for path in (root / directory).rglob('*')
                 if path.is_file() and not path.is_symlink() and path.suffix != '.pyc'
                 and path.resolve() != args.output.resolve()
                 and not any(part.startswith('.') or part == '__pycache__' for part in path.relative_to(root).parts))
with zipfile.ZipFile(args.output, 'w', compression=zipfile.ZIP_DEFLATED) as package:
    for path in sorted(paths):
        package.write(path, Path(root.name) / path.relative_to(root))
print(args.output)
