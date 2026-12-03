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
    <div className="card process-list-container motion-enter">
      <div className="process-header">
        <h2>
          <Activity size={24} />
          Running Processes
        </h2>
        
        <div className="process-controls">
          <div className="search-box">
            <Search size={16} />
            <input
              type="text"
              placeholder="Search processes..."
              value={searchTerm}
              onChange={(e) => setSearchTerm(e.target.value)}
            />
          </div>

          <button className="btn btn-secondary" onClick={refreshProcesses} disabled={refreshing}>
            {refreshing ? <Spinner /> : <RefreshCw size={16} aria-hidden="true" />}
            {refreshing ? 'Refreshing…' : 'Refresh'}
          </button>
        </div>
      </div>

      <div className="sort-buttons">
        <button
          className={`sort-btn ${sortBy === 'cpu' ? 'active' : ''}`}
          onClick={() => setSortBy('cpu')}
        >
          Sort by CPU
        </button>
        <button
          className={`sort-btn ${sortBy === 'memory' ? 'active' : ''}`}
          onClick={() => setSortBy('memory')}
        >
          Sort by Memory %
        </button>
        <button
          className={`sort-btn ${sortBy === 'memory_mb' ? 'active' : ''}`}
          onClick={() => setSortBy('memory_mb')}
        >
          Sort by Used Memory
        </button>
      </div>

      <div className="process-table-container">
        <table className="process-table">
          <thead>
            <tr>
              <th>PID</th>
              <th>Process Name</th>
              <th>CPU %</th>
              <th>Memory %</th>
              <th>Used (MB)</th>
              <th>Status</th>
            </tr>
          </thead>
          <tbody>
            {filteredProcesses.map((proc) => (
              <tr key={proc.pid}>
                <td className="pid-cell">{proc.pid}</td>
                <td className="name-cell">{proc.name}</td>
                <td className="metric-cell">
                  <div className="metric-bar-container">
                    <div className="metric-bar-track">
                      <div className="metric-bar cpu-bar motion-meter" style={{ '--meter-value': Math.min(proc.cpu, 100) / 100 }} />
                    </div>
                    <span>{proc.cpu}%</span>
                  </div>
                </td>
                <td className="metric-cell">
                  <div className="metric-bar-container">
                    <div className="metric-bar-track">
                      <div className="metric-bar memory-bar motion-meter" style={{ '--meter-value': Math.min(proc.memory, 100) / 100 }} />
                    </div>
                    <span>{proc.memory}%</span>
                  </div>
                </td>
                <td className="metric-cell">
                  <span>{proc.memory_mb} MB</span>
                </td>
                <td className="status-cell">
                  <span className="status-badge running">Running</span>
                </td>
              </tr>
            ))}
          </tbody>
        </table>
      </div>

      {filteredProcesses.length === 0 && (
        <div className="no-results motion-enter">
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
