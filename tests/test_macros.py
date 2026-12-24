"""Issue #74: the companion plans macros; /aic macros installs them as character macros named "AIC ...".

The plan file's "macros" go through gen_data.py, which checks them (name, length, allowed commands)
and writes each body as a list of lines. The add-on creates, updates or removes only its own
character macros, never in combat, and never touches the player's other macros.
"""

import json
import os
import subprocess
import sys
import tempfile
import unittest

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from harness import ROOT, to_py  # noqa: E402
import test_addon as TA  # noqa: E402  (modules, so discovery does not run their tests twice)
import test_panel as TP  # noqa: E402
import world as W  # noqa: E402

PET = {"name": "AIC Pet", "body": "#showtooltip\n/petattack\n/cast Arcane Shot", "why": "Sends your pet and shoots."}
MARK = {"name": "AIC Mark", "body": "/cast Hunter's Mark", "why": "Marks the target."}


def plan_with(*macros):
    p = json.loads(json.dumps(TP.PLAN))
    p["characters"]["Testchar"]["macros"] = list(macros)
    return p


def gen(plan):
    """Run gen_data.py; returns (exit code, stderr, data file text)."""
    d = tempfile.mkdtemp()
    src, out = os.path.join(d, "plans.json"), os.path.join(d, "AICompanion_Data.lua")
    with open(src, "w", encoding="utf-8") as f:
        json.dump(plan, f)
    r = subprocess.run([sys.executable, os.path.join(ROOT, "companion/gen_data.py"), src, out],
                       capture_output=True, text=True)
    text = ""
    if os.path.exists(out):
        with open(out, encoding="utf-8") as f:
            text = f.read()
    return r.returncode, r.stderr, text


def macro_world(character=(), account=()):
    w = W.world()
    w["macros"] = {"account": [dict(m) for m in account], "character": [dict(m) for m in character]}
    return w


class GenDataMacros(unittest.TestCase):
    def test_writes_each_body_as_lines(self):
        code, err, text = gen(plan_with(PET))
        self.assertEqual(code, 0, err)
        self.assertIn('"#showtooltip", "/petattack", "/cast Arcane Shot"', text)

    def refused(self, macro):
        code, err, _ = gen(plan_with(macro))
        self.assertNotEqual(code, 0)
        self.assertIn('bad "macros" for Testchar', err)
        return err

    def test_name_must_start_with_aic(self):
        self.refused(dict(PET, name="Pet Attack"))

    def test_name_at_most_16_characters(self):
        self.refused(dict(PET, name="AIC Pet Attack Now"))

    def test_body_at_most_255_characters(self):
        self.refused(dict(PET, body="/cast " + "A" * 250))

    def test_run_and_script_are_refused(self):
        for line in ("/run print(1)", "/script DoIt()", "/console foo 1", "/say hello"):
            self.assertIn("not allowed", self.refused(dict(PET, body="#showtooltip\n" + line)))

    def test_why_is_needed_and_short(self):
        self.refused(dict(PET, why=""))
        self.refused(dict(PET, why="x" * 81))

    def test_no_bar_character(self):
        self.refused(dict(PET, body="/cast |cffff0000Shot"))

    def test_unknown_field_and_duplicate_name(self):
        self.refused(dict(PET, icon=1))
        code, _, _ = gen(plan_with(PET, dict(MARK, name="AIC Pet")))
        self.assertNotEqual(code, 0)

    def test_example_plan_still_builds(self):
        with open(os.path.join(ROOT, "companion/plans.example.json"), encoding="utf-8") as f:
            code, err, _ = gen(json.load(f))
        self.assertEqual(code, 0, err)


