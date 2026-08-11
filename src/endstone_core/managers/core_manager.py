from __future__ import annotations

import json
import math
import random
import time
from importlib.resources import files
from typing import Any, Callable

from endstone.form import ActionForm, ModalForm, TextInput
from endstone.inventory import ItemStack
from endstone.level import Location

from endstone_core.constants import COLOR, COMMAND_ALIASES, COMMAND_NAMES, CONFLICTING_COMMANDS, default_config, default_data, default_kits, default_lang, default_menus, default_shops
from endstone_core.storage import JsonStorage


class CoreManager:
    def __init__(self, plugin: Any):
        self.plugin = plugin
        self.server = plugin.server
        self.logger = plugin.logger
        self.storage = JsonStorage(self.logger)
        self.config_path = plugin.data_folder / "config.json"
        self.lang_path = plugin.data_folder / "lang.json"
        self.kits_path = plugin.data_folder / "kits.json"
        self.menus_path = plugin.data_folder / "menus.json"
        self.shops_path = plugin.data_folder / "shops.json"
        self.data_path = plugin.data_folder / "data.json"
        self.requests: dict[str, dict[str, Any]] = {}
        self.replies: dict[str, str] = {}
        self.pending_rtp: dict[str, Any] = {}
        self.config: dict[str, Any] = {}
        self.lang: dict[str, Any] = {}
        self.kits: dict[str, Any] = {}
        self.menus: dict[str, Any] = {}
        self.menu_commands: dict[str, str] = {}
        self.shops: dict[str, Any] = {}
        self.data: dict[str, Any] = {}
        self.load()

    def load(self) -> None:
        self.seed_resource("config.json", self.config_path)
        self.seed_resource("lang.json", self.lang_path)
        self.seed_resource("kits.json", self.kits_path)
        self.seed_resource("menus.json", self.menus_path)
        self.seed_resource("shops.json", self.shops_path)
        self.config = self.storage.load_dict(self.config_path, default_config())
        self.lang = self.storage.load_dict(self.lang_path, default_lang())
        self.config.setdefault("settings", {}).setdefault("rtp_delay_seconds", 5)
        chat = self.config.setdefault("chat", {})
        for key, value in default_config()["chat"].items():
            chat.setdefault(key, value)
        self.lang.setdefault("prefix", default_lang()["prefix"])
        messages = self.lang.setdefault("messages", {})
        for key, message in default_lang()["messages"].items():
            messages.setdefault(key, message)
        kits_document = self.storage.load_dict(self.kits_path, default_kits())
        menus_document = self.storage.load_dict(self.menus_path, default_menus())
        shops_document = self.storage.load_dict(self.shops_path, default_shops())
        self.kits = kits_document.setdefault("kits", {})
        self.menus = menus_document.setdefault("menus", {})
        self.shops = shops_document.setdefault("shops", {})
        self.data = self.storage.load_dict(self.data_path, default_data())
        for menu_id, menu in self.config.pop("menus", {}).items():
            current = self.menus.get(menu_id, {})
            merged = dict(current) if isinstance(current, dict) else {}
            if isinstance(menu, dict):
                merged.update(menu)
            self.menus[menu_id] = merged
        for kit_id, kit in self.config.pop("kits", {}).items():
            self.kits[kit_id] = kit
        for category_id, category in self.config.pop("shop", {}).items():
            self.shops[category_id] = category
        for kit_id, kit in self.data.pop("kits", {}).items():
            self.kits[kit_id] = kit
        motd = self.config.setdefault("text", {}).get("motd")
        if isinstance(motd, list):
            self.config["text"]["motd"] = {"enabled": True, "show_on_join": True, "lines": motd}
        self.refresh_menu_commands()
        self.save()

    def save(self) -> None:
        self.storage.save_dict(self.config_path, self.config)
        self.storage.save_dict(self.lang_path, self.lang)
        self.storage.save_dict(self.kits_path, {"kits": self.kits})
        self.storage.save_dict(self.menus_path, {"menus": self.menus})
        self.storage.save_dict(self.shops_path, {"shops": self.shops})
        self.storage.save_dict(self.data_path, self.data)

    def seed_resource(self, name: str, destination: Any) -> None:
        if destination.exists():
            return
        destination.parent.mkdir(parents=True, exist_ok=True)
        resource = files("endstone_core").joinpath(name)
        destination.write_text(resource.read_text(encoding="utf-8"), encoding="utf-8")

    def shutdown(self) -> None:
        for task in self.pending_rtp.values():
            task.cancel()
        self.pending_rtp.clear()
        now = int(time.time())
        for player in self.online_players():
            record = self.player_record(player)
            joined = int(record.get("session_started", now))
            record["playtime_seconds"] = int(record.get("playtime_seconds", 0)) + max(0, now - joined)
            record["session_started"] = now
        self.save()

    def execute(self, sender: Any, command: str, args: list[str]) -> bool:
        command = COMMAND_ALIASES.get(command, command)
        if command not in COMMAND_NAMES:
            return False
        if not self.has_permission(sender, f"endstonecore.command.{command}"):
            self.send(sender, "error.no_permission")
            return True
        if command in self.menu_commands:
            player = self.require_player(sender)
            if player is not None:
                self.open_main_menu(player, self.menu_commands[command])
            return True
        if command in {"motd", "rules", "info"}:
            self.show_text(sender, command)
            return True

        routes: dict[str, Callable[[Any, list[str]], None]] = {
            "core": self.command_core,
            "menu": self.command_menu,
            "shop": self.command_shop,
            "shops": self.command_shop,
            "balance": self.command_balance,
            "balancetop": self.command_balancetop,
            "pay": self.command_pay,
            "paytoggle": self.command_paytoggle,
            "payconfirmtoggle": self.command_payconfirmtoggle,
            "eco": self.command_eco,
            "setworth": self.command_setworth,
            "worth": self.command_worth,
            "sell": self.command_sell,
            "kit": self.command_kit,
            "kits": self.command_kit,
            "createkit": self.command_createkit,
            "delkit": self.command_delkit,
            "showkit": self.command_showkit,
            "kitreset": self.command_kitreset,
            "home": self.command_home,
            "homes": self.command_homes,
            "sethome": self.command_sethome,
            "delhome": self.command_delhome,
            "renamehome": self.command_renamehome,
            "warp": self.command_warp,
            "warps": self.command_warps,
            "setwarp": self.command_setwarp,
            "delwarp": self.command_delwarp,
            "warpinfo": self.command_warpinfo,
            "spawn": self.command_spawn,
            "setspawn": self.command_setspawn,
            "rtp": self.command_rtp,
            "tpr": self.command_rtp,
            "settpr": self.command_settpr,
            "back": self.command_back,
            "tp": self.command_tp,
            "tpo": self.command_tp,
            "tphere": self.command_tphere,
            "tpohere": self.command_tphere,
            "tppos": self.command_tppos,
            "tpall": self.command_tpall,
            "tpa": self.command_tpa,
            "tpahere": self.command_tpahere,
            "tpaccept": self.command_tpaccept,
            "tpdeny": self.command_tpdeny,
            "tpacancel": self.command_tpacancel,
            "tptoggle": self.command_tptoggle,
            "tpauto": self.command_tpauto,
            "tpaall": self.command_tpaall,
            "msg": self.command_msg,
            "r": self.command_reply,
            "msgtoggle": self.command_msgtoggle,
            "rtoggle": self.command_msgtoggle,
            "ignore": self.command_ignore,
            "mail": self.command_mail,
            "mute": self.command_mute,
            "socialspy": self.command_socialspy,
            "helpop": self.command_helpop,
            "afk": self.command_afk,
            "god": self.command_god,
            "fly": self.command_fly,
            "vanish": self.command_vanish,
            "nick": self.command_nick,
            "realname": self.command_realname,
            "heal": self.command_heal,
            "feed": self.command_feed,
            "rest": self.command_rest,
            "speed": self.command_speed,
            "clearinventory": self.command_clearinventory,
            "disposal": self.command_disposal,
            "invsee": self.command_invsee,
            "enderchest": self.command_enderchest,
            "hat": self.command_hat,
            "more": self.command_more,
            "repair": self.command_repair,
            "itemname": self.command_itemname,
            "itemlore": self.command_itemlore,
            "itemdb": self.command_itemdb,
            "getpos": self.command_getpos,
            "depth": self.command_depth,
            "near": self.command_near,
            "top": self.command_top,
            "bottom": self.command_bottom,
            "list": self.command_list,
            "whois": self.command_whois,
            "seen": self.command_seen,
            "playtime": self.command_playtime,
            "ping": self.command_ping,
            "gc": self.command_gc,
            "help": self.command_help,
            "me": self.command_me,
            "broadcast": self.command_broadcast,
            "broadcastworld": self.command_broadcast,
            "kick": self.command_kick,
            "kickall": self.command_kickall,
            "kill": self.command_kill,
            "suicide": self.command_suicide,
            "ban": self.command_ban,
            "banip": self.command_banip,
            "tempban": self.command_tempban,
            "tempbanip": self.command_tempbanip,
            "unban": self.command_unban,
            "unbanip": self.command_unbanip,
            "sudo": self.command_sudo,
            "give": self.command_give,
            "item": self.command_item,
            "gamemode": self.command_gamemode,
            "exp": self.command_exp,
            "enchant": self.command_enchant,
            "potion": self.command_potion,
            "spawnmob": self.command_spawnmob,
            "time": self.command_time,
            "weather": self.command_weather,
            "thunder": self.command_weather,
            "jails": self.command_jails,
            "setjail": self.command_setjail,
            "deljail": self.command_deljail,
            "jailedplayers": self.command_jailedplayers,
            "togglejail": self.command_togglejail,
        }
        route = routes.get(command)
        if route is not None:
            route(sender, args)
            return True
        self.command_adapted(sender, command, args)
        return True

    def command_core(self, sender: Any, args: list[str]) -> None:
        if args and args[0].lower() == "reload":
            self.load()
            self.send(sender, "admin.reload")
            return
        if self.is_player(sender):
            self.open_admin_menu(sender) if self.is_op(sender) else self.open_main_menu(sender)
            return
        self.send(sender, f"&aEndstoneCore is active with &f{len(COMMAND_NAMES)}&a commands.")

    def command_menu(self, sender: Any, args: list[str]) -> None:
        player = self.require_player(sender)
        if player is not None:
            self.open_main_menu(player, args[0] if args else "main")

    def open_main_menu(self, player: Any, menu_id: str = "main") -> None:
        menu = self.menus.get(menu_id)
        if not isinstance(menu, dict):
            self.send(player, "&cThat menu does not exist.")
            return
        permission = str(menu.get("permission", "")).strip()
        if permission and not self.has_permission(player, permission):
            self.send(player, "error.no_permission")
            return
        form = ActionForm(title=self.menu_text(player, str(menu.get("title", menu_id))), content=self.menu_text(player, str(menu.get("content", ""))))
        buttons = menu.get("buttons", [])
        entries = buttons.values() if isinstance(buttons, dict) else buttons
        for button in entries:
            if not isinstance(button, dict):
                continue
            button_permission = str(button.get("permission", "")).strip()
            if button_permission and not self.has_permission(player, button_permission):
                continue
            text = self.menu_text(player, str(button.get("text", "Button")))
            actions = button.get("actions", button.get("action", []))
            actions = [actions] if isinstance(actions, str) else list(actions)
            form.add_button(text, icon=button.get("icon"), on_click=lambda clicked, values=actions: self.run_menu_actions(clicked, values))
        player.send_form(form)

    def run_menu_actions(self, player: Any, actions: list[Any]) -> None:
        for action in actions:
            self.run_menu_action(player, str(action).strip())

    def run_menu_action(self, player: Any, action: str) -> None:
        action = self.menu_text(player, action)
        lower = action.lower()
        if action == "kits":
            self.open_kits_menu(player)
        elif action == "shop":
            self.open_shop_menu(player)
        elif action == "warps":
            self.open_warps_menu(player)
        elif action == "homes":
            self.open_homes_menu(player)
        elif action == "rtp":
            self.random_teleport(player)
        elif action == "balance":
            self.command_balance(player, [])
        elif lower.startswith("[player] "):
            player.perform_command(action[9:].lstrip("/"))
        elif lower.startswith("[console] "):
            self.dispatch(action[10:].lstrip("/"))
        elif lower.startswith("[message] "):
            self.send_raw(player, action[10:])
        elif lower.startswith("[broadcast] "):
            self.server.broadcast_message(action[12:])
        elif lower.startswith("[menu] "):
            self.open_main_menu(player, action[7:].strip())
        elif lower in {"[close]", "close"}:
            return
        elif lower.startswith("command:"):
            player.perform_command(action[8:].lstrip("/"))
        elif lower.startswith("menu:"):
            self.open_main_menu(player, action[5:])

    def refresh_menu_commands(self) -> None:
        self.menu_commands.clear()
        reserved = set(COMMAND_NAMES) | set(COMMAND_ALIASES)
        allowed_registered = {"menu", "mainmenu", "servermenu"}
        for menu_id, menu in self.menus.items():
            if not isinstance(menu, dict):
                continue
            commands = menu.get("open_commands", [])
            commands = [commands] if isinstance(commands, str) else commands
            for command in commands:
                name = str(command).strip().lower().lstrip("/").split(" ", 1)[0]
                if name and (name not in reserved or name in allowed_registered):
                    self.menu_commands[name] = menu_id

    def open_menu_command(self, player: Any, command: str) -> bool:
        name = command.strip().lower().lstrip("/").split(" ", 1)[0]
        menu_id = self.menu_commands.get(name)
        if menu_id is None:
            return False
        self.open_main_menu(player, menu_id)
        return True

    def menu_text(self, player: Any, value: str) -> str:
        replacements = {
            "%player_name%": self.sender_name(player),
            "%balance%": self.money(self.get_balance(player)),
            "%online%": str(len(self.online_players())),
            "%max_players%": str(getattr(self.server, "max_players", 0)),
            "{player}": self.sender_name(player),
            "{balance}": self.money(self.get_balance(player)),
        }
        for key, replacement in replacements.items():
            value = value.replace(key, replacement)
        return self.color(value)

    def open_admin_menu(self, player: Any) -> None:
        form = ActionForm(title=self.color("&c&lEndstoneCore Admin"), content=self.color("&7Manage the server core."))
        form.add_button(self.color("&6Server Menu"), on_click=lambda clicked: self.open_main_menu(clicked))
        form.add_button(self.color("&bKit Editor"), on_click=lambda clicked: self.open_kit_editor(clicked))
        form.add_button(self.color("&aShop Preview"), on_click=lambda clicked: self.open_shop_menu(clicked))
        form.add_button(self.color("&dWarps"), on_click=lambda clicked: self.open_warps_menu(clicked))
        form.add_button(self.color("&eSet Spawn Here"), on_click=lambda clicked: self.set_spawn(clicked))
        form.add_button(self.color("&7Reload Files"), on_click=lambda clicked: self.reload_from_menu(clicked))
        player.send_form(form)

    def reload_from_menu(self, player: Any) -> None:
        self.load()
        self.send(player, "admin.reload")
        self.open_admin_menu(player)

    def command_shop(self, sender: Any, args: list[str]) -> None:
        player = self.require_player(sender)
        if player is not None:
            self.open_shop_menu(player, args[0] if args else "")

    def open_shop_menu(self, player: Any, category_id: str = "") -> None:
        categories = self.shops
        if category_id and category_id in categories:
            self.open_shop_category(player, category_id)
            return
        form = ActionForm(title=self.color("&a&lServer Shop"), content=self.color("&7Balance: &f{balance}", balance=self.money(self.get_balance(player))))
        for key, category in categories.items():
            form.add_button(self.color(str(category.get("display_name", key))), on_click=lambda clicked, selected=key: self.open_shop_category(clicked, selected))
        form.add_button(self.color("&8Back"), on_click=lambda clicked: self.open_main_menu(clicked))
        player.send_form(form)

    def open_shop_category(self, player: Any, category_id: str) -> None:
        category = self.shops.get(category_id, {})
        form = ActionForm(title=self.color(str(category.get("display_name", category_id))), content=self.color("&7Select an item."))
        for item in category.get("items", []):
            label = self.item_label(item)
            form.add_button(self.color("&f{label}\n&8Buy {buy} | Sell {sell}", label=label, buy=self.money(item.get("buy", 0)), sell=self.money(item.get("sell", 0))), on_click=lambda clicked, selected=item: self.open_shop_item(clicked, category_id, selected))
        form.add_button(self.color("&8Back"), on_click=lambda clicked: self.open_shop_menu(clicked))
        player.send_form(form)

    def open_shop_item(self, player: Any, category_id: str, item: dict[str, Any]) -> None:
        form = ActionForm(title=self.color("&a{item}", item=self.item_label(item)), content=self.color("&7Balance: &f{balance}", balance=self.money(self.get_balance(player))))
        form.add_button(self.color("&aBuy &f{amount} &7for &f{price}", amount=item.get("amount", 1), price=self.money(item.get("buy", 0))), on_click=lambda clicked: self.shop_buy(clicked, item, category_id))
        form.add_button(self.color("&eSell &f{amount} &7for &f{price}", amount=item.get("amount", 1), price=self.money(item.get("sell", 0))), on_click=lambda clicked: self.shop_sell(clicked, item, category_id))
        form.add_button(self.color("&8Back"), on_click=lambda clicked: self.open_shop_category(clicked, category_id))
        player.send_form(form)

    def shop_buy(self, player: Any, item: dict[str, Any], category_id: str) -> None:
        price = max(0.0, float(item.get("buy", 0)))
        if self.get_balance(player) < price:
            self.send(player, "error.not_enough_money")
            return
        stack = self.create_item(item)
        leftovers = player.inventory.add_item(stack)
        if leftovers:
            self.send(player, "error.inventory_full")
            return
        self.change_balance(player, -price)
        self.send(player, "shop.purchased", item=self.item_label(item), price=self.money(price))
        self.open_shop_category(player, category_id)

    def shop_sell(self, player: Any, item: dict[str, Any], category_id: str) -> None:
        amount = max(1, int(item.get("amount", 1)))
        item_id = self.normalize_item_id(str(item.get("type", "")))
        if self.count_item(player.inventory, item_id) < amount:
            self.send(player, "&cYou do not have enough of that item.")
            return
        self.remove_item_amount(player.inventory, item_id, amount)
        price = max(0.0, float(item.get("sell", 0)))
        self.change_balance(player, price)
        self.send(player, "shop.sold", amount=amount, item=item_id, price=self.money(price))
        self.open_shop_category(player, category_id)

    def command_balance(self, sender: Any, args: list[str]) -> None:
        target = self.resolve_target(sender, args[0] if args else "")
        if target is None:
            return
        self.send(sender, "economy.balance", name=self.target_name(target), balance=self.money(self.get_balance(target)))

    def command_balancetop(self, sender: Any, args: list[str]) -> None:
        rows = sorted(self.data.get("players", {}).values(), key=lambda value: float(value.get("balance", 0)), reverse=True)[:10]
        self.send(sender, "&6&lBalance Top")
        for index, row in enumerate(rows, 1):
            self.send_raw(sender, self.color("&7{rank}. &f{name} &8- &a{balance}", rank=index, name=row.get("name", "Unknown"), balance=self.money(row.get("balance", 0))))

    def command_pay(self, sender: Any, args: list[str]) -> None:
        player = self.require_player(sender)
        if player is None or len(args) < 2:
            self.send(sender, "&cUsage: /pay <player> <amount>")
            return
        target = self.find_record(args[0])
        amount = self.parse_money(args[1])
        if target is None or amount is None or amount <= 0:
            self.send(sender, "error.invalid_amount")
            return
        if not bool(target.get("pay_enabled", True)):
            self.send(sender, "&cThat player is not accepting payments.")
            return
        if self.player_record(player) is target:
            self.send(sender, "&cYou cannot pay yourself.")
            return
        if self.get_balance(player) < amount:
            self.send(sender, "error.not_enough_money")
            return
        self.change_balance(player, -amount)
        self.change_balance(target, amount)
        self.send(sender, "economy.paid", name=target.get("name", args[0]), amount=self.money(amount))
        online = self.find_player(str(target.get("name", "")))
        if online is not None:
            self.send(online, "economy.received", amount=self.money(amount), name=player.name)

    def command_paytoggle(self, sender: Any, args: list[str]) -> None:
        self.toggle_record_state(sender, "pay_enabled", "payments", invert=True)

    def command_payconfirmtoggle(self, sender: Any, args: list[str]) -> None:
        self.toggle_record_state(sender, "pay_confirm", "payment confirmation")

    def command_eco(self, sender: Any, args: list[str]) -> None:
        if len(args) < 2:
            self.send(sender, "&cUsage: /eco <give|take|set|reset> <player> [amount]")
            return
        action = args[0].lower()
        target = self.find_record(args[1], create=True)
        amount = self.parse_money(args[2]) if len(args) > 2 else float(self.setting("starting_balance", 1000))
        if target is None or amount is None or amount < 0:
            self.send(sender, "&cInvalid player or amount.")
            return
        if action == "give":
            self.change_balance(target, amount)
        elif action == "take":
            self.change_balance(target, -amount)
        elif action in {"set", "reset"}:
            target["balance"] = amount
            self.save()
        else:
            self.send(sender, "&cUsage: /eco <give|take|set|reset> <player> [amount]")
            return
        self.send(sender, "&aUpdated &f{name}&a to &f{balance}&a.", name=target.get("name", args[1]), balance=self.money(target.get("balance", 0)))

    def command_setworth(self, sender: Any, args: list[str]) -> None:
        if not args:
            self.send(sender, "&cUsage: /setworth [item] <price>")
            return
        player = sender if self.is_player(sender) else None
        item_id = self.held_item_id(player) if len(args) == 1 else self.normalize_item_id(args[0])
        value = self.parse_money(args[-1])
        if not item_id or value is None or value < 0:
            self.send(sender, "&cInvalid item or price.")
            return
        self.data.setdefault("worth", {})[item_id] = value
        self.save()
        self.send(sender, "&aSet &f{item}&a worth to &f{price}&a.", item=item_id, price=self.money(value))

    def command_worth(self, sender: Any, args: list[str]) -> None:
        player = self.require_player(sender)
        if player is None:
            return
        item_id = self.normalize_item_id(args[0]) if args else self.held_item_id(player)
        value = self.item_worth(item_id)
        self.send(sender, "&7Worth of &f{item}&7: &a{price} &7each.", item=item_id or "air", price=self.money(value))

    def command_sell(self, sender: Any, args: list[str]) -> None:
        player = self.require_player(sender)
        if player is None:
            return
        item_id = self.held_item_id(player)
        available = self.count_item(player.inventory, item_id)
        amount = available if args and args[0].lower() == "all" else self.parse_positive_int(args[0], 1) if args else 1
        value = self.item_worth(item_id)
        if not item_id or value <= 0 or available < amount:
            self.send(sender, "&cThat item cannot be sold or you do not have enough.")
            return
        self.remove_item_amount(player.inventory, item_id, amount)
        self.change_balance(player, value * amount)
        self.send(sender, "&aSold &f{amount}x {item}&a for &f{price}&a.", amount=amount, item=item_id, price=self.money(value * amount))

    def command_kit(self, sender: Any, args: list[str]) -> None:
        player = self.require_player(sender)
        if player is None:
            return
        if not args:
            self.open_kits_menu(player)
            return
        target = self.find_player(args[1]) if len(args) > 1 and self.is_op(sender) else player
        if target is None:
            self.send(sender, "&cThat player is not online.")
            return
        self.give_kit(sender, target, args[0])

    def open_kits_menu(self, player: Any) -> None:
        form = ActionForm(title=self.color("&b&lKits"), content=self.color("&7Select a kit to claim or preview."))
        for kit_id, kit in sorted(self.kits.items()):
            remaining = self.kit_remaining(player, kit_id)
            status = "&aReady" if remaining <= 0 else f"&c{self.duration_text(remaining)}"
            form.add_button(self.color("{name}\n{status}", name=kit.get("display_name", kit_id), status=status), on_click=lambda clicked, selected=kit_id: self.open_kit_menu(clicked, selected))
        form.add_button(self.color("&8Back"), on_click=lambda clicked: self.open_main_menu(clicked))
        player.send_form(form)

    def open_kit_menu(self, player: Any, kit_id: str) -> None:
        kit = self.kits.get(kit_id)
        if kit is None:
            self.open_kits_menu(player)
            return
        lines = [self.item_label(item) for item in kit.get("items", [])]
        form = ActionForm(title=self.color(str(kit.get("display_name", kit_id))), content=self.color("&7Cooldown: &f{cooldown}\n\n&7{items}", cooldown=self.duration_text(int(kit.get("cooldown_seconds", 0))), items="\n".join(lines)))
        form.add_button(self.color("&aClaim Kit"), on_click=lambda clicked: self.give_kit(clicked, clicked, kit_id))
        form.add_button(self.color("&8Back"), on_click=lambda clicked: self.open_kits_menu(clicked))
        player.send_form(form)

    def give_kit(self, sender: Any, target: Any, kit_id: str) -> None:
        normalized = kit_id.strip().lower()
        kit = self.kits.get(normalized)
        if kit is None:
            self.send(sender, "error.kit_missing")
            return
        remaining = self.kit_remaining(target, normalized)
        if remaining > 0 and not self.is_op(sender):
            self.send(sender, "&cWait &f{time}&c before claiming that kit again.", time=self.duration_text(remaining))
            return
        leftovers = 0
        for item in kit.get("items", []):
            leftovers += len(target.inventory.add_item(self.create_item(item)))
        cooldown = max(0, int(kit.get("cooldown_seconds", 0)))
        self.data.setdefault("cooldowns", {})[self.cooldown_key(target, normalized)] = int(time.time()) + cooldown
        self.save()
        self.send(sender, "kit.delivered", kit=normalized, name=target.name)
        if leftovers:
            self.send(target, "&eSome items did not fit in your inventory.")

    def command_createkit(self, sender: Any, args: list[str]) -> None:
        player = self.require_player(sender)
        if player is None:
            return
        if not args:
            self.open_create_kit_form(player)
            return
        cooldown = self.parse_duration(args[1]) if len(args) > 1 else int(self.setting("default_kit_cooldown_seconds", 86400))
        self.create_kit_from_inventory(player, args[0], cooldown)

    def open_kit_editor(self, player: Any) -> None:
        form = ActionForm(title=self.color("&b&lKit Editor"), content=self.color("&7Create or edit kits from your inventory."))
        form.add_button(self.color("&aCreate Kit"), on_click=lambda clicked: self.open_create_kit_form(clicked))
        for kit_id, kit in sorted(self.kits.items()):
            form.add_button(self.color(str(kit.get("display_name", kit_id))), on_click=lambda clicked, selected=kit_id: self.open_kit_editor_detail(clicked, selected))
        form.add_button(self.color("&8Back"), on_click=lambda clicked: self.open_admin_menu(clicked))
        player.send_form(form)

    def open_create_kit_form(self, player: Any) -> None:
        form = ModalForm(title=self.color("&aCreate Kit"), submit_button=self.color("&aCreate"))
        form.add_control(TextInput(label=self.color("&7Kit ID"), placeholder="starter"))
        form.add_control(TextInput(label=self.color("&7Display name"), placeholder="&aStarter Kit"))
        form.add_control(TextInput(label=self.color("&7Cooldown"), placeholder="1d", default_value="1d"))
        form.on_submit = lambda clicked, response: self.submit_create_kit(clicked, response)
        player.send_form(form)

    def submit_create_kit(self, player: Any, response: Any) -> None:
        kit_id, display_name, cooldown_text = self.modal_values(response, 3)
        normalized = self.normalize_key(kit_id)
        if not normalized:
            self.send(player, "&cUse a valid kit ID.")
            return
        self.create_kit_from_inventory(player, normalized, self.parse_duration(cooldown_text), display_name or normalized)

    def create_kit_from_inventory(self, player: Any, kit_id: str, cooldown: int, display_name: str = "") -> None:
        normalized = self.normalize_key(kit_id)
        if not normalized:
            self.send(player, "&cUse a valid kit ID.")
            return
        items = [self.serialize_item(item) for item in player.inventory.contents if self.item_id(item)]
        self.kits[normalized] = {
            "display_name": display_name or normalized,
            "cooldown_seconds": max(0, cooldown),
            "items": items,
        }
        self.save()
        self.send(player, "kit.saved", kit=normalized, count=len(items))

    def open_kit_editor_detail(self, player: Any, kit_id: str) -> None:
        kit = self.kits.get(kit_id)
        if kit is None:
            self.open_kit_editor(player)
            return
        form = ActionForm(title=self.color(str(kit.get("display_name", kit_id))), content=self.color("&7ID: &f{id}\n&7Items: &f{items}\n&7Cooldown: &f{cooldown}", id=kit_id, items=len(kit.get("items", [])), cooldown=self.duration_text(int(kit.get("cooldown_seconds", 0)))))
        form.add_button(self.color("&eReplace Items from Inventory"), on_click=lambda clicked: self.replace_kit_items(clicked, kit_id))
        form.add_button(self.color("&6Edit Name and Cooldown"), on_click=lambda clicked: self.open_edit_kit_form(clicked, kit_id))
        form.add_button(self.color("&bPreview"), on_click=lambda clicked: self.open_kit_menu(clicked, kit_id))
        form.add_button(self.color("&cDelete Kit"), on_click=lambda clicked: self.open_delete_kit_confirmation(clicked, kit_id))
        form.add_button(self.color("&8Back"), on_click=lambda clicked: self.open_kit_editor(clicked))
        player.send_form(form)

    def replace_kit_items(self, player: Any, kit_id: str) -> None:
        kit = self.kits.get(kit_id)
        if kit is None:
            return
        kit["items"] = [self.serialize_item(item) for item in player.inventory.contents if self.item_id(item)]
        self.save()
        self.send(player, "&aKit items updated.")
        self.open_kit_editor_detail(player, kit_id)

    def open_edit_kit_form(self, player: Any, kit_id: str) -> None:
        kit = self.kits.get(kit_id, {})
        form = ModalForm(title=self.color("&6Edit Kit"), submit_button=self.color("&6Save"))
        form.add_control(TextInput(label=self.color("&7Display name"), default_value=str(kit.get("display_name", kit_id))))
        form.add_control(TextInput(label=self.color("&7Cooldown"), default_value=str(kit.get("cooldown_seconds", 0))))
        form.on_submit = lambda clicked, response: self.submit_edit_kit(clicked, kit_id, response)
        player.send_form(form)

    def submit_edit_kit(self, player: Any, kit_id: str, response: Any) -> None:
        name, cooldown = self.modal_values(response, 2)
        kit = self.kits.get(kit_id)
        if kit is None:
            return
        kit["display_name"] = name or kit_id
        kit["cooldown_seconds"] = self.parse_duration(cooldown)
        self.save()
        self.send(player, "&aKit updated.")
        self.open_kit_editor_detail(player, kit_id)

    def open_delete_kit_confirmation(self, player: Any, kit_id: str) -> None:
        form = ActionForm(title=self.color("&c&lDelete Kit"), content=self.color("&cDelete &f{kit}&c permanently?", kit=kit_id))
        form.add_button(self.color("&cConfirm Delete"), on_click=lambda clicked: self.delete_kit(clicked, kit_id))
        form.add_button(self.color("&8Cancel"), on_click=lambda clicked: self.open_kit_editor_detail(clicked, kit_id))
        player.send_form(form)

    def delete_kit(self, player: Any, kit_id: str) -> None:
        self.kits.pop(kit_id, None)
        self.save()
        self.send(player, "&aDeleted kit &f{kit}&a.", kit=kit_id)
        self.open_kit_editor(player)

    def command_delkit(self, sender: Any, args: list[str]) -> None:
        if not args:
            self.send(sender, "&cUsage: /delkit <kit>")
            return
        if args[0].lower() not in self.kits:
            self.send(sender, "&cThat kit does not exist.")
            return
        self.kits.pop(args[0].lower())
        self.save()
        self.send(sender, "&aKit deleted.")

    def command_showkit(self, sender: Any, args: list[str]) -> None:
        if not args:
            self.send(sender, "&cUsage: /showkit <kit>")
            return
        kit = self.kits.get(args[0].lower())
        if kit is None:
            self.send(sender, "&cThat kit does not exist.")
            return
        self.send(sender, "&6{name}", name=kit.get("display_name", args[0]))
        for item in kit.get("items", []):
            self.send_raw(sender, self.color("&7- &f{item}", item=self.item_label(item)))

    def command_kitreset(self, sender: Any, args: list[str]) -> None:
        if not args:
            self.send(sender, "&cUsage: /kitreset <kit> [player]")
            return
        target = self.find_player(args[1]) if len(args) > 1 else sender if self.is_player(sender) else None
        if target is None:
            self.send(sender, "&cPlayer not found.")
            return
        self.data.setdefault("cooldowns", {}).pop(self.cooldown_key(target, args[0].lower()), None)
        self.save()
        self.send(sender, "&aKit cooldown reset.")

    def command_homes(self, sender: Any, args: list[str]) -> None:
        player = self.require_player(sender)
        if player is not None:
            self.open_homes_menu(player)

    def open_homes_menu(self, player: Any) -> None:
        homes = self.player_record(player).get("homes", {})
        form = ActionForm(title=self.color("&e&lHomes"), content=self.color("&7Homes: &f{count}&8/&f{maximum}", count=len(homes), maximum=self.setting("max_homes", 5)))
        for name in sorted(homes):
            form.add_button(self.color("&f{name}", name=name), on_click=lambda clicked, selected=name: self.teleport_saved(clicked, homes[selected], f"home {selected}"))
        form.add_button(self.color("&aSet Home Here"), on_click=lambda clicked: self.open_sethome_form(clicked))
        form.add_button(self.color("&8Back"), on_click=lambda clicked: self.open_main_menu(clicked))
        player.send_form(form)

    def open_sethome_form(self, player: Any) -> None:
        form = ModalForm(title=self.color("&aSet Home"), submit_button=self.color("&aSave"))
        form.add_control(TextInput(label=self.color("&7Home name"), default_value="home"))
        form.on_submit = lambda clicked, response: self.set_home(clicked, self.modal_values(response, 1)[0])
        player.send_form(form)

    def command_sethome(self, sender: Any, args: list[str]) -> None:
        player = self.require_player(sender)
        if player is not None:
            self.set_home(player, args[0] if args else "home")

    def set_home(self, player: Any, name: str) -> None:
        normalized = self.normalize_key(name)
        if not normalized:
            self.send(player, "&cUse a valid home name.")
            return
        homes = self.player_record(player).setdefault("homes", {})
        if normalized not in homes and len(homes) >= int(self.setting("max_homes", 5)) and not self.is_op(player):
            self.send(player, "&cYou have reached your home limit.")
            return
        homes[normalized] = self.serialize_location(player.location)
        self.save()
        self.send(player, "home.set", name=normalized)

    def command_home(self, sender: Any, args: list[str]) -> None:
        player = self.require_player(sender)
        if player is None:
            return
        if not args:
            homes = self.player_record(player).get("homes", {})
            if len(homes) != 1:
                self.open_homes_menu(player)
                return
            name = next(iter(homes))
        else:
            name = args[0].lower()
        home = self.player_record(player).get("homes", {}).get(name)
        if home is None:
            self.send(player, "error.home_missing")
            return
        self.teleport_saved(player, home, f"home {name}")

    def command_delhome(self, sender: Any, args: list[str]) -> None:
        player = self.require_player(sender)
        if player is None or not args:
            self.send(sender, "&cUsage: /delhome <name>")
            return
        removed = self.player_record(player).get("homes", {}).pop(args[0].lower(), None)
        self.save()
        self.send(player, "&aHome deleted." if removed is not None else "&cThat home does not exist.")

    def command_renamehome(self, sender: Any, args: list[str]) -> None:
        player = self.require_player(sender)
        if player is None or len(args) < 2:
            self.send(sender, "&cUsage: /renamehome <old> <new>")
            return
        homes = self.player_record(player).get("homes", {})
        old = args[0].lower()
        new = self.normalize_key(args[1])
        if old not in homes or not new:
            self.send(player, "&cInvalid home name.")
            return
        homes[new] = homes.pop(old)
        self.save()
        self.send(player, "&aHome renamed to &f{name}&a.", name=new)

    def command_warps(self, sender: Any, args: list[str]) -> None:
        player = self.require_player(sender)
        if player is not None:
            self.open_warps_menu(player)

    def open_warps_menu(self, player: Any) -> None:
        form = ActionForm(title=self.color("&d&lWarps"), content=self.color("&7Choose a destination."))
        for name in sorted(self.data.get("warps", {})):
            form.add_button(self.color("&f{name}", name=name), on_click=lambda clicked, selected=name: self.teleport_saved(clicked, self.data["warps"][selected], f"warp {selected}"))
        form.add_button(self.color("&8Back"), on_click=lambda clicked: self.open_main_menu(clicked))
        player.send_form(form)

    def command_warp(self, sender: Any, args: list[str]) -> None:
        player = self.require_player(sender)
        if player is None:
            return
        if not args:
            self.open_warps_menu(player)
            return
        location = self.data.get("warps", {}).get(args[0].lower())
        if location is None:
            self.send(player, "error.warp_missing")
            return
        self.teleport_saved(player, location, f"warp {args[0].lower()}")

    def command_setwarp(self, sender: Any, args: list[str]) -> None:
        player = self.require_player(sender)
        if player is None or not args:
            self.send(sender, "&cUsage: /setwarp <name>")
            return
        name = self.normalize_key(args[0])
        if not name:
            self.send(player, "&cUse a valid warp name.")
            return
        self.data.setdefault("warps", {})[name] = self.serialize_location(player.location)
        self.save()
        self.send(player, "warp.set", name=name)

    def command_delwarp(self, sender: Any, args: list[str]) -> None:
        if not args:
            self.send(sender, "&cUsage: /delwarp <name>")
            return
        removed = self.data.get("warps", {}).pop(args[0].lower(), None)
        self.save()
        self.send(sender, "&aWarp deleted." if removed is not None else "&cThat warp does not exist.")

    def command_warpinfo(self, sender: Any, args: list[str]) -> None:
        if not args or args[0].lower() not in self.data.get("warps", {}):
            self.send(sender, "&cUsage: /warpinfo <warp>")
            return
        location = self.data["warps"][args[0].lower()]
        self.send(sender, "&7Warp &f{name}&7: &f{dimension} {x}, {y}, {z}", name=args[0].lower(), **location)

    def command_setspawn(self, sender: Any, args: list[str]) -> None:
        player = self.require_player(sender)
        if player is not None:
            self.set_spawn(player)

    def set_spawn(self, player: Any) -> None:
        self.data["spawn"] = self.serialize_location(player.location)
        self.save()
        self.send(player, "spawn.set")

    def command_spawn(self, sender: Any, args: list[str]) -> None:
        player = self.require_player(sender)
        if player is None:
            return
        if not isinstance(self.data.get("spawn"), dict):
            self.send(player, "&cServer spawn has not been set.")
            return
        self.teleport_saved(player, self.data["spawn"], "spawn")

    def command_rtp(self, sender: Any, args: list[str]) -> None:
        player = self.find_player(args[0]) if args and self.is_op(sender) else self.require_player(sender)
        if player is None:
            self.send(sender, "&cPlayer not found.")
            return
        self.random_teleport(player, sender)

    def random_teleport(self, player: Any, sender: Any | None = None) -> None:
        sender = sender or player
        player_key = self.player_key(player)
        cooldown_key = f"rtp:{player_key}"
        until = int(self.data.setdefault("cooldowns", {}).get(cooldown_key, 0))
        remaining = until - int(time.time())
        if remaining > 0 and not self.is_op(sender):
            self.send(sender, "&cWait &f{time}&c before using RTP again.", time=self.duration_text(remaining))
            return
        if player_key in self.pending_rtp:
            self.send(sender, "rtp.pending")
            return
        delay = max(0, int(self.setting("rtp_delay_seconds", 5)))
        if delay > 0:
            task = self.server.scheduler.run_task(self.plugin, lambda: self.finish_random_teleport(player_key, sender), delay=delay * 20)
            self.pending_rtp[player_key] = task
            self.send(player, "rtp.delay", seconds=delay)
            return
        self.perform_random_teleport(player, sender)

    def finish_random_teleport(self, player_key: str, sender: Any) -> None:
        if self.pending_rtp.pop(player_key, None) is None:
            return
        player = self.find_player_by_key(player_key)
        if player is not None:
            self.perform_random_teleport(player, sender)

    def perform_random_teleport(self, player: Any, sender: Any) -> None:
        cooldown_key = f"rtp:{self.player_key(player)}"
        minimum = max(0, int(self.setting("random_teleport_min", 500)))
        maximum = max(minimum + 1, int(self.setting("random_teleport_max", 5000)))
        dimension = player.dimension
        unsafe = {"minecraft:water", "minecraft:lava", "minecraft:cactus", "minecraft:magma", "minecraft:fire"}
        destination = None
        for _ in range(max(1, int(self.setting("rtp_attempts", 20)))):
            angle = random.random() * math.tau
            distance = random.randint(minimum, maximum)
            x = int(math.cos(angle) * distance)
            z = int(math.sin(angle) * distance)
            try:
                y = int(dimension.get_highest_block_y_at(x, z)) + 1
                block = dimension.get_block_at(x, y - 1, z)
                block_type = str(getattr(getattr(block, "type", None), "id", getattr(block, "type", ""))).lower()
                if block_type not in unsafe and y > -60:
                    destination = Location(dimension, x + 0.5, y, z + 0.5, 0, 0)
                    break
            except Exception:
                continue
        if destination is None:
            self.send(sender, "rtp.failed")
            return
        self.remember_back(player)
        if not player.teleport(destination):
            self.send(sender, "&cTeleport failed.")
            return
        self.data["cooldowns"][cooldown_key] = int(time.time()) + max(0, int(self.setting("rtp_cooldown_seconds", 300)))
        self.save()
        self.send(sender, "rtp.success", name=player.name, x=int(destination.x), y=int(destination.y), z=int(destination.z))

    def handle_player_move(self, player: Any) -> None:
        self.clear_afk(player)
        task = self.pending_rtp.pop(self.player_key(player), None)
        if task is None:
            return
        task.cancel()
        self.send(player, "rtp.cancelled")

    def cancel_pending_rtp(self, player: Any) -> None:
        task = self.pending_rtp.pop(self.player_key(player), None)
        if task is not None:
            task.cancel()

    def command_settpr(self, sender: Any, args: list[str]) -> None:
        if len(args) < 2 or args[0].lower() not in {"minrange", "maxrange", "cooldown"}:
            self.send(sender, "&cUsage: /settpr <minrange|maxrange|cooldown> <value>")
            return
        try:
            value = max(0, int(args[1]))
        except Exception:
            self.send(sender, "&cValue must be a number.")
            return
        key = {"minrange": "random_teleport_min", "maxrange": "random_teleport_max", "cooldown": "rtp_cooldown_seconds"}[args[0].lower()]
        self.config.setdefault("settings", {})[key] = value
        self.save()
        self.send(sender, "&aRTP setting updated.")

    def command_back(self, sender: Any, args: list[str]) -> None:
        player = self.require_player(sender)
        if player is None:
            return
        location = self.player_record(player).get("back")
        if not isinstance(location, dict):
            self.send(player, "&cYou do not have a previous location.")
            return
        current = self.serialize_location(player.location)
        if self.teleport_saved(player, location, "previous location", remember=False):
            self.player_record(player)["back"] = current
            self.save()

    def command_tp(self, sender: Any, args: list[str]) -> None:
        if not args:
            self.send(sender, "&cUsage: /tp <player> [otherplayer]")
            return
        if len(args) == 1:
            source = self.require_player(sender)
            target = self.find_player(args[0])
        else:
            source = self.find_player(args[0])
            target = self.find_player(args[1])
        if source is None or target is None:
            self.send(sender, "&cPlayer not found.")
            return
        self.remember_back(source)
        source.teleport(target)
        self.send(sender, "&aTeleported &f{source}&a to &f{target}&a.", source=source.name, target=target.name)

    def command_tphere(self, sender: Any, args: list[str]) -> None:
        destination = self.require_player(sender)
        target = self.find_player(args[0]) if args else None
        if destination is None or target is None:
            self.send(sender, "&cUsage: /tphere <player>")
            return
        self.remember_back(target)
        target.teleport(destination)
        self.send(sender, "&aTeleported &f{name}&a to you.", name=target.name)

    def command_tppos(self, sender: Any, args: list[str]) -> None:
        player = self.require_player(sender)
        if player is None or len(args) < 3:
            self.send(sender, "&cUsage: /tppos <x> <y> <z>")
            return
        try:
            location = Location(player.dimension, float(args[0]), float(args[1]), float(args[2]), player.location.pitch, player.location.yaw)
        except Exception:
            self.send(sender, "&cCoordinates must be numbers.")
            return
        self.remember_back(player)
        player.teleport(location)
        self.send(player, "&aTeleported.")

    def command_tpall(self, sender: Any, args: list[str]) -> None:
        target = self.find_player(args[0]) if args else self.require_player(sender)
        if target is None:
            self.send(sender, "&cTarget not found.")
            return
        for player in self.online_players():
            if player is not target:
                self.remember_back(player)
                player.teleport(target)
        self.send(sender, "&aTeleported all players to &f{name}&a.", name=target.name)

    def command_tpa(self, sender: Any, args: list[str]) -> None:
        self.create_tp_request(sender, args, "to")

    def command_tpahere(self, sender: Any, args: list[str]) -> None:
        self.create_tp_request(sender, args, "here")

    def create_tp_request(self, sender: Any, args: list[str], mode: str) -> None:
        player = self.require_player(sender)
        target = self.find_player(args[0]) if args else None
        if player is None or target is None or target is player:
            self.send(sender, "&cUsage: /tpa <player> or /tpahere <player>")
            return
        target_record = self.player_record(target)
        if not bool(target_record.get("tp_enabled", True)):
            self.send(player, "&cThat player has teleport requests disabled.")
            return
        if bool(target_record.get("tp_auto", False)):
            self.complete_tp_request(player, target, mode)
            return
        self.requests[self.player_key(target)] = {"requester": self.player_key(player), "mode": mode, "expires": time.time() + int(self.setting("teleport_request_seconds", 60))}
        self.send(player, "&aTeleport request sent to &f{name}&a.", name=target.name)
        self.send(target, "&f{name} &ehas sent a teleport request. Use &f/tpaccept &eor &f/tpdeny&e.", name=player.name)

    def command_tpaccept(self, sender: Any, args: list[str]) -> None:
        target = self.require_player(sender)
        if target is None:
            return
        request = self.requests.pop(self.player_key(target), None)
        if request is None or float(request.get("expires", 0)) < time.time():
            self.send(target, "&cYou have no active teleport request.")
            return
        requester = self.find_player_by_key(str(request.get("requester", "")))
        if requester is None:
            self.send(target, "&cThe requester is no longer online.")
            return
        self.complete_tp_request(requester, target, str(request.get("mode", "to")))

    def complete_tp_request(self, requester: Any, target: Any, mode: str) -> None:
        moving = target if mode == "here" else requester
        destination = requester if mode == "here" else target
        self.remember_back(moving)
        moving.teleport(destination)
        self.send(requester, "&aTeleport request accepted.")
        self.send(target, "&aTeleport request accepted.")

    def command_tpdeny(self, sender: Any, args: list[str]) -> None:
        player = self.require_player(sender)
        if player is not None:
            self.requests.pop(self.player_key(player), None)
            self.send(player, "&eTeleport request denied.")

    def command_tpacancel(self, sender: Any, args: list[str]) -> None:
        player = self.require_player(sender)
        if player is None:
            return
        key = self.player_key(player)
        self.requests = {target: request for target, request in self.requests.items() if request.get("requester") != key}
        self.send(player, "&eOutgoing teleport requests cancelled.")

    def command_tptoggle(self, sender: Any, args: list[str]) -> None:
        self.toggle_record_state(sender, "tp_enabled", "teleport requests", invert=True)

    def command_tpauto(self, sender: Any, args: list[str]) -> None:
        self.toggle_record_state(sender, "tp_auto", "automatic teleport acceptance")

    def command_tpaall(self, sender: Any, args: list[str]) -> None:
        player = self.require_player(sender)
        if player is None:
            return
        for target in self.online_players():
            if target is not player:
                self.requests[self.player_key(target)] = {"requester": self.player_key(player), "mode": "here", "expires": time.time() + int(self.setting("teleport_request_seconds", 60))}
                self.send(target, "&f{name} &ehas requested that you teleport to them.", name=player.name)
        self.send(player, "&aRequests sent to all online players.")

    def command_msg(self, sender: Any, args: list[str]) -> None:
        if len(args) < 2:
            self.send(sender, "&cUsage: /msg <player> <message>")
            return
        target = self.find_player(args[0])
        if target is None:
            self.send(sender, "&cThat player is not online.")
            return
        target_record = self.player_record(target)
        sender_key = self.player_key(sender)
        if not bool(target_record.get("msg_enabled", True)) or sender_key in target_record.get("ignored", []):
            self.send(sender, "&cThat player is not accepting messages from you.")
            return
        message = " ".join(args[1:])
        self.send_raw(sender, self.color("&7[&fYou &7-> &f{target}&7] &r{message}", target=target.name, message=message))
        self.send_raw(target, self.color("&7[&f{sender} &7-> &fYou&7] &r{message}", sender=self.sender_name(sender), message=message))
        target_key = self.player_key(target)
        self.replies[sender_key] = target_key
        self.replies[target_key] = sender_key
        for spy in self.online_players():
            if spy not in {sender, target} and self.has_state(spy, "socialspy"):
                self.send_raw(spy, self.color("&8[Spy] {sender} -> {target}: {message}", sender=self.sender_name(sender), target=target.name, message=message))

    def command_reply(self, sender: Any, args: list[str]) -> None:
        if not args:
            self.send(sender, "&cUsage: /r <message>")
            return
        target = self.find_player_by_key(self.replies.get(self.player_key(sender), ""))
        if target is None:
            self.send(sender, "&cThere is nobody to reply to.")
            return
        self.command_msg(sender, [target.name, *args])

    def command_msgtoggle(self, sender: Any, args: list[str]) -> None:
        self.toggle_record_state(sender, "msg_enabled", "private messages", invert=True)

    def command_ignore(self, sender: Any, args: list[str]) -> None:
        player = self.require_player(sender)
        target = self.find_player(args[0]) if args else None
        if player is None or target is None:
            self.send(sender, "&cUsage: /ignore <player>")
            return
        ignored = self.player_record(player).setdefault("ignored", [])
        key = self.player_key(target)
        if key in ignored:
            ignored.remove(key)
            state = "no longer ignored"
        else:
            ignored.append(key)
            state = "ignored"
        self.save()
        self.send(player, "&f{name} &ais now {state}.", name=target.name, state=state)

    def command_mail(self, sender: Any, args: list[str]) -> None:
        player = self.require_player(sender)
        if player is None:
            return
        record = self.player_record(player)
        if not args or args[0].lower() == "read":
            mail = record.setdefault("mail", [])
            if not mail:
                self.send(player, "&7You have no mail.")
                return
            self.send(player, "&6&lMail")
            for index, entry in enumerate(mail, 1):
                self.send_raw(player, self.color("&7{index}. &f{sender}&8: &7{message}", index=index, sender=entry.get("sender", "Unknown"), message=entry.get("message", "")))
            return
        action = args[0].lower()
        if action == "clear":
            record["mail"] = []
            self.save()
            self.send(player, "&aMail cleared.")
            return
        if action == "send" and len(args) >= 3:
            target = self.find_record(args[1])
            if target is None:
                self.send(player, "&cThat player is unknown.")
                return
            target.setdefault("mail", []).append({"sender": player.name, "message": " ".join(args[2:]), "time": int(time.time())})
            self.save()
            self.send(player, "&aMail sent.")
            online = self.find_player(str(target.get("name", "")))
            if online is not None:
                self.send(online, "&eYou have new mail from &f{name}&e.", name=player.name)
            return
        self.send(player, "&cUsage: /mail [read|clear|send <player> <message>]")

    def command_mute(self, sender: Any, args: list[str]) -> None:
        if not args:
            self.send(sender, "&cUsage: /mute <player>")
            return
        target = self.find_record(args[0])
        if target is None:
            self.send(sender, "&cPlayer not found.")
            return
        target["muted"] = not bool(target.get("muted", False))
        self.save()
        self.send(sender, "&a{name} mute: &f{state}&a.", name=target.get("name", args[0]), state="on" if target["muted"] else "off")

    def command_socialspy(self, sender: Any, args: list[str]) -> None:
        self.toggle_record_state(sender, "socialspy", "social spy")

    def command_helpop(self, sender: Any, args: list[str]) -> None:
        if not args:
            self.send(sender, "&cUsage: /helpop <message>")
            return
        message = " ".join(args)
        sent = 0
        for player in self.online_players():
            if self.is_op(player):
                self.send_raw(player, self.color("&c[HelpOp] &f{name}&7: {message}", name=self.sender_name(sender), message=message))
                sent += 1
        self.send(sender, "&aMessage sent to &f{count}&a staff members.", count=sent)

    def command_afk(self, sender: Any, args: list[str]) -> None:
        self.toggle_record_state(sender, "afk", "AFK")

    def clear_afk(self, player: Any) -> None:
        record = self.player_record(player)
        if bool(record.get("afk", False)):
            record["afk"] = False
            self.save()
            self.server.broadcast_message(self.color("&e{name} is no longer AFK.", name=player.name))

    def command_god(self, sender: Any, args: list[str]) -> None:
        target = self.find_player(args[0]) if args and self.is_op(sender) else self.require_player(sender)
        if target is None:
            return
        self.toggle_target_state(sender, target, "god", "god mode")

    def command_fly(self, sender: Any, args: list[str]) -> None:
        target = self.find_player(args[0]) if args and self.is_op(sender) else self.require_player(sender)
        if target is None:
            return
        enabled = not bool(target.allow_flight)
        target.allow_flight = enabled
        if not enabled:
            target.is_flying = False
        self.send(sender, "&aFlight for &f{name}&a: &f{state}&a.", name=target.name, state="on" if enabled else "off")

    def command_vanish(self, sender: Any, args: list[str]) -> None:
        target = self.find_player(args[0]) if args and self.is_op(sender) else self.require_player(sender)
        if target is None:
            return
        record = self.player_record(target)
        enabled = not bool(record.get("vanish", False))
        record["vanish"] = enabled
        target.is_name_tag_visible = not enabled
        self.dispatch(f'effect {self.quote(target.name)} invisibility {1000000 if enabled else 0} 1 true' if enabled else f'effect {self.quote(target.name)} clear invisibility')
        self.save()
        self.send(sender, "&aVanish for &f{name}&a: &f{state}&a.", name=target.name, state="on" if enabled else "off")

    def command_nick(self, sender: Any, args: list[str]) -> None:
        target = self.require_player(sender)
        if target is None:
            return
        nickname_args = args
        if len(args) >= 2 and self.is_op(sender):
            selected = self.find_player(args[0])
            if selected is not None:
                target = selected
                nickname_args = args[1:]
        nickname = " ".join(nickname_args).strip()
        if nickname.lower() in {"off", "reset", "clear"}:
            nickname = ""
        self.player_record(target)["nickname"] = nickname
        target.name_tag = self.color(nickname) if nickname else target.name
        self.save()
        self.send(sender, "&aNickname for &f{name}&a updated to &r{nickname}&a.", name=target.name, nickname=self.color(nickname) if nickname else target.name)

    def format_chat_event(self, event: Any) -> None:
        chat = self.config.get("chat", {})
        if not isinstance(chat, dict) or not bool(chat.get("enabled", True)):
            return
        player = event.player
        record = self.player_record(player)
        nickname = str(record.get("nickname", "")).strip()
        use_nicknames = bool(chat.get("use_nicknames", True))
        display_name = f'{chat.get("nickname_prefix", "")}{nickname}' if use_nicknames and nickname else player.name
        selected_format = str(chat.get("format", "&7{DISPLAYNAME} &8» &f{MESSAGE}"))
        formats = chat.get("permission_formats", [])
        formats = formats.values() if isinstance(formats, dict) else formats
        for entry in formats:
            if not isinstance(entry, dict):
                continue
            permission = str(entry.get("permission", "")).strip()
            if permission and self.has_permission(player, permission):
                selected_format = str(entry.get("format", selected_format))
                break
        replacements = {
            "{DISPLAYNAME}": self.escape_chat_value(self.color(display_name)),
            "{NICKNAME}": self.escape_chat_value(self.color(nickname) if nickname else player.name),
            "{USERNAME}": self.escape_chat_value(player.name),
            "{PREFIX}": self.escape_chat_value(self.color(str(record.get("prefix", "")))),
            "{SUFFIX}": self.escape_chat_value(self.color(str(record.get("suffix", "")))),
            "%displayname%": self.escape_chat_value(self.color(display_name)),
            "%nickname%": self.escape_chat_value(self.color(nickname) if nickname else player.name),
            "%username%": self.escape_chat_value(player.name),
            "%prefix%": self.escape_chat_value(self.color(str(record.get("prefix", "")))),
            "%suffix%": self.escape_chat_value(self.color(str(record.get("suffix", "")))),
            "{MESSAGE}": "{1}",
            "%message%": "{1}",
        }
        for key, value in replacements.items():
            selected_format = selected_format.replace(key, value)
        event.format = self.color(selected_format)
        color_permission = str(chat.get("color_permission", "endstonecore.chat.color")).strip()
        if bool(chat.get("allow_color_codes", False)) or (color_permission and self.has_permission(player, color_permission)):
            event.message = self.color(event.message)

    @staticmethod
    def escape_chat_value(value: str) -> str:
        return str(value).replace("{", "{{").replace("}", "}}")

    def command_realname(self, sender: Any, args: list[str]) -> None:
        if not args:
            self.send(sender, "&cUsage: /realname <nickname>")
            return
        query = self.color(" ".join(args)).casefold()
        for record in self.data.get("players", {}).values():
            if self.color(str(record.get("nickname", ""))).casefold() == query:
                self.send(sender, "&f{nick} &7is &f{name}&7.", nick=" ".join(args), name=record.get("name", "Unknown"))
                return
        self.send(sender, "&cNickname not found.")

    def command_heal(self, sender: Any, args: list[str]) -> None:
        target = self.find_player(args[0]) if args else self.require_player(sender)
        if target is None:
            self.send(sender, "&cPlayer not found.")
            return
        target.health = target.max_health
        self.dispatch(f'effect {self.quote(target.name)} clear')
        self.send(sender, "&aHealed &f{name}&a.", name=target.name)

    def command_feed(self, sender: Any, args: list[str]) -> None:
        target = self.find_player(args[0]) if args else self.require_player(sender)
        if target is None:
            self.send(sender, "&cPlayer not found.")
            return
        self.dispatch(f'effect {self.quote(target.name)} saturation 1 255 true')
        self.send(sender, "&aFed &f{name}&a.", name=target.name)

    def command_rest(self, sender: Any, args: list[str]) -> None:
        self.command_heal(sender, args)
        self.command_feed(sender, args)

    def command_speed(self, sender: Any, args: list[str]) -> None:
        player = self.require_player(sender)
        if player is None or not args:
            self.send(sender, "&cUsage: /speed [walk|fly] <1-10> [player]")
            return
        mode = "fly" if args[0].lower() in {"fly", "f"} else "walk"
        value_index = 1 if args[0].lower() in {"fly", "f", "walk", "w"} else 0
        try:
            value = min(10.0, max(0.0, float(args[value_index]))) / 10.0
        except Exception:
            self.send(sender, "&cSpeed must be between 0 and 10.")
            return
        target = self.find_player(args[value_index + 1]) if len(args) > value_index + 1 else player
        if target is None:
            self.send(sender, "&cPlayer not found.")
            return
        if mode == "fly":
            target.fly_speed = value
        else:
            target.walk_speed = value
        self.send(sender, "&aUpdated &f{name}&a's {mode} speed.", name=target.name, mode=mode)

    def command_clearinventory(self, sender: Any, args: list[str]) -> None:
        target = self.find_player(args[0]) if args else self.require_player(sender)
        if target is None:
            self.send(sender, "&cPlayer not found.")
            return
        target.inventory.clear()
        self.send(sender, "&aCleared &f{name}&a's inventory.", name=target.name)

    def command_disposal(self, sender: Any, args: list[str]) -> None:
        player = self.require_player(sender)
        if player is None:
            return
        form = ActionForm(title=self.color("&c&lDisposal"), content=self.color("&cThis clears your entire inventory permanently."))
        form.add_button(self.color("&cClear Inventory"), on_click=lambda clicked: self.clear_from_disposal(clicked))
        form.add_button(self.color("&8Cancel"))
        player.send_form(form)

    def clear_from_disposal(self, player: Any) -> None:
        player.inventory.clear()
        self.send(player, "&aInventory cleared.")

    def command_invsee(self, sender: Any, args: list[str]) -> None:
        if not args:
            self.send(sender, "&cUsage: /invsee <player>")
            return
        target = self.find_player(args[0])
        if target is None:
            self.send(sender, "&cPlayer not found.")
            return
        self.send(sender, "&6Inventory of &f{name}", name=target.name)
        for slot, item in enumerate(target.inventory.contents, 1):
            if self.item_id(item):
                self.send_raw(sender, self.color("&7{slot}. &f{item} &7x{amount}", slot=slot, item=self.item_id(item), amount=getattr(item, "amount", 0)))

    def command_enderchest(self, sender: Any, args: list[str]) -> None:
        target = self.find_player(args[0]) if args else self.require_player(sender)
        if target is None:
            self.send(sender, "&cPlayer not found.")
            return
        self.send(sender, "&5Ender Chest of &f{name}", name=target.name)
        for slot, item in enumerate(target.ender_chest.contents, 1):
            if self.item_id(item):
                self.send_raw(sender, self.color("&7{slot}. &f{item} &7x{amount}", slot=slot, item=self.item_id(item), amount=getattr(item, "amount", 0)))

    def command_hat(self, sender: Any, args: list[str]) -> None:
        player = self.require_player(sender)
        if player is None:
            return
        held = player.inventory.item_in_main_hand
        if not self.item_id(held):
            self.send(player, "&cHold an item first.")
            return
        previous = player.inventory.helmet
        player.inventory.helmet = held
        player.inventory.item_in_main_hand = previous
        self.send(player, "&aEnjoy your new hat.")

    def command_more(self, sender: Any, args: list[str]) -> None:
        player = self.require_player(sender)
        if player is None:
            return
        item = player.inventory.item_in_main_hand
        if not self.item_id(item):
            self.send(player, "&cHold an item first.")
            return
        item.amount = self.parse_positive_int(args[0], int(item.max_stack_size)) if args else int(item.max_stack_size)
        player.inventory.item_in_main_hand = item
        self.send(player, "&aStack updated.")

    def command_repair(self, sender: Any, args: list[str]) -> None:
        player = self.require_player(sender)
        if player is None:
            return
        item = player.inventory.item_in_main_hand
        if not self.item_id(item):
            self.send(player, "&cHold an item first.")
            return
        meta = item.item_meta
        if getattr(meta, "has_damage", False):
            meta.damage = 0
            item.set_item_meta(meta)
            player.inventory.item_in_main_hand = item
        self.send(player, "&aItem repaired.")

    def command_itemname(self, sender: Any, args: list[str]) -> None:
        player = self.require_player(sender)
        if player is None:
            return
        item = player.inventory.item_in_main_hand
        if not self.item_id(item):
            self.send(player, "&cHold an item first.")
            return
        meta = item.item_meta
        meta.display_name = self.color(" ".join(args)) if args else None
        item.set_item_meta(meta)
        player.inventory.item_in_main_hand = item
        self.send(player, "&aItem name updated.")

    def command_itemlore(self, sender: Any, args: list[str]) -> None:
        player = self.require_player(sender)
        if player is None:
            return
        item = player.inventory.item_in_main_hand
        if not self.item_id(item):
            self.send(player, "&cHold an item first.")
            return
        meta = item.item_meta
        action = args[0].lower() if args else "clear"
        text = self.color(" ".join(args[1:]))
        if action == "add":
            meta.lore = list(meta.lore if meta.has_lore else []) + [text]
        elif action == "set":
            meta.lore = [text]
        else:
            meta.lore = None
        item.set_item_meta(meta)
        player.inventory.item_in_main_hand = item
        self.send(player, "&aItem lore updated.")

    def command_itemdb(self, sender: Any, args: list[str]) -> None:
        player = self.require_player(sender)
        if player is None:
            return
        item = player.inventory.item_in_main_hand
        self.send(player, "&7Item: &f{id}\n&7Amount: &f{amount}\n&7Max stack: &f{maximum}", id=self.item_id(item) or "air", amount=getattr(item, "amount", 0), maximum=getattr(item, "max_stack_size", 0))

    def command_getpos(self, sender: Any, args: list[str]) -> None:
        target = self.find_player(args[0]) if args else self.require_player(sender)
        if target is None:
            self.send(sender, "&cPlayer not found.")
            return
        location = target.location
        self.send(sender, "&7{name}: &f{dimension} {x:.1f}, {y:.1f}, {z:.1f} &7yaw {yaw:.1f} pitch {pitch:.1f}", name=target.name, dimension=location.dimension.name, x=location.x, y=location.y, z=location.z, yaw=location.yaw, pitch=location.pitch)

    def command_depth(self, sender: Any, args: list[str]) -> None:
        player = self.require_player(sender)
        if player is not None:
            self.send(player, "&7You are &f{blocks}&7 blocks above the minimum build height.", blocks=int(player.location.y) + 64)

    def command_near(self, sender: Any, args: list[str]) -> None:
        player = self.require_player(sender)
        if player is None:
            return
        radius = float(args[0]) if args and self.is_number(args[0]) else 200.0
        nearby = []
        for target in self.online_players():
            if target is player or target.dimension != player.dimension or self.has_state(target, "vanish"):
                continue
            try:
                distance = player.location.distance(target.location)
            except Exception:
                continue
            if distance <= radius:
                nearby.append((distance, target.name))
        nearby.sort()
        self.send(player, "&7Nearby: &f{players}", players=", ".join(f"{name} ({distance:.0f}m)" for distance, name in nearby) or "none")

    def command_top(self, sender: Any, args: list[str]) -> None:
        player = self.require_player(sender)
        if player is None:
            return
        location = player.location
        y = player.dimension.get_highest_block_y_at(location.block_x, location.block_z) + 1
        self.remember_back(player)
        player.teleport(Location(player.dimension, location.x, y, location.z, location.pitch, location.yaw))
        self.send(player, "&aTeleported to the highest block.")

    def command_bottom(self, sender: Any, args: list[str]) -> None:
        player = self.require_player(sender)
        if player is None:
            return
        location = player.location
        found = None
        for y in range(location.block_y - 2, -64, -1):
            block = player.dimension.get_block_at(location.block_x, y, location.block_z)
            block_type = str(getattr(getattr(block, "type", None), "id", getattr(block, "type", ""))).lower()
            if block_type not in {"minecraft:air", "air", "minecraft:cave_air"}:
                found = y + 1
                break
        if found is None:
            self.send(player, "&cNo safe block found below you.")
            return
        self.remember_back(player)
        player.teleport(Location(player.dimension, location.x, found, location.z, location.pitch, location.yaw))

    def command_list(self, sender: Any, args: list[str]) -> None:
        names = [player.name for player in self.online_players() if not self.has_state(player, "vanish") or self.is_op(sender)]
        self.send(sender, "&7Online &f{count}&8/&f{maximum}&7: &f{players}", count=len(names), maximum=self.server.max_players, players=", ".join(names) or "none")

    def command_whois(self, sender: Any, args: list[str]) -> None:
        if not args:
            self.send(sender, "&cUsage: /whois <player>")
            return
        record = self.find_record(args[0])
        player = self.find_player(args[0])
        if record is None:
            self.send(sender, "&cPlayer not found.")
            return
        self.send(sender, "&6{name}\n&7UUID: &f{uuid}\n&7Nickname: &f{nick}\n&7Balance: &f{balance}\n&7Online: &f{online}\n&7Muted: &f{muted}\n&7AFK: &f{afk}", name=record.get("name", args[0]), uuid=record.get("uuid", "unknown"), nick=record.get("nickname", "none") or "none", balance=self.money(record.get("balance", 0)), online="yes" if player else "no", muted=record.get("muted", False), afk=record.get("afk", False))

    def command_seen(self, sender: Any, args: list[str]) -> None:
        if not args:
            self.send(sender, "&cUsage: /seen <player>")
            return
        record = self.find_record(args[0])
        if record is None:
            self.send(sender, "&cPlayer not found.")
            return
        online = self.find_player(str(record.get("name", "")))
        if online is not None:
            self.send(sender, "&f{name} &ais online.", name=online.name)
        else:
            self.send(sender, "&f{name} &7was last seen &f{time}&7.", name=record.get("name", args[0]), time=self.timestamp_text(record.get("last_seen", 0)))

    def command_playtime(self, sender: Any, args: list[str]) -> None:
        target = self.resolve_target(sender, args[0] if args else "")
        if target is None:
            return
        record = self.as_record(target)
        seconds = int(record.get("playtime_seconds", 0))
        if self.is_player(target):
            seconds += max(0, int(time.time()) - int(record.get("session_started", int(time.time()))))
        self.send(sender, "&7Playtime of &f{name}&7: &f{time}", name=record.get("name", self.target_name(target)), time=self.duration_text(seconds))

    def command_ping(self, sender: Any, args: list[str]) -> None:
        target = self.find_player(args[0]) if args else self.require_player(sender)
        if target is not None:
            self.send(sender, "&7Ping of &f{name}&7: &f{ping}ms", name=target.name, ping=target.ping)

    def command_gc(self, sender: Any, args: list[str]) -> None:
        import gc
        import platform

        collected = gc.collect()
        self.send(sender, "&7Endstone: &f{version}\n&7Minecraft: &f{minecraft}\n&7Python: &f{python}\n&7Online: &f{online}\n&7Objects collected: &f{collected}", version=self.server.version, minecraft=self.server.minecraft_version, python=platform.python_version(), online=len(self.online_players()), collected=collected)

    def show_text(self, sender: Any, command: str) -> None:
        section = self.config.get("text", {}).get(command, [])
        if isinstance(section, dict):
            if not bool(section.get("enabled", True)):
                return
            lines = section.get("lines", [])
        else:
            lines = section
        for line in lines:
            self.send_raw(sender, self.color(str(line)))

    def command_help(self, sender: Any, args: list[str]) -> None:
        allowed = [name for name in COMMAND_NAMES if self.has_permission(sender, f"endstonecore.command.{name}")]
        page = self.parse_positive_int(args[-1], 1) if args and args[-1].isdigit() else 1
        if args and not args[0].isdigit():
            allowed = [name for name in allowed if args[0].lower() in name]
        pages = max(1, math.ceil(len(allowed) / 15))
        page = min(max(1, page), pages)
        self.send(sender, "&6&lCommands &7({page}/{pages})", page=page, pages=pages)
        self.send_raw(sender, self.color("&f" + ", ".join(f"/{self.command_label(name)}" for name in allowed[(page - 1) * 15 : page * 15])))

    def command_me(self, sender: Any, args: list[str]) -> None:
        if args:
            self.server.broadcast_message(self.color("&5* {name} {action}", name=self.sender_name(sender), action=" ".join(args)))

    def command_broadcast(self, sender: Any, args: list[str]) -> None:
        if args:
            self.server.broadcast_message(self.color("&6[Broadcast] &f{message}", message=" ".join(args)))

    def command_kick(self, sender: Any, args: list[str]) -> None:
        target = self.find_player(args[0]) if args else None
        if target is None:
            self.send(sender, "&cUsage: /kick <player> [reason]")
            return
        reason = " ".join(args[1:]) or "Kicked by staff"
        target.kick(self.color(reason))
        self.send(sender, "&aKicked &f{name}&a.", name=target.name)

    def command_kickall(self, sender: Any, args: list[str]) -> None:
        reason = " ".join(args) or "Server restart"
        for player in self.online_players():
            if player is not sender:
                player.kick(self.color(reason))
        self.send(sender, "&aKicked all other players.")

    def command_kill(self, sender: Any, args: list[str]) -> None:
        target = self.find_player(args[0]) if args else None
        if target is None:
            self.send(sender, "&cUsage: /kill <player>")
            return
        target.health = 0
        self.send(sender, "&aKilled &f{name}&a.", name=target.name)

    def command_suicide(self, sender: Any, args: list[str]) -> None:
        player = self.require_player(sender)
        if player is not None:
            player.health = 0

    def command_ban(self, sender: Any, args: list[str]) -> None:
        if not args:
            self.send(sender, "&cUsage: /ban <player> [reason]")
            return
        target = self.find_player(args[0])
        record = self.find_record(args[0], create=True)
        name = target.name if target is not None else str(record.get("name", args[0]))
        unique_id = getattr(target, "unique_id", None)
        xuid = getattr(target, "xuid", None)
        reason = " ".join(args[1:]) or "Banned by staff"
        self.server.ban_list.add_ban(name, unique_id, xuid, reason, None, self.sender_name(sender))
        if target is not None:
            target.kick(self.color("&cBanned: &f{reason}", reason=reason))
        self.send(sender, "&aBanned &f{name}&a.", name=name)

    def command_banip(self, sender: Any, args: list[str]) -> None:
        if not args:
            self.send(sender, "&cUsage: /banip <address|player> [reason]")
            return
        target = self.find_player(args[0])
        address = str(getattr(getattr(target, "address", None), "hostname", "")) if target is not None else args[0]
        reason = " ".join(args[1:]) or "IP banned by staff"
        self.server.ip_ban_list.add_ban(address, reason, None, self.sender_name(sender))
        if target is not None:
            target.kick(self.color("&cIP banned: &f{reason}", reason=reason))
        self.send(sender, "&aBanned IP &f{address}&a.", address=address)

    def command_tempban(self, sender: Any, args: list[str]) -> None:
        if len(args) < 2:
            self.send(sender, "&cUsage: /tempban <player> <duration> [reason]")
            return
        import datetime

        target = self.find_player(args[0])
        record = self.find_record(args[0], create=True)
        name = target.name if target else str(record.get("name", args[0]))
        expires = datetime.datetime.now(datetime.timezone.utc) + datetime.timedelta(seconds=self.parse_duration(args[1]))
        reason = " ".join(args[2:]) or "Temporarily banned"
        self.server.ban_list.add_ban(name, getattr(target, "unique_id", None), getattr(target, "xuid", None), reason, expires, self.sender_name(sender))
        if target is not None:
            target.kick(self.color("&cTemporarily banned: &f{reason}", reason=reason))
        self.send(sender, "&aTemporarily banned &f{name}&a.", name=name)

    def command_tempbanip(self, sender: Any, args: list[str]) -> None:
        if len(args) < 2:
            self.send(sender, "&cUsage: /tempbanip <address|player> <duration> [reason]")
            return
        import datetime

        target = self.find_player(args[0])
        address = str(getattr(getattr(target, "address", None), "hostname", "")) if target is not None else args[0]
        expires = datetime.datetime.now(datetime.timezone.utc) + datetime.timedelta(seconds=self.parse_duration(args[1]))
        reason = " ".join(args[2:]) or "Temporarily IP banned"
        self.server.ip_ban_list.add_ban(address, reason, expires, self.sender_name(sender))
        if target is not None:
            target.kick(self.color("&cTemporarily IP banned: &f{reason}", reason=reason))
        self.send(sender, "&aTemporarily banned IP &f{address}&a.", address=address)

    def command_unban(self, sender: Any, args: list[str]) -> None:
        if not args:
            self.send(sender, "&cUsage: /unban <player>")
            return
        entry = self.server.ban_list.get_ban_entry(args[0])
        if entry is None:
            self.send(sender, "&cThat player is not banned.")
            return
        self.server.ban_list.remove_ban(entry.name, entry.unique_id, entry.xuid)
        self.send(sender, "&aUnbanned &f{name}&a.", name=entry.name)

    def command_unbanip(self, sender: Any, args: list[str]) -> None:
        if not args:
            self.send(sender, "&cUsage: /unbanip <address>")
            return
        if not self.server.ip_ban_list.is_banned(args[0]):
            self.send(sender, "&cThat address is not banned.")
            return
        self.server.ip_ban_list.remove_ban(args[0])
        self.send(sender, "&aUnbanned IP &f{address}&a.", address=args[0])

    def command_sudo(self, sender: Any, args: list[str]) -> None:
        target = self.find_player(args[0]) if args else None
        if target is None or len(args) < 2:
            self.send(sender, "&cUsage: /sudo <player> <command>")
            return
        target.perform_command(" ".join(args[1:]).lstrip("/"))
        self.send(sender, "&aCommand executed as &f{name}&a.", name=target.name)

    def command_give(self, sender: Any, args: list[str]) -> None:
        if len(args) < 2:
            self.send(sender, "&cUsage: /give <player> <item> [amount]")
            return
        target = self.find_player(args[0])
        if target is None:
            self.send(sender, "&cPlayer not found.")
            return
        item = self.create_item({"type": args[1], "amount": self.parse_positive_int(args[2], 1) if len(args) > 2 else 1})
        target.inventory.add_item(item)
        self.send(sender, "&aGave item to &f{name}&a.", name=target.name)

    def command_item(self, sender: Any, args: list[str]) -> None:
        player = self.require_player(sender)
        if player is None or not args:
            self.send(sender, "&cUsage: /item <item> [amount]")
            return
        player.inventory.add_item(self.create_item({"type": args[0], "amount": self.parse_positive_int(args[1], 1) if len(args) > 1 else 1}))

    def command_gamemode(self, sender: Any, args: list[str]) -> None:
        if not args:
            self.send(sender, "&cUsage: /gamemode <mode> [player]")
            return
        target = self.find_player(args[1]) if len(args) > 1 else self.require_player(sender)
        if target is not None:
            self.dispatch(f'gamemode {args[0]} {self.quote(target.name)}')

    def command_exp(self, sender: Any, args: list[str]) -> None:
        player = self.require_player(sender)
        if player is None or not args:
            self.send(sender, "&cUsage: /exp <give|set> <amount> [player]")
            return
        action = args[0].lower()
        amount_index = 1 if action in {"give", "set"} else 0
        if len(args) <= amount_index:
            self.send(sender, "&cInvalid amount.")
            return
        target = self.find_player(args[amount_index + 1]) if len(args) > amount_index + 1 else player
        try:
            amount = int(args[amount_index])
        except Exception:
            self.send(sender, "&cInvalid amount.")
            return
        if action == "set":
            target.exp_level = max(0, amount)
        else:
            target.give_exp_levels(amount)
        self.send(sender, "&aExperience updated.")

    def command_enchant(self, sender: Any, args: list[str]) -> None:
        player = self.require_player(sender)
        if player is None or not args:
            self.send(sender, "&cUsage: /enchant <enchantment> [level]")
            return
        self.dispatch(f'enchant {self.quote(player.name)} {args[0]} {self.parse_positive_int(args[1], 1) if len(args) > 1 else 1}')

    def command_potion(self, sender: Any, args: list[str]) -> None:
        player = self.require_player(sender)
        if player is None or not args:
            self.send(sender, "&cUsage: /potion <effect|clear> [duration] [level]")
            return
        if args[0].lower() == "clear":
            self.dispatch(f'effect {self.quote(player.name)} clear')
        else:
            duration = self.parse_positive_int(args[1], 60) if len(args) > 1 else 60
            level = self.parse_positive_int(args[2], 1) - 1 if len(args) > 2 else 0
            self.dispatch(f'effect {self.quote(player.name)} {args[0]} {duration} {level} true')

    def command_spawnmob(self, sender: Any, args: list[str]) -> None:
        player = self.require_player(sender)
        if player is None or not args:
            self.send(sender, "&cUsage: /spawnmob <entity> [amount]")
            return
        amount = min(50, self.parse_positive_int(args[1], 1) if len(args) > 1 else 1)
        for _ in range(amount):
            try:
                player.dimension.spawn_actor(player.location, self.normalize_item_id(args[0]))
            except Exception:
                self.dispatch(f'summon {args[0]} {player.location.x} {player.location.y} {player.location.z}')

    def command_time(self, sender: Any, args: list[str]) -> None:
        if not args:
            self.send(sender, "&7World time: &f{time}", time=self.server.level.time)
            return
        value = args[1] if args[0].lower() in {"set", "add"} and len(args) > 1 else args[0]
        action = args[0].lower() if args[0].lower() in {"set", "add"} else "set"
        self.dispatch(f'time {action} {value}')

    def command_weather(self, sender: Any, args: list[str]) -> None:
        value = args[0].lower() if args else "clear"
        if value in {"true", "on"}:
            value = "thunder"
        if value in {"false", "off", "sun"}:
            value = "clear"
        self.dispatch(f'weather {value}')

    def command_setjail(self, sender: Any, args: list[str]) -> None:
        player = self.require_player(sender)
        if player is None or not args:
            self.send(sender, "&cUsage: /setjail <name>")
            return
        self.data.setdefault("jails", {})[self.normalize_key(args[0])] = self.serialize_location(player.location)
        self.save()
        self.send(player, "&aJail set.")

    def command_deljail(self, sender: Any, args: list[str]) -> None:
        if args:
            self.data.get("jails", {}).pop(args[0].lower(), None)
            self.save()
            self.send(sender, "&aJail deleted.")

    def command_jails(self, sender: Any, args: list[str]) -> None:
        self.send(sender, "&7Jails: &f{jails}", jails=", ".join(sorted(self.data.get("jails", {}))) or "none")

    def command_jailedplayers(self, sender: Any, args: list[str]) -> None:
        names = [record.get("name", "Unknown") for record in self.data.get("players", {}).values() if record.get("jail")]
        self.send(sender, "&7Jailed players: &f{players}", players=", ".join(names) or "none")

    def command_togglejail(self, sender: Any, args: list[str]) -> None:
        if not args:
            self.send(sender, "&cUsage: /togglejail <player> [jail]")
            return
        target = self.find_player(args[0])
        record = self.find_record(args[0])
        if target is None or record is None:
            self.send(sender, "&cPlayer must be online.")
            return
        if record.get("jail"):
            record["jail"] = ""
            if isinstance(record.get("pre_jail"), dict):
                self.teleport_saved(target, record["pre_jail"], "pre-jail location")
            self.send(sender, "&aPlayer released.")
        else:
            jail = args[1].lower() if len(args) > 1 else next(iter(self.data.get("jails", {})), "")
            if jail not in self.data.get("jails", {}):
                self.send(sender, "&cJail not found.")
                return
            record["pre_jail"] = self.serialize_location(target.location)
            record["jail"] = jail
            self.teleport_saved(target, self.data["jails"][jail], f"jail {jail}")
            self.send(sender, "&aPlayer jailed.")
        self.save()

    def command_adapted(self, sender: Any, command: str, args: list[str]) -> None:
        workstation = {"anvil", "cartographytable", "grindstone", "loom", "smithingtable", "stonecutter", "workbench"}
        if command in workstation:
            self.send(sender, "&eBedrock does not support remote {station} screens. Use a placed block.", station=command)
            return
        forwards = {
            "burn": "damage",
            "ext": "effect",
            "fireball": "summon fireball",
            "firework": "summon fireworks_rocket",
            "ice": "effect",
            "lightning": "summon lightning_bolt",
            "remove": "kill",
            "spawner": "setblock",
            "world": "execute in",
        }
        if command in forwards:
            self.dispatch(f'{forwards[command]} {" ".join(args)}'.strip())
            self.send(sender, "&aCommand sent to Bedrock.")
            return
        self.send(sender, "&e/{command} is registered, but its Java-only behavior has no direct Bedrock equivalent.", command=command)

    def player_join(self, player: Any) -> None:
        record = self.player_record(player)
        record["session_started"] = int(time.time())
        record["last_seen"] = int(time.time())
        nickname = str(record.get("nickname", ""))
        if nickname:
            player.name_tag = self.color(nickname)
        if record.get("jail") in self.data.get("jails", {}):
            self.teleport_saved(player, self.data["jails"][record["jail"]], f"jail {record['jail']}", remember=False)
        self.save()
        motd = self.config.get("text", {}).get("motd", {})
        if isinstance(motd, dict) and bool(motd.get("enabled", True)) and bool(motd.get("show_on_join", True)):
            self.show_text(player, "motd")
        if record.get("mail"):
            self.send(player, "&eYou have &f{count}&e mail message(s).", count=len(record["mail"]))

    def player_quit(self, player: Any) -> None:
        self.cancel_pending_rtp(player)
        record = self.player_record(player)
        now = int(time.time())
        record["playtime_seconds"] = int(record.get("playtime_seconds", 0)) + max(0, now - int(record.get("session_started", now)))
        record["session_started"] = now
        record["last_seen"] = now
        self.save()

    def is_muted(self, player: Any) -> bool:
        return bool(self.player_record(player).get("muted", False))

    def has_state(self, actor: Any, state: str) -> bool:
        if not self.is_player(actor):
            return False
        return bool(self.player_record(actor).get(state, False))

    def remember_back(self, player: Any) -> None:
        if self.is_player(player):
            self.player_record(player)["back"] = self.serialize_location(player.location)
            self.save()

    def teleport_saved(self, player: Any, data: dict[str, Any], label: str, remember: bool = True) -> bool:
        location = self.deserialize_location(data)
        if location is None:
            self.send(player, "&cThe saved location is invalid.")
            return False
        if remember:
            self.remember_back(player)
        result = bool(player.teleport(location))
        self.send(player, "&aTeleported to &f{place}&a." if result else "&cTeleport failed.", place=label)
        return result

    def serialize_location(self, location: Any) -> dict[str, Any]:
        return {"dimension": str(location.dimension.name), "x": float(location.x), "y": float(location.y), "z": float(location.z), "pitch": float(location.pitch), "yaw": float(location.yaw)}

    def deserialize_location(self, data: dict[str, Any]) -> Location | None:
        try:
            dimension = self.server.level.get_dimension(str(data.get("dimension", "overworld")))
            return Location(dimension, float(data["x"]), float(data["y"]), float(data["z"]), float(data.get("pitch", 0)), float(data.get("yaw", 0)))
        except Exception:
            return None

    def player_record(self, player: Any) -> dict[str, Any]:
        key = self.player_key(player)
        records = self.data.setdefault("players", {})
        record = records.setdefault(key, self.new_player_record(self.sender_name(player), key))
        record["name"] = self.sender_name(player)
        record["uuid"] = str(getattr(player, "unique_id", record.get("uuid", "")))
        record["xuid"] = str(getattr(player, "xuid", record.get("xuid", "")))
        return record

    def new_player_record(self, name: str, key: str = "") -> dict[str, Any]:
        return {
            "name": name,
            "uuid": key,
            "xuid": "",
            "balance": float(self.setting("starting_balance", 1000.0)),
            "homes": {},
            "mail": [],
            "ignored": [],
            "muted": False,
            "nickname": "",
            "prefix": "",
            "suffix": "",
            "afk": False,
            "god": False,
            "vanish": False,
            "socialspy": False,
            "pay_enabled": True,
            "msg_enabled": True,
            "tp_enabled": True,
            "tp_auto": False,
            "playtime_seconds": 0,
            "session_started": int(time.time()),
            "last_seen": int(time.time()),
            "jail": "",
        }

    def find_record(self, name: str, create: bool = False) -> dict[str, Any] | None:
        query = name.strip().casefold()
        for record in self.data.get("players", {}).values():
            if str(record.get("name", "")).casefold() == query:
                return record
        online = self.find_player(name)
        if online is not None:
            return self.player_record(online)
        if create and name.strip():
            key = f"name:{query}"
            record = self.new_player_record(name.strip(), key)
            self.data.setdefault("players", {})[key] = record
            self.save()
            return record
        return None

    def find_player(self, name: str) -> Any | None:
        query = name.strip().casefold()
        for player in self.online_players():
            if player.name.casefold() == query:
                return player
        return None

    def find_player_by_key(self, key: str) -> Any | None:
        for player in self.online_players():
            if self.player_key(player) == key:
                return player
        return None

    def resolve_target(self, sender: Any, name: str) -> Any | None:
        if name:
            target = self.find_player(name) or self.find_record(name)
        else:
            target = sender if self.is_player(sender) else None
        if target is None:
            self.send(sender, "&cPlayer not found.")
        return target

    def as_record(self, target: Any) -> dict[str, Any]:
        return self.player_record(target) if self.is_player(target) else target

    def get_balance(self, target: Any) -> float:
        return float(self.as_record(target).get("balance", 0.0))

    def change_balance(self, target: Any, amount: float) -> float:
        record = self.as_record(target)
        record["balance"] = max(0.0, round(float(record.get("balance", 0.0)) + float(amount), 2))
        self.save()
        return float(record["balance"])

    def item_worth(self, item_id: str) -> float:
        if item_id in self.data.get("worth", {}):
            return float(self.data["worth"][item_id])
        for category in self.shops.values():
            for item in category.get("items", []):
                if self.normalize_item_id(str(item.get("type", ""))) == item_id:
                    return float(item.get("sell", 0)) / max(1, int(item.get("amount", 1)))
        return 0.0

    def create_item(self, data: dict[str, Any]) -> ItemStack:
        item = ItemStack(self.normalize_item_id(str(data.get("type", "minecraft:air"))), max(1, int(data.get("amount", 1))), int(data.get("data", 0)))
        try:
            meta = item.item_meta
            if data.get("name"):
                meta.display_name = self.color(str(data["name"]))
            if isinstance(data.get("lore"), list):
                meta.lore = [self.color(str(line)) for line in data["lore"]]
            if data.get("damage") is not None:
                meta.damage = max(0, int(data["damage"]))
            for enchant in data.get("enchants", []):
                meta.add_enchant(str(enchant.get("id", "")), int(enchant.get("level", 1)), True)
            item.set_item_meta(meta)
        except Exception:
            pass
        return item

    def serialize_item(self, item: Any) -> dict[str, Any]:
        data: dict[str, Any] = {"type": self.item_id(item), "amount": int(getattr(item, "amount", 1)), "data": int(getattr(item, "data", 0))}
        try:
            meta = item.item_meta
            if meta.has_display_name:
                data["name"] = str(meta.display_name)
            if meta.has_lore:
                data["lore"] = list(meta.lore)
            if meta.has_damage:
                data["damage"] = int(meta.damage)
            enchants = []
            for enchant, level in meta.enchants.items():
                enchant_id = str(getattr(enchant, "id", enchant))
                enchants.append({"id": enchant_id, "level": int(level)})
            if enchants:
                data["enchants"] = enchants
        except Exception:
            pass
        return data

    def count_item(self, inventory: Any, item_id: str) -> int:
        return sum(int(getattr(item, "amount", 0)) for item in inventory.contents if self.item_id(item) == item_id)

    def remove_item_amount(self, inventory: Any, item_id: str, amount: int) -> int:
        remaining = amount
        for slot, item in enumerate(list(inventory.contents)):
            if self.item_id(item) != item_id or remaining <= 0:
                continue
            stack_amount = int(item.amount)
            if stack_amount <= remaining:
                inventory.clear(slot)
                remaining -= stack_amount
            else:
                item.amount = stack_amount - remaining
                inventory.set_item(slot, item)
                remaining = 0
        return amount - remaining

    def kit_remaining(self, player: Any, kit_id: str) -> int:
        until = int(self.data.get("cooldowns", {}).get(self.cooldown_key(player, kit_id), 0))
        return max(0, until - int(time.time()))

    def cooldown_key(self, player: Any, kit_id: str) -> str:
        return f"kit:{self.player_key(player)}:{kit_id}"

    def toggle_record_state(self, sender: Any, key: str, label: str, invert: bool = False) -> None:
        player = self.require_player(sender)
        if player is None:
            return
        record = self.player_record(player)
        current = bool(record.get(key, True if invert else False))
        record[key] = not current
        self.save()
        self.send(player, "&a{label}: &f{state}&a.", label=label, state="on" if record[key] else "off")
        if key == "afk":
            self.server.broadcast_message(self.color("&e{name} is now {state}.", name=player.name, state="AFK" if record[key] else "active"))

    def toggle_target_state(self, sender: Any, target: Any, key: str, label: str) -> None:
        record = self.player_record(target)
        record[key] = not bool(record.get(key, False))
        self.save()
        self.send(sender, "&a{label} for &f{name}&a: &f{state}&a.", label=label, name=target.name, state="on" if record[key] else "off")

    def open_form(self, player: Any, form: Any) -> None:
        player.send_form(form)

    def send(self, sender: Any, key_or_message: str, **values: Any) -> None:
        prefix = str(self.lang.get("prefix", self.setting("prefix", "&6Core &8> &r")))
        message = str(self.lang.get("messages", {}).get(key_or_message, key_or_message))
        self.send_raw(sender, self.color(prefix + message, **values))

    def send_raw(self, sender: Any, message: str) -> None:
        try:
            sender.send_message(message)
        except Exception:
            pass

    def dispatch(self, command: str) -> bool:
        try:
            return bool(self.server.dispatch_command(self.server.command_sender, command))
        except Exception as error:
            self.logger.error(f"Command dispatch failed for '{command}': {error}")
            return False

    def require_player(self, sender: Any) -> Any | None:
        if self.is_player(sender):
            return sender
        self.send(sender, "error.players_only")
        return None

    def online_players(self) -> list[Any]:
        return list(self.server.online_players)

    def setting(self, key: str, default: Any = None) -> Any:
        return self.config.get("settings", {}).get(key, default)

    def money(self, value: Any) -> str:
        return f"{self.setting('currency_symbol', '$')}{float(value):,.2f}"

    @staticmethod
    def parse_money(value: str) -> float | None:
        try:
            amount = float(value.replace(",", ""))
            return amount if math.isfinite(amount) else None
        except Exception:
            return None

    @staticmethod
    def parse_duration(value: str) -> int:
        text = str(value).strip().lower()
        if not text:
            return 0
        multipliers = {"s": 1, "m": 60, "h": 3600, "d": 86400, "w": 604800}
        if text[-1:] in multipliers:
            try:
                return max(0, int(float(text[:-1]) * multipliers[text[-1]]))
            except Exception:
                return 0
        try:
            return max(0, int(float(text)))
        except Exception:
            return 0

    @staticmethod
    def duration_text(seconds: int) -> str:
        seconds = max(0, int(seconds))
        days, seconds = divmod(seconds, 86400)
        hours, seconds = divmod(seconds, 3600)
        minutes, seconds = divmod(seconds, 60)
        parts = []
        if days:
            parts.append(f"{days}d")
        if hours:
            parts.append(f"{hours}h")
        if minutes:
            parts.append(f"{minutes}m")
        if seconds or not parts:
            parts.append(f"{seconds}s")
        return " ".join(parts[:2])

    @staticmethod
    def timestamp_text(value: Any) -> str:
        try:
            return time.strftime("%Y-%m-%d %H:%M:%S", time.localtime(int(value)))
        except Exception:
            return "unknown"

    @staticmethod
    def parse_positive_int(value: str, default: int) -> int:
        try:
            return max(1, int(value))
        except Exception:
            return default

    @staticmethod
    def normalize_key(value: str) -> str:
        text = value.strip().lower().replace(" ", "_")
        return text if text and all(character.isalnum() or character in "_-" for character in text) else ""

    @staticmethod
    def normalize_item_id(value: str) -> str:
        text = value.strip().lower()
        return text if ":" in text else f"minecraft:{text}"

    @staticmethod
    def item_id(item: Any) -> str:
        if item is None or int(getattr(item, "amount", 0)) <= 0:
            return ""
        try:
            value = str(item.type.id).lower()
        except Exception:
            value = str(getattr(item, "type", "")).lower()
        return "" if value in {"", "air", "minecraft:air"} else value

    def held_item_id(self, player: Any) -> str:
        return self.item_id(player.inventory.item_in_main_hand) if player is not None else ""

    def item_label(self, item: dict[str, Any]) -> str:
        name = str(item.get("name", item.get("type", "unknown"))).replace("minecraft:", "").replace("_", " ").title()
        return f"{name} x{max(1, int(item.get('amount', 1)))}"

    @staticmethod
    def modal_values(response: Any, count: int) -> list[str]:
        if isinstance(response, str):
            try:
                parsed = json.loads(response)
            except Exception:
                parsed = [response]
        else:
            parsed = response
        if isinstance(parsed, dict):
            values = list(parsed.values())
        elif isinstance(parsed, (list, tuple)):
            values = list(parsed)
        else:
            values = [parsed]
        return [str(value or "") for value in (values + [""] * count)[:count]]

    @staticmethod
    def color(text: str, **values: Any) -> str:
        try:
            text = text.format(**values)
        except Exception:
            pass
        return text.replace("&", COLOR)

    @staticmethod
    def is_player(sender: Any) -> bool:
        return callable(getattr(sender, "send_form", None)) and hasattr(sender, "inventory")

    @staticmethod
    def is_op(sender: Any) -> bool:
        return bool(getattr(sender, "is_op", False))

    @staticmethod
    def has_permission(sender: Any, permission: str) -> bool:
        try:
            return bool(sender.has_permission(permission))
        except Exception:
            return bool(getattr(sender, "is_op", False))

    @staticmethod
    def player_key(player: Any) -> str:
        return str(getattr(player, "unique_id", getattr(player, "name", "unknown")))

    @staticmethod
    def sender_name(sender: Any) -> str:
        return str(getattr(sender, "name", "Console"))

    @staticmethod
    def target_name(target: Any) -> str:
        return str(target.get("name", "Unknown")) if isinstance(target, dict) else str(getattr(target, "name", "Unknown"))

    @staticmethod
    def quote(value: str) -> str:
        return json.dumps(str(value))

    @staticmethod
    def command_label(name: str) -> str:
        return f"core{name}" if name in CONFLICTING_COMMANDS else name

    @staticmethod
    def is_number(value: str) -> bool:
        try:
            float(value)
            return True
        except Exception:
            return False
