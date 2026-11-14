"""KOBA GENESIS — synthetic player network and Genesis world simulation.

The package is the deterministic simulation core.  Platform presence, game-server
entities and LLM dialogue are adapters; GENESIS owns identities, schedules,
migration, social graphs, imperfect behaviour, memory, emotion and world state.
"""

from __future__ import annotations

from .adapter import AdapterError, AdapterReceipt, LocalServerAdapter, build_snapshot
from .autonomy import AutonomyPlanner, ResourceAction
from .config import GenesisConfig
from .engine import EngineSummary, GenesisEngine
from .genesis import GenesisAgent
from .hardware import HostMonitor, evaluate_hardware
from .learning import BuildLearner, PlaystyleAdvice, PlaystyleMemory, UsernameLearner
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
from .service import GenesisService
from .society import SocietyEngine
from .telemetry import KobaCoreReceipt, KobaCoreTelemetrySink, build_batch

__version__ = "0.1.0"

__all__ = [
    "AIPlayerConfig",
    "AIPlayerIdentity",
    "AIPlayerState",
    "Activity",
    "AdapterError",
    "AdapterReceipt",
    "AutonomyPlanner",
    "ChatBehaviorProfile",
    "CraftingRecipe",
    "BeliefSystem",
    "EngineSummary",
    "GenesisAgent",
    "GenesisConfig",
    "GenesisEngine",
    "GenesisEvent",
    "GenesisService",
    "HostMonitor",
    "Faction",
    "Family",
    "Grudge",
    "KobaCoreReceipt",
    "KobaCoreTelemetrySink",
    "LocalServerAdapter",
    "NetworkBrain",
    "BuildLearner",
    "PlaystyleAdvice",
    "PlaystyleMemory",
    "UsernameLearner",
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
