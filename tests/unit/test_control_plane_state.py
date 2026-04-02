from pathlib import Path

from strategy_engine.event_bus import InMemoryEventPublisher
from strategy_engine.control_plane import ControlPlaneState


def test_control_plane_pause_resume_without_emergency_stop() -> None:
    state = ControlPlaneState()

    paused = state.pause_strategy("mean-reversion")
    assert paused["accepted"] is True
    assert "mean-reversion" in state.paused_strategies

    resumed = state.resume_strategy("mean-reversion")
    assert resumed["accepted"] is True
    assert resumed["state"] == "running"
    assert "mean-reversion" not in state.paused_strategies


def test_control_plane_emergency_stop_blocks_resume() -> None:
    state = ControlPlaneState()
    state.pause_strategy("momentum")

    out = state.emergency_stop()
    assert out["accepted"] is True
    assert state.emergency_stop_active is True

    resume_attempt = state.resume_strategy("momentum")
    assert resume_attempt["accepted"] is False
    assert resume_attempt["reason"] == "emergency_stop_active"


def test_control_plane_state_persistence_roundtrip(tmp_path: Path) -> None:
    path = tmp_path / "state.json"
    state = ControlPlaneState(state_file=path)
    state.pause_strategy("arb-1")
    state.emergency_stop()
    state.save()

    loaded = ControlPlaneState.load(path)
    assert loaded.emergency_stop_active is True
    assert "arb-1" in loaded.paused_strategies


def test_control_plane_emits_audit_events() -> None:
    publisher = InMemoryEventPublisher(events=[])
    state = ControlPlaneState(event_publisher=publisher)

    state.pause_strategy("grid-1")
    state.resume_strategy("grid-1")
    state.emergency_stop()

    assert len(publisher.events) == 3
    assert publisher.events[0]["event_type"] == "controlplane.strategy.state.changed"
    assert publisher.events[1]["event_type"] == "controlplane.strategy.state.changed"
    assert publisher.events[2]["event_type"] == "controlplane.system.emergency_stop"