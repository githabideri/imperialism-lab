# API contract (v0)

Base: `http://127.0.0.1:8587` (loopback; front with `tailscale serve --bg
8587`). All state routes require `Authorization: Bearer <token>`.

| Route | Auth | Body | Response |
|-------|------|------|----------|
| `GET /v1/health` | no | — | `{ok, upstream_commit, scenario_map, economic_turn, phase, revision}` |
| `GET /v1/games/local/observation` | yes | — | turn doc (see below) |
| `GET /v1/games/local/map` | yes | — | `{width:108, height:60, tiles:[{i,x,y,terrain,owner,province,city}]}` |
| `GET /v1/games/local/events` | yes | — | `{revision, events:[{seq, request_id, action, stop_after}]}` (bounded 1024) |
| `POST /v1/games/local/commands` | yes | see below | see below |

## Commands

```json
{"action": "close_newspaper", "args": {"music": false},
 "expected_revision": 3, "request_id": "…unique…"}
```

Actions (v0 set; each has a phase gate in the gateway):
`confirm_capital_site{tile}`, `skip_capital_selection`,
`close_opening_cinematic`, `close_newspaper{music}`,
`finish_player_orders{turn_alerts}`, `answer_diplomacy_offer{accept}`,
`answer_diplomacy_war_join{accept}`, `answer_trade_offer{quantity,
stop_buying}`, `close_turn_deal_book`, `acknowledge_technology_report`,
`advance`.

## Responses

- `200` `{"status":"accepted","revision":N,"previous_revision":N-1,
  "stop_after":"Newspaper","detail":…}` — revision bumps only on accepted
  mutations.
- `401` no/unknown token.
- `409` `stale_revision` / `wrong_phase` /
  `request_id_reused_with_different_payload`.
- `422` argument validation failure (core `CitySiteError` etc.).

## Idempotency

`request_id` + full payload fingerprint → cached response is replayed
(same id + same payload → same answer, 200). Same id with a different
payload → 409. Retention: newest 4096 ids; an evicted id may be reused.

## Observation document

```json
{"turn": {"economic_turn": 44, "diplomacy_year_term_raw": 1914,
  "phase_code": 2, "phase": "CapitalSelection",
  "active_nation": 2, "active_nation_name": "Prussia",
  "difficulty": "easy", "scenario_map": 9},
 "pending_decision": null | {...offer...},
 "legal_actions": [{"action":"…","args":{…},"effect":"…"}],
 "continuation_active": false, "revision": 0}
```

`legal_actions` is the typed discovery surface: names, argument domains,
allowed by the current phase. Agents must not call unlisted actions.
