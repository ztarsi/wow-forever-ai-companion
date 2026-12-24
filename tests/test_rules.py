"""The built-in rules, run outside the game as pure functions over a saved snapshot."""

import itertools
import os
import sys
import unittest

from lupa import lua51

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from harness import ROOT, to_py  # noqa: E402

CLASSES = ["WARRIOR", "PALADIN", "HUNTER", "ROGUE", "PRIEST", "SHAMAN", "MAGE", "WARLOCK", "DRUID"]
LONGEST_NAME = "Abcdefghijkl"   # 12 letters, the longest name the game allows
PROFESSIONS = ["Alchemy", "Blacksmithing", "Enchanting", "Engineering", "Leatherworking", "Tailoring",
               "Cooking", "First Aid", "Fishing"]
WEAPONS = ["Bows", "Crossbows", "Guns", "Daggers", "Fist Weapons", "One-Handed Axes", "Two-Handed Axes",
           "One-Handed Maces", "Two-Handed Maces", "One-Handed Swords", "Two-Handed Swords", "Polearms",
           "Staves", "Wands", "Thrown"]
ARMOR = ["Cloth", "Leather", "Mail", "Plate"]


def rules():
    lua = lua51.LuaRuntime(unpack_returned_tuples=True)
    with open(os.path.join(ROOT, "AddOns/AICompanion/AICompanion_Rules.lua"), encoding="utf-8") as f:
        lua.execute(f.read())
    return lua


def item(name, **kw):
    d = dict(name=name, count=1, quality=1, sellPriceEach=100)
    d.update(kw)
    return d


def sweep_items():
    """Every kind of item the rules handle, with long names and the largest numbers likely."""
    out = [item("Junk Thing", quality=0, type="Miscellaneous", subType="Junk")]
    for q, bound in itertools.product((1, 2, 3), (False, True)):
        tag = "%d%s" % (q, "b" if bound else "")
        for kind in ARMOR:
            out.append(item("%s Helm %s" % (kind, tag), quality=q, bound=bound, type="Armor", subType=kind,
                            equipSlot="INVTYPE_HEAD", itemLevel=60, requiredLevel=60,
                            tooltip=["Head", "%d Armor" % 1234]))
            out.append(item("%s Gloves %s" % (kind, tag), quality=q, bound=bound, type="Armor", subType=kind,
                            equipSlot="INVTYPE_HAND", itemLevel=63, requiredLevel=58,
                            tooltip=["Hands", "321 Armor", "+12 Stamina"]))
        out.append(item("Tower Shield %s" % tag, quality=q, bound=bound, type="Armor", subType="Shields",
                        equipSlot="INVTYPE_SHIELD", tooltip=["2153 Armor"]))
        for w in WEAPONS:
            out.append(item("%s %s" % (w, tag), quality=q, bound=bound, type="Weapon", subType=w,
                            equipSlot="INVTYPE_2HWEAPON", itemLevel=60, requiredLevel=60,
                            tooltip=["(123.45 damage per second)"]))
        for p in PROFESSIONS:
            out.append(item("Recipe %s %s" % (p, tag), quality=q, bound=bound, type="Recipe", subType=p,
                            tooltip=["Requires %s (300)" % p]))
        out.append(item("Mana Drink %s" % tag, quality=q, bound=bound, type="Consumable", subType="Food & Drink",
                        tooltip=["Use: Restores 4410 mana over 30 sec."]))
        out.append(item("Class Scroll %s" % tag, quality=q, bound=bound, type="Consumable", subType="Scrolls",
                        tooltip=["Classes: Warrior, Paladin, Hunter, Rogue"]))
        for sub in ("Leather", "Herb", "Cloth", "Metal & Stone", "Enchanting", "Parts", "Cooking"):
            out.append(item("%s Goods %s" % (sub, tag), quality=q, bound=bound, type="Trade Goods", subType=sub,
                            tooltip=["Crafting Reagent"]))
        out.append(item("Arrows %s" % tag, quality=q, type="Projectile", subType="Arrow"))
        out.append(item("Bullets %s" % tag, quality=q, type="Projectile", subType="Bullet"))
    for stat in ("Attack Power", "Agility", "Strength", "Stamina", "Intellect", "Spirit"):
        out.append(item("Food %s" % stat, count=200, type="Consumable", subType="Food & Drink",
                        tooltip=["Use: Restores 2148 health over 30 sec. If you spend at least 10 seconds eating "
                                 "you will become well fed and gain 25 %s for 15 min." % stat]))
    for kind, word in (("Food", "health"), ("Drink", "mana")):   # issue #70: plain food and drink, weak and strong
        for amount in (72, 99999):
            out.append(item("Abcdefghijklmnopqrstuvwxyz Plain %s %d" % (kind, amount), type="Consumable",
                            subType="Food & Drink", tooltip=["Use: Restores %d %s over 30 sec." % (amount, word)]))
    long = "Abcdefghijklmnopqrstuvwxyz"   # issue #71: potions, bandages, imbues, elixirs, ammo, tools, quest items
    for amount in (88, 99999):
        out.append(item("%s Potion %d" % (long, amount), type="Consumable", subType="Potions", requiredLevel=55,
                        tooltip=["Use: Restores %d to %d health." % (amount, amount)]))
        out.append(item("%s Mana Potion %d" % (long, amount), type="Consumable", subType="Potions",
                        tooltip=["Use: Restores %d to %d mana." % (amount, amount)]))
        out.append(item("%s Bandage %d" % (long, amount), type="Consumable", subType="Bandages",
                        tooltip=["Use: Heals %d damage over 8 sec." % amount, "Requires First Aid (300)"]))
    for weapon in ("dagger", "sword", "mace", "axe", "staff", "polearm"):
        out.append(item("Scroll of Imbue %s %s" % (long, weapon), type="Consumable", subType="Scrolls",
                        tooltip=["Use: Imbues a %s with frost for 30 min." % weapon]))
    for stat in ("Strength", "Agility", "Attack Power", "Intellect", "Spirit", "Stamina", "Armor"):
        out.append(item("Elixir of %s %s" % (long, stat), type="Consumable", subType="Elixirs", itemLevel=55,
                        tooltip=["Use: Increases your %s by 25 for 1 hour." % stat]))
    for kind, dps in (("Arrow", 2), ("Arrow", 20.5), ("Bullet", 2), ("Bullet", 20.5)):
        out.append(item("%s %s %s" % (long, kind, dps), count=1000, type="Projectile", subType=kind,
                        requiredLevel=55, tooltip=["Adds %s damage per second" % dps]))
    for tool in ("Mining Pick", "Skinning Knife", "Blacksmith Hammer", "Arclight Spanner", "Gyromatic Micro-Adjustor"):
        out.append(item(tool, type="Weapon", subType="Miscellaneous", equipSlot="INVTYPE_WEAPONMAINHAND"))
    out.append(item("%s Quest Thing" % long, type="Quest", tooltip=["Quest Item"]))
    out.append(item("%s Quiver" % long, type="Quiver", subType="Quiver", equipSlot="INVTYPE_BAG", tooltip=["18 Slot Quiver"]))
    out.append(item("%s Vest" % long, quality=2, type="Armor", subType="Cloth", equipSlot="INVTYPE_CHEST", itemLevel=60,
                    tooltip=["99 Armor", "Equip: Increases damage done by Holy spells and effects by up to 70."]))
    out.append(item("Big Bag", type="Container", subType="Bag", equipSlot="INVTYPE_BAG", tooltip=["18 Slot Bag"]))
    out.append(item("Small Bag", type="Container", subType="Bag", equipSlot="INVTYPE_BAG", tooltip=["4 Slot Bag"]))
    out.append(item("Fishing Pole", type="Weapon", subType="Fishing Pole", equipSlot="INVTYPE_2HWEAPON"))
    return out


