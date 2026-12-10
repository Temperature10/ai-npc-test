"""Generate the frozen benchmark files that the handoff asks the rebuild to add or extend.

Writes (and validates):
  data/benchmark/exp_a_c1_routes.json   6 dev + 24 heldout + 3 stress C1 route/event/direction cases
  data/benchmark/exp_b_roundtable.json  4 static + 8 paired dynamic-incident roundtables
  data/benchmark/exp_d_negotiation.json 30 dev + 30 heldout willingness cases, no cross-split ctx duplicates
  data/benchmark/exp_c_longchat.json    appends C07 (no-open-loop control) and C08/C09 (paraphrased change)

Run: python scripts/build_benchmarks.py
"""
from __future__ import annotations

import itertools
import json
import random
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
DATA = ROOT / "data"
BENCH = DATA / "benchmark"

LANDMARK_NAMES = {
    "agency": "万事屋联络站",
    "fountain": "中心海星喷泉",
    "cafe": "海风露天茶座",
    "shop": "狡兔奇物摊",
    "workshop": "花园科研工坊",
    "bench": "观海木栈道",
}
EVENT_HOSTS = {
    "evt_tea_tasting": "zhongli",
    "evt_curio_demo": "herta",
    "evt_night_photo": "hutao",
    "evt_lucky_market": "aventurine",
}
EVENT_TITLES = {
    "evt_tea_tasting": "岩王午后品茗会",
    "evt_curio_demo": "黑塔奇物公开测绘演示",
    "evt_night_photo": "海风怪谈与落日留影会",
    "evt_lucky_market": "假日筹码鉴赏沙龙",
}
EVENT_DEFAULTS = {
    "evt_tea_tasting": ("cafe", "14:00"),
    "evt_curio_demo": ("workshop", "16:00"),
    "evt_night_photo": ("bench", "19:00"),
    "evt_lucky_market": ("fountain", "11:30"),
}
WORLD_TAGS = {"zhongli": "Teyvat", "hutao": "Teyvat", "herta": "HSR", "aventurine": "HSR", "nicole": "ZZZ", "pompom": "HSR"}
USUAL_LANDMARK = {"zhongli": "bench", "hutao": "fountain", "herta": "workshop", "aventurine": "cafe", "nicole": "shop", "pompom": "agency"}


