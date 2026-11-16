"""GENESIS — synthetic player network and Genesis world simulation.

The package is the deterministic simulation core.  Platform presence, game-server
entities and LLM dialogue are adapters; GENESIS owns identities, schedules,
migration, social graphs, imperfect behaviour, memory, emotion and world state.
"""

from __future__ import annotations

from .actions import ActionLedger, ActionRecord, ActionState
from .adapter import AdapterError, AdapterReceipt, LocalServerAdapter, build_snapshot
from .authorization import AuthorizationDecision, BaseAccessPolicy
from .autonomy import AutonomyPlanner, ResourceAction
from .config import GenesisConfig
from .conformance import ConformanceReport, MockBridge
from .construction import ConstructionPlan, ConstructionPlanner
from .engine import EngineSummary, GenesisEngine
from .evaluation import CanaryPolicy, ScenarioCase, ScenarioResult
from .genesis import GenesisAgent
from .hardware import HostMonitor, evaluate_hardware
from .learning import BuildLearner, PlaystyleAdvice, PlaystyleMemory, UsernameLearner
from .migrations import CURRENT_STATE_SCHEMA_VERSION, migrate_state
from .models import (
    Activity,
    AIPlayerConfig,
    AIPlayerIdentity,
    AIPlayerState,
    BeliefSystem,
    ChatBehaviorProfile,
    CraftingRecipe,
    Faction,
    Family,
    GenesisEvent,
    Grudge,
    MoodState,
    PlayerStatus,
    RelationshipType,
    ScheduleProfile,
    ServerRecord,
)
from .network import NetworkBrain
from .research import ResearchError, game_detail, list_games, registry_document, summary
from .scale import IdentityLeaseRegistry, RetentionPolicy, ScaleCounters
from .service import GenesisService
from .signing import ReplayGuard, sign_command, sign_events, verify_command
from .society import SocietyEngine
from .telemetry import KobaCoreReceipt, KobaCoreTelemetrySink, build_batch

__version__ = "0.1.0"

__all__ = [
    "AIPlayerConfig",
    "AIPlayerIdentity",
    "AIPlayerState",
    "Activity",
    "ActionLedger",
    "ActionRecord",
    "ActionState",
    "AdapterError",
    "AdapterReceipt",
    "AutonomyPlanner",
    "AuthorizationDecision",
    "BaseAccessPolicy",
    "CanaryPolicy",
    "ChatBehaviorProfile",
    "CraftingRecipe",
    "CURRENT_STATE_SCHEMA_VERSION",
    "ConstructionPlan",
    "ConstructionPlanner",
    "ConformanceReport",
    "BeliefSystem",
    "EngineSummary",
    "GenesisAgent",
    "GenesisConfig",
    "GenesisEngine",
    "GenesisEvent",
    "GenesisService",
    "HostMonitor",
    "IdentityLeaseRegistry",
    "Faction",
    "Family",
    "Grudge",
    "KobaCoreReceipt",
    "KobaCoreTelemetrySink",
    "LocalServerAdapter",
    "MockBridge",
    "migrate_state",
    "NetworkBrain",
    "ReplayGuard",
    "ResearchError",
    "RetentionPolicy",
    "game_detail",
    "list_games",
    "registry_document",
    "summary",
    "ScenarioCase",
    "ScenarioResult",
    "ScaleCounters",
    "BuildLearner",
    "PlaystyleAdvice",
    "PlaystyleMemory",
    "UsernameLearner",
    "sign_command",
    "sign_events",
    "verify_command",
    "MoodState",
    "PlayerStatus",
    "RelationshipType",
    "ResourceAction",
    "ScheduleProfile",
    "ServerRecord",
    "SocietyEngine",
    "build_batch",
    "build_snapshot",
    "evaluate_hardware",
    "__version__",
]
