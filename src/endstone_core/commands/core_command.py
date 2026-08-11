from endstone.command import Command, CommandSender

from endstone_core.managers import CoreManager


class CoreCommand:
    def __init__(self, manager: CoreManager):
        self.manager = manager

    def handle(self, sender: CommandSender, command: Command, args: list[str]) -> bool:
        return self.manager.execute(sender, command.name.lower(), args)
