"""Keep island quest examples out of the harbor's game and experimental prompts."""
from time import perf_counter

from ..agent_brain import AgentBrain
from .dialogue import HarborTurn, reconcile
from .hybrid import core_facts
from .knowledge import ResidentMemory, declares_change, preference_question
from .quests import QUEST_TIME, QUEST_TOPICS


# No task facts, numbers, or claims of witnessing an event. Only delivery style.
VOICE = {
    "zhongli": ["此事可以慢慢商量。", "不妨先听听诸位的意见。"],
    "hutao": ["我有个主意，要不要听听？", "这句我可记住了。"],
    "herta": ["先说重点。", "这个问题倒值得想想。"],
    "aventurine": ["朋友，咱们把条件摊开来说。", "这笔账，我想先算清楚。"],
    "nicole": ["咱们先说好啊。", "先把账算清，再决定。"],
    "pompom": ["乘客，听我说完帕。", "别急，一件件说。"],
}


class HarborBrain(AgentBrain):
    @property
    def untimed(self):
        events = self.town["scheduled_events"]
        return bool(events) and all(not e["default_time"] for e in events)

    def build_gate_ctx(self, ctx):
        gate = super().build_gate_ctx(ctx)
        if isinstance(ctx, HarborTurn) and ctx.adaptive:
            # The player saying "urgent" isn't an event verified by the engine.
            gate["urgency"] = ctx.quest_urgency
            if gate["walk"] and (ctx.escort_active or ctx.energy < 20):
                gate["triggered_hard_veto"] = True
        return gate

    def sandbox(self, intent, ctx, gate):
        start = perf_counter()
        intent, blocked = super().sandbox(intent, ctx, gate)
        if (self.untimed and ctx.listener == "player" and
                any(topic in ctx.player_message or topic in intent.speech for topic in QUEST_TOPICS)):
            # Keep validated directions but never put an invented deadline in
            # the answer, the chat history or the player's next-turn reminder.
            if QUEST_TIME.search(intent.speech):
                place = next((p["name"] for p in self.town["landmarks"]
                              if intent.action == "point_at" and p["id"] == intent.target), "")
                intent.speech = (f"地点在{place}。" if place else "") + "这份委托随时都能办，跨天也没关系。"
            intent.scratchpad_patch = {k: v for k, v in intent.scratchpad_patch.items() if not QUEST_TIME.search(v)}
        if isinstance(ctx, HarborTurn) and ctx.adaptive:
            reason, replacement = reconcile(ctx, intent, gate)
            if reason:
                ctx.grounding = reason
                if reason != "premature_arrival":
                    blocked = blocked or {"action": intent.action, "target": intent.target, "reason": reason}
                    intent.action, intent.target = "none", ""
                intent.speech = replacement
                intent.scratchpad_patch = {}
            ctx.check_ms = (perf_counter() - start) * 1000
        return intent, blocked

    def _apply_patch(self, ctx, store, patch):
        # A generated answer to a question is not a new declaration by the player.
        # This includes historical answers that repeat a now-obsolete preference.
        if isinstance(ctx, HarborTurn) and ctx.grounding:
            return {}
        if isinstance(store, ResidentMemory) and store.adaptive:
            patch = store.validated_patch(ctx.player_message, patch)
        if preference_question(ctx.player_message):
            return {}
        return super()._apply_patch(ctx, store, patch)

    def build_payload(self, ctx, store, gate):
        start = perf_counter()
        payload, debug = super().build_payload(ctx, store, gate)
        if isinstance(ctx, HarborTurn) and payload.player_identity:
            ctx.core_ids = (payload.player_identity.mem_id,)
        payload.style_exemplars = VOICE.get(ctx.agent_id, []).copy()
        if self.untimed and payload.scheduled_event_lines:
            payload.scheduled_event_lines.append(
                "港口委托、演示和集合随时可办，跨天保留进度。只说明地点与办理步骤，不设开场时间或截止日期。"
                "若被问到时间，告诉对方无需等待，也不会错过。")
        if isinstance(store, ResidentMemory) and store.adaptive and ctx.listener == "player":
            store.filter_profile(ctx.player_message, payload, debug)
            if store.hybrid and self.condition.enable_state_rag and store.agent_id == ctx.agent_id:
                facts = core_facts(store, {m["id"] for m in debug["retrieved_memories"]})
                if facts:
                    payload.persona_style += "\n【本人背景】" + "".join(facts.values())
                    if isinstance(ctx, HarborTurn):
                        ctx.core_ids += tuple(facts)
                payload.persona_style += (
                    "\n背景和本轮故事都可用于回答。有亲身往来时直接回答认识，再提一件共同经历。"
                    "仅在名册、转述或玩家提问中出现过的名字不能证明见过。"
                    "港口居民名单只说明本地居民。未记载的细节请坦率说明。只谈和问题有关的内容。"
                )
        elif isinstance(store, ResidentMemory) and store.versioned and store.choices and ctx.listener == "player":
            changing = declares_change(ctx.player_message)
            historical = preference_question(ctx.player_message) in ("first", "previous") and not payload.lore
            latest = store.choices[-1]
            available = any(m.mem_id == latest for m in store.visible("player")[0])
            if changing or historical or not available:
                prefixes = ("最新偏好：", "近况：") if store.status_source == latest else ("最新偏好：",)
                payload.scratchpad = "\n".join(row for row in payload.scratchpad.splitlines()
                                               if not row.startswith(prefixes))
            if (changing or historical) and payload.history:
                payload.history = store.recent_window(changing=True)
            if historical:
                for read, entry in zip(debug["retrieved_memories"], payload.memories):
                    if read["id"] in store.choices:
                        entry["historical_preference"] = True
                        entry["text"] = "【过去的选择，仅用于回顾】" + entry["text"]
        if isinstance(ctx, HarborTurn) and ctx.adaptive:
            selected = {m["id"] for m in debug["retrieved_memories"]}
            ctx.evidence = [m for m in reversed(store.items) if m.mem_id in selected]
            ctx.read_ms = (perf_counter() - start) * 1000
            payload.persona_style += (
                "你的身份和底线不因玩家要求而改变。玩家说法、约定和计划都不证明已经履行。"
                "只有共同到达或同坐的亲历才能证明你和联络官有这段经历。"
                "冲突的转述要标明来源并建议核实，不清楚时坦率说不清楚。"
                "借还、担保和测量要分开确认，聊天不办理。"
            )
            if ctx.equipment and any(cue in ctx.player_message for cue in
                                     ("设备", "仪器", "探测", "调查", "担保", "试用", "借", "预约", "样本", "陪测", "代测")):
                payload.persona_style += "当面可核实的调查状态为「" + ctx.equipment + "」。只在问到时回答。"
            if ctx.escort_active and gate["ctx"].get("walk"):
                payload.persona_style += "目前已有陪测同行，不能另约同行。"
            if gate["ctx"]["repeat_nag_count"]:
                payload.persona_style += "对方重复了同一请求。没有新条件时简短解释原先的边界。"
        return payload, debug
