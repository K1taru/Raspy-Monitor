import { useEffect, useId, useState } from 'react';
import axios from 'axios';
import { ArrowUpRight, Cloud, FolderGit2, GitBranch, History, Play, Server } from 'lucide-react';
import { protectedPost } from '../api';
import { Spinner } from './LoadingStatus';
import '../styles/CicdDashboard.css';

const DEFAULT_PROJECT = 'Raspy-Monitor';
const REFRESH_INTERVAL = 15000;
const RELATIVE_TIME = new Intl.RelativeTimeFormat('en', { numeric: 'always' });
const EXACT_TIME = new Intl.DateTimeFormat(undefined, { dateStyle: 'medium', timeStyle: 'long' });
const TIME_UNITS = [
  ['year', 365 * 24 * 60],
  ['month', 30 * 24 * 60],
  ['day', 24 * 60],
  ['hour', 60],
  ['minute', 1],
];
const STATUS_LABELS = {
  success: 'Passed',
  failure: 'Failed',
  error: 'Error',
  in_progress: 'In progress',
  'rolled-back': 'Rolled back',
  'rollback-failed': 'Rollback failed',
  healthy: 'Healthy',
  not_ready: 'Not ready',
  ready: 'Ready',
  pending: 'Pending',
  no_run: 'No qualifying run',
  'not-rolled-back': 'Failed before rollback',
};

function Status({ value }) {
  const key = value || 'unknown';
  let tone = '';
  if (['success', 'healthy', 'ready', 'active'].includes(key)) tone = 'good';
  if (['failure', 'failed', 'error', 'rollback-failed', 'not-rolled-back', 'not_ready', 'timed_out'].includes(key)) tone = 'danger';
  if (['in_progress', 'queued', 'pending', 'activating', 'rolled-back'].includes(key)) tone = 'warning';
  const label = Object.hasOwn(STATUS_LABELS, key)
    ? STATUS_LABELS[key]
    : key.replace(/[-_]/g, ' ').replace(/^./, first => first.toUpperCase());
  return <span className={tone ? `badge badge--${tone}` : 'badge'}>{label}</span>;
}

function Revision({ sha, repoUrl, subject }) {
  return sha ? <a className={subject ? 'cicd-sha cicd-revision' : 'cicd-sha'}
    href={`${repoUrl}/commit/${sha}`} title={subject || sha}>
    {subject && <span className="cicd-revision-subject">{subject}</span>}
    <code>{sha.slice(0, 8)}</code>
  </a> : 'Unknown';
}

function Time({ value, now }) {
  if (!value) return 'Unknown time';
  const timestamp = Date.parse(value);
  if (!Number.isFinite(timestamp)) return 'Unknown time';

  const minutes = (timestamp - now) / 60000;
  const elapsed = Math.abs(minutes);
  const unit = TIME_UNITS.find(([, size]) => elapsed >= size);
  const label = unit
    ? RELATIVE_TIME.format(Math.sign(minutes) * Math.floor(elapsed / unit[1]), unit[0])
    : 'just now';

  return <time dateTime={value} title={EXACT_TIME.format(timestamp)}>{label}</time>;
}

function SourceNote({ source, now }) {
  if (!source) return <p className="cicd-muted">Waiting for the first GitHub check…</p>;
  if (source.state === 'unavailable') return <p className="cicd-muted">GitHub data unavailable. Retrying in the background.</p>;
  return <p className="cicd-muted">
    {source.state === 'stale' ? 'GitHub unavailable. Last retrieved ' : 'Retrieved '}
    <Time value={source.checked_at} now={now} />
  </p>;
}

function GithubLink({ repoUrl, path, children }) {
  return <a className="cicd-link" href={`${repoUrl}/${path}`}>
    {children}<ArrowUpRight size={16} aria-hidden="true" />
  </a>;
}

