# -*- coding: utf-8 -*-
"""P1b evaluation context: capture structure without using it as a display filter."""
from __future__ import annotations

import copy
import hashlib
from dataclasses import dataclass, field as dataclass_field
import json

SCHEMA_VERSION = 1
SYSTEM_VERSION = 1
SYSTEM_VERSIONS = {"bazi": 3, "ziwei": 1}
STAR_FIELDS = ("major_stars", "minor_stars", "adjective_stars")
PILLAR_KEYS = ("year", "month", "day", "time")


def _hash(value) -> str:
    raw = json.dumps(value, ensure_ascii=False, sort_keys=True, allow_nan=False)
    return hashlib.sha256(raw.encode('utf-8')).hexdigest()[:16]


def rule_version(rule) -> str:
    return _hash(rule.to_dict())


def _star_list(value):
    # Preserve container shape and bad elements (None/string/empty dict);
    # dict elements keep only evaluated names, not display fields.
    if isinstance(value, list):
        out = []
        for star in value:
            if isinstance(star, dict):
                out.append({"name": star.get("name")} if "name" in star else {})
            else:
                out.append(copy.deepcopy(star))
        return out
    return copy.deepcopy(value)


def _project_relation_entries(value):
    if not isinstance(value, list):
        return copy.deepcopy(value)
    projected = []
    for entry in value:
        if not isinstance(entry, dict):
            projected.append(copy.deepcopy(entry))
            continue
        at_raw = entry.get('at')
        if isinstance(at_raw, list):
            at_items = []
            for item in at_raw:
                if isinstance(item, dict):
                    at_items.append({'pillar': item.get('pillar'),
                                     'char': item.get('char')})
                else:
                    at_items.append(copy.deepcopy(item))
        else:
            at_items = copy.deepcopy(at_raw)
        projected.append({
            'type': entry.get('type'),
            'pair': entry.get('pair'),
            'at': at_items,
        })
    return projected


def _project_shensha_list(value):
    if not isinstance(value, list):
        return copy.deepcopy(value)
    projected = []
    for entry in value:
        if not isinstance(entry, dict):
            projected.append(copy.deepcopy(entry))
            continue
        item = {}
        if 'name' in entry:
            item['name'] = copy.deepcopy(entry.get('name'))
        if 'at' in entry:
            at_raw = entry.get('at')
            if isinstance(at_raw, list):
                at_items = []
                for at in at_raw:
                    if isinstance(at, dict):
                        at_items.append({'pillar': at.get('pillar'),
                                         'unit': at.get('unit'),
                                         'char': at.get('char')})
                    else:
                        at_items.append(copy.deepcopy(at))
            else:
                at_items = copy.deepcopy(at_raw)
            item['at'] = at_items
        projected.append(item)
    return projected


def build_context(chart: dict, system: str) -> dict:
    chart = chart or {}
    if system == 'bazi':
        source = chart.get('pillars')
        pillars = {}
        if isinstance(source, dict):
            for key in PILLAR_KEYS:
                if key not in source:
                    continue
                pillar = source.get(key)
                if pillar is None or pillar == {}:
                    item = {"unarranged": True}
                elif not isinstance(pillar, dict):
                    item = {"malformed": copy.deepcopy(pillar)}
                else:
                    item = {"present": True}
                    if "zhi" in pillar:
                        item["zhi"] = copy.deepcopy(pillar.get("zhi"))
                    if "shishen_gan" in pillar:
                        item["shishen_gan"] = copy.deepcopy(pillar.get("shishen_gan"))
                    else:
                        item["shishen_gan_missing"] = True
                    if "gan" in pillar:
                        item["gan"] = copy.deepcopy(pillar.get("gan"))
                    if "ganzhi" in pillar:
                        item["ganzhi"] = copy.deepcopy(pillar.get("ganzhi"))
                    if "known" in pillar:
                        item["known"] = copy.deepcopy(pillar.get("known"))
                pillars[key] = item
        out = {"system": "bazi", "pillars": pillars}
        strength = chart.get('day_master_strength')
        if isinstance(strength, dict) and 'verdict' in strength:
            out['day_master_strength'] = {'verdict': copy.deepcopy(strength.get('verdict'))}
        relations = chart.get('relations')
        if isinstance(relations, dict):
            zhi = relations.get('zhi')
            if isinstance(zhi, dict):
                projected_zhi = {}
                for key in ('chong', 'liuhe'):
                    if key in zhi:
                        projected_zhi[key] = _project_relation_entries(zhi.get(key))
                if projected_zhi:
                    out['relations'] = {'zhi': projected_zhi}
        shensha = chart.get('shensha')
        if isinstance(shensha, dict) and 'list' in shensha:
            out['shensha'] = {'list': _project_shensha_list(shensha.get('list'))}
        return out
    if system == 'ziwei':
        source = chart.get('palaces')
        palaces = []
        if isinstance(source, list):
            for palace in source:
                if not isinstance(palace, dict):
                    palaces.append({"malformed": copy.deepcopy(palace)})
                    continue
                item = {"name": palace.get("name")}
                for field in STAR_FIELDS:
                    if field in palace:
                        item[field] = {"present": True, "value": _star_list(palace.get(field))}
                palaces.append(item)
        return {"system": "ziwei", "palaces": palaces}
    return {"system": system}


