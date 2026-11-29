//! Command parsing: JSON request -> typed `ActionKind`.
//!
//! The action vocabulary is intentionally small (v0): one entry per
//! interactive stop the core exposes. Each action carries its argument
//! values; validation against game state happens in the session (phase
//! gate + core validation), never here.

use imperialism_core::{NationId, TradeCommodity};
use serde::{Deserialize, Serialize};
use serde_json::Value;

/// Maps a gateway order name onto the upstream [`CityOrderId`]. v0 subset:
/// the nine manufactured items, food processing, power plant, transport
/// capacity and population growth — the retail city-order dialog's core
/// levers.
pub fn city_order_ref(order: &str) -> Option<imperialism_core::CityOrderId> {
    use imperialism_core::CityOrderId as Id;
    use imperialism_core::ManufacturedItem as Item;
    use imperialism_core::{
        CivilianUnitKind as Civ, ExpandableFacility as Fac, MilitaryRecruitmentCategory as Mil,
        ShipOrderSlot as Ship, TrainingLevel as Tr,
    };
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
        ("civilian_recruit", "miner") => Some(Id::CivilianRecruit(Civ::Miner)),
        ("civilian_recruit", "prospector") => Some(Id::CivilianRecruit(Civ::Prospector)),
        ("civilian_recruit", "farmer") => Some(Id::CivilianRecruit(Civ::Farmer)),
        ("civilian_recruit", "forester") => Some(Id::CivilianRecruit(Civ::Forester)),
        ("civilian_recruit", "engineer") => Some(Id::CivilianRecruit(Civ::Engineer)),
        ("civilian_recruit", "rancher") => Some(Id::CivilianRecruit(Civ::Rancher)),
        ("civilian_recruit", "fisherman") => Some(Id::CivilianRecruit(Civ::Fisherman)),
        ("civilian_recruit", "developer") => Some(Id::CivilianRecruit(Civ::Developer)),
        ("civilian_recruit", "driller") => Some(Id::CivilianRecruit(Civ::Driller)),
        ("military_recruit", "light_infantry") => Some(Id::MilitaryRecruit(Mil::LightInfantry)),
        ("military_recruit", "regular_infantry") => Some(Id::MilitaryRecruit(Mil::RegularInfantry)),
        ("military_recruit", "heavy_infantry") => Some(Id::MilitaryRecruit(Mil::HeavyInfantry)),
        ("military_recruit", "light_cavalry") => Some(Id::MilitaryRecruit(Mil::LightCavalry)),
        ("military_recruit", "heavy_cavalry") => Some(Id::MilitaryRecruit(Mil::HeavyCavalry)),
        ("military_recruit", "light_artillery") => Some(Id::MilitaryRecruit(Mil::LightArtillery)),
        ("military_recruit", "heavy_artillery") => Some(Id::MilitaryRecruit(Mil::HeavyArtillery)),
        ("military_recruit", "demolitionist") => Some(Id::MilitaryRecruit(Mil::Demolitionist)),
        ("ship", "merchant_early_primary") => Some(Id::Ship(Ship::MerchantEarlyPrimary)),
        ("ship", "merchant_early_secondary") => Some(Id::Ship(Ship::MerchantEarlySecondary)),
        ("ship", "merchant_advanced_primary") => Some(Id::Ship(Ship::MerchantAdvancedPrimary)),
        ("ship", "merchant_advanced_secondary") => Some(Id::Ship(Ship::MerchantAdvancedSecondary)),
        ("ship", "warship_early_primary") => Some(Id::Ship(Ship::WarshipEarlyPrimary)),
        ("ship", "warship_early_secondary") => Some(Id::Ship(Ship::WarshipEarlySecondary)),
        ("ship", "warship_advanced_primary") => Some(Id::Ship(Ship::WarshipAdvancedPrimary)),
        ("ship", "warship_advanced_secondary") => Some(Id::Ship(Ship::WarshipAdvancedSecondary)),
        ("training", "medium") => Some(Id::Training(Tr::Medium)),
        ("training", "high") => Some(Id::Training(Tr::High)),
        ("expansion", "textile_mill") => Some(Id::Expansion(Fac::TextileMill)),
        ("expansion", "clothing_factory") => Some(Id::Expansion(Fac::ClothingFactory)),
        ("expansion", "steel_mill") => Some(Id::Expansion(Fac::SteelMill)),
        ("expansion", "metalworks") => Some(Id::Expansion(Fac::Metalworks)),
        ("expansion", "lumber_mill") => Some(Id::Expansion(Fac::LumberMill)),
        ("expansion", "furniture_factory") => Some(Id::Expansion(Fac::FurnitureFactory)),
        ("expansion", "oil_refinery") => Some(Id::Expansion(Fac::OilRefinery)),
        _ => None,
    }
}