class Macros(TA.GameTest):
    def start(self, world=None, *macros):
        return self.game(world or macro_world(), data_source=TP.data_file(plan_with(*macros)))

    def macros(self, g, kind="character"):
        return to_py(g.lua.globals().WORLD.macros[kind]) or []

    def said(self, g, text):
        return any(text in l for l in g.chat())

    def test_creates_character_macros(self):
        g = self.start(None, PET, MARK)
        g.slash("/aic macros")
        ms = {m["name"]: m for m in self.macros(g)}
        self.assertEqual(set(ms), {"AIC Pet", "AIC Mark"})
        self.assertEqual(ms["AIC Pet"]["body"], "#showtooltip\n/petattack\n/cast Arcane Shot")
        self.assertEqual(self.macros(g, "account"), [])
        self.assertTrue(self.said(g, "created AIC Pet: Sends your pet and shoots."), g.chat())
        self.assertTrue(self.said(g, "/macro"), g.chat())          # how to put them on the bars

    def test_updates_a_changed_macro_and_leaves_an_unchanged_one(self):
        old = [{"name": "AIC Pet", "icon": 134400, "body": "/petattack"},
               {"name": "AIC Mark", "icon": 134400, "body": "/cast Hunter's Mark"}]
        g = self.start(macro_world(old), PET, MARK)
        g.slash("/aic macros")
        ms = {m["name"]: m["body"] for m in self.macros(g)}
        self.assertEqual(ms["AIC Pet"], PET["body"])
        self.assertTrue(self.said(g, "updated AIC Pet"), g.chat())
        self.assertTrue(self.said(g, "AIC Mark is already up to date"), g.chat())
        self.assertEqual(len(self.macros(g)), 2)

    def test_refuses_in_combat_and_changes_nothing(self):
        g = self.start(None, PET)
        g.set("inCombat", True)
        g.slash("/aic macros")
        self.assertEqual(self.macros(g), [])
        self.assertTrue(self.said(g, "can't change macros in combat"), g.chat())
        g.slash("/aic macros remove")
        self.assertTrue(self.said(g, "can't change macros in combat"), g.chat())

    def test_full_character_slots_create_what_fits(self):
        mine = [{"name": "Mine %02d" % i, "icon": 1, "body": "/wave"} for i in range(29)]
        g = self.start(macro_world(mine), PET, MARK)
        g.slash("/aic macros")
        names = [m["name"] for m in self.macros(g)]
        self.assertEqual(len(names), 30)
        self.assertEqual(sum(n.startswith("AIC ") for n in names), 1)
        self.assertTrue(self.said(g, "no free character macro slot"), g.chat())

    def test_players_own_macros_are_never_touched(self):
        mine = [{"name": "Mine", "icon": 1, "body": "/wave"}]
        general = [{"name": "AIC Pet", "icon": 1, "body": "/dance"}]
        g = self.start(macro_world(mine, general), PET)
        g.slash("/aic macros")
        self.assertEqual(self.macros(g, "account"), general)
        self.assertEqual([m["name"] for m in self.macros(g)], ["Mine"])
        self.assertTrue(self.said(g, "general macro"), g.chat())
        g.slash("/aic macros remove")
        self.assertEqual(self.macros(g, "account"), general)
        self.assertEqual([m["name"] for m in self.macros(g)], ["Mine"])

    def test_remove_deletes_only_aic_character_macros(self):
        ms = [{"name": "AIC Mark", "icon": 1, "body": "/cast Hunter's Mark"},
              {"name": "AIC Pet", "icon": 1, "body": "/petattack"}, {"name": "Mine", "icon": 1, "body": "/wave"}]
        g = self.start(macro_world(ms))
        g.slash("/aic macros remove")
        self.assertEqual([m["name"] for m in self.macros(g)], ["Mine"])
        self.assertTrue(self.said(g, "removed 2 macros"), g.chat())
        g.slash("/aic macros remove")
        self.assertTrue(self.said(g, "no AIC macros to remove"), g.chat())

    def test_without_plan_macros_says_so(self):
        g = self.start()
        g.slash("/aic macros")
        self.assertEqual(self.macros(g), [])
        self.assertTrue(self.said(g, "no macros"), g.chat())

    def test_skips_a_macro_the_data_add_on_should_have_refused(self):
        data = ('AICompanionPlans = { characters = { Testchar = { macros = {\n'
                '  { name = "AIC Bad", lines = { "/run DoSomething()" }, why = "x" },\n'
                '  { name = "AIC Ok", lines = { "/cast Arcane Shot" }, why = "Shoots." } } } } }\n')
        g = self.game(macro_world(), data_source=data)
        g.slash("/aic macros")
        self.assertEqual([m["name"] for m in self.macros(g)], ["AIC Ok"])
        self.assertTrue(self.said(g, "skipped AIC Bad"), g.chat())

    def test_snapshot_records_macro_names_and_free_slots(self):
        mine = [{"name": "Mine", "icon": 1, "body": "/wave"}]
        g = self.start(macro_world(mine, mine))
        g.slash("/aic")
        snap = g.db()["characters"]["Testchar@Testrealm"]["snapshot"]
        self.assertEqual(snap["macros"], {"character": ["Mine"], "freeCharacterSlots": 29, "general": 1})

    def test_help_lists_the_command(self):
        g = self.start()
        g.slash("/aic help")
        self.assertTrue(self.said(g, "/aic macros"), g.chat())


class MacrosOnThePanel(TP.PanelTest):
    def texts(self, g):
        return [r["text"] for r in to_py(self.open(g).lastRows)]

    def test_panel_names_the_macros_and_the_command(self):
        g = self.game(data_source=TP.data_file(plan_with(PET, MARK)))
        self.assertIn("Macros: AIC Pet, AIC Mark. Type /aic macros to install or update them.", self.texts(g))

    def test_no_line_without_macros(self):
        g = self.game(data_source=TP.data_file())
        self.assertFalse(any("/aic macros" in t for t in self.texts(g)))


if __name__ == "__main__":
    unittest.main()
