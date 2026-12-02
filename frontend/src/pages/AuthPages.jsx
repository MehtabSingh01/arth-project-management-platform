import { useState } from "react";
import { Link, Navigate, useLocation, useNavigate } from "react-router-dom";
import { Alert, Field } from "../components/ui";
import { useAuth } from "../context/AuthContext";
import { useToast } from "../context/ToastContext";
import { authApi, parseError } from "../services/api";
import { validate, validators } from "../utils/validators";

function Shell({ title, subtitle, children, footer }) {
  return (
    <div className="auth-page">
      <div className="auth-card">
        <div className="brand brand-lg">ARTH <span>PM</span></div>
        <h1>{title}</h1>
        <p className="muted">{subtitle}</p>
        {children}
        <p className="auth-footer">{footer}</p>
      </div>
    </div>
  );
}

export function LoginPage() {
  const { user, login } = useAuth();
  const navigate = useNavigate();
  const location = useLocation();
  const [values, setValues] = useState({ email: "", password: "" });
  const [errors, setErrors] = useState({});
  const [formError, setFormError] = useState("");
  const [busy, setBusy] = useState(false);

  if (user) return <Navigate to="/" replace />;
  const set = (k) => (e) => setValues((v) => ({ ...v, [k]: e.target.value }));

  const submit = async (e) => {
    e.preventDefault();
    const errs = validate(values, { email: validators.email, password: validators.required("Password") });
    setErrors(errs);
    setFormError("");
    if (Object.keys(errs).length) return;
    setBusy(true);
    try {
      await login(values.email.trim(), values.password);
      navigate(location.state?.from || "/", { replace: true });
    } catch (err) {
      const p = parseError(err);
      setFormError(p.status === 401 ? "Invalid email or password." : p.message);
    } finally {
      setBusy(false);
    }
  };

  return (
    <Shell title="Welcome back" subtitle="Sign in to your account" footer={<>New here? <Link to="/register">Create an account</Link></>}>
      <form onSubmit={submit} noValidate>
        <Alert>{formError}</Alert>
        <Field label="Email" error={errors.email} htmlFor="email">
          <input id="email" type="email" autoComplete="email" value={values.email} onChange={set("email")} autoFocus />
        </Field>
        <Field label="Password" error={errors.password} htmlFor="password">
          <input id="password" type="password" autoComplete="current-password" value={values.password} onChange={set("password")} />
        </Field>
        <button className="btn btn-primary btn-block" disabled={busy}>{busy ? "Signing in…" : "Sign in"}</button>
      </form>
    </Shell>
  );
}

export function RegisterPage() {
  const navigate = useNavigate();
  const toast = useToast();
  const [values, setValues] = useState({ name: "", email: "", password: "", confirm: "" });
  const [errors, setErrors] = useState({});
  const [formError, setFormError] = useState("");
  const [busy, setBusy] = useState(false);
  const set = (k) => (e) => setValues((v) => ({ ...v, [k]: e.target.value }));

  const submit = async (e) => {
    e.preventDefault();
    const errs = validate(values, {
      name: [validators.required("Name"), validators.length("Name", 2, 100)],
      email: validators.email,
      password: validators.password,
      confirm: (v, all) => (v !== all.password ? "Passwords do not match" : ""),
    });
    setErrors(errs);
    setFormError("");
    if (Object.keys(errs).length) return;
    setBusy(true);
    try {
      await authApi.register({ name: values.name.trim(), email: values.email.trim(), password: values.password });
      toast("Account created — please sign in.");
      navigate("/login");
    } catch (err) {
      const p = parseError(err);
      setErrors(p.fields);
      setFormError(p.status === 409 ? "An account with this email already exists." : p.message);
    } finally {
      setBusy(false);
    }
  };

  return (
    <Shell title="Create your account" subtitle="Start managing projects" footer={<>Already registered? <Link to="/login">Sign in</Link></>}>
      <form onSubmit={submit} noValidate>
        <Alert>{formError}</Alert>
        <Field label="Name" error={errors.name} htmlFor="name">
          <input id="name" autoComplete="name" value={values.name} onChange={set("name")} autoFocus />
        </Field>
        <Field label="Email" error={errors.email} htmlFor="email">
          <input id="email" type="email" autoComplete="email" value={values.email} onChange={set("email")} />
        </Field>
        <Field label="Password" error={errors.password} htmlFor="password">
          <input id="password" type="password" autoComplete="new-password" value={values.password} onChange={set("password")} />
        </Field>
        <Field label="Confirm password" error={errors.confirm} htmlFor="confirm">
          <input id="confirm" type="password" autoComplete="new-password" value={values.confirm} onChange={set("confirm")} />
        </Field>
        <button className="btn btn-primary btn-block" disabled={busy}>{busy ? "Creating…" : "Register"}</button>
      </form>
    </Shell>
  );
}