/// Maps a gateway commodity name onto the upstream [`TradeCommodity`].
/// Accepts the serde snake_case names and the retail display words the
/// market tables print ("cloth" for fabric, "canned food" for food).
pub fn trade_commodity_ref(name: &str) -> Option<imperialism_core::TradeCommodity> {
    use imperialism_core::TradeCommodity as C;
    let key = name.to_ascii_lowercase();
    match key.as_str() {
        "cotton" => Some(C::Cotton),
        "wool" => Some(C::Wool),
        "timber" => Some(C::Timber),
        "coal" => Some(C::Coal),
        "iron" => Some(C::Iron),
        "horses" => Some(C::Horses),
        "oil" => Some(C::Oil),
        "food" | "canned food" | "canned_food" => Some(C::Food),
        "fabric" | "cloth" => Some(C::Fabric),
        "lumber" => Some(C::Lumber),
        "paper" => Some(C::Paper),
        "steel" => Some(C::Steel),
        "fuel" => Some(C::Fuel),
        "clothing" => Some(C::Clothing),
        "furniture" => Some(C::Furniture),
        "hardware" => Some(C::Hardware),
        "arms" | "armaments" => Some(C::Arms),
        _ => None,
    }
}

/// The full retail commodity vocabulary in the market-table order
/// (the `TradeCommodity` enum order = the retail row order).
pub const ALL_COMMODITY_NAMES: [&str; 17] = [
    "cotton",
    "wool",
    "timber",
    "coal",
    "iron",
    "horses",
    "oil",
    "food",
    "fabric",
    "lumber",
    "paper",
    "steel",
    "fuel",
    "clothing",
    "furniture",
    "hardware",
    "arms",
];

/// The retail Bid and Orders screen: one line per commodity.
#[derive(Clone, Copy, Debug)]
pub enum TradeOrderKind {
    /// Clear the line (no buy bid, no sale).
    Clear,
    /// A standing buy bid (-1 in the core's potential ledger).
    Buy,
    /// A sale of `quantity` units (clamped to stock and the merchant
    /// capacity by the core).
    Sell,
}

/// The player orders on the diplomacy map (manual pp. 71-81). One entry
/// per the core's `DiplomacyMapAction` player subset; the core's own
/// validation decides applicability and rejection.
#[derive(Clone, Copy, Debug)]
pub enum DiplomacyOrderKind {
    /// Build a trade consulate ($500; mission level, both directions).
    Consulate,
    /// Build an embassy ($5,000; requires a consulate).
    Embassy,
    /// Post one of the four grant amounts, one-time or recurring
    /// (embassy-gated; replacing the matching grant withdraws it).
    Grant,
    /// Set a subsidy level on the seven-step ladder (consulate-gated).
    Subsidy,
    /// Boycott (clears any grant to the target; allied nations cannot be
    /// boycotted).
    Boycott,
    /// Non-aggression pact (minors, after an embassy; minors accept).
    NonAggressionPact,
    /// Alliance (great powers; the target answers — an offer to you is a
    /// decision card of its own).
    Alliance,
    /// Peace overture (requires an ongoing war; the target answers).
    Peace,
    /// Declaration of war (no gate beyond "not already at war").
    DeclareWar,
    /// F15: invite an eligible minor state to join your empire (the
    /// original's diplomacy-map "join the empire" order; the core's own
    /// `JoinEmpireRequiresMinor` validation decides eligibility, and the
    /// entanglement check applies like any treaty).
    Incorporate,
    /// F15: the colony-boycott flag (the original's `colony_boycott_flags`
    /// table, a separate order from the trade boycott: it blocks the
    /// target's colonies from trading with you).
    ColonyBoycott,
}

impl DiplomacyOrderKind {
    pub fn from_name(name: &str) -> Option<Self> {
        match name {
            "consulate" | "trade_consulate" | "build_consulate" => Some(Self::Consulate),
            "embassy" | "build_embassy" => Some(Self::Embassy),
            "grant" | "aid" | "diplomatic_grant" => Some(Self::Grant),
            "subsidy" | "trade_subsidy" => Some(Self::Subsidy),
            "boycott" => Some(Self::Boycott),
            "non_aggression_pact" | "npa" => Some(Self::NonAggressionPact),
            "alliance" => Some(Self::Alliance),
            "peace" | "peace_treaty" => Some(Self::Peace),
            "declare_war" | "war" => Some(Self::DeclareWar),
            "incorporate" | "join_empire" => Some(Self::Incorporate),
            "colony_boycott" => Some(Self::ColonyBoycott),
            _ => None,
        }
    }
}

