import type { HarborMap, Result, Session } from "./types";

async function request<T>(url: string, data?: Record<string, unknown>): Promise<T> {
  const r = await fetch("/api/harbor/" + url, data ? {
    method: "POST", headers: { "Content-Type": "application/json" }, body: JSON.stringify(data)
  } : {});
  const result = await r.json();
  if (!r.ok) throw new Error(typeof result.detail === "string" ? result.detail : "交互未完成，请稍后重试");
  return result;
}

export const loadMap = () => request<HarborMap>("map");
export const start = (ranker: string, seed: number) => request<Session>("session", {ranker,seed});
export const command = (token: string, kind: string, data: Record<string, unknown> = {}) =>
  request<Result>(token + "/action", {kind, request_id: crypto.randomUUID(), ...data});
