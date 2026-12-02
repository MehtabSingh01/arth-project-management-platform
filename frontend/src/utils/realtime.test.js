import { describe, expect, it } from "vitest";
import { groupByStatus, moveTask } from "./board";
import { backoffDelay, buildWsUrl, shouldToast } from "./realtime";

describe("buildWsUrl", () => {
  it("derives ws:// from a relative base", () => {
    expect(buildWsUrl("/api", { protocol: "http:", host: "localhost:3000" }, "a b")).toBe(
      "ws://localhost:3000/api/ws?token=a%20b"
    );
  });
  it("uses wss on https and handles absolute bases", () => {
    expect(buildWsUrl("/api/", { protocol: "https:", host: "x.io" }, "t")).toBe("wss://x.io/api/ws?token=t");
    expect(buildWsUrl("http://localhost:8000/api", { protocol: "http:", host: "h" }, "t")).toBe(
      "ws://localhost:8000/api/ws?token=t"
    );
  });
});

describe("realtime helpers", () => {
  it("backs off exponentially up to 30s", () => {
    expect([0, 1, 2, 3].map(backoffDelay)).toEqual([1000, 2000, 4000, 8000]);
    expect(backoffDelay(20)).toBe(30000);
  });
  it("only toasts other people's task/member/project events", () => {
    const e = (id, action) => ({ type: "event", action, actor: { id } });
    expect(shouldToast(e(2, "task.created"), 1)).toBe(true);
    expect(shouldToast(e(1, "task.created"), 1)).toBe(false);
    expect(shouldToast(e(2, "user.login"), 1)).toBe(false);
    expect(shouldToast({ type: "pong" }, 1)).toBe(false);
  });
});

describe("board helpers", () => {
  const tasks = [
    { id: 1, status: "Todo" },
    { id: 2, status: "In Progress" },
    { id: 3, status: "Todo" },
  ];
  it("groups by status, keeping empty columns", () => {
    const g = groupByStatus(tasks);
    expect(g["Todo"].map((t) => t.id)).toEqual([1, 3]);
    expect(g["Completed"]).toEqual([]);
  });
  it("moves a task immutably and no-ops on same status", () => {
    const moved = moveTask(tasks, 1, "Completed");
    expect(moved.find((t) => t.id === 1).status).toBe("Completed");
    expect(tasks[0].status).toBe("Todo");
    expect(moveTask(tasks, 1, "Todo")).toBe(tasks);
    expect(moveTask(tasks, 99, "Completed")).toBe(tasks);
  });
});
