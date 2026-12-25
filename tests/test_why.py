"""The record of why each robot chose its rock (used by the 3D view)."""
from sim.config import SimConfig
from sim.simulation import Simulation


def test_recording_reasons_changes_nothing_and_adds_up():
    """The 3D view's 'why this rock' is the sum the robot really used, and writing it down is free."""
    over = dict(seed=5, ticks=360, localization="beacons", comms="swarm")
    plain = Simulation(SimConfig.realistic(**over), record_frames=False)
    asked = Simulation(SimConfig.realistic(**over), record_frames=False)
    asked.why = {}
    seen = []
    for _ in range(360):
        plain.step()
        asked.step()
        seen += asked.why.values()
        asked.why = {}
    assert [r.pos for r in plain.robots] == [r.pos for r in asked.robots]
    assert plain.belief.mean.tobytes() == asked.belief.mean.tobytes()
    digs = [w for w in seen if w["kind"] == "dig"]
    assert digs and any(w["kind"] == "probe" for w in seen) and any(w["kind"] == "haul" for w in seen)
    for w in digs:
        parts = w["rock"] + w["scent"] + w["travel"] + w["crowd"] + w["widen"] + w["digging"]
        assert abs(parts - w["score"]) < 1e-9
        assert w["rock"] > -1.0 and all(o[2] <= w["score"] for o in w["others"])
