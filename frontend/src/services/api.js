import axios from "axios";

const TOKEN_KEY = "arth_token";

export const tokenStore = {
  get: () => localStorage.getItem(TOKEN_KEY),
  set: (t) => localStorage.setItem(TOKEN_KEY, t),
  clear: () => localStorage.removeItem(TOKEN_KEY),
};

// VITE_API_BASE_URL is the API root, e.g. "/api" or "http://localhost:8000/api".
const base = (import.meta.env.VITE_API_BASE_URL || "/api").replace(/\/$/, "");
export const http = axios.create({ baseURL: base, timeout: 15000 });

http.interceptors.request.use((config) => {
  const t = tokenStore.get();
  if (t) config.headers.Authorization = `Bearer ${t}`;
  return config;
});

// Expired / revoked token on a protected call -> tell the app to log out.
http.interceptors.response.use(
  (r) => r,
  (error) => {
    const url = error.config?.url || "";
    if (error.response?.status === 401 && !url.includes("/auth/login")) {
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
  logout: () => unwrap(http.post("/auth/logout")),
  me: () => unwrap(http.get("/auth/me")),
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
};

export const taskApi = {
  search: (params) => unwrap(http.get("/tasks", { params })),
  get: (id) => unwrap(http.get(`/tasks/${id}`)),
  patch: (id, b) => unwrap(http.patch(`/tasks/${id}`, b)),
  remove: (id) => unwrap(http.delete(`/tasks/${id}`)),
};

export const dashboardApi = { stats: () => unwrap(http.get("/dashboard/stats")) };
