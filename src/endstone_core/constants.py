from typing import Any


COLOR = "\u00a7"

COMMAND_NAMES = (
    "afk antioch anvil back backup balance balancetop ban banip beezooka book bottom break broadcast "
    "broadcastworld bigtree burn cartographytable clearinventory clearinventoryconfirmtoggle condense compass "
    "createkit customtext delhome deljail delkit delwarp depth disposal eco enchant enderchest exp "
    "ext feed fireball firework fly gamemode gc getpos give god grindstone hat heal help helpop home ice ignore info "
    "invsee item itemdb itemlore itemname jailedplayers jails jump kick kickall kill kit kits kitreset kittycannon "
    "lightning list loom mail me more motd msg msgtoggle mute near nick nuke tpoffline pay paytoggle "
    "payconfirmtoggle ping playtime potion powertool powertoollist powertooltoggle ptime pweather r rtoggle "
    "realname recipe remove renamehome repair rest rules seen sell sethome setjail settpr setwarp setworth showkit "
    "editsign skull smithingtable socialspy spawner spawnmob speed stonecutter sudo suicide tempban tempbanip "
    "thunder time togglejail top tp tpa tpaall tpaccept tpahere tpall tpauto tpacancel tpdeny tphere tpo tpohere "
    "tppos tpr tptoggle tree unban unbanip unlimited vanish warp warpinfo weather whois workbench world worth "
    "core menu mainmenu servermenu shop shops spawn setspawn warps homes rtp"
).split()

CONFLICTING_COMMANDS = {
    "ban",
    "enchant",
    "gamemode",
    "give",
    "help",
    "kick",
    "kill",
    "list",
    "me",
    "msg",
    "recipe",
    "time",
    "tp",
    "unban",
    "weather",
    "spawn",
}

COMMAND_ALIASES = {f"core{name}": name for name in CONFLICTING_COMMANDS}
REGISTERED_COMMAND_NAMES = [f"core{name}" if name in CONFLICTING_COMMANDS else name for name in COMMAND_NAMES]

PLAYER_COMMANDS = {
    "afk", "back", "balance", "compass", "depth", "getpos", "help", "home", "ignore", "info", "kit",
    "list", "mail", "me", "motd", "msg", "msgtoggle", "near", "pay", "paytoggle", "ping", "playtime",
    "r", "realname", "rules", "seen", "sethome", "showkit", "suicide", "tpa", "tpaccept", "tpahere",
    "tpacancel", "tpdeny", "tptoggle", "warp", "warpinfo", "worth", "core", "menu", "shop", "shops",
    "spawn", "warps", "homes", "rtp", "mainmenu", "servermenu", "kits",
}

COMMAND_DEFINITIONS = {
    registered_name: {
        "description": f"EndstoneCore command: {COMMAND_ALIASES.get(registered_name, registered_name)}",
        "usages": [f"/{registered_name} [args: message]"],
        "permissions": [f"endstonecore.command.{COMMAND_ALIASES.get(registered_name, registered_name)}"],
    }
    for registered_name in REGISTERED_COMMAND_NAMES
}

PERMISSION_DEFINITIONS = {
    f"endstonecore.command.{name}": {
        "description": f"Allows /{name}.",
        "default": True if name in PLAYER_COMMANDS else "op",
    }
    for name in COMMAND_NAMES
}
PERMISSION_DEFINITIONS["endstonecore.chat.color"] = {
    "description": "Allows color codes in chat messages.",
    "default": "op",
}
PERMISSION_DEFINITIONS["endstonecore.chat.format.admin"] = {
    "description": "Allows the administrative chat format.",
    "default": "op",
}


def default_config() -> dict[str, Any]:
    return {
        "settings": {
            "prefix": "&6Core &8> &r",
            "starting_balance": 1000.0,
            "currency_symbol": "$",
            "max_homes": 5,
            "teleport_request_seconds": 60,
            "default_kit_cooldown_seconds": 86400,
            "random_teleport_min": 500,
            "random_teleport_max": 5000,
            "rtp_cooldown_seconds": 300,
            "rtp_delay_seconds": 5,
            "rtp_attempts": 20,
        },
        "chat": {
            "enabled": True,
            "format": "&7{DISPLAYNAME} &8» &f{MESSAGE}",
            "use_nicknames": True,
            "nickname_prefix": "",
            "allow_color_codes": False,
            "color_permission": "endstonecore.chat.color",
            "permission_formats": [],
        },
        "text": {
            "motd": {
                "enabled": True,
                "show_on_join": True,
                "lines": ["&6Welcome to the server.", "&7Use &f/help &7for commands."],
            },
            "rules": ["&61. &7Respect other players.", "&62. &7Do not cheat or exploit."],
            "info": ["&6Server Information", "&7Powered by EndstoneCore."],
        },
    }


