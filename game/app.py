"""Swarm Mining Twin: game demo (prototype).

    venv/bin/python -m game                 # windowed
    venv/bin/python -m game --fullscreen    # for a TV / booth

A playable front end on the *illustrative* model in sim/. The game only drives
Simulation.step() and reads state; it never changes how the model behaves.
"""
import argparse
import os
import sys
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

import pygame  # noqa: E402

try:                                    # SDL's standard game-controller layout (Xbox, PlayStation, Switch Pro, ...)
    from pygame._sdl2 import controller as sdl_controller  # noqa: E402
except ImportError:                     # pragma: no cover
    sdl_controller = None

from game import draw as D  # noqa: E402
from game import scores  # noqa: E402
from game.runner import Runner  # noqa: E402
from game.session import MAX_BAYS, MAX_ROBOTS, MIN_ROBOTS, Session  # noqa: E402
from sim.config import SimConfig  # noqa: E402

SPEEDS = [(10, "10 min/s"), (30, "30 min/s"), (60, "1 h/s"), (120, "2 h/s"), (None, "MAX")]
DEFAULT_SPEED = 2
RESTART_DEBOUNCE = 0.7           # s after the last fleet change before the shift restarts
ATTRACT_SECONDS = 12             # free play: show the end-of-shift card, then start a new mine
BOTTLENECK_QUEUE = 1.2           # robots waiting, averaged over the last 2 sim hours
MAX_BACKLOG_S = 0.25             # never queue up more than this much real time of ticks

KEYS = {
    pygame.K_UP: "robots+", pygame.K_EQUALS: "robots+", pygame.K_PLUS: "robots+", pygame.K_KP_PLUS: "robots+",
    pygame.K_DOWN: "robots-", pygame.K_MINUS: "robots-", pygame.K_KP_MINUS: "robots-",
    pygame.K_b: "bays", pygame.K_p: "pher",
    pygame.K_RIGHT: "faster", pygame.K_PERIOD: "faster", pygame.K_LEFT: "slower", pygame.K_COMMA: "slower",
    pygame.K_SPACE: "pause", pygame.K_v: "view", pygame.K_r: "restart", pygame.K_n: "newmine",
    pygame.K_c: "challenge", pygame.K_RETURN: "confirm", pygame.K_KP_ENTER: "confirm",
    pygame.K_ESCAPE: "back", pygame.K_f: "fullscreen", pygame.K_q: "quit",
}
# Game controllers SDL recognises get named buttons (Xbox labels). Not yet tested on real
# hardware: run with --pad-debug to print what each press sends.
PAD_BUTTONS = {
    pygame.CONTROLLER_BUTTON_A: "confirm", pygame.CONTROLLER_BUTTON_B: "pher",
    pygame.CONTROLLER_BUTTON_X: "bays", pygame.CONTROLLER_BUTTON_Y: "view",
    pygame.CONTROLLER_BUTTON_LEFTSHOULDER: "slower", pygame.CONTROLLER_BUTTON_RIGHTSHOULDER: "faster",
    pygame.CONTROLLER_BUTTON_BACK: "select", pygame.CONTROLLER_BUTTON_START: "challenge",
    pygame.CONTROLLER_BUTTON_DPAD_UP: "robots+", pygame.CONTROLLER_BUTTON_DPAD_DOWN: "robots-",
    pygame.CONTROLLER_BUTTON_DPAD_LEFT: "slower", pygame.CONTROLLER_BUTTON_DPAD_RIGHT: "faster",
}
PAD_DIRS = {pygame.CONTROLLER_BUTTON_DPAD_UP: (0, 1), pygame.CONTROLLER_BUTTON_DPAD_DOWN: (0, -1),
            pygame.CONTROLLER_BUTTON_DPAD_LEFT: (-1, 0), pygame.CONTROLLER_BUTTON_DPAD_RIGHT: (1, 0)}
# Fallback for joysticks SDL doesn't recognise as a game controller (raw button numbers).
RAW_BUTTONS = {0: "confirm", 1: "pher", 2: "bays", 3: "view", 4: "slower", 5: "faster", 6: "select", 7: "challenge"}
RAW_HAT = {(0, 1): "robots+", (0, -1): "robots-", (1, 0): "faster", (-1, 0): "slower"}
LETTERS = "ABCDEFGHIJKLMNOPQRSTUVWXYZ0123456789"