def db_for(cls, profs, level, worn=True):
    skills = [{"name": a, "skillLineCategoryID": 8} for a in ("Cloth", "Leather")]
    skills += [{"name": "Staves", "skillLineCategoryID": 6}, {"name": "Bows", "skillLineCategoryID": 6}]
    equipment = []
    if worn:
        equipment = [
            {"equipSlot": "INVTYPE_HEAD", "itemLevel": 5, "quality": 1, "tooltip": ["1 Armor"]},
            {"equipSlot": "INVTYPE_HAND", "itemLevel": 5, "quality": 1, "tooltip": ["1 Armor", "+1 Stamina"]},
            {"equipSlot": "INVTYPE_WEAPON", "type": "Weapon", "subType": "Staves", "tooltip": ["(1.5 damage per second)"]},
            {"equipSlot": "INVTYPE_RANGED", "type": "Weapon", "subType": "Bows", "tooltip": ["(1.5 damage per second)"]},
        ]
    bags = [{"bag": 0, "slots": 16, "free": 2, "items": sweep_items()},
            {"bag": 1, "slots": 6, "free": 0, "items": []}]
    me = LONGEST_NAME + "@Realm"
    alt = "Bcdefghijklm@Realm"
    return {"characters": {
        me: {"snapshot": {"takenAt": 1, "character": {"name": LONGEST_NAME, "classFile": cls, "level": level,
                                                         "healthMax": 99999, "powerMax": 99999,
                                                         "powerType": [0, "MANA"]},
                          "skills": {"professions": [{"name": p, "rank": 1, "max": 75} for p in profs]},
                          "skillsModern": {"allSkills": skills}, "equipment": equipment, "bags": bags,
                          "quests": [{"title": "Abcdefghijklmnopqrstuvwxyz Abcdefghijklmnopqrstuvwxyz",
                                      "objectives": [{"text": "Abcdefghijklmnopqrstuvwxyz Quest Thing: 1/8"}]},
                                     {"title": "Short", "objectiveText": "Bring the Quest Thing."}]}},
        alt: {"snapshot": {"character": {"name": "Bcdefghijklm"},
                           "skills": {"professions": [{"name": "Leatherworking"}, {"name": "Blacksmithing"}]}}},
    }}, me


class RuleText(unittest.TestCase):
    def test_every_note_fits_the_tooltip(self):
        """Advice text is at most 48 characters, for every class, profession set and item kind."""
        lua = rules()
        lua.globals().DATA = None
        too_long, seen = {}, 0
        for cls in CLASSES:
            for profs in ([], ["Leatherworking", "Skinning"], ["Tailoring", "Enchanting", "First Aid", "Cooking", "Fishing"]):
                for level, worn in ((1, True), (60, True), (30, False)):
                    db, key = db_for(cls, profs, level, worn)
                    out = to_py(lua.globals().AICompanionRules.adviseAll(lua.table_from(db, recursive=True), key)[0])
                    for name, a in (out or {}).items():
                        a = a if isinstance(a, list) else [a.get(1), a.get(2), a.get(3)]
                        seen += 1
                        if len(a[1] or "") > 48:
                            too_long[a[1]] = (cls, name)
        self.assertGreater(seen, 1000)
        self.assertEqual(too_long, {}, "%d advice texts over 48 characters" % len(too_long))

    def test_silent_without_a_snapshot(self):
        lua = rules()
        R = lua.globals().AICompanionRules
        self.assertEqual(to_py(R.adviseAll(lua.table_from({"characters": {}}), "Nobody@Realm")[0]), {})


class RuleDecisions(unittest.TestCase):
    def advise(self, cls, it, profs=("Leatherworking",), level=20, **character):
        lua = rules()
        db, key = db_for(cls, list(profs), level)
        db["characters"][key]["snapshot"]["character"].update(character)
        db["characters"][key]["snapshot"]["bags"][0]["items"] = [it]
        out = to_py(lua.globals().AICompanionRules.adviseAll(lua.table_from(db, recursive=True), key)[0])
        a = (out or {}).get(it["name"])
        if a is None:
            return None
        return tuple(a) if isinstance(a, list) else (a[1], a[2], a[3])

    def test_mana_drink_for_a_warrior_is_disposed(self):
        a = self.advise("WARRIOR", item("Water", type="Consumable", subType="Food & Drink",
                                        tooltip=["Use: Restores 436 mana over 18 sec."]))
        self.assertEqual(a[0], "sell")

    def test_mana_drink_for_a_mage_is_kept(self):
        a = self.advise("MAGE", item("Water", type="Consumable", subType="Food & Drink",
                                     tooltip=["Use: Restores 436 mana over 18 sec."]), powerMax=1200)
        self.assertEqual(a[0], "carry")

    def test_recipe_above_skill_goes_to_bank(self):
        a = self.advise("HUNTER", item("Pattern X", type="Recipe", tooltip=["Requires Leatherworking (80)"]))
        self.assertEqual(a[:2], ("bank", "Learn at Leatherworking 80; you are at 1."))

    def test_recipe_for_an_alt_is_mailed(self):
        a = self.advise("HUNTER", item("Plans X", type="Recipe", tooltip=["Requires Blacksmithing (80)"]))
        self.assertEqual(a[:2], ("mail", "To Bcdefghijklm, for Blacksmithing."))

    def test_unknown_item_gets_no_advice(self):
        self.assertIsNone(self.advise("HUNTER", item("Odd Thing", type="Miscellaneous", subType="Other")))

    def test_lighter_armor_is_not_judged(self):
        self.assertIsNone(self.advise("HUNTER", item("Cloth Cap", type="Armor", subType="Cloth", equipSlot="INVTYPE_HEAD",
                                                     tooltip=["10 Armor"])))


def food(name, amount, word="health"):
    return item(name, type="Consumable", subType="Food & Drink",
                tooltip=["Use: Restores %s %s over 18 sec." % (amount, word)])


CANDY = food("Candy Cane", 72)
MUTTON = food("Mutton Chop", 664)


