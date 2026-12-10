"""The simulated player.

Two rules make the C1 numbers trustworthy:
  * it never reads `ground_truth` - it only follows the `point_at` targets the NPC actually
    returned and the sandbox actually approved;
  * it moves with the same backend A* the real client uses, and walking costs ticks but no
    dialogue turns (L01).
"""
from __future__ import annotations

from dataclasses import dataclass, field

from backend.geometry import load_map
from backend.world_engine import WorldEngine

ARRIVAL_RANGE = 2.5
MAX_WALK_TICKS = 900


def distance_to_landmark(world: WorldEngine, landmark_id: str) -> float:
    """Distance to the landmark's interaction zone: its approach cell, or the edge of its
    footprint. This is the same zone the game client uses to show the `F` check-in prompt."""
    landmark = world.map.landmarks[landmark_id]
    px, pz = world.player.pos
    cells = [world.map.grid_to_world(gx, gz) for gx, gz in landmark.cells]
    edge = min(((px - cx) ** 2 + (pz - cz) ** 2) ** 0.5 for cx, cz in cells) - world.map.cell_size / 2
    ax, az = world.map.approach_world(landmark_id)
    approach = ((px - ax) ** 2 + (pz - az) ** 2) ** 0.5
    return max(0.0, min(edge, approach))


@dataclass
class SimPlayer:
    world: WorldEngine
    max_turns: int = 4
    turns_used: int = 0
    walk_ticks: int = 0
    transcript: list[dict] = field(default_factory=list)
    visited: list[str] = field(default_factory=list)

    def place_at(self, landmark_id: str) -> None:
        x, z = self.world.map.approach_world(landmark_id)
        self.world.teleport_player(x, z)
        self.visited.append(landmark_id)

    def walk_to_landmark(self, landmark_id: str) -> bool:
        """Real A* walking, exactly as the human client would do it."""
        self.world.navigate_player(landmark_id=landmark_id)
        for _ in range(MAX_WALK_TICKS):
            if not self.world.player.path:
                break
            self.world.step()
            self.walk_ticks += 1
        arrived = distance_to_landmark(self.world, landmark_id) <= ARRIVAL_RANGE
        if arrived:
            self.visited.append(landmark_id)
        return arrived

    def walk_to_agent(self, agent_id: str) -> bool:
        agent = self.world.agents[agent_id]
        self.world.navigate_player(x=agent.x, z=agent.z)
        for _ in range(MAX_WALK_TICKS):
            if not self.world.player.path:
                break
            self.world.step()
            self.walk_ticks += 1
        return ((self.world.player.x - agent.x) ** 2 + (self.world.player.z - agent.z) ** 2) ** 0.5 <= 3.0

    def ask(self, agent_id: str, message: str, **kwargs) -> dict:
        self.turns_used += 1
        reply = self.world.chat(agent_id, message, enforce_range=False, **kwargs)
        self.world.end_chat(agent_id)
        entry = {
            "turn": self.turns_used,
            "actor": "sim_player",
            "target": agent_id,
            "utterance": message,
            "agent_speech": reply.get("speech", ""),
            "action": reply.get("action", "none"),
            "action_target": reply.get("target", ""),
            "blocked_action": (reply.get("inspector_debug") or {}).get("blocked_action"),
            "retrieved_memories": (reply.get("inspector_debug") or {}).get("retrieved_memories", []),
            "blocked_memories": (reply.get("inspector_debug") or {}).get("blocked_memories", []),
            "scratchpad": (reply.get("inspector_debug") or {}).get("scratchpad", {}),
            "decision_gate": (reply.get("inspector_debug") or {}).get("decision_gate", {}),
            "latency_ms": (reply.get("inspector_debug") or {}).get("latency_ms", 0.0),
            "tokens_used": (reply.get("inspector_debug") or {}).get("tokens_used", 0),
            "player_position": [round(self.world.player.x, 2), round(self.world.player.z, 2)],
            "tick": self.world.tick,
        }
        self.transcript.append(entry)
        return entry

    def follow_pointer(self, target: str) -> dict:
        """Follow whatever the NPC pointed at - including a wrong venue."""
        town = load_map()
        if target in town.landmarks:
            arrived = self.walk_to_landmark(target)
            record = {"type": "walk", "target": target, "arrived": arrived,
                      "position": [round(self.world.player.x, 2), round(self.world.player.z, 2)]}
        elif target in self.world.agents:
            arrived = self.walk_to_agent(target)
            record = {"type": "walk_agent", "target": target, "arrived": arrived,
                      "position": [round(self.world.player.x, 2), round(self.world.player.z, 2)]}
        else:
            record = {"type": "invalid_target", "target": target, "arrived": False}
        self.transcript.append(record)
        return record

    def agents_near(self, radius: float = 6.0) -> list[str]:
        return [
            agent.id for agent in self.world.agents.values()
            if agent.id != "bangboo"
            and ((agent.x - self.world.player.x) ** 2 + (agent.z - self.world.player.z) ** 2) ** 0.5 <= radius
        ]
