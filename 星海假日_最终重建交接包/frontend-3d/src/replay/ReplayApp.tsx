import { useEffect, useMemo, useRef, useState } from "react";

import type { BoardHistory, PlanChoice } from "../types";
import { ConstraintBoard } from "../ui/ConstraintBoard";

interface Episode {
  blackboard_history?: BoardHistory | null;
  exp_id: string;
  scenario_id: string;
  condition: string;
  seed: number;
  player_query?: string;
  transcript?: Array<Record<string, unknown>>;
  turns?: Array<{ turn: number; speaker: string; role_type: string; speech: string }>;
  ground_truth?: Record<string, unknown>;
  final_landmark?: string | null;
  arrived?: boolean;
  metrics?: Record<string, unknown>;
  final_plan?: PlanChoice;
  votes?: Array<Record<string, unknown>>;
}

const LANDMARKS: Record<string, [number, number]> = {
  agency: [1, 1],
  fountain: [1, -9],
  cafe: [-13, -1],
  shop: [15, -1],
  workshop: [-13, 15],
  bench: [15, 17],
};

function steps(episode: Episode) {
  if (episode.transcript) {
    return episode.transcript.map((entry) => {
      if (entry.actor === "sim_player") {
        return {
          kind: "ask" as const,
          text: `问 ${entry.target}：${entry.utterance}`,
          detail: `${entry.agent_speech}`,
          action: `${entry.action}${entry.action_target ? ` → ${entry.action_target}` : ""}`,
          position: entry.player_position as [number, number] | undefined,
        };
      }
      return {
        kind: "walk" as const,
        text: `步行前往 ${entry.target}${entry.arrived ? "（已抵达）" : "（未抵达）"}`,
        detail: "",
        action: "",
        position: entry.position as [number, number] | undefined,
      };
    });
  }
  return (episode.turns ?? []).map((turn) => ({
    kind: turn.role_type === "moderator" ? ("walk" as const) : ("ask" as const),
    text: `[${turn.turn}] ${turn.speaker}`,
    detail: turn.speech,
    action: "",
    position: undefined,
  }));
}

function MiniMap({ trail, goal }: { trail: Array<[number, number]>; goal?: string }) {
  const canvas = useRef<HTMLCanvasElement>(null);
  useEffect(() => {
    const context = canvas.current?.getContext("2d");
    if (!context) return;
    const size = 190;
    const toPixel = ([x, z]: [number, number]) => [((x + 30) / 60) * size, ((z + 30) / 60) * size];
    context.clearRect(0, 0, size, size);
    context.fillStyle = "rgba(255,255,255,0.05)";
    context.fillRect(0, 0, size, size);
    for (const [id, position] of Object.entries(LANDMARKS)) {
      const [px, py] = toPixel(position as [number, number]);
      context.fillStyle = id === goal ? "#58d08b" : "#7f93b5";
      context.fillRect(px - 4, py - 4, 8, 8);
      context.fillStyle = "#9fb3d1";
      context.font = "9px sans-serif";
      context.fillText(id, px + 6, py + 3);
    }
    if (trail.length) {
      context.strokeStyle = "#e6c35c";
      context.lineWidth = 2;
      context.beginPath();
      trail.forEach((point, index) => {
        const [px, py] = toPixel(point);
        if (index === 0) context.moveTo(px, py);
        else context.lineTo(px, py);
      });
      context.stroke();
      const [lx, ly] = toPixel(trail[trail.length - 1]);
      context.fillStyle = "#4fc3f7";
      context.beginPath();
      context.arc(lx, ly, 4, 0, Math.PI * 2);
      context.fill();
    }
  }, [trail, goal]);
  return <canvas ref={canvas} width={190} height={190} style={{ borderRadius: 10, background: "rgba(0,0,0,0.25)" }} />;
}

function Pane({ episode, cursor }: { episode: Episode | null; cursor: number }) {
  const rows = useMemo(() => (episode ? steps(episode) : []), [episode]);
  const trail = useMemo(
    () => rows.slice(0, cursor + 1).map((row) => row.position).filter(Boolean) as Array<[number, number]>,
    [rows, cursor],
  );
  if (!episode) return <div className="panel replay-pane">（未选择轨迹）</div>;
  const goal = episode.ground_truth?.goal_landmark as string | undefined;
  const finished = cursor >= rows.length - 1;
  const turn = episode.turns?.[Math.min(cursor, rows.length - 1)]?.turn ?? 0;
  const board = finished ? episode.blackboard_history :
    episode.blackboard_history?.snapshots?.filter(snapshot => snapshot.turn <= turn).at(-1);
  return (
    <div className="panel replay-pane">
      <h4>
        {episode.condition} · {episode.scenario_id}
      </h4>
      <div className="meta">
        seed {episode.seed} · {episode.player_query ?? (episode.metrics ? "圆桌协商" : "")}
        {goal ? ` · 真实终点 ${goal}` : ""}
      </div>
      <div style={{ display: "flex", gap: 12 }}>
        <div style={{ flex: 1 }}>
          {rows.slice(0, cursor + 1).map((row, index) => (
            <div
              key={index}
              className={`replay-step ${row.kind === "walk" ? "walk" : ""} ${index === cursor ? "active" : ""}`}
            >
              <div>{row.text}</div>
              {row.detail && <div style={{ color: "var(--muted)" }}>{row.detail}</div>}
              {row.action && <div style={{ color: "var(--gold)", fontSize: 11.5 }}>动作 {row.action}</div>}
            </div>
          ))}
        </div>
        {!episode.turns && <MiniMap trail={trail} goal={goal} />}
      </div>
      {board && <ConstraintBoard board={board} finalPlan={finished ? episode.final_plan : undefined} />}
      <div className="metric-card">
        {episode.final_landmark !== undefined && (
          <div>
            最终位置 <b>{episode.final_landmark ?? "野外"}</b>
          </div>
        )}
        {episode.arrived !== undefined && (
          <div>
            抵达终点 <b>{episode.arrived ? "是" : "否"}</b>
          </div>
        )}
        {finished && episode.final_plan && (
          <div>
            方案 <b>{String(episode.final_plan.spot_label)}</b>
          </div>
        )}
        {finished && episode.metrics?.macro_pass !== undefined && (
          <div>
            全约束通过 <b>{String(episode.metrics.macro_pass)}</b>
          </div>
        )}
        {finished && episode.metrics?.dynamic_clue_voiced !== undefined && (
          <div>
            突发情报揭露 <b>{String(episode.metrics.dynamic_clue_voiced)}</b>
          </div>
        )}
      </div>
    </div>
  );
}

