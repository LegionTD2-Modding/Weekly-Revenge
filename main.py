"""Weekly Revenge: last week's weekly challenge winner's build holds the lane, and the
player sends the wave they held at it, ordering the attackers to break through. Any leak wins.

The mode runs in two scopes. The server scope (server.py) runs on the local server: it loads the
winner's build, sends their wave and mercenaries down the lane, and plays the player's orders. The
client scope (client.py) runs on the player's computer: it hands the server the winner's build,
turns the camera round, sends the player's orders, and drives the Start, Restart and Reset
buttons."""
from proleak import modes

# Importing the two scopes registers their handlers.
from . import client, server
from .plan import PLAYER
from .server import WAIT_SECONDS, attacking

__all__ = ["client", "server"]


@modes.mode("revenge", title="Weekly Revenge", subtitle="Control the wave to leak last week's winner.",
            tooltip="Last week's winning build holds the lane. Send their wave at it, order the attackers and leak.",
            map="legiontd2_2v2", hue=330)
def setup(game):
    game.lanes[PLAYER].human()
    # The player attacks: the game's leak banners, pings and king's danger music are not theirs.
    for system in (game.economy, game.building, game.spells, game.mercenaries, game.bots, game.gates, game.notices):
        system.enabled = False
    # The waves stay: the winner's towers become fighters as a fight starts, and the attackers
    # walk as a wave. The wave waits for the player, and comes again for each restart.
    game.waves.units = lambda wave, lane: list(attacking) if lane == PLAYER else []
    game.waves.build_seconds = lambda wave, seconds: WAIT_SECONDS
    game.waves.next_wave = lambda cleared, following: cleared


def on_load(ctx):
    # ProLeak calls the entry's on_load: the weekly screen's button is the client's.
    client.on_load(ctx)
