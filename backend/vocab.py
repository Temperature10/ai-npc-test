"""Shared Chinese cue words.

The willingness gate and the offline surrogate must agree on what counts as a request: if the
gate authorises a hand-over but the speaker never recognises the sentence as a request, the item
silently never changes hands.
"""
from __future__ import annotations

REQUEST_WORDS: tuple[str, ...] = (
    "借我", "借用", "借一", "给我用", "交给我", "能不能把", "让给我", "交出来",
    "拿来换", "来换", "帮我拿", "还给我", "能还给", "还我", "取回",
)
URGENT_WORDS: tuple[str, ...] = ("急", "马上", "来不及", "紧急", "赶时间")
NAG_WORDS: tuple[str, ...] = ("再考虑", "求你", "拜托", "就一次", "好不好嘛", "别这样", "我都问了")
