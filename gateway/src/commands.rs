//! Command parsing: JSON request -> typed `ActionKind`.
//!
//! The action vocabulary is intentionally small (v0): one entry per
//! interactive stop the core exposes. Each action carries its argument
//! values; validation against game state happens in the session (phase
//! gate + core validation), never here.

use serde::{Deserialize, Serialize};
use serde_json::Value;

/// Maps a gateway order name onto the upstream [`CityOrderId`]. v0 subset:
/// the nine manufactured items, food processing, power plant, transport
/// capacity and population growth — the retail city-order dialog's core
/// levers.
pub fn city_order_ref(order: &str) -> Option<imperialism_core::CityOrderId> {
    use imperialism_core::CityOrderId as Id;
    use imperialism_core::ManufacturedItem as Item;
    let (kind, rest) = order.split_once(':').unwrap_or((order, ""));
    match (kind, rest) {
        ("item", "fabric") => Some(Id::Item(Item::Fabric)),
        ("item", "lumber") => Some(Id::Item(Item::Lumber)),
        ("item", "paper") => Some(Id::Item(Item::Paper)),
        ("item", "steel") => Some(Id::Item(Item::Steel)),
        ("item", "fuel") => Some(Id::Item(Item::Fuel)),
        ("item", "clothing") => Some(Id::Item(Item::Clothing)),
        ("item", "furniture") => Some(Id::Item(Item::Furniture)),
        ("item", "hardware") => Some(Id::Item(Item::Hardware)),
        ("item", "arms") => Some(Id::Item(Item::Arms)),
        ("food_processing", "") => Some(Id::FoodProcessing),
        ("power_plant", "") => Some(Id::PowerPlant),
        ("transport_capacity", "") => Some(Id::TransportCapacity),
        ("population_growth", "") => Some(Id::PopulationGrowth),
        _ => None,
    }
}

#[derive(Debug, Serialize, Deserialize)]
pub struct CommandRequest {
    /// Action name, e.g. "close_newspaper".
    pub action: String,
    /// Action arguments (schema per action, see docs/API_CONTRACT.md).
    #[serde(default)]
    pub args: Value,
    /// Client-chosen unique id for idempotent replay (optional).
    #[serde(default)]
    pub request_id: String,
    /// The revision the client last observed (optional staleness check).
    #[serde(default)]
    pub expected_revision: Option<u64>,
}

impl CommandRequest {
    pub fn parse_action(req: &Self) -> Result<ActionKind, String> {
        ActionKind::try_from(req)
    }
}

#[derive(Debug, Clone)]
pub enum ActionKind {
    ConfirmCapitalSite { tile: u32 },
    NamePendingTown { name: Option<String>, use_suggestion: bool },
    SkipCapitalSelection,
    CloseNewspaper { music: bool },
    FinishPlayerOrders { turn_alerts: bool },
    AnswerDiplomacyOffer { accept: bool },
    AnswerDiplomacyWarJoin { accept: bool },
    AnswerTradeOffer { quantity: i16, stop_buying: bool },
    CloseTurnDealBook,
    AcknowledgeTechnologyReport,
    CloseOpeningCinematic,
    Advance,
    AutoResolveLandBattle,
    AutoResolveNavalBattle,
    SetCityOrder {
        order: String,
        quantity: i16,
    },
    /// Order an idle engineer to construct. Retail dialog choice names map
    /// onto retail order codes in a surprising way (documented upstream in
    /// `queue_engineer_construction`): choice "fort" builds a DEPOT,
    /// "rail" builds a FORT, "port" builds a port. Completion (3-4 turns)
    /// creates the town marker silently (see patches/imperialism-decomp/
    /// 0001 — no naming stop).
    EngineerConstruct { unit: i32, choice: String },
    /// `TCivMgr::HandleCivilianTileOrderAction`, restricted by the gateway to
    /// the core's own `CivilianTileAction::MoveUnit` classification (anything
    /// else — prospecting, development, rail, purchase — is reported, never
    /// silently executed).
    MoveCivilian { unit: i32, tile: u32 },
}

impl ActionKind {
    pub fn name(&self) -> &'static str {
        match self {
            Self::ConfirmCapitalSite { .. } => "confirm_capital_site",
            Self::NamePendingTown { .. } => "name_pending_town",
            Self::SkipCapitalSelection => "skip_capital_selection",
            Self::CloseNewspaper { .. } => "close_newspaper",
            Self::FinishPlayerOrders { .. } => "finish_player_orders",
            Self::AnswerDiplomacyOffer { .. } => "answer_diplomacy_offer",
            Self::AnswerDiplomacyWarJoin { .. } => "answer_diplomacy_war_join",
            Self::AnswerTradeOffer { .. } => "answer_trade_offer",
            Self::CloseTurnDealBook => "close_turn_deal_book",
            Self::AcknowledgeTechnologyReport => "acknowledge_technology_report",
            Self::CloseOpeningCinematic => "close_opening_cinematic",
            Self::Advance => "advance",
            Self::AutoResolveLandBattle => "auto_resolve_land_battle",
            Self::AutoResolveNavalBattle => "auto_resolve_naval_battle",
            Self::SetCityOrder { .. } => "set_city_order",
            Self::EngineerConstruct { .. } => "engineer_construct",
            Self::MoveCivilian { .. } => "move_civilian",
        }
    }
}

