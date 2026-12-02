import { useEffect, useState } from "react";
import { taskApi } from "../services/api";
import { useAsync, useDebounced } from "../hooks/useAsync";
import { PRIORITIES, STATUSES } from "../utils/format";
import TaskList from "./TaskList";
import { EmptyState, ErrorState, Pagination, Spinner } from "./ui";

/**
 * Search + status/priority filters + pagination over GET /api/tasks.
 * Scope it with projectId / assignedToMe. `refreshKey` forces a reload after mutations.
 */
export default function TaskBrowser({ projectId, assignedToMe = false, showProject = false, refreshKey = 0, emptyAction }) {
  const [search, setSearch] = useState("");
  const [status, setStatus] = useState("");
  const [priority, setPriority] = useState("");
  const [page, setPage] = useState(1);
  const q = useDebounced(search);

  useEffect(() => setPage(1), [q, status, priority]);

  const { data, loading, error, reload } = useAsync(
    () =>
      taskApi.search({
        search: q || undefined,
        status: status || undefined,
        priority: priority || undefined,
        project_id: projectId,
        assigned_to_me: assignedToMe || undefined,
        page,
        limit: 8,
      }),
    [q, status, priority, page, projectId, assignedToMe, refreshKey]
  );

  const filtered = q || status || priority;

  return (
    <div>
      <div className="filters">
        <input type="search" placeholder="Search tasks…" value={search} onChange={(e) => setSearch(e.target.value)} aria-label="Search tasks" />
        <select value={status} onChange={(e) => setStatus(e.target.value)} aria-label="Filter by status">
          <option value="">All statuses</option>
          {STATUSES.map((s) => <option key={s}>{s}</option>)}
        </select>
        <select value={priority} onChange={(e) => setPriority(e.target.value)} aria-label="Filter by priority">
          <option value="">All priorities</option>
          {PRIORITIES.map((p) => <option key={p}>{p}</option>)}
        </select>
      </div>

      {loading && !data ? (
        <Spinner label="Loading tasks…" />
      ) : error ? (
        <ErrorState error={error} onRetry={reload} />
      ) : data.items.length === 0 ? (
        filtered ? (
          <EmptyState title="No tasks match your search" text="Try different keywords or clear the filters." />
        ) : (
          <EmptyState title="No tasks yet" text="Tasks you can access will appear here." action={emptyAction} />
        )
      ) : (
        <div className={loading ? "dim" : ""}>
          <TaskList tasks={data.items} showProject={showProject} />
          <Pagination page={data.page} totalPages={data.total_pages} onChange={setPage} />
          <p className="muted small">{data.total} task{data.total === 1 ? "" : "s"}</p>
        </div>
      )}
    </div>
  );
}
