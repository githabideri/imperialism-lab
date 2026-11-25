//! Newspaper rendering (M07: reports are reports, not close buttons).
//!
//! Ports the original app's newspaper display (imperialism-app/ui/
//! newspaper.rs, pin a46830297) into the gateway: the state carries the
//! per-major 3x3 page of stories (template index + bracket arguments);
//! the retail NewsTable (news.tab/tex, loaded by `RetailAssets::open`)
//! supplies the headline and body templates; the bracket fill and token
//! resolution mirror the app exactly. This is presentation over the
//! authoritative state — no game rules are duplicated here.
//!
//! Pure read: no RNG, no mutation. The `newspaper` stop stays pending
//! until the player explicitly closes it.

use imperialism_core::{GameState, MajorNationId, NationId, TradeCommodity};
use serde_json::{Value, json};

/// Replace retail `[n]` bracket tokens (n = 1..=args.len()) in a template
/// string. Direct port of `imperialism-app::ui::fill_brackets`.
fn fill_brackets(template: &str, args: &[&str]) -> String {
    let chars: Vec<char> = template.chars().collect();
    let mut out = String::new();
    let mut index = 0;
    while index < chars.len() {
        if chars[index] == '[' {
            let mut scan = index + 1;
            while scan < chars.len() && chars[scan] != ']' && !chars[scan].is_ascii_digit() {
                scan += 1;
            }
            if scan < chars.len() && chars[scan].is_ascii_digit() {
                let slot = (chars[scan] as u8 - b'0') as usize;
                if slot >= 1 && slot <= args.len() {
                    out.push_str(args[slot - 1]);
                }
                while scan < chars.len() && chars[scan] != ']' {
                    scan += 1;
                }
                index = scan.saturating_add(1);
                continue;
            }
        }
        out.push(chars[index]);
        index += 1;
    }
    out
}

fn join_with_conjunction(conjunction: &str, names: &[String], list_and: bool) -> String {
    match names.len() {
        0 => String::new(),
        1 => names[0].clone(),
        2 => format!("{}{}{}", names[0], if list_and { " and " } else { conjunction }, names[1]),
        _ => {
            let mut out = String::new();
            for (index, name) in names.iter().enumerate() {
                if index > 0 {
                    out.push_str(if index == names.len() - 1 {
                        if list_and { " and " } else { conjunction }
                    } else {
                        ", "
                    });
                }
                out.push_str(name);
            }
            out
        }
    }
}

/// The four bracket-argument tokens of a story, resolved the way the
/// original app resolves them.
fn story_tokens(
    state: &GameState,
    story: &imperialism_core::NewsStory,
    assets: &imperialism_formats::RetailAssets,
) -> [String; 4] {
    use imperialism_core::NewsArgument;
    std::array::from_fn(|index| match &story.arguments[index] {
        NewsArgument::NationMask { nations } => {
            let conj = assets
                .string(imperialism_formats::StringGroup::new(0x275e).entry(4))
                .unwrap_or_else(|_| " and ".to_owned());
            let names: Vec<String> = NationId::all()
                .filter(|n| nations[*n])
                .filter_map(|n| state.nations().display_name(n).map(str::to_owned))
                .collect();
            join_with_conjunction(&conj, &names, false)
        }
        NewsArgument::NationList { nations } => {
            let conj = assets
                .string(imperialism_formats::StringGroup::new(0x275e).entry(4))
                .unwrap_or_else(|_| " and ".to_owned());
            let names: Vec<String> = NationId::all()
                .filter(|n| nations[*n])
                .filter_map(|n| {
                    assets
                        .string(imperialism_formats::StringGroup::new(0x2711).entry(nation_get(n)))
                        .ok()
                        .filter(|s| !s.is_empty())
                })
                .collect();
            join_with_conjunction(&conj, &names, true)
        }
        NewsArgument::Province { province } => {
            state.map().provinces[*province].name.clone()
        }
        NewsArgument::Zone { ordinal } => state
            .ocean()
            .zones
            .get(usize::try_from(*ordinal).unwrap_or(usize::MAX))
            .and_then(|z| Some(z.zone().display_name.clone()))
            .unwrap_or_default(),
        NewsArgument::Empty => String::new(),
    })
}

fn nation_get(n: NationId) -> u16 {
    u16::from(n.get())
}

