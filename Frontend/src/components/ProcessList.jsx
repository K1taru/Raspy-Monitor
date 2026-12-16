import React, { useState, useEffect, useCallback } from 'react';
import axios from 'axios';
import { Activity, Search, RefreshCw } from 'lucide-react';
import LoadingStatus, { Spinner } from './LoadingStatus';
import '../styles/ProcessList.css';

function ProcessList() {
  const [processes, setProcesses] = useState([]);
  const [loading, setLoading] = useState(true);
  const [refreshing, setRefreshing] = useState(false);
  const [searchTerm, setSearchTerm] = useState('');
  const [sortBy, setSortBy] = useState('cpu');

  const fetchProcesses = useCallback(async () => {
    try {
      const response = await axios.get('/processes');
      setProcesses(response.data);
      setLoading(false);
    } catch (error) {
      console.error('Error fetching processes:', error);
    }
  }, []);

  useEffect(() => {
    fetchProcesses();
    const interval = setInterval(fetchProcesses, 5000);
    return () => clearInterval(interval);
  }, [fetchProcesses]);

  async function refreshProcesses() {
    setRefreshing(true);
    try {
      await fetchProcesses();
    } finally {
      setRefreshing(false);
    }
  }

  const filteredProcesses = processes
    .filter(proc => 
      proc.name.toLowerCase().includes(searchTerm.toLowerCase())
    )
    .sort((a, b) => {
      if (sortBy === 'cpu')       return b.cpu - a.cpu;
      if (sortBy === 'memory')    return b.memory - a.memory;
      if (sortBy === 'memory_mb') return b.memory_mb - a.memory_mb;
      return 0;
    });

  if (loading) {
    return (
      <div className="card">
        <LoadingStatus panel>Loading processes…</LoadingStatus>
      </div>
    );
  }

  return (
    <div className="card">
      <div className="process-header panel-header">
        <h2>
          <Activity size={20} aria-hidden="true" />
          Running Processes
        </h2>
        
        <div className="process-controls control-group">
          <label className="field search-box">
            <Search size={16} aria-hidden="true" />
            <input
              type="search"
              aria-label="Search processes"
              placeholder="Search processes..."
              value={searchTerm}
              onChange={(e) => setSearchTerm(e.target.value)}
            />
          </label>

          <button className="btn display-label" onClick={refreshProcesses} disabled={refreshing}>
            {refreshing ? <Spinner /> : <RefreshCw size={16} aria-hidden="true" />}
            {refreshing ? 'Refreshing…' : 'Refresh'}
          </button>
        </div>
      </div>

      <div className="sort-buttons control-group" role="group" aria-label="Sort processes">
        <button
          className="btn btn-choice btn-choice--gradient" aria-pressed={sortBy === 'cpu'}
          onClick={() => setSortBy('cpu')}
        >
          Sort by CPU
        </button>
        <button
          className="btn btn-choice btn-choice--gradient" aria-pressed={sortBy === 'memory'}
          onClick={() => setSortBy('memory')}
        >
          Sort by Memory %
        </button>
        <button
          className="btn btn-choice btn-choice--gradient" aria-pressed={sortBy === 'memory_mb'}
          onClick={() => setSortBy('memory_mb')}
        >
          Sort by Used Memory
        </button>
      </div>

      <div className="process-table-container" role="region" aria-label="Process table" tabIndex={0}>
        <table className="process-table">
          <thead>
            <tr>
              <th scope="col" className="data-label">PID</th>
              <th scope="col" className="data-label">Process Name</th>
              <th scope="col" className="data-label">CPU %</th>
              <th scope="col" className="data-label">Memory %</th>
              <th scope="col" className="data-label">Used (MB)</th>
              <th scope="col" className="data-label">Status</th>
            </tr>
          </thead>
          <tbody>
            {filteredProcesses.map((proc) => (
              <tr key={proc.pid}>
                <td className="pid-cell data-value">{proc.pid}</td>
                <td className="name-cell data-value">{proc.name}</td>
                <td className="metric-cell data-value">
                  <div className="metric-bar-container">
                    <div className="meter" aria-hidden="true">
                      <div className="meter-fill motion-meter" style={{ '--meter-value': Math.min(proc.cpu, 100) / 100 }} />
                    </div>
                    <span>{proc.cpu}%</span>
                  </div>
                </td>
                <td className="metric-cell data-value">
                  <div className="metric-bar-container">
                    <div className="meter" aria-hidden="true">
                      <div className="meter-fill memory-bar motion-meter" style={{ '--meter-value': Math.min(proc.memory, 100) / 100 }} />
                    </div>
                    <span>{proc.memory}%</span>
                  </div>
                </td>
                <td className="metric-cell data-value">
                  <span>{proc.memory_mb} MB</span>
                </td>
                <td>
                  <span className="badge badge--good">Running</span>
                </td>
              </tr>
            ))}
          </tbody>
        </table>
      </div>

      {filteredProcesses.length === 0 && (
        <div className="no-results">
          <p>No processes found matching "{searchTerm}"</p>
        </div>
      )}

      <div className="process-footer">
        <p>Showing top {filteredProcesses.length} processes</p>
      </div>
    </div>
  );
}

export default ProcessList;
