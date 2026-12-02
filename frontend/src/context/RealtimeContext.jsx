import { createContext, useCallback, useContext, useEffect, useMemo, useRef, useState } from "react";
import { API_BASE, authApi, tokenStore } from "../services/api";
import { backoffDelay, buildWsUrl, shouldToast } from "../utils/realtime";
import { useAuth } from "./AuthContext";
import { useToast } from "./ToastContext";

const RealtimeContext = createContext({ status: "offline", subscribe: () => () => {} });

/**
 * One WebSocket per logged-in user. Pages register handlers with useRealtime();
 * the server only sends events for projects the user is a member of.
 */
export function RealtimeProvider({ children }) {
  const { user } = useAuth();
  const toast = useToast();
  const [status, setStatus] = useState("offline"); // connecting | live | offline
  const handlers = useRef(new Set());
  const myId = user?.id;

  const subscribe = useCallback((fn) => {
    handlers.current.add(fn);
    return () => handlers.current.delete(fn);
  }, []);

  useEffect(() => {
    if (!myId) return undefined;
    let ws;
    let timer;
    let ping;
    let attempt = 0;
    let closed = false;
    let wasDisconnected = false;

    const emit = (msg) => handlers.current.forEach((fn) => fn(msg));

    const connect = async () => {
      if (closed) return;
      setStatus("connecting");
      // A cheap authenticated call refreshes an expired access token (via the axios interceptor)
      // so the socket is opened with a valid one.
      try {
        await authApi.me();
      } catch {
        /* session ended - the auth listener logs us out */
      }
      const token = tokenStore.get();
      if (closed || !token) return;
      ws = new WebSocket(buildWsUrl(API_BASE, window.location, token));

      ws.onopen = () => {
        attempt = 0;
        setStatus("live");
        if (wasDisconnected) emit({ type: "resync" }); // we may have missed events while offline
        wasDisconnected = false;
        ping = setInterval(() => ws.readyState === 1 && ws.send(JSON.stringify({ action: "ping" })), 25000);
      };
      ws.onmessage = (e) => {
        let msg;
        try {
          msg = JSON.parse(e.data);
        } catch {
          return;
        }
        if (msg.type !== "event") return;
        if (shouldToast(msg, myId)) toast(msg.message, "info");
        emit(msg);
      };
      ws.onclose = () => {
        clearInterval(ping);
        if (closed) return;
        wasDisconnected = true;
        setStatus("offline");
        timer = setTimeout(connect, backoffDelay(attempt++));
      };
    };

    connect();
    return () => {
      closed = true;
      clearTimeout(timer);
      clearInterval(ping);
      ws?.close();
      setStatus("offline");
    };
  }, [myId, toast]);

  const value = useMemo(() => ({ status, subscribe }), [status, subscribe]);
  return <RealtimeContext.Provider value={value}>{children}</RealtimeContext.Provider>;
}

export const useRealtimeStatus = () => useContext(RealtimeContext).status;

/** Call `handler(event)` for every live event (and {type:"resync"} after a reconnect). */
export function useRealtime(handler) {
  const { subscribe } = useContext(RealtimeContext);
  const ref = useRef(handler);
  ref.current = handler;
  useEffect(() => subscribe((e) => ref.current(e)), [subscribe]);
}

/** Returns a counter that increments (debounced) whenever `match(event)` is true. Use it as a reload key. */
export function useRealtimeTick(match, ms = 250) {
  const [tick, setTick] = useState(0);
  const timer = useRef();
  useRealtime((e) => {
    if (e.type !== "resync" && !match(e)) return;
    clearTimeout(timer.current);
    timer.current = setTimeout(() => setTick((t) => t + 1), ms);
  });
  useEffect(() => () => clearTimeout(timer.current), []);
  return tick;
}
