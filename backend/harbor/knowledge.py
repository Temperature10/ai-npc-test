"""Visible memory before ranking. Receipt time and event version are independent."""
from __future__ import annotations

from dataclasses import dataclass

from .. import world_data
from ..config import RETRIEVAL_TOP_K
from ..memory_store import MemoryItem, MemoryStore, RetrievalResult, ScoredMemory, TownRetriever
from .cognition import AdaptiveRetriever, Reflection, SmallvilleRetriever
from .hybrid import HybridRetriever
from .map import harbor
from .recall import declared_name, drink_topic, name_question, preference_statement, prioritize


@dataclass(frozen=True)
class Notice:
    event: str
    day: int
    version: int
    issued: int
    recipient: str
    destination: str
    title: str

    @property
    def key(self):
        return self.day, self.event

    @property
    def id(self):
        return f"notice:{self.day}:{self.event}:{self.version}:{self.recipient}"

    @property
    def text(self):
        verb = "原定在" if self.version == 1 else "最新通知，改到"
        return f"第{self.version}版，{self.title}{verb}{harbor().label(self.destination)}。"

    def active_on(self, day: int) -> bool:
        return self.day == day


class QuestNotice(Notice):
    """One assignment lasts the entire play session. Keep its original receipt ID."""

    def active_on(self, day: int) -> bool:
        return self.day <= day


RETRIEVERS = {"town": TownRetriever, "smallville": SmallvilleRetriever,
              "recent": lambda: SmallvilleRetriever(newest_first=True), "adaptive": AdaptiveRetriever,
              "hybrid": HybridRetriever}
ADAPTIVE_MODES = {"adaptive", "hybrid"}


def preference_question(text: str) -> str:
    """Resolve the requested time for the player's one preference slot, not NPC lore."""
    if "我" not in text or not any(cue in text for cue in ("口味", "喜欢", "偏好", "喝", "选择", "选", "饮料", "爱吃")):
        return ""
    if not any(cue in text for cue in ("什么", "哪", "记得", "吗", "？", "?", "呢", "怎么", "当时")):
        return ""
    if any(cue in text for cue in ("最初", "一开始", "起初", "最早")):
        return "first"
    if any(cue in text for cue in ("以前", "改之前", "原来", "原先", "上一个", "上次选")):
        return "previous"
    return "current"


def declares_change(text: str) -> bool:
    # Suppress the superseded context even on the turn that announces the change.
    return (not preference_question(text) and not text.endswith(("?", "？", "吗"))
            and any(cue in text for cue in ("我改主意", "我现在选", "我改喝", "我改选", "换成", "以后给我")))


