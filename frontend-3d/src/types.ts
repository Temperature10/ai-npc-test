export interface GameTime {
  day: number;
  hour: number;
  minute: number;
  paused_by_chat: boolean;
  label: string;
}

export interface PlayerFrame {
  x: number;
  z: number;
  rot_y: number;
  coins: number;
  inventory: string[];
  inventory_labels: string[];
  reputation: number;
  side_quest_coins_earned: number;
  moving: boolean;
  sprinting?: boolean;
  navigation_target: string | null;
}

export interface AgentFrame {
  id: string;
  name: string;
  color: string;
  x: number;
  z: number;
  rot_y: number;
  anim: string;
  state: string;
  status_badge: string;
  affinity: number;
  energy: number;
  bubble_text: string;
  point_target_pos: { x: number; z: number; ttl: number } | null;
  inventory: string[];
}

export interface QuestFrame {
  quest_id: string;
  title: string;
  description: string;
  steps?: string[];
  reward_coins: number;
  accepted: boolean;
  stage: number;
  completed: boolean;
  track: "mainline" | "side";
  c1_archetype?: string;
  goal_hint_unlocked?: boolean;
}

export interface StarbookPost {
  id: string;
  author: string;
  author_name: string;
  time: string;
  location: string;
  location_label: string;
  text: string;
}

export interface WorldTick {
  companion?: { agent_id: string; destination: string; remaining_ticks: number; waiting: boolean } | null;
  type: "world_tick";
  tick: number;
  seed: number;
  condition: string;
  game_time: GameTime;
  player: PlayerFrame;
  agents: AgentFrame[];
  quests: QuestFrame[];
  side_quests: QuestFrame[];
  active_quest: string | null;
  live_dispatches: Array<Record<string, unknown>>;
  events: Array<{ tick: number; time: string; text: string }>;
  starbook_feed: StarbookPost[];
  dialogue_target: string | null;
}

export interface RetrievedMemory {
  id: string;
  text: string;
  score: number;
  source: string;
  bm25: number;
  cosine: number;
  retention: number;
  cooldown: number;
  rank: number;
}

export interface InspectorDebug {
  mode: string;
  provider?: string;
  retrieved_memories: RetrievedMemory[];
  blocked_memories: Array<{ id: string; reason: string; text: string }>;
  memories_considered?: number;
  scratchpad: Record<string, unknown>;
  scratchpad_applied?: Record<string, string>;
  followup_prompted?: boolean;
  followup_delivered?: boolean;
  decision_gate: {
    version?: string;
    decision?: string;
    net_score?: number;
    allow_privileged_actions?: boolean;
    verified_item?: string | null;
    reason?: string;
    formula?: string;
  };
  blocked_action?: { action: string; target: string; reason: string } | null;
  latency_ms?: number;
  tokens_used?: number;
  status?: string;
}

export interface ChatReply {
  agent_id: string;
  name: string;
  speech: string;
  emotion: string;
  action: string;
  target: string;
  inspector_debug: InspectorDebug;
}

export interface MapLandmark {
  id: string;
  name: string;
  x: number;
  z: number;
  gx: number;
  gz: number;
  width: number;
  height: number;
  approach: [number, number];
  seats: Array<{ x: number; z: number; rot_y: number }>;
}

export interface MapPayload {
  width: number;
  height: number;
  cell_size: number;
  spawn: [number, number];
  grid: number[][];
  landmarks: MapLandmark[];
}

export interface RoundtableVote {
  agent_id: string;
  name: string;
  model_approve: boolean;
  approve: boolean;
  violated_constraint: string;
  knew_incident: boolean;
  reason: string;
}

export interface PlanChoice {
  spot_id: string;
  budget_tier: string;
  activity_id: string;
  spot_label?: string;
  budget_label?: string;
  activity_label?: string;
}

export interface BoardSnapshot {
  draft_plan?: PlanChoice | null;
  eliminated_spots: Record<string, string>;
  discovered_constraints: {
    max_budget?: number | null;
    min_quality?: number | null;
    must_tags?: string[];
    required_any?: string[][];
    forbid_tags?: string[];
  };
}

export interface BoardHistory extends BoardSnapshot {
  snapshots?: Array<BoardSnapshot & { turn: number }>;
}

export interface TravelMenu {
  spots: Array<{ id: string; label: string }>;
  budgets: Array<{ id: string; label: string }>;
  activities: Array<{ id: string; label: string }>;
}

export interface RoundtableResult {
  blackboard_history?: BoardHistory | null;
  topic_id: string;
  moderator_mode: string;
  turns: Array<{ turn: number; speaker: string; role_type: string; speech: string }>;
  final_plan: PlanChoice & {
    spot_label: string;
    budget_label: string;
    activity_label: string;
    per_person_cost: number;
    tags: string[];
  };
  votes: RoundtableVote[];
  metrics: Record<string, unknown>;
}

export interface RuntimeInfo {
  provider: string;
  model: string;
  condition: string;
  seed: number;
  slot: string | null;
  persistent: boolean;
  budget: Record<string, number>;
  shop: Record<string, { label: string; price: number }>;
  characters: Record<string, { name: string; color: string; title: string; world_tag: string; tier: string }>;
}
