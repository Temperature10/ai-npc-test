"""Resolve a personal conversation to a chapter in the speaker's own character card."""
from __future__ import annotations

import re
from dataclasses import dataclass

from . import world_data
from .textmatch import bigrams, topic_overlap


@dataclass(frozen=True)
class LoreTurn:
    chapter: str
    ending: str = ""
    detail: bool = False
    direct_answer: str = ""

    def scripted_reply(self, question: str, memory_text: str) -> str:
        if self.direct_answer:
            return self.direct_answer
        if self.ending or not self.detail:
            return self.ending or memory_text
        asked = bigrams(question)
        sentences = re.findall(r"[^。！？]+[。！？]?", memory_text)
        matches = [line for line in sentences if asked & bigrams(line)]
        return max(matches, key=lambda line: len(asked & bigrams(line)), default=memory_text)


CONTINUE = re.compile(
    r"(?:嗯|那|再|那再)?(?:你|他|她)?(?:后来|然后|之后|接下来)(?:呢|怎么样了?|发生了什么)?"
    r"|(?:请|你)?(?:继续|接着|接下去)(?:说|讲|聊)?(?:吧|呢)?|还有呢|再讲讲"
)
DEMONSTRATIVE = re.compile(r"[这那](?:顶|朵|件|位|枚|块|段)([\u4e00-\u9fff])")
IMPLICIT_DETAIL = re.compile(r"(?:那|这)?(?:是)?谁(?:送|留|传|给|种|做|取|起|教)(?:给?你)?的?[呀吗呢啊]?")
TOWN_CUES = ("怎么走", "往哪走", "带我去", "指个路", "签到", "改期", "改到", "集合地点",
             "几点", "怀表", "探测仪", "失物", "奇物展", "谁捡", "谁拾")
PLAYER_CUES = ("记住我", "我改主意", "我的偏好", "我以前喜欢", "请保密", "替我保密")
TELL_STORY = ("往事", "故事", "你的过去", "你的经历", "你的来历", "从前", "小时候", "身世")
INTRODUCE = ("你是谁", "你是什么人", "自我介绍", "介绍一下你")


def spoken_text(message: str, name: str) -> str:
    text = message.strip().strip("，。！？!?~～ ")
    return re.sub(r"^" + re.escape(name) + r"[，,、！!：:\s]+", "", text).strip("，。！？!?~～ ")


PLAYER_IDENTITY = re.compile(
    r"(?:请问|那)?(?:(?:你(?:还)?(?:记不记得|知不知道|记得|知道)|你说)?"
    r"(?:我(?:到底|究竟)?(?:是谁|是什么人|是什么身份|叫(?:什么|啥)(?:名字)?)|我的?(?:身份|名字|本名|真名)(?:是|叫)?(?:什么|啥))"
    r"|(?:你|您)?(?:还)?(?:认识|认得|记得|认不认识|记不记得|认不认得|认得出)我"
    r"|(?:你|您)(?:还)?(?:记得|知道)我的?(?:名字|本名|真名|身份))"
    r"(?:了)?(?:呀|啊|呢|吗|嘛|么|吧)?"
)
PLAYER_REST = re.compile(
    r"(?:我(?:现在|今天|这会儿)?(?:有点儿?|好|太|很|真)?(?:困|累)(?:了|啦)?"
    r"|我(?:现在|今天)?(?:想|要|准备|打算)(?:先)?(?:去|找个地方)?"
    r"(?:睡(?:觉|一觉|一?会儿?)|休息(?:一下|一?会儿?)?|歇(?:歇|脚|一下|一?会儿?)|打个盹))"
    r"(?:了|啦|吧|呀|啊)?"
)


def player_topic(question: str) -> str:
    if PLAYER_IDENTITY.fullmatch(question):
        return "identity"
    if PLAYER_REST.fullmatch(question):
        return "rest"
    return ""


def stated_player_name(message: str) -> str:
    """Extract an explicit introduction, keeping the speaker and the nickname distinct."""
    for clause in re.findall(r"[^，,。！？!?；;\n]+[？?]?", message):
        clause = clause.strip()
        if clause.endswith(("?", "？", "吗", "呢", "么", "嘛")) or PLAYER_IDENTITY.fullmatch(clause):
            continue
        match = re.fullmatch(
            r"(?:你)?(?:以后|平时)?(?:你)?(?:可以|就|请)?"
            r"(我叫|我的名字是|我的昵称是|叫我|喊我|称呼我|我是)"
            r"[「“\"]?([\w·-]{1,24}?)[」”\"]?(?:就好|就行|即可)?(?:了|吧)?", clause)
        if match:
            verb, name = match.groups()
            if name.startswith(("谁", "什么", "不是")):
                continue
            if verb == "我叫" and name.startswith(("你", "您", "他", "她")):
                continue
            if verb == "我是" and (name.startswith(("来", "想", "要", "在", "有点", "个"))
                                  or name.endswith(("的", "了"))):
                continue
            return name
    return ""


