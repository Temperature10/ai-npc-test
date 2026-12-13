"""Local adaptation of Generative Agents fe05a71, Apache-2.0, Joon Sung Park.

plan.py:119–138 and scratch.py:343–352. Supply authored activities and elapsed
simulation minutes, omit the upstream LLM calls. Source and license are shipped
in frontend-3d/public/credits/harbor. Durations are in minutes.
"""


def compress_day(n_m1_activity):
    if len(n_m1_activity) != 24 or any(a is None for a in n_m1_activity):
        raise ValueError("expected 24 hourly activities")
    _n_m1_hourly_compressed = []
    prev = None
    prev_count = 0
    for i in n_m1_activity:
        if i != prev:
            prev_count = 1
            _n_m1_hourly_compressed += [[i, prev_count]]
            prev = i
        else:
            if _n_m1_hourly_compressed:
                _n_m1_hourly_compressed[-1][1] += 1
    n_m1_hourly_compressed = []
    for task, duration in _n_m1_hourly_compressed:
        n_m1_hourly_compressed += [[task, duration*60]]
    return n_m1_hourly_compressed


def get_f_daily_schedule_index(f_daily_schedule, minute, advance=0):
    today_min_elapsed = (minute + advance) % 1440
    curr_index = 0
    elapsed = 0
    for task, duration in f_daily_schedule:
        elapsed += duration
        if elapsed > today_min_elapsed:
            return curr_index
        curr_index += 1
    return curr_index
