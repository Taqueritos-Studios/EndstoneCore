# EndstoneCore

EndstoneCore is an all-in-one server plugin for Endstone 0.11. It includes economy, shops, kits, menus, homes, warps, random teleportation, chat formatting, moderation, and 164 registered commands.

It works without external economy, menu, kit, home, or warp plugins. EndstoneCore does not include a permissions manager: server owners who want custom players, groups, ranks, or grants should install a dedicated permissions plugin.

## Installation

1. Place the EndstoneCore `.whl` file inside your server's `plugins` folder.
2. Start or restart the server.
3. Edit the generated files inside `plugins/core`.
4. Run `/core reload` after changing configuration files.

## Configuration files

| File | Purpose |
| --- | --- |
| `config.json` | Economy, homes, RTP, chat, MOTD, rules, and general settings |
| `menus.json` | Custom menus, buttons, open commands, icons, and actions |
| `kits.json` | Kit items, names, and cooldowns |
| `shops.json` | Shop categories, items, buy prices, and sell prices |
| `lang.json` | Plugin prefix and messages |
| `data.json` | Player balances, homes, warps, cooldowns, and saved data |

Avoid editing `data.json` while the server is running.

## Command reference

All 164 registered commands are listed below. Commands which conflict with built-in Bedrock commands use the `core` prefix shown here.

| Category | Commands |
| --- | --- |
| Core, menus, and information | `/core`, `/menu`, `/mainmenu`, `/servermenu`, `/corehelp`, `/info`, `/motd`, `/rules`, `/customtext` |
| Economy and shops | `/balance`, `/balancetop`, `/pay`, `/paytoggle`, `/payconfirmtoggle`, `/eco`, `/setworth`, `/worth`, `/sell`, `/shop`, `/shops` |
| Kits | `/kit`, `/kits`, `/createkit`, `/delkit`, `/showkit`, `/kitreset` |
| Homes, warps, spawn, and RTP | `/home`, `/homes`, `/sethome`, `/delhome`, `/renamehome`, `/warp`, `/warps`, `/setwarp`, `/delwarp`, `/warpinfo`, `/corespawn`, `/setspawn`, `/rtp`, `/tpr`, `/settpr`, `/back` |
| Teleportation | `/coretp`, `/tpo`, `/tphere`, `/tpohere`, `/tppos`, `/tpall`, `/tpa`, `/tpahere`, `/tpaccept`, `/tpdeny`, `/tpacancel`, `/tptoggle`, `/tpauto`, `/tpaall`, `/tpoffline` |
| Messaging and social | `/coremsg`, `/r`, `/msgtoggle`, `/rtoggle`, `/ignore`, `/mail`, `/mute`, `/socialspy`, `/helpop`, `/afk`, `/nick`, `/realname`, `/coreme`, `/broadcast`, `/broadcastworld` |
| Player tools | `/god`, `/fly`, `/vanish`, `/heal`, `/feed`, `/rest`, `/speed`, `/compass`, `/getpos`, `/depth`, `/near`, `/top`, `/bottom`, `/corelist`, `/whois`, `/seen`, `/playtime`, `/ping`, `/suicide` |
| Inventory and items | `/clearinventory`, `/clearinventoryconfirmtoggle`, `/disposal`, `/invsee`, `/enderchest`, `/hat`, `/more`, `/repair`, `/itemname`, `/itemlore`, `/itemdb`, `/item`, `/coregive`, `/exp`, `/coreenchant`, `/potion`, `/powertool`, `/powertoollist`, `/powertooltoggle`, `/unlimited`, `/condense`, `/book`, `/skull`, `/editsign` |
| Moderation and administration | `/coreban`, `/banip`, `/tempban`, `/tempbanip`, `/coreunban`, `/unbanip`, `/corekick`, `/kickall`, `/corekill`, `/sudo`, `/coregamemode`, `/coretime`, `/coreweather`, `/thunder`, `/jailedplayers`, `/jails`, `/setjail`, `/deljail`, `/togglejail`, `/backup`, `/gc` |
| World, mobs, and utilities | `/anvil`, `/cartographytable`, `/grindstone`, `/loom`, `/smithingtable`, `/stonecutter`, `/workbench`, `/antioch`, `/beezooka`, `/bigtree`, `/break`, `/burn`, `/ext`, `/fireball`, `/firework`, `/ice`, `/jump`, `/kittycannon`, `/lightning`, `/nuke`, `/remove`, `/spawner`, `/spawnmob`, `/tree`, `/world`, `/ptime`, `/pweather`, `/corerecipe` |

Common syntax:

| Command | Description |
| --- | --- |
| `/core reload` | Reloads configuration files |
| `/balance [player]` | Shows a balance |
| `/pay <player> <amount>` | Sends money to another player |
| `/sethome [name]` | Creates a home |
| `/home [name]` | Teleports to a home |
| `/warp [name]` | Opens or uses server warps |
| `/tpa <player>` | Requests a teleport |
| `/coremsg <player> <message>` | Sends a private message |
| `/nick [player] <nickname\|off>` | Changes or removes a nickname |

## Command conflicts

Commands already provided by Bedrock use a `core` prefix so EndstoneCore can load without registration errors.

The complete renamed set is `/coreban`, `/coreenchant`, `/coregamemode`, `/coregive`, `/corehelp`, `/corekick`, `/corekill`, `/corelist`, `/coreme`, `/coremsg`, `/corerecipe`, `/coretime`, `/coretp`, `/coreunban`, `/coreweather`, and `/corespawn`.

## Economy and shops

The economy is built into EndstoneCore. Player balances, payments, item values, selling, and balance rankings work without another plugin.

Edit `shops.json` to add vanilla or custom items:

```json
{
    "type": "minecraft:diamond",
    "amount": 1,
    "buy": 250.0,
    "sell": 100.0
}
```

Custom item identifiers can be used in the `type` field.

## Kits

Kits support configurable cooldowns, custom names, item metadata, enchantments, GUI claiming, previews, and in-game editing.

```json
"starter": {
    "display_name": "&aStarter Kit",
    "cooldown_seconds": 86400,
    "items": [
        {"type": "minecraft:stone_sword", "amount": 1},
        {"type": "minecraft:bread", "amount": 16}
    ]
}
```

Use `/createkit` to save the contents of your inventory as a kit.

## Custom menus

Menus are configured in `menus.json`. Each menu can have its own commands, permission, title, content, icons, and buttons.

```json
"main": {
    "open_commands": ["servermenu", "mainmenu"],
    "permission": "",
    "title": "&6&lServer Menu",
    "content": "&7Welcome, &f%player_name%",
    "buttons": [
        {
            "text": "&bKits",
            "actions": ["kits"]
        },
        {
            "text": "&aGo to Spawn",
            "actions": ["[player] corespawn"]
        }
    ]
}
```

Available menu actions:

| Action | Result |
| --- | --- |
| `[player] command` | Runs a command as the player |
| `[console] command` | Runs a command from the console |
| `[message] text` | Sends a message to the player |
| `[broadcast] text` | Broadcasts a message |
| `[menu] menu_id` | Opens another menu |
| `[close]` | Closes the menu |
| `kits`, `shop`, `warps`, `homes`, `rtp`, `balance` | Runs a built-in menu action |

Menu placeholders include `%player_name%`, `%balance%`, `%online%`, `%max_players%`, `{player}`, and `{balance}`.

## Chat and nicknames

Nicknames are persistent and are used above the player and in formatted chat.

```json
"chat": {
    "enabled": true,
    "format": "&7{DISPLAYNAME} &8» &f{MESSAGE}",
    "use_nicknames": true,
    "nickname_prefix": "",
    "allow_color_codes": false,
    "color_permission": "endstonecore.chat.color",
    "permission_formats": []
}
```

Supported chat placeholders:

- `{DISPLAYNAME}`
- `{NICKNAME}`
- `{USERNAME}`
- `{MESSAGE}`
- `{PREFIX}`
- `{SUFFIX}`
- `%displayname%`, `%nickname%`, `%username%`, `%message%`, `%prefix%`, `%suffix%`

Use `/nick off` to remove your nickname. Operators can use `/nick <player> <nickname>`.

## MOTD

The MOTD can be displayed automatically when a player joins:

```json
"motd": {
    "enabled": true,
    "show_on_join": true,
    "lines": [
        "&6Welcome to the server.",
        "&7Use &f/help &7for commands."
    ]
}
```

Set `enabled` to `false` to disable it, or set `show_on_join` to `false` to keep `/motd` available without displaying it automatically.

## Random teleport

RTP includes a configurable range, cooldown, warm-up, safe-location attempts, and movement cancellation.

```json
"random_teleport_min": 500,
"random_teleport_max": 5000,
"rtp_cooldown_seconds": 300,
"rtp_delay_seconds": 5,
"rtp_attempts": 20
```

The player must remain still during the warm-up.

## Permissions

EndstoneCore only declares standard Endstone permission nodes so the server can protect commands. It does not provide users, groups, ranks, inheritance, or permission-assignment commands. Install a dedicated permissions plugin if you want to customize access. Without one, normal player commands are available to everyone and administrative commands default to server operators.

Command permissions use this format:

```text
endstonecore.command.<command>
```

Examples:

```text
endstonecore.command.home
endstonecore.command.kit
endstonecore.command.rtp
endstonecore.command.ban
endstonecore.chat.color
endstonecore.chat.format.admin
```

## Applying changes

Run `/core reload` after editing JSON files. Restart the server after replacing the plugin file or changing registered command names.