class PlainFood(unittest.TestCase):
    """Issue #70: plain food and drink are judged by how much they restore, against the character's maximum."""

    def advise_all(self, items, cls="HUNTER", level=29, **character):
        lua = rules()
        db, key = db_for(cls, [], level)
        snap = db["characters"][key]["snapshot"]
        snap["character"] = dict({"name": LONGEST_NAME, "classFile": cls, "level": level}, **character)
        snap["bags"] = [{"bag": 0, "slots": 16, "free": 8, "items": list(items)}]
        out = to_py(lua.globals().AICompanionRules.adviseAll(lua.table_from(db, recursive=True), key)[0]) or {}
        return {k: (tuple(v) if isinstance(v, list) else (v[1], v[2], v[3])) for k, v in out.items()}

    def test_food_far_too_weak_is_not_kept(self):
        out = self.advise_all([CANDY, MUTTON], healthMax=1493)
        self.assertNotEqual(out["Candy Cane"][0], "carry")
        self.assertEqual(out["Candy Cane"][1], "Too weak: 72 of your 1493 health.")
        self.assertEqual(out["Mutton Chop"][0], "carry")

    def test_food_far_too_weak_is_not_kept_even_alone(self):
        out = self.advise_all([CANDY], healthMax=1493)
        self.assertEqual(out["Candy Cane"][:2], ("sell", "Too weak: 72 of your 1493 health."))

    def test_strong_enough_food_with_nothing_better_is_kept(self):
        out = self.advise_all([food("Bread", 600)], healthMax=1493)   # 40% of maximum health
        self.assertEqual(out["Bread"][0], "carry")

    def test_weaker_food_above_the_threshold_says_which_to_eat_first(self):
        out = self.advise_all([food("Bread", 450), MUTTON], healthMax=1493)
        self.assertEqual(out["Bread"][:2], ("carry", "Eat first: Mutton Chop heals more."))
        self.assertEqual(out["Mutton Chop"][0], "carry")

    def test_amount_with_a_thousands_separator_is_read_whole(self):
        a = self.advise_all([food("Feast", "1,200")], healthMax=4000)
        self.assertEqual(a["Feast"][0], "carry")

    def test_no_maximum_health_means_no_advice(self):
        out = self.advise_all([CANDY, MUTTON])
        self.assertNotIn("Candy Cane", out)
        self.assertNotIn("Mutton Chop", out)

    def test_unreadable_amount_means_no_advice(self):
        odd = item("Odd Snack", type="Consumable", subType="Food & Drink", tooltip=["Use: Restores health over time."])
        self.assertNotIn("Odd Snack", self.advise_all([odd], healthMax=1493))

    def test_drink_far_too_weak_is_not_kept(self):
        out = self.advise_all([food("Weak Water", 60, "mana"), food("Good Water", 900, "mana")], cls="MAGE",
                              powerMax=1500, powerType=[0, "MANA"])
        self.assertEqual(out["Weak Water"][:2], ("sell", "Too weak: 60 of your 1500 mana."))
        self.assertEqual(out["Good Water"][0], "carry")

    def test_weaker_drink_above_the_threshold_says_which_to_drink_first(self):
        out = self.advise_all([food("Water", 500, "mana"), food("Good Water", 900, "mana")], cls="MAGE",
                              powerMax=1500, powerType=[0, "MANA"])
        self.assertEqual(out["Water"][:2], ("carry", "Drink first: Good Water restores more."))

    def test_drink_without_known_mana_gets_no_advice(self):
        out = self.advise_all([food("Water", 60, "mana")], cls="DRUID", powerMax=100, powerType=[3, "ENERGY"])
        self.assertNotIn("Water", out)

    def test_mana_drink_for_a_class_without_mana_is_still_sold(self):
        out = self.advise_all([food("Water", 436, "mana")], cls="WARRIOR", healthMax=1493)
        self.assertEqual(out["Water"][0], "sell")


def gear_db(level=30, equipment=(), bags=(), debuffs=(), cls="HUNTER"):
    """One character with the given worn items, bag items and debuffs."""
    skills = [{"name": a, "skillLineCategoryID": 8} for a in ("Cloth", "Leather", "Mail")]
    skills += [{"name": w, "skillLineCategoryID": 6} for w in ("Bows", "Staves", "Daggers")]
    key = "Gearcheck@Realm"
    return {"characters": {key: {"snapshot": {
        "takenAt": 1, "character": {"name": "Gearcheck", "classFile": cls, "level": level},
        "skillsModern": {"allSkills": skills}, "equipment": list(equipment),
        "bags": [{"bag": 0, "slots": 16, "free": 10, "items": list(bags)}],
        "auras": {"buffs": [], "debuffs": list(debuffs)}}}}}, key


def worn(slot, slot_id, equip, req, dur=50, dur_max=50, **kw):
    d = dict(name="%s Piece" % slot, slot=slot_id, slotName=slot, equipSlot=equip, quality=2,
             qualityName="Uncommon", itemLevel=req + 5, requiredLevel=req, durability=dur, durabilityMax=dur_max)
    d.update(kw)
    return d


ON_LEVEL_SET = [
    worn("Head", 1, "INVTYPE_HEAD", 27), worn("Shoulder", 3, "INVTYPE_SHOULDER", 26),
    worn("Chest", 5, "INVTYPE_CHEST", 28), worn("Waist", 6, "INVTYPE_WAIST", 25),
    worn("Legs", 7, "INVTYPE_LEGS", 29), worn("Feet", 8, "INVTYPE_FEET", 26),
    worn("Wrist", 9, "INVTYPE_WRIST", 25), worn("Hands", 10, "INVTYPE_HAND", 27),
    worn("Back", 15, "INVTYPE_CLOAK", 26, dur=None, dur_max=None),
    worn("MainHand", 16, "INVTYPE_2HWEAPON", 28, type="Weapon", subType="Staves"),
    worn("Ranged", 18, "INVTYPE_RANGED", 27, type="Weapon", subType="Bows"),
]


