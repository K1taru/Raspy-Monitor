import { useEffect, useState } from 'react';
import { BrowserRouter, Routes, Route, Navigate } from 'react-router-dom';
import axios from 'axios';
import { logout } from './api';
import Login from './pages/Login';
import Dashboard from './pages/Dashboard';
import StepUpProvider from './components/StepUp';
import LoadingStatus from './components/LoadingStatus';

export default function App() {
  const [user, setUser] = useState(null);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState('');

  useEffect(() => {
    try { localStorage.removeItem('token'); } catch { /* Browser storage can be disabled. */ }
    let active = true;
    const signedOut = () => setUser(null);
    window.addEventListener('raspy-signed-out', signedOut);
    axios.get('/auth/verify')
      .then(({ data }) => { if (active) setUser(data.user); })
      .catch((err) => {
        if (active && err.response?.status !== 401) setError('Session verification is temporarily unavailable.');
      })
      .finally(() => { if (active) setLoading(false); });
    return () => {
      active = false;
      window.removeEventListener('raspy-signed-out', signedOut);
    };
  }, []);

  const handleLogout = async () => {
    setError('');
    try {
      await logout();
      setUser(null);
    } catch {
      setError('Sign-out could not be confirmed. Try again.');
    }
  };

  if (loading) return <main className="loading-screen"><LoadingStatus>Loading…</LoadingStatus></main>;

  return (
    <BrowserRouter>
      {error && <p className="notice notice--error app-notice page-frame motion-enter" role="alert">{error}</p>}
      <Routes>
        <Route path="/login" element={user ? <Navigate to="/" replace /> : <Login onLogin={(next) => {
          setError('');
          setUser(next);
        }} />} />
        <Route path="/" element={user ? <StepUpProvider><Dashboard user={user} onLogout={handleLogout}
          onSessionEnded={() => setUser(null)} /></StepUpProvider> : <Navigate to="/login" replace />} />
      </Routes>
    </BrowserRouter>
  );
}