class App:
    def __init__(self, args):
        self.args = args
        pygame.init()
        pygame.display.set_caption("Swarm Mining Twin: game demo")
        self.screen = pygame.display.set_mode((D.W, D.H), pygame.SCALED | pygame.RESIZABLE)
        if args.fullscreen:
            pygame.display.toggle_fullscreen()
        pygame.key.set_repeat(350, 90)
        if sdl_controller:
            sdl_controller.init()
        self.fonts = D.Fonts()
        self.painter = D.MapPainter()
        self.clock = pygame.time.Clock()
        self.pads, self.raw_pads = {}, {}
        self.scores_path = Path(args.scores)
        self.entries = scores.load(self.scores_path)

        self.seed = args.seed
        self.challenge_seed = args.challenge_seed
        self.robots = max(MIN_ROBOTS, min(MAX_ROBOTS, args.robots))
        self.bays, self.pher = max(1, min(MAX_BAYS, args.bays)), True
        self.speed_i = DEFAULT_SPEED
        self.view_i = 0
        self.paused = False
        self.mode = "free"            # free | free_end | setup | challenge | results
        self.mode_since = time.time()
        self.banner_msg, self.banner_until = "", 0.0
        self.pending_restart = None
        self.quit_armed_until = 0.0
        self.result = None
        self.initials, self.cursor, self.rank, self.saved_entry = list("___"), 0, None, None
        self.session = self.runner = None
        self.new_session(self.seed, warmup=args.warmup)
        self.layout = D.Layout(self.session.sim.mine.w, self.session.sim.mine.h)
        self.say(f"FREE PLAY · mine #{self.seed} · {self.session.label()}")

    # ------------------------------------------------------------------ helpers
    def new_session(self, seed, warmup=0):
        if self.runner:
            self.runner.stop()
        self.session = Session(seed, self.robots, self.bays, self.pher, ticks=self.args.ticks)
        for _ in range(warmup):                 # only used for screenshots / tests
            self.session.step()
        self.runner = Runner(self.session)
        self.owed = 0.0
        self.paused = False

    def say(self, msg, seconds=2.5):
        self.banner_msg, self.banner_until = msg, time.time() + seconds

    def set_mode(self, mode):
        self.mode, self.mode_since = mode, time.time()

    @property
    def view(self):
        return D.VIEWS[self.view_i]

    def avg_queue_2h(self):
        """Robots waiting for a bay, averaged over the last 2 sim hours (None until 1 h has passed)."""
        q = self.runner.frame.queue_hist[-120:]
        return sum(q) / len(q) if len(q) >= 60 else None

    def bottleneck(self):
        q = self.avg_queue_2h()
        return q is not None and q >= BOTTLENECK_QUEUE

    # ------------------------------------------------------------------ input
    def handle(self, ev):
        if ev.type == pygame.QUIT:
            return False
        if ev.type == pygame.CONTROLLERDEVICEADDED and sdl_controller:
            pad = sdl_controller.Controller(ev.device_index)
            self.pads[pad.as_joystick().get_instance_id()] = pad
            self.say(f"controller connected: {pad.name}")
        elif ev.type == pygame.CONTROLLERDEVICEREMOVED:
            self.pads.pop(ev.instance_id, None)
        elif ev.type == pygame.CONTROLLERBUTTONDOWN:
            return self.pad_press(ev.button, PAD_BUTTONS, PAD_DIRS.get(ev.button))
        elif ev.type == pygame.JOYDEVICEADDED:
            if not (sdl_controller and sdl_controller.is_controller(ev.device_index)):
                js = pygame.joystick.Joystick(ev.device_index)
                self.raw_pads[js.get_instance_id()] = js
                self.say(f"joystick connected: {js.get_name()}")
        elif ev.type == pygame.JOYDEVICEREMOVED:
            self.raw_pads.pop(ev.instance_id, None)
        elif ev.type == pygame.JOYBUTTONDOWN and ev.instance_id in self.raw_pads:
            return self.pad_press(ev.button, RAW_BUTTONS, None)
        elif ev.type == pygame.JOYHATMOTION and ev.instance_id in self.raw_pads:
            if self.args.pad_debug:
                print(f"joystick hat {ev.value}")
            if self.initials_open():
                return self.edit_initials_pad(tuple(ev.value))
            act = RAW_HAT.get(tuple(ev.value))
            return self.act(act) if act else True
        elif ev.type == pygame.KEYDOWN:
            if self.initials_open():
                return self.edit_initials_key(ev)
            act = KEYS.get(ev.key)
            if act:
                return self.act(act)
        return True

    def initials_open(self):
        return self.mode == "results" and self.rank and not self.saved_entry

    def pad_press(self, button, mapping, direction):
        if self.args.pad_debug:
            print(f"pad button {button} -> {mapping.get(button)}")
        if self.initials_open():
            if mapping.get(button) == "confirm":
                return self.save_initials()
            return self.edit_initials_pad(direction) if direction else True
        act = mapping.get(button)
        return self.act(act) if act else True

    def act(self, a):
        if a == "quit" or (a == "back" and self.mode in ("free", "free_end")):
            if time.time() < self.quit_armed_until:     # second press within 2.5 s: quit
                return False
            self.quit_armed_until = time.time() + 2.5   # first press only warns (booth-safe)
            self.say("press Esc again to quit", 2.5)
            return True
        if a == "select":                   # pad Back: never quits; new mine in free play
            a = "newmine" if self.mode in ("free", "free_end") else "back"
        if a == "fullscreen":
            pygame.display.toggle_fullscreen()
            return True
        mode = self.mode
        if a in ("faster", "slower"):
            self.speed_i = max(0, min(len(SPEEDS) - 1, self.speed_i + (1 if a == "faster" else -1)))
            self.say(f"SPEED {SPEEDS[self.speed_i][1]}", 1.2)
        elif a == "view":
            self.view_i = (self.view_i + 1) % len(D.VIEWS)
        elif mode in ("free", "setup") and a in ("robots+", "robots-", "bays", "pher"):
            self.change_fleet(a)
        elif mode == "challenge" and a in ("robots+", "robots-", "bays", "pher"):
            self.say("fleet is locked during a challenge · ESC to abandon", 1.8)
        elif a in ("pause", "confirm") and mode in ("free", "challenge"):
            self.paused = not self.paused
            if self.paused:
                self.runner.hold()
        elif mode == "free":
            if a == "restart":
                self.restart(self.seed)
            elif a == "newmine":
                self.restart(self.seed + 1)
            elif a == "challenge":
                self.enter_setup()
            elif a == "back":
                return False
        elif mode == "free_end":
            if a == "back":
                return False
            self.restart(self.seed + 1)
        elif mode == "setup":
            if a in ("confirm", "pause", "challenge"):
                self.start_challenge()
            elif a == "back":
                self.leave_challenge()
        elif mode == "challenge":
            if a == "back":
                self.enter_setup()
                self.say("challenge abandoned", 1.8)
        elif mode == "results":
            if a in ("confirm", "challenge", "pause"):
                self.enter_setup()
            elif a == "back":
                self.leave_challenge()
        return True

    def change_fleet(self, a):
        if a == "robots+":
            self.robots = min(MAX_ROBOTS, self.robots + 1)
        elif a == "robots-":
            self.robots = max(MIN_ROBOTS, self.robots - 1)
        elif a == "bays":
            self.bays = self.bays % MAX_BAYS + 1
        elif a == "pher":
            self.pher = not self.pher
        if self.mode == "free":
            self.pending_restart = time.time() + RESTART_DEBOUNCE
            self.say(f"NEW SHIFT · {self.fleet_label()}", 1.5)
        else:                                   # setup: preview the chosen fleet at the portal
            self.new_session(self.challenge_seed)

    def fleet_label(self):
        return f"{self.robots} robots · {self.bays} bay{'s' if self.bays > 1 else ''} · trails {'on' if self.pher else 'off'}"

    def restart(self, seed):
        self.seed = seed
        self.pending_restart = None
        self.new_session(seed)
        self.set_mode("free")
        self.say(f"FREE PLAY · mine #{seed} · {self.session.label()}")

    def enter_setup(self):
        self.pending_restart = None
        self.banner_until = 0.0
        self.new_session(self.challenge_seed)
        self.set_mode("setup")

    def start_challenge(self):
        self.new_session(self.challenge_seed)
        self.result, self.rank, self.saved_entry = None, None, None
        self.set_mode("challenge")
        self.say(f"CHALLENGE · mine #{self.challenge_seed} · {self.session.label()} · GO!", 2.5)

    def leave_challenge(self):
        self.restart(self.seed)

    # ------------------------------------------------------------------ initials
    def edit_initials_key(self, ev):
        if ev.key in (pygame.K_RETURN, pygame.K_KP_ENTER):
            return self.save_initials()
        if ev.key == pygame.K_BACKSPACE:
            if self.initials[self.cursor] == "_":
                self.cursor = max(0, self.cursor - 1)
            self.initials[self.cursor] = "_"
        elif ev.key == pygame.K_LEFT:
            self.cursor = max(0, self.cursor - 1)
        elif ev.key == pygame.K_RIGHT:
            self.cursor = min(2, self.cursor + 1)
        elif ev.key in (pygame.K_UP, pygame.K_DOWN):
            self.cycle_letter(1 if ev.key == pygame.K_UP else -1)
        elif ev.key == pygame.K_ESCAPE:
            self.saved_entry = {"skipped": True}
        elif ev.unicode and ev.unicode.upper() in LETTERS:
            self.initials[self.cursor] = ev.unicode.upper()
            self.cursor = min(2, self.cursor + 1)
        return True

    def edit_initials_pad(self, hat):
        if hat == (0, 1):
            self.cycle_letter(1)
        elif hat == (0, -1):
            self.cycle_letter(-1)
        elif hat == (1, 0):
            self.cursor = min(2, self.cursor + 1)
        elif hat == (-1, 0):
            self.cursor = max(0, self.cursor - 1)
        return True

    def cycle_letter(self, d):
        cur = self.initials[self.cursor]
        i = LETTERS.index(cur) + d if cur in LETTERS else (0 if d > 0 else -1)
        self.initials[self.cursor] = LETTERS[i % len(LETTERS)]

    def save_initials(self):
        s = self.session
        self.entries, self.saved_entry = scores.add(
            self.entries, "".join(self.initials).replace("_", "") or "???", self.challenge_seed, self.result["kg_treo_recovered"],
            self.result["waste_t"], s.robots, s.bays, s.pheromones, path=self.scores_path)
        return True

    # ------------------------------------------------------------------ update
    def update(self, dt):
        now = time.time()
        if self.pending_restart and now >= self.pending_restart:
            self.restart(self.seed)
        if self.mode == "free_end" and now - self.mode_since > ATTRACT_SECONDS:
            self.restart(self.seed + 1)
        if self.mode not in ("free", "challenge") or self.paused:
            self.owed = 0.0
            return
        if self.runner.frame.done:
            self.on_shift_end()
            return
        speed = SPEEDS[self.speed_i][0]
        if speed is None:                       # MAX: keep the worker busy
            self.runner.request(30, max_backlog=30)
            return
        self.owed += speed * dt
        whole = int(self.owed)
        self.owed -= whole
        if whole:                               # if the worker falls behind, drop the excess
            self.runner.request(whole, max_backlog=max(2, int(speed * MAX_BACKLOG_S)))

    def on_shift_end(self):
        self.result = self.session.summary()
        if self.mode == "challenge":
            kg = self.result["kg_treo_recovered"]
            self.rank = scores.rank_of(self.entries, self.challenge_seed, kg)
            self.initials, self.cursor, self.saved_entry = list("___"), 0, None
            self.set_mode("results")
        else:
            self.set_mode("free_end")

    # ------------------------------------------------------------------ draw
    def motion_alpha(self, frame):
        """How far robots have slid from their last cell to the current one (0..1)."""
        speed = SPEEDS[self.speed_i][0]
        if not speed or self.paused:
            return 1.0
        return min(1.0, (time.perf_counter() - frame.made_at) * speed)

    def draw(self):
        scr, F, L, s = self.screen, self.fonts, self.layout, self.session
        fr, mine, cfg = self.runner.frame, s.sim.mine, s.cfg
        scr.fill(D.PAGE)
        D.text(scr, F.title, "SWARM MINING TWIN", (24, 16))
        mode = {"free": "FREE PLAY", "free_end": "FREE PLAY", "setup": "CHALLENGE",
                "challenge": "CHALLENGE", "results": "CHALLENGE"}[self.mode]
        D.text(scr, F.body, f"game demo of an illustrative model · not calibrated to a real mine · "
                            f"mine #{s.seed} · {mode}", (24, 46), D.MUTED)
        if self.paused:
            D.text(scr, F.head, "PAUSED · SPACE to resume", (D.W - 24, 22), D.INK, "topright")

        D.draw_map(scr, F, L, self.painter, fr, mine, cfg, self.view, halos=s.pheromones,
                   alpha=self.motion_alpha(fr))
        D.draw_legend(scr, F, L, s.pheromones)
        y = D.draw_scoreboard(scr, F, L, fr, cfg.ticks / 60)

        locked = self.mode == "challenge"
        hint = (lambda h: "locked" if locked else h)
        rows = [("ROBOTS", f"{self.robots if not locked else s.robots}", hint("↑ ↓")),
                ("CHARGING BAYS", f"{self.bays if not locked else s.bays}", hint("B")),
                ("PHEROMONE TRAILS", "on" if (s.pheromones if locked else self.pher) else "off (ignored)", hint("P")),
                ("SPEED", SPEEDS[self.speed_i][1], "← →")]
        note = "changes restart the shift" if self.mode == "free" else None
        y = D.draw_setup(scr, F, L, y, rows, note=note)
        D.draw_inset(scr, F, L, self.painter, fr, mine, cfg, self.view, (L.right.x, y + 14))

        if self.mode in ("free", "challenge") and self.bottleneck():
            q = self.avg_queue_2h()
            tip = "Press B for another charging bay." if self.mode == "free" else \
                "Next time, try another charging bay."
            D.callout(scr, F, L.map, [f"CHARGER BOTTLENECK · {q:.1f} robots waiting on average (last 2 h)",
                                      f"Robots queue for a bay instead of digging. {tip}"], D.STATE["queue"])
        if self.mode == "setup":
            self.draw_setup_card()
        elif self.mode == "results":
            self.draw_results_card()
        elif self.mode == "free_end":
            self.draw_free_end_card()
        if time.time() < self.banner_until:
            D.banner(scr, F, L.map, self.banner_msg)
        D.draw_controls(scr, F, L, self.control_lines())

    def control_lines(self):
        if self.mode == "free":
            return ["↑↓ robots   B bays   P trails   ←→ speed   SPACE pause   V view",
                    "R restart   N new mine   C challenge   F fullscreen   ESC quit"]
        if self.mode == "setup":
            return ["↑↓ robots   B bays   P trails   ENTER start   ESC back to free play"]
        if self.mode == "challenge":
            return ["←→ speed   SPACE pause   V view   ESC abandon"]
        if self.mode == "results" and self.rank and not self.saved_entry:
            return ["type your initials (or ↑↓ ←→)   ENTER save   ESC skip"]
        if self.mode == "results":
            return ["ENTER play again   ESC back to free play"]
        return ["any key: next mine   ESC quit"]

    def card(self, h=300):
        r = self.layout.map
        box = pygame.Rect(r.x + 40, r.y + 40, r.w - 80, h)
        D.panel(self.screen, box, 240)
        return box

    def draw_setup_card(self):
        scr, F = self.screen, self.fonts
        box = self.card(330)
        x, y = box.x + 24, box.y + 20
        D.text(scr, F.mid, f"CHALLENGE · most oxide in {self.session.cfg.ticks / 60:.0f} sim hours", (x, y))
        y += 34
        for line in [f"Everyone mines the same hidden deposit (mine #{self.challenge_seed}).",
                     "Pick your fleet on the right, then press ENTER (or A) to start.",
                     "Watch the charger queue: past ~10 robots, one bay becomes the bottleneck."]:
            D.text(scr, F.body, line, (x, y), D.INK_2)
            y += 19
        y += 8
        D.text(scr, F.head, f"YOUR FLEET: {self.fleet_label()}", (x, y), D.INK)
        y += 30
        D.leaderboard(scr, F, x, y, scores.board(self.entries, self.challenge_seed)[:5], width=box.w - 48)

    def draw_results_card(self):
        scr, F, r = self.screen, self.fonts, self.result
        box = self.card(380)
        x, y = box.x + 24, box.y + 20
        D.text(scr, F.mid, "SHIFT COMPLETE", (x, y))
        D.text(scr, F.body, self.session.label(), (box.right - 24, y + 4), D.MUTED, "topright")
        y += 32
        D.text(scr, F.big, f"{r['kg_treo_recovered']:.1f} kg", (x, y))
        D.text(scr, F.body, "rare-earth oxide recovered", (x + 230, y + 18), D.INK_2)
        y += 56
        split = r["fleet_time_split_pct"]
        for line in [f"waste rock {r['waste_t']:.1f} t · dilution {r['dilution_pct']:.0f}% · "
                     f"plant recovery {r['plant_recovery_pct']:.0f}%",
                     f"fleet time queued at the charger {split['queue']:.0f}% · "
                     f"avg wait {r['avg_queue_wait_min']:.0f} min · longest queue {r['max_queue_len']}"]:
            D.text(scr, F.body, line, (x, y), D.INK_2)
            y += 19
        y += 10
        if self.rank and not self.saved_entry:
            D.text(scr, F.head, f"NEW HIGH SCORE · #{self.rank} on this mine · enter your initials:", (x, y))
            y += 24
            for i, ch in enumerate(self.initials):
                cx = x + i * 40
                D.text(scr, F.big, ch, (cx, y), D.INK if ch != "_" else D.MUTED)
                if i == self.cursor:
                    pygame.draw.rect(scr, D.INK, (cx, y + 46, 26, 3))
            return
        if not self.rank:
            D.text(scr, F.head, "Not in the top 10 this time. Try a different fleet!", (x, y), D.INK_2)
            y += 26
        board = scores.board(self.entries, self.challenge_seed)[:6]
        D.leaderboard(scr, F, x, y, board, highlight=self.saved_entry, width=box.w - 48)

    def draw_free_end_card(self):
        scr, F, r = self.screen, self.fonts, self.result
        box = self.card(200)
        x, y = box.x + 24, box.y + 20
        D.text(scr, F.mid, f"{r['run_hours']:.0f} H COMPLETE · {r['kg_treo_recovered']:.1f} kg oxide", (x, y))
        y += 34
        split = r["fleet_time_split_pct"]
        for line in [self.session.label(),
                     f"waste rock {r['waste_t']:.1f} t · queued at charger {split['queue']:.0f}% of fleet time",
                     f"next mine in {max(0, ATTRACT_SECONDS - (time.time() - self.mode_since)):.0f} s "
                     f"· press any key · C for the challenge"]:
            D.text(scr, F.body, line, (x, y), D.INK_2)
            y += 20

    # ------------------------------------------------------------------ loop
    def run(self, max_frames=None, screenshot=None):
        frames = 0
        running = True
        while running:
            dt = self.clock.tick(60) / 1000.0
            for ev in pygame.event.get():
                if not self.handle(ev):
                    running = False
            self.update(dt)
            self.draw()
            pygame.display.flip()
            frames += 1
            if max_frames and frames >= max_frames:
                running = False
        if screenshot:
            pygame.image.save(self.screen, screenshot)
        self.close()

    def close(self):
        if self.runner:
            self.runner.stop()
        pygame.quit()


