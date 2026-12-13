"""Tolerant topic matching.

Used to decide whether a reply actually brought up a remembered topic. A model paraphrases
("上回你提到想按时喝到合适的茶" for "我能不能按时喝到合适的茶"), so exact prefix matching would
under-count real follow-ups. Pure string maths, no model and no engine imports, so the
independent checker can use the same rule.
"""
from __future__ import annotations

import re

CJK = re.compile(r"[\u4e00-\u9fff]")
STOPWORDS = {"我能", "能不", "不能", "你的", "我的", "的时", "时候", "这件", "件事", "一下"}
DEFAULT_THRESHOLD = 0.45


def bigrams(text: str) -> set[str]:
    chars = CJK.findall(text)
    return {chars[i] + chars[i + 1] for i in range(len(chars) - 1)} - STOPWORDS


def topic_overlap(topic: str, speech: str) -> float:
    wanted = bigrams(topic)
    if not wanted:
        return 1.0 if topic.strip() and topic.strip() in speech else 0.0
    return len(wanted & bigrams(speech)) / len(wanted)


def mentions_topic(topic: str, speech: str, threshold: float = DEFAULT_THRESHOLD) -> bool:
    if not topic:
        return False
    if topic in speech:
        return True
    return topic_overlap(topic, speech) >= threshold
