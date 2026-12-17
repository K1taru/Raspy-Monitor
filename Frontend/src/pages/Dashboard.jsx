import { useStepUp } from '../components/StepUp';
import React, { useState, useEffect, useCallback, useRef } from 'react';
import axios from 'axios';
import { useLocation, useSearchParams } from 'react-router-dom';
import {
  Cpu,
  MemoryStick,
  HardDrive,
  Thermometer,
  Gauge,
  Network,
  LogOut,
  Settings,
  Clock,
  Activity,
  ChevronDown,
  GitBranch,
  Video,
} from 'lucide-react';
import SystemChart from '../components/SystemChart';
import ProcessList from '../components/ProcessList';
import SystemControls from '../components/SystemControls';
import CicdDashboard from '../components/CicdDashboard';
import LoadingStatus from '../components/LoadingStatus';
import CameraDialog from '../components/CameraDialog';
import '../styles/Dashboard.css';

function MetricSection({ id, title, icon: Icon, expanded, onToggle, children }) {
  const [reveal, setReveal] = useState(false);
  const contentId = `${id}-metrics`;

  return (
    <section className={`card metric-section metric-section--${id}`}>
      <h2>
        <button type="button" className="btn btn-ghost section-header"
          aria-expanded={expanded} aria-controls={contentId} onClick={event => {
            setReveal(!expanded && event.detail > 0);
            onToggle(id);
          }}>
          <span className="panel-title display-label"><Icon size={18} aria-hidden="true" /> {title}</span>
          <ChevronDown className="motion-chevron" size={16} aria-hidden="true" />
        </button>
      </h2>
      <div id={contentId} className={`metric-section-content${reveal ? ' motion-reveal' : ''}`} hidden={!expanded}>
        {children}
      </div>
    </section>
  );
}

function MetricCard({ label, value, unit, icon: Icon, tone }) {
  return (
    <div className={tone ? `metric-card metric-card--${tone}` : 'metric-card'}>
      {Icon && <Icon size={22} aria-hidden="true" />}
      <div className="metric-value data-value">
        <span className={tone ? undefined : 'gradient-text'}>{value}</span><span className="metric-unit">{unit}</span>
      </div>
      <div className="metric-label data-label">{label}</div>
    </div>
  );
}

