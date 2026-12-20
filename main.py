"""Weekly Revenge: last week's weekly challenge winner's build holds the lane, and the
player sends the wave they held at it, ordering the attackers to break through. A leak scores the
share of the wave still walking; the player beats the winner by leaking more than their build let
through, and tries again for a better score.

The mode runs in two scopes. The server scope (server.py) runs on the local server: it loads the
winner's build, sends their wave and mercenaries down the lane, plays the player's orders and
scores each try. The client scope (client.py) runs on the player's computer: it hands the server
the winner's build, turns the camera round, sends the player's orders, and fills the game's
Objectives panel with the scores and the buttons."""
from proleak import modes

# Importing the two scopes registers their handlers.
from . import client, server
from .plan import PLAYER, seat_lanes
from .server import WAIT_SECONDS, wave_units

__all__ = ["client", "server"]


def seat(lobby):
    lanes = seat_lanes(lobby.players, lobby.bots)
    return lanes if lanes is not None else modes.refuse("Weekly Revenge is for one player.")


@modes.mode("revenge", title="Weekly Revenge", subtitle="Control the wave to leak last week's winner.",
            tooltip="Last week's winning build holds the lane. Send their wave at it, order the attackers and leak more than they let through.",
            map="legiontd2_2v2", hue=330, seat=seat)
def setup(game):
    # The player attacks: the game's leak banners, pings and king's danger music are not theirs.
    for system in (game.economy, game.building, game.spells, game.mercenaries, game.bots, game.gates, game.notices):
        system.enabled = False
    # The waves stay: the winner's towers become fighters as a fight starts, and the winner's wave
    # walks as the wave (their mercenaries come as hired). The wave waits for the player, and comes
    # again for each try.
    game.waves.units = lambda wave, lane: list(wave_units) if lane == PLAYER else []
    game.waves.build_seconds = lambda wave, seconds: WAIT_SECONDS
    game.waves.next_wave = lambda cleared, following: cleared


def on_load(ctx):
    # ProLeak calls the entry's on_load: the weekly screen's button is the client's.
    client.on_load(ctx)
