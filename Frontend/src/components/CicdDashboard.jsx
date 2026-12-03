import { useEffect, useState } from 'react';
import axios from 'axios';
import { ArrowUpRight, GitBranch, Play, Server } from 'lucide-react';
import { protectedPost } from '../api';
import { Spinner } from './LoadingStatus';
import '../styles/CicdDashboard.css';

const DEFAULT_PROJECT = 'Raspy-Monitor';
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
  let tone = 'neutral';
  if (['success', 'healthy', 'ready', 'active'].includes(key)) tone = 'good';
  if (['failure', 'failed', 'error', 'rollback-failed', 'not-rolled-back', 'not_ready', 'timed_out'].includes(key)) tone = 'bad';
  if (['in_progress', 'queued', 'pending', 'activating', 'rolled-back'].includes(key)) tone = 'attention';
  return <span className={`cicd-status cicd-status--${tone}`}>
    {Object.hasOwn(STATUS_LABELS, key) ? STATUS_LABELS[key] : key.replace(/[-_]/g, ' ')}
  </span>;
}

function Revision({ sha, repoUrl }) {
  return sha ? <a className="cicd-sha" href={`${repoUrl}/commit/${sha}`} title={sha}>
    <code>{sha.slice(0, 8)}</code>
  </a> : 'Unknown';
}

function Time({ value }) {
  return value ? <time dateTime={value}>{new Date(value).toLocaleString()}</time> : 'Unknown time';
}

function SourceNote({ source }) {
  if (!source) return <p className="cicd-muted">Waiting for the first GitHub check…</p>;
  if (source.state === 'unavailable') return <p className="cicd-muted">GitHub data unavailable. Retrying in the background.</p>;
  return <p className="cicd-muted">
    {source.state === 'stale' ? 'GitHub unavailable · last retrieved ' : 'Retrieved '}
    <Time value={source.checked_at} />
  </p>;
}

function GithubLink({ repoUrl, path, children }) {
  return <a className="cicd-link" href={`${repoUrl}/${path}`}>
    {children}<ArrowUpRight size={15} aria-hidden="true" />
  </a>;
}

function PiStatus({ pi, repoUrl }) {
  if (!pi.configured) return <p className="cicd-muted">Pi deployment state is available when Raspy Monitor runs from an installed release.</p>;
  return (
    <>
      <dl className="cicd-facts">
        <div><dt>Readiness</dt><dd>{pi.ready == null ? 'No probe configured'
          : <Status value={pi.ready ? 'ready' : 'not_ready'} />}</dd></div>
        {pi.running_sha && <div><dt>Running release</dt><dd><Revision repoUrl={repoUrl} sha={pi.running_sha} /></dd></div>}
        <div><dt>Selected release</dt><dd><Revision repoUrl={repoUrl} sha={pi.current_sha} /></dd></div>
        <div><dt>Last known good</dt><dd><Revision repoUrl={repoUrl} sha={pi.known_good_sha} /></dd></div>
        {pi.has_app_unit && <div><dt>App service</dt><dd><Status value={pi.app?.state} /></dd></div>}
        <div><dt>Pull service</dt><dd><Status value={pi.pull?.state} />
          {pi.pull?.result && <small>Last result: {pi.pull.result}</small>}</dd></div>
        <div><dt>Pull timer</dt><dd><Status value={pi.timer?.state} />
          {pi.timer?.enabled && <small>{pi.timer.enabled}</small>}</dd></div>
      </dl>
      {pi.pending && <p className="cicd-notice">The deployer has a pending activation or recovery.</p>}
      {pi.running_sha && pi.current_sha && pi.current_sha !== pi.running_sha &&
        <p className="cicd-notice">The selected release differs from the release serving this dashboard.</p>}
      <p className="cicd-muted">Observed <Time value={pi.checked_at} /></p>
    </>
  );
}

