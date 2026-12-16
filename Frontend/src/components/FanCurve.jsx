import React, { useState, useEffect } from 'react';
import axios from 'axios';
import { Plus, Trash2, Save, AlertCircle, Check } from 'lucide-react';
import { protectedPost } from '../api';
import LoadingStatus from './LoadingStatus';
import '../styles/FanCurve.css';

function FanCurve() {
  const [points, setPoints] = useState([]);
  const [message, setMessage] = useState(null);
  const [loading, setLoading] = useState(true);
  const [saving, setSaving] = useState(false);

  useEffect(() => {
    fetchCurve();
  }, []);

  const fetchCurve = async () => {
    try {
      const res = await axios.get('/system/fan/curve');
      if (res.data.points?.length) {
        setPoints(res.data.points.sort((a, b) => a.temp - b.temp));
      }
    } catch (err) {
      console.error('Error fetching fan curve:', err);
    } finally {
      setLoading(false);
    }
  };

  const updatePoint = (index, field, value) => {
    const max = field === 'temp' ? 110 : 100;
    const clamped = Math.max(0, Math.min(max, Number(value) || 0));
    const updated = points.map((p, i) =>
      i === index ? { ...p, [field]: clamped } : p
    );
    setPoints(updated.sort((a, b) => a.temp - b.temp));
  };

  const addPoint = () => {
    if (points.length >= 10) return;
    const last = points[points.length - 1];
    const newPoint = {
      temp: Math.min(110, (last?.temp || 50) + 10),
      speed: Math.min(100, (last?.speed || 50) + 10),
    };
    setPoints([...points, newPoint].sort((a, b) => a.temp - b.temp));
  };

  const removePoint = (index) => {
    if (points.length <= 1) return;
    setPoints(points.filter((_, i) => i !== index));
  };

  const saveCurve = async () => {
    setSaving(true);
    try {
      await protectedPost('/system/fan/curve', { points });
      showMessage('success', 'Fan curve saved');
    } catch (error) {
      showMessage('error', error.response?.data?.error || 'Unable to save the fan curve.');
    } finally {
      setSaving(false);
    }
  };

  const showMessage = (type, text) => {
    setMessage({ type, text });
    setTimeout(() => setMessage(null), 4000);
  };

  if (loading) return <LoadingStatus panel>Loading fan curve…</LoadingStatus>;

  return (
    <div className="fan-curve-container">
      {message && (
        <div className={`notice notice--${message.type} motion-enter`} role="status">
          {message.type === 'success' ? <Check size={16} aria-hidden="true" /> : <AlertCircle size={16} aria-hidden="true" />}
          <span>{message.text}</span>
        </div>
      )}

      <div className="curve-table">
        <div className="curve-row curve-head" aria-hidden="true">
          <span className="data-label">Temp</span>
          <span className="data-label">Speed</span>
        </div>
        {points.map((point, index) => (
          <div className="curve-row" key={index}>
            <label className="curve-point curve-point--temp">
              <span className="data-label">Temp</span>
              <input
                type="range"
                min="0"
                max="110"
                value={point.temp}
                onChange={(e) => updatePoint(index, 'temp', e.target.value)}
                className="range" aria-label={`Point ${index + 1} temp`}
                aria-valuetext={`${point.temp}°C`}
              />
              <span className="data-value" aria-hidden="true">{point.temp}°C</span>
            </label>
            <label className="curve-point curve-point--speed">
              <span className="data-label">Speed</span>
              <input
                type="range"
                min="0"
                max="100"
                value={point.speed}
                onChange={(e) => updatePoint(index, 'speed', e.target.value)}
                className="range" aria-label={`Point ${index + 1} speed`}
                aria-valuetext={`${point.speed}%`}
              />
              <span className="data-value" aria-hidden="true">{point.speed}%</span>
            </label>
            <div className="curve-col-bar" aria-hidden="true">
              <div className="meter">
                <div
                  className="meter-fill motion-meter"
                  style={{ '--meter-value': point.speed / 100 }}
                />
              </div>
            </div>
            <div className="curve-col-action">
              {points.length > 1 && (
                <button
                  className="btn btn-ghost" type="button"
                  onClick={() => removePoint(index)}
                  aria-label={`Remove point ${index + 1}`}
                >
                  <Trash2 size={16} aria-hidden="true" />
                </button>
              )}
            </div>
          </div>
        ))}
      </div>

      <div className="curve-actions">
        <div className="control-group">
          {points.length < 10 && (
            <button className="btn display-label curve-add" onClick={addPoint}>
              <Plus size={16} aria-hidden="true" />
              Add Point
            </button>
          )}
          <span className="curve-hint data-value">{points.length}/10 points</span>
        </div>
        <button className="btn btn-primary display-label" onClick={saveCurve} disabled={saving}>
          <Save size={16} aria-hidden="true" />
          Save Curve
        </button>
      </div>
    </div>
  );
}

export default FanCurve;
