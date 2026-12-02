import { STATUSES } from "./format";

export function groupByStatus(tasks) {
  const cols = Object.fromEntries(STATUSES.map((s) => [s, []]));
  for (const t of tasks) (cols[t.status] || (cols[t.status] = [])).push(t);
  return cols;
}

/** Immutable optimistic move; returns the same array if nothing changes. */
export function moveTask(tasks, id, status) {
  const t = tasks.find((x) => x.id === id);
  if (!t || t.status === status) return tasks;
  return tasks.map((x) => (x.id === id ? { ...x, status } : x));
}
