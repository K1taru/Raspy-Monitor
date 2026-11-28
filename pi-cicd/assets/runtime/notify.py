"""Send a bounded ntfy request without printing credentials or response bodies."""
import os
import sys
import time
import urllib.error
import urllib.request
from urllib.parse import urlsplit


class NoRedirect(urllib.request.HTTPRedirectHandler):
    def redirect_request(self, *args, **kwargs):
        return None


def notify(stage, outcome, repo=None, sha=None):
    url = os.environ.get('NTFY_URL', '')
    token = os.environ.get('NTFY_TOKEN', '')
    repo = repo or os.environ.get('GITHUB_REPOSITORY', 'unknown')
    sha = sha or os.environ.get('GITHUB_SHA', 'unknown')
    destination = urlsplit(url)
    if destination.scheme != 'https' or not destination.hostname or destination.username or not token:
        print('::error::ntfy HTTPS topic or publish token missing', file=sys.stderr)
        return False
    message = f'repo={repo} sha={sha} stage={stage} outcome={outcome}'
    opener = urllib.request.build_opener(NoRedirect())
    for attempt in range(3):
        try:
            request = urllib.request.Request(url, data=message.encode(), headers={
                'Content-Type': 'text/plain; charset=utf-8', 'Authorization': f'Bearer {token}'})
            with opener.open(request, timeout=8) as response:
                if 200 <= response.status < 300:
                    return True
        except (OSError, ValueError):
            pass
        if attempt < 2:
            time.sleep(2 ** attempt)
    print('::error::ntfy delivery failed', file=sys.stderr)
    return False


if __name__ == '__main__':
    sys.exit(0 if notify(sys.argv[1], sys.argv[2]) else 1)
