export const STATUSES = ["Todo", "In Progress", "Completed"];
export const PRIORITIES = ["Low", "Medium", "High"];

export function formatDate(iso) {
  if (!iso) return "—";
  // The API returns UTC; naive strings (no zone) are treated as UTC.
  const d = new Date(/[zZ]|[+-]\d\d:?\d\d$/.test(iso) ? iso : iso + "Z");
  return d.toLocaleDateString(undefined, { year: "numeric", month: "short", day: "numeric" });
}

export function formatDateTime(iso) {
  if (!iso) return "—";
  const d = new Date(/[zZ]|[+-]\d\d:?\d\d$/.test(iso) ? iso : iso + "Z");
  return d.toLocaleString(undefined, { dateStyle: "medium", timeStyle: "short" });
}

/** ISO -> value for <input type="date"> */
export function toDateInput(iso) {
  if (!iso) return "";
  return new Date(/[zZ]|[+-]\d\d:?\d\d$/.test(iso) ? iso : iso + "Z").toISOString().slice(0, 10);
}

/** <input type="date"> value -> ISO (end of day UTC) or null */
export function fromDateInput(v) {
  return v ? new Date(`${v}T23:59:59Z`).toISOString() : null;
}

export function isOverdue(task) {
  if (!task.due_date || task.status === "Completed") return false;
  return new Date(/[zZ]|[+-]\d\d:?\d\d$/.test(task.due_date) ? task.due_date : task.due_date + "Z") < new Date();
}

const toDate = (iso) => new Date(/[zZ]|[+-]\d\d:?\d\d$/.test(iso) ? iso : iso + "Z");

export function timeAgo(iso, now = new Date()) {
  const sec = Math.max(0, Math.floor((now - toDate(iso)) / 1000));
  if (sec < 45) return "just now";
  const units = [["day", 86400], ["hour", 3600], ["minute", 60]];
  for (const [name, size] of units) {
    if (sec >= size) {
      const n = Math.floor(sec / size);
      return `${n} ${name}${n === 1 ? "" : "s"} ago`;
    }
  }
  return "just now";
}

export function formatBytes(n) {
  if (n < 1024) return `${n} B`;
  if (n < 1024 * 1024) return `${(n / 1024).toFixed(1)} KB`;
  return `${(n / 1024 / 1024).toFixed(1)} MB`;
}

export const MAX_UPLOAD_BYTES = 5 * 1024 * 1024; // mirrors the backend default; the server is the authority
export const ALLOWED_EXTENSIONS = ["pdf", "png", "jpg", "jpeg", "gif", "webp", "txt", "md", "csv", "json", "docx", "xlsx", "pptx", "zip"];

/** Client-side pre-check so users get instant feedback; returns an error string or "". */
export function checkUpload(file) {
  if (!file) return "Choose a file first";
  if (file.size === 0) return "That file is empty";
  if (file.size > MAX_UPLOAD_BYTES) return `File is too large (max ${formatBytes(MAX_UPLOAD_BYTES)})`;
  const ext = file.name.includes(".") ? file.name.split(".").pop().toLowerCase() : "";
  if (!ALLOWED_EXTENSIONS.includes(ext)) return `.${ext || "?"} files are not allowed`;
  return "";
}
