import { createContext, useContext, useRef, useState } from 'react';
import { protectedPost } from '../api';

const Context = createContext(null);

export function useStepUp() {
  return useContext(Context);
}

export default function StepUpProvider({ children }) {
  const [action, setAction] = useState(null);
  const [error, setError] = useState('');
  const [busy, setBusy] = useState(false);
  const dialog = useRef(null);
  const pending = useRef(false);

  function confirm(options) {
    if (dialog.current.open) return;
    setError('');
    setAction(options);
    dialog.current.showModal();
  }

  async function submit(event) {
    event.preventDefault();
    if (pending.current) return;
    const form = event.currentTarget;
    const fields = Object.fromEntries(new FormData(form));
    form.reset();
    pending.current = true;
    setBusy(true);
    setError('');
    try {
      const response = await protectedPost(action.url, { ...action.payload, ...fields });
      dialog.current.close();
      action.onSuccess?.(response.data);
    } catch (err) {
      setError(err.response?.data?.error || 'The request outcome is unknown. Check the dashboard before trying again.');
    } finally {
      pending.current = false;
      setBusy(false);
    }
  }

  return (
    <Context.Provider value={confirm}>
      {children}
      <dialog ref={dialog} aria-labelledby="step-up-title" onCancel={(event) => {
        if (pending.current) event.preventDefault();
      }} onClose={() => setAction(null)}>
        {action && (
          <form className="login-form" onSubmit={submit}>
            <h2 id="step-up-title">{action.title}</h2>
            {action.description && <p>{action.description}</p>}
            {error && <p role="alert">{error}</p>}
            <label>Current password <input name="password" type="password" autoComplete="current-password" required /></label>
            <label>Fresh authenticator code <input name="totp" autoComplete="one-time-code"
              inputMode="numeric" pattern="[0-9]{6}" required /></label>
            {action.newPassword && <label>New password <input name="new_password" type="password"
              autoComplete="new-password" required /></label>}
            <button className="btn btn-primary" disabled={busy}>Confirm</button>
            <button className="btn btn-secondary" type="button" disabled={busy}
              onClick={() => dialog.current.close()}>Cancel</button>
          </form>
        )}
      </dialog>
    </Context.Provider>
  );
}
