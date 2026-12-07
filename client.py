"""Client scope: the player's computer. The game's Objectives panel shows the scores and the
run's buttons, as in the weekly challenge, and a right click orders the selected attackers, so it
pings nothing while the run plays."""
from proleak import (
    assets,
    camera,
    chat,
    data,
    errors,
    game,
    log,
    modes,
    on,
    store,
    ui,
    world,
)
from proleak import input as keys

from .plan import PLAYER, challenge_of, kept_best
from .score import (
    BLUE,
    IMAGES,
    attackers,
    covers_spawn,
    message,
    run_line,
    score_of,
    verdict,
    welcome,
)

HEADER = "Weekly Revenge"
# How far around the wave's spawn the cave over it and the ivy at its mouth are looked for, in map
# units: the lane's own stand within 4.5 of it, the next lane's some 20 away.
CAVE_RADIUS = 4.5
RESULT_SECONDS = 20
HINT = ("Score is based off of how much of the wave still walks when it leaks (0-100%, the mercenaries "
        "count on top). If the winner's build holds, the score is 0.")

state = {"winner": None, "playing": False}
# The player's best score at the weekly challenge and its orders, kept across games until the next
# challenge: {"challenge", "score", "orders"}.
bests = store.table("best")


def on_load(ctx):
    ui.screen_button("weekly_challenge", "Weekly Revenge: beat last week's winner", from_weekly_screen)


def from_weekly_screen():
    try:
        modes.play("revenge")
    except errors.ModeError as e:
        ui.toast(str(e), header=HEADER)


def pressed(what):
    if state["playing"]:
        modes.tell(what, {})


@on("game.started")
def started(ev):
    state.update(winner=None, playing=False)
    playing = modes.playing("revenge")
    ui.right_click_pings(not playing)
    if not playing:
        return
    winner = game.weekly_winner()
    if winner is None:
        ui.toast("The game has not sent last week's winner yet: open the weekly challenge screen first.", header=HEADER)
        return
    build = winner["towerBuild"]
    wave = data.wave(int(build.get("Wave", 1)))
    if wave is None or wave.unit is None:
        return
    state.update(winner=winner, playing=True)
    ui.hide_hud("ready_button", "fighter_buttons")
    clear_cave(PLAYER)
    modes.tell("winner", {"build": build, "goal": score_of(winner.get("leakPercent", 0)),
                          "attackers": attackers(wave.unit.id, wave.count, winner.get("mercenariesReceived", [])),
                          "best": kept_best(bests.get("this_week"), challenge_of(winner))})
    # The lane seen the other way round, the spawn at the bottom of the screen: the game's own
    # inverted camera, its panning turned with it.
    camera.invert()
    chat.say(marked(welcome(winner, wave.number)), color=BLUE)


@modes.told("state")
def run_state(ev):
    """The panel as the weekly challenge's: the hint, the player's best, the winner's score, and
    the buttons the run's phase allows."""
    if not state["playing"]:
        return
    winner = state["winner"]
    goal = score_of(winner.get("leakPercent", 0))
    items = [HINT, f"Your Best Score: {ev.data['best']}", f"{winner['displayName']}'s Score: {goal}"]
    phase = ev.data["phase"]
    if phase == "waiting":
        items.append(("Start wave", lambda: pressed("start")))
        if ev.data["best_orders"]:
            items.append(("Load my best orders", lambda: pressed("load_best")))
        if ev.data["kept"]:
            items.append(("Forget my orders", lambda: pressed("forget")))
    elif phase == "running":
        items.append(("Reset wave", lambda: pressed("reset")))
    ui.objectives(items)


@modes.told("scored")
def scored(ev):
    """A run's score against the goal: whether it beats it, and never an end. The next try waits."""
    if not state["playing"]:
        return
    d = ev.data
    kind = verdict(d["score"], d["goal"], d["best"])
    ui.toast(marked(message(kind, d["score"], d["goal"], d["best"], state["winner"]["displayName"])),
             seconds=RESULT_SECONDS, image=IMAGES[kind])
    chat.say(run_line(d["percent"], d["ordered"], d["deviation"]), color=BLUE)


@modes.told("best")
def new_best(ev):
    """A new best score: kept with its orders until the next weekly challenge."""
    if state["playing"]:
        bests.set("this_week", {"challenge": challenge_of(state["winner"]), "score": ev.data["score"],
                                "orders": ev.data["orders"]})


def marked(parts):
    """A line's parts in the game's colour markup."""
    return "".join(chat.colored(text, color) if color else text for text, color in parts)


# A right-click orders the selected attackers: on one of the player's fighters, to attack it; on
# the ground, to walk there.
@keys.click(button=1, on="unit")
def attack(ev):
    chosen = selected_attackers()
    if state["playing"] and chosen and ev.unit.is_mine:
        modes.tell("attack", {"units": chosen, "target": ev.unit.id})


@keys.click(button=1, on="ground")
def move(ev):
    chosen = selected_attackers()
    if state["playing"] and chosen:
        modes.tell("move", {"units": chosen, "x": ev.world_x, "z": ev.world_z})


def selected_attackers():
    """The ids of the selected units that attack: the wave's (no player owns them), never a king."""
    return [u.id for u in world.selected() if u.owner is None and u.kind != "king"]


def clear_cave(slot):
    """Hides the cave the wave comes out of (its arch and the rocks round it) and the ivy over its
    mouth, so the attackers show as they come."""
    spawn = world.region(f"Spawn{slot}")
    if spawn is None or spawn.centre is None:
        return
    cave = [d for d in assets.doodads(near=spawn.centre, radius=CAVE_RADIUS) if covers_spawn(d.path)]
    for doodad in cave:
        doodad.hide()
    log.info(f"REVENGE cave over the spawn: hid {sorted(d.path for d in cave)}")


@game.on_end
def finish():
    """The game is over: the panel goes, and the bottom bar and right clicks are the game's again."""
    state["playing"] = False
    ui.objectives([])
    ui.hide_hud()
    ui.right_click_pings(True)
