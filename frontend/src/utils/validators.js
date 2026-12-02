const EMAIL_RE = /^[^\s@]+@[^\s@]+\.[^\s@]{2,}$/;

export const validators = {
  email(v) {
    if (!v.trim()) return "Email is required";
    if (!EMAIL_RE.test(v.trim())) return "Enter a valid email address";
    return "";
  },
  password(v) {
    if (!v) return "Password is required";
    if (v.length < 8) return "Password must be at least 8 characters";
    if (!/[A-Za-z]/.test(v) || !/\d/.test(v)) return "Use at least one letter and one number";
    return "";
  },
  required(label) {
    return (v) => (String(v ?? "").trim() ? "" : `${label} is required`);
  },
  length(label, min, max) {
    return (v) => {
      const n = String(v ?? "").trim().length;
      return n < min || n > max ? `${label} must be ${min}–${max} characters` : "";
    };
  },
};

/** rules: { field: fn | fn[] } -> { field: message } (empty object means valid) */
export function validate(values, rules) {
  const errors = {};
  for (const [field, fns] of Object.entries(rules)) {
    for (const fn of [].concat(fns)) {
      const msg = fn(values[field], values);
      if (msg) {
        errors[field] = msg;
        break;
      }
    }
  }
  return errors;
}