function PiStatus({ pi, repoUrl, releaseTitles, now }) {
  if (!pi.configured) return <p className="cicd-empty cicd-muted">Pi deployment state is available when Raspy Monitor runs from an installed release.</p>;
  return (
    <>
      <dl className="cicd-facts">
        <div><dt>Readiness</dt><dd>{pi.ready == null ? 'No probe configured'
          : <Status value={pi.ready ? 'ready' : 'not_ready'} />}</dd></div>
        {pi.running_sha && <div><dt>Running release</dt><dd>
          <Revision repoUrl={repoUrl} sha={pi.running_sha} subject={releaseTitles?.[pi.running_sha]} />
        </dd></div>}
        <div><dt>Selected release</dt><dd>
          <Revision repoUrl={repoUrl} sha={pi.current_sha} subject={releaseTitles?.[pi.current_sha]} />
        </dd></div>
        <div><dt>Last known good</dt><dd>
          <Revision repoUrl={repoUrl} sha={pi.known_good_sha} subject={releaseTitles?.[pi.known_good_sha]} />
        </dd></div>
        {pi.has_app_unit && <div><dt>App service</dt><dd><Status value={pi.app?.state} /></dd></div>}
        <div><dt>Pull service</dt><dd><Status value={pi.pull?.state} />
          {pi.pull?.result && <small>Last result: {pi.pull.result}</small>}</dd></div>
        <div><dt>Pull timer</dt><dd><Status value={pi.timer?.state} />
          {pi.timer?.enabled && <small>{pi.timer.enabled}</small>}</dd></div>
      </dl>
      {pi.pending && <p className="notice cicd-notice">The deployer has a pending activation or recovery.</p>}
      {pi.running_sha && pi.current_sha && pi.current_sha !== pi.running_sha &&
        <p className="notice cicd-notice">The selected release differs from the release serving this dashboard.</p>}
      <footer className="cicd-panel-footer">
        <p className="cicd-muted">Observed <Time value={pi.checked_at} now={now} /></p>
      </footer>
    </>
  );
}

function ActivityRow({ children, repoUrl, sha, status, timestamp, now }) {
  return <li>
    <div className="cicd-activity-title">{children}</div>
    <div className="cicd-activity-details">
      <Revision repoUrl={repoUrl} sha={sha} />
      <Status value={status} />
    </div>
    <span className="cicd-activity-time"><Time value={timestamp} now={now} /></span>
  </li>;
}

