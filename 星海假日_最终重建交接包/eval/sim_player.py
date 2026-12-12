"""The simulated player.

Two rules make the C1 numbers trustworthy:
  * it never reads `ground_truth` - it only follows the `point_at` targets the NPC actually
    returned and the sandbox actually approved;
  * it moves with the same backend A* the real client uses, and walking costs ticks but no
    dialogue turns (L01).
"""
from __future__ import annotations

from dataclasses import dataclass, field

from backend.config import INTERACT_RANGE
from backend.geometry import distance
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
        if distance(self.world.player.pos, agent.pos) <= INTERACT_RANGE:
            return True
        self.world.navigate_player(agent_id=agent_id)
        for _ in range(MAX_WALK_TICKS):
            if not self.world.player.path:
                break
            self.world.step()
            self.walk_ticks += 1
        return distance(self.world.player.pos, agent.pos) <= INTERACT_RANGE

    def ask(self, agent_id: str, message: str, **kwargs) -> dict:
        agent = self.world.agents[agent_id]
        if distance(self.world.player.pos, agent.pos) > INTERACT_RANGE:
            error = {"type": "interaction_error", "target": agent_id, "error": "out_of_range"}
            self.transcript.append(error)
            return error
        reply = self.world.chat(agent_id, message, enforce_range=True, **kwargs)
        self.world.end_chat(agent_id)
        self.turns_used += 1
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
            "agent_position": [round(agent.x, 2), round(agent.z, 2)],
            "tick": self.world.tick,
        }
        self.transcript.append(entry)
        return entry

    def follow_pointer(self, target: str) -> dict:
        """Follow whatever the NPC pointed at - including a wrong venue."""
        if target in self.world.map.landmarks:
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
        origin = self.world.player.pos
        residents = self.world.nearby_agents(origin, radius)
        residents.sort(key=lambda agent: (distance(origin, agent.pos), agent.id))
        return [agent.id for agent in residents if agent.id != "bangboo"]
