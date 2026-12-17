import { useEffect, useRef, useState } from 'react';
import axios from 'axios';
import { Plus, Trash2, Save, AlertCircle, Check } from 'lucide-react';
import { protectedPost } from '../api';
import LoadingStatus from './LoadingStatus';
import '../styles/FanCurve.css';

const MAX_POINTS = 10;
const MAX_TEMPERATURE = 110;
const MAX_SPEED = 100;
const speedTicks = [100, 75, 50, 25, 0];

function sortPoints(points) {
  return [...points].sort((a, b) => Number(a.temp) - Number(b.temp));
}

function CurveValue({ id, field, label, unit, point, max, onChange, onBlur }) {
  return (
    <div className={`curve-value curve-value--${field}`}>
      <input type="number" className="field data-value" id={id} aria-label={label}
        min={0} max={max} step={1} inputMode="numeric" value={point[field]} required
        onChange={event => onChange(point.id, field, event.currentTarget.value)}
        onKeyDown={event => {
          if (event.key === 'Enter') {
            event.preventDefault();
            event.currentTarget.reportValidity();
          }
        }}
        onBlur={onBlur} />
      <span aria-hidden="true">{unit}</span>
    </div>
  );
}

export default function FanCurve() {
  const [points, setPoints] = useState([]);
  const [message, setMessage] = useState(null);
  const [loading, setLoading] = useState(true);
  const [saving, setSaving] = useState(false);
  const nextPointId = useRef(0);
  const editor = useRef(null);
  const focusPoint = useRef(null);

  useEffect(() => {
    const request = new AbortController();

    async function loadCurve() {
      try {
        const { data } = await axios.get('/system/fan/curve', { signal: request.signal });
        setPoints(sortPoints(data.points.map(({ temp, speed }) => ({
          id: nextPointId.current++, temp: String(temp), speed: String(speed),
        }))));
      } catch {
        if (!request.signal.aborted) setMessage({ type: 'error', text: 'Unable to load the fan curve.' });
      } finally {
        if (!request.signal.aborted) setLoading(false);
      }
    }

    loadCurve();
    return () => request.abort();
  }, []);

  useEffect(() => {
    if (focusPoint.current !== null) {
      editor.current?.querySelector(`#curve-temp-${focusPoint.current}`)?.focus();
      focusPoint.current = null;
    }
  }, [points]);

  function updatePoint(id, field, value) {
    setMessage(null);
    setPoints(current => current.map(point => point.id === id ? { ...point, [field]: value } : point));
  }

  function sortAfterTemperatureEdit(event) {
    if (event.currentTarget.validity.valid) setPoints(sortPoints);
  }

  function addPoint() {
    if (points.length >= MAX_POINTS) return;
    const last = sortPoints(points).at(-1);
    const point = {
      id: nextPointId.current++,
      temp: String(Math.min(MAX_TEMPERATURE, Number(last.temp) + 10)),
      speed: String(Math.min(MAX_SPEED, Number(last.speed) + 10)),
    };
    focusPoint.current = point.id;
    setMessage(null);
    setPoints(current => sortPoints([...current, point]));
  }

  function removePoint(index) {
    if (points.length <= 1) return;
    focusPoint.current = (points[index + 1] ?? points[index - 1]).id;
    setMessage(null);
    setPoints(current => current.filter(point => point.id !== points[index].id));
  }

  async function saveCurve(event) {
    event.preventDefault();
    if (saving) return;
    const ordered = sortPoints(points);
    const curve = ordered.map(({ temp, speed }) => ({ temp: Number(temp), speed: Number(speed) }));
    setSaving(true);
    setMessage(null);
    try {
      await protectedPost('/system/fan/curve', { points: curve });
      setPoints(ordered);
      setMessage({ type: 'success', text: 'Fan curve saved' });
    } catch (error) {
      setMessage({ type: 'error', text: error.response?.data?.error || 'Unable to save the fan curve.' });
    } finally {
      setSaving(false);
    }
  }

  if (loading) return <LoadingStatus panel>Loading fan curve…</LoadingStatus>;
  if (!points.length) return <p className="notice notice--error" role="alert">{message?.text || 'No fan curve was returned.'}</p>;

  return (
    <form className="fan-curve-container" onSubmit={saveCurve}>
      <fieldset className="curve-editor" disabled={saving} aria-label="Edit fan curve">
        <div className="curve-board">
          <div className="curve-scale" aria-hidden="true">
            <span className="data-label">Speed</span>
            <div className="curve-ticks data-value">
              {speedTicks.map(speed => <span key={speed}>{speed}%</span>)}
            </div>
            <span className="data-label">Temp</span>
          </div>
          <div className="curve-scroll" ref={editor} tabIndex={0} role="region" aria-label="Fan curve points"
            onFocus={event => {
              if (event.target !== event.currentTarget) {
                event.target.scrollIntoView({ block: 'nearest', inline: 'nearest' });
              }
            }}>
            <div className="curve-bank" style={{ '--curve-points': points.length }}>
              {points.map((point, index) => {
                const speed = Math.max(0, Math.min(MAX_SPEED, Number(point.speed)));
                const name = `Point ${index + 1}`;
                return (
                  <div className="curve-point" key={point.id}>
                    <CurveValue field="speed" label={`${name} speed (%)`} unit="%"
                      point={point} max={MAX_SPEED} onChange={updatePoint} />
                    <div className="curve-fader">
                      <input className="range" type="range" min={0} max={MAX_SPEED} step={1}
                        aria-label={`${name} fan speed`} aria-valuetext={`${speed}%`} aria-orientation="vertical"
                        value={speed} style={{ '--curve-speed': `${speed}%` }}
                        onChange={event => updatePoint(point.id, 'speed', event.currentTarget.value)} />
                    </div>
                    <CurveValue id={`curve-temp-${point.id}`} field="temp" label={`${name} temperature (°C)`} unit="°C"
                      point={point} max={MAX_TEMPERATURE} onChange={updatePoint} onBlur={sortAfterTemperatureEdit} />
                    <button className="btn btn-ghost curve-remove" type="button" disabled={points.length === 1}
                      onClick={() => removePoint(index)} aria-label={`Remove point ${index + 1}`}>
                      <Trash2 size={16} aria-hidden="true" />
                    </button>
                  </div>
                );
              })}
            </div>
          </div>
        </div>

        <div className="curve-actions">
          <div className="control-group">
            <button className="btn display-label" type="button" onClick={addPoint} disabled={points.length >= MAX_POINTS}>
              <Plus size={16} aria-hidden="true" /> Add Point
            </button>
            <span className="curve-hint data-value">{points.length}/{MAX_POINTS} points</span>
          </div>
          <button className="btn btn-primary display-label" type="submit">
            <Save size={16} aria-hidden="true" /> {saving ? 'Saving…' : 'Save Curve'}
          </button>
        </div>
      </fieldset>
      {message && (
        <div className={`notice notice--${message.type} motion-enter`} role={message.type === 'error' ? 'alert' : 'status'}>
          {message.type === 'success' ? <Check size={16} aria-hidden="true" /> : <AlertCircle size={16} aria-hidden="true" />}
          <span>{message.text}</span>
        </div>
      )}
    </form>
  );
}
