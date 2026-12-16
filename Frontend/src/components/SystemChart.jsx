import React, { useState } from 'react';
import { LineChart, Line, XAxis, YAxis, CartesianGrid, Legend, Tooltip, ResponsiveContainer } from 'recharts';
import '../styles/SystemChart.css';

const timeRanges = [1, 6, 24];
const metrics = {
  cpu_temp: { name: 'CPU Temp (°C)', color: 'var(--accent-danger)', yAxis: 'left' },
  cpu_percent: { name: 'CPU Usage (%)', color: 'var(--accent-primary)', yAxis: 'right' },
  ram_percent: { name: 'RAM Usage (%)', color: 'var(--accent-secondary)', yAxis: 'right' },
  disk_percent: { name: 'Disk Usage (%)', color: 'var(--accent-warning)', yAxis: 'right' },
};

function SystemChart({ history, onTimeRangeChange }) {
  const [timeRange, setTimeRange] = useState(1);
  const [selectedMetrics, setSelectedMetrics] = useState({
    cpu_temp: true,
    cpu_percent: true,
    ram_percent: false,
    disk_percent: false,
  });

  const visibleMetrics = Object.entries(metrics).filter(([key]) => selectedMetrics[key]);
  const chartData = history.map(point => ({
    ...point,
    time: new Date(point.timestamp).toLocaleTimeString('en-US', { hour: '2-digit', minute: '2-digit' }),
  }));
  const emptyMessage = chartData.length === 0 ? 'Collecting data… Check back in a minute.' : 'Select a metric to plot.';

  return (
    <section className="card history-panel" aria-labelledby="history-title">
      <div className="panel-header">
        <h2 id="history-title">System Performance History</h2>
        <div className="control-group time-range-selector" role="group" aria-label="History range">
          {timeRanges.map(hours => (
            <button key={hours} type="button" className="btn btn-choice btn-choice--gradient"
              aria-label={hours === 1 ? '1 hour' : `${hours} hours`}
              aria-pressed={timeRange === hours} onClick={() => {
                setTimeRange(hours);
                onTimeRangeChange?.(hours);
              }}>
              {hours}H
            </button>
          ))}
        </div>
      </div>

      <div className="control-group metric-toggles" role="group" aria-label="Chart metrics">
        {Object.entries(metrics).map(([key, config]) => (
          <button key={key} type="button" className="btn btn-choice"
            aria-pressed={selectedMetrics[key]} style={{ '--button-accent': config.color }}
            onClick={() => setSelectedMetrics(previous => ({ ...previous, [key]: !previous[key] }))}>
            <span className="metric-indicator" aria-hidden="true" />
            {config.name}
          </button>
        ))}
      </div>

      <div className="chart-wrapper">
        {chartData.length === 0 || visibleMetrics.length === 0 ? (
          <p className="no-data">{emptyMessage}</p>
        ) : (
          <ResponsiveContainer width="100%" height="100%">
            <LineChart data={chartData} accessibilityLayer aria-label="System readings by time"
              margin={{ top: 8, right: 4, bottom: 0, left: 4 }}>
              <CartesianGrid strokeDasharray="3 3" stroke="var(--border)" />
              <XAxis dataKey="time" stroke="var(--text-secondary)" minTickGap={24} />
              <YAxis yAxisId="left" width={52} stroke="var(--text-secondary)"
                hide={!selectedMetrics.cpu_temp} label={{ value: 'Temp (°C)', angle: -90, position: 'insideLeft' }} />
              <YAxis yAxisId="right" orientation="right" width={52} stroke="var(--text-secondary)"
                hide={!visibleMetrics.some(([, config]) => config.yAxis === 'right')}
                label={{ value: 'Usage (%)', angle: 90, position: 'insideRight' }} />
              <Tooltip
                isAnimationActive={false}
                contentStyle={{
                  backgroundColor: 'var(--bg-card)',
                  border: '1px solid var(--border-bright)',
                  borderRadius: 'var(--radius-control)',
                  fontFamily: 'var(--font-mono)',
                  fontSize: 'var(--text-xs)',
                }}
                labelStyle={{ color: 'var(--text-primary)' }}
              />
              <Legend wrapperStyle={{ fontFamily: 'var(--font-mono)', fontSize: 'var(--text-xs)' }} />
              {visibleMetrics.map(([key, config]) => (
                <Line key={key} dataKey={key} name={config.name} yAxisId={config.yAxis}
                  type="monotone" stroke={config.color} strokeWidth={2} dot={false}
                  activeDot={{ r: 4 }} isAnimationActive={false} />
              ))}
            </LineChart>
          </ResponsiveContainer>
        )}
      </div>
    </section>
  );
}

export default SystemChart;
