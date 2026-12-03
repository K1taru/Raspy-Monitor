export function Spinner() {
  return <span className="spinner" aria-hidden="true" />;
}

export default function LoadingStatus({ children, panel = false }) {
  return (
    <p className={`loading-status${panel ? ' loading-status--panel' : ''}`} role="status">
      <Spinner />
      {children}
    </p>
  );
}
