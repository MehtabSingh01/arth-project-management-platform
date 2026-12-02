import TaskBrowser from "../components/TaskBrowser";
import { useRealtimeTick } from "../context/RealtimeContext";

export default function MyTasksPage() {
  const tick = useRealtimeTick((e) => e.entity_type === "task" || e.action?.startsWith("member."));
  return (
    <div>
      <h1>My tasks</h1>
      <p className="muted">Tasks assigned to you across all projects.</p>
      <TaskBrowser assignedToMe showProject refreshKey={tick} />
    </div>
  );
}
