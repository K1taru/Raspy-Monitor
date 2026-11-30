"""Discover operator-enrolled Pi deployments, outside fetched releases."""

import json
import os
import re
import stat
from dataclasses import dataclass
from pathlib import Path


OWNER = 'K1taru'
RASPY_NAME = 'Raspy-Monitor'
RELEASE_ROOT = Path(__file__).resolve().parents[2]
PROJECT_NAME = re.compile(r'[A-Za-z0-9][A-Za-z0-9_-]{0,79}')
WORKFLOW_NAME = re.compile(r'[A-Za-z0-9][A-Za-z0-9_.-]{0,79}\.ya?ml')
PROBE_PATH = re.compile(r'/[A-Za-z0-9/_-]{0,127}')


@dataclass(frozen=True)
class Project:
    name: str
    root: Path | None
    workflow: str = 'release.yml'
    deployment_source: str = ''
    app_service: bool = False
    allow_pull: bool = False
    readiness: tuple[int, str] | None = None

    @property
    def repository(self):
        return f'{OWNER}/{self.name}'

    @property
    def slug(self):
        return self.name.lower()

    @property
    def pull_unit(self):
        return f'{self.slug}-pull.service'

    @property
    def timer_unit(self):
        return f'{self.slug}-pull.timer'

    @property
    def app_unit(self):
        return f'{self.slug}.service' if self.app_service else None


def deployment_root():
    releases = RELEASE_ROOT.parent
    if (re.fullmatch(r'[0-9a-f]{40}', RELEASE_ROOT.name) and releases.name == 'releases'
            and releases.parent.name == '.deploy'):
        return releases.parent
    return None


def trusted(info, kind):
    return kind(info.st_mode) and info.st_uid == os.getuid() and not info.st_mode & 0o022


def descriptor(root):
    for directory in (root.parent, root, root / 'config'):
        if not trusted(directory.lstat(), stat.S_ISDIR):
            return None
    fd = os.open(root / 'config' / 'monitor.json', os.O_RDONLY | os.O_NOFOLLOW | os.O_NONBLOCK)
    with os.fdopen(fd, 'rb') as stream:
        if not trusted(os.fstat(stream.fileno()), stat.S_ISREG):
            return None
        raw = stream.read(4097)
    return json.loads(raw) if len(raw) <= 4096 else None


def enrolled_project(clone):
    if not PROJECT_NAME.fullmatch(clone.name) or clone.name.lower() == RASPY_NAME.lower():
        return None
    root = clone / '.deploy'
    try:
        config = descriptor(root)
    except (OSError, ValueError, RecursionError):
        return None
    valid_keys = {'version', 'workflow', 'app_service', 'allow_pull', 'readiness'}
    if (not isinstance(config, dict) or config.keys() - valid_keys
            or type(config.get('version')) is not int or config['version'] != 1):
        return None
    workflow = config.get('workflow', 'release.yml')
    app_service = config.get('app_service', False)
    allow_pull = config.get('allow_pull', False)
    if (not isinstance(workflow, str) or not WORKFLOW_NAME.fullmatch(workflow)
            or type(app_service) is not bool or type(allow_pull) is not bool):
        return None
    probe = config.get('readiness')
    if probe is not None:
        if not isinstance(probe, dict) or probe.keys() != {'port', 'path'}:
            return None
        port, path = probe['port'], probe['path']
        if (type(port) is not int or not 1 <= port <= 65535 or not isinstance(path, str)
                or not PROBE_PATH.fullmatch(path) or path.startswith('//')):
            return None
        probe = (port, path)
    return Project(clone.name, root, workflow, f'{clone.name.lower()}-pull', app_service, allow_pull, probe)


def projects():
    root = deployment_root()
    raspy = Project(RASPY_NAME, root, deployment_source='raspy-monitor-pull',
                    app_service=True, allow_pull=root is not None)
    registered = {raspy.name: raspy}
    if root is None:
        return registered
    try:
        clones = sorted(root.parent.parent.iterdir())
    except OSError:
        return registered
    candidates = [project for clone in clones if (project := enrolled_project(clone))]
    # Reject ambiguous targets, including case-only duplicate repository names.
    targets = [(project, {project.pull_unit, project.timer_unit, project.app_unit} - {None})
               for project in [raspy, *candidates]]
    for project, units in targets[1:]:
        if not any(units & other_units for other, other_units in targets if other != project):
            registered[project.name] = project
    return registered
