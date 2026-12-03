import React, { useState, useEffect, useRef } from 'react';
import axios from 'axios';
import { Settings, Cpu, Fan, Power, AlertCircle, Check, Wind, Zap } from 'lucide-react';
import FanCurve from './FanCurve';
import { useStepUp } from './StepUp';
import LoadingStatus from './LoadingStatus';
import '../styles/SystemControls.css';

function SystemControls() {
  const [governor, setGovernor] = useState({
    current: '',
    available: []
  });
  const [fan, setFan] = useState({ available: false, speed: 50, rpm: 0, mode: 'kernel', manualSpeed: 50 });
  const [fanSpeed, setFanSpeed] = useState(50);
  const [loading, setLoading] = useState(true);
  const [message, setMessage] = useState(null);
  const stepUp = useStepUp();
  const fanPollRef = useRef(null);

  useEffect(() => {
    Promise.all([fetchGovernor(), fetchFan()]);
    // Poll fan status every 2s
    fanPollRef.current = setInterval(fetchFanSilent, 2000);
    return () => clearInterval(fanPollRef.current);
  }, []);

  const fetchGovernor = async () => {
    try {
      const response = await axios.get('/system/governor');
      setGovernor(response.data);
    } catch (error) {
      console.error('Error fetching governor:', error);
    } finally {
      setLoading(false);
    }
  };

  const fetchFan = async () => {
    try {
      const response = await axios.get('/system/fan');
      setFan(response.data);
      if (response.data.manualSpeed !== undefined) setFanSpeed(response.data.manualSpeed);
    } catch (error) {
      console.error('Error fetching fan status:', error);
    }
  };

  const fetchFanSilent = async () => {
    try {
      const response = await axios.get('/system/fan');
      setFan(response.data);
    } catch {
      // silent — don't spam console on transient errors
    }
  };

  const handleGovernorChange = (newGovernor) => stepUp({
    title: `Set CPU governor to ${newGovernor}`,
    url: '/system/governor',
    payload: { governor: newGovernor },
    onSuccess: ({ message }) => {
      showMessage('success', message);
      fetchGovernor();
    },
  });

  const handleFanMode = (mode) => stepUp({
    title: `Set fan mode to ${mode}`,
    url: '/system/fan',
    payload: { mode },
    onSuccess: ({ message }) => {
      showMessage('success', message);
      fetchFan();
    },
  });

  const saveFanSpeed = () => stepUp({
    title: `Set fan speed to ${fanSpeed}%`,
    url: '/system/fan',
    payload: { speed: fanSpeed },
    onSuccess: ({ message }) => {
      showMessage('success', message);
      fetchFan();
    },
  });

  const handleReboot = () => stepUp({
    title: 'Reboot the Raspberry Pi',
    description: 'A reboot will disconnect all users.',
    url: '/system/reboot',
    onSuccess: ({ message }) => showMessage('success', message),
  });

  const showMessage = (type, text) => {
    setMessage({ type, text });
    setTimeout(() => setMessage(null), 5000);
  };

  const governorDescriptions = {
    'ondemand': 'Dynamically scales frequency based on load',
    'performance': 'Always runs at maximum frequency',
    'powersave': 'Always runs at minimum frequency',
    'conservative': 'Similar to ondemand but more gradual',
    'schedutil': 'Scheduler-driven CPU frequency selection'
  };

  if (loading) {
    return (
      <div className="card">
        <LoadingStatus panel>Loading system controls…</LoadingStatus>
      </div>
    );
  }

  return (
    <div className="system-controls-container motion-enter">
      {message && (
        <div className={`message-banner motion-enter ${message.type}`}>
          {message.type === 'success' ? <Check size={20} /> : <AlertCircle size={20} />}
          <span>{message.text}</span>
        </div>
      )}

      {/* CPU Governor Control */}
      <div className="card control-section">
        <div className="section-icon">
          <Cpu size={32} />
        </div>
        
        <h2>CPU Performance Profile</h2>
        <p className="section-description">
          Control how the CPU manages its frequency and power consumption
        </p>

        <div className="current-setting">
          <span className="label">Current Governor:</span>
          <span className="value">{governor.current || 'Unknown'}</span>
        </div>

        <div className="governor-grid">
          {governor.available.map((gov) => (
            <button
              key={gov}
              className={`governor-card ${governor.current === gov ? 'active' : ''}`}
              onClick={() => handleGovernorChange(gov)}
              disabled={governor.current === gov}
            >
              <div className="governor-name">{gov}</div>
              <div className="governor-description">
                {governorDescriptions[gov] || 'CPU frequency governor'}
              </div>
              {governor.current === gov && (
                <div className="active-badge">
                  <Check size={16} />
                  Active
                </div>
              )}
            </button>
          ))}
        </div>
      </div>

      {/* Fan Control */}
      <div className="card control-section">
        <div className="section-icon">
          <Fan size={32} />
        </div>

        <h2>Fan Control</h2>
        <p className="section-description">
          Raspy Monitor runs the fan curve by default. Cooling returns to the Pi if fan control fails or Raspy Monitor stops.
        </p>

        {!fan.available ? (
          <div className="info-box">
            <AlertCircle size={20} />
            <div>
              <p><strong>Fan control unavailable</strong></p>
              <p className="text-muted">
                {fan.message || 'Check the Pi fan connection and the hardware service.'}
              </p>
            </div>
          </div>
        ) : (
          <>
            <div className="fan-status-row">
              <div className="fan-stat">
                <span className="label">RPM</span>
                <span className="value">
                  <Wind size={16} />
                  {fan.rpm > 0 ? fan.rpm : '—'}
                </span>
              </div>
              <div className="fan-stat">
                <span className="label">Speed</span>
                <span className="value">{fan.speed}%</span>
              </div>
              <div className="fan-stat">
                <span className="label">Mode</span>
                <span className={`value ${fan.mode === 'turbo' ? 'text-danger' : fan.mode === 'auto' ? 'text-accent' : ''}`}>
                  {fan.mode?.toUpperCase()}
                </span>
              </div>
            </div>

            {/* Mode buttons */}
            <div className="fan-mode-buttons">
              <button
                className={`mode-btn ${fan.mode === 'auto' ? 'active auto' : ''}`}
                onClick={() => handleFanMode('auto')}
              >
                <Fan size={16} />
                Auto
              </button>
              <button
                className={`mode-btn ${fan.mode === 'manual' ? 'active manual' : ''}`}
                onClick={() => handleFanMode('manual')}
              >
                <Settings size={16} />
                Manual
              </button>
              <button
                className={`mode-btn turbo-btn ${fan.mode === 'turbo' ? 'active turbo' : ''}`}
                onClick={() => handleFanMode('turbo')}
              >
                <Zap size={16} />
                Turbo
              </button>
            </div>

            {/* Manual speed slider — only when in manual mode */}
            <div className={`fan-slider-group ${fan.mode !== 'manual' ? 'disabled' : ''}`}>
              <div className="slider-labels">
                <span>0%</span>
                <span className="slider-current">{fanSpeed}%</span>
                <span>100%</span>
              </div>
              <input
                type="range"
                min="0"
                max="100"
                value={fanSpeed}
                disabled={fan.mode !== 'manual'}
                onChange={(e) => setFanSpeed(Number(e.target.value))}
                className="fan-slider"
              />
              <button className="btn btn-secondary" onClick={saveFanSpeed}>Apply fan speed</button>
            </div>
          </>
        )}
      </div>

      {/* Fan Speed Curve */}
      {fan.available && (
        <div className="card control-section">
          <div className="section-icon">
            <Settings size={32} />
          </div>

          <h2>Fan Speed Curve</h2>
          <p className="section-description">
            Set the fan speed for each temperature in Auto mode. At 60°C, the fan runs at full speed for cooling safety.
          </p>

          <FanCurve />
        </div>
      )}

      {/* System Power */}
      <div className="card control-section danger-zone">
        <div className="section-icon danger">
          <Power size={32} />
        </div>
        
        <h2>System Power</h2>
        <p className="section-description">
          Manage system power state
        </p>

        <div className="danger-warning">
          <AlertCircle size={20} />
          <span>Warning: These actions will affect system availability</span>
        </div>

        <div className="power-controls">
          <button 
            className="btn btn-danger"
            onClick={handleReboot}
          >
            <Power size={18} />
            Reboot System
          </button>
        </div>
      </div>
    </div>
  );
}

export default SystemControls;
