import { useEffect } from "react";

export function Spinner({ label = "Loading…" }) {
  return (
    <div className="center-box" role="status">
      <div className="spinner" />
      <span className="muted">{label}</span>
    </div>
  );
}

export function ErrorState({ error, onRetry }) {
  const forbidden = error?.status === 403;
  const missing = error?.status === 404;
  return (
    <div className="state state-error" role="alert">
      <h3>{forbidden ? "Access denied" : missing ? "Not found" : "Something went wrong"}</h3>
      <p>{error?.message || "Unexpected error"}</p>
      {onRetry && !forbidden && !missing && (
        <button className="btn" onClick={onRetry}>
          Try again
        </button>
      )}
    </div>
  );
}

export function EmptyState({ title, text, action }) {
  return (
    <div className="state">
      <h3>{title}</h3>
      {text && <p className="muted">{text}</p>}
      {action}
    </div>
  );
}

export function Alert({ children, type = "error" }) {
  if (!children) return null;
  return (
    <div className={`alert alert-${type}`} role="alert">
      {children}
    </div>
  );
}

export function Field({ label, error, children, htmlFor }) {
  return (
    <div className="field">
      <label htmlFor={htmlFor}>{label}</label>
      {children}
      {error && <div className="field-error">{error}</div>}
    </div>
  );
}

export function Modal({ title, onClose, children }) {
  useEffect(() => {
    const onKey = (e) => e.key === "Escape" && onClose();
    window.addEventListener("keydown", onKey);
    return () => window.removeEventListener("keydown", onKey);
  }, [onClose]);
  return (
    <div className="modal-backdrop" onMouseDown={onClose}>
      <div className="modal" role="dialog" aria-modal="true" aria-label={title} onMouseDown={(e) => e.stopPropagation()}>
        <div className="modal-head">
          <h2>{title}</h2>
          <button className="icon-btn" onClick={onClose} aria-label="Close">
            ×
          </button>
        </div>
        {children}
      </div>
    </div>
  );
}

export function StatCard({ label, value, hint, tone = "" }) {
  return (
    <div className={`stat ${tone}`}>
      <div className="stat-value">{value}</div>
      <div className="stat-label">{label}</div>
      {hint && <div className="stat-hint">{hint}</div>}
    </div>
  );
}

export const StatusBadge = ({ status }) => (
  <span className={`badge status-${status.replace(/\s/g, "").toLowerCase()}`}>{status}</span>
);
export const PriorityBadge = ({ priority }) => (
  <span className={`badge priority-${priority.toLowerCase()}`}>{priority}</span>
);

export function Pagination({ page, totalPages, onChange }) {
  if (totalPages <= 1) return null;
  return (
    <nav className="pagination" aria-label="Pagination">
      <button className="btn btn-sm" disabled={page <= 1} onClick={() => onChange(page - 1)}>
        ← Prev
      </button>
      <span className="muted">
        Page {page} of {totalPages}
      </span>
      <button className="btn btn-sm" disabled={page >= totalPages} onClick={() => onChange(page + 1)}>
        Next →
      </button>
    </nav>
  );
}
