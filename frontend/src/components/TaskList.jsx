import { Link } from "react-router-dom";
import { formatDate, isOverdue } from "../utils/format";
import { PriorityBadge, StatusBadge } from "./ui";

/** Task cards. `showProject` adds the project name (used on cross-project pages). */
export default function TaskList({ tasks, showProject = false }) {
  return (
    <ul className="task-list">
      {tasks.map((t) => (
        <li key={t.id} className="task-card">
          <div className="task-main">
            <Link to={`/tasks/${t.id}`} className="task-title">{t.title}</Link>
            {t.description && <p className="task-desc">{t.description}</p>}
            <div className="task-meta">
              {showProject && <Link to={`/projects/${t.project_id}`}>{t.project_name}</Link>}
              <span>Assignee: {t.assignee ? t.assignee.name : <em>Unassigned</em>}</span>
              <span className={isOverdue(t) ? "overdue" : ""}>Due: {formatDate(t.due_date)}</span>
            </div>
          </div>
          <div className="task-badges">
            <StatusBadge status={t.status} />
            <PriorityBadge priority={t.priority} />
          </div>
        </li>
      ))}
    </ul>
  );
}
