from endstone.command import Command, CommandSender
from endstone.plugin import Plugin

from endstone_core.commands import CoreCommand
from endstone_core.constants import COMMAND_DEFINITIONS, PERMISSION_DEFINITIONS
from endstone_core.listeners import CoreListener
from endstone_core.managers import CoreManager


class EndstoneCorePlugin(Plugin):
    api_version = "0.11"
    commands = COMMAND_DEFINITIONS
    permissions = PERMISSION_DEFINITIONS

    def on_enable(self) -> None:
        self.manager = CoreManager(self)
        self.command_handler = CoreCommand(self.manager)
        self.listener = CoreListener(self.manager)
        self.register_events(self.listener)
        self.logger.info(f"EndstoneCore enabled with {len(self.commands)} commands.")

    def on_disable(self) -> None:
        if hasattr(self, "manager"):
            self.manager.shutdown()
        self.logger.info("EndstoneCore disabled.")

    def on_command(self, sender: CommandSender, command: Command, args: list[str]) -> bool:
        return self.command_handler.handle(sender, command, self.normalize_args(args))

    def normalize_args(self, args: list[str]) -> list[str]:
        if len(args) == 1 and isinstance(args[0], str):
            return args[0].split()
        return args
