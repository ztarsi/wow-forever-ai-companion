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
            {"equipSlot": "INVTYPE_WEAPON", "tooltip": ["(1.5 damage per second)"]},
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
                          "skillsModern": {"allSkills": skills}, "equipment": equipment, "bags": bags}},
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
