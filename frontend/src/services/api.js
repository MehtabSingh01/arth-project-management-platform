import axios from "axios";

const TOKEN_KEY = "arth_token";
const REFRESH_KEY = "arth_refresh_token";

export const tokenStore = {
  get: () => localStorage.getItem(TOKEN_KEY),
  getRefresh: () => localStorage.getItem(REFRESH_KEY),
  set: (access, refresh) => {
    localStorage.setItem(TOKEN_KEY, access);
    if (refresh) localStorage.setItem(REFRESH_KEY, refresh);
  },
  clear: () => {
    localStorage.removeItem(TOKEN_KEY);
    localStorage.removeItem(REFRESH_KEY);
  },
};

// VITE_API_BASE_URL is the API root, e.g. "/api" or "http://localhost:8000/api".
const base = (import.meta.env.VITE_API_BASE_URL || "/api").replace(/\/$/, "");
export const API_BASE = base;
export const http = axios.create({ baseURL: base, timeout: 15000 });

http.interceptors.request.use((config) => {
  const t = tokenStore.get();
  if (t) config.headers.Authorization = `Bearer ${t}`;
  return config;
});

// One refresh at a time: concurrent 401s all wait for the same request.
let refreshing = null;
function refreshTokens() {
  if (!refreshing) {
    // plain axios (not `http`) so this call can't recurse through the interceptor
    refreshing = axios
      .post(`${base}/auth/refresh`, { refresh_token: tokenStore.getRefresh() })
      .then((r) => {
        const d = r.data.data;
        tokenStore.set(d.access_token, d.refresh_token);
        return d.access_token;
      })
      .finally(() => {
        refreshing = null;
      });
  }
  return refreshing;
}

const isAuthCall = (url) => /\/auth\/(login|register|refresh)/.test(url || "");

// Expired access token -> silently refresh and retry once. If that fails, end the session.
http.interceptors.response.use(
  (r) => r,
  async (error) => {
    const { config, response } = error;
    if (response?.status === 401 && config && !isAuthCall(config.url)) {
      if (!config._retried && tokenStore.getRefresh()) {
        config._retried = true;
        try {
          const access = await refreshTokens();
          config.headers.Authorization = `Bearer ${access}`;
          return http(config);
        } catch {
          /* refresh failed - fall through to logout */
        }
      }
      window.dispatchEvent(new Event("auth:expired"));
    }
    return Promise.reject(error);
  }
);

/** Turn any axios error into { message, status, fields } for display. */
export function parseError(error) {
  if (!error.response) {
    return { message: "Cannot reach the server. Check your connection and try again.", status: 0, fields: {} };
  }
  const { status, data } = error.response;
  const fields = {};
  (data?.errors || []).forEach((e) => {
    if (e.field) fields[e.field] = e.message.replace(/^Value error, /, "");
  });
  let message = data?.message || "Something went wrong";
  if (status >= 500) message = "Server error. Please try again later.";
  if (status === 403 && !data?.message) message = "You do not have permission to do that.";
  return { message, status, fields };
}

const unwrap = (p) => p.then((r) => r.data.data);

export const authApi = {
  register: (b) => unwrap(http.post("/auth/register", b)),
  login: (b) => unwrap(http.post("/auth/login", b)),
  logout: (refresh_token) => unwrap(http.post("/auth/logout", { refresh_token })),
  me: () => unwrap(http.get("/auth/me")),
  audit: (params) => unwrap(http.get("/auth/audit", { params })),
};

export const projectApi = {
  list: () => unwrap(http.get("/projects")),
  get: (id) => unwrap(http.get(`/projects/${id}`)),
  create: (b) => unwrap(http.post("/projects", b)),
  update: (id, b) => unwrap(http.put(`/projects/${id}`, b)),
  remove: (id) => unwrap(http.delete(`/projects/${id}`)),
  members: (id) => unwrap(http.get(`/projects/${id}/members`)),
  addMember: (id, b) => unwrap(http.post(`/projects/${id}/members`, b)),
  removeMember: (id, uid) => unwrap(http.delete(`/projects/${id}/members/${uid}`)),
  createTask: (id, b) => unwrap(http.post(`/projects/${id}/tasks`, b)),
  activity: (id, params) => unwrap(http.get(`/projects/${id}/activity`, { params })),
};

export const taskApi = {
  search: (params) => unwrap(http.get("/tasks", { params })),
  get: (id) => unwrap(http.get(`/tasks/${id}`)),
  patch: (id, b) => unwrap(http.patch(`/tasks/${id}`, b)),
  remove: (id) => unwrap(http.delete(`/tasks/${id}`)),
};

export const attachmentApi = {
  list: (taskId) => unwrap(http.get(`/tasks/${taskId}/attachments`)),
  upload: (taskId, file, onProgress) => {
    const form = new FormData();
    form.append("file", file);
    return unwrap(
      http.post(`/tasks/${taskId}/attachments`, form, {
        timeout: 120000,
        onUploadProgress: (e) => e.total && onProgress?.(Math.round((e.loaded / e.total) * 100)),
      })
    );
  },
  remove: (id) => unwrap(http.delete(`/attachments/${id}`)),
  // Downloads need the Authorization header, so fetch as a blob instead of using a plain <a href>.
  async download(att) {
    const r = await http.get(`/attachments/${att.id}/download`, { responseType: "blob" });
    const url = URL.createObjectURL(r.data);
    const a = document.createElement("a");
    a.href = url;
    a.download = att.filename;
    document.body.appendChild(a);
    a.click();
    a.remove();
    setTimeout(() => URL.revokeObjectURL(url), 1000);
  },
};

export const dashboardApi = { stats: () => unwrap(http.get("/dashboard/stats")) };
