import { useRef, useState } from "react";
import { useToast } from "../context/ToastContext";
import { useAsync } from "../hooks/useAsync";
import { attachmentApi, parseError } from "../services/api";
import { ALLOWED_EXTENSIONS, checkUpload, formatBytes, timeAgo } from "../utils/format";
import { Alert, EmptyState, ErrorState, Spinner } from "./ui";

export default function AttachmentsPanel({ taskId, refreshKey = 0 }) {
  const toast = useToast();
  const input = useRef();
  const { data, loading, error, reload } = useAsync(() => attachmentApi.list(taskId), [taskId, refreshKey]);
  const [progress, setProgress] = useState(null); // null = idle, 0-100 while uploading
  const [err, setErr] = useState("");

  const onPick = async (e) => {
    const file = e.target.files[0];
    e.target.value = ""; // allow re-selecting the same file
    if (!file) return;
    const problem = checkUpload(file);
    if (problem) return setErr(problem);
    setErr("");
    setProgress(0);
    try {
      await attachmentApi.upload(taskId, file, setProgress);
      toast("File attached");
      reload();
    } catch (ex) {
      const p = parseError(ex);
      setErr(p.fields.file || p.message);
    } finally {
      setProgress(null);
    }
  };

  const download = async (a) => {
    try {
      await attachmentApi.download(a);
    } catch (ex) {
      toast(parseError(ex).message, "error");
    }
  };

  const remove = async (a) => {
    if (!window.confirm(`Delete "${a.filename}"?`)) return;
    try {
      await attachmentApi.remove(a.id);
      toast("Attachment deleted");
      reload();
    } catch (ex) {
      toast(parseError(ex).message, "error");
    }
  };

  return (
    <section className="panel attachments">
      <div className="section-head tight">
        <h2>Attachments{data ? ` (${data.length})` : ""}</h2>
        <div>
          <input ref={input} type="file" hidden onChange={onPick} accept={ALLOWED_EXTENSIONS.map((x) => "." + x).join(",")} />
          <button className="btn" disabled={progress !== null} onClick={() => input.current.click()}>
            {progress !== null ? `Uploading… ${progress}%` : "+ Attach file"}
          </button>
        </div>
      </div>
      {progress !== null && <div className="progress"><div style={{ width: `${progress}%` }} /></div>}
      <Alert>{err}</Alert>
      {loading && !data ? (
        <Spinner label="Loading attachments…" />
      ) : error ? (
        <ErrorState error={error} onRetry={reload} />
      ) : data.length === 0 ? (
        <EmptyState title="No attachments" text={`Up to 5 MB each: ${ALLOWED_EXTENSIONS.join(", ")}`} />
      ) : (
        <ul className="file-list">
          {data.map((a) => (
            <li key={a.id}>
              <span aria-hidden="true">📎</span>
              <div className="file-info">
                <button className="link-btn" onClick={() => download(a)} title="Download">{a.filename}</button>
                <span className="muted small">
                  {formatBytes(a.size)} · {a.uploader ? a.uploader.name : "Deleted user"} · {timeAgo(a.created_at)}
                </span>
              </div>
              {a.can_delete && (
                <button className="btn btn-sm btn-danger-outline" onClick={() => remove(a)} aria-label={`Delete ${a.filename}`}>
                  Delete
                </button>
              )}
            </li>
          ))}
        </ul>
      )}
    </section>
  );
}