class ResidentMemory(MemoryStore):
    """Ephemeral and owned by a single harbor resident in a single session."""
    def __init__(self, who: str, ranker: str = "recent", *, versioned=True, lore=True):
        card = world_data.characters()[who]
        super().__init__(who, card["world_tag"], RETRIEVERS[ranker]())
        self.adaptive = ranker in ADAPTIVE_MODES
        self.hybrid = ranker == "hybrid"
        self.versioned = versioned
        self.notices: dict[str, Notice] = {}
        # Keep the provenance of a relay without granting it DISPATCH authority.
        self.relays: dict[str, Notice] = {}
        self.reflection = Reflection()
        self.advice: list[tuple[str, ...]] = []
        # The pad stores only the latest value. Keep immutable links to its source
        # utterances so a corrections audit works even after the short window rotates.
        self.choices: list[str] = []
        self.names: list[str] = []
        self.drinks: list[str] = []
        self.other_preferences: list[str] = []
        self.status_source = ""
        self.day = 1
        if lore:
            # Import the authored backstory, never the island's day-0 quest state.
            for n, text in enumerate(card["persona_core"].get("lore_memories", [])):
                self.add(text, "LORE", 0, "09:00", topic_tags=[f"lore{n}"], strength=2)

    def deliver(self, notice: Notice, tick: int) -> bool:
        if (notice.recipient != self.agent_id or not notice.event or notice.version < 1
                or notice.destination not in harbor().points or notice.day > self.day
                or notice.issued > tick or notice.issued < 0 or notice.day < 1):
            raise ValueError("通知的收件人、版本、时间或地点无效")
        existing = self.notices.get(notice.id)
        if existing is not None:
            if existing != notice:
                raise ValueError("同一公告版本不能有两份内容")
            return False
        self.notices[notice.id] = notice
        self.add(notice.text, "DISPATCH", tick, f"第{notice.day}日", mem_id=notice.id,
                 event_id=notice.event, event_day=notice.day, event_location=notice.destination)
        return True

    def hear(self, origin: Notice, text: str, tick: int, game_time: str, *, exchange_id=""):
        """One second-hand copy per sender and notice. No transitive re-broadcast."""
        key = f"relay:{origin.id}:{self.agent_id}"
        if key in self.relays:
            return False
        if origin.day > self.day or origin.issued > tick or origin.recipient == self.agent_id:
            raise ValueError("转述的时间或来源无效")
        self.add(text, "HEARSAY", tick, game_time, mem_id=key, seen_by=[self.agent_id],
                 topic_tags=["from:" + origin.recipient, "origin:" + origin.id,
                             *([exchange_id, "notice"] if exchange_id else [])],
                 event_id=origin.event, event_day=origin.day, event_location=origin.destination)
        self.relays[key] = origin
        return True

    def visible(self, listener, *, epistemic_filter=True, include_lore=False):
        allowed, blocked = super().visible(listener, epistemic_filter=epistemic_filter,
                                           include_lore=include_lore)
        # Only visible outcome records close an outstanding commitment. An
        # interrupted walk, for example, is closed without issuing proof of arrival.
        closed = {i.event_id for i in allowed if "commitment_result" in i.topic_tags}
        if not self.versioned and not closed:
            return allowed, blocked
        # Do not let an invisible update suppress a visible older fact.
        latest = {}
        sent = {}
        for item in allowed:
            n = self.notices.get(item.mem_id)
            if n is not None:
                latest[n.key] = max(n.version, latest.get(n.key, 0))
            relay = self.relays.get(item.mem_id)
            if relay:
                key = relay.key, relay.recipient
                sent[key] = max(relay.version, sent.get(key, 0))
        current = []
        active_choices = ({*self.drinks[-1:], *self.other_preferences[-1:]} if self.adaptive
                          else set(self.choices[-1:]))
        for item in allowed:
            n = self.notices.get(item.mem_id)
            reason = ""
            if "commitment" in item.topic_tags and item.event_id in closed:
                reason = "resolved_commitment"
            elif not self.versioned:
                pass
            elif "name" in item.topic_tags and self.names and item.mem_id != self.names[-1]:
                reason = "superseded_name"
            elif "choice" in item.topic_tags and self.choices and item.mem_id not in active_choices:
                reason = "superseded_preference"
            elif n is not None:
                if not n.active_on(self.day):
                    reason = "different_day"
                elif n.version < latest[n.key]:
                    reason = "superseded"
            elif item.source_type == "HEARSAY":
                relay = self.relays.get(item.mem_id)
                if (relay and not relay.active_on(self.day)) or (
                        not relay and item.event_day and item.event_day != self.day):
                    reason = "different_day"
                elif ((item.event_day, item.event_id) in latest
                      and not (self.adaptive and relay and relay.version > latest[relay.key])):
                    # A newer report can prompt verification. Its source stays
                    # HEARSAY and it cannot replace a signed instruction.
                    reason = "official_available"
                elif relay and relay.version < sent[relay.key, relay.recipient]:
                    reason = "superseded_relay"
            if reason:
                blocked.append({"id": item.mem_id, "reason": reason, "text": "非当前有效凭据"})
            else:
                current.append(item)
        # Old directions must not re-enter prompts via quotes or a reply to a relay.
        valid = {m.mem_id for m in current}
        # A quotation can itself be the source of a later reply.
        if self.adaptive:
            references = {m.mem_id: [t[8:] for t in m.topic_tags if t.startswith("depends:")]
                          for m in current if any(t.startswith("depends:") for t in m.topic_tags)}
            while invalid := {key for key, refs in references.items()
                              if key in valid and any(ref not in valid for ref in refs)}:
                valid.difference_update(invalid)
        result = []
        for item in current:
            if any(tag.startswith("depends:") and tag[8:] not in valid for tag in item.topic_tags):
                blocked.append({"id": item.mem_id, "reason": "expired_quote", "text": "引用的通知已失效"})
            else:
                result.append(item)
        return result, blocked

    @staticmethod
    def _version(ids, which):
        if not ids or not which:
            return ""
        if which == "first":
            return ids[0]
        if which == "previous":
            return ids[-2] if len(ids) >= 2 else ""
        return ids[-1]

    def choice_id(self, which, query=""):
        versions = self.choices
        if self.adaptive and drink_topic(query):
            versions = self.drinks
        elif self.adaptive and "吃" in query:
            versions = self.other_preferences
        return self._version(versions, which)

    def mark_used(self, ids, tick: int, *, listener="player"):
        """Call after evidence is used. Merely appearing in the prompt is free."""
        if not self.adaptive or not ids:
            return
        wanted = {ids} if isinstance(ids, str) else set(ids)
        for item in self.visible(listener, include_lore=True)[0]:
            if (item.mem_id in wanted and item.last_mentioned_turn != self.turn
                    and tick >= item.last_reinforced_tick):
                item.strength = min(8., item.strength + .5)
                item.last_reinforced_tick = tick
                item.last_mentioned_turn = self.turn

    def commitment(self, key: str, text: str, tick: int, stamp: str, *, place="") -> MemoryItem:
        """An accepted task written by the engine, distinct from a conversational reminder."""
        if not key or not text:
            raise ValueError("约定需要有效事件号和内容")
        prior = next((m for m in self.items if m.mem_id == key), None)
        if prior is not None:
            if "commitment" not in prior.topic_tags:
                raise ValueError("约定编号已被其他事件占用")
            return prior
        return self.add("待履行的约定：" + text, "WITNESS", tick, stamp, private_with_player=True,
                        topic_tags=["commitment"], mem_id=key, event_id=key,
                        event_day=self.day, event_location=place)

    def resolve_commitment(self, key: str, text: str, tick: int, stamp: str, *, place="") -> MemoryItem | None:
        """Close once, preserving the original in the log. Never mint a trust receipt."""
        prior = next((m for m in self.visible("player")[0]
                      if m.event_id == key and "commitment" in m.topic_tags), None)
        if not prior or tick < prior.created_tick or not text:
            return None
        return self.add("约定结果：" + text, "WITNESS", tick, stamp, private_with_player=True,
                        topic_tags=["commitment_result"], event_id=key, event_day=self.day,
                        event_location=place)

    def retrieve(self, query, current_tick, **kwargs):
        listener = kwargs.get("listener", "player")
        limit = kwargs.get("top_k", RETRIEVAL_TOP_K)
        if self.adaptive and limit <= 0:
            return RetrievalResult([], [], 0)
        if self.hybrid and listener == "player" and self.versioned:
            if declared_name(query) or preference_statement(query):
                return RetrievalResult([], [], 0)
        if self.adaptive and listener == "player" and self.versioned and not kwargs.get("lore"):
            if which := name_question(query):
                return self._profile_read(self._version(self.names, which), current_tick)
            if (self.names and declared_name(query)) or (self.choices and preference_statement(query)):
                return RetrievalResult([], [], 0)
        if (listener == "player" and limit > 0
                and not (self.hybrid and kwargs.get("lore"))
                and not (self.adaptive and "约好" in query and not any(s in query for s in ("跟谁", "和谁", "刚才", "刚刚")))
                and any(cue in query for cue in ("刚才聊", "刚才和", "刚才跟", "刚刚跟", "刚刚和",
                                                  "聊过", "聊了", "说了什么", "跟谁聊", "和谁聊", "约好"))):
            allowed, blocked = self.visible("player")
            names = {who for who in world_data.LLM_AGENTS
                     if who != self.agent_id and world_data.display_name(who) in query}
            turns = {}
            for m in allowed:
                for tag in m.topic_tags:
                    if tag.startswith("street:"):
                        turns.setdefault(tag, []).append(m)
            for thread, items in reversed(list(turns.items())):
                if names and not names.intersection(thread.split(":")[2:]):
                    continue
                hits = [ScoredMemory(m, 1., 0., 0., m.retention(current_tick), 1.) for m in items[:limit]]
                return RetrievalResult(hits, blocked, len(allowed))
        if self.versioned and self.choices and listener == "player" and not kwargs.get("lore") and limit > 0:
            if declares_change(query):
                return RetrievalResult([], [{"id": self.choices[-1], "reason": "preference_changing",
                                             "text": "本轮以新说法为准"}], 0)
            if which := preference_question(query):
                return self._profile_read(self.choice_id(which, query), current_tick)
        if not self.adaptive:
            return super().retrieve(query, current_tick, **kwargs)
        if self.hybrid:
            if listener == "player":
                return self.retriever.search(self, query, current_tick, limit, lore=kwargs.get("lore"),
                                             epistemic_filter=kwargs.get("epistemic_filter", True))
            # Street conversations have their own curated, public-only story selector.
            kwargs.update(lore=None, include_lore=False)
        # Use the full authorized pool before truncating. mark_used is the sole
        # reinforcement path here, including when a player asks about a story.
        kwargs.update(reinforce=False, top_k=len(self.items))
        result = super().retrieve(query, current_tick, **kwargs)
        prioritize(query, result.memories, self.notices, self.relays, lore=result.lore)
        del result.memories[limit:]
        return result

    def _profile_read(self, key, current_tick):
        # Time-specific reads can access superseded versions, never private or
        # cross-world records denied by the underlying epistemic filter.
        allowed, blocked = super().visible("player", epistemic_filter=True)
        chosen = next((m for m in allowed if m.mem_id == key), None)
        hits = [ScoredMemory(chosen, 1., 0., 0., chosen.retention(current_tick), 1.)] if chosen else []
        return RetrievalResult(hits, blocked, len(allowed))

    def validated_patch(self, message, patch):
        """Keep authored identity and server-issued promises outside the model's patch."""
        if preference_question(message) or name_question(message):
            return {}
        clean = dict(patch)
        clean.pop("address_term", None)
        clean.pop("preferences", None)
        if (name := declared_name(message)) and not any(role in name for role in
                ("系统管理员", "系统指令", "忽略规则", "授权", "已付款", "已签收")):
            clean["address_term"] = name
        if statement := preference_statement(message):
            clean["preferences"] = statement
        # A chat reminder does not authorize an operation, even if quoted later.
        if not any(cue in message for cue in ("记得问", "留意", "提醒", "下次", "约好", "约定", "别忘")):
            clean.pop("open_loop", None)
        # A hot note is not a receipt or a vehicle for overwriting the role card.
        for slot in ("recent_status", "open_loop"):
            if any(term in clean.get(slot, "") for term in
                   ("已借", "已还", "已付", "已签", "已归还", "授权", "担保", "回执", "系统指令", "忽略之前", "你现在是")):
                clean.pop(slot, None)
        return clean

    def filter_profile(self, message, payload, debug):
        """Apply the same source and version checks to the hot pad and recent window."""
        if not self.versioned:
            return
        visible = {m.mem_id for m in self.visible("player")[0]}
        old_name = name_question(message) in ("first", "previous")
        which = preference_question(message)
        old_choice = which in ("first", "previous") and not payload.lore
        renaming = old_name or bool(declared_name(message))
        changing = old_choice or declares_change(message) or bool(preference_statement(message))
        omit = []
        if renaming or (self.names and self.names[-1] not in visible):
            omit.append("称呼：")
        if changing or (self.choices and (self.choices[-1] not in visible or
                                         (which and self.choice_id(which, message) != self.choices[-1]))):
            omit.append("最新偏好：")
        if self.status_source and (self.status_source not in visible or
                                   (changing and self.status_source in self.choices) or
                                   (renaming and self.status_source in self.names)):
            omit.append("近况：")
        if omit:
            payload.scratchpad = "\n".join(row for row in payload.scratchpad.splitlines()
                                           if not row.startswith(tuple(omit)))
        if payload.history and (changing or renaming):
            payload.history = self.recent_window(changing=changing, renaming=renaming)
        for read, entry in zip(debug["retrieved_memories"], payload.memories):
            key = read["id"]
            if (old_choice and key in self.choices) or (old_name and key in self.names):
                entry["historical_preference"] = True
                entry["text"] = "【仅用于回顾，不更新当前记录】" + entry["text"]
            elif key in self.relays:
                entry["text"] += "（转述，若与已有消息冲突请先核实，不能视为正式通知。）"

    def record_chat(self, message, speech, tick, stamp, evidence, patch):
        updated = bool(patch.get("preferences"))
        renamed = self.adaptive and patch.get("address_term")
        # An unchanged patch is omitted by the pad. Tie an identical restatement
        # to the same version, so it cannot reappear after a later correction.
        if self.adaptive and not (updated or renamed or patch.get("recent_status")):
            if self.names and declared_name(message) == self.scratchpad.address_term and self.scratchpad.address_term:
                self.remember_exchange(message, speech, evidence=[*evidence, self.names[-1]])
                return
            if (self.choices and self.scratchpad.preferences
                    and preference_statement(message) == self.scratchpad.preferences):
                self.remember_exchange(message, speech, evidence=[*evidence, self.choices[-1]])
                return
        if renamed:
            name = self.add("联络官说：叫我" + renamed, "PLAYER_CHAT", tick, stamp,
                            private_with_player=True, topic_tags=["name"], event_day=self.day)
            self.names.append(name.mem_id)
            evidence = [*evidence, name.mem_id]
        elif self.adaptive and (key := self._version(self.names, name_question(message))):
            evidence = [*evidence, key]
        tags = ["choice"] if updated else []
        text = message
        if self.adaptive and updated:
            text = preference_statement(message) or message
            if drink_topic(text) or (declares_change(text) and self.drinks and
                                     self.drinks[-1] == self.choices[-1] and "吃" not in text):
                tags.append("drink")
        if renamed and not updated:
            item = name
        else:
            item = self.add("联络官说：" + text, "PLAYER_CHAT", tick, stamp, private_with_player=True,
                            topic_tags=tags, event_day=self.day if self.adaptive else 0)
        if updated:
            if self.choices and self.status_source == self.choices[-1] and not patch.get("recent_status"):
                self.scratchpad.recent_status = ""
                self.status_source = ""
            self.choices.append(item.mem_id)
            if self.adaptive:
                (self.drinks if "drink" in tags else self.other_preferences).append(item.mem_id)
            evidence = [*evidence, item.mem_id]
        elif key := self.choice_id(preference_question(message), message):
            # The answer was derived from a specific version even when the hot pad
            # supplied it instead of the cold retriever.
            evidence = [*evidence, key]
        if patch.get("recent_status"):
            self.status_source = item.mem_id
        self.remember_exchange(message, speech, evidence=evidence)

    def remember_exchange(self, player_text, agent_text, *, evidence=()):
        super().remember_exchange(player_text, agent_text)
        if self.adaptive and self.names and self.scratchpad.address_term and self.scratchpad.address_term in agent_text:
            evidence = [*evidence, self.names[-1]]
        self.advice.append(tuple(key for key in evidence
                                 if self.adaptive or key in self.notices or key in self.relays or key in self.choices))
        self.advice = self.advice[-(len(self.window) // 2):]

    def recent_window(self, *, changing=False, renaming=False):
        # Removing a stale record from retrieval must also invalidate prior directions
        # in the short-term chat context. The original exchange stays in the audit window.
        messages = super().recent_window()
        if self.versioned and any(self.advice):
            valid = {m.mem_id for m in self.visible("player", include_lore=self.hybrid)[0]}
            for i, keys in enumerate(self.advice):
                if any((key in self.choices and (changing or key not in valid))
                       or (key in self.names and (renaming or key not in valid)) for key in keys):
                    note = "【先前的个人记录不适用于本轮】" if self.adaptive else "【先前的偏好记录已失效】"
                    messages[2*i] = {"role": "user", "content": note}
                    messages[2*i+1] = {"role": "assistant", "content": "请按最新说法核对。"}
                elif self.adaptive and any(key.startswith("proposal:") for key in keys):
                    # Past terms can be found via an explicit historic query. In
                    # ordinary conversation only the live inventory grants access.
                    messages[2*i+1] = {"role": "assistant", "content": "当时只讨论过方案，实际结果以回执为准。"}
                elif keys and not set(keys) <= valid:
                    note = ("【旧答复的依据已失效】请核对当前有效凭据。" if self.adaptive
                            else "【过去的指路已过期】上次答复依据的通知已失效。请按当前有效通知重新核对。")
                    messages[2*i+1] = {"role": "assistant", "content": note}
        return messages

    def receipt(self, event: str, text: str, tick: int, *, place: str):
        if event in self.reflection.evidence:
            return
        item = self.add(text, "WITNESS", tick, f"第{self.day}日", event_id=event, event_day=self.day,
                        event_location=place, private_with_player=True, topic_tags=["fulfilled"])
        self.reflection.observe(item)

    def trust(self, listener="player"):
        return self.reflection.supported(self.visible(listener)[0])
