#!/usr/bin/env python3
"""The incorporation acceptance oracle (R05).

The engine's rule (upstream `diplomacy_phase/mod.rs`,
`minor_would_accept_join_empire`, and the consumer in
`diplomacy_phase/offers.rs`), stated exactly:

  a posted JoinEmpire offer from `source` (the human) to `minor` is
  ACCEPTED by the minor at the diplomacy phase of the turn in which the
  offer is consumed, iff

    1. the minor is independent, and
    2. the minor's standing TOWARD the human is >= 250
       (the core tests `standing <= 0xf9 -> false`), and
    3. for every PRESENT major power other than the human, the minor's
       standing toward it differs from the standing toward the human
       by at least 10 in absolute value.

Two facts that broke the earlier oracles:

  - "rival" in (3) means the other PRESENT MAJOR POWERS only, read from
    the MINOR's own standings row. The minor's row also carries the
    255 self-diagonal slot and all the minor states; comparing against
    the whole row (the old f15 oracle) made a 10-point gate
    unpredictable, because the diagonal is always within 10 of any
    standing >= 246.
  - "present" means the nation has an entry in the state's nation maps
    (`nations.majors` / `nations.minors`); the core's all-power loop
    skips absent entries (a major removed from the map is never part
    of the check). Evaluation must happen at the RESOLUTION turn: the
    standings the engine reads are the ones in effect when the
    diplomacy phase consumes the posted offer, i.e. the state at the
    PlayerOrders boundary from which the consuming turn is finished
    (in the controlled boundary lane nothing else moves that turn, so
    the checkpoint's standings ARE the resolution standings).

The outcome mechanics (change_master): an accepted minor becomes a
COLONY of the human (status ColonyOf, relationship JoinedEmpire): its
economy and provinces are kept as its own, its military units transfer
to the human's command, an embassy is set, and the human's further
development of it needs Developer purchases. It is a voluntary
colony, not an annexation: nothing "passes to" the human except the
command of its regiments.
"""
import json

# The minor's own standing row: index == nation id.
# The human's standing is row[human]; the rivals are the present
# majors, read from the same row.


def present_nations(state):
    """The nations with an entry in the state's nation maps — the
    core's `nation_is_present` (eliminated nations keep their entries
    and therefore stay part of the check)."""
    nat = state.get("nations", {})
    out = set()
    for key in (nat.get("majors") or {}):
        out.add(int(key))
    for key in (nat.get("minors") or {}):
        out.add(int(key))
    return out


def major_nations(state):
    return {int(k) for k in (state.get("nations", {}).get("majors") or {})}


def independent(state, nation):
    common = _common(state, nation)
    return bool(common) and (common.get("status") or {}).get("kind") == "independent"


def _common(state, nation):
    nat = state.get("nations", {})
    entry = (nat.get("majors") or {}).get(str(nation))
    if entry is None:
        entry = (nat.get("minors") or {}).get(str(nation))
    return (entry or {}).get("common") or None


def _row(state, minor):
    return (state.get("diplomacy", {}).get("standings") or [])[minor]


def evaluate(state, minor, human):
    """The engine's acceptance predicate, read from a full state
    document (any boundary). Returns a dict with the measured
    inputs and the oracle's verdict:

      verdict: "accepted" | "rejected:standing" |
               "rejected:gap:<peer>" | "rejected:not_independent"

    The gap check reports the FIRST (in major id order) present major
    that breaks the 10-point rule, so a rejection is explainable by a
    named rival instead of an opaque boolean.
    """
    out = {
        "minor": minor,
        "human": human,
        "independent": independent(state, minor),
        "own_standing": _row(state, minor)[human],
        "rival_standings": {},
        "verdict": None,
    }
    if not out["independent"]:
        out["verdict"] = "rejected:not_independent"
        return out
    ours = out["own_standing"]
    row = _row(state, minor)
    for peer in sorted(major_nations(state)):
        if peer == human:
            continue
        if peer not in present_nations(state):
            continue
        out["rival_standings"][peer] = row[peer]
    # the engine's own evaluation order: the standing floor first,
    # then the all-majors gap check (diplomacy_phase/mod.rs).
    if ours < 250:
        out["verdict"] = "rejected:standing"
        return out
    for peer in sorted(major_nations(state)):
        if peer == human or peer not in present_nations(state):
            continue
        if abs(row[peer] - ours) < 10:
            out["verdict"] = "rejected:gap:%d" % peer
            return out
    out["verdict"] = "accepted"
    return out


def as_json(ev):
    return json.dumps({k: (v if not isinstance(v, set) else sorted(v))
                       for k, v in ev.items()}, sort_keys=True)