def parse_args(argv=None):
    p = argparse.ArgumentParser(description="Swarm Mining Twin game demo (prototype).")
    p.add_argument("--seed", type=int, default=42, help="first mine in free play")
    p.add_argument("--challenge-seed", type=int, default=42, help="the mine everyone plays in challenge mode")
    p.add_argument("--robots", type=int, default=SimConfig.n_robots, help="starting fleet size")
    p.add_argument("--bays", type=int, default=SimConfig.n_bays, help="starting number of charging bays")
    p.add_argument("--ticks", type=int, default=SimConfig.ticks, help="shift length in sim minutes (default 48 h)")
    p.add_argument("--fullscreen", action="store_true")
    p.add_argument("--scores", default=str(scores.DEFAULT_PATH), help="high-score JSON file")
    p.add_argument("--pad-debug", action="store_true", help="print controller button numbers")
    p.add_argument("--frames", type=int, default=None, help=argparse.SUPPRESS)       # smoke test
    p.add_argument("--warmup", type=int, default=0, help=argparse.SUPPRESS)          # ticks to pre-run
    p.add_argument("--screenshot", default=None, help=argparse.SUPPRESS)
    return p.parse_args(argv)


def main(argv=None):
    args = parse_args(argv)
    if args.frames and os.environ.get("SDL_VIDEODRIVER") == "dummy":
        os.environ.setdefault("SDL_AUDIODRIVER", "dummy")
    App(args).run(max_frames=args.frames, screenshot=args.screenshot)


if __name__ == "__main__":
    main()