def default_menus() -> dict[str, Any]:
    return {
        "menus": {
            "main": {
                "open_commands": ["servermenu", "mainmenu"],
                "permission": "",
                "title": "&6&lServer Menu",
                "content": "&7Choose an option.\n&7Player: &f%player_name%\n&7Balance: &a%balance%",
                "buttons": [
                    {"text": "&bKits", "actions": ["kits"]},
                    {"text": "&aShop", "actions": ["shop"]},
                    {"text": "&dWarps", "actions": ["warps"]},
                    {"text": "&eHomes", "actions": ["homes"]},
                    {"text": "&6Random Teleport", "actions": ["rtp"]},
                    {"text": "&2Balance", "actions": ["balance"]},
                    {"text": "&cRules", "actions": ["[player] rules"]},
                ],
            }
        },
    }


def default_kits() -> dict[str, Any]:
    return {
        "kits": {
            "starter": {
                "display_name": "&aStarter Kit",
                "cooldown_seconds": 86400,
                "items": [
                    {"type": "minecraft:stone_sword", "amount": 1},
                    {"type": "minecraft:stone_pickaxe", "amount": 1},
                    {"type": "minecraft:bread", "amount": 16},
                ],
            }
        }
    }


def default_shops() -> dict[str, Any]:
    return {
        "shops": {
            "blocks": {
                "display_name": "&6Blocks",
                "items": [
                    {"type": "minecraft:cobblestone", "amount": 64, "buy": 64.0, "sell": 16.0},
                    {"type": "minecraft:oak_log", "amount": 32, "buy": 96.0, "sell": 24.0},
                    {"type": "minecraft:glass", "amount": 32, "buy": 80.0, "sell": 20.0},
                ],
            },
            "ores": {
                "display_name": "&bOres",
                "items": [
                    {"type": "minecraft:coal", "amount": 16, "buy": 80.0, "sell": 32.0},
                    {"type": "minecraft:iron_ingot", "amount": 16, "buy": 240.0, "sell": 96.0},
                    {"type": "minecraft:diamond", "amount": 1, "buy": 250.0, "sell": 100.0},
                ],
            },
            "food": {
                "display_name": "&aFood",
                "items": [
                    {"type": "minecraft:bread", "amount": 16, "buy": 48.0, "sell": 12.0},
                    {"type": "minecraft:cooked_beef", "amount": 16, "buy": 96.0, "sell": 24.0},
                    {"type": "minecraft:golden_apple", "amount": 1, "buy": 300.0, "sell": 75.0},
                ],
            },
        }
    }


def default_data() -> dict[str, Any]:
    return {
        "version": 1,
        "players": {},
        "warps": {},
        "jails": {},
        "worth": {},
        "spawn": None,
        "tpr": {},
        "cooldowns": {},
    }


def default_lang() -> dict[str, Any]:
    return {
        "prefix": "&6Core &8> &r",
        "messages": {
            "error.no_permission": "&cYou do not have permission to use that command.",
            "error.players_only": "&cOnly players can use that command.",
            "error.player_missing": "&cPlayer not found.",
            "error.invalid_amount": "&cInvalid player or amount.",
            "error.teleport_failed": "&cTeleport failed.",
            "error.kit_missing": "&cThat kit does not exist.",
            "error.home_missing": "&cThat home does not exist.",
            "error.warp_missing": "&cThat warp does not exist.",
            "error.inventory_full": "&cYour inventory is full.",
            "error.not_enough_money": "&cYou do not have enough money.",
            "admin.reload": "&aConfiguration, language, and data reloaded.",
            "economy.balance": "&7Balance of &f{name}&7: &a{balance}",
            "economy.paid": "&aPaid &f{name} {amount}&a.",
            "economy.received": "&aYou received &f{amount}&a from &f{name}&a.",
            "kit.saved": "&aSaved kit &f{kit}&a with &f{count}&a item stacks.",
            "kit.delivered": "&aKit &f{kit}&a delivered to &f{name}&a.",
            "home.set": "&aHome &f{name}&a set.",
            "warp.set": "&aWarp &f{name}&a set.",
            "spawn.set": "&aServer spawn set.",
            "rtp.failed": "&cCould not find a safe RTP location.",
            "rtp.delay": "&eYou will be teleported in &f{seconds}&e seconds. Do not move.",
            "rtp.pending": "&cYou already have a pending RTP teleport.",
            "rtp.cancelled": "&cRTP cancelled because you moved.",
            "rtp.success": "&aTeleported &f{name}&a to &f{x}, {y}, {z}&a.",
            "shop.purchased": "&aPurchased &f{item}&a for &f{price}&a.",
            "shop.sold": "&aSold &f{amount}x {item}&a for &f{price}&a."
        },
    }