def is_affection(message: str, name: str) -> bool:
    text = spoken_text(message, name)
    return bool(re.fullmatch(r"(?:其实)?我(?:真的?|很|好|非常|特别|有点)?(?:喜欢|爱)(?:上了)?(?:你|您)[了呀啊呢哦啦]*", text))


def is_greeting(question: str) -> bool:
    if question in ("早上好", "你好", "您好", "你好呀", "你好啊", "嗨", "嗨呀", "哈喽", "晚上好", "下午好",
                    "你在吗", "你还在吗", "在不在", "今天见面", "见面了", "好久不见", "在吗", "打个招呼"):
        return True
    return bool(re.fullmatch(r"(?:今天|我们|咱们)?(?:又|终于|可算)?(?:碰面|见面|见到你)(?:啦|了|了呢|了呀)?", question))


def relationship_subject(question: str) -> str:
    match = re.fullmatch(r"(?:请问)?(?:你|您)(?:认不认识|认识|知不知道|知道)([\w·・•]{1,12}?)(?:这个人)?(?:吗|么|嘛|吧|呀|啊)?", question)
    return match[1].translate(str.maketrans("", "", "·・•")) if match else ""


def is_continuation(message: str) -> bool:
    return CONTINUE.fullmatch(message.strip().strip("，。！？!?~～ ")) is not None


def _asks_about_town(question: str, town: dict | None = None) -> bool:
    town = world_data.briefing() if town is None else town
    if any(cue in question for cue in TOWN_CUES):
        return True
    if any(event["title"] in question for event in town["scheduled_events"]):
        return True
    # "工坊在哪里" names a town destination; "你的家乡在哪里" asks about the character.
    if any(word in question for word in ("在哪", "哪里", "哪儿", "去哪", "怎么去", "往哪", "位置", "还在", "举办", "办吗")):
        if any(alias in question for place in town["landmarks"] for alias in (place["name"], *place["keywords"])):
            return True
    return (any(word in question for word in ("活动", "演示", "沙龙", "留影", "品茗会"))
            and any(word in question for word in ("哪", "今天", "下午", "那场", "开场", "举办", "办吗")))


def select_chapter(card: dict, message: str, previous: str | None,
                   history: list[dict] | None = None, *, town: dict | None = None) -> LoreTurn | None:
    persona = card["persona_core"]
    chapters = persona.get("lore_index", {})
    question = spoken_text(message, card["name"])
    if not chapters or not question or question == card["name"]:
        return None
    if _asks_about_town(question, town) or question.startswith(PLAYER_CUES):
        return None
    # Only an explicitly recorded relationship licenses a personal introduction.
    subject = relationship_subject(question)
    if subject:
        for key, chapter in chapters.items():
            if subject in chapter.get("self_names", ()):
                return LoreTurn(key)
            answer = chapter.get("contacts", {}).get(subject)
            if answer:
                return LoreTurn(key, direct_answer="认识。" + answer)
        if "认识" in question:
            return None
    if previous in chapters and question.startswith(("你们", "那你们", "你和她", "你和他", "你俩")):
        contacts = chapters[previous].get("contacts", {})
        for turn in reversed(history or []):
            if turn["role"] != "user":
                continue
            person = relationship_subject(spoken_text(turn["content"], card["name"]))
            if person not in contacts:
                continue
            if any(cue in question for cue in ("一起做", "做过什么", "合作", "一起研究")):
                return LoreTurn(previous, direct_answer=contacts[person])
            if any(cue in question for cue in ("怎么认识", "怎么遇见", "第一次见", "初次见", "什么时候认识")):
                return LoreTurn(previous, direct_answer="要说第一次见面的经过，我记不清了。")
            break
    if question.startswith(("我的", "我喜欢", "我不喜欢", "我小时候")) and "你" not in question:
        return None
    if any(other["name"] + "的" in question for other in world_data.characters().values()
           if other["id"] != card["id"]):
        return None
    # Prefer the most specific authored alias, e.g. "孤儿院的孩子" before "孤儿院".
    texts = persona["lore_memories"]
    matches = {}
    for key, chapter in chapters.items():
        specificity = max((len(topic) for topic in chapter["topics"] if topic in question), default=0)
        if specificity:
            matches[key] = (specificity, topic_overlap(question, texts[int(key)]), key == previous)
    if matches:
        key = max(matches, key=matches.get)
        return LoreTurn(key, detail=key == previous)
    if previous in chapters:
        if is_continuation(question):
            following = chapters[previous].get("next")
            if following in chapters:
                return LoreTurn(following)
            return LoreTurn(previous, persona["lore_ending"])
        text = texts[int(previous)]
        referent = DEMONSTRATIVE.search(question)
        if (referent and referent[1] in text) or IMPLICIT_DETAIL.fullmatch(question):
            return LoreTurn(previous, detail=True)
        if question.startswith(("当时", "它", "他", "她", "是你自己")) and bigrams(question) & bigrams(text):
            return LoreTurn(previous, detail=True)
    if any(word in question for word in INTRODUCE):
        return LoreTurn(next(iter(chapters)))
    if any(word in question for word in TELL_STORY):
        return LoreTurn(persona["lore_start"])
    return None
