import { useEffect, useRef, useState } from 'react';
import axios from 'axios';
import { Lock, Terminal, User } from 'lucide-react';
import { Spinner } from '../components/LoadingStatus';
import '../styles/Login.css';

export default function Login({ onLogin }) {
  const [stage, setStage] = useState('restore');
  const [restoreAttempt, setRestoreAttempt] = useState(0);
  const [challenge, setChallenge] = useState(null);
  const [challengeExpired, setChallengeExpired] = useState(false);
  const [enrollment, setEnrollment] = useState(null);
  const [error, setError] = useState('');
  const [busy, setBusy] = useState(false);

  const [digits, setDigits] = useState(Array(6).fill(''));
  const codeInputs = useRef([]);
  const submitting = useRef(false);
  const formRef = useRef(null);
  const isCodeStage = stage === 'confirm' || stage === 'totp';

  useEffect(() => {
    const controller = new AbortController();
    axios.get('/auth/login/pending', { signal: controller.signal })
      .then(({ data }) => {
        if (controller.signal.aborted) return;
        if (data.next) {
          setChallenge({ csrf: data.csrf, passwordUpdate: data.password_update_required });
          setStage(data.next === 'enroll' ? 'activate' : 'totp');
        } else {
          setStage('password');
        }
      })
      .catch(() => {
        if (!controller.signal.aborted) setError('Couldn’t check your sign-in progress. Try again.');
      });
    return () => controller.abort();
  }, [restoreAttempt]);

  function updateCode(index, value) {
    const clean = value.replace(/[^0-9]/g, '').slice(0, 6);
    const next = [...digits];
    const start = clean.length > 1 ? 0 : index;
    if (clean.length > 1) next.fill('');
    for (let offset = 0; offset < Math.max(1, clean.length); offset++) {
      if (start + offset < 6) next[start + offset] = clean.slice(offset, offset + 1);
    }
    setDigits(next);
    setError('');
    const focusIndex = clean.length > 1 ? Math.min(clean.length, 5)
      : clean.length === 1 ? Math.min(index + 1, 5) : index;
    codeInputs.current[focusIndex]?.focus();
  }

  function autoSubmit(event) {
    const form = event.currentTarget;
    const code = codeInputs.current.map(input => input?.value || '').join('');
    if (isCodeStage && /^[0-9]{6}$/.test(code) && form.checkValidity()) {
      form.requestSubmit();
    }
  }

  useEffect(() => {
    if (isCodeStage && digits.every(part => part.length === 1)) {
      autoSubmit({ currentTarget: formRef.current });
    }
  }, [digits]);

  async function submit(event) {
    event.preventDefault();
    if (submitting.current || challengeExpired) return;
    const form = event.currentTarget;
    const data = Object.fromEntries(new FormData(form));
    if (isCodeStage) {
      data.totp = codeInputs.current.map(input => input.value).join('');
      if (!/^[0-9]{6}$/.test(data.totp)) return;
    }
    submitting.current = true;
    setError('');
    setBusy(true);
    try {
      if (stage === 'password') {
        const { data: { csrf } } = await axios.get('/auth/login');
        const response = await axios.post('/auth/login', data, { headers: { 'X-CSRF-Token': csrf } });
        setChallenge({ csrf, passwordUpdate: response.data.password_update_required });
        form.reset();
        setDigits(Array(6).fill(''));
        setStage(response.data.next === 'enroll' ? 'activate' : 'totp');
      } else {
        const paths = { activate: '/auth/enroll', confirm: '/auth/enroll/confirm', totp: '/auth/mfa' };
        const response = await axios.post(paths[stage], data, { headers: { 'X-CSRF-Token': challenge.csrf } });
        form.reset();
        setDigits(Array(6).fill(''));
        if (stage === 'activate') {
          setEnrollment(response.data);
          setStage('confirm');
        } else {
          setEnrollment(null);
          onLogin(response.data.user);
        }
      }
    } catch (err) {
      if (isCodeStage) {
        setDigits(Array(6).fill(''));
        codeInputs.current[0]?.focus();
      }
      if (stage === 'totp' && err.response?.data?.code === 'challenge_failed') {
        try {
          const { data: pending } = await axios.get('/auth/login/pending');
          if (pending.next === 'totp') {
            setChallenge({ csrf: pending.csrf });
            setError('Verification was interrupted. Enter a fresh code.');
          } else {
            setChallengeExpired(true);
            setError('Your sign-in attempt has ended. Use Back to sign in to start again.');
          }
        } catch {
          setError('Couldn’t check your sign-in progress. Try a fresh code.');
        }
      } else {
        setError(err.response?.data?.error || (isCodeStage
          ? 'Couldn’t verify the code. Try a fresh code.' : 'Sign-in request failed. Try again.'));
      }
    } finally {
      submitting.current = false;
      setBusy(false);
    }
  }

  async function backToSignIn() {
    if (submitting.current) return;
    submitting.current = true;
    setBusy(true);
    try {
      if (!challengeExpired) {
        await axios.post('/auth/login/cancel', {}, { headers: { 'X-CSRF-Token': challenge.csrf } });
      }
      setDigits(Array(6).fill(''));
      setEnrollment(null);
      setChallenge(null);
      setChallengeExpired(false);
      setError('');
      setStage('password');
    } catch {
      setError('Couldn’t end this sign-in attempt. Try again.');
    } finally {
      submitting.current = false;
      setBusy(false);
    }
  }

  const steps = {
    restore: ['Raspy Monitor', 'System access control'],
    password: ['Raspy Monitor', 'System access control'],
    activate: ['Activate your account', 'Enter the one-time code issued by your operator.'],
    confirm: ['Set up your authenticator', 'Scan the code, then confirm a fresh six-digit code.'],
    totp: ['Verify it’s you', 'Enter a fresh code from your authenticator app.'],
  };
  const [title, description] = steps[stage];
  const isCredentialView = stage === 'password' || stage === 'restore';

  return (
    <main className="login-page">
      <div className="login-container">
        <section className="login-card card" aria-labelledby="login-title">
          <div className="login-emblem" aria-hidden="true"><Terminal size={32} /></div>
          <div className="login-stage motion-enter-stage" key={stage}>
            <div className="login-header">
              <h1 id="login-title" className={isCredentialView ? 'login-title gradient-text' : undefined}>{title}</h1>
              <p className={isCredentialView ? 'login-subtitle' : undefined}>{description}</p>
            </div>
            {stage === 'confirm' && enrollment && (
              <div className="enrollment-panel">
                <div className="enrollment-qr"><img src={enrollment.qr} alt="Authenticator setup QR code" width="180" height="180" /></div>
                <p>Can’t scan? Enter this setup key in your authenticator:</p>
                <code className="field enrollment-key data-value">{enrollment.seed}</code>
                <p className="field-hint">Keep this key private. Use the next code if one was already accepted.</p>
              </div>
            )}
            <form ref={formRef} className="login-form" onSubmit={submit} aria-busy={busy}>
              {error && <p id="login-error" role="alert" className="notice notice--error motion-enter">{error}</p>}
              {stage === 'restore' && (error ? <button className="btn btn-primary display-label login-submit" type="button" onClick={() => {
                setError('');
                setRestoreAttempt(attempt => attempt + 1);
              }}>Try again</button> : <p className="otp-status" role="status"><Spinner />Checking sign-in progress…</p>)}
              {stage === 'password' && <>
                <label><span className="login-field-label display-label"><User size={14} aria-hidden="true" /> Username</span>
                  <input className="field login-credential" name="username" placeholder="Enter username"
                    autoComplete="username" maxLength={128} autoFocus required /></label>
                <label><span className="login-field-label display-label"><Lock size={14} aria-hidden="true" /> Password</span>
                  <input className="field login-credential" name="password" type="password" placeholder="Enter password"
                    autoComplete="current-password" required /></label>
              </>}
              {stage === 'activate' && <label>Activation code<input className="field" name="activation_code" autoComplete="off" autoFocus required />
                <span className="field-hint">This code expires 10 minutes after it is issued.</span></label>}
              {stage === 'confirm' && challenge.passwordUpdate && <label>New password<input className="field" name="new_password" type="password"
                autoComplete="new-password" minLength={15} maxLength={128} required onBlur={event => {
                  if (!event.relatedTarget?.closest('.login-back')) autoSubmit({ currentTarget: event.target.form });
                }} />
                <span className="field-hint">Use 15–128 characters. Passphrases and spaces are welcome.</span></label>}
              {isCodeStage && <fieldset className="otp-field">
                <legend>Authenticator code</legend>
                <div className="otp-boxes">
                  {digits.map((value, index) => <input className="field" key={index}
                    ref={element => { codeInputs.current[index] = element; }}
                    aria-label={`Authenticator code, digit ${index + 1}`}
                    aria-describedby={challengeExpired ? 'login-error' : error ? 'otp-hint login-error' : 'otp-hint'}
                    aria-invalid={Boolean(error)}
                    inputMode="numeric" autoComplete={index === 0 ? 'one-time-code' : 'off'}
                    pattern="[0-9]" value={value} readOnly={busy || challengeExpired}
                    autoFocus={index === 0} required onFocus={event => event.target.select()}
                    onChange={event => updateCode(index, event.target.value)}
                    onPaste={event => {
                      event.preventDefault();
                      if (busy || challengeExpired) return;
                      updateCode(index, event.clipboardData.getData('text'));
                    }}
                    onKeyDown={event => {
                      if (busy || challengeExpired) return;
                      if (event.key === 'Backspace' && !value && index > 0) {
                        event.preventDefault();
                        updateCode(index - 1, digits[index - 1].slice(0, -1));
                        codeInputs.current[index - 1]?.focus();
                      }
                    }} />)}
                </div>
                {!challengeExpired && <span id="otp-hint" className="field-hint">Enter all six digits to verify automatically.</span>}
              </fieldset>}
              {(stage === 'password' || stage === 'activate') && <button type="submit" className="btn btn-primary display-label login-submit" disabled={busy}>
                {busy ? <><Spinner />Verifying…</> : stage === 'password' ? 'Access system' : 'Verify and continue'}
              </button>}
            </form>
            {isCodeStage && <p className={`otp-status${busy ? ' motion-enter' : ''}`} role="status">
              {busy && <><Spinner />Verifying…</>}
            </p>}
            {challenge && <button className="btn btn-ghost login-back" type="button" disabled={busy} onClick={backToSignIn}>Back to sign in</button>}
          </div>
          <p className="login-footnote">Access is limited to authorized Raspy Monitor accounts.</p>
        </section>
        <aside className="login-intro motion-enter-page" aria-label="Raspy Monitor features">
          <div className="login-feature">
            <h2>Secure access</h2>
            <p>Sign in with your password and an authenticator code.</p>
          </div>
          <div className="login-feature">
            <h2>Real-time monitoring</h2>
            <p>View live system metrics and performance history.</p>
          </div>
          <div className="login-feature">
            <h2>Remote control</h2>
            <p>Manage cooling and CPU settings when hardware controls are enabled.</p>
          </div>
        </aside>
      </div>
    </main>
  );
}
