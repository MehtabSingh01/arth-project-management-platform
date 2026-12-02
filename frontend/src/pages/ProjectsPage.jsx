import { useState } from "react";
import { useNavigate } from "react-router-dom";
import { ProjectForm } from "../components/Forms";
import ProjectCard from "../components/ProjectCard";
import { EmptyState, ErrorState, Modal, Spinner } from "../components/ui";
import { useToast } from "../context/ToastContext";
import { useAsync } from "../hooks/useAsync";
import { projectApi } from "../services/api";

export default function ProjectsPage() {
  const { data, loading, error, reload } = useAsync(projectApi.list, []);
  const [creating, setCreating] = useState(false);
  const toast = useToast();
  const navigate = useNavigate();

  const create = async (body) => {
    const p = await projectApi.create(body);
    toast("Project created");
    setCreating(false);
    navigate(`/projects/${p.id}`);
  };

  const newBtn = <button className="btn btn-primary" onClick={() => setCreating(true)}>+ New project</button>;

  return (
    <div>
      <div className="section-head">
        <h1>Projects</h1>
        {newBtn}
      </div>
      {loading ? (
        <Spinner label="Loading projects…" />
      ) : error ? (
        <ErrorState error={error} onRetry={reload} />
      ) : data.length === 0 ? (
        <EmptyState title="No projects yet" text="Create a project to start tracking tasks with your team." action={newBtn} />
      ) : (
        <div className="cards">{data.map((p) => <ProjectCard key={p.id} project={p} />)}</div>
      )}
      {creating && (
        <Modal title="New project" onClose={() => setCreating(false)}>
          <ProjectForm submitLabel="Create project" onSubmit={create} onCancel={() => setCreating(false)} />
        </Modal>
      )}
    </div>
  );
}
