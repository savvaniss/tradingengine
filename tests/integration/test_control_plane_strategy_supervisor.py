from strategy_engine.control_plane import ControlPlaneState
from strategy_engine.strategy_supervisor import StrategySupervisor, make_deterministic_signal


def test_control_plane_pause_resume_controls_supervisor_output() -> None:
    supervisor = StrategySupervisor()
    supervisor.register("s-btc", "BTCUSDT", make_deterministic_signal)

    state = ControlPlaneState()
    state.on_pause = supervisor.pause_strategy
    state.on_resume = supervisor.resume_strategy
    state.on_emergency_stop = supervisor.emergency_stop

    baseline = supervisor.run_cycle({"BTCUSDT": 100.0})
    assert len(baseline) == 1

    state.pause_strategy("s-btc")
    paused = supervisor.run_cycle({"BTCUSDT": 100.0})
    assert paused == ()

    state.resume_strategy("s-btc")
    resumed = supervisor.run_cycle({"BTCUSDT": 100.0})
    assert len(resumed) == 1

    state.emergency_stop()
    stopped = supervisor.run_cycle({"BTCUSDT": 100.0})
    assert stopped == ()