/// The full retail order vocabulary in a stable, human-readable order.
/// Single source of truth for the read model and the command reference.
pub const ALL_ORDER_NAMES: [&str; 47] = [
    "item:fabric",
    "item:lumber",
    "item:paper",
    "item:steel",
    "item:fuel",
    "item:clothing",
    "item:furniture",
    "item:hardware",
    "item:arms",
    "food_processing",
    "power_plant",
    "transport_capacity",
    "population_growth",
    "civilian_recruit:miner",
    "civilian_recruit:prospector",
    "civilian_recruit:farmer",
    "civilian_recruit:forester",
    "civilian_recruit:engineer",
    "civilian_recruit:rancher",
    "civilian_recruit:fisherman",
    "civilian_recruit:developer",
    "civilian_recruit:driller",
    "military_recruit:light_infantry",
    "military_recruit:regular_infantry",
    "military_recruit:heavy_infantry",
    "military_recruit:light_cavalry",
    "military_recruit:heavy_cavalry",
    "military_recruit:light_artillery",
    "military_recruit:heavy_artillery",
    "military_recruit:demolitionist",
    "ship:merchant_early_primary",
    "ship:merchant_early_secondary",
    "ship:merchant_advanced_primary",
    "ship:merchant_advanced_secondary",
    "ship:warship_early_primary",
    "ship:warship_early_secondary",
    "ship:warship_advanced_primary",
    "ship:warship_advanced_secondary",
    "training:medium",
    "training:high",
    "expansion:textile_mill",
    "expansion:clothing_factory",
    "expansion:steel_mill",
    "expansion:metalworks",
    "expansion:lumber_mill",
    "expansion:furniture_factory",
    "expansion:oil_refinery",
];

