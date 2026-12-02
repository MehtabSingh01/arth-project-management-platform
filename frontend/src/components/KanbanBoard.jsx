import { useEffect, useRef, useState } from "react";
import { Link } from "react-router-dom";
import { useToast } from "../context/ToastContext";
import { useAsync } from "../hooks/useAsync";
import { parseError, taskApi } from "../services/api";
import { groupByStatus, moveTask } from "../utils/board";
import { formatDate, isOverdue, STATUSES } from "../utils/format";
import { EmptyState, ErrorState, PriorityBadge, Spinner } from "./ui";

const MAX = 100; // API page-size limit

/**
 * Drag cards between columns to change status (HTML5 drag-and-drop).
 *  - The move is applied optimistically, then confirmed by the API. If the backend refuses
 *    (PBAC denies the update, or completion rules fail) the card snaps back and the reason is shown.
 *  - Cards you cannot update are not draggable.
 *  - Each card also has a status <select>: keyboard + touch friendly (HTML5 DnD does not work on touch).
 */
export default function KanbanBoard({ projectId, refreshKey = 0 }) {
  const toast = useToast();
  const { data, loading, error, reload } = useAsync(
    () => taskApi.search({ project_id: projectId, limit: MAX }),
    [projectId, refreshKey]
  );
  const [tasks, setTasks] = useState([]);
  const [dragOver, setDragOver] = useState(null);
  const [saving, setSaving] = useState(null);
  const dragging = useRef(false);

  useEffect(() => {
    if (data && !dragging.current) setTasks(data.items);
  }, [data]);

  const changeStatus = async (id, status) => {
    const before = tasks;
    if (moveTask(tasks, id, status) === tasks) return;
    setTasks(moveTask(tasks, id, status)); // optimistic
    setSaving(id);
    try {
      const saved = await taskApi.patch(id, { status });
      setTasks((cur) => cur.map((t) => (t.id === id ? saved : t)));
      toast(`Moved to ${status}`);
    } catch (err) {
      setTasks(before); // roll back
      const p = parseError(err);
      toast(p.status === 403 ? "You can only move tasks you created or are assigned to." : p.message, "error");
    } finally {
      setSaving(null);
    }
  };

  if (loading && !data) return <Spinner label="Loading board…" />;
  if (error) return <ErrorState error={error} onRetry={reload} />;
  if (tasks.length === 0) return <EmptyState title="No tasks yet" text="Create a task to see it on the board." />;

  const cols = groupByStatus(tasks);

  return (
    <div>
      <div className="board" role="list">
        {STATUSES.map((status) => (
          <section
            key={status}
            role="listitem"
            aria-label={`${status} column`}
            className={`column ${dragOver === status ? "drop-target" : ""}`}
            onDragOver={(e) => {
              e.preventDefault();
              setDragOver(status);
            }}
            onDragLeave={(e) => !e.currentTarget.contains(e.relatedTarget) && setDragOver(null)}
            onDrop={(e) => {
              e.preventDefault();
              setDragOver(null);
              dragging.current = false;
              const id = Number(e.dataTransfer.getData("text/plain"));
              if (id) changeStatus(id, status);
            }}
          >
            <h3>
              {status} <span className="count">{cols[status].length}</span>
            </h3>
            {cols[status].map((t) => {
              const canMove = t.permissions?.can_update;
              return (
                <article
                  key={t.id}
                  className={`kcard ${canMove ? "draggable" : ""} ${saving === t.id ? "dim" : ""}`}
                  draggable={!!canMove}
                  onDragStart={(e) => {
                    dragging.current = true;
                    e.dataTransfer.setData("text/plain", String(t.id));
                    e.dataTransfer.effectAllowed = "move";
                  }}
                  onDragEnd={() => {
                    dragging.current = false;
                    setDragOver(null);
                  }}
                >
                  <Link to={`/tasks/${t.id}`} className="task-title">{t.title}</Link>
                  <div className="task-meta">
                    <PriorityBadge priority={t.priority} />
                    <span>{t.assignee ? t.assignee.name : <em>Unassigned</em>}</span>
                  </div>
                  <div className={`small ${isOverdue(t) ? "overdue" : "muted"}`}>Due: {formatDate(t.due_date)}</div>
                  {canMove && (
                    <select
                      aria-label={`Status of ${t.title}`}
                      value={t.status}
                      onChange={(e) => changeStatus(t.id, e.target.value)}
                    >
                      {STATUSES.map((s) => <option key={s}>{s}</option>)}
                    </select>
                  )}
                </article>
              );
            })}
            {cols[status].length === 0 && <p className="muted small col-empty">Drop tasks here</p>}
          </section>
        ))}
      </div>
      {data?.total > MAX && <p className="muted small">Showing the first {MAX} of {data.total} tasks.</p>}
    </div>
  );
}
