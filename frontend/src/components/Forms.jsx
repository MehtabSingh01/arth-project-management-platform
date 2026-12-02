import { useState } from "react";
import { parseError } from "../services/api";
import { fromDateInput, PRIORITIES, STATUSES, toDateInput } from "../utils/format";
import { validate, validators } from "../utils/validators";
import { Alert, Field } from "./ui";

/** Shared submit plumbing: client validation, loading flag, server errors mapped to fields. */
function useForm(initial, rules, onSubmit) {
  const [values, setValues] = useState(initial);
  const [errors, setErrors] = useState({});
  const [formError, setFormError] = useState("");
  const [busy, setBusy] = useState(false);

  const set = (k) => (e) => setValues((v) => ({ ...v, [k]: e.target.value }));

  const submit = async (e) => {
    e.preventDefault();
    const errs = validate(values, rules);
    setErrors(errs);
    setFormError("");
    if (Object.keys(errs).length) return;
    setBusy(true);
    try {
      await onSubmit(values);
    } catch (err) {
      const p = parseError(err);
      setErrors(p.fields);
      setFormError(Object.keys(p.fields).length ? "Please fix the highlighted fields." : p.message);
    } finally {
      setBusy(false);
    }
  };
  return { values, errors, formError, busy, set, submit };
}

export function ProjectForm({ initial = { name: "", description: "" }, submitLabel = "Save", onSubmit, onCancel }) {
  const f = useForm(
    initial,
    { name: [validators.required("Name"), validators.length("Name", 2, 120)] },
    (v) => onSubmit({ name: v.name.trim(), description: v.description.trim() })
  );
  return (
    <form onSubmit={f.submit} noValidate>
      <Alert>{f.formError}</Alert>
      <Field label="Project name" error={f.errors.name} htmlFor="p-name">
        <input id="p-name" value={f.values.name} onChange={f.set("name")} maxLength={120} autoFocus />
      </Field>
      <Field label="Description" error={f.errors.description} htmlFor="p-desc">
        <textarea id="p-desc" rows={4} value={f.values.description} onChange={f.set("description")} maxLength={2000} />
      </Field>
      <div className="form-actions">
        <button type="button" className="btn" onClick={onCancel}>Cancel</button>
        <button className="btn btn-primary" disabled={f.busy}>{f.busy ? "Saving…" : submitLabel}</button>
      </div>
    </form>
  );
}

export function TaskForm({ members, task, onSubmit, onCancel }) {
  const editing = !!task;
  const f = useForm(
    {
      title: task?.title ?? "",
      description: task?.description ?? "",
      assignee_id: task?.assignee?.id ? String(task.assignee.id) : "",
      priority: task?.priority ?? "Medium",
      status: task?.status ?? "Todo",
      due_date: toDateInput(task?.due_date),
    },
    { title: [validators.required("Title"), validators.length("Title", 1, 200)] },
    (v) =>
      onSubmit({
        title: v.title.trim(),
        description: v.description.trim(),
        assignee_id: v.assignee_id ? Number(v.assignee_id) : null,
        priority: v.priority,
        ...(editing ? { status: v.status } : {}),
        due_date: fromDateInput(v.due_date),
      })
  );
  return (
    <form onSubmit={f.submit} noValidate>
      <Alert>{f.formError}</Alert>
      <Field label="Title" error={f.errors.title} htmlFor="t-title">
        <input id="t-title" value={f.values.title} onChange={f.set("title")} maxLength={200} autoFocus />
      </Field>
      <Field label="Description" error={f.errors.description} htmlFor="t-desc">
        <textarea id="t-desc" rows={4} value={f.values.description} onChange={f.set("description")} maxLength={5000} />
      </Field>
      <div className="grid-2">
        <Field label="Assignee" error={f.errors.assignee_id} htmlFor="t-assignee">
          <select id="t-assignee" value={f.values.assignee_id} onChange={f.set("assignee_id")}>
            <option value="">Unassigned</option>
            {members.map((m) => (
              <option key={m.user.id} value={m.user.id}>{m.user.name}</option>
            ))}
          </select>
        </Field>
        <Field label="Priority" htmlFor="t-priority">
          <select id="t-priority" value={f.values.priority} onChange={f.set("priority")}>
            {PRIORITIES.map((p) => <option key={p}>{p}</option>)}
          </select>
        </Field>
        {editing && (
          <Field label="Status" error={f.errors.status} htmlFor="t-status">
            <select id="t-status" value={f.values.status} onChange={f.set("status")}>
              {STATUSES.map((s) => <option key={s}>{s}</option>)}
            </select>
          </Field>
        )}
        <Field label="Due date" error={f.errors.due_date} htmlFor="t-due">
          <input id="t-due" type="date" value={f.values.due_date} onChange={f.set("due_date")} />
        </Field>
      </div>
      <div className="form-actions">
        <button type="button" className="btn" onClick={onCancel}>Cancel</button>
        <button className="btn btn-primary" disabled={f.busy}>
          {f.busy ? "Saving…" : editing ? "Save changes" : "Create task"}
        </button>
      </div>
    </form>
  );
}
