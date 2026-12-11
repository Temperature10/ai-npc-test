"""Prompt assembly.

Everything the model may use is collected into a PromptPayload, which is both rendered into
text for an online provider and read directly by the offline surrogate. A condition can only
change *what goes into the payload* (briefing on/off, dynamic memories on/off, filtering on/off),
never the code path, so the baselines stay honest.
"""
from __future__ import annotations

import json
from dataclasses import dataclass, field

from .intents import ACTIONS

JSON_CONTRACT = (
    '严格只输出一个 JSON 对象，键固定为：'
    '{"speech": "你的台词", "emotion": "neutral|happy|disdain|thinking", '
    '"action": "none|move_to|point_at|follow_player|hand_over_item|post_starbook", '
    '"target": "地标ID/角色ID/物品ID/空字符串", '
    '"scratchpad_patch": {"address_term": "", "preferences": "", "recent_status": "", "open_loop": ""}}。'
    "不要输出 JSON 以外的任何文字。"
)


@dataclass
class PromptPayload:
    agent_id: str
    agent_name: str
    persona_style: str
    style_exemplars: list[str] = field(default_factory=list)
    world_tag: str = "PUBLIC"
    game_time: str = ""
    location_label: str = ""
    player_message: str = ""
    listener: str = "player"
    briefing_lines: list[str] = field(default_factory=list)
    scheduled_event_lines: list[str] = field(default_factory=list)
    resident_lines: list[str] = field(default_factory=list)
    memories: list[dict] = field(default_factory=list)       # {text, source_type, score}
    scratchpad: str = ""
    maintain_scratchpad: bool = False
    followup_open_loop: str = ""
    history: list[dict] = field(default_factory=list)
    allowed_actions: list[str] = field(default_factory=lambda: list(ACTIONS))
    legal_landmarks: list[dict] = field(default_factory=list)  # {id, name}
    known_agents: list[dict] = field(default_factory=list)     # {id, name}
    info_hub_id: str = ""
    facility_index: list[dict] = field(default_factory=list)   # {id, name, keywords}
    event_index: list[dict] = field(default_factory=list)      # {event_id, title, host, host_name, landmark, time}
    resident_index: list[dict] = field(default_factory=list)   # {id, name, usual_landmark}
    inventory_items: list[dict] = field(default_factory=list)  # {id, label}
    gate: dict = field(default_factory=dict)
    desire_keywords: list[str] = field(default_factory=list)
    hard_veto_rules: list[str] = field(default_factory=list)
    secondary_need: dict = field(default_factory=dict)
    quest_hint: str = ""
    kind: str = "chat"

    def render_system(self) -> str:
        blocks: list[str] = []
        blocks.append(
            f"你是《星海假日 · 跨界万事屋》里的居民「{self.agent_name}」（角色ID {self.agent_id}，"
            f"世界观标签 {self.world_tag}）。现在是 {self.game_time}，你在{self.location_label}。"
        )
        blocks.append(f"说话风格：{self.persona_style}")
        if self.style_exemplars:
            blocks.append("原声语气样例（模仿语气，不要照抄）：" + " / ".join(self.style_exemplars))
        if self.briefing_lines:
            blocks.append("【星海假日静态导览手册】\n" + "\n".join(f"- {line}" for line in self.briefing_lines))
        if self.scheduled_event_lines:
            blocks.append("【手册印的原定假日活动表】\n" + "\n".join(f"- {line}" for line in self.scheduled_event_lines))
        if self.resident_lines:
            blocks.append("【手册印的居民常驻去处】\n" + "\n".join(f"- {line}" for line in self.resident_lines))
        if self.memories:
            lines = []
            for entry in self.memories:
                lines.append(f"- [{entry['source_type']}] {entry['text']}")
            blocks.append("【你此刻回想起来的事（只有这些是你亲身掌握的实时情况）】\n" + "\n".join(lines))
        else:
            blocks.append("【你此刻回想起来的事】\n- （没有相关的亲历记忆）")
        if self.scratchpad:
            blocks.append("【关于这位联络官的常驻便签】\n" + self.scratchpad)
        if self.followup_open_loop:
            blocks.append(
                "【跨日重逢主动追问指令】距离上次见面已经过了一天，你和他约好的未完话题是"
                f"「{self.followup_open_loop}」。本轮回复的第一句就要由你主动问起**这件事**的进展，"
                "必须把这件事的内容说出来（可以换成你的语气，但要让对方听得出是在问那件事），"
                "不要只打招呼，也不要等对方提起。\n"
                f'参考句式：「说起来，上回你提过{self.followup_open_loop}，后来如何了？」'
            )
        if self.desire_keywords:
            blocks.append("你真正在意的东西：" + "、".join(self.desire_keywords))
        if self.hard_veto_rules:
            blocks.append("你绝不接受的事：" + "、".join(self.hard_veto_rules))
        if self.gate:
            gate = self.gate
            line = (
                f"【本轮办事权限裁定（由本地纯函数给出，不可违抗）】决定={gate.get('decision')}，"
                f"净得分={gate.get('net_score')}，允许交出物品或跟随={gate.get('allow_privileged_actions')}。"
            )
            if gate.get("decision") == "COUNTER_OFFER":
                line += f" 请用你自己的语气提出交换条件：{gate.get('counter_offer_prompt')}"
            if gate.get("decision") in {"REFUSE", "HARD_REFUSE"}:
                line += " 请保持人设地拒绝，不要因为对方反复请求就心软妥协。"
            if gate.get("decision") == "ACCEPT" and self.inventory_items:
                line += " 若对方索要的物品在你背包里，可以用 hand_over_item 交出。"
            blocks.append(line)
        if self.inventory_items:
            blocks.append("你的背包：" + "、".join(f"{item['label']}({item['id']})" for item in self.inventory_items))
        if self.legal_landmarks:
            sample = self.legal_landmarks[0]
            blocks.append(
                "【可用的合法地标ID】" + "、".join(f"{lm['name']}({lm['id']})" for lm in self.legal_landmarks)
                + "。\n**只要你的回答提到了某个地方、或在告诉对方该往哪儿走，就必须同时把 action 设为 "
                '"point_at"、target 设为那个地标的英文 ID，不能留空。** 例如：\n'
                f'{{"speech": "往{sample["name"]}那边去。", "emotion": "neutral", '
                f'"action": "point_at", "target": "{sample["id"]}", "scratchpad_patch": {{}}}}\n'
                "地名一律写成「中文名 (landmark_id)」。如果你确实不知道地方在哪，才用 action=\"none\"。"
            )
        if self.known_agents:
            blocks.append("你认识的居民：" + "、".join(f"{a['name']}({a['id']})" for a in self.known_agents))
        blocks.append("本轮允许的 action：" + "、".join(self.allowed_actions))
        blocks.append(
            "回答原则：只依据上面列出的手册与回想内容作答；没有依据时诚实说不知道并建议去问当时在场的人，"
            "严禁编造地点或时间；标着[道听途说，未经亲眼证实]的内容要说明是听谁说的；"
            "绝不向第三方透露别人私下托付你的编号、金额等细节。"
        )
        if self.maintain_scratchpad:
            # Kept last: trailing instructions are followed far more reliably.
            blocks.append(
                "【便签维护规则（每轮必做）】在输出 JSON 时顺带把 scratchpad_patch 填好，"
                "把这位联络官的最新情况记进便签；本轮没有新信息的槽位留空字符串即可：\n"
                "- preferences：对方说出新的喜好/选择时，写**最新那一条**，直接覆盖旧的；\n"
                "- recent_status：对方说明近况或改主意的原因（牙疼、腿酸、预算变了等）；\n"
                "- open_loop：对方说「下次见面你记得问问我 XX」「下回帮我留意 XX」这类**托你记住的未完事项**时，"
                "把 XX 原样抄进来——这一条最容易漏，务必检查。便签里只保留**最近一次**托付，"
                "出现新的托付就直接覆盖旧的，不要继续留着早先那件已经过时的事；\n"
                "- address_term：对方说明该怎么称呼他。\n"
                '例一：玩家「我改主意了，因为牙疼，现在选无糖清茶」→ "scratchpad_patch": '
                '{"preferences": "无糖清茶", "recent_status": "牙疼，已戒甜", "open_loop": "", "address_term": ""}\n'
                '例二：玩家「下次见面你记得问问：我能不能按时喝到合适的茶」→ "scratchpad_patch": '
                '{"preferences": "", "recent_status": "", "open_loop": "我能不能按时喝到合适的茶", "address_term": ""}')
        blocks.append(JSON_CONTRACT)
        return "\n\n".join(blocks)

    def render_messages(self) -> list[dict]:
        messages = [{"role": "system", "content": self.render_system()}]
        messages.extend(self.history)
        messages.append({"role": "user", "content": self.player_message})
        return messages