#[derive(Debug, Serialize, Deserialize)]
#[serde(deny_unknown_fields)]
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
    /// F12: the session (generation) id the client last observed
    /// (optional). A replacement (new game / checkpoint load) rotates
    /// the session and resets the revision; this check catches the
    /// replacement that a revision check cannot (both sides at 0).
    #[serde(default)]
    pub expected_session_id: Option<u64>,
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
    CloseCouncilOfGovernors,
    CloseGameScore,
    CloseHighScores,
    ClosePostCombatReports,
    AcknowledgeGreatPowerLoss,
    Advance,
    /// Legacy alias for [`Self::ResolveLandBattle`] (P3 suites and the
    /// browser still speak the old name; both run the same named mode).
    AutoResolveLandBattle,
    /// Legacy alias for [`Self::ResolveNavalBattle`].
    AutoResolveNavalBattle,
    /// The P4 NAMED combat mode for land: the parked tactical battle stop
    /// is resolved by the Defence Minister (the original's "Auto" /
    /// Otto-Play — the reconstruction's `auto_resolve_land_battle`). This is
    /// the *tactical-delegated* mode, distinct from strategic resolution
    /// (manual p38); the receipt and the UI name it as such. Invoked only
    /// as an explicit player choice at the stop — never a hidden
    /// auto-advance.
    ResolveLandBattle,
    /// The P5 explicit choice that opens the parked tactical battle for
    /// interactive play: `synchronize_army_battle` creates the live battle,
    /// auto-plays the non-human side's deployment, and parks at the first
    /// unit the human controls. Idempotent (a second call on an open battle
    /// is a no-op). The battle can still end before the human's first input
    /// (forced/opponent actions) — the response carries that stop.
    PlayTacticalBattle,
    /// One click on the tactical battlefield: the core's own hover
    /// classifier (`hover_action`) decides what a click on `hex` does for
    /// the SELECTED unit of the active side — deploy / undeploy / move /
    /// dig (engineer trench) / mine (engineer dynamite on a fort wall) /
    /// rally (general onto a damaged friendly) / attack (or melee when
    /// adjacent) / done (the selected unit's own tile ends its action). The
    /// player never selects a unit out of turn: the initiative order does.
    /// Invalid clicks are the core's own `ArmyActionRejection`s, 422, no
    /// mutation.
    TacticalAction { hex: u32 },
    /// End Move: ends the action of the active (selected) unit and passes
    /// the turn order to the next unit (manual p84: required when you
    /// reserve fire or move only partway). During the deployment phase it
    /// advances to the next undeployed unit.
    TacticalEndMove,
    /// Jump to Target (manual p84): cycles the selected unit's attack
    /// target through the enemy units in range (`cycle_target`). Does not
    /// fire.
    TacticalCycleTarget,
    /// Otto-Play (manual pp86-87): the player's Defence Minister takes over
    /// the current side. During the deployment phase this delegates the
    /// deployment; in the live battle the side runs its own auto
    /// controller to the end of the battle. `auto_play_army_battle_side`
    /// — legal only while the active side is the human's and not already
    /// auto-played.
    TacticalDelegate,
    /// Retreat (manual p84): orders ALL of the player's forces to retreat,
    /// not just the active unit. `retreat_from_army_battle` pumps the
    /// battle to its terminal stop in one call; the outcome is the core's
    /// (a retreat is a loss of the fight — the receipt and the UI say so).
    TacticalRetreat,
    /// The P4 NAMED combat mode for naval: the live turn path resolves
    /// navy encounters with the original's strategic tier-attrition
    /// engine (no tactical view in the live flow). This is the *strategic
    /// resolution* mode (manual p38), named and disclosed.
    ResolveNavalBattle,
    /// A land order: a friendly redeploy between provinces (`hostile`
    /// false) or a hostile move/attack order (`hostile` true). Province
    /// scale, not tile scale — the army's own order shape, distinct from
    /// the civilian `move_civilian` tile move. The core's own validation
    /// (movement budget, port/sea access, sealift) is the legality gate.
    MoveArmy {
        from: u32,
        to: u32,
        hostile: bool,
    },
    /// Set the idle-order mode of a province's stationed units (the
    /// original's `dfnd`/`latr`/`done` toolbar modes): sleep (garrison
    /// standby), latr (select for movement), done (clear selection).
    SetArmyOrders { province: u32, mode: String },
    /// Toggle a single stationed unit ready (idle ↔ latr), the original's
    /// per-unit garrison checkbox. Militia is not selectable (the core
    /// ignores it).
    ReadyArmyUnit { unit: i32 },
    /// A navy order: submit a task-force order (sail/patrol/marines/
    /// blockade/repair/evade) to a target (none | zone | province).
    /// The core's own reachability rules are the legality gate; a
    /// rejected order is a clean 422 with a player-word reason.
    NavyOrder {
        force: u32,
        order: String,
        target: String,
        target_id: u32,
    },
    /// Set a task force's engagement level (the original's agr0-agr2:
    /// cautious/balanced/aggressive).
    NavyAggression { force: u32, aggression: String },
    /// Organize the loose warships of the human's nation sitting in an
    /// ocean zone into a task force (the original's zone/roster
    /// selection: `TTaskForce::Demand` + fill-from-loose-ships, all
    /// selected). This is the player action that makes navy orders
    /// possible — a fleet that has never been organized cannot be
    /// ordered. Returns the new force id.
    FormNavyForce { zone: u32 },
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
    /// the core's own `CivilianTileAction::MoveUnit` classification.
    /// Pure movement: immediate, no cost, no turn advance.
    MoveCivilian { unit: i32, tile: u32 },
    /// The same classifier's prospecting branch (the original's
    /// "click the tile with the prospector selected"): the unit moves onto
    /// the tile and spends one turn searching for a hidden deposit. No
    /// cost. Eligibility is the core's own (`civilian_target_eligible`):
    /// land, the search-capability gate, and not yet revealed to you.
    Prospect { unit: i32, tile: u32 },
    /// The same classifier's development branch: your specialist moves
    /// onto its own tile and raises the surface or extractive resource to
    /// the next class. Cost 100 / 1000 / 5000 by the target class (the
    /// core's own table, charged from the treasury up front), three turns
    /// of work. Cancellation refunds the same rate.
    DevelopResource { unit: i32, tile: u32 },
    /// The same classifier's rail branches: the engineer lays the rail
    /// link between its tile and the adjacent destination tile. Cost by
    /// the destination terrain (the core's own table, 100..400), one turn;
    /// the pending link is written on both tiles and the engineer moves
    /// over. Cancellation removes the pending link and refunds.
    BuildRail { unit: i32, tile: u32 },
    /// The same classifier's purchase branch: the developer buys foreign
    /// land carrying sellable resources. The retail dialog is two-stage
    /// (preview cost, confirm); the preview endpoint carries the cost and
    /// the core's own `confirm_developer_tile_purchase` re-checks
    /// eligibility and the treasury when this order arrives.
    PurchaseLand { unit: i32, tile: u32 },
    /// `TCivMgr::HandleCivilianReportDecision` cancel branch: the working
    /// or moving civilian returns to its order's source tile, its order
    /// resets to idle, and the work cost is refunded at the original rate
    /// (a pending rail link is removed first).
    CancelCivilianWork { unit: i32 },
    /// One line of the retail Bid and Offers screen: `set_player_trade_order`
    /// in the core. A `Buy` posts a standing -1 bid (max four simultaneous;
    /// oil and fuel require the advanced production capability); `Sell`
    /// posts an explicit quantity (the core clamps it to stock and merchant
    /// capacity); `Clear` resets the line. Does not advance the turn.
    SetTradeOrder {
        commodity: TradeCommodity,
        order: TradeOrderKind,
        quantity: i16,
    },
    /// One order on the diplomacy map. Maps onto the core's own player
    /// toggle functions (`toggle_player_diplomacy_*`), which carry the
    /// retail validation and the `proposalArrayMode` rejection codes. The
    /// entanglement confirmation (alliance with a nation entangled in other
    /// wars) is a separate decision: the first call returns
    /// `NeedsEntanglementConfirmation` and the order posts only when the
    /// caller confirms.
    DiplomacyOrder {
        target: NationId,
        kind: DiplomacyOrderKind,
        /// Grant amount in dollars (1000 / 3000 / 5000 / 10000).
        grant_amount: i32,
        /// Whether the grant repeats every turn.
        recurring: bool,
        /// Subsidy ladder step (95/90/75/50/25/0; the boycott is its own
        /// kind and ignores this).
        policy_score: i32,
        /// Entanglement confirmation for alliance-style treaties.
        confirm: bool,
    },
    /// F15: buy one of the 29 retail technologies with the diplomacy cash
    /// (the original's technology store, `toggle_technology_research`):
    /// the purchase is charged now, the status becomes Pending and the
    /// completion year is stamped; the capability lands when the core's
    /// technology phase processes the purchase. Cancellation is the
    /// companion `cancel_technology` (a refund back to NotStarted while
    /// the purchase is still unprocessed).
    PurchaseTechnology { technology: u8 },
    /// F15: cancel a Pending technology purchase (the original's refund
    /// branch of the same toggle: the purchase price comes back and the
    /// status returns to NotStarted; legal only before the capability
    /// has been applied).
    CancelTechnology { technology: u8 },
}

