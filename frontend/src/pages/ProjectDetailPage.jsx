import { useEffect, useRef, useState } from "react";
import { Link, useNavigate, useParams } from "react-router-dom";
import ActivityTimeline from "../components/ActivityTimeline";
import { ProjectForm, TaskForm } from "../components/Forms";
import KanbanBoard from "../components/KanbanBoard";
import TaskBrowser from "../components/TaskBrowser";
import { Alert, ErrorState, Modal, Spinner } from "../components/ui";
import { useAuth } from "../context/AuthContext";
import { useRealtime } from "../context/RealtimeContext";
import { useToast } from "../context/ToastContext";
import { useAsync } from "../hooks/useAsync";
import { parseError, projectApi } from "../services/api";
import { formatDate } from "../utils/format";

function Members({ project, members, reload }) {
  const toast = useToast();
  const { user } = useAuth();
  const [email, setEmail] = useState("");
  const [err, setErr] = useState("");
  const [busy, setBusy] = useState(false);
  const canManage = project.permissions.can_manage_members;

  const add = async (e) => {
    e.preventDefault();
    if (!/^[^\s@]+@[^\s@]+\.[^\s@]{2,}$/.test(email.trim())) return setErr("Enter a valid email address");
    setBusy(true);
    setErr("");
    try {
      await projectApi.addMember(project.id, { email: email.trim() });
      toast("Member added");
      setEmail("");
      reload();
    } catch (e2) {
      const p = parseError(e2);
      setErr(p.status === 404 ? "No registered user with that email." : p.message);
    } finally {
      setBusy(false);
    }
  };

  const remove = async (m) => {
    if (!window.confirm(`Remove ${m.user.name}? Their tasks in this project will become unassigned.`)) return;
    try {
      await projectApi.removeMember(project.id, m.user.id);
      toast("Member removed");
      reload();
    } catch (e2) {
      toast(parseError(e2).message, "error");
    }
  };

  return (
    <section className="panel">
      <h2>Members ({members.length})</h2>
      <ul className="member-list">
        {members.map((m) => (
          <li key={m.user.id}>
            <span className="avatar">{m.user.name[0].toUpperCase()}</span>
            <div className="member-info">
              <strong>{m.user.name}{m.user.id === user.id && " (you)"}</strong>
              <span className="muted small">{m.user.email}</span>
            </div>
            {m.is_owner ? (
              <span className="badge badge-owner">Owner</span>
            ) : (
              canManage && <button className="btn btn-sm btn-danger-outline" onClick={() => remove(m)}>Remove</button>
            )}
          </li>
        ))}
      </ul>
      {canManage ? (
        <form className="inline-form" onSubmit={add} noValidate>
          <input type="email" placeholder="Add member by email" value={email} onChange={(e) => setEmail(e.target.value)} aria-label="Member email" />
          <button className="btn btn-primary" disabled={busy}>{busy ? "Adding…" : "Add"}</button>
        </form>
      ) : (
        <p className="muted small">Only the project owner can add or remove members.</p>
      )}
      <Alert>{err}</Alert>
    </section>
  );
}

export default function ProjectDetailPage() {
  const { id } = useParams();
  const navigate = useNavigate();
  const toast = useToast();
  const project = useAsync(() => projectApi.get(id), [id]);
  const members = useAsync(() => projectApi.members(id), [id]);
  const { user } = useAuth();
  const [modal, setModal] = useState(null); // "edit" | "task"
  const [tasksKey, setTasksKey] = useState(0);
  const [view, setViewState] = useState(() => localStorage.getItem("arth_task_view") || "list");
  const setView = (v) => {
    setViewState(v);
    localStorage.setItem("arth_task_view", v);
  };

  // Live updates: coalesce bursts of events into a single refresh.
  const timer = useRef();
  useRealtime((e) => {
    if (e.type !== "resync" && String(e.project_id) !== String(id)) return;
    if (e.action === "project.deleted") {
      toast("This project was deleted", "error");
      return navigate("/projects");
    }
    if (e.action === "member.removed" && e.entity_id === user.id) {
      toast("You were removed from this project", "error");
      return navigate("/projects");
    }
    clearTimeout(timer.current);
    timer.current = setTimeout(() => {
      setTasksKey((k) => k + 1); // task list / board / activity
      project.reload();
      members.reload();
    }, 250);
  });
  useEffect(() => () => clearTimeout(timer.current), []);

  if (project.loading && !project.data) return <Spinner label="Loading project…" />;
  if (project.error) return <ErrorState error={project.error} onRetry={project.reload} />;
  const p = project.data;
  const perms = p.permissions;

  const update = async (body) => {
    await projectApi.update(p.id, body);
    toast("Project updated");
    setModal(null);
    project.reload();
  };
  const createTask = async (body) => {
    await projectApi.createTask(p.id, body);
    toast("Task created");
    setModal(null);
    setTasksKey((k) => k + 1);
    project.reload();
  };
  const remove = async () => {
    if (!window.confirm(`Delete "${p.name}" and all of its tasks? This cannot be undone.`)) return;
    try {
      await projectApi.remove(p.id);
      toast("Project deleted");
      navigate("/projects");
    } catch (e) {
      toast(parseError(e).message, "error");
    }
  };

  return (
    <div>
      <p className="breadcrumb"><Link to="/projects">← Projects</Link></p>
      <div className="section-head">
        <div>
          <h1>{p.name}</h1>
          <p className="muted">{p.description || "No description"}</p>
          <p className="small muted">Owner: {p.owner.name} · Created {formatDate(p.created_at)} · {p.completed_task_count}/{p.task_count} tasks done</p>
        </div>
        <div className="actions">
          {perms.can_create_task && <button className="btn btn-primary" onClick={() => setModal("task")}>+ New task</button>}
          {perms.can_update && <button className="btn" onClick={() => setModal("edit")}>Edit</button>}
          {perms.can_delete && <button className="btn btn-danger-outline" onClick={remove}>Delete</button>}
        </div>
      </div>

      <div className="two-col">
        <section className="panel">
          <div className="section-head tight">
            <h2>Tasks</h2>
            <div className="seg" role="group" aria-label="Task view">
              <button className={view === "list" ? "on" : ""} onClick={() => setView("list")}>List</button>
              <button className={view === "board" ? "on" : ""} onClick={() => setView("board")}>Board</button>
            </div>
          </div>
          {view === "board" ? (
            <KanbanBoard projectId={p.id} refreshKey={tasksKey} />
          ) : (
            <TaskBrowser
              projectId={p.id}
              refreshKey={tasksKey}
              emptyAction={perms.can_create_task && <button className="btn btn-primary" onClick={() => setModal("task")}>Create the first task</button>}
            />
          )}
        </section>
        <div className="side-stack">
          {members.loading && !members.data ? <Spinner label="Loading members…" /> : members.error ? (
            <ErrorState error={members.error} onRetry={members.reload} />
          ) : (
            <Members project={p} members={members.data} reload={() => { members.reload(); project.reload(); setTasksKey((k) => k + 1); }} />
          )}
          <ActivityTimeline projectId={p.id} refreshKey={tasksKey} />
        </div>
      </div>

      {modal === "edit" && (
        <Modal title="Edit project" onClose={() => setModal(null)}>
          <ProjectForm initial={{ name: p.name, description: p.description }} onSubmit={update} onCancel={() => setModal(null)} />
        </Modal>
      )}
      {modal === "task" && members.data && (
        <Modal title="New task" onClose={() => setModal(null)}>
          <TaskForm members={members.data} onSubmit={createTask} onCancel={() => setModal(null)} />
        </Modal>
      )}
    </div>
  );
}