/// Retail construction dialog choice. The names are the retail dialog's
/// own (see the mapping comment on `ActionKind::EngineerConstruct`).
pub fn engineer_choice_ref(choice: &str) -> Option<imperialism_core::EngineerConstructionChoice> {
    use imperialism_core::EngineerConstructionChoice as C;
    match choice {
        "fort" => Some(C::Fort),
        "rail" => Some(C::Rail),
        "port" => Some(C::Port),
        _ => None,
    }
}

impl TryFrom<&CommandRequest> for ActionKind {
    type Error = String;

    fn try_from(req: &CommandRequest) -> Result<Self, String> {
        let a = &req.args;
        let b = |k: &str, d: bool| {
            a.get(k)
                .map(|v| v.as_bool().ok_or_else(|| format!("arg {k} must be a bool")))
                .unwrap_or(Ok(d))
        };
        match req.action.as_str() {
            "confirm_capital_site" => {
                let raw = a
                    .get("tile")
                    .and_then(|v| v.as_u64())
                    .ok_or("args.tile is required (tile index 0..6480)")?;
                let tile =
                    u32::try_from(raw).map_err(|_| "tile out of range (0..6480)".to_string())?;
                Ok(Self::ConfirmCapitalSite { tile })
            }
            "name_pending_town" => {
                let name = a
                    .get("name")
                    .and_then(|v| v.as_str())
                    .filter(|n| !n.is_empty())
                    .map(str::to_owned);
                let use_suggestion = b("use_suggestion", false)?;
                match (name, use_suggestion) {
                    (Some(n), _) => Ok(Self::NamePendingTown { name: Some(n), use_suggestion }),
                    (None, true) => Ok(Self::NamePendingTown { name: None, use_suggestion: true }),
                    (None, false) => Err(
                        "args.name (non-empty string) or args.use_suggestion (true) is required"
                            .to_owned(),
                    ),
                }
            }
            "skip_capital_selection" => Ok(Self::SkipCapitalSelection),
            "close_newspaper" => Ok(Self::CloseNewspaper {
                music: b("music", true)?,
            }),
            "finish_player_orders" => Ok(Self::FinishPlayerOrders {
                turn_alerts: b("turn_alerts", false)?,
            }),
            "answer_diplomacy_offer" => Ok(Self::AnswerDiplomacyOffer {
                accept: b("accept", false)?,
            }),
            "answer_diplomacy_war_join" => Ok(Self::AnswerDiplomacyWarJoin {
                accept: b("accept", false)?,
            }),
            "answer_trade_offer" => {
                let raw = a
                    .get("quantity")
                    .and_then(|v| v.as_i64())
                    .ok_or("args.quantity is required")?;
                let quantity =
                    i16::try_from(raw).map_err(|_| "quantity out of range".to_string())?;
                Ok(Self::AnswerTradeOffer {
                    quantity,
                    stop_buying: b("stop_buying", false)?,
                })
            }
            "close_turn_deal_book" => Ok(Self::CloseTurnDealBook),
            "acknowledge_technology_report" => Ok(Self::AcknowledgeTechnologyReport),
            "close_opening_cinematic" => Ok(Self::CloseOpeningCinematic),
            "advance" => Ok(Self::Advance),
            "auto_resolve_land_battle" => {
                if let Some(m) = a.as_object() {
                    if !m.is_empty() {
                        return Err("no args allowed".to_owned());
                    }
                }
                Ok(Self::AutoResolveLandBattle)
            }
            "auto_resolve_naval_battle" => {
                if let Some(m) = a.as_object() {
                    if !m.is_empty() {
                        return Err("no args allowed".to_owned());
                    }
                }
                Ok(Self::AutoResolveNavalBattle)
            }
            "engineer_construct" => {
                let unit = a
                    .get("unit")
                    .and_then(|v| v.as_i64())
                    .ok_or("args.unit is required (civilian unit id)")?;
                let choice = a
                    .get("choice")
                    .and_then(|v| v.as_str())
                    .ok_or("args.choice is required (fort|rail|port)")?;
                if engineer_choice_ref(choice).is_none() {
                    return Err(format!(
                        "unknown construction choice `{choice}` (v0: fort = depot construction, rail = fort construction, port)"
                    ));
                }
                Ok(Self::EngineerConstruct {
                    unit: i32::try_from(unit).map_err(|e| e.to_string())?,
                    choice: choice.to_owned(),
                })
            }
            "set_city_order" => {
                let order = a
                    .get("order")
                    .and_then(|v| v.as_str())
                    .filter(|s| !s.is_empty())
                    .ok_or("args.order is required (see city_order_ref for the v0 list)")?
                    .to_owned();
                let raw = a
                    .get("quantity")
                    .and_then(|v| v.as_i64())
                    .ok_or("args.quantity is required")?;
                let quantity = i16::try_from(raw).map_err(|_| "quantity out of range".to_string())?;
                Ok(Self::SetCityOrder { order, quantity })
            }
            "move_civilian" => {
                let unit = a
                    .get("unit")
                    .and_then(|v| v.as_i64())
                    .ok_or("args.unit is required (civilian unit id)")?;
                let tile = a
                    .get("tile")
                    .and_then(|v| v.as_u64())
                    .ok_or("args.tile is required (tile index 0..6480)")?;
                Ok(Self::MoveCivilian {
                    unit: i32::try_from(unit).map_err(|e| e.to_string())?,
                    tile: u32::try_from(tile).map_err(|_| "tile out of range (0..6480)".to_string())?,
                })
            }
            other => Err(format!("unknown action '{other}'")),
        }
    }
}
