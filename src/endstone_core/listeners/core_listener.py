import math

from endstone.event import ActorDamageEvent, PlayerChatEvent, PlayerCommandEvent, PlayerDeathEvent, PlayerJoinEvent, PlayerMoveEvent, PlayerQuitEvent, event_handler

from endstone_core.managers import CoreManager


class CoreListener:
    def __init__(self, manager: CoreManager):
        self.manager = manager

    @event_handler
    def on_player_join(self, event: PlayerJoinEvent) -> None:
        self.manager.player_join(event.player)

    @event_handler
    def on_player_quit(self, event: PlayerQuitEvent) -> None:
        self.manager.player_quit(event.player)

    @event_handler
    def on_player_death(self, event: PlayerDeathEvent) -> None:
        self.manager.remember_back(event.player)

    @event_handler(ignore_cancelled=True)
    def on_player_chat(self, event: PlayerChatEvent) -> None:
        if self.manager.is_muted(event.player):
            event.cancel()
            self.manager.send_raw(event.player, "&cYou are muted.")
            return
        self.manager.format_chat_event(event)
        self.manager.clear_afk(event.player)

    @event_handler(ignore_cancelled=True)
    def on_player_command(self, event: PlayerCommandEvent) -> None:
        if self.manager.open_menu_command(event.player, event.command):
            event.cancel()

    @event_handler(ignore_cancelled=True)
    def on_player_move(self, event: PlayerMoveEvent) -> None:
        source = event.from_location
        destination = event.to_location
        if math.floor(source.x) != math.floor(destination.x) or math.floor(source.y) != math.floor(destination.y) or math.floor(source.z) != math.floor(destination.z):
            self.manager.handle_player_move(event.player)

    @event_handler(ignore_cancelled=True)
    def on_actor_damage(self, event: ActorDamageEvent) -> None:
        if self.manager.has_state(event.actor, "god"):
            event.cancel()
