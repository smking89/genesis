from __future__ import annotations

import random

from koba_genesis.chat import (
    CHAT_TEMPLATES,
    ChatPipeline,
    DelayedChatQueue,
    apply_qwerty_typos,
    format_chat,
    rust_grid,
    select_chat_template,
)
from koba_genesis.models import ChatBehaviorProfile, GenesisEvent, MoodState
from koba_genesis.social import SocialSimulator


def chat_event(
    *,
    tick: int = 1,
    actor: str = "ai:one",
    target: str = "",
    message: str = "hello",
    event_id: str = "incident:1",
    priority: int = 1,
    visibility: str = "public",
) -> GenesisEvent:
    return GenesisEvent(
        tick=tick,
        kind="chat",
        actor=actor,
        target=target,
        payload={
            "message": message,
            "event_id": event_id,
            "priority": priority,
        },
        visibility=visibility,
    )


def test_rust_grid_maps_world_coordinates() -> None:
    assert rust_grid(0, 0) == "N13"
    assert rust_grid(-2000, 2000) == "A0"
    assert rust_grid(2000, -2000) == "AB27"


def test_qwerty_typos_are_deterministic_and_safe() -> None:
    first = apply_qwerty_typos("qqqq", rng=random.Random(7), error_rate=1.0)
    second = apply_qwerty_typos("qqqq", rng=random.Random(7), error_rate=1.0)
    assert first == second
    assert first != "qqqq"
    assert apply_qwerty_typos("", rng=random.Random(7), error_rate=1.0) == ""


def test_chat_templates_use_context_and_never_leak_placeholders() -> None:
    profile = ChatBehaviorProfile(ai_player_id="ai:one", toxicity_level=0.9)
    message = select_chat_template(
        "raid",
        profile=profile,
        mood="angry",
        context={"grid": "G14", "monument": "Launch Site"},
        rng=random.Random(1),
    )
    assert message
    rendered = format_chat(message, {"grid": "G14", "monument": "Launch Site"})
    assert "{" not in rendered
    assert "}" not in rendered


def test_delayed_queue_releases_on_a_later_tick() -> None:
    pipeline = ChatPipeline(queue=DelayedChatQueue(seconds_per_tick=1.0))
    queued = pipeline.submit(chat_event(), current_tick=3)
    assert queued is not None
    assert queued.release_tick > 3
    assert pipeline.release(3) == []
    ready = pipeline.release(20)
    assert len(ready) == 1
    assert ready[0].tick == 20


def test_one_reply_per_world_incident() -> None:
    pipeline = ChatPipeline(queue=DelayedChatQueue(seconds_per_tick=1.0))
    assert pipeline.submit(chat_event(actor="ai:one"), current_tick=1) is not None
    assert pipeline.submit(chat_event(actor="ai:two"), current_tick=1) is None


def test_events_without_an_id_still_coalesce_by_incident() -> None:
    pipeline = ChatPipeline(queue=DelayedChatQueue(seconds_per_tick=1.0))
    first = GenesisEvent(tick=1, kind="chat", actor="ai:one", payload={"message": "a"}, visibility="public")
    second = GenesisEvent(tick=1, kind="chat", actor="ai:two", payload={"message": "b"}, visibility="public")
    assert pipeline.submit(first, current_tick=1) is not None
    assert pipeline.submit(second, current_tick=1) is None


def test_priority_replaces_an_actors_lower_priority_chat() -> None:
    pipeline = ChatPipeline(queue=DelayedChatQueue(seconds_per_tick=60.0))
    pipeline.submit(
        chat_event(actor="ai:one", event_id="idle", priority=1),
        current_tick=1,
    )
    pipeline.submit(
        chat_event(actor="ai:one", event_id="critical", priority=3),
        current_tick=1,
    )
    assert len(pipeline.queue.queue) == 1
    ready = pipeline.release(2)
    assert [event.payload["event_id"] for event in ready] == ["critical"]


def test_interrupt_drops_pending_chat_for_damaged_actor() -> None:
    pipeline = ChatPipeline(queue=DelayedChatQueue(seconds_per_tick=60.0))
    pipeline.submit(chat_event(actor="ai:one", event_id="idle"), current_tick=1)
    assert pipeline.interrupt({"ai:one"}) == 1
    assert pipeline.release(10) == []


def test_social_chat_is_lowercase_contextual_and_mood_aware() -> None:
    profile = ChatBehaviorProfile(
        ai_player_id="ai:one",
        talkativeness=1.0,
        toxicity_level=0.95,
        language_style="short",
    )
    social = SocialSimulator(profiles={"ai:one": profile})
    messages = [
        social.maybe_message(
            "ai:one",
            "raid",
            seed=11,
            tick=tick,
            channel="global",
            mood=MoodState(primary="angry", intensity=0.9),
            context={
                "player_name": "Rusty",
                "target_name": "Bandit",
                "grid": "G14",
                "monument": "Launch Site",
                "resource": "scrap",
                "offense": "doorcamp me",
            },
        )
        for tick in range(30)
    ]
    generated = [message for message in messages if message]
    assert generated
    assert all(message == message.lower() for message in generated)
    assert all("{" not in message and "}" not in message for message in generated)


def test_angry_mood_selects_salt_or_combat_recaps() -> None:
    profile = ChatBehaviorProfile(ai_player_id="ai:one", toxicity_level=0.9)
    allowed = set(CHAT_TEMPLATES["salt"] + CHAT_TEMPLATES["post_combat"])
    for seed in range(20):
        message = select_chat_template(
            "trade",
            profile=profile,
            mood="angry",
            context={"grid": "G14", "monument": "Launch Site", "target_name": "Bandit"},
            rng=random.Random(seed),
        )
        assert message in allowed
