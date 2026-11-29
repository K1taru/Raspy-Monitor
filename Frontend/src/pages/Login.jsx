import { useState } from 'react';
import axios from 'axios';
import { Terminal } from 'lucide-react';
import '../styles/Login.css';

export default function Login({ onLogin }) {
  const [stage, setStage] = useState('password');
  const [challenge, setChallenge] = useState(null);
  const [enrollment, setEnrollment] = useState(null);
  const [error, setError] = useState('');
  const [busy, setBusy] = useState(false);

  async function submit(event) {
    event.preventDefault();
    const form = event.currentTarget;
    const data = Object.fromEntries(new FormData(form));
    setError('');
    setBusy(true);
    try {
      if (stage === 'password') {
        const { data: { csrf } } = await axios.get('/auth/login');
        const response = await axios.post('/auth/login', data, { headers: { 'X-CSRF-Token': csrf } });
        setChallenge({ csrf, passwordUpdate: response.data.password_update_required });
        form.reset();
        setStage(response.data.next === 'enroll' ? 'activate' : 'totp');
      } else {
        const paths = { activate: '/auth/enroll', confirm: '/auth/enroll/confirm', totp: '/auth/mfa' };
        const response = await axios.post(paths[stage], data, { headers: { 'X-CSRF-Token': challenge.csrf } });
        form.reset();
        if (stage === 'activate') {
          setEnrollment(response.data);
          setStage('confirm');
        } else {
          setEnrollment(null);
          onLogin(response.data.user);
        }
      }
    } catch (err) {
      setError(err.response?.data?.error || 'Sign-in request failed. Try again.');
      if (err.response?.data?.code === 'challenge_failed') {
        setEnrollment(null);
        setStage('password');
      }
    } finally {
      setBusy(false);
    }
  }

  return (
    <main className="login-page">
      <div className="login-container">
        <div className="login-card">
          <div className="login-header">
            <div className="login-icon"><Terminal size={48} /></div>
            <h1>RASPY MONITOR</h1>
          </div>
          {stage === 'activate' && <p>Enter the activation code from your Raspy Monitor operator.</p>}
          {stage === 'confirm' && (
            <div>
              <p>Scan with your authenticator app or enter the setup key manually.</p>
              <img src={enrollment.qr} alt="Authenticator setup QR code" width="180" height="180" />
              <p><code>{enrollment.seed}</code></p>
            </div>
          )}
          <form key={stage} className="login-form" onSubmit={submit}>
            {error && <p role="alert" className="error-message">{error}</p>}
            {stage === 'password' && (
              <>
                <label>Username <input name="username" autoComplete="username" maxLength={128} required /></label>
                <label>Password <input name="password" type="password" autoComplete="current-password" required /></label>
              </>
            )}
            {stage === 'activate' && (
              <label>Activation code <input name="activation_code" autoComplete="off" required /></label>
            )}
            {(stage === 'confirm' || stage === 'totp') && (
              <label>Authenticator code <input name="totp" inputMode="numeric" autoComplete="one-time-code"
                pattern="[0-9]{6}" required /></label>
            )}
            {stage === 'confirm' && challenge.passwordUpdate && (
              <label>New password <input name="new_password" type="password" autoComplete="new-password"
                required /></label>
            )}
            <button type="submit" className="btn btn-primary" disabled={busy}>
              {busy ? 'Verifying…' : 'Continue'}
            </button>
          </form>
          {stage !== 'password' && <button className="btn btn-secondary" disabled={busy} onClick={() => {
            setStage('password');
            setEnrollment(null);
            setChallenge(null);
            setError('');
          }}>Start over</button>}
        </div>
      </div>
    </main>
  );
}
