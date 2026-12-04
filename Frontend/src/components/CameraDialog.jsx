import { useEffect, useRef, useState } from 'react';
import { refreshSession } from '../api';

async function readPreview(response, showFrame) {
  const reader = response.body.pipeThrough(new TextDecoderStream()).getReader();
  let pending = '';
  let complete = false;
  try {
    for (;;) {
      const { value, done } = await reader.read();
      if (done) break;
      pending += value;
      const lines = pending.split('\n');
      pending = lines.pop();
      for (const line of lines) {
        if (line === '.') complete = true;
        else if (line) showFrame(`data:image/jpeg;base64,${line}`);
      }
    }
  } finally {
    reader.releaseLock();
  }
  if (!complete) throw new Error('The camera feed stopped. Try again.');
}

export default function CameraDialog({ token, onClose }) {
  const dialog = useRef(null);
  const [frame, setFrame] = useState('');
  const [error, setError] = useState('');
  const [attempt, setAttempt] = useState(0);

  useEffect(() => {
    if (!dialog.current.open) dialog.current.showModal();
  }, []);

  useEffect(() => {
    const controller = new AbortController();
    const { signal } = controller;
    async function connect() {
      while (!signal.aborted) {
        if (!await refreshSession()) throw new Error('Sign in again to view the camera.');
        const response = await fetch('/camera/preview', { signal, headers: { 'X-Camera-Token': token } });
        if (!response.ok) {
          const result = await response.json().catch(() => null);
          throw new Error(result?.error || 'The camera is unavailable.');
        }
        await readPreview(response, setFrame);
      }
    }
    connect().catch((problem) => {
      if (signal.aborted) return;
      setFrame('');
      setError(problem.message);
    });
    return () => controller.abort();
  }, [attempt, token]);

  return (
    <dialog className="camera-dialog" ref={dialog} aria-labelledby="camera-title" onClose={onClose}>
      <header className="camera-dialog-header">
        <h2 id="camera-title">View Server</h2>
        <form method="dialog"><button className="btn btn-secondary" autoFocus>Close</button></form>
      </header>
      <div className="camera-preview">
        {frame ? <img src={frame} alt="Live view from the server camera" /> : (
          <div className="camera-preview-status">
            {error ? <>
              <p role="alert">{error}</p>
              <button className="btn btn-secondary" type="button" onClick={() => {
                setError('');
                setAttempt((previous) => previous + 1);
              }}>Try again</button>
            </> : <p role="status">Connecting to the camera…</p>}
          </div>
        )}
      </div>
    </dialog>
  );
}
