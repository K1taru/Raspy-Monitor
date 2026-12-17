import React, { useState, useEffect, useRef } from 'react';
import axios from 'axios';
import { Settings, Cpu, Fan, Power, AlertCircle, Check, Zap } from 'lucide-react';
import { protectedPost } from '../api';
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
  const [saving, setSaving] = useState(false);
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

  const saveControl = async (url, settings, refresh) => {
    setSaving(true);
    try {
      const { data } = await protectedPost(url, settings);
      showMessage('success', data.message);
      await refresh();
    } catch (error) {
      showMessage('error', error.response?.data?.error || 'Unable to update system settings.');
    } finally {
      setSaving(false);
    }
  };

  const handleReboot = () => stepUp({
    title: 'Reboot the Raspberry Pi',
    description: 'A reboot will disconnect all users.',
    url: '/system/reboot',
    requireTotp: true,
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
    <div className="system-controls-container">
      {message && (
        <div className={`notice notice--${message.type} motion-enter`} role="status">
          {message.type === 'success' ? <Check size={20} aria-hidden="true" /> : <AlertCircle size={20} aria-hidden="true" />}
          <span>{message.text}</span>
        </div>
      )}

      {/* CPU Governor Control */}
      <div className="card">
        <h2 className="control-title">CPU Performance Profile <Cpu size={26} aria-hidden="true" /></h2>
        <p className="section-description">
          Control how the CPU manages its frequency and power consumption
        </p>

        <div className="current-setting">
          <span className="data-label">Current Governor:</span>
          <span className="data-value">{governor.current || 'Unknown'}</span>
        </div>

        <div className="governor-grid">
          {governor.available.map((gov) => (
            <button
              key={gov}
              className="btn btn-choice governor-card" aria-pressed={governor.current === gov}
              onClick={() => saveControl('/system/governor', { governor: gov }, fetchGovernor)}
              disabled={saving || governor.current === gov}
            >
              <span className="display-label governor-name">{gov}</span>
              <div className="governor-description">
                {governorDescriptions[gov] || 'CPU frequency governor'}
              </div>
              {governor.current === gov && (
                <div className="badge badge--accent display-label governor-active">
                  <Check size={16} aria-hidden="true" />
                  Active
                </div>
              )}
            </button>
          ))}
        </div>
      </div>

      {/* Fan Control */}
      <div className="card">
        <h2 className="control-title">Fan Control <Fan size={26} aria-hidden="true" /></h2>
        <p className="section-description">
          Raspy Monitor runs the fan curve by default. Cooling returns to the Pi if fan control fails or Raspy Monitor stops.
        </p>

        {!fan.available ? (
          <div className="notice">
            <AlertCircle size={20} aria-hidden="true" />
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
                <span className="data-label">RPM</span>
                <span className="data-value">
                  {fan.rpm > 0 ? fan.rpm : '—'}
                </span>
              </div>
              <div className="fan-stat">
                <span className="data-label">Speed</span>
                <span className="data-value">{fan.speed}%</span>
              </div>
              <div className="fan-stat">
                <span className="data-label">Mode</span>
                <span className={`data-value ${fan.mode === 'turbo' ? 'text-danger' : fan.mode === 'auto' ? 'text-accent' : ''}`}>
                  {fan.mode?.toUpperCase()}
                </span>
              </div>
            </div>

            {/* Mode buttons */}
            <div className="fan-mode-buttons control-group" role="group" aria-label="Fan mode">
              <button
                className="btn btn-choice display-label" aria-pressed={fan.mode === 'auto'}
                onClick={() => saveControl('/system/fan', { mode: 'auto' }, fetchFan)}
                disabled={saving}
              >
                <Fan size={16} aria-hidden="true" />
                Auto
              </button>
              <button
                className="btn btn-choice display-label mode-manual" aria-pressed={fan.mode === 'manual'}
                onClick={() => saveControl('/system/fan', { mode: 'manual' }, fetchFan)}
                disabled={saving}
              >
                <Settings size={16} aria-hidden="true" />
                Manual
              </button>
              <button
                className="btn btn-choice display-label mode-turbo" aria-pressed={fan.mode === 'turbo'}
                onClick={() => saveControl('/system/fan', { mode: 'turbo' }, fetchFan)}
                disabled={saving}
              >
                <Zap size={16} aria-hidden="true" />
                Turbo
              </button>
            </div>

            {/* The slider shows manual speed and can be edited in Manual mode. */}
            <div className="fan-slider-group">
              <div className="slider-labels data-value" aria-hidden="true">
                <span>0%</span>
                <span className="slider-current">{fanSpeed}%</span>
                <span>100%</span>
              </div>
              <input
                type="range"
                min="0"
                max="100"
                value={fanSpeed}
                disabled={saving || fan.mode !== 'manual'}
                onChange={(e) => setFanSpeed(Number(e.target.value))}
                className="range fan-slider" aria-label="Manual fan speed" aria-valuetext={`${fanSpeed}%`}
              />
              {fan.mode === 'manual' && <button className="btn display-label" disabled={saving}
                onClick={() => saveControl('/system/fan', { speed: fanSpeed }, fetchFan)}>Apply fan speed</button>}
            </div>
          </>
        )}
      </div>

      {/* Fan Speed Curve */}
      {fan.available && (
        <div className="card fan-curve-card">
          <h2 className="control-title">Fan Speed Curve <Settings size={26} aria-hidden="true" /></h2>
          <p className="section-description">
            Set the fan speed for each temperature in Auto mode. At 60°C, the fan runs at full speed for cooling safety.
          </p>

          <FanCurve />
        </div>
      )}

      {/* System Power */}
      <div className="card danger-zone">
        <h2 className="control-title">System Power <Power size={26} aria-hidden="true" /></h2>
        <p className="section-description">
          Manage system power state
        </p>

        <div className="notice notice--error">
          <AlertCircle size={20} aria-hidden="true" />
          <span>Warning: These actions will affect system availability</span>
        </div>

        <button className="btn btn-danger" onClick={handleReboot}>
          <Power size={16} aria-hidden="true" /> Reboot System
        </button>
      </div>
    </div>
  );
}

export default SystemControls;