class GearStatus(unittest.TestCase):
    """Issue #62: how far behind the gear is, what is broken, and what can be fixed now, from the snapshot alone."""

    def status(self, **kw):
        lua = rules()
        db, key = gear_db(**kw)
        return to_py(lua.globals().AICompanionRules.gearStatus(lua.table_from(db, recursive=True), key))

    def slot(self, st, name):
        return next(s for s in st["slots"] if s["slot"] == name)

    def test_silent_without_a_snapshot(self):
        lua = rules()
        self.assertIsNone(lua.globals().AICompanionRules.gearStatus(lua.table_from({"characters": {}}), "Nobody@Realm"))

    def test_on_level_gear_with_nothing_wrong(self):
        st = self.status(equipment=ON_LEVEL_SET)
        self.assertEqual(st["summary"], "Your gear is on level.")
        self.assertEqual(st.get("warnings") or [], [])
        self.assertEqual(self.slot(st, "Chest")["verdict"], "on level")

    def test_levels_behind_are_measured_from_the_required_level(self):
        eq = [dict(e) for e in ON_LEVEL_SET]
        eq[2]["requiredLevel"] = 22         # chest 8 levels behind a level 30
        eq[9]["requiredLevel"] = 12         # staff 18 levels behind
        st = self.status(equipment=eq)
        chest, staff = self.slot(st, "Chest"), self.slot(st, "MainHand")
        self.assertEqual((chest["verdict"], chest["behind"]), ("behind", 8))
        self.assertEqual((staff["verdict"], staff["behind"]), ("far behind", 18))
        self.assertEqual(st["summary"], "2 pieces are behind your level, your main hand weapon by 18 levels.")

    def test_item_level_stands_in_when_there_is_no_required_level(self):
        eq = [dict(e) for e in ON_LEVEL_SET]
        eq[0].update(requiredLevel=1, itemLevel=5)   # a starting cap: about level 1
        st = self.status(equipment=eq)
        self.assertEqual(self.slot(st, "Head")["verdict"], "far behind")

    def test_broken_pieces_come_first_and_say_repair(self):
        eq = [dict(e) for e in ON_LEVEL_SET]
        for i in (0, 2, 4, 5, 6, 10):
            eq[i]["durability"] = 0
        eq[1]["durability"] = 5                      # 10%: nearly broken
        st = self.status(equipment=eq)
        self.assertEqual(st["summary"], "Your gear is on level, but 6 pieces are broken. Repair first.")
        self.assertEqual([s["condition"] for s in st["slots"][:7]], ["broken"] * 6 + ["low"])
        self.assertIn("Your ranged weapon is broken. Repair it.", st["warnings"])
        self.assertIn("Broken: Head, Chest, Wrists, Legs, Feet. Repair first.", st["warnings"])

    def test_nearly_broken_is_a_quarter_or_less(self):
        eq = [dict(e) for e in ON_LEVEL_SET]
        eq[1]["durability"] = 13                     # 26%
        eq[3]["durability"] = 12                     # 24%
        st = self.status(equipment=eq)
        self.assertIsNone(self.slot(st, "Shoulder").get("condition"))
        self.assertEqual(self.slot(st, "Waist")["condition"], "low")
        self.assertEqual(st["summary"], "Your gear is on level, but 1 piece is nearly broken. Repair soon.")

    def test_resurrection_sickness(self):
        st = self.status(equipment=ON_LEVEL_SET, debuffs=[{"name": "Resurrection Sickness", "spellID": 15007}])
        self.assertTrue(st["resurrectionSickness"])
        self.assertIn("Resurrection Sickness: rest until it ends.", st["warnings"])
        self.assertEqual(st["summary"], "Your gear is on level. Rest until Resurrection Sickness ends.")

    def test_empty_slot_filled_from_the_bags(self):
        eq = [e for e in ON_LEVEL_SET if e["slotName"] != "Ranged"]
        bow = item("Hunting Bow", type="Weapon", subType="Bows", equipSlot="INVTYPE_RANGED", requiredLevel=24)
        st = self.status(equipment=eq, bags=[bow])
        ranged = self.slot(st, "Ranged")
        self.assertTrue(ranged["empty"])
        self.assertEqual(ranged["fill"], "Hunting Bow")
        self.assertIn("Equip Hunting Bow from your bags: your ranged slot is empty.", st["warnings"])
        self.assertEqual(st["summary"], "Your gear is on level. Equip Hunting Bow from your bags.")

    def test_bag_items_that_cannot_fill_the_slot_do_not(self):
        eq = [e for e in ON_LEVEL_SET if e["slotName"] not in ("Ranged", "Legs", "Neck")]
        bags = [item("Gun", type="Weapon", subType="Guns", equipSlot="INVTYPE_RANGEDRIGHT", requiredLevel=20),
                item("Late Bow", type="Weapon", subType="Bows", equipSlot="INVTYPE_RANGED", requiredLevel=35),
                item("Plate Legs", type="Armor", subType="Plate", equipSlot="INVTYPE_LEGS", requiredLevel=20),
                item("Mage Amulet", type="Armor", subType="Miscellaneous", equipSlot="INVTYPE_NECK",
                     requiredLevel=20, tooltip=["Classes: Mage"])]
        st = self.status(equipment=eq, bags=bags)
        for name in ("Ranged", "Legs", "Neck"):
            self.assertTrue(self.slot(st, name)["empty"])
            self.assertIsNone(self.slot(st, name).get("fill"), name)
        self.assertEqual(st.get("warnings") or [], [])

    def test_off_hand_is_empty_by_design_with_a_two_handed_weapon(self):
        st = self.status(equipment=ON_LEVEL_SET)
        off = self.slot(st, "OffHand")
        self.assertTrue(off["empty"])
        self.assertTrue(off["normal"])

    def test_one_ring_fills_one_ring_slot(self):
        ring = item("Copper Ring", type="Armor", subType="Miscellaneous", equipSlot="INVTYPE_FINGER", requiredLevel=10)
        st = self.status(equipment=ON_LEVEL_SET, bags=[ring])
        self.assertEqual(self.slot(st, "Finger1").get("fill"), "Copper Ring")
        self.assertIsNone(self.slot(st, "Finger2").get("fill"))

    def test_shirt_tabard_and_ammo_are_left_out(self):
        eq = ON_LEVEL_SET + [worn("Shirt", 4, "INVTYPE_BODY", 1), worn("Tabard", 19, "INVTYPE_TABARD", 1)]
        st = self.status(equipment=eq)
        self.assertFalse({"Shirt", "Tabard", "Ammo"} & {s["slot"] for s in st["slots"]})
        self.assertEqual(st["summary"], "Your gear is on level.")

    def test_broken_equipped_item_gets_repair_advice_on_its_tooltip(self):
        lua = rules()
        eq = [dict(e) for e in ON_LEVEL_SET]
        eq[2]["durability"] = 0
        eq[4]["durability"] = 10
        db, key = gear_db(equipment=eq)
        out = to_py(lua.globals().AICompanionRules.adviseAll(lua.table_from(db, recursive=True), key)[0])
        a = out["Chest Piece"]
        a = tuple(a) if isinstance(a, list) else (a[1], a[2], a[3])
        self.assertEqual(a, ("repair", "Broken (0 durability). Repair it now.", "repair"))
        b = out["Legs Piece"]
        b = tuple(b) if isinstance(b, list) else (b[1], b[2], b[3])
        self.assertEqual(b, ("repair", "Durability 20%. Repair soon.", "repair"))
        self.assertNotIn("Head Piece", out)


if __name__ == "__main__":
    unittest.main()


ME = LONGEST_NAME + "@Realm"


def character(cls, level, profs=None, weapons=("Staves",), armor=("Cloth",), equipment=(), quests=None,
              recipes=None, bags=(), **extra):
    """One character's saved data, with an alt who is a Tailor and a Leatherworker."""
    skills = [{"name": a, "skillLineCategoryID": 8} for a in armor]
    skills += [{"name": w, "skillLineCategoryID": 6} for w in weapons]
    c = dict({"name": LONGEST_NAME, "classFile": cls, "class": cls.title(), "level": level}, **extra)
    snap = {"takenAt": 1, "character": c,
            "skills": {"professions": [{"name": p, "rank": r, "max": 300} for p, r in (profs or {}).items()]},
            "skillsModern": {"allSkills": skills}, "equipment": list(equipment),
            "bags": [{"bag": 0, "slots": 16, "free": 8, "items": list(bags)}]}
    if quests is not None:
        snap["quests"] = quests
    store = {"snapshot": snap}
    if recipes is not None:
        store["recipes"] = {p: {"recipes": [{"name": n, "learned": True} for n in names]} for p, names in recipes.items()}
    alt = {"snapshot": {"character": {"name": "Bcdefghijklm"},
                        "skills": {"professions": [{"name": "Tailoring"}, {"name": "Leatherworking"}]}}}
    return {"characters": {ME: store, "Bcdefghijklm@Realm": alt}}


