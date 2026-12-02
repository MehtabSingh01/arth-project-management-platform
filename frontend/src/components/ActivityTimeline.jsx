import { useState } from "react";
import { useAsync } from "../hooks/useAsync";
import { projectApi } from "../services/api";
import { formatDateTime, timeAgo } from "../utils/format";
import { EmptyState, ErrorState, Pagination, Spinner } from "./ui";

const ICONS = { project: "📁", member: "👤", task: "✅" };
const iconFor = (action) => (action === "task.status_changed" ? "🔄" : ICONS[action.split(".")[0]] || "•");

export default function ActivityTimeline({ projectId, refreshKey = 0 }) {
  const [page, setPage] = useState(1);
  const { data, loading, error, reload } = useAsync(
    () => projectApi.activity(projectId, { page, limit: 10 }),
    [projectId, page, refreshKey]
  );

  return (
    <section className="panel">
      <h2>Activity</h2>
      {loading && !data ? (
        <Spinner label="Loading activity…" />
      ) : error ? (
        <ErrorState error={error} onRetry={reload} />
      ) : data.items.length === 0 ? (
        <EmptyState title="No activity yet" />
      ) : (
        <>
          <ol className={`timeline ${loading ? "dim" : ""}`}>
            {data.items.map((e) => (
              <li key={e.id}>
                <span className="timeline-icon" aria-hidden="true">{iconFor(e.action)}</span>
                <div>
                  <div>{e.message}</div>
                  <time className="muted small" title={formatDateTime(e.created_at)} dateTime={e.created_at}>
                    {timeAgo(e.created_at)}
                  </time>
                </div>
              </li>
            ))}
          </ol>
          <Pagination page={data.page} totalPages={data.total_pages} onChange={setPage} />
        </>
      )}
    </section>
  );
}
