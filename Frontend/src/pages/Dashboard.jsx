import { useStepUp } from '../components/StepUp';
import React, { useState, useEffect, useCallback, useRef } from 'react';
import axios from 'axios';
import { useSearchParams } from 'react-router-dom';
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
        <div className="header-left">
          <h1>RASPY MONITOR</h1>
          <div className="status-badge">
            <span className="status-dot online"></span>
            <span>SYSTEM ONLINE</span>
          </div>
        </div>

        <div className="header-right">
          <details className="account-menu" ref={accountMenu}>
            <summary aria-label="Account menu"><span className="user-info"><span className="user-name">{user.username}</span>
              {user.is_admin && <span className="admin-badge">ADMIN</span>}</span>
              <span className="account-menu-label">Account</span><ChevronDown className="motion-chevron" size={16} aria-hidden="true" /></summary>
            <div className="account-menu-panel">
              {user.is_admin && <button type="button" aria-haspopup="dialog" onClick={() => {
                accountMenu.current.open = false;
                accountMenu.current.querySelector('summary').focus();
                stepUp({
                  title: 'View Server', url: '/camera/authorize',
                  description: 'Enter your current password to view the server camera.',
                  onSuccess: ({ token }) => setCameraToken(token),
                });
              }}><Video size={16} aria-hidden="true" /> View Server</button>}
              <span className="account-menu-heading">ACCOUNT SECURITY</span>
              <button type="button" onClick={() => stepUp({
                title: 'Change password', url: '/auth/change-password', newPassword: true,
                onSuccess: onSessionEnded,
              })}>Change password</button>
              <button className="account-danger" type="button" onClick={() => stepUp({
                title: 'Remove authenticator', url: '/auth/mfa/disable',
                description: 'You will be signed out. Ask the operator for an activation code to enroll again.',
                onSuccess: onSessionEnded,
              })}>Remove authenticator</button>
              <button type="button" onClick={onLogout}><LogOut size={16} aria-hidden="true" /> Sign out</button>
            </div>
          </details>
        </div>
      </header>
      {user.is_admin && cameraToken && <CameraDialog token={cameraToken} onClose={closeCamera} />}

      {/* Navigation */}
      <nav className="dashboard-nav" aria-label="Dashboard sections">
        <button
          className={`nav-item ${activeTab === 'overview' ? 'active' : ''}`}
          onClick={() => setActiveTab('overview')}
        >
          <Activity size={18} />
          Overview
        </button>
        <button
          className={`nav-item ${activeTab === 'charts' ? 'active' : ''}`}
          onClick={() => setActiveTab('charts')}
        >
          <Gauge size={18} />
          Charts
        </button>
        <button
          className={`nav-item ${activeTab === 'processes' ? 'active' : ''}`}
          onClick={() => setActiveTab('processes')}
        >
          <Cpu size={18} />
          Processes
        </button>
        {user.is_admin && hardwareControls && (
          <>
            <button
              className={`nav-item ${activeTab === 'control' ? 'active' : ''}`}
              onClick={() => setActiveTab('control')}
            >
              <Settings size={18} />
              Control
            </button>
          </>
        )}
        <button
          className={`nav-item ${activeTab === 'cicd' ? 'active' : ''}`}
          aria-pressed={activeTab === 'cicd'}
          onClick={() => setActiveTab('cicd')}
        >
          <GitBranch size={18} aria-hidden="true" />
          CI/CD
        </button>
      </nav>

      {/* Main Content */}
      <main className="dashboard-content">
        {activeTab === 'overview' && (
          <div className="overview-grid motion-enter">
            {/* System Info */}
            <div className="card system-info">
              <h3>System Information</h3>
              <div className="info-grid">
                <div className="info-item">
                  <Clock size={20} />
                  <div>
                    <div className="info-label">Uptime</div>
                    <div className="info-value">{formatUptime(metrics.uptime)}</div>
                  </div>
                </div>
                <div className="info-item">
                  <Cpu size={20} />
                  <div>
                    <div className="info-label">CPU Cores</div>
                    <div className="info-value">{metrics.cpu.count}</div>
                  </div>
                </div>
                <div className="info-item">
                  <Network size={20} />
                  <div>
                    <div className="info-label">Network RX</div>
                    <div className="info-value">
                      {formatBytes(metrics.network.bytes_recv)} GB
                    </div>
                  </div>
                </div>
                <div className="info-item">
                  <Network size={20} />
                  <div>
                    <div className="info-label">Network TX</div>
                    <div className="info-value">
                      {formatBytes(metrics.network.bytes_sent)} GB
                    </div>
                  </div>
                </div>
              </div>
            </div>

            {/* CPU Section */}
            <div className="card metric-section">
              <h3 className="section-heading">
                <button type="button" className="section-header"
                  aria-expanded={expandedSections.cpu} aria-controls="cpu-metrics"
                  onClick={() => toggleSection('cpu')}>
                  <span className="section-title"><Cpu size={20} aria-hidden="true" /> CPU Performance</span>
                  <ChevronDown className="motion-chevron" size={20} aria-hidden="true" />
                </button>
              </h3>
              <div id="cpu-metrics" className="motion-reveal" hidden={!expandedSections.cpu}>
                <div className="metric-grid">
                  <div className="metric-card">
                    <Thermometer size={24} className={`icon-${getTempStatus(metrics.cpu.temperature)}`} />
                    <div className="metric-value">
                      {metrics.cpu.temperature}
                      <span className="metric-unit">°C</span>
                    </div>
                    <div className="metric-label">Temperature</div>
                  </div>

                  <div className="metric-card">
                    <Gauge size={24} />
                    <div className="metric-value">
                      {metrics.cpu.frequency}
                      <span className="metric-unit">MHz</span>
                    </div>
                    <div className="metric-label">Frequency</div>
                  </div>

                  <div className="metric-card">
                    <Activity size={24} className={`icon-${getStatusColor(metrics.cpu.percent)}`} />
                    <div className="metric-value">
                      {metrics.cpu.percent}
                      <span className="metric-unit">%</span>
                    </div>
                    <div className="metric-label">Usage</div>
                  </div>
                </div>

                <div className="cores-grid">
                  {metrics.cpu.per_core.map((usage, index) => (
                    <div key={`core-${index}`} className="core-item">
                      <div className="core-label">Core {index}</div>
                      <div className="progress-bar">
                        <div
                          className="progress-fill motion-meter"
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
              <h3 className="section-heading">
                <button type="button" className="section-header"
                  aria-expanded={expandedSections.memory} aria-controls="memory-metrics"
                  onClick={() => toggleSection('memory')}>
                  <span className="section-title"><MemoryStick size={20} aria-hidden="true" /> Memory</span>
                  <ChevronDown className="motion-chevron" size={20} aria-hidden="true" />
                </button>
              </h3>
              <div id="memory-metrics" className="motion-reveal" hidden={!expandedSections.memory}>
                <div className="metric-grid">
                  <div className="metric-card">
                    <MemoryStick size={24} className={`icon-${getStatusColor(metrics.memory.percent)}`} />
                    <div className="metric-value">
                      {metrics.memory.percent}
                      <span className="metric-unit">%</span>
                    </div>
                    <div className="metric-label">Used</div>
                  </div>

                  <div className="metric-card">
                    <div className="metric-value">
                      {formatBytes(metrics.memory.used)}
                      <span className="metric-unit">GB</span>
                    </div>
                    <div className="metric-label">Used Memory</div>
                  </div>

                  <div className="metric-card">
                    <div className="metric-value">
                      {formatBytes(metrics.memory.total)}
                      <span className="metric-unit">GB</span>
                    </div>
                    <div className="metric-label">Total Memory</div>
                  </div>
                </div>

                <div className="progress-bar-large">
                  <div
                    className="progress-fill motion-meter"
                    style={{ '--meter-value': metrics.memory.percent / 100 }}
                  ></div>
                </div>
                <div className="progress-info">
                  <span>{formatBytes(metrics.memory.used)} GB used</span>
                  <span>{formatBytes(metrics.memory.available)} GB available</span>
                </div>
              </div>
            </div>

            {/* Disk Section */}
            <div className="card metric-section">
              <h3 className="section-heading">
                <button type="button" className="section-header"
                  aria-expanded={expandedSections.disk} aria-controls="disk-metrics"
                  onClick={() => toggleSection('disk')}>
                  <span className="section-title"><HardDrive size={20} aria-hidden="true" /> Disk Storage</span>
                  <ChevronDown className="motion-chevron" size={20} aria-hidden="true" />
                </button>
              </h3>
              <div id="disk-metrics" className="motion-reveal" hidden={!expandedSections.disk}>
                <div className="metric-grid">
                  <div className="metric-card">
                    <HardDrive size={24} className={`icon-${getStatusColor(metrics.disk.percent)}`} />
                    <div className="metric-value">
                      {metrics.disk.percent}
                      <span className="metric-unit">%</span>
                    </div>
                    <div className="metric-label">Used</div>
                  </div>

                  <div className="metric-card">
                    <div className="metric-value">
                      {formatBytes(metrics.disk.used)}
                      <span className="metric-unit">GB</span>
                    </div>
                    <div className="metric-label">Used Space</div>
                  </div>

                  <div className="metric-card">
                    <div className="metric-value">
                      {formatBytes(metrics.disk.total)}
                      <span className="metric-unit">GB</span>
                    </div>
                    <div className="metric-label">Total Space</div>
                  </div>
                </div>

                <div className="progress-bar-large">
                  <div
                    className="progress-fill motion-meter"
                    style={{ '--meter-value': metrics.disk.percent / 100 }}
                  ></div>
                </div>
                <div className="progress-info">
                  <span>{formatBytes(metrics.disk.used)} GB used</span>
                  <span>{formatBytes(metrics.disk.free)} GB free</span>
                </div>
              </div>
            </div>
          </div>
        )}

        {activeTab === 'charts' && (
          <div className="charts-view motion-enter">
            <SystemChart history={history} onTimeRangeChange={fetchHistory} />
          </div>
        )}

        {activeTab === 'processes' && (
          <div className="processes-view">
            <ProcessList />
          </div>
        )}

        {activeTab === 'control' && user.is_admin && hardwareControls && (
          <div className="control-view">
            <SystemControls />
          </div>
        )}
        {activeTab === 'cicd' && <CicdDashboard isAdmin={user.is_admin} />}
      </main>

      {/* Footer */}
      <footer className="dashboard-footer">
        <div className="footer-content">
          <span>Raspy Monitor</span>
          <span>•</span>
          <span>Last updated: {new Date(metrics.timestamp).toLocaleTimeString()}</span>
          <span>•</span>
          <span className="text-accent">raspy.k1taru.space</span>
        </div>
      </footer>
    </div>
  );
}

export default Dashboard;
