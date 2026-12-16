import { createContext, useContext, useRef, useState } from 'react';
import { Eye, EyeOff } from 'lucide-react';
import { protectedPost } from '../api';
import { Spinner } from './LoadingStatus';

const Context = createContext(null);

export function useStepUp() {
  return useContext(Context);
}

export default function StepUpProvider({ children }) {
  const [action, setAction] = useState(null);
  const [error, setError] = useState('');
  const [busy, setBusy] = useState(false);
  const [showNewPasswords, setShowNewPasswords] = useState(false);
  const [passwordMismatch, setPasswordMismatch] = useState(false);
  const dialog = useRef(null);
  const passwordConfirmation = useRef(null);
  const pending = useRef(false);
  const trigger = useRef(null);

  function confirm(options) {
    if (dialog.current.open) return;
    trigger.current = document.activeElement;
    setError('');
    setShowNewPasswords(false);
    setPasswordMismatch(false);
    setAction(options);
    dialog.current.showModal();
  }

  async function submit(event) {
    event.preventDefault();
    if (pending.current) return;
    const form = event.currentTarget;
    const { confirm_password: confirmation, ...fields } = Object.fromEntries(new FormData(form));
    setError('');
    if (action.newPassword && fields.new_password !== confirmation) {
      setPasswordMismatch(true);
      passwordConfirmation.current.focus();
      return;
    }
    pending.current = true;
    setBusy(true);
    try {
      const response = await protectedPost(action.url, { ...action.payload, ...fields });
      form.reset();
      dialog.current.close();
      action.onSuccess?.(response.data);
    } catch (err) {
      setError(err.response?.data?.error || 'The request outcome is unknown. Check the dashboard before trying again.');
    } finally {
      pending.current = false;
      setBusy(false);
    }
  }

  const newPasswordType = showNewPasswords ? 'text' : 'password';
  const VisibilityIcon = showNewPasswords ? EyeOff : Eye;

  return (
    <Context.Provider value={confirm}>
      {children}
      <dialog className="dialog step-up-dialog" ref={dialog} aria-labelledby="step-up-title" aria-describedby="step-up-description" onCancel={(event) => {
        if (pending.current) event.preventDefault();
      }} onClose={() => { setAction(null); trigger.current?.focus(); }}>
        {action && (
          <form className="login-form" onSubmit={submit}>
            <span className="step-up-kicker data-label">IDENTITY CHECK</span>
            <h2 id="step-up-title">{action.title}</h2>
            <p id="step-up-description">{action.description || 'Confirm this action with your current password.'}</p>
            {error && <p className="notice notice--error motion-enter" role="alert">{error}</p>}
            <label>Current password <input className="field" name="password" type="password" autoComplete="current-password" autoFocus required /></label>
            {action.requireTotp && <label>Fresh authenticator code <input className="field" name="totp" autoComplete="one-time-code"
              inputMode="numeric" pattern="[0-9]{6}" maxLength={6} required />
              <span className="field-hint">Use a code you have not submitted before.</span></label>}
            {action.newPassword && (
              <div className="step-up-password-fields" onChange={() => setPasswordMismatch(false)}>
                <label>New password <input id="step-up-new-password" className="field" name="new_password"
                  type={newPasswordType} autoComplete="new-password" autoCapitalize="none" autoCorrect="off"
                  spellCheck={false} aria-describedby="step-up-password-hint" minLength={15} maxLength={128} required /></label>
                <label>Confirm new password <input id="step-up-confirm-password" ref={passwordConfirmation}
                  className="field" name="confirm_password" type={newPasswordType} autoComplete="new-password"
                  autoCapitalize="none" autoCorrect="off" spellCheck={false} maxLength={128} required
                  aria-invalid={passwordMismatch || undefined}
                  aria-describedby={passwordMismatch ? 'step-up-password-mismatch' : undefined} /></label>
                {passwordMismatch && <p id="step-up-password-mismatch" className="field-error" role="alert">Passwords do not match.</p>}
                <p id="step-up-password-hint" className="field-hint">Use 15–128 characters. Spaces and passphrases are supported.</p>
                <button className="btn btn-ghost step-up-password-visibility" type="button"
                  aria-controls="step-up-new-password step-up-confirm-password"
                  onClick={() => setShowNewPasswords(visible => !visible)}>
                  <VisibilityIcon size={16} aria-hidden="true" />
                  {showNewPasswords ? 'Hide password' : 'Show password'}
                </button>
              </div>
            )}
            <div className="dialog-actions">
              <button className="btn" type="button" disabled={busy}
                onClick={() => dialog.current.close()}>Cancel</button>
              <button className="btn btn-primary" disabled={busy}>
                {busy ? <><Spinner />Verifying…</> : 'Confirm action'}
              </button>
            </div>
          </form>
        )}
      </dialog>
    </Context.Provider>
  );
}