export default function CicdDashboard({ isAdmin }) {
  const [project, setProject] = useState(DEFAULT_PROJECT);
  const [projectNames, setProjectNames] = useState([DEFAULT_PROJECT]);
  const [observation, setObservation] = useState(null);
  const [connectionError, setConnectionError] = useState(false);
  const [message, setMessage] = useState('');
  const [checking, setChecking] = useState(false);

  async function checkForRelease() {
    setChecking(true);
    setMessage('');
    try {
      const { data } = await protectedPost(`/cicd/check?project=${encodeURIComponent(project)}`);
      setMessage(data.message);
    } catch (error) {
      setMessage(error.response?.data?.error || error.message || 'Release check failed.');
    } finally {
      setChecking(false);
    }
  }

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
        }
      } catch (error) {
        if (controller.signal.aborted) return;
        if (error.response?.data?.code === 'unknown_project') {
          setProject(DEFAULT_PROJECT);
          setMessage(`${project} is no longer registered.`);
        } else {
          setConnectionError(true);
        }
      } finally {
        if (!controller.signal.aborted) timer = window.setTimeout(poll, 15000);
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

  return (
    <section className="cicd-dashboard motion-enter" aria-labelledby="cicd-title">
      <header className="cicd-header">
        <div>
          <h2 id="cicd-title">CI/CD</h2>
          <label className="cicd-project-picker">
            Project
            <select value={project} onChange={(event) => {
              setProject(event.target.value);
              setConnectionError(false);
              setMessage('');
            }}>
              {projectNames.map(name => <option key={name} value={name}>{name}</option>)}
            </select>
          </label>
        </div>
        {isAdmin && snapshot?.allow_pull && (
          <button className="btn btn-secondary cicd-check" type="button"
            disabled={checking || connectionError || !pi.pull?.available || ['active', 'activating'].includes(pi.pull.state)}
            onClick={checkForRelease}>
            {checking ? <><Spinner /> Checking for release…</> : <><Play size={16} aria-hidden="true" /> Check for release</>}
          </button>
        )}
      </header>
      <div role="status">
        {connectionError ? <p className="cicd-notice motion-enter">Pi status request failed. {snapshot ? 'Showing the last snapshot. ' : ''}Retrying…</p>
          : message && <p className="cicd-notice motion-enter">{message}</p>}
        {!snapshot && !connectionError && <p className="loading-status"><Spinner />Loading pipeline status…</p>}
      </div>

      <div className="cicd-grid" key={project}>
        <section className="cicd-panel" aria-labelledby="cicd-pi">
          <h3 id="cicd-pi"><Server size={19} aria-hidden="true" /> Live on the Pi</h3>
          {pi && <PiStatus pi={pi} repoUrl={repoUrl} />}
        </section>
        <section className="cicd-panel" aria-labelledby="cicd-ci">
          <h3 id="cicd-ci"><GitBranch size={19} aria-hidden="true" /> GitHub Actions</h3>
          {ci && (
            <>
              <dl className="cicd-facts">
                <div><dt>Current main</dt><dd><Revision repoUrl={repoUrl} sha={ci.main_sha} /></dd></div>
                <div><dt>First owner push run</dt><dd><Status value={ci.main_run
                  ? ci.main_run.conclusion || ci.main_run.status : 'no_run'} /></dd></div>
              </dl>
              <h4>Recent pushes to main</h4>
              {ci.runs.length === 0 ? <p className="cicd-muted">No push runs found.</p> : (
                <ul className="cicd-list">
                  {ci.runs.map(run => <li key={run.id}>
                    <div><GithubLink repoUrl={repoUrl} path={`actions/runs/${run.id}`}>Run {run.id}</GithubLink>
                      <small><Time value={run.updated_at} /></small></div>
                    <Revision repoUrl={repoUrl} sha={run.sha} /><Status value={run.conclusion || run.status} />
                  </li>)}
                </ul>
              )}
            </>
          )}
          <SourceNote source={actions} />
          {snapshot && <GithubLink repoUrl={repoUrl} path={`actions/workflows/${snapshot.workflow}`}>Open GitHub Actions</GithubLink>}
        </section>
        <section className="cicd-panel" aria-labelledby="cicd-reported">
          <h3 id="cicd-reported">Reported to GitHub</h3>
          <p className="cicd-muted">Production deployment results reported by the Pi.</p>
          {reported?.data && (reported.data.deployments.length ? (
            <ul className="cicd-list">
              {reported.data.deployments.map(item => <li key={item.id}>
                <div>Deployment {item.id}<small><Time value={item.updated_at} /></small></div>
                <Revision repoUrl={repoUrl} sha={item.sha} /><Status value={item.status === 'success' ? 'healthy' : item.status} />
              </li>)}
            </ul>
          ) : <p className="cicd-muted">No recent Pi reports found.</p>)}
          <SourceNote source={reported} />
          {snapshot && <GithubLink repoUrl={repoUrl} path="deployments">Open GitHub Deployments</GithubLink>}
        </section>
        <section className="cicd-panel" aria-labelledby="cicd-events">
          <h3 id="cicd-events">Recent Pi deploy attempts</h3>
          {pi && (!pi.events?.length ? <p className="cicd-muted">No local deploy events available.</p> : (
            <ul className="cicd-list">
              {pi.events.map((entry, index) => <li key={`${entry.time}-${index}`}>
                <div>{entry.stage || 'Deployment'}<small><Time value={entry.time} /></small>
                  {entry.run && <GithubLink repoUrl={repoUrl} path={`actions/runs/${entry.run}`}>View run</GithubLink>}</div>
                <Revision repoUrl={repoUrl} sha={entry.sha} /><Status value={entry.outcome} />
              </li>)}
            </ul>
          ))}
        </section>
      </div>
    </section>
  );
}
