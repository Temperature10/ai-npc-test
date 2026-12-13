export interface Point { x: number; z: number }
export interface ParkedVehicle {
  site: string; mode: "boat" | "kart"; ready: boolean;
  mooring: [Pair, number]; dock_link: Pair[] | null;
}
interface Helm {
  speed:number; stroke:number; steer:number; rowing:number; brake:boolean; slip:number;
}
export interface Ride extends Helm {
  id:string; site:string; mode:"boat"|"kart"; guest:string; active:boolean; arrived:boolean;
  destination:string; dock:string; ready:boolean; waiting:boolean; path:Pair[]; blocked:boolean; metres:number;
  crossing?:"board"|"exit"; mooring?:[Pair,number]; dock_link?:Pair[]; busy_deck?:boolean;
  notice?:string; relayed?:boolean; visited?:boolean; returning?:boolean; cue?:string;
  gates?: Record<"steps"|"ramp"|"island",[number,number,number]>;
  turn?:Pair;visitor?:Pair;unload?:Pair;
}
export interface Person extends Point, Partial<Helm> {
  vehicle?:string;
  yaw: number; moving: boolean; running?: boolean; seat_height?: number;
  seat_id?: string; seat_pose?: number;
}
export interface Resident extends Person {
  id: string; name: string; speech: string; activity: string;
}
export type Pair = [number, number];
export interface HarborMap {
  landmarks: Record<string, Point & {name: string}>;
  posts: Record<string, string>;
  bounds: [number, number, number, number];
  shore: Pair[]; plaza: Pair[]; roads: {points: Pair[]; width: number; area: boolean}[];
  buildings: {id: string; footprint: Pair[]; h: number; color: string}[];
  grid: string[]; sha256: string;
  collision?: {radius:number; trim:number; fixtures:[Pair,Pair,number,string][]};
}
interface Entry { id: string; title: string; done: boolean }
export interface FieldAction {
  kind: string; target: string; label: string; reason: string; enabled: boolean; token: string;
}
interface Decision {
  id: string; tick: number; who: string; purpose: string; action: string; reason: string;
  receipt: string; repeats: number; sources: string[]; used: string[]; candidates: string[];
  read_ms: number; model_ms: number; check_ms: number; tokens: number; usd: number;
  core_ids?: string[];
  matches: {id:string;source:string;score:number;route?:string;relevance?:number;
            bm25?:number;semantic?:number;context?:boolean;
            importance?:number;retention:number;cooldown:number}[];
}
export interface State {
  ride?: Ride;
  parked?: ParkedVehicle[];
  tick: number; motion_tick: number; clock: string; day: number; sequence: number;
  player: Person; people: Resident[]; metres: number; here: string; nearest: string[];
  destination: string; route: Pair[]; chat: string;
  rest?: {id:string; label:string; phase:"idle"|"approach"|"enter"|"seated"|"rise"|"exit"; distance:number} | null;
  quest: Entry & {stage: number; total: number; npc: string; place: string; hint: string; ready: boolean; brief: string; seed: number};
  quests: Entry[]; delivered: boolean; provider: string; ranker: string;
  embedding?: "dense" | "sparse";
  model?: string;
  budget?: {external_calls: number; estimated_usd: number; max_usd: number; mock_calls: number};
  companion: {id: string; waiting: boolean; target: string} | null;
  social: string;
  street?: {
    frequency: "normal"|"slow"|"off"; interval:number; calls:number; max_calls:number;
    plan_calls?:number; max_plans?:number;
    plans?: {time:string; kind:string; text:string; summary?:string; evidence?:string[]}[];
    limited:boolean; spent:number; cap:number;
    lines: {time:string; speech:string; speaker:string; listener:string; model:string; witness:string; heard:string}[];
  };
  inventory: {coins: number; stock: number; borrowed: boolean; coffee: number; due_day: number;
    actions: FieldAction[]; summary: string; result: string};
  decisions: Decision[];
  log: {kind: string; text: string; tick: number; time: string}[];
}
export interface Reply {
  speaker: string; speech: string; action: string; target: string; sources: string[];
  provider: string; blocked: string[]; status: string;
  model?: string; degraded?: boolean; latency_ms?: number; tokens?: number;
  suggested?: string; allowed?: string[];
}
export interface Council {
  round_id:string;
  total_degraded:number;
  suggestion: Council["final_plan"]|null;
  review?: {passed:boolean;votes:{name:string;approve:boolean;reason:string}[]};
  turns: {turn: number; speaker: string; speech: string; role_type: string}[];
  votes: {name: string; agent_id: string; approve: boolean; model_approve: boolean; reason: string;issue:string;degraded:boolean}[];
  final_plan: {spot_label: string; budget_label:string; activity_label: string; per_person_cost: number};
  metrics: {candidate_count: number; participation_entropy: number; moderator_interventions: number;
    proposal_fallback: boolean; macro_pass: boolean; all_approve: boolean};
  seed: number; provider: string; moderator_mode: string; context: string;
}
export type Session = {token: string; state: State};
export interface Result {state: State; reply?: Reply; text?: string; council?: Council}
export type Act = (kind: string, data?: Record<string, unknown>) => Promise<Result | null>;

export function providerLabel(state: State) {
  if (state.provider === "mock") return "离线模拟";
  return state.provider === "deepseek" ? "DeepSeek 在线" : state.provider;
}

export function label(map: HarborMap, state: State, key: string) {
  return map.landmarks[key]?.name ?? state.people.find(p=>p.id===key)?.name ?? key;
}
export const rankers: Record<string, string> = {
  hybrid: "轻量混合 RAG",
  adaptive: "风帆港 · 三因素记忆",
  recent: "Smallville · 新近优先",
  smallville: "Smallville · 原访问顺序",
  town: "原版 · 混合检索",
};
export const roles: Record<string, string> = {pompom:"向导", hutao:"活动主理人", herta:"研究员", aventurine:"旅客", nicole:"经纪人", zhongli:"鉴赏家", bangboo:"店员"};
