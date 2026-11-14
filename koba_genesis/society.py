"""Advanced-world layer: civilization, economy, religion, crime and story.

This is deliberately a simulation, not a game-client integration.  It produces
typed events and state that a server adapter can translate into spawns, quests,
market prices or cinematic cues.
"""

from __future__ import annotations

import random
from dataclasses import dataclass, field

from .models import (
    CinematicCue,
    Civilization,
    Crime,
    CrossServerProfile,
    Culture,
    DiplomaticRelation,
    EmotionZone,
    Gang,
    GenesisEvent,
    Goal,
    Law,
    LifeStage,
    Market,
    Punishment,
    Quest,
    QuestStatus,
    QuestType,
    RelationState,
    Religion,
    Resource,
    Ritual,
    Squad,
    StoryArc,
    TradeRoute,
    WorldNPC,
)


def _clamp(value: float, low: float = 0.0, high: float = 100.0) -> float:
    return max(low, min(high, float(value)))


@dataclass(slots=True)
class SocietyEngine:
    seed: int
    civilizations: dict[str, Civilization] = field(default_factory=dict)
    laws: list[Law] = field(default_factory=list)
    relations: list[DiplomaticRelation] = field(default_factory=list)
    resources: dict[str, Resource] = field(default_factory=dict)
    markets: dict[str, Market] = field(default_factory=dict)
    routes: list[TradeRoute] = field(default_factory=list)
    religions: dict[str, Religion] = field(default_factory=dict)
    rituals: list[Ritual] = field(default_factory=list)
    npcs: dict[str, WorldNPC] = field(default_factory=dict)
    crimes: list[Crime] = field(default_factory=list)
    gangs: list[Gang] = field(default_factory=list)
    quests: list[Quest] = field(default_factory=list)
    zones: dict[str, EmotionZone] = field(default_factory=dict)
    cultures: dict[str, Culture] = field(default_factory=dict)
    arcs: list[StoryArc] = field(default_factory=list)
    squads: list[Squad] = field(default_factory=list)
    goals: list[Goal] = field(default_factory=list)
    cross_server: dict[str, CrossServerProfile] = field(default_factory=dict)
    cinematics: list[CinematicCue] = field(default_factory=list)
    last_birth_tick: int = -10_000
    last_crime_tick: int = -10_000
    last_ritual_tick: int = -10_000
    last_story_tick: int = -10_000
    last_squad_tick: int = -10_000

    # ------------------------------------------------------------------
    # Construction
    # ------------------------------------------------------------------
    @classmethod
    def demo(cls, seed: int = 7331) -> SocietyEngine:
        engine = cls(seed=seed)
        engine.civilizations = {
            "aethelgard": Civilization(
                id="aethelgard",
                name="Aethelgard Concord",
                ideology="mercantile",
                government_type="council",
                capital_zone_id="aethelgard_capital",
                population_estimate=4200,
                tech_level=62.0,
                stability=74.0,
                wealth=68.0,
            ),
            "obsidian": Civilization(
                id="obsidian",
                name="Obsidian Dominion",
                ideology="militaristic",
                government_type="monarchy",
                capital_zone_id="obsidian_capital",
                population_estimate=3600,
                tech_level=58.0,
                stability=59.0,
                wealth=55.0,
            ),
        }
        engine.laws = [
            Law("law:theft", "aethelgard", "Theft from a protected market", "theft", Punishment.FINE),
            Law("law:murder", "aethelgard", "Murder within the concord", "murder", Punishment.EXILE),
            Law("law:smuggling", "obsidian", "Smuggling outside the dominion", "smuggling", Punishment.IMPRISONMENT),
            Law("law:treason", "obsidian", "Treason against the throne", "treason", Punishment.EXECUTION),
        ]
        engine.relations = [
            DiplomaticRelation("aethelgard", "obsidian", -18.0, RelationState.PEACE),
        ]
        engine.resources = {
            "scrap": Resource("scrap", "Scrap", 0.2, 12.0),
            "lowgrade": Resource("lowgrade", "Low Grade Fuel", 0.4, 28.0),
            "hqm": Resource("hqm", "High Quality Metal", 0.8, 95.0),
            "food": Resource("food", "Food", 0.25, 18.0),
        }
        engine.markets = {
            "aethelgard_market": Market(
                id="aethelgard_market",
                zone_id="aethelgard_capital",
                civilization_id="aethelgard",
                resource_stock={"scrap": 420.0, "lowgrade": 180.0, "hqm": 60.0, "food": 300.0},
                demand={"scrap": 310.0, "lowgrade": 220.0, "hqm": 90.0, "food": 250.0},
            ),
            "obsidian_market": Market(
                id="obsidian_market",
                zone_id="obsidian_capital",
                civilization_id="obsidian",
                resource_stock={"scrap": 260.0, "lowgrade": 310.0, "hqm": 95.0, "food": 130.0},
                demand={"scrap": 350.0, "lowgrade": 170.0, "hqm": 130.0, "food": 330.0},
            ),
            "solaris_market": Market(
                id="solaris_market",
                zone_id="solaris_bazaar",
                civilization_id="aethelgard",
                resource_stock={"scrap": 140.0, "lowgrade": 80.0, "hqm": 25.0, "food": 90.0},
                demand={"scrap": 220.0, "lowgrade": 160.0, "hqm": 80.0, "food": 240.0},
            ),
        }
        engine.routes = [
            TradeRoute("route:scrap", "aethelgard_market", "obsidian_market", 0.24, 2, "scrap", 35.0),
            TradeRoute("route:food", "aethelgard_market", "solaris_market", 0.18, 2, "food", 28.0),
        ]
        engine.religions = {
            "dawn": Religion(
                "dawn",
                "The Dawn Chorus",
                "The First Light",
                "peaceful",
                ("aethelgard_capital",),
                ("obsidian_capital",),
                ("dawn_chant",),
                ("ember",),
            ),
            "ember": Religion(
                "ember",
                "The Ember Code",
                "The Furnace",
                "sacrificial",
                ("obsidian_capital",),
                ("aethelgard_capital",),
                ("ember_offering",),
                ("dawn",),
            ),
        }
        engine.rituals = [
            Ritual("dawn_chant", "dawn", "Chant of First Light", "daily", "courage", 7.0, 5.0),
            Ritual("ember_offering", "ember", "Offering to the Furnace", "daily", "aggression", 3.0, 1.0),
        ]
        engine.zones = {
            "aethelgard_capital": EmotionZone(
                "aethelgard_capital",
                fear=8.0,
                anger=9.0,
                grief=4.0,
                joy=42.0,
                awe=28.0,
                neighbours=("cryos_frontier", "solaris_bazaar"),
            ),
            "obsidian_capital": EmotionZone(
                "obsidian_capital",
                fear=24.0,
                anger=28.0,
                grief=16.0,
                joy=18.0,
                awe=34.0,
                neighbours=("solaris_bazaar",),
            ),
            "cryos_frontier": EmotionZone(
                "cryos_frontier",
                fear=21.0,
                anger=10.0,
                grief=12.0,
                joy=20.0,
                awe=19.0,
                neighbours=("aethelgard_capital", "solaris_bazaar"),
            ),
            "solaris_bazaar": EmotionZone(
                "solaris_bazaar",
                fear=14.0,
                anger=22.0,
                grief=8.0,
                joy=35.0,
                awe=12.0,
                neighbours=("aethelgard_capital", "obsidian_capital", "cryos_frontier"),
            ),
        }
        engine.cultures = {
            "aethelgard": Culture(
                "aethelgard",
                "Concord Weave",
                "soft vowels and civic titles",
                "dyed linen and brass",
                "white stone and glass",
                "flutes and bells",
                "meditative",
                "bread, fish and orchard fruit",
                {"hospitality": 0.7, "bravery": 0.45, "cruelty": 0.15},
            ),
            "obsidian": Culture(
                "obsidian",
                "Ember Court",
                "hard consonants and furnace names",
                "ash leather and iron",
                "basalt and riveted steel",
                "drums and horns",
                "sacrificial",
                "smoked meat and root stew",
                {"hospitality": 0.25, "bravery": 0.7, "cruelty": 0.52},
            ),
        }
        engine.gangs = [
            Gang("gang:rust_saints", "Rust Saints", ("solaris_bazaar",), (), "smuggling"),
            Gang("gang:ash_marks", "Ash Marks", ("obsidian_capital",), (), "extortion"),
        ]
        engine._seed_npcs()
        return engine

    def _seed_npcs(self) -> None:
        rng = random.Random(self.seed + 41)
        given = (
            "Mara",
            "Ilyan",
            "Soren",
            "Vesna",
            "Tomas",
            "Nadia",
            "Rook",
            "Elian",
            "Kestrel",
            "Vale",
            "Anya",
            "Dax",
        )
        zones = {
            "aethelgard": ("aethelgard_capital", "cryos_frontier"),
            "obsidian": ("obsidian_capital", "solaris_bazaar"),
        }
        for index in range(12):
            civilization = "aethelgard" if index % 2 == 0 else "obsidian"
            zone = zones[civilization][index % 2]
            religion = "dawn" if civilization == "aethelgard" else "ember"
            npc_id = f"npc:{index + 1:02d}"
            self.npcs[npc_id] = WorldNPC(
                id=npc_id,
                name=given[index],
                civilization_id=civilization,
                zone_id=zone,
                religion_id=religion,
                age=rng.uniform(18.0, 64.0),
                parents=(),
                children=(),
                legacy_score=rng.uniform(0.0, 12.0),
                piety=rng.uniform(0.18, 0.9),
                zealotry=rng.uniform(0.0, 0.6),
            )
        self.gangs[0].members = ("npc:02", "npc:08", "npc:12")
        self.gangs[1].members = ("npc:03", "npc:09")

    # ------------------------------------------------------------------
    # Helpers
    # ------------------------------------------------------------------
    def relation(self, a: str, b: str) -> DiplomaticRelation:
        for relation in self.relations:
            if {relation.civ_a_id, relation.civ_b_id} == {a, b}:
                return relation
        relation = DiplomaticRelation(a, b)
        self.relations.append(relation)
        return relation

    def declare_war(self, a: str, b: str, tick: int = 0) -> DiplomaticRelation:
        relation = self.relation(a, b)
        relation.state = RelationState.WAR
        relation.relation_score = min(relation.relation_score, -55.0)
        relation.last_change = tick
        for civ_id in (a, b):
            if civ_id in self.civilizations:
                self.civilizations[civ_id].stability = _clamp(
                    self.civilizations[civ_id].stability - 4.0
                )
        return relation

    def market_price(self, market_id: str, resource_id: str) -> float:
        market = self.markets[market_id]
        return float(market.buy_price.get(resource_id, 0.0))

    def zone_emotion(self, zone_id: str) -> EmotionZone:
        zone = self.zones.get(zone_id)
        if zone is None:
            zone = EmotionZone(zone_id)
            self.zones[zone_id] = zone
        return zone

    def apply_zone_event(self, zone_id: str, kind: str, intensity: float) -> None:
        zone = self.zone_emotion(zone_id)
        amount = _clamp(intensity, 0.0, 1.0) * 24.0
        if kind in {"death", "raid", "disaster", "crime"}:
            zone.fear += amount
            zone.grief += amount * 0.6
        if kind in {"betrayal", "crime", "war"}:
            zone.anger += amount * 0.9
        if kind in {"ritual", "festival"}:
            zone.awe += amount
            zone.joy += amount * 0.6
        if kind in {"victory", "rescue"}:
            zone.joy += amount
            zone.fear -= amount * 0.3
        self.zones[zone_id] = zone.clamped()

    # ------------------------------------------------------------------
    # Main loop
    # ------------------------------------------------------------------
    def tick(self, *, tick: int, external_events: list[GenesisEvent] | None = None) -> list[GenesisEvent]:
        events: list[GenesisEvent] = []
        for item in external_events or []:
            handled = False
            if item.kind in {"war", "declare_war"} and item.actor in self.civilizations:
                target = item.target if item.target in self.civilizations else ""
                if target:
                    self.declare_war(item.actor, target, item.tick)
                    events.append(
                        self._event(
                            item.tick,
                            "war",
                            item.actor,
                            target=target,
                            zone_id=item.zone_id,
                            payload={"state": "war"},
                        )
                    )
                    handled = True
            elif item.kind == "truce" and item.actor in self.civilizations:
                target = item.target if item.target in self.civilizations else ""
                if target:
                    relation = self.relation(item.actor, target)
                    relation.state = RelationState.TRUCE
                    relation.relation_score = max(relation.relation_score, -20.0)
                    relation.last_change = item.tick
                    events.append(
                        self._event(
                            item.tick,
                            "truce",
                            item.actor,
                            target=target,
                            zone_id=item.zone_id,
                            payload={"state": "truce"},
                        )
                    )
                    handled = True
            if item.zone_id:
                self.apply_zone_event(item.zone_id, item.kind, float(item.payload.get("intensity", 0.5)))
            if not handled:
                events.append(
                    self._event(
                        item.tick,
                        item.kind,
                        item.actor,
                        target=item.target,
                        zone_id=item.zone_id,
                        payload=item.payload,
                        visibility=item.visibility,
                    )
                )
        self._tick_economy(tick, events)
        self._tick_religion(tick, events)
        self._tick_crime(tick, events)
        self._tick_lifecycle(tick, events)
        self._tick_governance(tick, events)
        self._tick_emotions(tick, events)
        self._tick_goals(tick, events)
        self._tick_squads(tick, events)
        self._tick_story(tick, events)
        return events

    def _event(
        self,
        tick: int,
        kind: str,
        actor: str,
        *,
        zone_id: str = "",
        target: str = "",
        payload: dict | None = None,
        visibility: str = "public",
    ) -> GenesisEvent:
        return GenesisEvent(
            tick=tick,
            kind=kind,
            actor=actor,
            target=target,
            zone_id=zone_id,
            payload=payload or {},
            visibility=visibility,
        )

    # ------------------------------------------------------------------
    # Economy
    # ------------------------------------------------------------------
    def _tick_economy(self, tick: int, events: list[GenesisEvent]) -> None:
        rng = random.Random(f"{self.seed}:{tick}:economy")
        war_demand = 1.0 + 0.25 * sum(
            1 for relation in self.relations if relation.state == RelationState.WAR
        )
        for market in self.markets.values():
            civ = self.civilizations.get(market.civilization_id)
            tech = civ.tech_level / 100.0 if civ else 0.4
            for resource_id, resource in self.resources.items():
                stock = market.resource_stock.get(resource_id, 20.0)
                demand = market.demand.get(resource_id, resource.base_value)
                production = 3.0 + 8.0 * tech + rng.random() * 3.0
                consumption = max(1.0, demand * 0.055)
                stock = max(0.0, stock + production - consumption)
                target_demand = resource.base_value * 2.0 * war_demand
                demand = max(1.0, demand * 0.985 + target_demand * 0.015)
                market.resource_stock[resource_id] = round(stock, 3)
                market.demand[resource_id] = round(demand, 3)
                pressure = demand / max(stock, 1.0)
                buy = resource.base_value * max(0.35, min(4.2, pressure))
                market.buy_price[resource_id] = round(buy, 3)
                market.sell_price[resource_id] = round(buy * market.margin_factor, 3)
            if civ:
                civ.wealth = _clamp(civ.wealth + 0.03 - (0.08 if war_demand > 1.0 else 0.0))

        for route in self.routes:
            route.progress += 1
            if route.progress < max(1, route.travel_time):
                continue
            route.progress = 0
            rng = random.Random(f"{self.seed}:{tick}:{route.id}:caravan")
            if rng.random() < route.risk_level:
                self.apply_zone_event(
                    self.markets[route.from_market_id].zone_id, "raid", 0.45
                )
                events.append(
                    self._event(
                        tick,
                        "caravan_ambushed",
                        route.id,
                        payload={"route": route.id, "cargo": route.cargo_resource},
                    )
                )
                continue
            destination = self.markets[route.to_market_id]
            destination.resource_stock[route.cargo_resource] = round(
                destination.resource_stock.get(route.cargo_resource, 0.0) + route.cargo_quantity,
                3,
            )
            origin = self.markets[route.from_market_id]
            origin.resource_stock[route.cargo_resource] = max(
                0.0, origin.resource_stock.get(route.cargo_resource, 0.0) - route.cargo_quantity
            )
            events.append(
                self._event(
                    tick,
                    "caravan_arrived",
                    route.id,
                    payload={
                        "route": route.id,
                        "market": destination.id,
                        "cargo": route.cargo_resource,
                        "quantity": route.cargo_quantity,
                    },
                )
            )

        for market in self.markets.values():
            for resource_id, stock in market.resource_stock.items():
                if stock < 8.0 and not any(
                    quest.type == QuestType.FETCH and quest.target == f"{market.id}:{resource_id}"
                    for quest in self.quests
                    if quest.status == QuestStatus.OFFERED
                ):
                    self.generate_quest(
                        tick,
                        QuestType.FETCH,
                        f"{market.id}:{resource_id}",
                        title=f"Restock {self.resources[resource_id].name} at {market.id}",
                        difficulty=0.35,
                    )

    # ------------------------------------------------------------------
    # Religion
    # ------------------------------------------------------------------
    def _tick_religion(self, tick: int, events: list[GenesisEvent]) -> None:
        if tick - self.last_ritual_tick < 4:
            return
        self.last_ritual_tick = tick
        for ritual in self.rituals:
            followers = [
                npc
                for npc in self.npcs.values()
                if npc.religion_id == ritual.religion_id and npc.life_stage != LifeStage.DEAD
            ]
            if not followers:
                continue
            piety = sum(npc.piety for npc in followers) / len(followers)
            if piety < 0.25:
                continue
            zone_id = followers[0].zone_id
            self.apply_zone_event(zone_id, "ritual", 0.25 + piety * 0.35)
            events.append(
                self._event(
                    tick,
                    "ritual",
                    ritual.id,
                    zone_id=zone_id,
                    payload={"religion": ritual.religion_id, "followers": len(followers), "effect": ritual.effect},
                )
            )
            for religion in self.religions.values():
                if religion.id in self.religions.get(ritual.religion_id, religion).enemy_religions:
                    other = [
                        npc
                        for npc in self.npcs.values()
                        if npc.zone_id == zone_id and npc.religion_id == religion.id
                    ]
                    if other:
                        self.apply_zone_event(zone_id, "betrayal", 0.12)
                        events.append(
                            self._event(
                                tick,
                                "religious_tension",
                                ritual.id,
                                zone_id=zone_id,
                                target=religion.id,
                                payload={"zone": zone_id, "followers": len(other)},
                            )
                        )
            if piety > 0.7 and tick % 12 == 0:
                events.append(
                    self._event(
                        tick,
                        "religious_schism",
                        ritual.religion_id,
                        zone_id=zone_id,
                        payload={"piety": round(piety, 3)},
                    )
                )

    # ------------------------------------------------------------------
    # Crime and law
    # ------------------------------------------------------------------
    def _tick_crime(self, tick: int, events: list[GenesisEvent]) -> None:
        if tick - self.last_crime_tick < 3:
            return
        self.last_crime_tick = tick
        rng = random.Random(f"{self.seed}:{tick}:crime")
        living = [npc for npc in self.npcs.values() if npc.life_stage != LifeStage.DEAD]
        if len(living) < 2:
            return
        for civ in self.civilizations.values():
            zone = self.zone_emotion(civ.capital_zone_id)
            poverty = max(0.0, (55.0 - civ.wealth) / 55.0)
            anger_pressure = zone.anger / 100.0
            gang_pressure = 0.25 if any(civ.capital_zone_id in gang.territory_zones for gang in self.gangs) else 0.0
            chance = min(0.85, 0.16 + poverty * 0.35 + anger_pressure * 0.25 + gang_pressure)
            if rng.random() > chance:
                continue
            perpetrator = living[rng.randrange(len(living))]
            victim = living[rng.randrange(len(living))]
            if perpetrator.id == victim.id:
                victim = living[(living.index(victim) + 1) % len(living)]
            crime_type = ("theft", "smuggling", "murder", "treason")[
                rng.randrange(4)
            ]
            guard_presence = max(0.05, civ.stability / 100.0)
            detected = rng.random() < guard_presence * 0.8
            crime = Crime(
                id=f"crime:{tick}:{civ.id}",
                type=crime_type,
                perpetrator_id=perpetrator.id,
                victim_id=victim.id,
                zone_id=perpetrator.zone_id,
                detected=detected,
                tick=tick,
            )
            if detected:
                law = next((law for law in self.laws if law.crime_type == crime_type), None)
                if law:
                    crime.punishment_applied = True
                    if law.punishment == Punishment.EXECUTION:
                        self._kill_npc(perpetrator, "execution", tick)
                    elif law.punishment == Punishment.EXILE:
                        perpetrator.zone_id = "cryos_frontier"
                    civ.stability = _clamp(civ.stability + 0.4)
                    self.apply_zone_event(perpetrator.zone_id, "death" if law.punishment == Punishment.EXECUTION else "crime", 0.25)
                events.append(
                    self._event(
                        tick,
                        "crime_punished",
                        perpetrator.id,
                        zone_id=perpetrator.zone_id,
                        target=victim.id,
                        payload={"crime": crime_type, "punishment": law.punishment.value if law else "none"},
                    )
                )
            else:
                civ.stability = _clamp(civ.stability - 0.25)
                self.apply_zone_event(perpetrator.zone_id, "crime", 0.18)
                events.append(
                    self._event(
                        tick,
                        "crime",
                        perpetrator.id,
                        zone_id=perpetrator.zone_id,
                        target=victim.id,
                        payload={"crime": crime_type, "detected": False},
                    )
                )
            self.crimes.append(crime)
        if len(self.crimes) > 200:
            del self.crimes[:-200]

    # ------------------------------------------------------------------
    # Life cycle
    # ------------------------------------------------------------------
    def _kill_npc(self, npc: WorldNPC, cause: str, tick: int) -> None:
        npc.life_stage = LifeStage.DEAD
        npc.cause_of_death = cause
        npc.legacy_score += 2.0 if cause == "execution" else 0.5
        zone = self.zone_emotion(npc.zone_id)
        zone.grief += 8.0
        zone.fear += 5.0
        self.zones[npc.zone_id] = zone.clamped()

    def _tick_lifecycle(self, tick: int, events: list[GenesisEvent]) -> None:
        for npc in list(self.npcs.values()):
            if npc.life_stage == LifeStage.DEAD:
                continue
            npc.age += 0.02
            if npc.age < 16:
                npc.life_stage = LifeStage.CHILD
            elif npc.age < 30:
                npc.life_stage = LifeStage.YOUNG_ADULT
            elif npc.age < 58:
                npc.life_stage = LifeStage.ADULT
            else:
                npc.life_stage = LifeStage.ELDER
            if npc.age > 78:
                self._kill_npc(npc, "old_age", tick)
                events.append(
                    self._event(
                        tick,
                        "death",
                        npc.id,
                        zone_id=npc.zone_id,
                        payload={"cause": "old_age", "legacy": round(npc.legacy_score, 2)},
                    )
                )
        if tick - self.last_birth_tick < 12:
            return
        self.last_birth_tick = tick
        rng = random.Random(f"{self.seed}:{tick}:birth")
        for civ in self.civilizations.values():
            if civ.stability < 35.0 or civ.wealth < 20.0:
                continue
            candidates = [
                npc
                for npc in self.npcs.values()
                if npc.civilization_id == civ.id
                and npc.life_stage in {LifeStage.YOUNG_ADULT, LifeStage.ADULT}
            ]
            if len(candidates) < 2 or rng.random() > 0.25:
                continue
            parents = rng.sample(candidates, 2)
            child_id = f"npc:{len(self.npcs) + 1:03d}"
            child = WorldNPC(
                id=child_id,
                name=f"Kin of {parents[0].name}",
                civilization_id=civ.id,
                zone_id=parents[0].zone_id,
                religion_id=parents[0].religion_id,
                age=0.0,
                life_stage=LifeStage.CHILD,
                parents=(parents[0].id, parents[1].id),
                legacy_score=(parents[0].legacy_score + parents[1].legacy_score) * 0.15,
                piety=(parents[0].piety + parents[1].piety) * 0.5,
                zealotry=(parents[0].zealotry + parents[1].zealotry) * 0.5,
            )
            self.npcs[child_id] = child
            parents[0].children = (*parents[0].children, child_id)
            parents[1].children = (*parents[1].children, child_id)
            events.append(
                self._event(
                    tick,
                    "birth",
                    child_id,
                    zone_id=child.zone_id,
                    payload={"parents": [parents[0].id, parents[1].id], "civilization": civ.id},
                )
            )

    # ------------------------------------------------------------------
    # Civilization and diplomacy
    # ------------------------------------------------------------------
    def _tick_governance(self, tick: int, events: list[GenesisEvent]) -> None:
        recent_crimes = [crime for crime in self.crimes if tick - crime.tick <= 12]
        for civ in self.civilizations.values():
            crime_rate = len([crime for crime in recent_crimes if crime.zone_id == civ.capital_zone_id]) / 10.0
            wars = sum(
                1
                for relation in self.relations
                if relation.state == RelationState.WAR
                and civ.id in {relation.civ_a_id, relation.civ_b_id}
            )
            markets = [m for m in self.markets.values() if m.civilization_id == civ.id]
            famine = sum(
                1
                for market in markets
                for resource_id, stock in market.resource_stock.items()
                if resource_id == "food" and stock < 45.0
            )
            zone = self.zone_emotion(civ.capital_zone_id)
            religious_unrest = max(0.0, (zone.anger - zone.joy) / 100.0)
            civ.stability = _clamp(
                civ.stability
                + 0.18
                - crime_rate * 1.1
                - wars * 0.8
                - famine * 0.4
                - religious_unrest * 0.5
            )
            civ.wealth = _clamp(civ.wealth - wars * 0.12 + (0.08 if not famine else -0.18))
            civ.tech_level = _clamp(civ.tech_level + 0.015)
            if civ.stability < 18.0:
                events.append(
                    self._event(
                        tick,
                        "regime_change",
                        civ.id,
                        zone_id=civ.capital_zone_id,
                        payload={"stability": round(civ.stability, 2), "government": civ.government_type},
                    )
                )
                civ.stability = 45.0
                civ.government_type = "council" if civ.government_type != "council" else "tribal"
        for relation in self.relations:
            if relation.state == RelationState.WAR:
                relation.relation_score = _clamp(relation.relation_score - 0.4, -100.0, 100.0)
                if relation.relation_score < -80.0 and tick % 20 == 0:
                    relation.state = RelationState.TRUCE
                    relation.last_change = tick
                    events.append(
                        self._event(tick, "truce", relation.civ_a_id, target=relation.civ_b_id)
                    )
            else:
                relation.relation_score = _clamp(relation.relation_score * 0.998, -100.0, 100.0)

    # ------------------------------------------------------------------
    # Emotional map
    # ------------------------------------------------------------------
    def _tick_emotions(self, tick: int, events: list[GenesisEvent]) -> None:
        for zone in self.zones.values():
            zone.fear *= 0.992
            zone.anger *= 0.991
            zone.grief *= 0.994
            zone.joy = zone.joy * 0.997 + 0.6
            zone.awe *= 0.996
            self.zones[zone.zone_id] = zone.clamped()
        for zone in list(self.zones.values()):
            for neighbour_id in zone.neighbours:
                neighbour = self.zones.get(neighbour_id)
                if neighbour is None:
                    continue
                for attribute in ("fear", "anger", "grief", "joy", "awe"):
                    left = getattr(zone, attribute)
                    right = getattr(neighbour, attribute)
                    setattr(zone, attribute, left * 0.994 + right * 0.006)
                    setattr(neighbour, attribute, right * 0.994 + left * 0.006)
        self.zones = {key: value.clamped() for key, value in self.zones.items()}
        if tick % 8 == 0:
            for zone in self.zones.values():
                if zone.fear > 65.0:
                    events.append(
                        self._event(
                            tick,
                            "panic",
                            zone.zone_id,
                            zone_id=zone.zone_id,
                            payload={"fear": round(zone.fear, 2)},
                        )
                    )
                if zone.awe > 70.0:
                    events.append(
                        self._event(
                            tick,
                            "pilgrimage",
                            zone.zone_id,
                            zone_id=zone.zone_id,
                            payload={"awe": round(zone.awe, 2)},
                        )
                    )

    # ------------------------------------------------------------------
    # Culture, goals and cooperation
    # ------------------------------------------------------------------
    def _tick_goals(self, tick: int, events: list[GenesisEvent]) -> None:
        active_by_npc: dict[str, int] = {}
        for goal in self.goals:
            if goal.expires_tick is None or tick <= goal.expires_tick:
                active_by_npc[goal.npc_id] = active_by_npc.get(goal.npc_id, 0) + 1
        rng = random.Random(f"{self.seed}:{tick}:goals")
        for npc in self.npcs.values():
            if npc.life_stage == LifeStage.DEAD or active_by_npc.get(npc.id, 0) >= 2:
                continue
            kind = rng.choice(
                ("wealth", "leadership", "revenge", "territory", "devotion", "protect")
            )
            if npc.personality.aggression > 0.65:
                kind = "revenge"
            elif npc.piety > 0.7:
                kind = "devotion"
            elif npc.personality.empathy > 0.7:
                kind = "protect"
            self.goals.append(
                Goal(
                    id=f"goal:{npc.id}:{tick}",
                    npc_id=npc.id,
                    type=kind,
                    priority=round(35.0 + npc.personality.bravery * 50.0, 2),
                    target=npc.zone_id,
                    created_tick=tick,
                    expires_tick=tick + 30,
                )
            )
            active_by_npc[npc.id] = active_by_npc.get(npc.id, 0) + 1

        for civ in self.civilizations.values():
            culture = self.cultures.get(civ.id)
            if culture is None:
                continue
            war = any(
                relation.state == RelationState.WAR and civ.id in {relation.civ_a_id, relation.civ_b_id}
                for relation in self.relations
            )
            culture.behavioural_bias["bravery"] = _clamp(
                culture.behavioural_bias.get("bravery", 0.5) + (0.004 if war else -0.001), 0.0, 1.0
            )
            culture.behavioural_bias["cruelty"] = _clamp(
                culture.behavioural_bias.get("cruelty", 0.3)
                + (0.003 if civ.stability < 35.0 else -0.001),
                0.0,
                1.0,
            )
            if civ.wealth > 75.0:
                culture.behavioural_bias["hospitality"] = _clamp(
                    culture.behavioural_bias.get("hospitality", 0.5) + 0.002, 0.0, 1.0
                )

    def _tick_squads(self, tick: int, events: list[GenesisEvent]) -> None:
        if tick - self.last_squad_tick < 10:
            return
        self.last_squad_tick = tick
        war = any(relation.state == RelationState.WAR for relation in self.relations)
        if not war and not any(crime.detected for crime in self.crimes[-5:]):
            return
        by_zone: dict[str, list[WorldNPC]] = {}
        for npc in self.npcs.values():
            if npc.life_stage in {LifeStage.ADULT, LifeStage.YOUNG_ADULT}:
                by_zone.setdefault(npc.zone_id, []).append(npc)
        for zone_id, members in sorted(by_zone.items()):
            if len(members) < 3:
                continue
            squad = Squad(
                id=f"squad:{zone_id}:{tick}",
                members=tuple(npc.id for npc in members[:4]),
                leader_npc_id=members[0].id,
                role="defend" if not war else "assault",
                target=zone_id,
            )
            self.squads.append(squad)
            events.append(
                self._event(
                    tick,
                    "squad_formed",
                    squad.id,
                    zone_id=zone_id,
                    payload={"leader": squad.leader_npc_id, "role": squad.role},
                )
            )

    # ------------------------------------------------------------------
    # Story, quests, cinematic cues and cross-server memory
    # ------------------------------------------------------------------
    def generate_quest(
        self,
        tick: int,
        quest_type: QuestType,
        target: str,
        *,
        title: str,
        difficulty: float = 0.5,
    ) -> Quest:
        giver = next(
            (npc for npc in self.npcs.values() if npc.life_stage in {LifeStage.ADULT, LifeStage.YOUNG_ADULT}),
            None,
        )
        quest = Quest(
            id=f"quest:{tick}:{len(self.quests) + 1}",
            giver_npc_id=giver.id if giver else "",
            type=quest_type,
            title=title,
            target=target,
            objectives=(f"Complete {quest_type.value} objective at {target}",),
            rewards={"reputation": 5.0, "scrap": 40.0},
            difficulty=difficulty,
            created_tick=tick,
        )
        self.quests.append(quest)
        if len(self.quests) > 100:
            del self.quests[:-100]
        return quest

    def _tick_story(self, tick: int, events: list[GenesisEvent]) -> None:
        if tick - self.last_story_tick < 6:
            return
        self.last_story_tick = tick
        wars = [relation for relation in self.relations if relation.state == RelationState.WAR]
        crimes = [crime for crime in self.crimes if tick - crime.tick <= 6]
        low_stability = [civ for civ in self.civilizations.values() if civ.stability < 40.0]
        kind = ""
        title = ""
        summary = ""
        involved: tuple[str, ...] = ()
        if wars:
            kind, title = "war_escalation", "The lines are drawn"
            summary = f"{wars[0].civ_a_id} and {wars[0].civ_b_id} are escalating."
            involved = (wars[0].civ_a_id, wars[0].civ_b_id)
        elif len(crimes) >= 2:
            kind, title = "underdog_rise", "The streets answer back"
            summary = f"{len(crimes)} recent crimes have produced a local vigilante."
            involved = tuple(crime.perpetrator_id for crime in crimes[-2:])
        elif low_stability:
            kind, title = "economic_collapse", "Markets on the edge"
            summary = f"{low_stability[0].name} is losing control of its markets."
            involved = (low_stability[0].id,)
        if not kind:
            return
        arc = StoryArc(
            id=f"arc:{tick}",
            kind=kind,
            title=title,
            summary=summary,
            involved=involved,
            intensity=0.6,
            created_tick=tick,
        )
        self.arcs.append(arc)
        if len(self.arcs) > 40:
            del self.arcs[:-40]
        events.append(
            self._event(
                tick,
                "story_arc",
                arc.id,
                payload={"kind": kind, "title": title, "involved": list(involved)},
            )
        )
        self.cinematics.append(
            CinematicCue(
                id=f"cue:{tick}",
                kind="war_horn" if kind == "war_escalation" else "crowd_murmur",
                zone_id=self.civilizations[involved[0]].capital_zone_id
                if involved and involved[0] in self.civilizations
                else "aethelgard_capital",
                intensity=0.7,
                effect="non_intrusive_audio_and_weather",
            )
        )
        if kind == "war_escalation":
            self.generate_quest(tick, QuestType.RAID, involved[1], title="Break the enemy line", difficulty=0.8)
        elif kind == "underdog_rise":
            self.generate_quest(tick, QuestType.INVESTIGATE, involved[0], title="Find the vigilante", difficulty=0.5)
        elif kind == "economic_collapse":
            self.generate_quest(tick, QuestType.FETCH, "aethelgard_market:food", title="Feed the capital", difficulty=0.4)

    def record_player_action(
        self,
        player_id: str,
        action: str,
        *,
        server_id: str,
        reputation_delta: float,
        npc_id: str = "",
    ) -> CrossServerProfile:
        profile = self.cross_server.get(player_id)
        if profile is None:
            profile = CrossServerProfile(player_id=player_id)
            self.cross_server[player_id] = profile
        profile.reputation = max(-100.0, min(100.0, profile.reputation + reputation_delta))
        profile.actions = (*profile.actions[-99:], f"{server_id}:{action}")
        profile.servers = tuple(sorted(set((*profile.servers, server_id))))
        if npc_id and reputation_delta > 0:
            profile.favoured_by = tuple(sorted(set((*profile.favoured_by, npc_id))))
        elif npc_id and reputation_delta < 0:
            profile.hated_by = tuple(sorted(set((*profile.hated_by, npc_id))))
        return profile

    def recent_events(self, tick: int, window: int = 18) -> list[GenesisEvent]:
        result: list[GenesisEvent] = []
        for crime in self.crimes:
            if tick - crime.tick <= window:
                result.append(
                    self._event(
                        crime.tick,
                        "crime",
                        crime.perpetrator_id,
                        zone_id=crime.zone_id,
                        target=crime.victim_id,
                        payload={"type": crime.type, "detected": crime.detected},
                    )
                )
        for quest in self.quests:
            if tick - quest.created_tick <= window and quest.status == QuestStatus.OFFERED:
                result.append(
                    self._event(
                        quest.created_tick,
                        "quest",
                        quest.giver_npc_id,
                        target=quest.target,
                        payload={"type": quest.type.value, "title": quest.title},
                    )
                )
        return result

    def summary(self) -> dict[str, object]:
        return {
            "civilizations": len(self.civilizations),
            "npcs": len([npc for npc in self.npcs.values() if npc.life_stage != LifeStage.DEAD]),
            "markets": len(self.markets),
            "religions": len(self.religions),
            "crimes": len(self.crimes),
            "quests": len([quest for quest in self.quests if quest.status == QuestStatus.OFFERED]),
            "story_arcs": len(self.arcs),
            "zones": len(self.zones),
            "goals": len(self.goals),
            "squads": len(self.squads),
        }