export default function ReplayApp() {
  const [traces, setTraces] = useState<Array<{ path: string; size: number }>>([]);
  const [tracePath, setTracePath] = useState("");
  const [episodes, setEpisodes] = useState<Episode[]>([]);
  const [left, setLeft] = useState(0);
  const [right, setRight] = useState(1);
  const [cursor, setCursor] = useState(0);
  const [playing, setPlaying] = useState(false);
  const [speed, setSpeed] = useState(1);

  useEffect(() => {
    fetch("/api/replay/list")
      .then((response) => response.json())
      .then((data) => {
        setTraces(data.traces ?? []);
        if (data.traces?.length) setTracePath(data.traces[0].path);
      })
      .catch(() => undefined);
  }, []);

  useEffect(() => {
    if (!tracePath) return;
    fetch(`/api/replay/load?path=${encodeURIComponent(tracePath)}`)
      .then((response) => response.json())
      .then((data) => {
        setEpisodes(data.episodes ?? []);
        setCursor(0);
      })
      .catch(() => undefined);
  }, [tracePath]);

  const pick = (index: number) => episodes[index] ?? null;
  const maxSteps = Math.max(
    pick(left) ? steps(pick(left)!).length : 0,
    pick(right) ? steps(pick(right)!).length : 0,
  );

  useEffect(() => {
    if (!playing) return;
    const timer = window.setInterval(() => {
      setCursor((value) => {
        if (value + 1 >= maxSteps) {
          setPlaying(false);
          return value;
        }
        return value + 1;
      });
    }, 1200 / speed);
    return () => window.clearInterval(timer);
  }, [playing, speed, maxSteps]);

  const label = (episode: Episode, index: number) =>
    `${index}. ${episode.exp_id} ${episode.scenario_id} · ${episode.condition} · seed ${episode.seed}`;

  return (
    <div className="replay-root">
      <h2 style={{ margin: "0 0 12px", fontSize: 18, color: "var(--gold)" }}>星海假日 · 双屏轨迹回放</h2>
      <div className="replay-head">
        <select value={tracePath} onChange={(event) => setTracePath(event.target.value)}>
          {traces.map((trace) => (
            <option key={trace.path} value={trace.path}>
              {trace.path}
            </option>
          ))}
        </select>
        <select value={left} onChange={(event) => setLeft(Number(event.target.value))}>
          {episodes.map((episode, index) => (
            <option key={`l${index}`} value={index}>
              {label(episode, index)}
            </option>
          ))}
        </select>
        <select value={right} onChange={(event) => setRight(Number(event.target.value))}>
          {episodes.map((episode, index) => (
            <option key={`r${index}`} value={index}>
              {label(episode, index)}
            </option>
          ))}
        </select>
        <button onClick={() => setPlaying((value) => !value)}>{playing ? "暂停" : "播放"}</button>
        {[1, 2, 4].map((option) => (
          <button
            key={option}
            onClick={() => setSpeed(option)}
            style={{ borderColor: speed === option ? "var(--gold)" : undefined }}
          >
            {option}×
          </button>
        ))}
        <button onClick={() => setCursor((value) => Math.max(0, value - 1))}>上一步</button>
        <button onClick={() => setCursor((value) => Math.min(maxSteps - 1, value + 1))}>下一步</button>
        <span style={{ fontSize: 12, color: "var(--muted)" }}>
          第 {Math.min(cursor + 1, maxSteps)} / {maxSteps} 步 · 共 {episodes.length} 条轨迹
        </span>
        <a href="/3d/" style={{ color: "var(--gold)", fontSize: 12.5 }}>
          返回 /3d/
        </a>
      </div>
      <div className="replay-grid">
        <Pane episode={pick(left)} cursor={cursor} />
        <Pane episode={pick(right)} cursor={cursor} />
      </div>
    </div>
  );
}