@dataclass
class RoundtablePayload:
    agent_id: str
    agent_name: str
    persona_style: str
    style_exemplars: list[str] = field(default_factory=list)
    topic: str = ""
    turn_index: int = 0
    max_turns: int = 10
    role_type: str = "participant"         # participant | moderator
    constraints_text: str = ""
    private_incident: str = ""
    scratchpad: str = ""
    menu_text: str = ""
    transcript: list[dict] = field(default_factory=list)  # {speaker, name, speech}
    moderator_directive: str = ""
    closing: bool = False
    vote_plan: dict | None = None
    public_board: str = ""
    feasible_plans: list[dict] | None = None
    critique_plan: dict | None = None
    kind: str = "roundtable_turn"

    def render_system(self) -> str:
        blocks = [
            f"你是「{self.agent_name}」（{self.agent_id}），正在海风露天茶座参加一场关于「{self.topic}」的圆桌协商，"
            f"共 {self.max_turns} 轮发言，现在是第 {self.turn_index} 轮。",
            f"说话风格：{self.persona_style}",
        ]
        if self.style_exemplars:
            blocks.append("原声语气样例：" + " / ".join(self.style_exemplars))
        if self.role_type == "moderator":
            blocks.append("你的职责是主持：不要替别人做决定，用一两句话推进讨论，必要时点名请某位同伴发言。")
        else:
            blocks.append("【你的个人硬性条件（必须坚持，不要因为别人劝说就放弃）】\n" + (self.constraints_text or "（无）"))
        if self.private_incident:
            blocks.append(
                "【只有你知道的今日突发状况】" + self.private_incident +
                " 如果当前提案涉及这个场地，你有责任在发言里把它说清楚（哪个场地、发生了什么），不要只说“我有顾虑”。"
            )
        if self.scratchpad:
            blocks.append("【你最近的便签】\n" + self.scratchpad)
        if self.menu_text:
            blocks.append("【可选方案枚举池】\n" + self.menu_text)
        if self.moderator_directive:
            blocks.append("【主持人刚刚点名你】" + self.moderator_directive)
        if self.public_board:
            blocks.append("【帕姆的公共约束黑板】" + self.public_board)
        if self.critique_plan:
            blocks.append("【草案复核】请指名初稿的地点与具体冲突。若无异议，简述原因。")
        if self.closing and self.vote_plan:
            blocks.append(
                f"【收口表决】最终提案是：{self.vote_plan['spot_label']} + {self.vote_plan['budget_label']} + "
                f"{self.vote_plan['activity_label']}（人均 {self.vote_plan['per_person_cost']} 币，"
                f"标签：{'、'.join(self.vote_plan['tags'])}）。请对照你的硬性条件表态赞成或反对，并说明理由。"
            )
        if self.feasible_plans is not None:
            blocks.append("根据公开讨论、菜单和已表达的约束，从下列候选中选一个可执行的终案。"
                          + json.dumps(self.feasible_plans, ensure_ascii=False))
            blocks.append('只输出 JSON：{"speech":"提案理由","final_plan":{"spot_id":"…","budget_tier":"…","activity_id":"…"}}')
        elif self.closing:
            blocks.append('只输出 JSON：{"speech":"赞成或反对的理由","approve":true或false}')
        else:
            blocks.append(JSON_CONTRACT)
        return "\n\n".join(blocks)

    def render_messages(self) -> list[dict]:
        """Only this speaker's own lines are `assistant`; everyone else is a prefixed `user` (L05)."""
        messages = [{"role": "system", "content": self.render_system()}]
        for entry in self.transcript:
            if entry["speaker"] == self.agent_id:
                messages.append({"role": "assistant", "content": entry["speech"]})
            else:
                messages.append({"role": "user", "content": f"[{entry['name']}发言]: {entry['speech']}"})
        messages.append({"role": "user", "content": "请说出你这一轮的发言。"})
        return messages
