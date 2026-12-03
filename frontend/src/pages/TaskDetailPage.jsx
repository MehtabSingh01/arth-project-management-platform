import { useState } from "react";
import { Link, useNavigate, useParams } from "react-router-dom";
import AttachmentsPanel from "../components/AttachmentsPanel";
import { TaskForm } from "../components/Forms";
import { useAuth } from "../context/AuthContext";
import { Alert, ErrorState, Modal, PriorityBadge, Spinner, StatusBadge } from "../components/ui";
import { useRealtime, useRealtimeTick } from "../context/RealtimeContext";
import { useToast } from "../context/ToastContext";
import { useAsync } from "../hooks/useAsync";
import { parseError, projectApi, taskApi } from "../services/api";
import { formatDate, formatDateTime, isOverdue, STATUSES } from "../utils/format";

export default function TaskDetailPage() {
  const { id } = useParams();
  const navigate = useNavigate();
  const toast = useToast();
  const { data: task, loading, error, reload } = useAsync(() => taskApi.get(id), [id]);
  const [members, setMembers] = useState(null);
  const { user } = useAuth();
  const attachTick = useRealtimeTick((e) => e.entity_type === "task" && String(e.entity_id) === String(id));
  const [editing, setEditing] = useState(false);
  const [statusError, setStatusError] = useState("");
  const [busy, setBusy] = useState(false);

  // Keep this page live: reload when this task changes; leave if access/project disappears.
  useRealtime((e) => {
    if (e.type === "resync" || (e.entity_type === "task" && String(e.entity_id) === String(id))) reload();
    else if (e.action === "project.deleted" && task && e.project_id === task.project_id) navigate("/projects");
    else if (e.action === "member.removed" && e.entity_id === user.id && task && e.project_id === task.project_id) navigate("/projects");
  });

  if (loading && !task) return <Spinner label="Loading task…" />;
  if (error) return <ErrorState error={error} onRetry={reload} />;

  const changeStatus = async (e) => {
    const status = e.target.value;
    setStatusError("");
    setBusy(true);
    try {
      await taskApi.patch(task.id, { status }); // UI updates only after the backend accepts it
      toast(`Status changed to ${status}`);
      reload();
    } catch (err) {
      const p = parseError(err);
      setStatusError(p.status === 403 ? "You can only update tasks you created or are assigned to." : p.message);
    } finally {
      setBusy(false);
    }
  };

  const openEdit = async () => {
    try {
      setMembers(await projectApi.members(task.project_id));
      setEditing(true);
    } catch (err) {
      toast(parseError(err).message, "error");
    }
  };

  const save = async (body) => {
    await taskApi.patch(task.id, body);
    toast("Task updated");
    setEditing(false);
    reload();
  };

  const remove = async () => {
    if (!window.confirm("Delete this task?")) return;
    try {
      await taskApi.remove(task.id);
      toast("Task deleted");
      navigate(`/projects/${task.project_id}`);
    } catch (err) {
      toast(parseError(err).message, "error");
    }
  };

  return (
    <div>
      <p className="breadcrumb"><Link to={`/projects/${task.project_id}`}>← {task.project_name}</Link></p>
      <div className="section-head">
        <h1>{task.title}</h1>
        <div className="actions">
          {task.permissions.can_update && <button className="btn" onClick={openEdit}>Edit</button>}
          {task.permissions.can_delete && <button className="btn btn-danger-outline" onClick={remove}>Delete</button>}
        </div>
      </div>

      <div className="panel">
        <p className="prewrap">{task.description || <em className="muted">No description</em>}</p>
        <dl className="detail-grid">
          <div><dt>Status</dt><dd><StatusBadge status={task.status} /></dd></div>
          <div><dt>Priority</dt><dd><PriorityBadge priority={task.priority} /></dd></div>
          <div><dt>Assignee</dt><dd>{task.assignee ? task.assignee.name : "Unassigned"}</dd></div>
          <div><dt>Created by</dt><dd>{task.creator.name}</dd></div>
          <div><dt>Due date</dt><dd className={isOverdue(task) ? "overdue" : ""}>{formatDate(task.due_date)}</dd></div>
          <div><dt>Created</dt><dd>{formatDateTime(task.created_at)}</dd></div>
          <div><dt>Last updated</dt><dd>{formatDateTime(task.updated_at)}</dd></div>
        </dl>

        {task.permissions.can_update ? (
          <div className="status-control">
            <label htmlFor="status">Change status</label>
            <select id="status" value={task.status} onChange={changeStatus} disabled={busy}>
              {STATUSES.map((s) => <option key={s}>{s}</option>)}
            </select>
            {busy && <span className="muted small">Saving…</span>}
          </div>
        ) : (
          <p className="muted small">Only the task's creator or assignee can update it.</p>
        )}
        <Alert>{statusError}</Alert>
      </div>

      <AttachmentsPanel taskId={task.id} refreshKey={attachTick} />

      {editing && members && (
        <Modal title="Edit task" onClose={() => setEditing(false)}>
          <TaskForm task={task} members={members} onSubmit={save} onCancel={() => setEditing(false)} />
        </Modal>
      )}
    </div>
  );
}