def advice(db):
    lua = rules()
    out = to_py(lua.globals().AICompanionRules.adviseAll(lua.table_from(db, recursive=True), ME)[0]) or {}
    return {k: (tuple(v) if isinstance(v, list) else (v[1], v[2], v[3])) for k, v in out.items()}


def one(cls, level, it, **kw):
    return advice(character(cls, level, bags=[it], **kw)).get(it["name"])


SOLD = ("sell", "auction")


def potion(name, text, **kw):
    return item(name, type="Consumable", subType="Potions", tooltip=[text], **kw)


def scroll(name, text, sub="Scrolls", **kw):
    return item(name, type="Consumable", subType=sub, tooltip=[text], **kw)


STAFF = {"equipSlot": "INVTYPE_2HWEAPON", "type": "Weapon", "subType": "Staves", "tooltip": ["(5.0 damage per second)"]}
GUN = {"equipSlot": "INVTYPE_RANGEDRIGHT", "type": "Weapon", "subType": "Guns", "tooltip": ["(9.0 damage per second)"]}
BOW = {"equipSlot": "INVTYPE_RANGED", "type": "Weapon", "subType": "Bows", "tooltip": ["(9.0 damage per second)"]}


class Potions(unittest.TestCase):
    """Issue #71, finding 1: a potion is kept only if it restores enough for the character."""

    MINOR = "Use: Restores 88 to 112 health."

    def test_weak_healing_potion_is_sold(self):
        a = one("HUNTER", 29, potion("Minor Healing Potion", self.MINOR), healthMax=827)
        self.assertEqual(a[:2], ("sell", "Too weak: 112 of your 827 health."))

    def test_strong_enough_potion_is_kept(self):
        a = one("HUNTER", 29, potion("Healing Potion", "Use: Restores 455 to 585 health."), healthMax=827)
        self.assertEqual(a[:2], ("carry", "Emergency use; put it on a bar."))

    def test_mana_potion_for_a_warrior_is_sold(self):
        a = one("WARRIOR", 29, potion("Mana Potion", "Use: Restores 455 to 585 mana."), healthMax=827)
        self.assertEqual(a[:2], ("sell", "Mana potion; your class has no mana."))

    def test_mana_potion_without_known_mana_gets_no_advice(self):
        self.assertIsNone(one("MAGE", 29, potion("Mana Potion", "Use: Restores 455 to 585 mana.")))

    def test_potion_without_known_health_gets_no_advice(self):
        self.assertIsNone(one("HUNTER", 29, potion("Minor Healing Potion", self.MINOR)))

    def test_potion_above_the_character_level_goes_to_the_bank(self):
        a = one("HUNTER", 20, potion("Superior Healing Potion", "Use: Restores 700 to 900 health.", requiredLevel=35),
                healthMax=827)
        self.assertEqual(a[:2], ("bank", "Use at level 35; you are level 20."))


class ElixirsAndScrolls(unittest.TestCase):
    """Issue #71, finding 2: imbues only for the weapon they name, stats only for a class that uses them."""

    CHILLKNIFE = "Use: Imbues a dagger with frost for 30 min."
    SPARK = "Use: Imbues a sword with lightning for 30 min."

    def test_dagger_imbue_for_a_staff_user_without_dagger_skill_is_sold(self):
        a = one("MAGE", 16, scroll("Scroll of Imbue Chillknife", self.CHILLKNIFE), equipment=[STAFF])
        self.assertEqual(a[:2], ("sell", "For a dagger; you can't use one."))

    def test_sword_imbue_with_skill_but_no_sword_goes_to_the_bank(self):
        a = one("MAGE", 16, scroll("Scroll of Imbue Spark", self.SPARK), weapons=("Staves", "One-Handed Swords"),
                equipment=[STAFF])
        self.assertEqual(a[:2], ("bank", "For a sword; you don't wield one."))

    def test_imbue_for_the_weapon_held_is_kept(self):
        dagger = {"equipSlot": "INVTYPE_WEAPON", "type": "Weapon", "subType": "Daggers"}
        a = one("ROGUE", 16, scroll("Scroll of Imbue Chillknife", self.CHILLKNIFE), weapons=("Daggers",),
                equipment=[dagger])
        self.assertEqual(a[:2], ("carry", "For your dagger; use it before a fight."))

    def test_imbue_without_known_weapon_skills_gets_no_advice(self):
        self.assertIsNone(advice({"characters": {ME: {"snapshot": {"character": {"classFile": "MAGE", "level": 16},
            "bags": [{"bag": 0, "items": [scroll("Scroll of Imbue Spark", self.SPARK)]}]}}}}).get("Scroll of Imbue Spark"))

    def test_scroll_above_the_character_level_goes_to_the_bank(self):
        it = item("Scroll of Intellect II", type="Consumable", subType="Scrolls",
                  tooltip=["Requires Level 20", "Use: Increases the target's Intellect by 8 for 30 min."])
        self.assertEqual(one("MAGE", 16, it)[:2], ("bank", "Use at level 20; you are level 16."))

    def test_strength_elixir_for_a_mage_is_sold(self):
        it = scroll("Elixir of Lion's Strength", "Use: Increases your Strength by 4 for 1 hour.", sub="Elixirs")
        self.assertEqual(one("MAGE", 16, it)[:2], ("sell", "Strength is no use to a Mage."))

    def test_useful_elixir_is_kept(self):
        it = scroll("Elixir of Wisdom", "Use: Increases your Intellect by 6 for 1 hour.", sub="Elixirs", itemLevel=10)
        self.assertEqual(one("MAGE", 16, it)[0], "carry")

    def test_outgrown_elixir_gets_no_advice(self):
        it = scroll("Elixir of Wisdom", "Use: Increases your Intellect by 6 for 1 hour.", sub="Elixirs", itemLevel=10)
        self.assertIsNone(one("MAGE", 60, it))

    def test_scroll_with_an_unknown_effect_gets_no_advice(self):
        self.assertIsNone(one("MAGE", 16, scroll("Odd Scroll", "Use: Something strange happens.")))


