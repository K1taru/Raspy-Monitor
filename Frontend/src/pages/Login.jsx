import { useState } from 'react';
import axios from 'axios';
import { ArrowRight, Terminal } from 'lucide-react';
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

  const steps = {
    password: ['Sign in', 'Enter your account credentials to continue.'],
    activate: ['Activate your account', 'Enter the one-time code issued by your operator.'],
    confirm: ['Set up your authenticator', 'Scan the code, then confirm a fresh six-digit code.'],
    totp: ['Verify it’s you', 'Enter a fresh code from your authenticator app.'],
  };
  const [title, description] = steps[stage];

  return (
    <main className="login-page">
      <div className="login-container">
        <aside className="login-intro">
          <div className="login-brand"><Terminal size={25} /> RASPY MONITOR</div>
          <div><span className="login-eyebrow">PRIVATE SYSTEM CONSOLE</span>
            <p className="login-intro-headline">Keep a clear view of your Pi.</p>
            <p>Live system health, history, and controls in one protected workspace.</p></div>
        </aside>
        <section className="login-card" aria-labelledby="login-title">
          <div className="login-mobile-brand"><Terminal size={22} /> RASPY MONITOR</div>
          <div className="login-header">
            <h1 id="login-title">{title}</h1>
            <p>{description}</p>
          </div>
          {stage === 'confirm' && enrollment && (
            <div className="enrollment-panel">
              <div className="enrollment-qr"><img src={enrollment.qr} alt="Authenticator setup QR code" width="180" height="180" /></div>
              <p>Can’t scan? Enter this setup key in your authenticator:</p>
              <code className="enrollment-key">{enrollment.seed}</code>
              <p className="field-hint">Keep this key private. Use the next code if one was already accepted.</p>
            </div>
          )}
          <form key={stage} className="login-form" onSubmit={submit}>
            {error && <p role="alert" className="error-message">{error}</p>}
            {stage === 'password' && <>
              <label>Username<input name="username" autoComplete="username" maxLength={128} autoFocus required /></label>
              <label>Password<input name="password" type="password" autoComplete="current-password" required /></label>
            </>}
            {stage === 'activate' && <label>Activation code<input name="activation_code" autoComplete="off" autoFocus required />
              <span className="field-hint">This code expires 10 minutes after it is issued.</span></label>}
            {(stage === 'confirm' || stage === 'totp') && <label>Authenticator code<input name="totp" inputMode="numeric"
              autoComplete="one-time-code" pattern="[0-9]{6}" maxLength={6} autoFocus required />
              <span className="field-hint">Six digits from your authenticator app.</span></label>}
            {stage === 'confirm' && challenge.passwordUpdate && <label>New password<input name="new_password" type="password"
              autoComplete="new-password" minLength={15} maxLength={128} required />
              <span className="field-hint">Use 15–128 characters. Passphrases and spaces are welcome.</span></label>}
            <button type="submit" className="btn btn-primary login-submit" disabled={busy}>
              {busy ? 'Verifying…' : stage === 'password' ? 'Continue securely' : 'Verify and continue'}
              {!busy && <ArrowRight size={18} aria-hidden="true" />}
            </button>
          </form>
          {stage !== 'password' && <button className="login-back" type="button" disabled={busy} onClick={() => {
            setStage('password'); setEnrollment(null); setChallenge(null); setError('');
          }}>Start over</button>}
          <p className="login-footnote">Access is limited to authorized Raspy Monitor accounts.</p>
        </section>
      </div>
    </main>
  );
}
