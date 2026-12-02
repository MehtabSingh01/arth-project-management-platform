import { Link } from "react-router-dom";
import { formatDate } from "../utils/format";

export default function ProjectCard({ project: p }) {
  return (
    <Link to={`/projects/${p.id}`} className="card project-card">
      <h3>{p.name}</h3>
      <p className="muted clamp">{p.description || "No description"}</p>
      <dl className="meta">
        <div><dt>Owner</dt><dd>{p.owner.name}</dd></div>
        <div><dt>Members</dt><dd>{p.member_count}</dd></div>
        <div><dt>Tasks</dt><dd>{p.completed_task_count}/{p.task_count}</dd></div>
        <div><dt>Created</dt><dd>{formatDate(p.created_at)}</dd></div>
      </dl>
    </Link>
  );
}
