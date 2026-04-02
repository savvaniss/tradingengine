from strategy_engine.event_bus import InMemoryEventPublisher
from strategy_engine.strategy_supervisor import StrategySupervisor, make_deterministic_signal


def test_strategy_supervisor_emits_contract_shape_signals() -> None:
    publisher = InMemoryEventPublisher(events=[])
    supervisor = StrategySupervisor(event_publisher=publisher)
    supervisor.register("s1", "BTCUSDT", make_deterministic_signal)

    events = supervisor.run_cycle({"BTCUSDT": 100.0})
    assert len(events) == 1
    event = events[0]
    assert event["event_type"] == "strategy.signal.generated"
    assert event["event_version"] == "v1"
    assert event["strategy_id"] == "s1"
    assert event["symbol"] == "BTCUSDT"
    assert event["side"] in {"BUY", "SELL", "HOLD"}
    assert 0 <= float(event["confidence"]) <= 1
    assert len(publisher.events) == 1


def test_strategy_supervisor_pause_and_emergency_stop_enforcement() -> None:
    supervisor = StrategySupervisor()
    supervisor.register("s1", "BTCUSDT", make_deterministic_signal)

    supervisor.pause_strategy("s1")
    paused = supervisor.run_cycle({"BTCUSDT": 100.0})
    assert paused == ()

    supervisor.resume_strategy("s1")
    resumed = supervisor.run_cycle({"BTCUSDT": 100.0})
    assert len(resumed) == 1

    supervisor.emergency_stop()
    blocked = supervisor.run_cycle({"BTCUSDT": 100.0})
    assert blocked == ()