class Ammunition(unittest.TestCase):
    """Issue #71, finding 3: ammunition is judged against the weapon equipped and the other ammo carried."""

    def arrows(self, name="Razor Arrow", dps=None, count=200, **kw):
        tip = ["Adds %s damage per second" % dps] if dps else []
        return item(name, type="Projectile", subType="Arrow", count=count, tooltip=tip, **kw)

    def hunter(self, items, ranged=GUN, **kw):
        return advice(character("HUNTER", 29, weapons=("Bows", "Guns"), armor=("Leather",), equipment=[ranged],
                                bags=items, **kw))

    def test_arrows_with_a_gun_equipped_go_to_the_bank(self):
        a = self.hunter([self.arrows()])["Razor Arrow"]
        self.assertEqual(a[:2], ("bank", "For a bow; you have a gun equipped."))

    def test_arrows_with_a_bow_equipped_are_kept(self):
        self.assertEqual(self.hunter([self.arrows()], ranged=BOW)["Razor Arrow"][0], "carry")

    def test_weaker_arrows_are_sold_with_plenty_of_better_ones(self):
        out = self.hunter([self.arrows("Rough Arrow", 2, 200), self.arrows("Sharp Arrow", 4.5, 800)], ranged=BOW)
        self.assertEqual(out["Rough Arrow"][:2], ("sell", "Weaker than the Sharp Arrow you carry."))
        self.assertEqual(out["Sharp Arrow"][0], "carry")

    def test_weaker_arrows_are_a_backup_with_few_better_ones(self):
        out = self.hunter([self.arrows("Rough Arrow", 2, 200), self.arrows("Sharp Arrow", 4.5, 100)], ranged=BOW)
        self.assertEqual(out["Rough Arrow"][:2], ("carry", "Backup; Sharp Arrow hits harder."))

    def test_arrows_above_the_character_level_go_to_the_bank(self):
        a = self.hunter([self.arrows("Jagged Arrow", 13.5, requiredLevel=40)], ranged=BOW)["Jagged Arrow"]
        self.assertEqual(a[:2], ("bank", "Use at level 40; you are level 29."))

    def test_ammo_for_a_weapon_the_class_cannot_use_is_sold(self):
        bullets = item("Heavy Shot", type="Projectile", subType="Bullet", count=200)
        a = advice(character("MAGE", 29, weapons=("Staves",), equipment=[STAFF], bags=[bullets]))["Heavy Shot"]
        self.assertEqual(a[:2], ("sell", "For a weapon you can't use."))

    def test_ammo_for_a_weapon_the_class_can_still_learn_gets_no_advice(self):
        """Issue #76: a Hunter without Guns can learn it from a weapon master, so bullets are not proven useless."""
        bullets = item("Heavy Shot", type="Projectile", subType="Bullet", count=200)
        out = advice(character("HUNTER", 29, weapons=("Bows",), equipment=[BOW], bags=[bullets]))
        self.assertNotIn("Heavy Shot", out)

    def test_no_ranged_weapon_equipped_means_no_advice(self):
        self.assertNotIn("Razor Arrow", self.hunter([self.arrows()], ranged={"equipSlot": "INVTYPE_HEAD"}))


class GearStats(unittest.TestCase):
    """Issue #71, findings 4 and 10: a piece's stats and effects must suit the class before item level counts."""

    def vest(self, line, **kw):
        d = dict(quality=2, type="Armor", subType="Cloth", equipSlot="INVTYPE_CHEST", itemLevel=27, requiredLevel=22,
                 tooltip=["Chest", "40 Armor", line])
        d.update(kw)
        return item("Greenweave Vest of Holy Wrath", **d)

    HOLY = "Equip: Increases damage done by Holy spells and effects by up to 7."

    def test_holy_vest_for_a_mage_is_not_kept(self):
        a = one("MAGE", 16, self.vest(self.HOLY))
        self.assertIn(a[0], SOLD)
        self.assertTrue(a[1].startswith("Holy spell damage is no use to a Mage."), a[1])

    def test_holy_vest_for_a_priest_is_judged_on_item_level(self):
        a = one("PRIEST", 16, self.vest(self.HOLY))
        self.assertEqual(a[0], "carry")
        self.assertIn("Equip at level 22", a[1])

    def test_unknown_effect_gets_no_advice(self):
        self.assertIsNone(one("MAGE", 16, self.vest("Equip: Improves your chance to get a critical strike by 1%.")))

    def test_caster_piece_with_less_armor_is_not_sold_for_its_armor(self):
        worn = {"equipSlot": "INVTYPE_CHEST", "itemLevel": 27, "quality": 2, "tooltip": ["90 Armor"]}
        robe = self.vest("Equip: Increases damage done by Frost spells and effects by up to 7.", requiredLevel=10)
        a = one("MAGE", 16, robe, equipment=[worn])
        self.assertNotIn(a and a[0], SOLD)

    def test_agility_cloak_for_a_mage_is_not_kept(self):
        cloak = item("Bandit Cloak", quality=2, type="Armor", subType="Cloth", equipSlot="INVTYPE_CLOAK",
                     itemLevel=20, tooltip=["Back", "15 Armor", "+5 Agility"])
        a = one("MAGE", 16, cloak)
        self.assertIn(a[0], SOLD)
        self.assertTrue(a[1].startswith("Agility is no use to a Mage."), a[1])


class SpecialBags(unittest.TestCase):
    """Issue #71, finding 5: a quiver, ammo pouch or reagent bag is not compared with ordinary bags."""

    def test_special_bags_get_no_advice(self):
        quiver = item("Light Leather Quiver", type="Quiver", subType="Quiver", equipSlot="INVTYPE_BAG",
                      tooltip=["8 Slot Quiver"])
        reagent = item("Linen Reagent Bag", type="Container", subType="Bag", equipSlot="INVTYPE_BAG",
                       tooltip=["6 Slot Bag"])
        db = character("HUNTER", 29, bags=[quiver, reagent])
        db["characters"][ME]["snapshot"]["bags"] += [{"bag": b, "slots": 10, "free": 0, "items": []} for b in (1, 2, 3, 4)]
        out = advice(db)
        self.assertNotIn("Light Leather Quiver", out)
        self.assertNotIn("Linen Reagent Bag", out)


class Materials(unittest.TestCase):
    """Issue #71, finding 6: a material is kept for a profession only when a learned recipe uses it."""

    WOOL = item("Wool Cloth", count=20, type="Trade Goods", subType="Cloth", tooltip=["Crafting Reagent"])

    def test_cloth_without_a_recipe_goes_to_the_alt_who_uses_it(self):
        a = one("HUNTER", 29, self.WOOL, profs={"First Aid": 74},
                recipes={"First Aid": ["Linen Bandage", "Heavy Linen Bandage"]})
        self.assertEqual(a[:2], ("mail", "To Bcdefghijklm, for Tailoring."))

    def test_cloth_with_a_recipe_is_kept(self):
        a = one("HUNTER", 29, self.WOOL, profs={"First Aid": 80}, recipes={"First Aid": ["Wool Bandage"]})
        self.assertEqual(a[:2], ("carry", "First Aid material."))

    def test_no_recipe_list_means_no_advice(self):
        self.assertIsNone(one("HUNTER", 29, dict(self.WOOL, bound=True), profs={"First Aid": 74}))

    def test_grey_crafting_reagent_is_not_called_junk(self):
        scraps = item("Ruined Leather Scraps", quality=0, type="Trade Goods", subType="Leather",
                      tooltip=["Crafting Reagent"])
        a = one("HUNTER", 29, scraps)
        self.assertNotEqual(a and a[2], "junk")


