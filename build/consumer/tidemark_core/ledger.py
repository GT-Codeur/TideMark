"""Business rules 1-5 applied to a whole stream file, in memory (no AWS).

Used by analyze_stream.py and the NLP notebooks so that they see exactly the events
the lakehouse holds: one record per event, latest text, late flag, erased removed.

    ledger = Ledger.from_file("data/stream/events_dev.jsonl")
    ledger.quality          # the R2 quality report (same keys as dev_checks.json)
    ledger.events()         # {event_id: record}  (main + late, not erased, edits applied)
"""
import collections
import json

from tidemark_core.process import process_event
from tidemark_core.validate import validate


class Ledger:
    def __init__(self):
        self.received = self.rejected = self.duplicates = 0
        self.reject_reasons = collections.Counter()
        self.creates, self.edits, self.erased_keys = {}, {}, set()
        self.erase_requests = 0
        self._seen = set()
        # for the quality and schema drift detectors: when problems happened (event time, if readable)
        self.reject_times, self.duplicate_times, self.fields = [], [], {}

    @classmethod
    def from_lines(cls, lines):
        led = cls()
        for line in lines:
            if line.strip():
                led.add(line)
        return led

    @classmethod
    def from_file(cls, path):
        with open(path, encoding="utf-8") as fh:
            return cls.from_lines(fh)

    def add(self, line):
        self.received += 1
        ok, rec = validate(line)
        if not ok:
            self.rejected += 1
            self.reject_reasons[rec] += 1
            self.reject_times.append(_event_time_of(line))
            return
        key = (rec["event_id"], rec["event_type"])
        if key in self._seen:                       # rule 2: same id AND same type
            self.duplicates += 1
            self.duplicate_times.append(rec["event_time"])
            return
        self._seen.add(key)
        p = process_event(rec)
        if rec["event_type"] == "create":
            self.creates[p["event_id"]] = p
            self.fields[p["event_id"]] = tuple(sorted(rec))
        elif rec["event_type"] == "edit":           # rule 4: the latest edit wins
            old = self.edits.get(p["event_id"])
            if old is None or p["ingest_time"] > old["ingest_time"]:
                self.edits[p["event_id"]] = p
        else:                                       # rule 5: erasure is per customer
            self.erase_requests += 1
            self.erased_keys.add(p["customer_key"])

    def events(self):
        out = {}
        for event_id, rec in self.creates.items():
            if rec["customer_key"] in self.erased_keys:
                continue
            rec = dict(rec, edited=False)
            edit = self.edits.get(event_id)
            if edit:
                rec.update(text_clean=edit["text_clean"], language=edit["language"], edited=True)
            out[event_id] = rec
        return out

    @property
    def quality(self):
        erased = [e for e, r in self.creates.items() if r["customer_key"] in self.erased_keys]
        late = [e for e, r in self.creates.items() if r["is_late"] and r["customer_key"] not in self.erased_keys]
        return {"received": self.received, "valid": self.received - self.rejected, "rejected": self.rejected,
                "duplicates": self.duplicates, "distinct_events": len(self.creates), "late": len(late),
                "edited": len(self.edits), "erase_requests": self.erase_requests, "erased": len(erased)}


def _event_time_of(line):
    try:
        t = json.loads(line).get("event_time")
        return t if isinstance(t, str) and len(t) >= 13 and t[:4].isdigit() else None
    except (ValueError, AttributeError):
        return None