impl ActionKind {
    pub fn name(&self) -> &'static str {
        match self {
            Self::ConfirmCapitalSite { .. } => "confirm_capital_site",
            Self::NamePendingTown { .. } => "name_pending_town",
            Self::SkipCapitalSelection => "skip_capital_selection",
            Self::CloseNewspaper { .. } => "close_newspaper",
            Self::CloseCouncilOfGovernors => "close_council_of_governors",
            Self::CloseGameScore => "close_game_score",
            Self::CloseHighScores => "close_high_scores",
            Self::ClosePostCombatReports => "close_post_combat_reports",
            Self::AcknowledgeGreatPowerLoss => "acknowledge_great_power_loss",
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
            Self::ResolveLandBattle => "resolve_land_battle",
            Self::ResolveNavalBattle => "resolve_naval_battle",
            Self::PlayTacticalBattle => "play_tactical_battle",
            Self::TacticalAction { .. } => "tactical_action",
            Self::TacticalEndMove => "tactical_end_move",
            Self::TacticalCycleTarget => "tactical_cycle_target",
            Self::TacticalDelegate => "tactical_delegate",
            Self::TacticalRetreat => "tactical_retreat",
            Self::MoveArmy { .. } => "move_army",
            Self::SetArmyOrders { .. } => "set_army_orders",
            Self::ReadyArmyUnit { .. } => "ready_army_unit",
            Self::NavyOrder { .. } => "navy_order",
            Self::NavyAggression { .. } => "navy_aggression",
            Self::FormNavyForce { .. } => "form_navy_force",
            Self::SetCityOrder { .. } => "set_city_order",
            Self::EngineerConstruct { .. } => "engineer_construct",
            Self::MoveCivilian { .. } => "move_civilian",
            Self::Prospect { .. } => "prospect",
            Self::DevelopResource { .. } => "develop_resource",
            Self::BuildRail { .. } => "build_rail",
            Self::PurchaseLand { .. } => "purchase_land",
            Self::CancelCivilianWork { .. } => "cancel_civilian_work",
            Self::SetTradeOrder { .. } => "set_trade_order",
            Self::DiplomacyOrder { .. } => "diplomacy_order",
            Self::PurchaseTechnology { .. } => "purchase_technology",
            Self::CancelTechnology { .. } => "cancel_technology",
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

/// F16: each action's argument allowlist. The typed command surface
/// refuses unknown keys instead of ignoring them: a silent ignore
/// hides a typo in a machine contract, and the original's dialogs
/// never carry an argument this vocabulary does not.
fn allowed_args(action: &str) -> &'static [&'static str] {
    match action {
        "confirm_capital_site" => &["tile"],
        "name_pending_town" => &["name", "use_suggestion"],
        "skip_capital_selection" => &[],
        "close_newspaper" => &["music"],
        "finish_player_orders" => &["turn_alerts"],
        "answer_diplomacy_offer" => &["accept"],
        "answer_diplomacy_war_join" => &["accept"],
        "answer_trade_offer" => &["quantity", "stop_buying"],
        "close_turn_deal_book" => &[],
        "acknowledge_technology_report" => &[],
        "close_opening_cinematic" => &[],
        "close_council_of_governors" => &[],
        "close_game_score" => &[],
        "close_high_scores" => &[],
        "close_post_combat_reports" => &[],
        "acknowledge_great_power_loss" => &[],
        "advance" => &[],
        "auto_resolve_land_battle" => &[],
        "auto_resolve_naval_battle" => &[],
        "resolve_land_battle" => &[],
        "resolve_naval_battle" => &[],
        "play_tactical_battle" => &[],
        "tactical_action" => &["hex"],
        "tactical_end_move" => &[],
        "tactical_cycle_target" => &[],
        "tactical_delegate" => &[],
        "tactical_retreat" => &[],
        "move_army" => &["from", "to", "hostile"],
        "set_army_orders" => &["province", "mode"],
        "ready_army_unit" => &["unit"],
        "navy_order" => &["force", "order", "target", "target_id"],
        "navy_aggression" => &["force", "aggression"],
        "form_navy_force" => &["zone"],
        "set_city_order" => &["order", "quantity"],
        "engineer_construct" => &["unit", "choice"],
        "move_civilian" => &["unit", "tile"],
        "prospect" => &["unit", "tile"],
        "develop_resource" => &["unit", "tile"],
        "build_rail" => &["unit", "tile"],
        "purchase_land" => &["unit", "tile"],
        "cancel_civilian_work" => &["unit"],
        "set_trade_order" => &["commodity", "order", "quantity"],
        "diplomacy_order" => &[
            "target", "kind", "grant_amount", "recurring", "policy_score", "confirm",
        ],
        "purchase_technology" => &["technology"],
        "cancel_technology" => &["technology"],
        _ => &[],
    }
}

impl TryFrom<&CommandRequest> for ActionKind {
    type Error = String;