def snapshot_id(context: dict, system: str) -> str:
    version = SYSTEM_VERSIONS.get(system, SYSTEM_VERSION)
    return _hash({"system": system, "system_version": version, "context": context})


def record_id(rule_version_: str, system: str, snapshot: str) -> str:
    return _hash({"rule_version": rule_version_, "system": system,
                  "snapshot_id": snapshot})

@dataclass(frozen=True)
class EvaluationScope:
    session_id: str
    batch_id: str

    def __post_init__(self) -> None:
        if (not isinstance(self.session_id, str) or not self.session_id.strip()
                or not isinstance(self.batch_id, str) or not self.batch_id.strip()):
            raise ValueError("scope requires non-empty text session_id and batch_id")


class BatchEvaluationError(ValueError):
    """One batch received two versions of the same rule."""


_QUERY_TOKEN = object()


@dataclass(frozen=True)
class _QueryEntry:
    rule_id: str
    rule_version: str
    system: str
    snapshot_id: str
    record_id: str
    claim: str


class _EvaluationQuery:
    """Non-dataclass, non-reconstructible read-only capability."""

    __slots__ = ("__scope", "__entries", "__locked")

    def __init__(self, scope: EvaluationScope, entries: tuple, *, _token):
        if _token is not _QUERY_TOKEN or not isinstance(scope, EvaluationScope):
            raise TypeError("query is server-issued")
        object.__setattr__(self, "_EvaluationQuery__scope", scope)
        object.__setattr__(self, "_EvaluationQuery__entries", entries)
        object.__setattr__(self, "_EvaluationQuery__locked", True)

    def __setattr__(self, name, value):
        raise AttributeError("read-only query")

    def has_rule(self, rule_id: str) -> bool:
        return any(entry.rule_id == rule_id for entry in self.__entries)

    def qualify(self, rule_id: str, main_claim: str, sources: list[dict], *,
                scope: EvaluationScope, system: str | None = None) -> bool:
        if type(scope) is not EvaluationScope:
            return False
        if (scope.session_id != self.__scope.session_id
                or scope.batch_id != self.__scope.batch_id):
            return False
        from engine.knowledge.limited_claims import LIMITED_CLAIMS, REVIEWED
        claim = LIMITED_CLAIMS.get(rule_id)
        reviewed = REVIEWED.get(rule_id)
        if claim is None or reviewed is None or main_claim != claim:
            return False
        entry = next((item for item in self.__entries if item.rule_id == rule_id), None)
        if (entry is None or entry.rule_version != reviewed["rule_version"]
                or entry.system != reviewed["system"]
                or (system is not None and entry.system != system)):
            return False
        from engine.knowledge.source_support import pair_sources
        segment = reviewed["segment"]
        for item in pair_sources(rule_id, sources):
            if (item.get("eligible") and item.get("book") == segment["book"]
                    and item.get("edition") == segment["edition"]
                    and str(item.get("revision")) == segment["revision"]
                    and item.get("paragraph") == segment["paragraph"]
                    and item.get("quote_sha256") == segment["quote_sha256"]):
                return True
        return False

    def audit(self) -> dict:
        scope = self.__scope
        return {"session_id": scope.session_id, "batch_id": scope.batch_id,
                "rules": [{"rule_id": entry.rule_id, "rule_version": entry.rule_version,
                           "system": entry.system, "snapshot_id": entry.snapshot_id,
                           "record_id": entry.record_id}
                          for entry in sorted(self.__entries, key=lambda item: item.rule_id)]}


class _BatchCollector:
    """Matcher-owned mutable collector; never returned to callers."""

    def __init__(self, scope: EvaluationScope) -> None:
        if not isinstance(scope, EvaluationScope):
            raise TypeError("scope must be EvaluationScope")
        self._scope = scope
        self._records: dict[str, _QueryEntry] = {}

    def add(self, rule_id: str, record: dict) -> None:
        prior = self._records.get(rule_id)
        if prior is not None and prior.rule_version != record.get("rule_version"):
            raise BatchEvaluationError("two versions of one rule in one batch")
        self._records[rule_id] = _QueryEntry(
            rule_id=rule_id, rule_version=str(record.get("rule_version") or ""),
            system=str(record.get("system") or ""),
            snapshot_id=str(record.get("evaluation_snapshot_id") or ""),
            record_id=str(record.get("evaluation_record_id") or ""),
            claim=str(record.get("claim") or ""))

    def seal(self) -> _EvaluationQuery:
        return _EvaluationQuery(self._scope, tuple(self._records.values()),
                                _token=_QUERY_TOKEN)