class LevelAndSkill(unittest.TestCase):
    """Issue #71, findings 7, 8 and 12: level, First Aid skill and profession tools."""

    def test_food_above_the_character_level_goes_to_the_bank(self):
        a = one("HUNTER", 20, item("Roasted Quail", type="Consumable", subType="Food & Drink", requiredLevel=35,
                                   tooltip=["Use: Restores 1392 health over 27 sec."]), healthMax=827)
        self.assertEqual(a[:2], ("bank", "Use at level 35; you are level 20."))

    def bandage(self, heals, need=None):
        tip = ["Use: Heals %d damage over 8 sec." % heals] + (["Requires First Aid (%d)" % need] if need else [])
        return item("Bandage %d" % heals, type="Consumable", subType="Bandages", tooltip=tip)

    def test_bandage_above_first_aid_skill_goes_to_the_bank(self):
        a = one("HUNTER", 29, self.bandage(301, 80), profs={"First Aid": 40}, healthMax=827)
        self.assertEqual(a[:2], ("bank", "Needs First Aid 80; you are at 40."))

    def test_weak_bandage_is_sold(self):
        a = one("HUNTER", 29, self.bandage(66), profs={"First Aid": 74}, healthMax=827)
        self.assertEqual(a[:2], ("sell", "Too weak: 66 of your 827 health."))

    def test_good_bandage_is_kept(self):
        a = one("HUNTER", 29, self.bandage(301, 40), profs={"First Aid": 74}, healthMax=827)
        self.assertEqual(a[:2], ("carry", "Use between pulls."))

    def test_bandage_without_first_aid_gets_no_advice(self):
        self.assertIsNone(one("HUNTER", 29, self.bandage(301), healthMax=827))

    def tool(self):
        return item("Mining Pick", type="Weapon", subType="Miscellaneous", equipSlot="INVTYPE_WEAPONMAINHAND")

    def test_tool_without_the_profession_is_sold(self):
        a = advice(character("HUNTER", 29, bags=[self.tool()]))["Mining Pick"]
        self.assertEqual(a[:2], ("sell", "You have no Mining."))

    def test_tool_with_the_profession_is_kept(self):
        a = one("HUNTER", 29, self.tool(), profs={"Mining": 50})
        self.assertEqual(a[:2], ("carry", "Needed for Mining."))


class WellFedFood(unittest.TestCase):
    """Issue #71, finding 9: Well Fed food is kept only for a buff the tooltip names and the character can use."""

    def fed(self, stat, amount=2, il=5, xp=False):
        tip = "Use: Restores 61 health over 18 sec. If you eat for 10 seconds you will become well fed and gain %d %s for 15 min." % (amount, stat)
        if xp:
            tip = "Use: Restores 61 health over 18 sec. If you eat for 10 seconds you will become well fed and gain 5% more experience for 15 min."
        return item("Fed %s" % stat, type="Consumable", subType="Food & Drink", itemLevel=il, tooltip=[tip])

    def test_buff_without_experience_is_not_called_an_xp_food(self):
        a = one("WARRIOR", 10, self.fed("Spirit", il=8), healthMax=200)
        self.assertNotEqual(a[1], "Well Fed: +5% XP from kills for 15 min.")

    def test_experience_food_is_kept(self):
        a = one("WARRIOR", 10, self.fed("x", xp=True, il=8), healthMax=200)
        self.assertEqual(a[:2], ("carry", "Well Fed: +5% XP from kills for 15 min."))

    def test_outgrown_buff_food_is_judged_as_plain_food(self):
        a = one("MAGE", 50, self.fed("Spirit"), healthMax=3000)
        self.assertEqual(a[:2], ("sell", "Too weak: 61 of your 3000 health."))


class QuestItems(unittest.TestCase):
    """Issue #71, finding 11: a quest item is kept only for a quest still in the log."""

    PELT = item("Gray Bear Tongue", type="Quest", subType="Quest", tooltip=["Quest Item"])

    def test_item_for_a_quest_in_the_log_is_kept(self):
        q = [{"title": "Bear Necessities", "objectives": [{"text": "Gray Bear Tongue: 3/10"}]}]
        self.assertEqual(one("HUNTER", 29, self.PELT, quests=q)[:2], ("quest", "For Bear Necessities."))

    def test_item_for_no_quest_in_the_log_gets_no_advice(self):
        q = [{"title": "Other Quest", "objectives": [{"text": "Wolf Fang: 1/5"}]}]
        self.assertIsNone(one("HUNTER", 29, self.PELT, quests=q))

    def test_without_a_quest_log_no_advice(self):
        self.assertIsNone(one("HUNTER", 29, self.PELT))

    def test_item_that_starts_a_quest_is_kept(self):
        it = item("Torn Letter", type="Quest", tooltip=["This Item Begins a Quest"])
        self.assertEqual(one("HUNTER", 29, it)[:2], ("quest", "Starts a quest."))


class CategoryIsNeverProof(unittest.TestCase):
    """Issue #71, request C: a high-level character carrying low-level items of every consumable and container kind
    is never told to keep, use or equip any of them."""

    def low_items(self):
        consumable = lambda name, sub, text, il=5: item(name, type="Consumable", subType=sub, itemLevel=il, tooltip=[text])
        return [
            consumable("Tough Jerky", "Food & Drink", "Use: Restores 61 health over 18 sec."),
            consumable("Refreshing Spring Water", "Food & Drink", "Use: Restores 151 mana over 18 sec."),
            consumable("Minor Healing Potion", "Potions", "Use: Restores 70 to 90 health."),
            consumable("Minor Mana Potion", "Potions", "Use: Restores 140 to 180 mana."),
            consumable("Elixir of Lion's Strength", "Elixirs", "Use: Increases your Strength by 4 for 1 hour."),
            consumable("Elixir of Minor Agility", "Elixirs", "Use: Increases your Agility by 4 for 1 hour."),
            consumable("Scroll of Stamina", "Scrolls", "Use: Increases the target's Stamina by 3 for 30 min."),
            consumable("Scroll of Imbue Spark", "Scrolls", "Use: Imbues a sword with lightning for 30 min."),
            consumable("Linen Bandage", "Bandages", "Use: Heals 66 damage over 6 sec."),
            consumable("Herb Baked Egg", "Food & Drink", "Use: Restores 61 health over 18 sec. If you eat for 10 "
                       "seconds you will become well fed and gain 2 Stamina and Spirit for 15 min."),
            item("Rough Arrow", type="Projectile", subType="Arrow", count=200),
            item("Light Leather Quiver", type="Quiver", subType="Quiver", equipSlot="INVTYPE_BAG", tooltip=["8 Slot Quiver"]),
            item("Linen Reagent Bag", type="Container", subType="Bag", equipSlot="INVTYPE_BAG", tooltip=["6 Slot Bag"]),
            item("Bandit Cloak", quality=2, type="Armor", subType="Cloth", equipSlot="INVTYPE_CLOAK", itemLevel=20,
                 tooltip=["Back", "15 Armor", "+5 Agility"]),
            item("Gray Bear Tongue", type="Quest", tooltip=["Quest Item"]),
        ]

    CLOAK = {"equipSlot": "INVTYPE_CLOAK", "itemLevel": 60, "quality": 3, "tooltip": ["60 Armor", "+15 Agility"]}

    def check(self, cls, weapons, equipment):
        db = character(cls, 60, profs={"First Aid": 300}, weapons=weapons, equipment=equipment + [self.CLOAK],
                       bags=self.low_items(),
                       quests=[], healthMax=4000, powerMax=5000, powerType=[0, "MANA"])
        out = advice(db)
        self.assertGreaterEqual(len(out), 9, out)   # the rules do judge these items; none is kept
        for name, a in out.items():
            self.assertNotIn(a[0], ("carry", "use", "equip"), "%s: %s for %s" % (name, a, cls))

    def test_mage(self):
        self.check("MAGE", ("Staves", "Wands"), [STAFF])

    def test_hunter_with_a_gun(self):
        self.check("HUNTER", ("Bows", "Guns", "One-Handed Axes"), [GUN])


