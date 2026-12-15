import { useStepUp } from '../components/StepUp';
import React, { useState, useEffect, useCallback, useRef } from 'react';
import axios from 'axios';
import { useSearchParams } from 'react-router-dom';
import {
  Cpu,
  MemoryStick,
  HardDrive,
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

function Dashboard({ user, onLogout, onSessionEnded }) {
  const stepUp = useStepUp();
  const accountMenu = useRef(null);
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
  const setActiveTab = (tab) => setSearchParams(tab === 'overview' ? {} : { tab });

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
    return 'normal';
  };

  const getTempStatus = (temp) => {
    if (temp >= 80) return 'danger';
    if (temp >= 70) return 'warning';
    return 'normal';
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
        <div className="dashboard-toolbar">
          <div className="dashboard-brand">
            <h1>Raspy Monitor</h1>
            <span className="badge badge--good"><span className="status-dot" aria-hidden="true" /> System online</span>
          </div>
          <details className="account-menu" ref={accountMenu}>
            <summary className="btn" aria-label="Account menu">
              <span className="user-name">{user.username}</span>
              {user.is_admin && <span className="badge">Admin</span>}
              <ChevronDown className="motion-chevron" size={16} aria-hidden="true" />
            </summary>
            <div className="account-menu-panel">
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
              <button className="btn btn-ghost" type="button" onClick={onLogout}><LogOut size={16} aria-hidden="true" /> Sign out</button>
            </div>
          </details>
        </div>
      </header>
      {user.is_admin && cameraToken && <CameraDialog token={cameraToken} onClose={closeCamera} />}

      {/* Navigation */}
      <nav className="dashboard-nav" aria-label="Dashboard sections">
        {tabs.map(({ id, label, Icon }) => (
          <button key={id} type="button" className="btn nav-item" aria-pressed={activeTab === id}
            onClick={() => setActiveTab(id)}>
            <Icon size={16} aria-hidden="true" />
            {label}
          </button>
        ))}
      </nav>

      {/* Main Content */}
      <main className="dashboard-content">
        {activeTab === 'overview' && (
          <div className="overview-grid">
            {/* System Info */}
            <div className="card system-info">
              <h2>System Information</h2>
              <div className="info-grid">
                <div className="info-item">
                  <Clock size={20} aria-hidden="true" />
                  <div>
                    <div className="data-label">Uptime</div>
                    <div className="data-value info-value">{formatUptime(metrics.uptime)}</div>
                  </div>
                </div>
                <div className="info-item">
                  <Cpu size={20} aria-hidden="true" />
                  <div>
                    <div className="data-label">CPU Cores</div>
                    <div className="data-value info-value">{metrics.cpu.count}</div>
                  </div>
                </div>
                <div className="info-item">
                  <Network size={20} aria-hidden="true" />
                  <div>
                    <div className="data-label">Network RX</div>
                    <div className="data-value info-value">
                      {formatBytes(metrics.network.bytes_recv)} GB
                    </div>
                  </div>
                </div>
                <div className="info-item">
                  <Network size={20} aria-hidden="true" />
                  <div>
                    <div className="data-label">Network TX</div>
                    <div className="data-value info-value">
                      {formatBytes(metrics.network.bytes_sent)} GB
                    </div>
                  </div>
                </div>
              </div>
            </div>

            {/* CPU Section */}
            <div className="card metric-section metric-section--cpu">
              <h2 className="section-heading">
                <button type="button" className="btn btn-ghost section-header"
                  aria-expanded={expandedSections.cpu} aria-controls="cpu-metrics"
                  onClick={() => toggleSection('cpu')}>
                  <span className="section-title"><Cpu size={20} aria-hidden="true" /> CPU Performance</span>
                  <ChevronDown className="motion-chevron" size={20} aria-hidden="true" />
                </button>
              </h2>
              <div id="cpu-metrics" className="metric-section-content" hidden={!expandedSections.cpu}>
                <div className="metric-grid">
                  <div className="metric-card">
                    <div className={`metric-value data-value metric-value--${getTempStatus(metrics.cpu.temperature)}`}>
                      {metrics.cpu.temperature}
                      <span className="metric-unit">°C</span>
                    </div>
                    <div className="metric-label data-label">CPU temp</div>
                  </div>

                  <div className="metric-card">
                    <div className="metric-value data-value">
                      {metrics.cpu.frequency}
                      <span className="metric-unit">MHz</span>
                    </div>
                    <div className="metric-label data-label">Frequency</div>
                  </div>

                  <div className="metric-card">
                    <div className={`metric-value data-value metric-value--${getStatusColor(metrics.cpu.percent)}`}>
                      {metrics.cpu.percent}
                      <span className="metric-unit">%</span>
                    </div>
                    <div className="metric-label data-label">Usage</div>
                  </div>
                </div>

                <div className="cores-grid">
                  {metrics.cpu.per_core.map((usage, index) => (
                    <div key={`core-${index}`} className="core-item data-value">
                      <div className="core-label">Core {index}</div>
                      <div className="meter" aria-hidden="true">
                        <div
                          className="meter-fill motion-meter"
                          style={{ '--meter-value': usage / 100 }}
                        ></div>
                      </div>
                      <div className="core-value">{usage}%</div>
                    </div>
                  ))}
                </div>
              </div>
            </div>

            {/* Memory Section */}
            <div className="card metric-section">
              <h2 className="section-heading">
                <button type="button" className="btn btn-ghost section-header"
                  aria-expanded={expandedSections.memory} aria-controls="memory-metrics"
                  onClick={() => toggleSection('memory')}>
                  <span className="section-title"><MemoryStick size={20} aria-hidden="true" /> Memory</span>
                  <ChevronDown className="motion-chevron" size={20} aria-hidden="true" />
                </button>
              </h2>
              <div id="memory-metrics" className="metric-section-content" hidden={!expandedSections.memory}>
                <div className="metric-grid">
                  <div className="metric-card">
                    <div className={`metric-value data-value metric-value--${getStatusColor(metrics.memory.percent)}`}>
                      {metrics.memory.percent}
                      <span className="metric-unit">%</span>
                    </div>
                    <div className="metric-label data-label">Used</div>
                  </div>

                  <div className="metric-card">
                    <div className="metric-value data-value">
                      {formatBytes(metrics.memory.used)}
                      <span className="metric-unit">GB</span>
                    </div>
                    <div className="metric-label data-label">Used memory</div>
                  </div>

                  <div className="metric-card">
                    <div className="metric-value data-value">
                      {formatBytes(metrics.memory.total)}
                      <span className="metric-unit">GB</span>
                    </div>
                    <div className="metric-label data-label">Total memory</div>
                  </div>
                </div>

                <div className="meter meter--summary" aria-hidden="true">
                  <div
                    className="meter-fill motion-meter"
                    style={{ '--meter-value': metrics.memory.percent / 100 }}
                  ></div>
                </div>
                <div className="progress-info data-value">
                  <span>{formatBytes(metrics.memory.available)} GB available</span>
                </div>
              </div>
            </div>

            {/* Disk Section */}
            <div className="card metric-section">
              <h2 className="section-heading">
                <button type="button" className="btn btn-ghost section-header"
                  aria-expanded={expandedSections.disk} aria-controls="disk-metrics"
                  onClick={() => toggleSection('disk')}>
                  <span className="section-title"><HardDrive size={20} aria-hidden="true" /> Disk Storage</span>
                  <ChevronDown className="motion-chevron" size={20} aria-hidden="true" />
                </button>
              </h2>
              <div id="disk-metrics" className="metric-section-content" hidden={!expandedSections.disk}>
                <div className="metric-grid">
                  <div className="metric-card">
                    <div className={`metric-value data-value metric-value--${getStatusColor(metrics.disk.percent)}`}>
                      {metrics.disk.percent}
                      <span className="metric-unit">%</span>
                    </div>
                    <div className="metric-label data-label">Used</div>
                  </div>

                  <div className="metric-card">
                    <div className="metric-value data-value">
                      {formatBytes(metrics.disk.used)}
                      <span className="metric-unit">GB</span>
                    </div>
                    <div className="metric-label data-label">Used space</div>
                  </div>

                  <div className="metric-card">
                    <div className="metric-value data-value">
                      {formatBytes(metrics.disk.total)}
                      <span className="metric-unit">GB</span>
                    </div>
                    <div className="metric-label data-label">Total space</div>
                  </div>
                </div>

                <div className="meter meter--summary" aria-hidden="true">
                  <div
                    className="meter-fill motion-meter"
                    style={{ '--meter-value': metrics.disk.percent / 100 }}
                  ></div>
                </div>
                <div className="progress-info data-value">
                  <span>{formatBytes(metrics.disk.free)} GB free</span>
                </div>
              </div>
            </div>
          </div>
        )}

        {activeTab === 'charts' && <SystemChart history={history} onTimeRangeChange={fetchHistory} />}
        {activeTab === 'processes' && <ProcessList />}
        {activeTab === 'control' && user.is_admin && hardwareControls && <SystemControls />}
        {activeTab === 'cicd' && <CicdDashboard isAdmin={user.is_admin} />}
      </main>

      {/* Footer */}
      <footer className="dashboard-footer">
        <div className="footer-content">
          <span>Raspy Monitor</span>
          <span>Last updated: {new Date(metrics.timestamp).toLocaleTimeString()}</span>
          <span className="text-accent">raspy.k1taru.space</span>
        </div>
      </footer>
    </div>
  );
}

export default Dashboard;