/// GET /v1/games/local/newspaper — the pending newspaper page for the
/// human nation, rendered. `None` stories mean the page has no content
/// yet; the spec line (per the original) always computes.
pub fn build_newspaper(state: &GameState, human: MajorNationId, assets: &imperialism_formats::RetailAssets) -> Value {
    let turn = state.turn();
    let econ = turn.economic_turn;
    let season = assets
        .string(imperialism_formats::StringGroup::new(10_000).offset((econ % 4) as u16))
        .unwrap_or_else(|_| match econ % 4 {
            0 => "winter".to_owned(),
            1 => "spring".to_owned(),
            2 => "summer".to_owned(),
            _ => "autumn".to_owned(),
        });
    let date = format!("{season}, {}", 1815 + econ / 4);

    // The per-quarter spec line (newspaper.rs newspaper_spec_text).
    let (spec_template, spec_value) = match econ % 4 {
        0 => (
            assets
                .string(imperialism_formats::StringGroup::new(0x275e).entry(0))
                .unwrap_or_default(),
            state
                .nations()
                .major(human)
                .economy
                .escalation_counter
                .to_string(),
        ),
        1 => {
            let sum = (0..TradeCommodity::LENGTH)
                .filter_map(|index| TradeCommodity::from_retail(index as i16))
                .map(|commodity| {
                    let row = &state.market().rows[commodity];
                    row.price - row.previous_price
                })
                .sum::<i32>();
            let change = sum / TradeCommodity::LENGTH as i32;
            (
                assets
                    .string(imperialism_formats::StringGroup::new(0x275e).entry(1))
                    .unwrap_or_default(),
                if change > 0 {
                    format!("+{change}")
                } else {
                    change.to_string()
                },
            )
        }
        2 => (
            assets
                .string(imperialism_formats::StringGroup::new(0x275e).entry(2))
                .unwrap_or_default(),
            state.newspaper_commodity_power(human).to_string(),
        ),
        _ => (
            assets
                .string(imperialism_formats::StringGroup::new(0x275e).entry(3))
                .unwrap_or_default(),
            state.newspaper_military_power(human).to_string(),
        ),
    };
    let spec = fill_brackets(&spec_template, &[&spec_value]);

    let mut stories = Vec::new();
    if let Some(page) = state.news().pages[human].as_ref() {
        // The retail page is [column][row]; the app walks column by column.
        for (column, column_stories) in page.stories.iter().enumerate() {
            for (row, slot) in column_stories.iter().enumerate() {
                let Some(story) = slot else {
                    continue;
                };
                let tokens = story_tokens(state, story, assets);
                let refs: Vec<&str> = tokens.iter().map(String::as_str).collect();
                let headline = fill_brackets(
                    assets.news_table().headline(story.template_index),
                    &refs,
                );
                let body = fill_brackets(
                    assets.news_table().body(story.template_index),
                    &refs,
                );
                stories.push(json!({
                    "column": column,
                    "row": row,
                    "feature": story.feature,
                    "headline": headline,
                    "body": body,
                }));
            }
        }
    }

    json!({
        "date": date,
        "spec": spec,
        "stories": stories,
        "story_count": stories.len(),
    })
}

#[cfg(test)]
mod tests {
    use super::*;
    use imperialism_core::{
        Difficulty, InterNationNewsKind, NationTable, PendingNewspaperEvent,
    };

    /// A filled retail template must not carry an unfilled `[n]` token.
    fn leftover_bracket(s: &str) -> bool {
        let chars: Vec<char> = s.chars().collect();
        let mut i = 0;
        while i + 1 < chars.len() {
            if chars[i] == '[' && chars[i + 1].is_ascii_digit() {
                return true;
            }
            i += 1;
        }
        false
    }

