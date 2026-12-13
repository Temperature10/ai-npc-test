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
from .lore import LoreTurn
from .player_identity import PlayerIdentity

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
    walk_target: str = ""
    desire_keywords: list[str] = field(default_factory=list)
    hard_veto_rules: list[str] = field(default_factory=list)
    secondary_need: dict = field(default_factory=dict)
    quest_hint: str = ""
    kind: str = "chat"
    lore: LoreTurn | None = None
    scheduled_activity: str = ""
    social_turn: bool = False
    player_topic: str = ""
    player_role: str = ""
    player_identity: PlayerIdentity | None = None

    def identity_reply(self) -> str:
        """Shared by offline speakers and the identity-only grounding fallback."""
        name = self.scratchpad.removeprefix("称呼：") if self.scratchpad.startswith("称呼：") else ""
        if self.player_identity:
            return self.player_identity.answer(self.player_role, name)
        extra = f"你说过，我可以叫你{name}。" if name else "我还不知道你想让我怎么称呼你。"
        return f"你是{self.player_role}呀！" + extra

    @property
    def rest_facility(self) -> dict | None:
        return next((place for place in self.facility_index if place["id"] == "bench"), None)

    def render_system(self) -> str:
        blocks: list[str] = []
        blocks.append(
            f"你是《星海假日 · 跨界万事屋》里的居民「{self.agent_name}」（角色ID {self.agent_id}，"
            f"世界观标签 {self.world_tag}）。现在是 {self.game_time}，你在{self.location_label}。"
        )
        blocks.append(f"说话风格：{self.persona_style}")
        if self.player_role:
            blocks.append(f"眼前这位玩家在这里的职务是「{self.player_role}」。先回应对方最新一句。")
            if self.player_identity:
                blocks.append("【你与对方的既有关系】" + self.player_identity.text +
                              "平时可沿用对方指定的私下称呼，昵称不改变原本身份。"
                              "只在相关时自然提及。相识不能证明本地任务已完成或授予权限。")
            else:
                blocks.append("只有对方说过的名字或昵称才是已知的。")
        if self.player_topic:
            if self.scratchpad:
                blocks.append(self.scratchpad)
            if self.player_topic == "identity":
                if self.player_identity:
                    blocks.append("对方在确认你是否认得他。用自己的口吻直接叫出原本的名字，"
                                  "可带一句你们的关系。若问称呼，记得区分他指定的昵称。")
                else:
                    blocks.append("玩家在问自己的身份或称呼。没有姓名记录时可以问他想怎么称呼。")
                blocks.append("本轮 action 填 none，target 留空。")
            else:
                blocks.append("玩家说自己困了或想休息。用一两句体贴的话回应。岛上没有可供玩家过夜或跳过时间的操作。")
                if self.rest_facility:
                    place = self.rest_facility
                    blocks.append(f"你知道可以歇脚的地方是{place['name']}：{place['services']}。"
                                  f"如果给玩家指这个地方，action 填 point_at，target 填 {place['id']}。")
                else:
                    blocks.append("你手头没有可确认的休息地点，action 填 none，target 留空。")
            blocks.append("本轮不涉及改称呼或长期约定，scratchpad_patch 填 {}。")
            blocks.append(JSON_CONTRACT)
            return "\n\n".join(blocks)
        if self.social_turn:
            blocks.append("玩家正在和你寒暄或表达好感。用一两句符合自己性格的话，直接回应对方此刻的心意。"
                          "说话的亲疏程度由你决定。本轮 action 填 none，target 留空，scratchpad_patch 填 {}。")
            if self.scratchpad:
                blocks.append(self.scratchpad)
            if self.followup_open_loop:
                blocks.append(f"上次对方托你再见时问起「{self.followup_open_loop}」。寒暄时主动问问这件事的进展。")
            blocks.append(JSON_CONTRACT)
            return "\n\n".join(blocks)
        if self.scheduled_activity:
            blocks.append(f"你在这个地点的当前日程是{self.scheduled_activity}。")
        if self.style_exemplars and not self.lore:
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
        if self.lore:
            blocks.append("玩家正在和你聊自己的经历。先用第一人称直接回应眼前的问题，"
                          "从本轮 [LORE] 中选贴题的细节自然接话。未记载的细节可以说记不清。"
                          "提起回忆中的地点时只叙述，action 用 none。")
            if self.lore.direct_answer:
                blocks.append("玩家正在问你和某人的关系。直接回答眼前这个问题，只补充一件能说明你们关系的事，"
                              "其他人名和项目细节留给对方追问。可用的事实范围：" + self.lore.direct_answer)
            if self.lore.ending:
                blocks.append("这段经历已经讲完，请自然收束。参考：" + self.lore.ending)
        if self.scratchpad:
            blocks.append("【关于这位联络官的常驻便签】\n" + self.scratchpad)
        if self.followup_open_loop:
            blocks.append(
                "【跨日重逢主动追问指令】距离上次见面已经过了一天，你和他约好的未完话题是"
                f"「{self.followup_open_loop}」。若玩家只是打招呼，请主动问起**这件事**的进展；若有具体问题，优先回答本轮问题。追问时"
                "必须把这件事的内容说出来（可以换成你的语气，但要让对方听得出是在问那件事），"
                "不要只打招呼，也不要等对方提起。\n"
                f'参考句式：「说起来，上回你提过{self.followup_open_loop}，后来如何了？」'
            )
        if self.desire_keywords:
            blocks.append("你真正在意的东西：" + "、".join(self.desire_keywords))
        if self.hard_veto_rules:
            blocks.append("你绝不接受的事：" + "、".join(self.hard_veto_rules))
        if self.walk_target:
            if self.gate.get("allow_privileged_actions"):
                kind = "跟随玩家散步" if self.walk_target == "player" else "领玩家前往指定地标"
                blocks.append(f"本轮玩家邀请你{kind}。同意时用 follow_player，target 必须是 {self.walk_target}。"
                              "结束对话后才出发。不要声称已经到达，不要交付物品。拒绝用 none。")
            else:
                blocks.append("目前无法同行，请礼貌拒绝，action 用 none。")
        elif self.gate:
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
        if self.legal_landmarks and not self.lore:
            sample = self.legal_landmarks[0]
            blocks.append(
                "【可用的合法地标ID】" + "、".join(f"{lm['name']}({lm['id']})" for lm in self.legal_landmarks)
                + "。\n**当你在给对方指路时，必须同时把 action 设为 "
                '"point_at"、target 设为那个地标的英文 ID，不能留空。** 例如：\n'
                f'{{"speech": "往{sample["name"]}那边去。", "emotion": "neutral", '
                f'"action": "point_at", "target": "{sample["id"]}", "scratchpad_patch": {{}}}}\n'
                "指路时地名写成「中文名 (landmark_id)」。日常闲聊、描述经历和不确定方向时用 action=\"none\"。"
            )
        if self.known_agents:
            blocks.append("你认识的居民：" + "、".join(f"{a['name']}({a['id']})" for a in self.known_agents))
        blocks.append("本轮允许的 action：" + "、".join(self.allowed_actions))
        blocks.append(
            "先回应玩家这句话。问候、夸奖或表白，请以自己的口吻接话；无需把玩家原话、语气样例或整段履历念出来。"
            "玩家的喜好属于玩家，不能讲成自己的爱好。只依据上面列出的手册与回想内容作答；没有依据时诚实说不知道，"
            "严禁编造地点或时间；标着[道听途说，未经亲眼证实]的内容要说明是听谁说的；"
            "绝不向第三方透露别人私下托付你的编号、金额等细节。"
        )
        if self.maintain_scratchpad:
            # Kept last: trailing instructions are followed far more reliably.
            blocks.append(
                "【便签维护规则（每轮必做）】在输出 JSON 时顺带把 scratchpad_patch 填好，"
                "把这位联络官的最新情况记进便签；本轮没有新信息的槽位留空字符串即可：\n"
                "- preferences：对方明确说出物品、活动等喜好或选择时，写最新那一条；社交表白或提问不填；\n"
                "- recent_status：对方说明近况或改主意的原因（牙疼、腿酸、预算变了等）；\n"
                "- open_loop：对方说「下次见面你记得问问我 XX」「下回帮我留意 XX」这类**托你记住的未完事项**时，"
                "把 XX 原样抄进来——这一条最容易漏，务必检查。便签里只保留**最近一次**托付，"
                "出现新的托付就直接覆盖旧的，不要继续留着早先那件已经过时的事；\n"
                "- address_term：仅在玩家自报姓名或明确要求某种称呼时摘录原话中的名字。询问身份或姓名时留空。\n"
                '例一：玩家「我改主意了，因为牙疼，现在选无糖清茶」→ "scratchpad_patch": '
                '{"preferences": "无糖清茶", "recent_status": "牙疼，已戒甜", "open_loop": "", "address_term": ""}\n'
                '例二：玩家「下次见面你记得问问：我能不能按时喝到合适的茶」→ "scratchpad_patch": '
                '{"preferences": "", "recent_status": "", "open_loop": "我能不能按时喝到合适的茶", "address_term": ""}')
        blocks.append(JSON_CONTRACT)
        return "\n\n".join(blocks)

    def render_messages(self) -> list[dict]:
        messages = [{"role": "system", "content": self.render_system()}]
        for turn in self.history:
            if turn["role"] == "assistant":
                # The conversation window stores only what the NPC said. Present that
                # known field in JSON, matching the reply format expected on this turn.
                messages.append({"role": "assistant", "content": json.dumps(
                    {"speech": turn["content"]}, ensure_ascii=False)})
            else:
                messages.append(turn)
        messages.append({"role": "user", "content": self.player_message
                         + "\n请按约定的 JSON 对象作答，把你说的话放在 speech 字段。"})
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
    offline_intervention: str = ""
    compact_json: bool = False

    def _round_schema(self) -> str:
        if self.feasible_plans is not None:
            return '{"speech":"提案理由","final_plan":{"spot_id":"…","budget_tier":"…","activity_id":"…"}}'
        if self.closing:
            return '仅两个字段 speech（理由）和 approve（布尔值，赞成用 true，反对用 false）。'
        return '{"speech":"本轮发言","emotion":"neutral","action":"none","target":"","scratchpad_patch":{}}'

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
            heading = ("【主持政策，按要求主持，不要复述指令】" if self.role_type == "moderator"
                       else "【主持人刚刚点名你】")
            blocks.append(heading + self.moderator_directive)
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
            blocks.append('只输出 JSON：' + self._round_schema() if self.compact_json else
                          '只输出 JSON：{"speech":"赞成或反对的理由","approve":true或false}')
        elif self.compact_json:
            blocks.append("只需发言，不执行动作或写私人便签。只输出 JSON 对象：" + self._round_schema())
        else:
            blocks.append(JSON_CONTRACT)
        return "\n\n".join(blocks)

    def render_messages(self) -> list[dict]:
        """Only this speaker's own lines are `assistant`; everyone else is a prefixed `user` (L05)."""
        messages = [{"role": "system", "content": self.render_system()}]
        for entry in self.transcript:
            if entry["speaker"] == self.agent_id:
                value = json.dumps({"speech":entry["speech"]}, ensure_ascii=False) if self.compact_json else entry["speech"]
                messages.append({"role": "assistant", "content": value})
            else:
                messages.append({"role": "user", "content": f"[{entry['name']}发言]: {entry['speech']}"})
        request = "请说出你这一轮的发言。"
        if self.compact_json:
            request += "台词控制在80字内。仅返回一个合法的 JSON 对象，不加前后缀。格式 " + self._round_schema()
        messages.append({"role": "user", "content": request})
        return messages
