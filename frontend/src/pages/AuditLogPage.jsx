import { useState } from "react";
import { EmptyState, ErrorState, Pagination, Spinner } from "../components/ui";
import { useAsync } from "../hooks/useAsync";
import { authApi } from "../services/api";
import { formatDateTime } from "../utils/format";

const FILTERS = [
  ["", "All actions"],
  ["user.login", "Logins"],
  ["task.created", "Tasks created"],
  ["task.status_changed", "Status changes"],
  ["attachment.added", "Files attached"],
];

export default function AuditLogPage() {
  const [page, setPage] = useState(1);
  const [action, setAction] = useState("");
  const { data, loading, error, reload } = useAsync(
    () => authApi.audit({ page, limit: 15, action: action || undefined }),
    [page, action]
  );

  return (
    <div>
      <h1>My activity log</h1>
      <p className="muted">An audit trail of everything you did in this app (newest first).</p>
      <div className="filters one">
        <select value={action} onChange={(e) => { setAction(e.target.value); setPage(1); }} aria-label="Filter by action">
          {FILTERS.map(([v, l]) => <option key={v} value={v}>{l}</option>)}
        </select>
      </div>
      {loading && !data ? (
        <Spinner label="Loading activity…" />
      ) : error ? (
        <ErrorState error={error} onRetry={reload} />
      ) : data.items.length === 0 ? (
        <EmptyState title="Nothing here yet" text="Actions you take will be recorded here." />
      ) : (
        <div className={`panel ${loading ? "dim" : ""}`}>
          <table className="audit-table">
            <thead><tr><th>When</th><th>Action</th><th>Details</th></tr></thead>
            <tbody>
              {data.items.map((e) => (
                <tr key={e.id}>
                  <td className="nowrap">{formatDateTime(e.created_at)}</td>
                  <td><code>{e.action}</code></td>
                  <td>{e.message}</td>
                </tr>
              ))}
            </tbody>
          </table>
          <Pagination page={data.page} totalPages={data.total_pages} onChange={setPage} />
          <p className="muted small">{data.total} event{data.total === 1 ? "" : "s"}</p>
        </div>
      )}
    </div>
  );
}
