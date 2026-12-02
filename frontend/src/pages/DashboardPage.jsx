import { Link } from "react-router-dom";
import ProjectCard from "../components/ProjectCard";
import TaskList from "../components/TaskList";
import { EmptyState, ErrorState, Spinner, StatCard } from "../components/ui";
import { useAuth } from "../context/AuthContext";
import { useRealtimeTick } from "../context/RealtimeContext";
import { useAsync } from "../hooks/useAsync";
import { dashboardApi } from "../services/api";

export default function DashboardPage() {
  const { user } = useAuth();
  const tick = useRealtimeTick(() => true);
  const { data, loading, error, reload } = useAsync(dashboardApi.stats, [tick]);

  return (
    <div>
      <h1>Welcome, {user.name.split(" ")[0]} 👋</h1>
      <p className="muted">Here's what's happening across your projects.</p>

      {loading && !data ? (
        <Spinner label="Loading dashboard…" />
      ) : error ? (
        <ErrorState error={error} onRetry={reload} />
      ) : (
        <>
          <div className="stats">
            <StatCard label="Total projects" value={data.total_projects} />
            <StatCard label="Active projects" value={data.active_projects} hint="With open tasks" />
            <StatCard label="Total tasks" value={data.total_tasks} />
            <StatCard label="Completed tasks" value={data.completed_tasks} tone="good" />
            <StatCard label="Pending tasks" value={data.pending_tasks} tone="warn" hint="Not completed" />
          </div>

          <section>
            <div className="section-head">
              <h2>Recent projects</h2>
              <Link to="/projects">View all</Link>
            </div>
            {data.recent_projects.length === 0 ? (
              <EmptyState
                title="No projects yet"
                text="Create your first project to get started."
                action={<Link className="btn btn-primary" to="/projects">Go to projects</Link>}
              />
            ) : (
              <div className="cards">
                {data.recent_projects.map((p) => <ProjectCard key={p.id} project={p} />)}
              </div>
            )}
          </section>

          <section>
            <div className="section-head">
              <h2>Recent tasks</h2>
              <Link to="/my-tasks">My tasks</Link>
            </div>
            {data.recent_tasks.length === 0 ? (
              <EmptyState title="No tasks yet" text="Tasks from your projects will show up here." />
            ) : (
              <TaskList tasks={data.recent_tasks} showProject />
            )}
          </section>
        </>
      )}
    </div>
  );
}