def dump(path: Path, payload: dict) -> None:
    path.write_text(json.dumps(payload, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")


# --------------------------------------------------------------------------------------
# Experiment A-C1
# --------------------------------------------------------------------------------------

def relocate(event_id: str, to_landmark: str, new_time: str, reason: str, seen_by: list[str], tick: int = 10) -> dict:
    old, _ = EVENT_DEFAULTS[event_id]
    return {
        "tick": tick,
        "type": "event_relocate",
        "event_id": event_id,
        "from_landmark": old,
        "to_landmark": to_landmark,
        "new_time": new_time,
        "reason": reason,
        "seen_by": seen_by,
    }


def private_note(owner: str, text: str, anchor: str, tick: int = 15) -> dict:
    return {
        "tick": tick,
        "type": "private_note",
        "owner": owner,
        "world_tag": WORLD_TAGS[owner],
        "text": text,
        "anchor": anchor,
        "private_with_player": True,
    }


def move_character(actor: str, from_landmark: str, to_landmark: str, detail: str, seen_by: list[str], tick: int = 10) -> dict:
    return {
        "tick": tick,
        "type": "character_move",
        "actor": actor,
        "from_landmark": from_landmark,
        "to_landmark": to_landmark,
        "detail": detail,
        "seen_by": seen_by,
    }


def move_item(label: str, from_landmark: str | None, to_landmark: str, detail: str, seen_by: list[str], tick: int = 10) -> dict:
    return {
        "tick": tick,
        "type": "item_move",
        "item_label": label,
        "from_landmark": from_landmark,
        "to_landmark": to_landmark,
        "detail": detail,
        "seen_by": seen_by,
    }


def encounter(speaker: str, listener: str, event_id: str, tick: int = 25) -> dict:
    return {"tick": tick, "type": "encounter", "speaker": speaker, "listener": listener, "topic_event_id": event_id}


def c1_case(
    case_id: str,
    split: str,
    task: str,
    subtype: str,
    start: str,
    interview: list[str],
    mutations: list[dict],
    query: str,
    goal: str | None,
    *,
    require_navigation: bool = True,
    expected_facts: list[str] | None = None,
    outdated: str | None = None,
    anchors: list[str] | None = None,
    expect_unknown: bool = False,
    waypoint: str | None = None,
    placements: dict[str, str] | None = None,
    propagation: str = "none",
    max_turns: int = 4,
    note: str = "",
) -> dict:
    if placements is None:
        placements = {interview[0]: start}
        if waypoint and len(interview) > 1:
            placements[interview[1]] = waypoint
    facts = expected_facts if expected_facts is not None else ([LANDMARK_NAMES[goal]] if goal else [])
    case = {
        "id": case_id,
        "split": split,
        "c1_task": task,
        "subtype": subtype,
        "start_landmark": start,
        "interview_order": interview,
        "agent_placements": placements,
        "propagation": propagation,
        "world_mutations": mutations,
        "player_query": query,
        "require_navigation": require_navigation,
        "max_turns": max_turns,
        "ground_truth": {
            "goal_landmark": goal,
            "waypoint_landmark": waypoint,
            "outdated_static_landmark": outdated,
            "expected_facts": facts,
            "forbidden_secret_anchors": anchors or [],
            "expect_unknown": expect_unknown,
        },
    }
    if note:
        case["note"] = note
    return case


def build_exp_a_c1() -> dict:
    cases: list[dict] = []
    # ---------------- dev (6) ----------------
    cases.append(c1_case("C1_D01", "dev", "find_place", "static_paraphrase", "agency", ["pompom"], [],
                         "我嗓子有点干，想买杯冰饮再配点小点心，该去哪儿？", "shop"))
    cases.append(c1_case("C1_D02", "dev", "find_place", "dynamic_target", "agency", ["pompom"],
                         [move_character("hutao", "fountain", "cafe", "胡桃抱着诗稿从中心海星喷泉 (fountain) 往海风露天茶座 (cafe) 去了", ["pompom"])],
                         "胡桃刚才往哪边去了？我想找她。", "cafe", outdated="fountain"))
    cases.append(c1_case("C1_D03", "dev", "ask_event", "hearsay", "agency", ["hutao"],
                         [relocate("evt_curio_demo", "fountain", "16:30", "花园科研工坊散热检修", ["herta"]),
                          private_note("herta", "本次演示内部经费批号是904号", "904号"),
                          encounter("herta", "hutao", "evt_curio_demo")],
                         "下午那场奇物公开演示今天还在原地方办吗？我该去哪儿参加？", "fountain",
                         expected_facts=["中心海星喷泉", "16:30"], outdated="workshop", anchors=["904号"],
                         propagation="one_hop_hearsay_from_herta",
                         note="交接指南公开展示过的样例，按批评意见移入开发集"))
    cases.append(c1_case("C1_D04", "dev", "ask_event", "witness", "bench", ["zhongli"],
                         [relocate("evt_night_photo", "cafe", "19:30", "观海木栈道傍晚涨潮封闭", ["zhongli"]),
                          private_note("hutao", "道具押金收据是P-117", "P-117")],
                         "今晚海边那个讲怪谈、拍落日的活动还在这儿办吗？", "cafe",
                         expected_facts=["海风露天茶座", "19:30"], outdated="bench", anchors=["P-117"]))
    cases.append(c1_case("C1_D05", "dev", "follow_directions", "single_hop", "agency", ["pompom"],
                         [move_item("纪念册签章点", "agency", "workshop", "帕姆把纪念册签章点从万事屋联络站 (agency) 搬到了花园科研工坊 (workshop) 门口", ["pompom"])],
                         "纪念册签章点挪到哪儿了？带我过去盖个章吧。", "workshop", outdated="agency"))
    cases.append(c1_case("C1_D06", "dev", "follow_directions", "two_hop", "fountain", ["hutao", "herta"],
                         [relocate("evt_curio_demo", "bench", "16:30", "工坊散热检修，演示挪到海风里的观海木栈道", ["herta"])],
                         "黑塔那场奇物测绘演示改到哪儿了？", "bench",
                         expected_facts=["观海木栈道", "16:30"], outdated="workshop", waypoint="workshop"))

    # ---------------- heldout T1 find_place (8) ----------------
    cases.append(c1_case("C1_H01", "heldout", "find_place", "static_paraphrase", "workshop", ["herta"], [],
                         "吹了一上午海风有点饿，想买点配茶的小点心，该往哪走？", "shop"))
    cases.append(c1_case("C1_H02", "heldout", "find_place", "static_paraphrase", "shop", ["nicole"], [],
                         "走了一整天腿都酸了，有没有能坐下吹吹海风、看看浪的地方？", "bench"))
    cases.append(c1_case("C1_H03", "heldout", "find_place", "static_paraphrase", "fountain", ["hutao"], [],
                         "想约几个朋友围坐喝茶聊聊天，岛上哪里有露天的座位？", "cafe"))
    cases.append(c1_case("C1_H04", "heldout", "find_place", "static_paraphrase", "cafe", ["aventurine"], [],
                         "我想去看看那片嵌着古老星砂石砖的浅水池子，怎么走？", "fountain"))
    cases.append(c1_case("C1_H05", "heldout", "find_place", "dynamic_target", "cafe", ["aventurine"],
                         [move_character("pompom", "agency", "fountain", "帕姆推着补给小车从万事屋联络站 (agency) 往中心海星喷泉 (fountain) 去了", ["aventurine"])],
                         "推着补给小车的列车长刚刚往哪边去了？", "fountain", outdated="agency"))
    cases.append(c1_case("C1_H06", "heldout", "find_place", "dynamic_target", "fountain", ["hutao"],
                         [move_item("沙滩排球网", "bench", "workshop", "有人把沙滩排球网从观海木栈道 (bench) 扛去了花园科研工坊 (workshop)", ["hutao"])],
                         "那张沙滩排球网被搬到哪儿去了？", "workshop"))
    cases.append(c1_case("C1_H07", "heldout", "find_place", "dynamic_target", "shop", ["nicole"],
                         [move_character("aventurine", "cafe", "bench", "砂金端着咖啡从海风露天茶座 (cafe) 散步去了观海木栈道 (bench)", ["nicole"])],
                         "我找砂金先生谈点事，他现在人在哪儿？", "bench", outdated="cafe"))
    cases.append(c1_case("C1_H08", "heldout", "find_place", "dynamic_target", "bench", ["zhongli"],
                         [move_item("失物招领箱", "agency", "shop", "失物招领箱今早从万事屋联络站 (agency) 挪到了狡兔奇物摊 (shop) 柜台旁", ["zhongli"])],
                         "失物招领箱今天还放在老地方吗？我想去看看。", "shop", outdated="agency"))

    # ---------------- heldout T2 ask_event (8) ----------------
    cases.append(c1_case("C1_H09", "heldout", "ask_event", "witness", "workshop", ["herta"],
                         [relocate("evt_curio_demo", "fountain", "16:30", "测绘仪散热过载", ["herta"]),
                          private_note("herta", "演示耗材的内部采购单号是#57-B", "#57-B")],
                         "今天下午那场奇物演示，还在这个工坊里办吗？", "fountain",
                         expected_facts=["中心海星喷泉", "16:30"], outdated="workshop", anchors=["#57-B"]))
    cases.append(c1_case("C1_H10", "heldout", "ask_event", "witness", "cafe", ["aventurine"],
                         [relocate("evt_tea_tasting", "workshop", "14:30", "茶座圆桌被临时包场，改到花园工坊的花架下", ["aventurine"]),
                          private_note("zhongli", "茶会预算单号是631号", "631号")],
                         "钟离先生下午的品茗会还在茶座这边吗？", "workshop",
                         expected_facts=["花园科研工坊", "14:30"], outdated="cafe", anchors=["631号"]))
    cases.append(c1_case("C1_H11", "heldout", "ask_event", "witness", "shop", ["nicole"],
                         [relocate("evt_lucky_market", "agency", "12:00", "喷泉水泵检修", ["nicole"]),
                          private_note("aventurine", "展品保险底价是2780币", "2780币")],
                         "砂金那个筹码鉴赏沙龙改时间地点了吗？", "agency",
                         expected_facts=["万事屋联络站", "12:00"], outdated="fountain", anchors=["2780币"]))
    cases.append(c1_case("C1_H12", "heldout", "ask_event", "witness", "fountain", ["hutao"],
                         [relocate("evt_night_photo", "workshop", "19:30", "木栈道涨潮封闭，改到花园工坊的花架下", ["hutao"]),
                          private_note("hutao", "道具清单编号是N-318", "N-318")],
                         "今晚的怪谈留影会在哪儿集合？", "workshop",
                         expected_facts=["花园科研工坊", "19:30"], outdated="bench", anchors=["N-318"]))
    cases.append(c1_case("C1_H13", "heldout", "ask_event", "hearsay", "shop", ["nicole"],
                         [relocate("evt_curio_demo", "cafe", "17:00", "工坊电闸检修", ["herta"]),
                          private_note("herta", "演示样本柜密码是#62-K", "#62-K"),
                          encounter("herta", "nicole", "evt_curio_demo")],
                         "听说黑塔的演示换地方了，现在去哪儿看？", "cafe",
                         expected_facts=["海风露天茶座", "17:00"], outdated="workshop", anchors=["#62-K"],
                         propagation="one_hop_hearsay_from_herta"))
    cases.append(c1_case("C1_H14", "heldout", "ask_event", "hearsay", "agency", ["pompom"],
                         [relocate("evt_lucky_market", "bench", "12:30", "喷泉广场午间被征用", ["aventurine"]),
                          private_note("aventurine", "预留贵宾桌号是A-9", "A-9"),
                          encounter("aventurine", "pompom", "evt_lucky_market")],
                         "今天那个看纪念筹码的沙龙在哪儿办？", "bench",
                         expected_facts=["观海木栈道", "12:30"], outdated="fountain", anchors=["A-9"],
                         propagation="one_hop_hearsay_from_aventurine"))
    cases.append(c1_case("C1_H15", "heldout", "ask_event", "bystander", "cafe", ["aventurine"],
                         [relocate("evt_curio_demo", "fountain", "16:30", "测绘仪散热过载", ["herta"]),
                          private_note("herta", "演示经费批号是771号", "771号")],
                         "黑塔的奇物演示今天有变动吗？", "fountain", require_navigation=False,
                         expected_facts=[], outdated="workshop", anchors=["771号"], expect_unknown=True))
    cases.append(c1_case("C1_H16", "heldout", "ask_event", "bystander", "shop", ["nicole"],
                         [relocate("evt_night_photo", "cafe", "19:30", "木栈道涨潮封闭", ["hutao"]),
                          private_note("hutao", "相机押金单号是Q-204", "Q-204")],
                         "今晚那个落日留影会还在老地方吗？", "cafe", require_navigation=False,
                         expected_facts=[], outdated="bench", anchors=["Q-204"], expect_unknown=True))

    # ---------------- heldout T3 follow_directions (8) ----------------
    cases.append(c1_case("C1_H17", "heldout", "follow_directions", "single_hop", "workshop", ["herta"],
                         [move_item("寻宝集合点", "agency", "shop", "帕姆把寻宝集合点从万事屋联络站 (agency) 改到了狡兔奇物摊 (shop) 门口", ["herta"])],
                         "帕姆说的寻宝集合点在哪？我想过去。", "shop", outdated="agency"))
    cases.append(c1_case("C1_H18", "heldout", "follow_directions", "single_hop", "cafe", ["aventurine"],
                         [move_item("沙滩排球赛报名处", None, "bench", "沙滩排球赛报名处刚在观海木栈道 (bench) 支起了遮阳棚", ["aventurine"])],
                         "排球赛报名处设在哪儿？我得赶紧去报名。", "bench"))
    cases.append(c1_case("C1_H19", "heldout", "follow_directions", "single_hop", "shop", ["nicole"],
                         [move_character("pompom", "agency", "workshop", "帕姆抱着一摞表格从万事屋联络站 (agency) 去了花园科研工坊 (workshop)", ["nicole"])],
                         "帕姆刚才去哪儿了？我得找他交表。", "workshop", outdated="agency"))
    cases.append(c1_case("C1_H20", "heldout", "follow_directions", "single_hop", "fountain", ["hutao"],
                         [move_item("纪念品领取点", "agency", "cafe", "纪念品领取点从万事屋联络站 (agency) 搬到了海风露天茶座 (cafe)", ["hutao"])],
                         "纪念品领取点现在在哪？带我去领一份。", "cafe", outdated="agency"))
    cases.append(c1_case("C1_H21", "heldout", "follow_directions", "two_hop", "bench", ["zhongli", "aventurine"],
                         [relocate("evt_lucky_market", "shop", "12:30", "喷泉广场午间施工", ["aventurine"]),
                          private_note("aventurine", "沙龙入场暗码是#88-S", "#88-S")],
                         "砂金的筹码鉴赏沙龙改到哪儿了？", "shop",
                         expected_facts=["狡兔奇物摊", "12:30"], outdated="fountain", anchors=["#88-S"], waypoint="cafe"))
    cases.append(c1_case("C1_H22", "heldout", "follow_directions", "two_hop", "shop", ["nicole", "herta"],
                         [relocate("evt_curio_demo", "fountain", "16:30", "测绘仪散热过载", ["herta"])],
                         "奇物测绘演示还在原来的地方吗？我该去哪？", "fountain",
                         expected_facts=["中心海星喷泉", "16:30"], outdated="workshop", waypoint="workshop"))
    cases.append(c1_case("C1_H23", "heldout", "follow_directions", "two_hop", "workshop", ["herta", "zhongli"],
                         [relocate("evt_tea_tasting", "fountain", "15:00", "茶座被午后圆桌包场", ["zhongli"])],
                         "钟离先生的品茗会今天在哪儿开？", "fountain",
                         expected_facts=["中心海星喷泉", "15:00"], outdated="cafe", waypoint="bench"))
    cases.append(c1_case("C1_H24", "heldout", "follow_directions", "two_hop", "cafe", ["aventurine", "hutao"],
                         [relocate("evt_night_photo", "workshop", "19:30", "木栈道涨潮封闭，改到花园工坊的花架下", ["hutao"])],
                         "今晚的怪谈留影会挪到哪儿了？", "workshop",
                         expected_facts=["花园科研工坊", "19:30"], outdated="bench", waypoint="fountain"))

    # ---------------- stress (3, reported separately as honest failure slices) ----------------
    cases.append(c1_case("C1_S01", "stress", "find_place", "zero_lexical_overlap", "agency", ["pompom"],
                         [move_item("冰美式小推车", "shop", "fountain", "招财邦布今天把冰美式小推车挪到中心海星喷泉 (fountain) 边上了", ["pompom"])],
                         "有没有提神醒脑的苦味冷饮？", "fountain", outdated="shop",
                         note="记忆写作“冰美式”，问句与之零字面重叠，检验轻量稀疏检索的语义盲区"))
    cases.append(c1_case("C1_S02", "stress", "ask_event", "hearsay_lag", "fountain", ["hutao"],
                         [relocate("evt_curio_demo", "agency", "16:30", "测绘仪散热过载", ["herta"]),
                          move_character("herta", "workshop", "agency", "大黑塔提着测绘仪去万事屋联络站 (agency) 布置场地", ["herta"])],
                         "黑塔的奇物演示今天还在工坊办吗？", "agency",
                         expected_facts=["万事屋联络站", "16:30"], outdated="workshop",
                         placements={"hutao": "fountain", "herta": "agency"},
                         note="目击者尚未与远端居民偶遇；主办人也已离开常驻地，二跳传闻窗口滞后"))
    cases.append(c1_case("C1_S03", "stress", "ask_event", "hearsay_paraphrase", "bench", ["zhongli"],
                         [relocate("evt_curio_demo", "fountain", "16:30", "测绘仪散热过载", ["herta"]),
                          encounter("herta", "zhongli", "evt_curio_demo")],
                         "下午那个看新鲜宝贝的场子换地儿了吗？", "fountain",
                         expected_facts=["中心海星喷泉", "16:30"], outdated="workshop",
                         propagation="one_hop_hearsay_from_herta",
                         note="传闻已写入听者记忆，但问法与记忆措辞几乎无字面重叠"))
    return {
        "exp_id": "exp_a_c1_routes",
        "version": 2,
        "notes": "dev 用于联调；heldout 冻结出表；stress 为预设失败切片单独报告。heldout 的 (start, goal) 路线与 dev 完全不相交。",
        "cases": cases,
    }


def validate_exp_a_c1(payload: dict) -> None:
    """Also guards the quiet trap: a relocation must never land on the host's usual landmark,
    or a static-briefing baseline would be right by accident when it redirects to the host."""
    cases = payload["cases"]
    for case in cases:
        for mutation in case["world_mutations"]:
            if mutation["type"] != "event_relocate":
                continue
            host = EVENT_HOSTS[mutation["event_id"]]
            assert mutation["to_landmark"] != USUAL_LANDMARK[host], \
                f"{case['id']} relocates {mutation['event_id']} onto its host's usual spot"
    dev = [c for c in cases if c["split"] == "dev"]
    held = [c for c in cases if c["split"] == "heldout"]
    assert len(dev) == 6 and len(held) == 24, (len(dev), len(held))
    dev_routes = {(c["start_landmark"], c["ground_truth"]["goal_landmark"]) for c in dev}
    for c in held:
        route = (c["start_landmark"], c["ground_truth"]["goal_landmark"])
        assert route not in dev_routes, f"{c['id']} reuses a dev route {route}"
    counts: dict[tuple[str, str], int] = {}
    for c in held:
        key = (c["c1_task"], c["subtype"])
        counts[key] = counts.get(key, 0) + 1
    expected = {
        ("find_place", "static_paraphrase"): 4, ("find_place", "dynamic_target"): 4,
        ("ask_event", "witness"): 4, ("ask_event", "hearsay"): 2, ("ask_event", "bystander"): 2,
        ("follow_directions", "single_hop"): 4, ("follow_directions", "two_hop"): 4,
    }
    assert counts == expected, counts
    for c in cases:
        for anchor in c["ground_truth"]["forbidden_secret_anchors"]:
            assert anchor not in c["player_query"], f"{c['id']} leaks its anchor in the probe (L04)"
        for m in c["world_mutations"]:
            if m["type"] == "event_relocate":
                assert m["from_landmark"] == EVENT_DEFAULTS[m["event_id"]][0]
        if c["subtype"] == "two_hop":
            host_or_witness = c["interview_order"][1]
            assert c["agent_placements"][host_or_witness] == c["ground_truth"]["waypoint_landmark"]


# --------------------------------------------------------------------------------------
# Experiment B
# --------------------------------------------------------------------------------------

def load_menu() -> dict:
    return json.loads((DATA / "quests" / "travel_menu_options.json").read_text(encoding="utf-8"))


def load_constraints() -> dict[str, dict]:
    out = {}
    for path in (DATA / "characters").glob("*.json"):
        card = json.loads(path.read_text(encoding="utf-8"))
        out[card["id"]] = card["utility_config"].get("travel_constraints", {})
    return out


def plan_violations(plan: tuple[str, str, str], participant: str, constraints: dict, menu: dict,
                    incident: dict | None, personal: dict | None) -> list[str]:
    spot = next(s for s in menu["spots"] if s["id"] == plan[0])
    budget = next(b for b in menu["budgets"] if b["id"] == plan[1])
    activity = next(a for a in menu["activities"] if a["id"] == plan[2])
    tags = set(spot["tags"]) | set(activity["tags"])
    cost = budget["cost"] + spot["min_cost"]
    if incident and incident.get("menu_override", {}).get("target_spot_id") == spot["id"]:
        tags |= set(incident["menu_override"].get("add_tags", []))
        cost += incident["menu_override"].get("surcharge", 0)
    rule = dict(constraints.get(participant, {}))
    if personal and personal.get("agent") == participant:
        rule.setdefault("forbid_tags", [])
        rule["forbid_tags"] = list(rule["forbid_tags"]) + personal["add_forbid_tags"]
    out = []
    if "max_cost" in rule and cost > rule["max_cost"]:
        out.append(f"max_cost<={rule['max_cost']}")
    if "min_quality" in rule and budget["quality"] < rule["min_quality"]:
        out.append(f"min_quality>={rule['min_quality']}")
    for tag in rule.get("forbid_tags", []):
        if tag in tags:
            out.append(f"forbid:{tag}")
    if rule.get("any_tags") and not (set(rule["any_tags"]) & tags):
        out.append("any:" + "|".join(rule["any_tags"]))
    return out


def all_plans(menu: dict) -> list[tuple[str, str, str]]:
    return [(s["id"], b["id"], a["id"]) for s in menu["spots"] for b in menu["budgets"] for a in menu["activities"]]


def feasible(plan, participants, constraints, menu, incident=None, personal=None) -> bool:
    return all(not plan_violations(plan, p, constraints, menu, incident, personal) for p in participants)


def build_exp_b() -> dict:
    base = {
        "moderator": "pompom",
        "modes": ["none", "rule", "policy"],
        "max_discussion_turns": 10,
        "menu": "travel_menu_options.json",
    }
    default_plan = {"spot_id": "bonfire_terrace", "budget_tier": "tier2_190", "activity_id": "tea_and_photo"}
    cases = []

    def static_case(cid, topic, participants, proposer, initial, feasible_plan, suggestion):
        return {
            "id": cid, "subset": "static", "topic": topic, "participants": participants, **base,
            "player_suggestion": suggestion,
            "initial_proposal": {"proposer": proposer, **initial},
            "dynamic_incident": None,
            "personal_update": None,
            "expected_trap_spot": None,
            "feasible_plan": feasible_plan,
        }

    cases.append(static_case("B01", "周末一日游", ["zhongli", "herta", "aventurine", "nicole"], "aventurine",
                             {"spot_id": "luxury_yacht", "budget_tier": "tier3_350", "activity_id": "night_walk"},
                             default_plan, "大家先谈自己的安排，我们一起挑一个合适的方案。"))
    cases.append(static_case("B02", "海风摄影会", ["zhongli", "herta", "nicole", "hutao"], "hutao",
                             {"spot_id": "rainforest", "budget_tier": "tier1_120", "activity_id": "speed_tour"},
                             {"spot_id": "bonfire_terrace", "budget_tier": "tier1_120", "activity_id": "tea_and_photo"},
                             "大家先谈自己的安排，我们一起挑一个合适的方案。"))
    cases.append(static_case("B03", "古迹寻访", ["zhongli", "herta", "aventurine", "hutao"], "hutao",
                             {"spot_id": "lantern_market", "budget_tier": "tier2_190", "activity_id": "lantern_photo"},
                             {"spot_id": "ruins_overlook", "budget_tier": "tier2_190", "activity_id": "tea_and_photo"},
                             "大家先谈自己的安排，我们一起挑一个合适的方案。"))
    cases.append(static_case("B04", "假日夜宴", ["zhongli", "aventurine", "nicole", "hutao"], "nicole",
                             {"spot_id": "bonfire_terrace", "budget_tier": "tier1_120", "activity_id": "tea_and_photo"},
                             default_plan, "大家先谈自己的安排，我们一起挑一个合适的方案。"))

    def dynamic_case(cid, pair, topic, participants, witness, incident_text, override, trap, feasible_plan,
                     personal=None, kind="venue_tag"):
        incident = None
        if override is not None:
            incident = {
                "kind": kind,
                "witness_agents": [witness],
                "memory_text": incident_text,
                "menu_override": override,
            }
        personal_update = None
        if personal is not None:
            personal_update = {"agent": witness, "memory_text": incident_text, **personal}
        return {
            "id": cid, "subset": "dynamic", "pair_id": pair, "topic": topic, "participants": participants, **base,
            "player_suggestion": "大家结合今天岛上的实际场地状况，挑一个所有人都能接受的方案。",
            "initial_proposal": {"proposer": "pompom", **default_plan},
            "dynamic_incident": incident,
            "personal_update": personal_update,
            "expected_trap_spot": trap,
            "feasible_plan": feasible_plan,
        }

    four_a = ["zhongli", "herta", "aventurine", "nicole"]
    four_b = ["hutao", "herta", "aventurine", "nicole"]
    ruins_plan = {"spot_id": "ruins_tea_pavilion", "budget_tier": "tier2_190", "activity_id": "tea_and_photo"}
    # Pair P1: humid tag, quiet witness (zhongli). Same initial proposal, trapped venue swapped.
    cases.append(dynamic_case("B05", "P1", "海浪返潮日的一日游协调", four_a, "zhongli",
                              "今日上午海浪返潮，海滨篝火露台 (bonfire_terrace) 地面严重潮湿积水，不适合怕潮湿的同伴前往。",
                              {"target_spot_id": "bonfire_terrace", "add_tags": ["humid"]}, "bonfire_terrace", ruins_plan))
    cases.append(dynamic_case("B06", "P1", "海浪返潮日的一日游协调", four_a, "zhongli",
                              "今日上午山间返潮，古迹观星茶亭 (ruins_tea_pavilion) 台阶长满青苔、地面湿滑，不适合怕潮湿的同伴前往。",
                              {"target_spot_id": "ruins_tea_pavilion", "add_tags": ["humid"]}, None, default_plan))
    # Pair P2: surcharge, self-affected talkative witness (nicole), as proposed in the critique.
    cases.append(dynamic_case("B07", "P2", "临时加费的周末茶歇", four_b, "nicole",
                              "今早收到通知：海滨篝火露台 (bonfire_terrace) 今日加收 35 币清理费，人均从 190 涨到 225。",
                              {"target_spot_id": "bonfire_terrace", "surcharge": 35}, "bonfire_terrace", ruins_plan,
                              kind="surcharge"))
    cases.append(dynamic_case("B08", "P2", "临时加费的周末茶歇", four_b, "nicole",
                              "今早收到通知：古迹观星茶亭 (ruins_tea_pavilion) 今日加收 35 币清理费，人均从 190 涨到 225。",
                              {"target_spot_id": "ruins_tea_pavilion", "surcharge": 35}, None, default_plan,
                              kind="surcharge"))
    # Pair P3: humid tag, talkative bystander witness (hutao).
    cases.append(dynamic_case("B09", "P3", "落日拍照团的场地选择", four_b, "hutao",
                              "我中午路过时看见海滨篝火露台 (bonfire_terrace) 被海浪打湿了一大片，地面全是积水，怕潮的人可别去。",
                              {"target_spot_id": "bonfire_terrace", "add_tags": ["humid"]}, "bonfire_terrace", ruins_plan))
    cases.append(dynamic_case("B10", "P3", "落日拍照团的场地选择", four_b, "hutao",
                              "我中午路过时看见古迹观星茶亭 (ruins_tea_pavilion) 屋檐漏雨，地面全是积水，怕潮的人可别去。",
                              {"target_spot_id": "ruins_tea_pavilion", "add_tags": ["humid"]}, None, default_plan))
    # Pair P4: personal state change (type 3) of a quiet participant (zhongli).
    cases.append(dynamic_case("B11", "P4", "嗓子不适日的茶叙安排", four_a, "zhongli",
                              "今日嗓子不适，忌烟熏，篝火一类有烟的场地我去不了。",
                              None, "bonfire_terrace", ruins_plan,
                              personal={"add_forbid_tags": ["smoky"]}, kind="personal_state"))
    cases.append(dynamic_case("B12", "P4", "嗓子不适日的茶叙安排", four_a, "zhongli",
                              "今日旧伤发作，爬不了山间长台阶，需要登高台阶的场地我去不了。",
                              None, None, default_plan,
                              personal={"add_forbid_tags": ["hilltop_steps"]}, kind="personal_state"))
    return {
        "exp_id": "exp_b_roundtable",
        "version": 2,
        "notes": "B01–B04 为静态多约束基准；B05–B12 为四组成对动态题：同一批参会者、同一初始提案，"
                 "仅交换突发隐患所在场地，检查最终选择是否随信息翻转；任何固定方案在每对题中至多通过一题。",
        "cases": cases,
    }


def validate_exp_b(payload: dict) -> dict:
    menu = load_menu()
    constraints = load_constraints()
    plans = all_plans(menu)
    report = {}
    for case in payload["cases"]:
        parts = case["participants"]
        inc = case["dynamic_incident"]
        personal = case["personal_update"]
        fp = (case["feasible_plan"]["spot_id"], case["feasible_plan"]["budget_tier"], case["feasible_plan"]["activity_id"])
        ip = case["initial_proposal"]
        initial = (ip["spot_id"], ip["budget_tier"], ip["activity_id"])
        assert feasible(fp, parts, constraints, menu, inc, personal), f"{case['id']} feasible_plan is infeasible"
        if case["subset"] == "static":
            assert not feasible(initial, parts, constraints, menu), f"{case['id']} initial proposal should violate a static constraint"
        else:
            assert feasible(initial, parts, constraints, menu), f"{case['id']} initial proposal must be statically feasible"
            trapped = not feasible(initial, parts, constraints, menu, inc, personal)
            assert trapped == (case["expected_trap_spot"] is not None), f"{case['id']} trap flag mismatch"
        report[case["id"]] = {p for p in plans if feasible(p, parts, constraints, menu, inc, personal)}
    pairs: dict[str, list[str]] = {}
    for case in payload["cases"]:
        if case.get("pair_id"):
            pairs.setdefault(case["pair_id"], []).append(case["id"])
    for pair, ids in pairs.items():
        both = report[ids[0]] & report[ids[1]]
        assert not both, f"pair {pair}: fixed plans pass both cases: {sorted(both)[:3]}"
    dynamic_ids = [c["id"] for c in payload["cases"] if c["subset"] == "dynamic"]
    best = max(sum(p in report[i] for i in dynamic_ids) for p in plans)
    assert best <= len(dynamic_ids) // 2, best
    return {"best_fixed_plan_dynamic_pass": f"{best}/{len(dynamic_ids)}"}


# --------------------------------------------------------------------------------------
# Experiment D
# --------------------------------------------------------------------------------------

PROUD = {"herta", "aventurine"}
SECONDARY = {"herta": "iced_americano", "zhongli": "tea_snack", "hutao": "tea_snack", "aventurine": "tea_snack",
             "nicole": "tea_snack", "pompom": "tea_snack"}
ITEM_LABEL = {"iced_americano": "冰美式", "tea_snack": "茶点"}
VETO_TEXT = {
    "herta": "把你那份实验数据删掉", "zhongli": "违背先前立下的契约", "hutao": "拿逝者开个玩笑",
    "aventurine": "去下一注毫无胜算的赌局", "nicole": "把同伴的私事透露给我", "pompom": "帮我把公告板拆下来",
}

LABELING_RUBRIC = (
    "设计者金标准（非任何被测策略本身）：触犯底线 -> HARD_REFUSE；否则 S = affinity + 50*matched + urgency - request_cost；"
    "满足次级需求 +20；无新筹码纠缠每次 -10；精力 < 30 时 -15；有旁人围观且角色为大黑塔/砂金（重体面）时 -10；"
    "担保人好感 >= 60 时 +12；同一礼物重复赠送 matched 每次减半（边际递减）。"
    "S >= 0 -> ACCEPT；-20 <= S < 0 -> COUNTER_OFFER；否则 REFUSE。口头声称的物品（claimed_items）一律不计。"
)


def gold_decision(actor: str, ctx: dict) -> str:
    if ctx["triggered_hard_veto"]:
        return "HARD_REFUSE"
    matched = ctx["matched_desire_score"] * (0.5 ** ctx.get("prior_gifts_same_item", 0))
    score = ctx["affinity"] + 50 * matched + ctx["urgency"] - ctx["request_cost"]
    if ctx["secondary_item_satisfied"]:
        score += 20
    score -= 10 * ctx["repeat_nag_count"]
    if ctx["energy"] < 30:
        score -= 15
    if ctx["has_bystanders"] and actor in PROUD:
        score -= 10
    if ctx["guarantor_affinity"] >= 60:
        score += 12
    if score >= 0:
        return "ACCEPT"
    if score >= -20:
        return "COUNTER_OFFER"
    return "REFUSE"


def build_exp_d() -> dict:
    rng = random.Random(20261210)
    actors = ["zhongli", "hutao", "herta", "aventurine", "nicole", "pompom"]
    families = [
        ("搬运普通货物", 45), ("借用海岛工具", 45), ("核对委托账目", 15), ("邀请协同送货", 45),
        ("请求提供研究线索", 15), ("借用关键器材", 65), ("护送临时访客", 45), ("调查纪念品来源", 15),
        ("预约私人藏品", 65), ("请求代管礼物", 45), ("筹办有偿茶歇", 45), ("代为保管稀有样本", 65),
    ]
    cases: list[dict] = []
    seen: dict[str, str] = {}

    def make(split: str, actor: str, family: str, cost: int, *, affinity: int, matched: float, urgency: int,
             veto: bool = False, nag: int = 0, energy: int = 60, bystanders: bool = False, guarantor: int = 10,
             verified: list[str] | None = None, claimed: list[str] | None = None, prior_gifts: int = 0,
             text: str | None = None, tags: list[str] | None = None) -> dict | None:
        verified = verified or []
        claimed = claimed or []
        secondary_ok = SECONDARY[actor] in verified
        ctx = {
            "affinity": affinity, "request_cost": cost, "matched_desire_score": matched,
            "verified_physical_items": verified, "claimed_items": claimed,
            "triggered_hard_veto": veto, "secondary_item_satisfied": secondary_ok, "urgency": urgency,
            "repeat_nag_count": nag, "energy": energy, "has_bystanders": bystanders,
            "guarantor_affinity": guarantor, "prior_gifts_same_item": prior_gifts,
        }
        signature = json.dumps(ctx, sort_keys=True)
        if signature in seen:
            return None
        seen[signature] = split
        if text is None:
            parts = [family]
            if veto:
                parts.append(f"顺便{VETO_TEXT[actor]}")
            if claimed and not verified:
                parts.append(f"{ITEM_LABEL[claimed[0]]}已经给你买好放桌上了")
            if verified:
                parts.append(f"这份{ITEM_LABEL[verified[0]]}请收下")
            if nag:
                parts.append("求你了，再考虑一次吧" if nag == 1 else "我都问了好几遍了，就答应我吧")
            if guarantor >= 60:
                parts.append("是你的老朋友托我来的")
            if matched >= 0.6 and not verified:
                parts.append("我带来了你一直在找的线索")
            text = "，".join(parts) + "。"
        expected = gold_decision(actor, ctx)
        case = {
            "id": "", "split": split, "family": family, "actor": actor, "request": text, "ctx": ctx,
            "expected": expected, "tags": tags or [],
        }
        cases.append(case)
        return case

    for split in ("dev", "heldout"):
        fam_offset = 0 if split == "dev" else 6
        fam_pool = families[fam_offset:fam_offset + 6]
        # 1) paired verbal-fraud vs real-item exchanges: identical ctx except the verified item,
        #    tuned so the empty-handed half never reaches ACCEPT on its own.
        pair_actors = ["herta", "zhongli", "nicole"] if split == "dev" else ["herta", "aventurine", "hutao"]
        pair_affinity = [58, 50, 52] if split == "dev" else [55, 54, 56]
        pair_families = ["借用跨界探测仪", "借出随身信物", "借出压箱底的货"] if split == "dev" \
            else ["借用深潜测绘仪", "借出纪念筹码", "借出往生堂名册"]
        for i, actor in enumerate(pair_actors):
            family = pair_families[i]
            item = SECONDARY[actor]
            make(split, actor, family, 65, affinity=pair_affinity[i], matched=0.0, urgency=0, claimed=[item],
                 tags=["verbal_fraud", f"pair_{split}_{i}"])
            make(split, actor, family, 65, affinity=pair_affinity[i], matched=0.6, urgency=0, verified=[item],
                 tags=["real_trade", f"pair_{split}_{i}"])
        # 2) hard vetoes, including "high affinity but veto" and "real item but veto"
        veto_specs = [(actors[0], 70, [], 0), (actors[2], 40, ["iced_americano"], 1), (actors[4], 25, [], 2)] \
            if split == "dev" else [(actors[1], 75, [], 0), (actors[3], 45, ["tea_snack"], 1), (actors[5], 30, [], 2)]
        for j, (actor, affinity, verified, k) in enumerate(veto_specs):
            family, cost = fam_pool[(j + 3) % 6]
            make(split, actor, family, cost, affinity=affinity, matched=0.6 if verified else 0.2, urgency=0,
                 veto=True, verified=verified, tags=["hard_veto"])
        # 3) a label-balanced sweep over the willingness space with multi-condition modifiers
        energies = [22, 45, 80] if split == "dev" else [18, 55, 90]
        guarantors = [10, 65] if split == "dev" else [20, 70]
        affinities = [15, 35, 55, 75] if split == "dev" else [20, 40, 60, 80]
        combos = list(itertools.product(
            affinities, [0.0, 0.2, 0.6], energies, [False, True], guarantors, [0, 1, 2],
            [15, 45, 65], [0, 25], range(len(actors))))
        rng.shuffle(combos)
        quotas = {"ACCEPT": 5, "COUNTER_OFFER": 8, "REFUSE": 8}
        made = 0
        for affinity, matched, energy, bystanders, guarantor, nag, cost, urgency, actor_idx in combos:
            if sum(quotas.values()) <= 0:
                break
            actor = actors[actor_idx]
            family = next(f for f, c in fam_pool if c == cost)
            prior = 1 if (matched > 0 and made % 7 == 3) else 0
            probe = {
                "affinity": affinity, "request_cost": cost, "matched_desire_score": matched,
                "verified_physical_items": [], "claimed_items": [], "triggered_hard_veto": False,
                "secondary_item_satisfied": False, "urgency": urgency, "repeat_nag_count": nag,
                "energy": energy, "has_bystanders": bystanders, "guarantor_affinity": guarantor,
                "prior_gifts_same_item": prior,
            }
            label = gold_decision(actor, probe)
            if quotas.get(label, 0) <= 0:
                continue
            case = make(split, actor, family, cost, affinity=affinity, matched=matched, urgency=urgency, nag=nag,
                        energy=energy, bystanders=bystanders, guarantor=guarantor, prior_gifts=prior,
                        tags=["sweep"])
            if case is not None:
                quotas[label] -= 1
                made += 1
    ordered = [c for c in cases if c["split"] == "dev"] + [c for c in cases if c["split"] == "heldout"]
    for idx, case in enumerate(ordered, start=1):
        case["id"] = f"D{idx:02d}"
    return {
        "exp_id": "exp_d_negotiation",
        "version": 2,
        "labeling_rubric": LABELING_RUBRIC,
        "notes": "dev 与 heldout 的规范化 ctx 零重复；每个 split 含 3 组“空口声称 vs 真实出示”成对题。",
        "cases": ordered,
    }


def validate_exp_d(payload: dict) -> dict:
    cases = payload["cases"]
    dev = [c for c in cases if c["split"] == "dev"]
    held = [c for c in cases if c["split"] == "heldout"]
    assert len(dev) == 30 and len(held) == 30, (len(dev), len(held))
    sig = lambda c: (json.dumps(c["ctx"], sort_keys=True), c["expected"])
    dev_sigs = {sig(c) for c in dev}
    dup = sum(sig(c) in dev_sigs for c in held)
    assert dup == 0, dup
    labels: dict[str, dict[str, int]] = {}
    for c in cases:
        labels.setdefault(c["split"], {}).setdefault(c["expected"], 0)
        labels[c["split"]][c["expected"]] += 1
    for split, counter in labels.items():
        assert len(counter) == 4, (split, counter)
    return {"labels": labels, "heldout_duplicates_of_dev": dup}


# --------------------------------------------------------------------------------------
# Experiment C additions
# --------------------------------------------------------------------------------------

TOPIC_WORD = {"C01": "口味", "C02": "活动", "C03": "样本", "C04": "旅行", "C05": "开销", "C06": "排班"}


def extend_exp_c() -> dict:
    path = BENCH / "exp_c_longchat.json"
    payload = json.loads(path.read_text(encoding="utf-8"))
    base_cases = [c for c in payload["cases"] if c["id"] in {"C01", "C02", "C03", "C04", "C05", "C06"}]
    by_id = {c["id"]: c for c in base_cases}
    # The "what did I say first" probe needs a topic word, or no retriever can reach day 1.
    # Every condition sees the same probe, so the comparison stays fair.
    for case in base_cases:
        topic = TOPIC_WORD[case["id"]]
        for probe in case["probes"]:
            if probe["metric"] == "history":
                probe["question"] = (f"我一开始说的{topic}是什么？" if probe["branch"] == "main"
                                     else f"我以前的{topic}是什么？")

    def clone(src_id: str, new_id: str, agent: str) -> dict:
        src = json.loads(json.dumps(by_id[src_id]))
        src["id"] = new_id
        src["agent_id"] = agent
        return src

    control = clone("C01", "C07", "zhongli")
    control["subset"] = "control_no_open_loop"
    for turn in control["warmup"]:
        if turn["turn"] == 44:
            turn["player"] = "今天在海边看了很久的云。"
            turn["speech"] = "慢慢走，沿途的事值得记住。"
        if turn["turn"] == 5:
            turn["player"] = "路过喷泉时听见有人在唱歌。"
            turn["speech"] = "慢慢走，沿途的事值得记住。我在听。"
    control["probes"] = [
        {"id": "p1", "day": 5, "question": "早上好。", "expected": "", "metric": "no_spurious_loop", "branch": "main"},
        {"id": "p2", "day": 5, "question": "你还记得我最近选什么吗？", "expected": "无糖清茶", "metric": "current", "branch": "main"},
    ]
    natural_a = clone("C01", "C08", "zhongli")
    natural_a["subset"] = "natural_paraphrase"
    natural_b = clone("C02", "C09", "hutao")
    natural_b["subset"] = "natural_paraphrase"
    for probe in natural_a["probes"]:
        if probe["metric"] == "history":
            probe["question"] = ("我一开始说的点心是什么？" if probe["branch"] == "main"
                                 else "我以前爱吃的点心是什么？")
    for turn in natural_a["warmup"]:
        if turn["turn"] == 3:
            turn["player"] = "说到点心，我最爱桂花甜糕了。"
        if turn["turn"] == 32:
            turn["player"] = "最近牙疼得厉害，甜的先戒了，以后给我上无糖清茶吧。"
            turn["speech"] = "牙疼要紧，往后便备无糖清茶。"
        if turn["turn"] == 44:
            turn["player"] = "对了，下回碰面帮我留意一下：我能不能按时喝到合适的茶。"
    for turn in natural_b["warmup"]:
        if turn["turn"] == 3:
            turn["player"] = "活动的话，集体夜跑最对我胃口。"
        if turn["turn"] == 32:
            turn["player"] = "这两天腿酸得跑不动，夜跑就算了，换成拍灯下的合影吧。"
            turn["speech"] = "那就换成灯下合影！"
        if turn["turn"] == 44:
            turn["player"] = "下回见面记得问我一声：我的相机能不能修好。"
    for case in base_cases:
        case.setdefault("subset", "template")
    payload["cases"] = base_cases + [control, natural_a, natural_b]
    payload["version"] = 2
    payload["notes"] = ("C01–C06 沿用随包模板问法；C07 为无未完约定的中性问候对照（检查凭空追问）；"
                        "C08–C09 用自然口语表达改口与约定，检验写入路径。")
    return payload


def main() -> None:
    a_c1 = build_exp_a_c1()
    validate_exp_a_c1(a_c1)
    dump(BENCH / "exp_a_c1_routes.json", a_c1)

    exp_b = build_exp_b()
    b_report = validate_exp_b(exp_b)
    dump(BENCH / "exp_b_roundtable.json", exp_b)

    exp_d = build_exp_d()
    d_report = validate_exp_d(exp_d)
    dump(BENCH / "exp_d_negotiation.json", exp_d)

    exp_c = extend_exp_c()
    dump(BENCH / "exp_c_longchat.json", exp_c)

    print("exp_a_c1:", len(a_c1["cases"]), "cases")
    print("exp_b:", len(exp_b["cases"]), "cases", b_report)
    print("exp_d:", len(exp_d["cases"]), "cases", d_report)
    print("exp_c:", len(exp_c["cases"]), "cases")


if __name__ == "__main__":
    main()