    fn try_from(req: &CommandRequest) -> Result<Self, String> {
        let a = &req.args;
        // F16: unknown argument keys are a rejection, not a silent
        // ignore (see allowed_args).
        if let Some(m) = a.as_object() {
            for k in m.keys() {
                if !allowed_args(req.action.as_str()).contains(&k.as_str()) {
                    return Err(format!("unknown arg '{}' for {}", k, req.action));
                }
            }
        }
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
            "close_council_of_governors" => Ok(Self::CloseCouncilOfGovernors),
            "close_game_score" => Ok(Self::CloseGameScore),
            "close_high_scores" => Ok(Self::CloseHighScores),
            "close_post_combat_reports" => Ok(Self::ClosePostCombatReports),
            "acknowledge_great_power_loss" => Ok(Self::AcknowledgeGreatPowerLoss),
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
            "resolve_land_battle" => {
                if let Some(m) = a.as_object() {
                    if !m.is_empty() {
                        return Err("no args allowed".to_owned());
                    }
                }
                Ok(Self::ResolveLandBattle)
            }
            "play_tactical_battle" => {
                if let Some(m) = a.as_object() {
                    if !m.is_empty() {
                        return Err("no args allowed".to_owned());
                    }
                }
                Ok(Self::PlayTacticalBattle)
            }
            "tactical_action" => {
                let raw = a
                    .get("hex")
                    .and_then(|v| v.as_u64())
                    .ok_or("args.hex is required (tactical grid index 0..435)".to_owned())?;
                let hex =
                    u32::try_from(raw).map_err(|_| "hex out of range (0..435)".to_string())?;
                if hex >= 435 {
                    return Err("hex out of range (0..435)".to_owned());
                }
                Ok(Self::TacticalAction { hex })
            }
            "tactical_end_move" => {
                if let Some(m) = a.as_object() {
                    if !m.is_empty() {
                        return Err("no args allowed".to_owned());
                    }
                }
                Ok(Self::TacticalEndMove)
            }
            "tactical_cycle_target" => {
                if let Some(m) = a.as_object() {
                    if !m.is_empty() {
                        return Err("no args allowed".to_owned());
                    }
                }
                Ok(Self::TacticalCycleTarget)
            }
            "tactical_delegate" => {
                if let Some(m) = a.as_object() {
                    if !m.is_empty() {
                        return Err("no args allowed".to_owned());
                    }
                }
                Ok(Self::TacticalDelegate)
            }
            "tactical_retreat" => {
                if let Some(m) = a.as_object() {
                    if !m.is_empty() {
                        return Err("no args allowed".to_owned());
                    }
                }
                Ok(Self::TacticalRetreat)
            }
            "resolve_naval_battle" => {
                if let Some(m) = a.as_object() {
                    if !m.is_empty() {
                        return Err("no args allowed".to_owned());
                    }
                }
                Ok(Self::ResolveNavalBattle)
            }
            "move_army" => {
                let from = a
                    .get("from")
                    .and_then(|v| v.as_u64())
                    .ok_or("args.from is required (source province id)")?;
                let to = a
                    .get("to")
                    .and_then(|v| v.as_u64())
                    .ok_or("args.to is required (destination province id)")?;
                Ok(Self::MoveArmy {
                    from: u32::try_from(from).map_err(|e| e.to_string())?,
                    to: u32::try_from(to).map_err(|e| e.to_string())?,
                    // F16: a non-bool "hostile" is a type error, not a
                    // silent default (the old and_then/unwrap_or read a
                    // string "true" as false).
                    hostile: b("hostile", false)?,
                })
            }
            "set_army_orders" => {
                let province = a
                    .get("province")
                    .and_then(|v| v.as_u64())
                    .ok_or("args.province is required (province id)")?;
                let mode = a
                    .get("mode")
                    .and_then(|v| v.as_str())
                    .ok_or("args.mode is required (sleep|latr|done)")?
                    .to_owned();
                Ok(Self::SetArmyOrders {
                    province: u32::try_from(province).map_err(|e| e.to_string())?,
                    mode,
                })
            }
            "ready_army_unit" => {
                let unit = a
                    .get("unit")
                    .and_then(|v| v.as_i64())
                    .ok_or("args.unit is required (military unit id)")?;
                Ok(Self::ReadyArmyUnit {
                    unit: i32::try_from(unit).map_err(|e| e.to_string())?,
                })
            }
            "navy_order" => {
                let force = a
                    .get("force")
                    .and_then(|v| v.as_u64())
                    .ok_or("args.force is required (task-force id)")?;
                let order = a
                    .get("order")
                    .and_then(|v| v.as_str())
                    .ok_or("args.order is required (sail|patrol|marines|blockade|repair|evade)")?
                    .to_owned();
                let target = a
                    .get("target")
                    .and_then(|v| v.as_str())
                    .unwrap_or("none")
                    .to_owned();
                let target_id = a
                    .get("target_id")
                    .and_then(|v| v.as_u64())
                    .unwrap_or(0);
                Ok(Self::NavyOrder {
                    force: u32::try_from(force).map_err(|e| e.to_string())?,
                    order,
                    target,
                    target_id: u32::try_from(target_id).map_err(|e| e.to_string())?,
                })
            }
            "navy_aggression" => {
                let force = a
                    .get("force")
                    .and_then(|v| v.as_u64())
                    .ok_or("args.force is required (task-force id)")?;
                let aggression = a
                    .get("aggression")
                    .and_then(|v| v.as_str())
                    .ok_or("args.aggression is required (cautious|balanced|aggressive)")?
                    .to_owned();
                Ok(Self::NavyAggression {
                    force: u32::try_from(force).map_err(|e| e.to_string())?,
                    aggression,
                })
            }
            "form_navy_force" => {
                let zone = a
                    .get("zone")
                    .and_then(|v| v.as_u64())
                    .ok_or("args.zone is required (ocean zone ordinal)")?;
                Ok(Self::FormNavyForce {
                    zone: u32::try_from(zone).map_err(|e| e.to_string())?,
                })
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
            "prospect" | "develop_resource" | "build_rail" | "purchase_land" => {
                let unit = a
                    .get("unit")
                    .and_then(|v| v.as_i64())
                    .ok_or("args.unit is required (civilian unit id)")?;
                let tile = a
                    .get("tile")
                    .and_then(|v| v.as_u64())
                    .ok_or("args.tile is required (tile index 0..6480)")?;
                let tile =
                    u32::try_from(tile).map_err(|_| "tile out of range (0..6480)".to_string())?;
                let unit = i32::try_from(unit).map_err(|e| e.to_string())?;
                match req.action.as_str() {
                    "prospect" => Ok(Self::Prospect { unit, tile }),
                    "develop_resource" => Ok(Self::DevelopResource { unit, tile }),
                    "build_rail" => Ok(Self::BuildRail { unit, tile }),
                    _ => Ok(Self::PurchaseLand { unit, tile }),
                }
            }
            "cancel_civilian_work" => {
                let unit = a
                    .get("unit")
                    .and_then(|v| v.as_i64())
                    .ok_or("args.unit is required (civilian unit id)")?;
                Ok(Self::CancelCivilianWork {
                    unit: i32::try_from(unit).map_err(|e| e.to_string())?,
                })
            }
            "set_trade_order" => {
                let commodity = a
                    .get("commodity")
                    .and_then(|v| v.as_str())
                    .and_then(trade_commodity_ref)
                    .ok_or_else(|| {
                        format!(
                            "args.commodity must be one of: {}",
                            ALL_COMMODITY_NAMES.join(", ")
                        )
                    })?;
                let order = match a.get("order").and_then(|v| v.as_str()).unwrap_or("") {
                    "clear" | "none" => TradeOrderKind::Clear,
                    "buy" => TradeOrderKind::Buy,
                    "sell" => TradeOrderKind::Sell,
                    other => {
                        return Err(format!(
                            "args.order must be clear|buy|sell (got `{other}`)"
                        ))
                    }
                };
                // F16: the quantity is typed end to end. The old
                // `.max(1) as i16` clamped 0 to 1 and wrapped 70000 to
                // a negative number; both are now clean 422s. Absent
                // means 1 (a buy line's default); the core still clamps
                // a sale to stock and merchant capacity.
                let quantity = match a.get("quantity") {
                    Some(v) => {
                        let raw = v
                            .as_i64()
                            .ok_or("args.quantity must be an integer")?;
                        if raw < 1 {
                            return Err("args.quantity must be >= 1".to_string());
                        }
                        i16::try_from(raw)
                            .map_err(|_| "args.quantity out of range (1..32767)".to_string())?
                    }
                    None => 1,
                };
                Ok(Self::SetTradeOrder { commodity, order, quantity })
            }
            "diplomacy_order" => {
                let raw = a
                    .get("target")
                    .and_then(|v| v.as_u64())
                    .ok_or("args.target is required (nation id 0..22)")?;
                // F16: the old `raw as u8` wrapped 256 to 0 (the
                // player's own nation) and 300 to 44; the u8 range is
                // checked explicitly now.
                let n = u8::try_from(raw).map_err(|_| {
                    "args.target out of range (0..22; 0-6 great powers, 7-22 minor states)".to_string()
                })?;
                let target = NationId::try_new(n).ok_or_else(|| {
                    "args.target out of range (0..22; 0-6 great powers, 7-22 minor states)"
                        .to_string()
                })?;
                let kind = a
                    .get("kind")
                    .and_then(|v| v.as_str())
                    .and_then(DiplomacyOrderKind::from_name)
                    .ok_or_else(|| {
                        format!(
                            "args.kind must be one of: consulate, embassy, grant, subsidy, boycott, non_aggression_pact, alliance, peace, declare_war, incorporate, colony_boycott"
                        )
                    })?;
                // F16: typed end to end — absent keeps the documented
                // default, present-but-wrong-typed is a 422 (the old
                // `as i32` wrapped large values; the old as_bool/
                // unwrap_or read a string as false).
                let grant_amount = match a.get("grant_amount") {
                    Some(v) => i32::try_from(
                        v.as_i64()
                            .ok_or("args.grant_amount must be an integer (1000/3000/5000/10000)")?,
                    )
                    .map_err(|_| "args.grant_amount out of range".to_string())?,
                    None => 1000,
                };
                let recurring = b("recurring", false)?;
                let policy_score = match a.get("policy_score") {
                    Some(v) => i32::try_from(
                        v.as_i64()
                            .ok_or("args.policy_score must be an integer (95/90/75/50/25/0)")?,
                    )
                    .map_err(|_| "args.policy_score out of range".to_string())?,
                    None => 95,
                };
                let confirm = b("confirm", false)?;
                Ok(Self::DiplomacyOrder {
                    target,
                    kind,
                    grant_amount,
                    recurring,
                    policy_score,
                    confirm,
                })
            }
            "purchase_technology" | "cancel_technology" => {
                // F15: the technology is the retail slot — either its
                // index (0..28, the save/oracle ordinal) or its
                // snake_case name ("oil_drilling", the serde spelling).
                let tech = match a.get("technology") {
                    Some(v) => v.as_u64().and_then(|i| {
                        imperialism_core::Technology::from_index(u8::try_from(i).ok()?)
                    })
                    .or_else(|| v.as_str().and_then(|s| {
                        serde_json::from_value::<imperialism_core::Technology>(
                            serde_json::json!(s),
                        )
                        .ok()
                    }))
                    .ok_or_else(|| {
                        "args.technology is required (slot index 0..28 or snake_case name, e.g. oil_drilling)"
                            .to_string()
                    })?,
                    None => {
                        return Err(
                            "args.technology is required (slot index 0..28 or snake_case name)"
                                .to_string()
                        )
                    }
                };
                if req.action == "purchase_technology" {
                    Ok(Self::PurchaseTechnology {
                        technology: tech.retail(),
                    })
                } else {
                    Ok(Self::CancelTechnology {
                        technology: tech.retail(),
                    })
                }
            }
            other => Err(format!("unknown action '{other}'")),
        }
    }
}