    /// Render real retail news templates through the full path: queue
    /// inter-nation event records (the treaty/war news the retail news
    /// manager turns into stories), build the page through the core's own
    /// construction (with the retail story-id catalog re-injected, exactly
    /// as the app does on every create/load path), render with the retail
    /// news.tab, and check every produced string for leftover brackets.
    #[test]
    fn newspaper_renders_retail_stories_without_leftover_brackets() {
        let root = std::env::var("IMPERIALISM_RETAIL_DIR")
            .unwrap_or_else(|_| "/srv/imperialism/retail".to_owned());
        let assets = imperialism_formats::RetailAssets::open(&root)
            .unwrap_or_else(|e| panic!("retail assets at {root}: {e:?}"));
        let created = crate::gamefactory::create_game(
            &assets,
            42,
            &crate::gamefactory::GameSetup::Random {
                seed_text: "42".into(),
                clock: 0,
                nation: 2,
                difficulty: Difficulty::Normal,
            },
        )
        .expect("standard fixture");
        let human = created.human;
        let mut base =
            serde_json::to_value(&created.state).expect("serialize state");
        // The core builds a page only for the active nation (or a
        // diplomacy-eligible one); a fresh fixture may have neither, so the
        // test state names the human explicitly as active.
        base["turn"]["active_nation"] =
            serde_json::to_value(human.nation()).expect("nation id");

        // The event story ids the retail catalog must carry for a kind to
        // render (want_id = -100 - code, single-nation form).
        let catalog = assets.news_table().story_ids().to_vec();
        let kinds: Vec<(InterNationNewsKind, i32)> = [
            (InterNationNewsKind::WarDeclaredBySubject, 0x00),
            (InterNationNewsKind::WarDeclaredAgainstSubject, 0x01),
            (InterNationNewsKind::PeaceTreatyAccepted, 0x02),
            (InterNationNewsKind::JoinEmpireAccepted, 0x03),
            (InterNationNewsKind::AllianceAccepted, 0x04),
            (InterNationNewsKind::NonAggressionPactAccepted, 0x05),
            (InterNationNewsKind::PeaceTreatyRejected, 0x07),
            (InterNationNewsKind::JoinEmpireRejected, 0x09),
            (InterNationNewsKind::AllianceRejected, 0x0b),
            (InterNationNewsKind::NonAggressionPactRejected, 0x0d),
            (InterNationNewsKind::TradeConsulateEstablished, 0x12),
            (InterNationNewsKind::EmbassyEstablished, 0x14),
            (InterNationNewsKind::MinorEmpireAffiliationChanged, 0x16),
            (InterNationNewsKind::MinorTerritoryRelationshipAffected, 0x17),
            (InterNationNewsKind::PeaceRelationshipPropagated, 0x18),
        ]
        .into_iter()
        .filter(|(_, code)| catalog.contains(&(-100 - code)))
        .collect();
        assert!(
            !kinds.is_empty(),
            "the retail catalog carries none of the event story ids"
        );

        let mut rendered = 0;
        let mut nonempty_headlines = 0;
        let mut nonempty_bodies = 0;
        let mut bad = 0;
        // One page build per kind, so each distinct template gets rendered.
        for (kind, _code) in &kinds {
            let event = PendingNewspaperEvent::InterNation {
                event: *kind,
                subject: human,
                related_nations: NationTable::default(),
            };
            let event_json =
                serde_json::to_value(&event).expect("serialize the event");
            let mut v = base.clone();
            v["pending"]["newspaper_events"]
                .as_array_mut()
                .expect("pending.newspaper_events")
                .insert(0, event_json);
            let mut state: GameState =
                serde_json::from_value(v).expect("round-trip state");
            // GameData is not serialized (the app re-injects it from the
            // retail assets on every create/load path); the test does the
            // same so story placement has its catalog.
            state.set_game_data(imperialism_core::GameData::from_news_story_ids(
                assets.news_table().story_ids().to_vec(),
            ));
            state.construct_newspaper_pages();
            let page = build_newspaper(&state, human, &assets);
            for st in page["stories"].as_array().expect("stories array") {
                rendered += 1;
                let h = st["headline"].as_str().unwrap_or("");
                let b = st["body"].as_str().unwrap_or("");
                if !h.trim().is_empty() {
                    nonempty_headlines += 1;
                }
                if !b.trim().is_empty() {
                    nonempty_bodies += 1;
                }
                if leftover_bracket(h) || leftover_bracket(b) {
                    bad += 1;
                    eprintln!("leftover brackets: {h} | {b}");
                }
            }
            if leftover_bracket(page["spec"].as_str().unwrap_or("")) {
                bad += 1;
                eprintln!("leftover brackets in spec: {}", page["spec"]);
            }
        }
        assert!(rendered > 0, "no stories rendered at all");
        assert!(
            nonempty_headlines > 0,
            "no headline text produced from the retail table"
        );
        assert_eq!(bad, 0, "{bad} rendered strings carry leftover [n] tokens");
        eprintln!(
            "newspaper render: {rendered} stories across {} page builds; \
             {nonempty_headlines} with headline text, {nonempty_bodies} with body text",
            kinds.len()
        );
    }
}
