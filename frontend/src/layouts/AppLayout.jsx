import { useState } from "react";
import { NavLink, Outlet, useNavigate } from "react-router-dom";
import { useAuth } from "../context/AuthContext";
import { useRealtimeStatus } from "../context/RealtimeContext";

export default function AppLayout() {
  const { user, logout } = useAuth();
  const navigate = useNavigate();
  const [open, setOpen] = useState(false);
  const live = useRealtimeStatus();

  const onLogout = async () => {
    await logout();
    navigate("/login");
  };

  const link = ({ isActive }) => (isActive ? "nav-link active" : "nav-link");

  return (
    <div className="app">
      <header className="topbar">
        <button className="icon-btn menu-btn" aria-label="Toggle menu" onClick={() => setOpen((o) => !o)}>
          ☰
        </button>
        <div className="brand">ARTH <span>PM</span></div>
        <div className="spacer" />
        <span className={`live live-${live}`} title="Live updates">
          <i /> {live === "live" ? "Live" : live === "connecting" ? "Connecting…" : "Offline"}
        </span>
        <div className="user-chip" title={user.email}>
          <span className="avatar">{user.name[0].toUpperCase()}</span>
          <span className="user-name">{user.name}</span>
        </div>
        <button className="btn btn-sm" onClick={onLogout}>
          Logout
        </button>
      </header>
      <div className="body">
        <aside className={`sidebar ${open ? "open" : ""}`} onClick={() => setOpen(false)}>
          <nav>
            <NavLink to="/" end className={link}>Dashboard</NavLink>
            <NavLink to="/projects" className={link}>Projects</NavLink>
            <NavLink to="/my-tasks" className={link}>My Tasks</NavLink>
            <NavLink to="/audit" className={link}>My Activity</NavLink>
          </nav>
        </aside>
        <main className="content">
          <Outlet />
        </main>
      </div>
    </div>
  );
}
