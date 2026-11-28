"""Append bounded, secret-free deployment results."""
from datetime import datetime, timezone
import json
import os
from pathlib import Path
import sys

directory, stage, outcome, status = sys.argv[1:]
path = Path(directory) / 'deploy.jsonl'
path.parent.mkdir(mode=0o700, exist_ok=True)
if path.exists() and path.stat().st_size >= 2 * 1024 * 1024:
    path.replace(path.with_suffix('.jsonl.1'))
with path.open('a') as stream:
    stream.write(json.dumps({
        'time': datetime.now(timezone.utc).isoformat(),
        'sha': os.environ.get('TARGET_SHA'),
        'run': os.environ.get('GITHUB_RUN_ID'),
        'stage': stage, 'outcome': outcome, 'status': int(status),
    }) + '\n')
