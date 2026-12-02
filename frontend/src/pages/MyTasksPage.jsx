import TaskBrowser from "../components/TaskBrowser";

export default function MyTasksPage() {
  return (
    <div>
      <h1>My tasks</h1>
      <p className="muted">Tasks assigned to you across all projects.</p>
      <TaskBrowser assignedToMe showProject />
    </div>
  );
}