function Dashboard({ user, onLogout, onSessionEnded }) {
  const stepUp = useStepUp();
  const accountMenu = useRef(null);
  const [menuInstant, setMenuInstant] = useState(false);
  const [cameraToken, setCameraToken] = useState(null);
  const closeCamera = useCallback(() => {
    setCameraToken(null);
    accountMenu.current?.querySelector('summary').focus();
  }, []);
  const [metrics, setMetrics] = useState(null);
  const [history, setHistory] = useState([]);
  const [loading, setLoading] = useState(true);
  const [hardwareControls, setHardwareControls] = useState(false);
  const [searchParams, setSearchParams] = useSearchParams();
  const { state: navigationState } = useLocation();
  const requestedTab = searchParams.get('tab');
  const activeTab = ['overview', 'charts', 'processes', 'control', 'cicd'].includes(requestedTab)
    && (requestedTab !== 'control' || (user.is_admin && hardwareControls))
    ? requestedTab : 'overview';
  const tabs = [
    { id: 'overview', label: 'Overview', Icon: Activity },
    { id: 'charts', label: 'Charts', Icon: Gauge },
    { id: 'processes', label: 'Processes', Icon: Cpu },
    ...(user.is_admin && hardwareControls ? [{ id: 'control', label: 'Control', Icon: Settings }] : []),
    { id: 'cicd', label: 'CI/CD', Icon: GitBranch },
  ];
  const setActiveTab = (tab, instant) => {
    const next = tab === 'overview' ? {} : { tab };
    setSearchParams(next, { state: tab === activeTab ? navigationState : { instant } });
  };

  useEffect(() => {
    axios.get('/capabilities')
      .then(({ data }) => setHardwareControls(data.hardware_controls === true))
      .catch(() => setHardwareControls(false));
  }, []);
  const [expandedSections, setExpandedSections] = useState({
    cpu: true,
    memory: true,
    disk: true,
  });

  // Fetch current metrics
  const fetchMetrics = useCallback(async () => {
    try {
      const response = await axios.get('/metrics/current');
      setMetrics(response.data);
    } catch (error) {
      console.error('Error fetching metrics:', error);
    }
  }, []);

  // Fetch historical data
  const fetchHistory = useCallback(async (hours = 1) => {
    try {
      const response = await axios.get(`/metrics/history?hours=${hours}`);
      setHistory(response.data);
    } catch (error) {
      console.error('Error fetching history:', error);
    }
  }, []);

  useEffect(() => {
    const loadData = async () => {
      await Promise.all([fetchMetrics(), fetchHistory()]);
      setLoading(false);
    };

    loadData();

    // Refresh metrics every 2 seconds
    const metricsInterval = setInterval(fetchMetrics, 2000);
    
    // Refresh history every 30 seconds
    const historyInterval = setInterval(() => fetchHistory(), 30000);

    return () => {
      clearInterval(metricsInterval);
      clearInterval(historyInterval);
    };
  }, [fetchMetrics, fetchHistory]);

  const toggleSection = (section) => {
    setExpandedSections(prev => ({
      ...prev,
      [section]: !prev[section]
    }));
  };

  const formatUptime = (seconds) => {
    const days = Math.floor(seconds / 86400);
    const hours = Math.floor((seconds % 86400) / 3600);
    const minutes = Math.floor((seconds % 3600) / 60);
    
    if (days > 0) return `${days}d ${hours}h ${minutes}m`;
    if (hours > 0) return `${hours}h ${minutes}m`;
    return `${minutes}m`;
  };

  const formatBytes = (bytes) => {
    const gb = bytes / (1024 ** 3);
    return gb.toFixed(2);
  };

  const getStatusColor = (percent) => {
    if (percent >= 90) return 'danger';
    if (percent >= 70) return 'warning';
    return undefined;
  };

  const getTempStatus = (temp) => {
    if (temp >= 80) return 'danger';
    if (temp >= 70) return 'warning';
    return undefined;
  };

  if (loading || !metrics) {
    return (
      <main className="loading-screen"><LoadingStatus>Initializing System Monitor…</LoadingStatus></main>
    );
  }

  return (
    <div className="dashboard">
      {/* Header */}
      <header className="dashboard-header">
        <div className="dashboard-toolbar page-frame">
          <div className="dashboard-brand">
            <h1 className="brand-title gradient-text">Raspy Monitor</h1>
            <span className="badge badge--good dashboard-status"><span className="status-dot motion-pulse" aria-hidden="true" /> System online</span>
          </div>
          <details className="account-menu" ref={accountMenu}>
            <summary className="btn btn-ghost" aria-label="Account menu" onClick={event => setMenuInstant(event.detail === 0)}>
              <span className="user-name">{user.username}</span>
              {user.is_admin && <span className="badge badge--accent display-label">Admin</span>}
              <ChevronDown className="motion-chevron" size={16} aria-hidden="true" />
            </summary>
            <div className={`account-menu-panel${menuInstant ? '' : ' motion-popover'}`}>
              {user.is_admin && <button className="btn btn-ghost" type="button" aria-haspopup="dialog" onClick={() => {
                accountMenu.current.open = false;
                accountMenu.current.querySelector('summary').focus();
                stepUp({
                  title: 'View Server', url: '/camera/authorize',
                  description: 'Enter your current password to view the server camera.',
                  onSuccess: ({ token }) => setCameraToken(token),
                });
              }}><Video size={16} aria-hidden="true" /> View Server</button>}
              <span className="account-menu-heading data-label">Account security</span>
              <button className="btn btn-ghost" type="button" onClick={() => stepUp({
                title: 'Change password', url: '/auth/change-password', newPassword: true,
                onSuccess: onSessionEnded,
              })}>Change password</button>
              <button className="btn btn-ghost account-danger" type="button" onClick={() => stepUp({
                title: 'Remove authenticator', url: '/auth/mfa/disable',
                description: 'You will be signed out. Ask the operator for an activation code to enroll again.',
                onSuccess: onSessionEnded,
              })}>Remove authenticator</button>
              <button className="btn btn-ghost account-menu-logout" type="button" onClick={onLogout}><LogOut size={16} aria-hidden="true" /> Log out</button>
            </div>
          </details>
          <button className="btn toolbar-logout display-label" type="button" onClick={onLogout}>
            <LogOut size={16} aria-hidden="true" /> Log out
          </button>
        </div>
      </header>
      {user.is_admin && cameraToken && <CameraDialog token={cameraToken} onClose={closeCamera} />}

      {/* Navigation */}
      <div className="dashboard-nav-bar">
        <nav className="dashboard-nav page-frame" aria-label="Dashboard sections">
          {tabs.map(({ id, label, Icon }) => (
            <button key={id} type="button" className="btn nav-item display-label" aria-pressed={activeTab === id}
              onClick={event => setActiveTab(id, event.detail === 0)}>
              <Icon size={16} aria-hidden="true" />
              {label}
            </button>
          ))}
        </nav>
      </div>

      {/* Main Content */}
      <main key={activeTab} className={`dashboard-content page-frame${navigationState?.instant ? '' : ' motion-enter-page'}`}>
        {activeTab === 'overview' && (
          <div className="overview-grid">
            {/* System Info */}
            <div className="card system-info">
              <h2>System Information</h2>
              <div className="info-grid">
                <div className="info-item">
                  <Clock size={16} aria-hidden="true" />
                  <div>
                    <div className="data-label">Uptime</div>
                    <div className="data-value info-value">{formatUptime(metrics.uptime)}</div>
                  </div>
                </div>
                <div className="info-item">
                  <Cpu size={16} aria-hidden="true" />
                  <div>
                    <div className="data-label">CPU Cores</div>
                    <div className="data-value info-value">{metrics.cpu.count}</div>
                  </div>
                </div>
                <div className="info-item">
                  <Network size={16} aria-hidden="true" />
                  <div>
                    <div className="data-label">Network RX</div>
                    <div className="data-value info-value">
                      {formatBytes(metrics.network.bytes_recv)} GB
                    </div>
                  </div>
                </div>
                <div className="info-item">
                  <Network size={16} aria-hidden="true" />
                  <div>
                    <div className="data-label">Network TX</div>
                    <div className="data-value info-value">
                      {formatBytes(metrics.network.bytes_sent)} GB
                    </div>
                  </div>
                </div>
              </div>
            </div>

            <MetricSection id="cpu" title="CPU Performance" icon={Cpu}
              expanded={expandedSections.cpu} onToggle={toggleSection}>
              <div className="metric-grid">
                <MetricCard label="Temperature" value={metrics.cpu.temperature} unit="°C" icon={Thermometer}
                  tone={getTempStatus(metrics.cpu.temperature)} />
                <MetricCard label="Frequency" value={metrics.cpu.frequency} unit="MHz" icon={Gauge} />
                <MetricCard label="Usage" value={metrics.cpu.percent} unit="%" icon={Activity}
                  tone={getStatusColor(metrics.cpu.percent)} />
              </div>
              <div className="cores-grid">
                {metrics.cpu.per_core.map((usage, index) => (
                  <div key={`core-${index}`} className="core-item data-value">
                    <div className="core-label">Core {index}</div>
                    <div className="meter" aria-hidden="true">
                      <div className="meter-fill motion-meter" style={{ '--meter-value': usage / 100 }} />
                    </div>
                    <div className="core-value">{usage}%</div>
                  </div>
                ))}
              </div>
            </MetricSection>

            <MetricSection id="memory" title="Memory" icon={MemoryStick}
              expanded={expandedSections.memory} onToggle={toggleSection}>
              <div className="metric-grid">
                <MetricCard label="Used" value={metrics.memory.percent} unit="%" icon={MemoryStick}
                  tone={getStatusColor(metrics.memory.percent)} />
                <MetricCard label="Used memory" value={formatBytes(metrics.memory.used)} unit="GB" />
                <MetricCard label="Total memory" value={formatBytes(metrics.memory.total)} unit="GB" />
              </div>
              <div className="meter meter--summary" aria-hidden="true">
                <div className="meter-fill motion-meter" style={{ '--meter-value': metrics.memory.percent / 100 }} />
              </div>
              <div className="progress-info data-value">
                <span>{formatBytes(metrics.memory.used)} GB used</span>
                <span>{formatBytes(metrics.memory.available)} GB available</span>
              </div>
            </MetricSection>

            <MetricSection id="disk" title="Disk Storage" icon={HardDrive}
              expanded={expandedSections.disk} onToggle={toggleSection}>
              <div className="metric-grid">
                <MetricCard label="Used" value={metrics.disk.percent} unit="%" icon={HardDrive}
                  tone={getStatusColor(metrics.disk.percent)} />
                <MetricCard label="Used space" value={formatBytes(metrics.disk.used)} unit="GB" />
                <MetricCard label="Total space" value={formatBytes(metrics.disk.total)} unit="GB" />
              </div>
              <div className="meter meter--summary" aria-hidden="true">
                <div className="meter-fill motion-meter" style={{ '--meter-value': metrics.disk.percent / 100 }} />
              </div>
              <div className="progress-info data-value">
                <span>{formatBytes(metrics.disk.used)} GB used</span>
                <span>{formatBytes(metrics.disk.free)} GB free</span>
              </div>
            </MetricSection>
          </div>
        )}

        {activeTab === 'charts' && <SystemChart history={history} onTimeRangeChange={fetchHistory} />}
        {activeTab === 'processes' && <ProcessList />}
        {activeTab === 'control' && user.is_admin && hardwareControls && <SystemControls />}
        {activeTab === 'cicd' && <CicdDashboard isAdmin={user.is_admin} />}
      </main>

      {/* Footer */}
      <footer className="dashboard-footer">
        <div className="footer-content page-frame">
          <span>Raspy Monitor</span>
          <span>Last updated {new Date(metrics.timestamp).toLocaleTimeString()}</span>
          <span className="text-accent">raspy.k1taru.space</span>
        </div>
      </footer>
    </div>
  );
}

export default Dashboard;
