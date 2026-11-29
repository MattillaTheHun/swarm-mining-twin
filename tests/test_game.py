"""Game demo invariants: the game drives the real model without changing it.

The first two tests need only numpy; the window smoke test is skipped if
pygame (an optional dependency, requirements-game.txt) isn't installed.
"""
import os
import sys
import time
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from game import scores  # noqa: E402
from game.session import Session, make_config  # noqa: E402
from sim.config import SimConfig  # noqa: E402
from sim.simulation import Simulation  # noqa: E402


@pytest.mark.parametrize("robots,bays,pheromones", [(8, 1, True), (12, 2, False)])
def test_game_session_is_the_same_run_as_the_sim(robots, bays, pheromones):
    """Stepping the sim from the game gives exactly the summary that Simulation.run() gives."""
    ses = Session(seed=7, robots=robots, bays=bays, pheromones=pheromones, ticks=240)
    while ses.step():
        pass
    expected = Simulation(make_config(7, robots, bays, pheromones, ticks=240)).run()
    assert ses.summary() == expected
    assert ses.done and not ses.step()


def test_pheromones_off_matches_the_ablation_convention():
    assert make_config(42, 8, 1, False).pheromone_weight == 0.0
    assert make_config(42, 8, 1, True).pheromone_weight == SimConfig().pheromone_weight


def test_high_scores_round_trip(tmp_path):
    path = tmp_path / "hs.json"
    entries = scores.load(path)
    assert entries == []
    assert scores.rank_of(entries, 42, 100.0) == 1
    entries, _ = scores.add(entries, "ab", 42, 300.0, 50.0, 10, 2, True, path=path)
    entries, _ = scores.add(entries, "cd", 42, 350.0, 40.0, 12, 2, True, path=path)
    entries, _ = scores.add(entries, "ef", 7, 999.0, 40.0, 12, 2, True, path=path)   # another mine
    board = scores.board(scores.load(path), 42)
    assert [e["name"] for e in board] == ["CD", "AB"]
    assert scores.rank_of(entries, 42, 320.0) == 2


@pytest.mark.filterwarnings("ignore:no fast renderer available")
def test_game_window_smoke(tmp_path):
    """Open the game headless, play a short challenge at max speed, save a score."""
    pygame = pytest.importorskip("pygame")
    os.environ["SDL_VIDEODRIVER"] = "dummy"
    os.environ["SDL_AUDIODRIVER"] = "dummy"
    from game.app import App, parse_args

    app = App(parse_args(["--ticks", "60", "--scores", str(tmp_path / "hs.json")]))
    try:
        def key(k, uni=""):
            app.handle(pygame.event.Event(pygame.KEYDOWN, key=k, unicode=uni, mod=0, scancode=0))

        def frames(n):
            for _ in range(n):
                app.update(1 / 60)
                app.draw()
                time.sleep(0.005)                # the sim steps on a worker thread

        frames(3)
        key(pygame.K_c)
        assert app.mode == "setup"
        key(pygame.K_UP)
        key(pygame.K_RETURN)
        assert app.mode == "challenge" and app.session.robots == 9
        for _ in range(5):
            key(pygame.K_RIGHT)                  # MAX speed
        for _ in range(2000):
            frames(1)
            if app.mode == "results":
                break
        assert app.mode == "results" and app.rank == 1
        for ch in "zz":
            key(getattr(pygame, f"K_{ch}"), ch)
        key(pygame.K_RETURN)
        assert scores.board(scores.load(tmp_path / "hs.json"), 42)[0]["name"] == "ZZ"
        frames(2)
    finally:
        app.close()


@pytest.mark.filterwarnings("ignore:no fast renderer available")
def test_controller_buttons(tmp_path):
    """Standard game-controller buttons map to actions, and Back never quits the booth demo."""
    pygame = pytest.importorskip("pygame")
    os.environ["SDL_VIDEODRIVER"] = "dummy"
    os.environ["SDL_AUDIODRIVER"] = "dummy"
    from game.app import App, parse_args

    app = App(parse_args(["--ticks", "60", "--scores", str(tmp_path / "hs.json")]))
    try:
        def press(button):
            return app.handle(pygame.event.Event(pygame.CONTROLLERBUTTONDOWN, button=button, instance_id=0))

        assert press(pygame.CONTROLLER_BUTTON_DPAD_UP) and app.robots == 9
        assert press(pygame.CONTROLLER_BUTTON_X) and app.bays == 2
        seed = app.seed
        assert press(pygame.CONTROLLER_BUTTON_BACK) is True          # still running
        assert app.seed == seed + 1 and app.mode == "free"
        assert press(pygame.CONTROLLER_BUTTON_START) and app.mode == "setup"
        assert press(pygame.CONTROLLER_BUTTON_A) and app.mode == "challenge"
        assert press(pygame.CONTROLLER_BUTTON_BACK) and app.mode == "setup"
        assert press(pygame.CONTROLLER_BUTTON_BACK) and app.mode == "free"

        def esc():
            return app.handle(pygame.event.Event(pygame.KEYDOWN, key=pygame.K_ESCAPE, unicode="", mod=0, scancode=0))

        assert esc() is True                                          # first Esc only warns
        assert esc() is False                                         # second Esc quits
    finally:
        app.close()