def weapon(name, sub, dps, slot="INVTYPE_RANGED", *stats, **kw):
    return item(name, type="Weapon", subType=sub, equipSlot=slot,
                tooltip=["(%s damage per second)" % dps] + list(stats), **kw)


class WeaponSkills(unittest.TestCase):
    """Issue #76: a weapon whose skill the class can learn is compared with the weapon worn; one the class can
    never use says so."""

    def hunter(self, worn_dps, it, level=30, worn_stats=()):
        gun = weapon("Old Gun", "Guns", worn_dps, "INVTYPE_RANGEDRIGHT", *worn_stats)
        return one("HUNTER", level, it, weapons=("Guns", "Daggers"), armor=("Leather",), equipment=[gun])

    def test_better_weapon_with_a_learnable_skill_is_kept_to_learn(self):
        a = self.hunter("14.0", weapon("Heavy Crossbow", "Crossbows", "15.4"))
        self.assertEqual(a[:2], ("carry", "Learn Crossbows, then equip: 15.4 vs 14.0 DPS."))

    def test_worse_weapon_with_a_learnable_skill_is_sold(self):
        a = self.hunter("16.6", weapon("Heavy Crossbow", "Crossbows", "15.4"))
        self.assertIn(a[0], SOLD)
        self.assertEqual(a[1], "Your gun is better: 16.6 vs 15.4 DPS.")

    def test_weapon_the_class_can_never_use_says_so(self):
        bow = weapon("Short Bow", "Bows", "9.0")
        a = one("PALADIN", 30, bow, weapons=("Two-Handed Maces",), armor=("Mail",),
                equipment=[weapon("Old Mace", "Two-Handed Maces", "12.0", "INVTYPE_2HWEAPON")])
        self.assertIn(a[0], SOLD)
        self.assertEqual(a[1], "Paladins can't use bows.")

    def test_caster_with_a_weapon_it_can_never_use(self):
        a = one("MAGE", 30, weapon("Big Axe", "Two-Handed Axes", "20.0", "INVTYPE_2HWEAPON"), equipment=[STAFF])
        self.assertEqual(a[1], "Mages can't use two-handed axes.")

    def test_caster_with_a_learnable_weapon_gets_no_advice(self):
        """Casters choose weapons for stats, so a sword a Mage could learn is not judged by damage."""
        self.assertIsNone(one("MAGE", 30, weapon("Blade", "One-Handed Swords", "20.0", "INVTYPE_WEAPON"),
                              equipment=[STAFF]))

    def test_forever_rogue_can_learn_one_handed_axes(self):
        """Forever lets Rogues learn One-Handed Axes. The longer note does not fit, so the shorter one is used."""
        dagger = weapon("Old Dagger", "Daggers", "8.0", "INVTYPE_WEAPON")
        a = one("ROGUE", 30, weapon("Hatchet", "One-Handed Axes", "11.5", "INVTYPE_WEAPON"),
                weapons=("Daggers",), armor=("Leather",), equipment=[dagger])
        self.assertEqual(a[:2], ("carry", "Learn One-Handed Axes first: 11.5 vs 8.0 DPS."))

    def test_polearms_are_learned_at_level_20(self):
        a = one("WARRIOR", 15, weapon("Pike", "Polearms", "14.0", "INVTYPE_2HWEAPON"),
                weapons=("Two-Handed Swords",), armor=("Mail",),
                equipment=[weapon("Old Sword", "Two-Handed Swords", "9.0", "INVTYPE_2HWEAPON")])
        self.assertEqual(a[:2], ("carry", "Learn Polearms; equip at level 20."))

    def test_learnable_weapon_for_an_empty_slot(self):
        a = one("HUNTER", 30, weapon("Heavy Crossbow", "Crossbows", "15.4"), weapons=("Daggers",),
                armor=("Leather",))
        self.assertEqual(a[:2], ("carry", "Learn Crossbows; that slot is empty."))

    def test_more_damage_but_fewer_useful_stats_gets_no_advice(self):
        """Stats a Hunter wants cannot be weighed against damage without a source, so a trade-off stays silent."""
        a = self.hunter("14.0", weapon("Heavy Crossbow", "Crossbows", "15.4"), worn_stats=("+5 Agility",))
        self.assertIsNone(a)

    def test_more_damage_and_at_least_the_same_stats_is_better(self):
        a = self.hunter("14.0", weapon("Heavy Crossbow", "Crossbows", "15.4", "INVTYPE_RANGED", "+6 Agility"),
                        worn_stats=("+5 Agility",))
        self.assertEqual(a[0], "carry")

    def test_less_damage_but_more_useful_stats_gets_no_advice(self):
        self.assertIsNone(self.hunter("16.6", weapon("Heavy Crossbow", "Crossbows", "15.4", "INVTYPE_RANGED",
                                                      "+8 Agility")))

    def test_attack_power_equip_line_counts_as_a_stat(self):
        a = self.hunter("14.0", weapon("Heavy Crossbow", "Crossbows", "15.4", "INVTYPE_RANGED",
                                       "Equip: +12 Attack Power."), worn_stats=("Equip: +10 Attack Power.",))
        self.assertEqual(a[0], "carry")

    def test_unknown_effect_gets_no_advice(self):
        self.assertIsNone(self.hunter("14.0", weapon("Heavy Crossbow", "Crossbows", "15.4", "INVTYPE_RANGED",
                                                      "Chance on hit: Slows the target.")))

    def test_known_skill_with_a_stat_trade_off_gets_no_advice(self):
        """The same proof applies to a weapon the character can already use."""
        a = self.hunter("14.0", weapon("New Gun", "Guns", "15.4", "INVTYPE_RANGEDRIGHT"), worn_stats=("+5 Agility",))
        self.assertIsNone(a)

    def test_known_skill_still_compares_damage(self):
        a = self.hunter("14.0", weapon("New Gun", "Guns", "15.4", "INVTYPE_RANGEDRIGHT"))
        self.assertEqual(a[:2], ("equip", "15.4 DPS vs 14.0 equipped."))
