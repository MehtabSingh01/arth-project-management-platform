/** Build the WebSocket URL from the REST base (relative "/api" or absolute "http://host/api"). */
export function buildWsUrl(apiBase, loc, token) {
  const base = apiBase.replace(/\/$/, "");
  const origin = /^https?:\/\//.test(base)
    ? base.replace(/^http/, "ws")
    : `${loc.protocol === "https:" ? "wss" : "ws"}://${loc.host}${base}`;
  return `${origin}/ws?token=${encodeURIComponent(token)}`;
}

/** Exponential backoff with a cap: 1s, 2s, 4s ... 30s. */
export function backoffDelay(attempt) {
  return Math.min(30000, 1000 * 2 ** attempt);
}

/** Actions worth a pop-up when someone *else* did them. */
export function shouldToast(event, myId) {
  return (
    event.type === "event" &&
    event.actor?.id !== myId &&
    /^(task|member|project)\./.test(event.action)
  );
}
