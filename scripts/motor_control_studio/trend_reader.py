"""Read one bounded page of the Studio trend CSV on a local file worker."""

import csv
import json
from dataclasses import dataclass
from itertools import count

from .telemetry import (LOOP_FIELDS, LOOP_REAL, first_peak_q24, ADOPTION_FIELDS, AN706_COLUMNS, AN706_CSV_FIELDS, E4_FIELDS, SERIES, TICK_MASK, TREND_COLUMNS, TREND_FLAGS, Timeline)


@dataclass(frozen=True)
class PageStart:
    offset: int = 0
    tick: int | None = None
    elapsed: int = 0
    sample_id: int | None = None
    segment: int = 1
    epoch: int | None = None


def locate_tick(path, tick):
    """Locate by hardware time, retaining page boundaries and ignoring sample ID wrap."""
    pages = []
    start = PageStart()
    while start:
        pages.append(start)
        rows, start = read_page(path, start)
        if not rows:
            continue
        if any(row and ((row["tick"] - tick) & TICK_MASK) <= TICK_MASK // 2 for _, row in rows):
            # The nearest point may be the final row on the preceding page.
            first = next(row["tick"] for _, row in rows if row)
            before = pages[-1].tick
            if before is not None and before <= tick < first and tick-before < first-tick:
                pages.pop()
                rows, start = read_page(path, pages[-1])
            return pages, rows, start
    raise ValueError("事件晚于该趋势的最后一帧")


def read_page(path, start, limit=400):
    timeline = Timeline()
    timeline.last_tick = start.tick
    timeline.last_id = start.sample_id
    timeline.elapsed_ticks = start.elapsed
    timeline.last_qep_epoch = start.epoch
    with path.open(encoding="utf-8-sig", newline="") as stream:
        tick_key = "pl_tick [50 MHz ticks]"
        header = next(csv.reader([stream.readline(16384)]))
        columns = [(line[1], column) for line, column in zip(SERIES, TREND_COLUMNS)
                   if line[1] not in AN706_COLUMNS or column in header or line[1]+"_valid" in header]
        flags = (*TREND_FLAGS, *(key + "_valid" for key, _ in columns))
        required = {tick_key, "sample_id", "groups", *flags, *(column for _, column in columns)}
        if len(header) != len(set(header)):
            raise ValueError("趋势 CSV 存在重复列名")
        if not required.issubset(header):
            raise ValueError("需要 Studio 的 PC 趋势 CSV（含 tick、有效位和带单位的通道）")
        if start.offset:
            stream.seek(start.offset)
        for index in count():
            offset = stream.tell()
            line = stream.readline(16384)
            if not line:
                if index == 0 and start.offset == 0:
                    raise ValueError("趋势 CSV 没有样本行")
                return tuple(timeline.rows), None
            fields = next(csv.reader([line], strict=True))
            if len(fields) != len(header) or len(line) >= 16384:
                raise ValueError("趋势 CSV 行长度或列数无效")
            row = dict(zip(header, fields))
            tick, sid, groups = (int(row[k]) for k in (tick_key, "sample_id", "groups"))
            if not (0 <= tick <= TICK_MASK and 0 <= sid < 2**32 and 0 <= groups <= 15):
                raise ValueError("趋势帧身份或有效组无效")
            if timeline.last_tick is not None and ((tick - timeline.last_tick) & TICK_MASK) > TICK_MASK // 2:
                return tuple(timeline.rows), PageStart(offset=offset, segment=start.segment+1)
            # Fold the complete duplicate run into the last point before this
            # page can be used for CH5. Leave the first independent row unread.
            if index >= limit and not timeline.repeats_last(tick, sid, an706=row.get("adc_schema") == "2"):
                return tuple(timeline.rows), PageStart(offset, timeline.last_tick, timeline.elapsed_ticks,
                                                       timeline.last_id, start.segment, timeline.last_qep_epoch)
            sample = {"tick": tick, "sample_id": sid, "groups": groups}
            if row.get("loop_tick"):
                sample["loops"] = {k: (float if k in LOOP_REAL else int)(row["loop_" + k])
                                   for k in LOOP_FIELDS if row.get("loop_" + k)}
            if row.get("e4_r5_frame"):
                sample["r5_frame"] = int(row["e4_r5_frame"])
                sample["e4"] = {key: json.loads(row["e4_" + key]) if key in ("speed_peaks", "ptp") else
                                float(row["e4_" + key]) if key in ("v_limit", "v_trip", "hold_position_mm", "drop_position_mm")
                                else int(row["e4_" + key]) for key in (*E4_FIELDS[1:], "supply_mv", "capacitor_mv")
                                if row.get("e4_" + key)}
                e = sample["e4"]
                for key in ("speed_trip_enabled", "v_trip"):
                    if key in e:
                        sample[key] = e[key]
                e.setdefault("first_peak_raw_q24", e.get("first_peak_q24"))
                e["first_peak_q24"] = first_peak_q24(e)
            if row.get("e4_events"):
                sample["e4_events"] = row["e4_events"]
            for key in ADOPTION_FIELDS:
                v = row.get(key)
                if v:
                    sample[key] = (v == "True" if v in ("True", "False") else
                                   float(v) if key in ("v_limit", "v_pos") or key.startswith("adopted_") and key.endswith(("_a", "_rad", "_v")) else int(v))
            if row.get("mode"):
                sample["mode"] = int(row["mode"])
            if row.get("reference_permitted") in ("True", "False"):
                sample["reference_permitted"] = row["reference_permitted"] == "True"
            for flag in flags:
                if row[flag] not in ("0", "1"):
                    raise ValueError(f"趋势 CSV 的 {flag} 必须为 0 或 1")
            for flag in TREND_FLAGS:
                sample[flag] = row[flag] == "1"
            if row.get("adc_schema") == "2":
                for field in AN706_CSV_FIELDS:
                    value = row.get(field)
                    if field == "gain_source" and value:
                        sample[field] = value
                    elif value in ("True", "False"):
                        sample[field] = value == "True"
                    elif value:
                        sample[field] = (json.loads(value) if field == "adc_lanes" else float(value)
                                         if field == "encoder_angle_rad" else int(value))
                # T5 initial trend used an unqualified column for I_sum.
                prior_sum = row.get("current_sum_a")
                if "current_sum_a [A]" not in row and prior_sum:
                    sample["current_sum_a"] = float(prior_sum)
            for key, col in columns:
                sample[key] = float(row[col]) if row[col] and row[key+"_valid"] == "1" else None
            # On a page boundary there is no preceding row to tag with a gap.
            # Supply it only for the transition check and keep any gap marker.
            boundary = not timeline.rows and timeline.last_tick is not None
            if boundary:
                timeline.rows.append((timeline.elapsed_ticks / timeline.frequency, {}))
            timeline.append(sample)
            if boundary:
                timeline.rows.popleft()