export default function CicdDashboard({ isAdmin }) {
  const tabId = useId();
  const [project, setProject] = useState(DEFAULT_PROJECT);
  const [projectNames, setProjectNames] = useState([DEFAULT_PROJECT]);
  const [focusedProject, setFocusedProject] = useState(null);
  const [observation, setObservation] = useState(null);
  const [connectionError, setConnectionError] = useState(false);
  const [notice, setNotice] = useState('');
  const [checkResult, setCheckResult] = useState(null);
  const [checkingProject, setCheckingProject] = useState(null);
  const [now, setNow] = useState(Date.now);

  function selectProject(name) {
    if (name === project) return;
    setProject(name);
    setConnectionError(false);
    setNotice('');
  }

  function moveTabFocus(event) {
    const tabs = Array.from(event.currentTarget.children);
    const index = tabs.indexOf(event.target);
    const nextIndex = {
      ArrowLeft: (index - 1 + tabs.length) % tabs.length,
      ArrowRight: (index + 1) % tabs.length,
      Home: 0,
      End: tabs.length - 1,
    }[event.key];
    if (!Number.isInteger(nextIndex) || index === -1 || event.altKey || event.ctrlKey || event.metaKey) return;
    event.preventDefault();
    tabs[nextIndex].focus();
  }

  async function checkForRelease() {
    setCheckingProject(project);
    setNotice('');
    setCheckResult(null);
    try {
      const { data } = await protectedPost(`/cicd/check?project=${encodeURIComponent(project)}`);
      setCheckResult({ project, message: data.message });
    } catch (error) {
      setCheckResult({ project, message: error.response?.data?.error || error.message || 'Release check failed.' });
    } finally {
      setCheckingProject(null);
    }
  }

  useEffect(() => {
    const timer = window.setInterval(() => setNow(Date.now()), REFRESH_INTERVAL);
    return () => window.clearInterval(timer);
  }, []);

  useEffect(() => {
    const controller = new AbortController();
    let timer;
    async function poll() {
      try {
        const { data } = await axios.get('/cicd/status', {
          params: { project }, signal: controller.signal, timeout: 10000,
        });
        if (!controller.signal.aborted) {
          setObservation({ project, data });
          setProjectNames(data.projects);
          setConnectionError(false);
          setNow(Date.now());
        }
      } catch (error) {
        if (controller.signal.aborted) return;
        if (error.response?.data?.code === 'unknown_project') {
          setProjectNames(names => names.filter(name => name !== project));
          setFocusedProject(null);
          setProject(DEFAULT_PROJECT);
          setNotice(`${project} is no longer registered.`);
        } else {
          setConnectionError(true);
        }
      } finally {
        if (!controller.signal.aborted) timer = window.setTimeout(poll, REFRESH_INTERVAL);
      }
    }
    poll();
    return () => {
      controller.abort();
      window.clearTimeout(timer);
    };
  }, [project]);

  const snapshot = observation?.project === project ? observation.data : null;
  const repoUrl = snapshot && `https://github.com/${snapshot.repository}`;
  const actions = snapshot?.github?.actions;
  const reported = snapshot?.github?.deployments;
  const ci = actions?.data;
  const pi = snapshot?.pi;
  const message = notice || (checkResult?.project === project && checkResult.message);
  const checking = checkingProject === project;
  const tabStop = projectNames.includes(focusedProject) ? focusedProject : project;

  return (
    <section className="cicd-dashboard" aria-labelledby="cicd-title">
      <div className="card cicd-projects">
        <header className="panel-header">
          <h2 id="cicd-title">CI/CD</h2>
          {isAdmin && snapshot?.allow_pull && (
            <button className="btn" type="button"
              disabled={Boolean(checkingProject) || connectionError || !pi.pull?.available || ['active', 'activating'].includes(pi.pull.state)}
              onClick={checkForRelease}>
              {checking ? <><Spinner /> Checking for release…</> : <><Play size={16} aria-hidden="true" /> Check for release</>}
            </button>
          )}
        </header>

        <p className="data-label" id={`${tabId}-label`}>Projects</p>
        <div className="cicd-project-tabs control-group" role="tablist" aria-labelledby={`${tabId}-label`}
          onKeyDown={moveTabFocus} onBlur={(event) => {
            if (!event.currentTarget.contains(event.relatedTarget)) setFocusedProject(null);
          }}>
          {projectNames.map(name => <button key={name} type="button" role="tab" className="btn btn-choice"
            id={`${tabId}-${name}`} aria-controls={`${tabId}-panel`} aria-selected={name === project}
            tabIndex={name === tabStop ? 0 : -1}
            onFocus={() => setFocusedProject(name)} onClick={() => selectProject(name)}>
            <FolderGit2 size={16} aria-hidden="true" />
            <span>{name}</span>
          </button>)}
        </div>
      </div>

      <div className="cicd-project-panel" role="tabpanel" id={`${tabId}-panel`}
        aria-labelledby={`${tabId}-${project}`} tabIndex={0}>
        <div role="status">
          {connectionError ? <p className="notice cicd-notice">Pipeline status request failed. {snapshot ? 'Showing the last snapshot. ' : ''}Retrying…</p>
            : message && <p className="notice cicd-notice">{message}</p>}
          {!snapshot && !connectionError && <p className="loading-status"><Spinner />Loading pipeline status…</p>}
        </div>

        {snapshot && <div className="cicd-board">
          <section className="card cicd-panel" aria-labelledby="cicd-pi">
            <h3 className="panel-title" id="cicd-pi"><Server size={18} aria-hidden="true" /> Live on the Pi</h3>
            <PiStatus pi={pi} repoUrl={repoUrl} releaseTitles={snapshot.github?.release_titles} now={now} />
          </section>

          <div className="card cicd-panel cicd-activity">
            <section aria-labelledby="cicd-ci">
              <h3 className="panel-title" id="cicd-ci"><GitBranch size={18} aria-hidden="true" /> GitHub Actions</h3>
              {ci && <>
                <dl className="cicd-branch-facts">
                  <div><dt>Current main</dt><dd><Revision repoUrl={repoUrl} sha={ci.main_sha} /></dd></div>
                  <div><dt>First owner push run</dt><dd>
                    <Status value={ci.main_run ? ci.main_run.conclusion || ci.main_run.status : 'no_run'} />
                    {ci.main_run && <span className="cicd-activity-time"><Time value={ci.main_run.updated_at} now={now} /></span>}
                  </dd></div>
                </dl>
                <h4>Recent pushes to main</h4>
                {ci.runs.length === 0 ? <p className="cicd-empty cicd-muted">No push runs found.</p> : (
                  <ul className="cicd-list">
                    {ci.runs.map(run => <ActivityRow key={run.id} repoUrl={repoUrl} sha={run.sha}
                      status={run.conclusion || run.status} timestamp={run.updated_at} now={now}>
                      <GithubLink repoUrl={repoUrl} path={`actions/runs/${run.id}`}>Run {run.id}</GithubLink>
                    </ActivityRow>)}
                  </ul>
                )}
              </>}
              <footer className="cicd-panel-footer">
                <SourceNote source={actions} now={now} />
                <GithubLink repoUrl={repoUrl} path={`actions/workflows/${snapshot.workflow}`}>Open GitHub Actions</GithubLink>
              </footer>
            </section>

            <section aria-labelledby="cicd-events">
              <h3 className="panel-title" id="cicd-events"><History size={18} aria-hidden="true" /> Recent Pi deploy attempts</h3>
              {!pi.events?.length ? <p className="cicd-empty cicd-muted">No local deploy events available.</p> : (
                <ul className="cicd-list">
                  {pi.events.map((entry, index) => <ActivityRow key={`${entry.time}-${index}`} repoUrl={repoUrl}
                    sha={entry.sha} status={entry.outcome} timestamp={entry.time} now={now}>
                    <span className="cicd-event-stage">{entry.stage?.replace(/[-_]/g, ' ') || 'Deployment'}</span>
                    {entry.run && <GithubLink repoUrl={repoUrl} path={`actions/runs/${entry.run}`}>View run</GithubLink>}
                  </ActivityRow>)}
                </ul>
              )}
            </section>

            <section aria-labelledby="cicd-reported">
              <h3 className="panel-title" id="cicd-reported"><Cloud size={18} aria-hidden="true" /> Reported to GitHub</h3>
              {reported?.data && (reported.data.deployments.length ? (
                <ul className="cicd-list">
                  {reported.data.deployments.map(item => <ActivityRow key={item.id} repoUrl={repoUrl} sha={item.sha}
                    status={item.status === 'success' ? 'healthy' : item.status} timestamp={item.updated_at} now={now}>
                    Deployment {item.id}
                  </ActivityRow>)}
                </ul>
              ) : <p className="cicd-empty cicd-muted">No recent Pi reports found.</p>)}
              <footer className="cicd-panel-footer">
                <SourceNote source={reported} now={now} />
                <GithubLink repoUrl={repoUrl} path="deployments">Open GitHub Deployments</GithubLink>
              </footer>
            </section>
          </div>
        </div>}
      </div>
    </section>
  );
}
