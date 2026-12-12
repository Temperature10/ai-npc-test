import type { ChatReply, MapPayload, RoundtableResult, RuntimeInfo, TravelMenu, WorldTick } from "./types";

const base = "";

async function post<T>(path: string, body: unknown): Promise<T> {
  const response = await fetch(base + path, {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify(body ?? {}),
  });
  if (!response.ok) {
    const body = await response.json().catch(() => null);
    const detail = body?.detail;
    throw new Error(typeof detail === "string" ? detail :
      detail?.speech || `请求失败（HTTP ${response.status}）`);
  }
  return (await response.json()) as T;
}

async function get<T>(path: string): Promise<T> {
  const response = await fetch(base + path);
  if (!response.ok) throw new Error(`${path} ${response.status}`);
  return (await response.json()) as T;
}

export const api = {
  map: () => get<MapPayload>("/api/map"),
  state: () => get<WorldTick>("/api/state"),
  runtime: () => get<RuntimeInfo>("/api/runtime"),
  briefing: () => get<Record<string, unknown>>("/api/briefing"),
  menu: () => get<TravelMenu>("/api/menu"),
  moveHold: (dx: number, dz: number, sprint: boolean) =>
    post<{ held: boolean }>("/api/player/move", { dx, dz, sprint, hold: true }),
  navigate: (target: { landmark_id?: string; agent_id?: string; x?: number; z?: number }) =>
    post<{ ok: boolean }>("/api/player/navigate", target),
  chat: (payload: {
    target_agent_id: string;
    player_message: string;
    offered_item_id?: string | null;
    offer_mode?: string;
  }) => post<ChatReply>("/api/chat", payload),
  beginChat: (agentId: string) =>
    post<{ ok: boolean; agent_id: string; session_epoch: number }>("/api/chat/begin", { target_agent_id: agentId }),
  endChat: (agentId: string) =>
    post<{ ok: boolean }>("/api/chat/end", { target_agent_id: agentId, player_message: "" }),
  endCompanion: (agentId: string) =>
    post<{ ok: boolean; error?: string }>("/api/companion/end", { target_agent_id: agentId }),
  acceptQuest: (questId: string) => post<{ ok: boolean; already?: boolean; error?: string }>("/api/quest/accept", { quest_id: questId }),
  checkin: (landmarkId?: string) =>
    post<Record<string, unknown>>("/api/quest/checkin", { landmark_id: landmarkId ?? null }),
  buy: (itemId: string) => post<Record<string, unknown>>("/api/shop/buy", { item_id: itemId }),
  roundtable: (topicId: string, moderatorMode: string) =>
    post<RoundtableResult>("/api/roundtable/run", { topic_id: topicId, moderator_mode: moderatorMode }),
  speed: (speed: number) => post<{ speed: number }>("/api/time/speed", { speed }),
  save: () => post<{ ok: boolean }>("/api/save", {}),
};

export function connectWorld(onTick: (tick: WorldTick) => void): () => void {
  const protocol = window.location.protocol === "https:" ? "wss" : "ws";
  const url = `${protocol}://${window.location.host}/ws/town`;
  let socket: WebSocket | null = null;
  let closed = false;
  let retry: number | undefined;

  const open = () => {
    socket = new WebSocket(url);
    socket.onmessage = (event) => onTick(JSON.parse(event.data) as WorldTick);
    socket.onclose = () => {
      if (!closed) retry = window.setTimeout(open, 1000);
    };
    socket.onerror = () => socket?.close();
  };
  open();

  return () => {
    closed = true;
    if (retry) window.clearTimeout(retry);
    socket?.close();
  };
}
