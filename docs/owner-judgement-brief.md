# Owner judgement brief — one complete informed loop

The question behind this document: *does this read like a game you can make
informed decisions in, or like a simulator of a game?* So we rehearsed one
complete domestic loop end to end, using only the game's own UI, on both a
desktop (1440×900) and a phone (390×844) viewport, and recorded every step.
The world: a fresh random-nation game (Prussia), starting year 1816, run to
turn 11 with a checkpoint saved at each phase. Nothing below is typed by us
into the game; every number on the screenshots is the game's own.

**Setup:** the world in this brief is a checkpoint on a lab machine that
only I can reach as it stands (the gateway listens on loopback there).
If you want to play this exact save, say so and I will publish its port
with a one-line Tailscale forward and hand you the URL plus a private
token; the page itself is one URL with the token in the query string.
Note the map layout is a random draw: a brand-new game gives a different
map (the nation and the starting year are the fixed part).

## The loop, step by step

1. **Pick the capital on the map.** A new world opens with the map and
   eleven candidate capital sites; a tap on a site shows its report (terrain,
   resources, food), and "establish" puts the capital down.
   ![capital selection](screenshots-2026-11-30/01-capital-selection-map.png)
   ![site report](screenshots-2026-11-30/02-site-report-1997.png)
   ![capital established](screenshots-2026-11-30/03-capital-established.png)

2. **The first player-orders turn.** The side panels hold the whole economy:
   people (move / work / build), the home-city orders, the city's living
   numbers, and the save control. Ending the turn walks the game's own
   turn sequence (newspaper, production, …) back to player orders.
   ![first turn, saved](screenshots-2026-11-30/04-players-orders-saved.png)

3. **A work order via the map.** In the people panel, "on the map" highlights
   every tile the game says this worker may work; a tap on a highlighted
   site previews the exact order — action, cash cost, turns — and only a
   second tap issues it. Here: prospecting a suspected coal vein, free,
   one turn.
   ![legal sites outlined](screenshots-2026-11-30/05-map-mode-gold-outlines.png)
   ![work preview](screenshots-2026-11-30/06-work-preview-1886.png)

4. **The reveal.** After the turn, the tile card shows the vein; the worker
   is idle again. The same preview/confirm flow is used for every order type,
   so "what will this cost" is answered by the game before anything is spent.
   ![vein revealed](screenshots-2026-11-30/08-after-prospect-turn.png)

5. **Manpower via the city orders.** "Recruit a miner" in the home-city
   orders panel (a +/− control); the recruit arrives a few turns later, and
   the people panel gains the new worker.
   ![recruit miner](screenshots-2026-11-30/09-recruit-miner-ordered.png)

6. **Develop the vein.** The miner, in map mode, previews
   "develop_resource — cost 100 cash, 3 turn(s)" on the vein and confirms.
   The worker card then shows a live countdown (3 → 2 → 1 → idle) while the
   development runs over turns.
   ![develop preview](screenshots-2026-11-30/14-develop-preview-1886.png)
   ![miner working](screenshots-2026-11-30/16-turn4-miner-working.png)
   ![development done](screenshots-2026-11-30/17-turn6-develop-done.png)

7. **Moving a worker.** The move section picks up a worker and the tap sets
   the destination; the game answers accept or refuse (a move that violates
   the game's own assign rules is refused with the game's reason).
   ![worker moved](screenshots-2026-11-30/13-move-fixed-1890.png)

8. **Transport: building the line.** An engineer, in map mode, previews a
   rail segment with its exact cost (100 on plain terrain) and lays it; the
   segment connects the two tiles' transport networks. Repeated, this grew
   a four-tile line radiating from the capital toward the resource cluster.
   The loop line in the header counts how many of your tiles carry
   transport, so the network is visible at a glance.
   ![rail preview](screenshots-2026-11-30/19-rail-preview-1889.png)
   ![rail ordered](screenshots-2026-11-30/20-rail-ordered-1889.png)
   ![line extended](screenshots-2026-11-30/31-rail-1781-ordered.png)

9. **City consumption: the economy panel.** This is the readout that answers
   "is the city living off what we produce": the food needs table
   (stored / needed this turn / planned to arrive, with an explicit
   "short 2" where a need is unmet), the warehouse contents, the treasury
   and usable cash, and the production plan held vs expected.
   ![economy panel](screenshots-2026-11-30/33-economy-delivery-lines.png)

10. **The same loop on a phone.** The page is mobile-first: at 390×844 the
    initial view is the map plus the task line, with the panels stacked
    below. The phone-native work flow is the *list* mode: "choose where it
    works" opens a scrolling list of the game's offered tiles inside the
    worker's own row; tapping a tile previews the order inline (action,
    cost, turns, confirm/no) without touching the map. The screenshot below
    is a real rail order placed entirely from the list on a phone.
    ![phone initial view](screenshots-2026-11-30-mobile/37-phone-390-initial.png)
    ![phone list targets](screenshots-2026-11-30-mobile/41-phone-list-targets.png)
    ![phone inline preview](screenshots-2026-11-30-mobile/42-phone-list-preview.png)
    ![phone ordered](screenshots-2026-11-30-mobile/43-phone-list-ordered.png)

11. **Save points.** The save control writes a named checkpoint; the final
    state of this rehearsal (turn 11) is the last one saved.
    ![final state](screenshots-2026-11-30/44-final-state-turn11.png)

## Where it is weak

1. **The transport model is invisible until you lose money to it.** In this
   world both coal veins sit on mountain tiles. A developed mine on a
   mountain does not feed the city until a rail *segment* physically
   connects it to the capital's network (delivery is computed by walking
   built segments from the capital; adjacency alone does nothing) — and
   mountain segments are behind the Dynamite technology line, whose
   purchases only become buyable during the game's global-availability
   window. Nothing in the UI says "your developed mine is not paying,
   because it is not connected" — the owner just watches the warehouse not
   grow. *Fix: on a developed resource tile that is not in the connected
   set, show a one-line reason on the tile card ("not connected to your
   network; mountain segments require the Dynamite technology").*
2. **On a phone the save control is fifteen screens away.** The page is
   14,139 px tall at 390×844; End Turn sits at y≈815 (just inside the fold)
   but Save & Load is the second-to-last section, at y≈13,241. The header
   is sticky, yet save is not in it. *Fix: a compact save button in the
   sticky header (it already carries the game status).*
3. **The list-mode header can read "… — undefined tile(s) offered"**: the
   targets payload's per-kind counts map does not always carry the key the
   label interpolates. Cosmetic, but it is the one string in the UI that
   reads like a bug. *Fix: fall back to the tile count when the per-kind
   count is absent (the fallback exists in the code but only when the whole
   counts map is missing).*
4. **Cold loads look broken for a few seconds.** On a fresh page load the
   panels show "…" for up to ~8 s before their rows render (subsequent
   refreshes take ~2 s); on a flaky link a user would conclude the panel is
   dead. *Fix: distinguish "loading" from "no data" in the panel placeholders.*

The rehearsal also found and fixed two code regressions from earlier
phases: the move control had grown a probe-first gate that made engineers
(unable to "walk" by the game's own rules) unmovable from the UI, and the
map-mode selection block was nested one scope too deep so it stopped
executing. Both are in `gateway/static/app.js` with this change.

## What this tells you

Every decision in the loop above was informed by a number the game itself
produced (candidate reports, cost/turn previews, countdowns, needs tables),
and every action was checked by the game before and after the fact. The one
place the informed-decision chain breaks is the transport phase, where the
connection rule is invisible and the penalty is silent — that is the single
most valuable UI improvement this campaign found.
