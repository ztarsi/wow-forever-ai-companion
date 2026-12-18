"""The in-game companion panel (issue #2): plan content, self-ticking steps, minimap button."""

import json
import math
import os
import subprocess
import sys
import tempfile

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from harness import ROOT, Game, to_py  # noqa: E402
from test_addon import GameTest  # noqa: E402
import world as W  # noqa: E402

PLAN = {
    "roster": ["Testchar Test"],
    "sources": {
        "fsrc": {"label": "Forever site: page", "url": "https://example.com/forever"},
        "old": {"label": "Old wiki: page", "url": "https://example.com/classic", "scope": "classic"},
    },
    "characters": {"Testchar": {
        "headline": "Level 20 hunter. Finish Boar Trouble, then train.",
        "next": [
            {"id": "t-bow", "title": "Equip the Hunting Bow", "detail": "5.7 DPS.", "tag": "game", "done": {"equipped": "Hunting Bow"}},
            {"id": "t-boar", "title": "Finish Boar Trouble", "tag": "lookup", "source": "fsrc", "done": {"questDone": "Boar Trouble"}},
            {"id": "t-first", "title": "First Steps", "tag": "game", "done": {"questDone": "First Steps"}},
            {"id": "t-eat", "title": "Eat before the fight", "tag": "judgment"},
            {"id": "t-lw", "title": "Leatherworking 50", "tag": "game", "done": {"skill": ["Leatherworking", 50]}},
            {"id": "t-lw60", "title": "Leatherworking 60", "tag": "classic", "source": "old", "done": {"skill": ["Leatherworking", 60]}},
            {"id": "t-junk", "title": "Sell the fangs", "tag": "game", "done": {"notInBags": ["Broken Fang"]}},
            {"id": "t-all", "title": "Old bow and space", "tag": "game", "done": {"all": [{"equipped": "Worn Shortbow"}, {"freeSlots": 10}]}},
            {"id": "t-rec", "title": "Open Leatherworking", "tag": "game", "done": {"captured": "recipes:Leatherworking"}},
            {"id": "t-odd", "title": "A rule from a newer plan", "tag": "unverified", "done": {"somethingNew": 1}},
        ],
        "questing": [{"title": "Testvale", "note": "In this order.", "steps": [
            {"id": "q1", "title": "Boar Trouble", "tag": "lookup", "source": "fsrc", "done": {"questDone": "Boar Trouble"}}]}],
        "professions": {"Leatherworking": {"status": "50 of 75.", "next": "Train Journeyman in Testtown.", "tag": "classic", "source": "old"}},
        "gear": [{"id": "g1", "title": "Ranged: Hunting Bow", "tag": "game", "done": {"equipped": "Hunting Bow"}}],
        "talents": {"note": "5 points in Marksmanship.", "suggestion": "Next: Improved Concussive Shot.", "tag": "judgment"},
        "bags": "Two free slots in the pouch.",
        "blindspots": [{"text": "Open your Leatherworking window once.", "done": {"captured": "recipes:Leatherworking"}}],
        "items": {"Light Leather": {"action": "bank", "tip": "For Leatherworking 55+."}},
    }},
}


def data_file(plan=PLAN):
    d = tempfile.mkdtemp()
    src, out = os.path.join(d, "plans.json"), os.path.join(d, "AICompanion_Data.lua")
    with open(src, "w", encoding="utf-8") as f:
        json.dump(plan, f)
    subprocess.run([sys.executable, os.path.join(ROOT, "companion/gen_data.py"), src, out], check=True, capture_output=True)
    with open(out, encoding="utf-8") as f:
        return f.read()


LABEL = "|cffffd100Your plan:|r "


OLD_DATA_FILE = '''AICompanionShopping = {}
AICompanionAdvice = { asOf = "Nov 1", characters = {} }
'''


class PanelTest(GameTest):
    def panel(self, g):
        return g.ns["AICompanion"].panel

    def model(self, g):
        return to_py(self.panel(g).currentModel()[0])

    def steps(self, g, section="next"):
        return {l["id"]: l for l in self.model(g)["sections"][section] if l.get("id")}

    def step_lines(self, g, section="next"):
        return [l for l in self.model(g)["sections"][section] if l.get("kind") == "step"]

    def open(self, g):
        g.slash("/aic panel")
        return g.lua.globals().AICompanionPanel


class Content(PanelTest):
    def test_steps_tick_themselves_from_the_snapshot(self):
        g = self.game(data_source=data_file())
        st = self.steps(g)
        done = {k: (v["auto"], v["done"]) for k, v in st.items()}
        self.assertEqual(done, {
            "t-bow": (True, False), "t-boar": (True, False), "t-first": (True, True), "t-eat": (False, False),
            "t-lw": (True, True), "t-lw60": (True, False), "t-junk": (True, False), "t-all": (True, True),
            "t-rec": (True, False), "t-odd": (False, False),
        })
        # open steps first in doing order, then the finished ones; numbers kept
        self.assertEqual([l["number"] for l in self.step_lines(g)], [1, 2, 4, 6, 7, 9, 10, 3, 5, 8])

    QUEST_IDS = [  # two quests of a chain can share a title; the quest ID tells them apart (issue #67)
        {"id": "i-active", "title": "Hand in Boar Trouble", "tag": "game", "done": {"questDone": 501}},
        {"id": "i-done", "title": "Second Steps", "tag": "game", "done": {"questDone": 101}},
        {"id": "i-untitled", "title": "A quest with no title yet", "tag": "game", "done": {"questDone": 102}},
        {"id": "i-never", "title": "A quest not done", "tag": "game", "done": {"questDone": 777}},
    ]

    def test_a_done_rule_may_name_the_quest_id(self):
        plan = {"roster": ["Testchar"], "sources": {}, "characters": {"Testchar": {"headline": "Plan.", "next": self.QUEST_IDS}}}
        g = self.game(data_source=data_file(plan))
        g.slash("/aic save")
        self.assertEqual({k: v["done"] for k, v in self.steps(g).items()},
                         {"i-active": False, "i-done": True, "i-untitled": True, "i-never": False})
        d = tempfile.mkdtemp()
        sv, plans, out = (os.path.join(d, n) for n in ("AICompanion.lua", "plans.json", "index.html"))
        with open(sv, "w", encoding="utf-8") as fh:
            fh.write(g.saved["AICompanionDB"])
        with open(plans, "w", encoding="utf-8") as fh:
            json.dump(plan, fh)
        p = subprocess.run([sys.executable, os.path.join(ROOT, "companion/build.py"), sv, plans,
                            os.path.join(ROOT, "companion/template.html"), out], capture_output=True, text=True)
        self.assertEqual(p.returncode, 0, p.stderr)
        page = open(out, encoding="utf-8").read()
        data = json.loads(page.split("const DATA = ", 1)[1].split(";\n", 1)[0])
        self.assertEqual({s["id"]: s["auto"] for s in data["chars"][0]["plan"]["next"]},
                         {"i-active": False, "i-done": True, "i-untitled": True, "i-never": False})

    def test_cautions_in_plain_words(self):
        g = self.game(data_source=data_file())
        st = self.steps(g)
        self.assertEqual(st["t-lw60"]["caution"], "From the original game. Not confirmed for Forever.")
        self.assertEqual(st["t-odd"]["caution"], "Not verified yet.")
        for key in ("t-boar", "t-first", "t-eat"):          # Forever source, game data, judgment: nothing to say
            self.assertNotIn("caution", st[key])
        self.assertEqual(st["t-boar"]["source"], "Source: Forever site: page")
        self.assertEqual(st["t-lw60"]["source"], "Source: Old wiki: page")

    def test_an_original_game_source_gets_the_caution_whatever_the_tag(self):
        plan = json.loads(json.dumps(PLAN))
        plan["characters"]["Testchar"]["next"].append(
            {"id": "t-mixed", "title": "Train Journeyman", "tag": "lookup", "source": "old"})
        g = self.game(data_source=data_file(plan))
        self.assertEqual(self.steps(g)["t-mixed"]["caution"], "From the original game. Not confirmed for Forever.")

    def test_steps_update_as_you_play(self):
        g = self.game(data_source=data_file())
        self.assertFalse(self.steps(g)["t-bow"]["done"])
        w = g.world
        w["equipment"][18] = W.NEW_BOW
        g.set("equipment", w["equipment"])
        g.fire("PLAYER_EQUIPMENT_CHANGED")
        g.advance(6)
        self.assertTrue(self.steps(g)["t-bow"]["done"])
        self.assertFalse(self.steps(g)["t-all"]["done"])   # no longer wearing the old bow

    def test_captured_window_ticks_the_step_and_clears_the_blindspot(self):
        g = self.game(data_source=data_file())
        self.assertEqual(self.model(g)["blindspots"], ["Open your Leatherworking window once."])
        g.set("tradeSkill", {"profession": "Leatherworking", "recipes": [{"id": 1, "name": "Light Armor Kit"}]})
        g.fire("TRADE_SKILL_LIST_UPDATE")
        self.assertTrue(self.steps(g)["t-rec"]["done"])
        self.assertEqual(self.model(g).get("blindspots") or [], [])

    def test_other_sections(self):
        g = self.game(data_source=data_file())
        m = self.model(g)
        q = m["sections"]["questing"]
        self.assertEqual((q[0]["kind"], q[0]["title"], q[0]["detail"]), ("heading", "Testvale", "In this order."))
        self.assertEqual(q[1]["title"], "Boar Trouble")
        prof = m["sections"]["professions"]
        self.assertEqual(prof[0]["title"], "Leatherworking 50/75")
        self.assertEqual(prof[1]["title"], "Next: Train Journeyman in Testtown.")
        self.assertEqual((prof[1]["source"], prof[1]["caution"]), ("Source: Old wiki: page", "From the original game. Not confirmed for Forever."))
        self.assertEqual(m["sections"]["talents"][0]["title"], "5 points in Marksmanship.")
        self.assertEqual(m["bagsNote"], "Two free slots in the pouch.")

    def test_items_grouped_by_action(self):
        g = self.game(data_source=data_file())
        groups = [(grp["action"], [i["name"] for i in grp["items"]]) for grp in self.model(g)["sections"]["items"]]
        self.assertEqual(groups, [
            ("sell", ["Broken Fang", "Linen Cloth"]),
            ("auction", ["Battleworn Plate Helm"]),
            ("bank", ["Light Leather", "Pattern: Fine Leather Belt"]),
            ("equip", ["Hunting Bow"]),
            ("carry", ["Hearthstone", "Roasted Boar Meat", "Rough Arrow"]),
        ])
        leather = next(i for grp in self.model(g)["sections"]["items"] for i in grp["items"] if i["name"] == "Light Leather")
        self.assertEqual((leather["note"], leather["rule"]), ("For Leatherworking 55+.", False))

    def test_no_plan_shows_rule_advice_only(self):
        g = self.game(data_source=OLD_DATA_FILE)       # a data file from before plans existed
        m = self.model(g)
        self.assertFalse(m["hasPlan"])
        self.assertIn("No plan for Testchar yet", m["headline"])
        self.assertEqual(m["sections"]["items"][0]["action"], "sell")
        self.assertTrue(m["sections"]["items"][0]["items"][0]["rule"])
        self.open(g)
        rows = to_py(g.lua.globals().AICompanionPanel.lastRows)
        self.assertEqual(rows[0]["text"], "No plan for this character yet.")

    def test_plan_for_another_character_is_not_shown(self):
        plan = json.loads(json.dumps(PLAN))
        plan["characters"] = {"Someoneelse": plan["characters"]["Testchar"]}
        g = self.game(data_source=data_file(plan))
        self.assertFalse(self.model(g)["hasPlan"])


class Window(PanelTest):
    def test_opens_and_closes(self):
        g = self.game(data_source=data_file())
        f = self.open(g)
        self.assertTrue(f.shown)
        rows = to_py(f.lastRows)
        self.assertEqual((rows[0]["style"], rows[0]["text"]), ("progress", "3 of 10 done"))
        self.assertEqual(rows[1]["text"], "1. Equip the Hunting Bow")
        self.assertTrue(rows[1]["isNext"])
        self.assertNotIn("sub", rows[1])                     # one line per step until clicked
        self.assertEqual(f.headline.text, LABEL + "Level 20 hunter.")   # first sentence of the full headline
        self.assertTrue(f.footer.text.startswith("Snapshot "))
        self.assertNotIn("Bags", f.footer.text)
        g.slash("/aic panel")
        self.assertFalse(f.shown)

    def test_tabs(self):
        g = self.game(data_source=data_file())
        f = self.open(g)
        for key, first in (("questing", "Testvale"), ("professions", "Leatherworking 50/75"), ("gear", "2 pieces are behind your level, your ranged weapon by 19 levels."),
                           ("talents", "5 points in Marksmanship."), ("items", "Sell to vendor")):
            self.panel(g).select(key)
            self.assertEqual(to_py(f.lastRows)[0]["text"], first, key)

    def test_escape_closes_it(self):
        g = self.game(data_source=data_file())
        self.open(g)
        self.assertIn("AICompanionPanel", to_py(g.lua.globals().UISpecialFrames))

    def test_does_not_open_in_combat(self):
        g = self.game(data_source=data_file())
        g.set("inCombat", True)
        g.slash("/aic panel")
        self.assertTrue(any("opens after combat" in l for l in g.chat()))
        self.assertFalse(self.panel(g).isShown())

    def test_manual_tick_is_remembered_per_character(self):
        g = self.game(data_source=data_file())
        self.open(g)
        g.lua.execute("Mock.lastTicks = nil")
        model, ticks = self.panel(g).currentModel()
        ticks["t-eat"] = True
        self.assertTrue(self.steps(g)["t-eat"]["done"])
        g.slash("/aic save")
        self.assertTrue(self.steps(g)["t-eat"]["done"])
        self.assertTrue(g.disk()["panel"]["ticks"]["Testchar@Testrealm"]["t-eat"])

    def test_tick_box_click(self):
        g = self.game(data_source=data_file())
        f = self.open(g)
        g.lua.execute('''
            for _, fr in ipairs(Mock.frames) do
                if fr.kind == "CheckButton" and fr.shown and fr.enabled ~= false then
                    fr:SetChecked(true); fr.scripts.OnClick(fr); break
                end
            end''')
        self.assertTrue(self.steps(g)["t-eat"]["done"])

    def test_self_ticking_steps_cannot_be_ticked_by_hand(self):
        g = self.game(data_source=data_file())
        self.open(g)
        enabled = g.lua.eval('''(function()
            local n = 0
            for _, fr in ipairs(Mock.frames) do
                if fr.kind == "CheckButton" and fr.shown and fr.enabled ~= false then n = n + 1 end
            end
            return n end)()''')
        self.assertEqual(enabled, 2)   # "Eat before the fight" and the step with an unknown rule

    def test_position_and_size_are_remembered(self):
        g = self.game(data_source=data_file())
        f = self.open(g)
        g.lua.execute('''
            local f = AICompanionPanel
            f:SetSize(1000, 760); f:SetPoint("TOPLEFT", UIParent, "TOPLEFT", 40, -60)
            f.scripts.OnDragStop(f)''')
        g.slash("/aic save")
        f = self.open(g)
        self.assertEqual((f.width, f.height), (1000, 760))
        self.assertEqual(to_py(f.point)[2:], ["TOPLEFT", 40, -60])

    def test_refreshes_while_open(self):
        g = self.game(data_source=data_file())
        f = self.open(g)
        g.set("tradeSkill", {"profession": "Leatherworking", "recipes": [{"id": 1, "name": "Light Armor Kit"}]})
        g.fire("TRADE_SKILL_LIST_UPDATE")
        g.advance(6)
        row = next(r for r in to_py(f.lastRows) if r["text"].startswith("9."))
        self.assertTrue(row["done"])
        g.slash("/aic panel")
        g.advance(30)   # the refresh timer stops with the window


class MinimapButton(PanelTest):
    def button(self, g):
        return g.lua.globals().AICompanionMinimapButton

    def test_click_opens_the_panel(self):
        g = self.game(data_source=data_file())
        b = self.button(g)
        b.scripts.OnClick(b)
        self.assertTrue(self.panel(g).isShown())

    def test_drag_moves_it_around_the_minimap_and_is_remembered(self):
        g = self.game(data_source=data_file())
        b = self.button(g)
        g.lua.execute('''
            local b = AICompanionMinimapButton
            b.scripts.OnDragStart(b)
            Mock.cursorX, Mock.cursorY = 700, 600   -- straight above the minimap centre (700, 500)
            b.scripts.OnUpdate(b)
            b.scripts.OnDragStop(b)''')
        self.assertAlmostEqual(g.db()["panel"]["minimapAngle"], 90)
        self.assertIsNone(b.scripts.OnUpdate)
        g.slash("/aic save")
        p = to_py(self.button(g).point)
        self.assertEqual(p[0], "CENTER")
        self.assertAlmostEqual(p[3], 0, places=6)
        self.assertAlmostEqual(p[4], 75)    # on the edge: minimap radius 70, plus 5

    def test_default_position(self):
        g = self.game(data_source=data_file())
        p = to_py(self.button(g).point)
        self.assertLess(p[3], 0)
        self.assertLess(p[4], 0)   # lower left of the minimap until moved


class AddonMenu(PanelTest):
    def test_registers_when_the_client_has_the_menu(self):
        g = Game(W.world(), data_source=data_file())
        self.games.append(g)
        g.lua_prelude = '''AddonCompartmentFrame = M.widget("Frame", "AddonCompartmentFrame")
            function AddonCompartmentFrame:RegisterAddon(info) Mock.compartment = info end'''
        g.start()
        self.assertEqual(g.db()["panelCompartment"], "registered")
        info = g.M.compartment
        self.assertEqual(info["text"], "AI Companion")
        info["func"]()
        self.assertTrue(self.panel(g).isShown())

    def test_quiet_without_it(self):
        g = self.game(data_source=data_file())
        self.assertEqual(g.db()["panelCompartment"], "not available")

    def test_quiet_if_registration_fails(self):
        g = Game(W.world(), data_source=data_file())
        self.games.append(g)
        g.lua_prelude = '''AddonCompartmentFrame = M.widget("Frame", "AddonCompartmentFrame")
            function AddonCompartmentFrame:RegisterAddon() error("not supported") end'''
        g.start()
        self.assertEqual(g.db()["panelCompartment"], "not available")


class DataFile(PanelTest):
    def test_generator_writes_plans_in_plain_ascii(self):
        plan = json.loads(json.dumps(PLAN))
        plan["characters"]["Testchar"]["headline"] = "Go to Testtown — then “train” | now"
        text = data_file(plan)
        self.assertTrue(all(ord(c) < 128 for c in text))
        g = self.game(data_source=text)
        self.assertEqual(self.model(g)["headline"], 'Go to Testtown ,  then "train" / now')

    def test_example_plan_still_generates(self):
        with open(os.path.join(ROOT, "companion/plans.example.json"), encoding="utf-8") as f:
            text = data_file(json.load(f))
        self.assertIn("AICompanionPlans", text)


class Readability(PanelTest):
    """Issue #6: bigger, larger text, one line per step, nothing clipped or overlapping."""

    def test_default_size_fits_the_do_next_tab(self):
        g = self.game(data_source=data_file())
        f = self.open(g)
        self.assertEqual(f.width, 780)
        self.assertEqual(f.height, 200 + 16 * 28)            # 16 rows in Do next
        g.lua.execute('local f = AICompanionPanel f:SetSize(300, 200) f.scripts.OnDragStop(f)')
        self.assertEqual((g.db()["panel"]["width"], g.db()["panel"]["height"]), (560, 360))

    def test_default_size_limits(self):
        g = self.game(data_source=OLD_DATA_FILE)
        self.assertEqual(self.open(g).height, 360)          # no plan: the minimum
        plan = json.loads(json.dumps(PLAN))
        plan["characters"]["Testchar"]["next"] = [{"id": "s%d" % i, "title": "Step %d" % i} for i in range(60)]
        g = self.game(data_source=data_file(plan))
        self.assertEqual(self.open(g).height, 700)          # long plan: at most 700, then it scrolls

    def test_text_sizes(self):
        g = self.game(data_source=data_file())
        self.open(g)
        fonts = to_py(g.lua.eval('''(function()
            local out = {}
            for _, r in ipairs(Mock.regions) do
                if r.kind == "FontString" and not rawget(r, "fromTemplate") then out[#out + 1] = tostring(r.font) end
            end
            return out end)()'''))
        self.assertTrue(fonts)
        small = [f for f in fonts if "Small" in f or "Tiny" in f]
        self.assertEqual(small, [], "fonts below 12")
        self.assertIn("GameFontHighlightLarge", fonts)    # step titles

    def test_one_line_per_step_and_click_to_expand(self):
        g = self.game(data_source=data_file())
        f = self.open(g)
        rows = to_py(f.lastRows)
        self.assertTrue(all("sub" not in r for r in rows if r.get("check")))
        self.panel(g).expand("t-boar")
        rows = {r["key"]: r for r in to_py(f.lastRows)}
        self.assertEqual(rows["t-boar"]["sub"], "Source: Forever site: page")
        self.assertNotIn("sub", rows["t-bow"])
        self.panel(g).expand("t-bow")                    # only one open at a time
        rows = {r["key"]: r for r in to_py(f.lastRows)}
        self.assertEqual(rows["t-bow"]["sub"], "5.7 DPS.")
        self.assertNotIn("sub", rows["t-boar"])

    def test_clicking_a_row_toggles_it(self):
        g = self.game(data_source=data_file())
        f = self.open(g)
        click_first_step = '''
            local list
            for _, fr in ipairs(Mock.frames) do if fr.kind == "ScrollFrame" then list = fr.scrollChild end end
            for _, fr in ipairs(Mock.frames) do
                if fr.kind == "Button" and fr.parent == list and fr.shown and rawget(fr.title, "text") == "1. Equip the Hunting Bow" then
                    fr.scripts.OnClick(fr) break end
            end'''
        g.lua.execute(click_first_step)
        self.assertEqual(to_py(f.lastRows)[1]["sub"], "5.7 DPS.")
        g.lua.execute(click_first_step)
        self.assertNotIn("sub", to_py(f.lastRows)[1])

    def test_no_tags_in_any_list(self):
        g = self.game(data_source=data_file())
        f = self.open(g)
        for key in ("next", "questing", "professions", "gear", "talents", "items"):
            self.panel(g).select(key)
            self.assertEqual([r for r in to_py(f.lastRows) if "tag" in r], [], key)
        texts = " ".join(t for t in to_py(g.lua.eval('''(function() local o = {}
            for _, r in ipairs(Mock.regions) do if r.kind == "FontString" and rawget(r, "text") then o[#o + 1] = r.text end end
            return o end)()''')) if t)
        for word in ("Original", "Forever", "Judgment", "Unverified"):
            self.assertNotIn(">" + word, texts)
            self.assertNotIn(word + "|r", texts)

    def test_short_headline_wins(self):
        plan = json.loads(json.dumps(PLAN))
        plan["characters"]["Testchar"]["headlineShort"] = "Finish Boar Trouble, then train in Testtown."
        g = self.game(data_source=data_file(plan))
        f = self.open(g)
        self.assertEqual(f.headline.text, LABEL + "Finish Boar Trouble, then train in Testtown.")

    def test_the_headline_says_it_is_your_plan(self):
        """A bare line in the banner read like a stray instruction: it is labelled as the player's plan."""
        g = self.game(data_source=data_file())
        f = self.open(g)
        self.assertTrue(f.headline.text.startswith(LABEL))
        plan = {"characters": {"Otherchar": {"headline": "Someone else's plan."}}}
        g = self.game(data_source=data_file(plan))
        f = self.open(g)
        self.assertIn("No plan for Testchar yet", f.headline.text)
        self.assertNotIn("Your plan", f.headline.text)

    def test_a_finished_plan_does_not_keep_its_old_headline(self):
        """When every Do next step is done, the old headline no longer describes anything on the list."""
        plan = {"characters": {"Testchar": {
            "headlineShort": "Leatherworking at the bank first, then hearth for six hand-ins.",
            "next": [{"id": "a", "title": "Reach level 1", "done": {"level": 1}}]}}}
        g = self.game(data_source=data_file(plan))
        f = self.open(g)
        self.assertNotIn("Leatherworking", f.headline.text)
        self.assertIn("every step", f.headline.text)
        self.assertIn("/aic save", f.headline.text)
        self.assertNotIn("Your plan", f.headline.text)

    def test_headline_never_more_than_two_lines(self):
        g = self.game(data_source=data_file())
        self.open(g)
        self.assertEqual(g.lua.eval("AICompanionPanel.headline.maxLines"), 2)

    def test_bags_and_blindspots_close_the_do_next_tab(self):
        g = self.game(data_source=data_file())
        f = self.open(g)
        texts = [r["text"] for r in to_py(f.lastRows)]
        self.assertEqual(texts[-4:], ["Bags", "Two free slots in the pouch.", "I can't see yet", "Open your Leatherworking window once."])

    def test_long_list_scrolls_with_bar_and_wheel(self):
        plan = json.loads(json.dumps(PLAN))
        plan["characters"]["Testchar"]["next"] = [{"id": "s%d" % i, "title": "Step %d" % i, "tag": "judgment"} for i in range(60)]
        g = self.game(data_source=data_file(plan))
        self.open(g)
        bar = g.lua.eval('''(function() for _, fr in ipairs(Mock.frames) do if fr.kind == "Slider" then return fr end end end)()''')
        sf = g.lua.eval('''(function() for _, fr in ipairs(Mock.frames) do if fr.kind == "ScrollFrame" then return fr end end end)()''')
        self.assertTrue(bar.shown)
        self.assertGreater(bar.max, 0)
        sf.scripts.OnMouseWheel(sf, -1)
        self.assertEqual((bar.value, sf.scrollY), (48, 48))
        sf.scripts.OnMouseWheel(sf, 5)
        self.assertEqual(sf.scrollY, 0)               # never scrolls above the top
        for _ in range(200):
            sf.scripts.OnMouseWheel(sf, -1)
        self.assertEqual(sf.scrollY, bar.max)         # nor past the end

    def test_short_list_has_no_scroll_bar(self):
        g = self.game(data_source=OLD_DATA_FILE)
        self.open(g)
        bar = g.lua.eval('''(function() for _, fr in ipairs(Mock.frames) do if fr.kind == "Slider" then return fr end end end)()''')
        self.assertFalse(bar.shown)

    def test_generator_refuses_a_long_short_headline(self):
        plan = json.loads(json.dumps(PLAN))
        plan["characters"]["Testchar"]["headlineShort"] = "x" * 101
        with self.assertRaises(subprocess.CalledProcessError):
            data_file(plan)


class RoundButton(PanelTest):
    """Issue #7: a round, ringed minimap button with a real icon."""

    def art(self, g):
        return to_py(g.lua.eval("AICompanionMinimapButton.art"))

    def test_ring_mask_icon_and_highlight(self):
        g = self.game(data_source=data_file())
        art = self.art(g)
        self.assertEqual(art["ring"], "Interface\\Minimap\\MiniMap-TrackingBorder")
        self.assertEqual(art["mask"], "Interface\\CharacterFrame\\TempPortraitAlphaMask")
        self.assertEqual(art["icon"], "Interface\\AddOns\\AICompanion\\media\\minimap")   # the AI Companion logo
        b = g.lua.globals().AICompanionMinimapButton
        self.assertEqual(b.highlightTexture, "Interface\\Minimap\\UI-Minimap-ZoomButton-Highlight")
        self.assertEqual((b.width, b.height), (31, 31))

    def test_logo_not_loaded_falls_back_to_the_book(self):
        """A new file is only seen after a full restart; until then the book icon stands in."""
        w = W.world()
        w["missingFiles"] = {"Interface\\AddOns\\AICompanion\\media\\minimap": True}
        g = self.game(w, data_source=data_file())
        self.assertEqual(self.art(g)["icon"], "Interface\\Icons\\INV_Misc_Book_09")

    def test_logo_file_is_one_the_game_can_load(self):
        path = os.path.join(ROOT, "AddOns", "AICompanion", "media", "minimap.tga")
        with open(path, "rb") as f:
            head = f.read(18)
        width, height = head[12] | head[13] << 8, head[14] | head[15] << 8
        self.assertEqual(head[2], 2, "uncompressed true-colour TGA")
        self.assertEqual(head[16], 32, "32 bits per pixel, with transparency")
        self.assertEqual((width, height), (64, 64))
        self.assertEqual(width & (width - 1), 0, "power-of-two size")

    def test_missing_icon_falls_back_to_a_real_one(self):
        w = W.world()
        w["missingFiles"] = {"Interface\\AddOns\\AICompanion\\media\\minimap": True,
                             "Interface\\Icons\\INV_Misc_Book_09": True}
        g = self.game(w, data_source=data_file())
        self.assertEqual(self.art(g)["icon"], "Interface\\Icons\\INV_Misc_Book_11")

    def test_missing_ring_file_uses_the_modern_atlas(self):
        w = W.world()
        w["missingFiles"] = {"Interface\\Minimap\\MiniMap-TrackingBorder": True}
        g = self.game(w, data_source=data_file())
        self.assertEqual(self.art(g)["ring"], "ui-hud-minimap-button")

    def test_tooltip(self):
        g = self.game(data_source=data_file())
        b = g.lua.globals().AICompanionMinimapButton
        b.scripts.OnEnter(b)
        self.assertEqual(to_py(g.lua.globals().GameTooltip.lines), ["AI Companion", "Click: open the plan", "Drag: move this button"])

    def test_pressed_icon_shifts(self):
        g = self.game(data_source=data_file())
        b = g.lua.globals().AICompanionMinimapButton
        b.scripts.OnMouseDown(b)
        self.assertEqual(to_py(b.icon.point), ["CENTER", 1, -1])
        b.scripts.OnMouseUp(b)
        self.assertEqual(to_py(b.icon.point), ["CENTER"])

    def test_sits_above_the_minimap(self):
        g = self.game(data_source=data_file())
        self.assertTrue(g.lua.eval("AICompanionMinimapButton.parent == Minimap"))
        self.assertEqual(g.lua.eval("AICompanionMinimapButton.strata"), "MEDIUM")


class NativeWindow(PanelTest):
    """Issue #12: looks like part of the game."""

    def test_uses_the_clients_window_and_tabs(self):
        g = self.game(data_source=data_file())
        f = self.open(g)
        self.assertEqual(g.db()["panelFrame"], "ButtonFrameTemplate, native tabs")
        self.assertEqual(f.template, "ButtonFrameTemplate")
        self.assertEqual(f.title, "AI Companion \u00b7 Testchar")
        self.assertFalse(f.portraitShown)
        tabs = to_py(g.lua.eval("(function() local o = {} for i, t in ipairs(AICompanionPanel.Tabs) do o[i] = { t.template, t.text } end return o end)()"))
        self.assertEqual([t[0] for t in tabs], ["PanelTabButtonTemplate"] * 6)
        self.assertEqual([t[1] for t in tabs], ["Do next", "Questing", "Professions", "Gear", "Talents", "Items"])
        first = g.lua.eval("AICompanionPanel.Tabs[1].point")
        self.assertEqual((first[1], first[3]), ("TOPLEFT", "BOTTOMLEFT"))   # along the bottom edge
        self.assertTrue(g.lua.eval("AICompanionPanel.Tabs[1].selected"))
        self.panel(g).select("gear")
        self.assertTrue(g.lua.eval("AICompanionPanel.Tabs[4].selected"))
        self.assertFalse(g.lua.eval("AICompanionPanel.Tabs[1].selected"))

    def test_close_button_of_the_window(self):
        g = self.game(data_source=data_file())
        f = self.open(g)
        f.CloseButton.scripts.OnClick(f.CloseButton)
        self.assertFalse(f.shown)

    def test_falls_back_when_the_templates_are_missing(self):
        w = W.world()
        w["noFrameTemplates"] = True
        g = self.game(w, data_source=data_file())
        f = self.open(g)
        self.assertEqual(g.db()["panelFrame"], "plain, plain tabs")
        self.assertTrue(f.shown)
        self.assertEqual(to_py(f.lastRows)[1]["text"], "1. Equip the Hunting Bow")
        self.panel(g).select("items")
        self.assertEqual(to_py(f.lastRows)[0]["text"], "Sell to vendor")

    def test_next_step_stands_out_and_done_steps_recede(self):
        g = self.game(data_source=data_file())
        f = self.open(g)
        rows = to_py(f.lastRows)
        self.assertEqual([r["text"] for r in rows if r.get("isNext")], ["1. Equip the Hunting Bow"])
        styles = [r["style"] for r in rows]
        divider = styles.index("divider")
        self.assertEqual(rows[divider]["text"], "Done")
        self.assertTrue(all(r.get("done") for r in rows[divider + 1:divider + 4]))
        self.assertFalse(any(r.get("done") for r in rows[:divider]))
        shown = to_py(g.lua.eval('''(function() local o = {}
            for _, fr in ipairs(Mock.frames) do
                if fr.kind == "Button" and fr.bg and fr.shown and fr.bg.shown then o[#o + 1] = fr.title.text end
            end return o end)()'''))
        self.assertEqual(shown, ["1. Equip the Hunting Bow"])   # only the next step is highlighted

    def test_headings_are_never_larger_than_step_titles(self):
        g = self.game(data_source=data_file())
        self.open(g)
        fonts = to_py(g.lua.eval('''(function() local o = {}
            for _, fr in ipairs(Mock.frames) do
                if fr.kind == "Button" and fr.title and fr.shown then o[#o + 1] = { fr.title.text, fr.title.font, fr.title.wordWrap } end
            end return o end)()'''))
        by_text = {t: (font, wrap) for t, font, wrap in fonts}
        self.assertEqual(by_text["Bags"][0], "GameFontNormal")
        self.assertEqual(by_text["1. Equip the Hunting Bow"][0], "GameFontHighlightLarge")
        self.assertTrue(by_text["Two free slots in the pouch."][1])     # notes wrap, never cut off
        self.assertNotIn("GameFontNormalHuge", [f for _, f, _ in fonts])

    def row(self, g, text):
        """The row frame showing this title, as a Lua table."""
        return g.lua.eval('''(function(t)
            for _, fr in ipairs(Mock.frames) do
                if fr.kind == "Button" and rawget(fr, "title") and rawget(fr.title, "text") == t and fr.shown then return fr end
            end end)''')(text)

    def test_arrow_on_the_right_turns_down_when_open(self):
        g = self.game(data_source=data_file())
        f = self.open(g)
        r = self.row(g, "6. Leatherworking 60")
        self.assertEqual(r.arrow.texture, "Interface\\ChatFrame\\ChatFrameExpandArrow")
        self.assertEqual(r.arrow.point[1], "TOPRIGHT")
        self.assertEqual(r.arrow.rotation, 0)                       # pointing right: closed
        self.panel(g).expand("t-lw60")
        r = self.row(g, "6. Leatherworking 60")
        self.assertAlmostEqual(r.arrow.rotation, -math.pi / 2)      # pointing down: open
        row = next(x for x in to_py(f.lastRows) if x["key"] == "t-lw60")
        self.assertEqual(row["sub"], "From the original game. Not confirmed for Forever.\nSource: Old wiki: page")

    def test_arrow_falls_back_to_other_real_art(self):
        w = W.world()
        w["missingFiles"] = {"Interface\\ChatFrame\\ChatFrameExpandArrow": True}
        g = self.game(w, data_source=data_file())
        self.open(g)
        self.assertEqual(self.row(g, "6. Leatherworking 60").arrow.texture, "Interface\\Buttons\\UI-SpellbookIcon-NextPage-Up")

    def test_next_label_on_the_first_unfinished_step_only(self):
        g = self.game(data_source=data_file())
        self.open(g)
        shown = to_py(g.lua.eval('''(function() local o = {}
            for _, fr in ipairs(Mock.frames) do
                if fr.kind == "Button" and rawget(fr, "nextTag") and fr.shown and fr.nextTag.shown then o[#o + 1] = { fr.title.text, fr.nextTag.text } end
            end return o end)()'''))
        self.assertEqual(shown, [["1. Equip the Hunting Bow", "Next"]])

    def test_do_next_tab_matches_the_mockup_order(self):
        g = self.game(data_source=data_file())
        f = self.open(g)
        rows = to_py(f.lastRows)
        styles = [r["style"] for r in rows]
        texts = [r["text"] for r in rows]
        self.assertEqual(styles[0], "progress")
        divider = styles.index("divider")
        self.assertTrue(all(st == "step" and not r.get("done") for st, r in zip(styles[1:divider], rows[1:divider])))
        self.assertEqual(texts[divider], "Done")
        done = [r for r in rows[divider + 1:] if r["style"] == "step"]
        self.assertTrue(done and all(r.get("done") for r in done))
        self.assertEqual(texts[-4:], ["Bags", "Two free slots in the pouch.", "I can't see yet", "Open your Leatherworking window once."])

    def test_footer(self):
        g = self.game(data_source=data_file())
        f = self.open(g)
        self.assertRegex(f.footer.text, r"^Snapshot today \d\d:\d\d \u00b7 Plan \w+ \d+$")
        footer = self.panel(g).footer
        self.assertEqual(footer("2026-11-14 17:44:10", "Nov 14", "2026-11-15"), "Snapshot 2026-11-14 17:44 \u00b7 Plan Nov 14")
        self.assertEqual(footer(None, None, "2026-11-15"), "No snapshot yet")


class FitsAtEveryWidth(PanelTest):
    """Owner feedback on #23: tabs never pass the window's edge, and nothing is cut off, at any allowed width."""

    def tabs_right_edge(self, g):
        r = to_py(g.lua.eval('''(function()
            local f = AICompanionPanel
            local first = f.Tabs[1].point
            local x = first[4] or 0
            for i, t in ipairs(f.Tabs) do x = x + (t.width or 0) if i > 1 then x = x + 3 end end
            return { x, f.width } end)()'''))
        return r[0], r[1]

    def at_minimum(self, g):
        g.lua.execute('local f = AICompanionPanel f:SetSize(300, 200) f.scripts.OnSizeChanged(f) f.scripts.OnDragStop(f)')
        self.panel(g).render()

    def test_tabs_fit_at_minimum_width(self):
        g = self.game(data_source=data_file())
        f = self.open(g)
        self.at_minimum(g)
        self.assertEqual(g.db()["panel"]["width"], 560)
        right, width = self.tabs_right_edge(g)
        self.assertLessEqual(right, width - 11)

    def test_tabs_shrink_to_fit_when_their_text_is_large(self):
        w = W.world()
        w["tabCharWidth"] = 14            # a large UI scale or font: natural tabs would be ~730 wide
        g = self.game(w, data_source=data_file())
        self.open(g)
        self.at_minimum(g)
        right, width = self.tabs_right_edge(g)
        self.assertLessEqual(right, width - 11)
        widths = to_py(g.lua.eval("(function() local o = {} for i, t in ipairs(AICompanionPanel.Tabs) do o[i] = t.width end return o end)()"))
        self.assertEqual(len(set(widths)), 1)   # shared evenly

    def test_tabs_get_their_natural_width_when_there_is_room(self):
        g = self.game(data_source=data_file())
        self.open(g)
        widths = to_py(g.lua.eval("(function() local o = {} for i, t in ipairs(AICompanionPanel.Tabs) do o[i] = t.width end return o end)()"))
        self.assertEqual(widths, [len(t) * 7 + 20 for t in ("Do next", "Questing", "Professions", "Gear", "Talents", "Items")])

    def test_fallback_buttons_fit_at_minimum_width(self):
        w = W.world()
        w["noFrameTemplates"] = True
        g = self.game(w, data_source=data_file())
        self.open(g)
        self.at_minimum(g)
        right, width = self.tabs_right_edge(g)
        self.assertLessEqual(right, width - 11)

    def test_size_saved_by_an_older_version_is_brought_within_limits(self):
        g = self.game(data_source=data_file())
        g.lua.execute("AICompanionDB.panel = { width = 300, height = 2400, ticks = {} }")
        f = self.open(g)
        self.assertEqual((f.width, f.height), (560, 1200))
        self.assertEqual((g.db()["panel"]["width"], g.db()["panel"]["height"]), (560, 1200))

    def test_nothing_is_cut_off_at_minimum_width(self):
        g = self.game(data_source=data_file())
        self.open(g)
        self.at_minimum(g)
        rows = to_py(g.lua.eval('''(function() local o = {}
            for _, fr in ipairs(Mock.frames) do
                if fr.kind == "Button" and rawget(fr, "title") and fr.shown then
                    o[#o + 1] = { fr.title.text, fr.title.wordWrap == true, fr.title.width or 0, rawget(fr.title, "maxLines") or 0 }
                end
            end return o end)()'''))
        by_text = {r[0]: r for r in rows}
        note = by_text["Two free slots in the pouch."]
        self.assertTrue(note[1])                        # wraps instead of "..."
        self.assertGreater(note[2], 100)
        self.assertLessEqual(note[2], 560 - 2 * 14)     # inside the window's margins
        self.assertTrue(by_text["Open your Leatherworking window once."][1])
        self.assertEqual([r[0] for r in rows if r[3] == 1], [])   # nothing limited to one line


class KeyBinding(PanelTest):
    """Issue #25: a Key Bindings entry that opens and closes the panel."""

    BINDING = "AICOMPANION_TOGGLE_PANEL"

    def test_key_bindings_screen_entry(self):
        g = self.game(data_source=data_file())
        b = g.M.bindings[self.BINDING]
        self.assertEqual((b.header, b.category), ("AICOMPANION", "ADDONS"))
        self.assertEqual(g.lua.globals().BINDING_HEADER_AICOMPANION, "AI Companion")
        # The game may show no heading above an add-on's binding, so the line itself names the add-on.
        self.assertEqual(g.lua.globals()["BINDING_NAME_" + self.BINDING], "AI Companion: open or close the panel")

    def test_key_opens_and_closes_the_panel(self):
        g = self.game(data_source=data_file())
        g.press_binding(self.BINDING)
        self.assertTrue(self.panel(g).isShown())
        g.press_binding(self.BINDING)
        self.assertFalse(self.panel(g).isShown())

    def test_key_does_not_open_the_panel_in_combat(self):
        g = self.game(data_source=data_file())
        g.set("inCombat", True)
        g.press_binding(self.BINDING)
        self.assertFalse(self.panel(g).isShown())
        self.assertTrue(any("opens after combat" in l for l in g.chat()))

    def test_escape_still_closes_it(self):
        g = self.game(data_source=data_file())
        g.press_binding(self.BINDING)
        self.assertIn("AICompanionPanel", to_py(g.lua.globals().UISpecialFrames))

    def test_loads_cleanly_with_no_key_set(self):
        g = self.game(data_source=data_file())               # tearDown checks for errors and stray globals
        b = g.lua.globals().AICompanionMinimapButton
        b.scripts.OnEnter(b)
        self.assertEqual(to_py(g.lua.globals().GameTooltip.lines)[1], "Click: open the plan")

    def test_tooltip_shows_the_chosen_key(self):
        w = W.world()
        w["bindings"] = {self.BINDING: "SHIFT-P"}
        g = self.game(w, data_source=data_file())
        b = g.lua.globals().AICompanionMinimapButton
        b.scripts.OnEnter(b)
        self.assertEqual(to_py(g.lua.globals().GameTooltip.lines)[1], "Click or press Shift-P: open the plan")


class FeedbackButton(PanelTest):
    """The panel has a way to report a problem or give feedback."""

    def test_feedback_button_opens_the_feedback_window(self):
        g = self.game(data_source=data_file())
        f = self.open(g)
        b = f.feedbackButton
        self.assertEqual(b.text, "Feedback")
        self.assertTrue(g.lua.eval("AICompanionPanel.feedbackButton.parent ~= nil"))
        b.scripts.OnClick(b)
        self.assertTrue(g.lua.globals().AICompanionFeedbackFrame.shown)
        self.assertEqual(g.lua.eval("AICompanionFeedbackFrame.strata"), "FULLSCREEN_DIALOG")   # above the panel
        self.assertEqual(f.strata, "DIALOG")

LONG_NEXT = ("You carry 13 Wool Cloth. The First Aid trainer listed Wool Bandage at 80; "
             "make Heavy Linen Bandage until then, at Testtown 52.1, 47.3, and buy the Expert book at 125.")


class LongLines(PanelTest):
    """A line too long for one row can always be read in full: click opens it, hover shows it."""

    def plan(self):
        import copy
        plan = copy.deepcopy(PLAN)
        c = plan["characters"]["Testchar"]
        c["professions"] = {"First Aid": {"status": "66 of 150.", "next": LONG_NEXT, "tag": "game"}}
        c["next"].append({"id": "t-short", "title": "Hearth home", "tag": "game"})
        c["questing"][0]["steps"].append({"id": "q-short", "title": "Hearth to Testtown", "tag": "game"})
        return plan

    def row(self, g, starts):
        return g.lua.eval('''(function(prefix)
            for _, fr in ipairs(Mock.frames) do
                if fr.kind == "Button" and fr.title and fr.shown and type(rawget(fr.title, "text")) == "string"
                   and rawget(fr.title, "text"):sub(1, #prefix) == prefix then return fr end
            end end)''')(starts)

    def test_long_line_opens_on_click(self):
        g = self.game(data_source=data_file(self.plan()))
        f = self.open(g)
        self.panel(g).select("professions")
        r = self.row(g, "Next: You carry 13 Wool Cloth")
        self.assertTrue(r.arrow.shown, "a cut-off line gets the arrow, so it can be opened")
        self.assertFalse(r.sub.shown)
        r.scripts.OnClick(r)
        r = self.row(g, "Next: You carry 13 Wool Cloth")
        self.assertTrue(r.sub.shown)
        self.assertEqual(r.sub.text, "Next: " + LONG_NEXT)
        r.scripts.OnClick(r)
        self.assertFalse(self.row(g, "Next: You carry 13 Wool Cloth").sub.shown)

    def test_long_line_shows_in_full_on_hover(self):
        g = self.game(data_source=data_file(self.plan()))
        self.open(g)
        self.panel(g).select("professions")
        r = self.row(g, "Next: You carry 13 Wool Cloth")
        r.scripts.OnEnter(r)
        self.assertEqual(to_py(g.lua.globals().GameTooltip.lines)[0], "Next: " + LONG_NEXT)
        r.scripts.OnLeave(r)

    def test_full_text_comes_before_the_details(self):
        plan = self.plan()
        plan["characters"]["Testchar"]["professions"]["First Aid"]["source"] = "fsrc"
        g = self.game(data_source=data_file(plan))
        self.open(g)
        self.panel(g).select("professions")
        r = self.row(g, "Next: You carry 13 Wool Cloth")
        r.scripts.OnClick(r)
        r = self.row(g, "Next: You carry 13 Wool Cloth")
        self.assertEqual(r.sub.text, "Next: " + LONG_NEXT + "\nSource: Forever site: page")

    def test_short_line_without_details_does_not_open(self):
        g = self.game(data_source=data_file(self.plan()))
        self.open(g)
        self.panel(g).select("questing")
        r = self.row(g, "Hearth to Testtown")
        self.assertFalse(r.arrow.shown)
        r.scripts.OnClick(r)
        self.assertFalse(self.row(g, "Hearth to Testtown").sub.shown)

    def test_a_do_next_step_without_details_opens_to_its_do_later_button(self):
        g = self.game(data_source=data_file(self.plan()))
        self.open(g)
        r = self.row(g, "11. Hearth home")
        self.assertTrue(r.arrow.shown)
        r.scripts.OnClick(r)
        r = self.row(g, "11. Hearth home")
        self.assertFalse(r.sub.shown)                              # nothing more to read
        self.assertTrue(r.defer.shown)
        self.assertEqual(r.defer.text, "Do later")


class StepPlaces(PanelTest):
    """Issue #44: a step's place (`where`) shows on its own line when the step is opened."""

    def plan(self, where):
        import copy
        plan = copy.deepcopy(PLAN)
        steps = plan["characters"]["Testchar"]["next"]
        steps.append({"id": "t-inn", "title": "Set your hearth", "tag": "lookup", "where": where})
        return plan

    def test_place_line_when_opened(self):
        g = self.game(data_source=data_file(self.plan(
            {"zone": "Testvale", "x": 42.1, "y": 65.9, "label": "Innkeeper Testa"})))
        f = self.open(g)
        rows = {r["key"]: r for r in to_py(f.lastRows)}
        self.assertTrue(rows["t-inn"]["expandable"])          # a place alone makes a step openable
        self.assertNotIn("sub", rows["t-inn"])
        self.panel(g).expand("t-inn")
        rows = {r["key"]: r for r in to_py(f.lastRows)}
        self.assertEqual(rows["t-inn"]["sub"], "Innkeeper Testa \u2014 Testvale 42.1, 65.9")

    def test_place_without_a_label(self):
        g = self.game(data_source=data_file(self.plan({"zone": "Testvale", "x": 5, "y": 60.26})))
        self.open(g)
        self.panel(g).expand("t-inn")
        rows = {r["key"]: r for r in to_py(g.lua.globals().AICompanionPanel.lastRows)}
        self.assertEqual(rows["t-inn"]["sub"], "Testvale 5.0, 60.3")

    def test_place_line_after_the_detail(self):
        plan = self.plan({"zone": "Testvale", "x": 42.1, "y": 65.9, "label": "Innkeeper Testa"})
        plan["characters"]["Testchar"]["next"][-1]["detail"] = "Talk to the innkeeper."
        g = self.game(data_source=data_file(plan))
        self.open(g)
        self.panel(g).expand("t-inn")
        rows = {r["key"]: r for r in to_py(g.lua.globals().AICompanionPanel.lastRows)}
        self.assertEqual(rows["t-inn"]["sub"], "Talk to the innkeeper.\nInnkeeper Testa \u2014 Testvale 42.1, 65.9")

    def test_steps_without_a_place_are_unchanged(self):
        g = self.game(data_source=data_file())
        f = self.open(g)
        self.panel(g).expand("t-bow")
        self.assertEqual(to_py(f.lastRows)[1]["sub"], "5.7 DPS.")

    def gen(self, where):
        d = tempfile.mkdtemp()
        src, out = os.path.join(d, "plans.json"), os.path.join(d, "AICompanion_Data.lua")
        with open(src, "w", encoding="utf-8") as f:
            json.dump(self.plan(where), f)
        return subprocess.run([sys.executable, os.path.join(ROOT, "companion/gen_data.py"), src, out],
                              capture_output=True, text=True), out

    def test_generator_writes_the_place(self):
        p, out = self.gen({"zone": "Testvale", "x": 42.1, "y": 65.9, "label": "Innkeeper Testa"})
        self.assertEqual(p.returncode, 0, p.stderr)
        with open(out, encoding="utf-8") as f:
            text = f.read()
        self.assertIn('["zone"] = "Testvale"', text)
        self.assertIn('["x"] = 42.1', text)

    def test_generator_refuses_a_bad_place(self):
        bad = [
            {"x": 42.1, "y": 65.9},                                        # no zone
            {"zone": "", "x": 42.1, "y": 65.9},
            {"zone": "Testvale", "x": 142.1, "y": 65.9},                   # off the map
            {"zone": "Testvale", "x": 42.1, "y": -1},
            {"zone": "Testvale", "x": "42.1", "y": 65.9},                  # not a number
            {"zone": "Testvale", "x": 42.1, "y": 65.9, "label": "L" * 49}, # label too long
            "Testvale 42.1, 65.9",                                         # not an object
        ]
        for where in bad:
            p, _ = self.gen(where)
            self.assertNotEqual(p.returncode, 0, where)
            self.assertIn("where", p.stderr, where)
            self.assertIn("t-inn", p.stderr, where)


class SuggestedTalents(PanelTest):
    """Issue #57: the companion suggests a main and second talent tree per character in the plan;
    the generator checks it and the add-on applies it while the player has not chosen."""

    def gen(self, suggestion):
        plan = {"characters": {"Testchar": {"headline": "Plan.", "suggestedTalents": suggestion}}}
        d = tempfile.mkdtemp()
        src, out = os.path.join(d, "plans.json"), os.path.join(d, "AICompanion_Data.lua")
        with open(src, "w", encoding="utf-8") as f:
            json.dump(plan, f)
        p = subprocess.run([sys.executable, os.path.join(ROOT, "companion/gen_data.py"), src, out],
                           capture_output=True, text=True)
        text = open(out, encoding="utf-8").read() if p.returncode == 0 else ""
        return p, text

    def test_the_suggestion_reaches_the_game(self):
        p, text = self.gen({"main": "Survival", "second": "Marksmanship"})
        self.assertEqual(p.returncode, 0, p.stderr)
        g = self.game(data_source=text)
        gl = g.db()["characters"]["Testchar@Testrealm"]["goals"]
        self.assertEqual(gl["talents"], {"main": "Survival", "second": "Marksmanship"})
        self.assertEqual(gl["source"], "companion")

    def test_generator_refuses_a_bad_suggestion(self):
        for bad in ("Survival", {"second": "Survival"}, {"main": ""}, {"main": "S" * 41},
                    {"main": "Survival", "second": "Survival"}, {"main": "Survival", "third": "x"}):
            p, _ = self.gen(bad)
            self.assertNotEqual(p.returncode, 0, bad)
            self.assertIn("suggestedTalents", p.stderr, bad)


class DoLater(PanelTest):
    """A Do next step the player does not feel like doing now goes to a Later group at the bottom
    of the list, with the step saved so the companion knows. One click brings it back."""

    def start(self):
        g = self.game(data_source=data_file())
        f = self.open(g)
        return g, f

    def button(self, g, text):
        return g.lua.eval('''(function(t)
            for _, fr in ipairs(Mock.frames) do
                if fr.kind == "Button" and fr.text == t and fr.shown then return fr end
            end end)''')(text)

    def rows(self, f):
        return [(r["text"], r.get("isNext", False)) for r in to_py(f.lastRows)]

    def later(self, g, source=None):
        return (source or g.db())["characters"]["Testchar@Testrealm"].get("later")

    def put_off(self, g, step):
        self.panel(g).expand(step)
        b = self.button(g, "Do later")
        self.assertIsNotNone(b, "no Do later button on " + step)
        b.scripts.OnClick(b)

    def test_a_step_put_off_moves_to_later(self):
        g, f = self.start()
        self.put_off(g, "t-bow")
        rows = self.rows(f)
        texts = [t for t, _ in rows]
        self.assertNotEqual(texts[1], "1. Equip the Hunting Bow")
        self.assertTrue(rows[1][1], "the next open step is now Next")
        later, done = texts.index("Later"), texts.index("Done")
        self.assertEqual(texts[later + 1], "1. Equip the Hunting Bow")
        self.assertLess(later, done)
        self.assertEqual(texts[0], "3 of 10 done")                 # still part of the plan
        saved = self.later(g)["t-bow"]
        self.assertEqual(saved["title"], "Equip the Hunting Bow")
        self.assertIn("atText", saved)

    def test_the_companion_sees_it_after_save(self):
        g, f = self.start()
        self.put_off(g, "t-boar")
        g.slash("/aic save")
        self.assertIn("t-boar", self.later(g, g.disk()))
        f = self.open(g)
        self.assertIn("Later", [t for t, _ in self.rows(f)])        # still put off after the reload

    def test_bring_it_back(self):
        g, f = self.start()
        self.put_off(g, "t-bow")
        self.panel(g).expand("t-bow")
        self.assertIsNone(self.button(g, "Do later"))
        b = self.button(g, "Do now")
        b.scripts.OnClick(b)
        rows = self.rows(f)
        self.assertEqual(rows[1], ("1. Equip the Hunting Bow", True))
        self.assertNotIn("Later", [t for t, _ in rows])
        self.assertNotIn("t-bow", self.later(g) or {})

    def test_every_open_step_can_be_put_off(self):
        g, f = self.start()
        self.put_off(g, "t-eat")                                    # a step with nothing more to show

    def test_not_for_done_steps_or_other_tabs(self):
        g, f = self.start()
        self.panel(g).expand("t-first")                             # done
        self.assertIsNone(self.button(g, "Do later"))
        self.panel(g).select("questing")
        self.panel(g).expand("q1")
        self.assertIsNone(self.button(g, "Do later"))

    def test_a_step_done_while_put_off_shows_as_done(self):
        g, f = self.start()
        self.put_off(g, "t-eat")
        g.lua.execute('AICompanionDB.panel.ticks["Testchar@Testrealm"]["t-eat"] = true')   # ticked by hand
        self.panel(g).expand(None)
        texts = [t for t, _ in self.rows(f)]
        self.assertNotIn("Later", texts)
        self.assertGreater(texts.index("4. Eat before the fight"), texts.index("Done"))


class PlanMadeElsewhere(PanelTest):
    """The player logged in in Auberdine and the panel spoke of Ironforge: the plan was made when they
    were there. The companion records where (`basedOn`); the panel says when the player has moved."""

    def plan(self, based_on):
        import copy
        plan = copy.deepcopy(PLAN)
        if based_on is not None:
            plan["characters"]["Testchar"]["basedOn"] = based_on
        return plan

    def test_moved_since_the_plan_was_made(self):
        g = self.game(data_source=data_file(self.plan({"zone": "Ironforge", "snapshot": "2026-11-21 15:22:01"})))
        f = self.open(g)
        self.assertTrue(f.headline.text.startswith("|cffffd100Your plan (made in Ironforge):|r "))
        first = to_py(f.lastRows)[0]
        self.assertIn("You are in Testvale now", first["text"])
        self.assertIn("made in Ironforge", first["text"])
        self.assertIn("/aic save", first["text"])

    def test_same_place_says_nothing(self):
        g = self.game(data_source=data_file(self.plan({"zone": "testvale"})))
        f = self.open(g)
        self.assertEqual(f.headline.text, LABEL + "Level 20 hunter.")
        self.assertEqual(to_py(f.lastRows)[0]["text"], "3 of 10 done")

    def test_a_plan_without_a_place_says_nothing(self):
        g = self.game(data_source=data_file(self.plan(None)))
        f = self.open(g)
        self.assertEqual(f.headline.text, LABEL + "Level 20 hunter.")

    def test_walking_back_clears_the_note(self):
        g = self.game(data_source=data_file(self.plan({"zone": "Ironforge"})))
        f = self.open(g)
        g.set("zone", "Ironforge")
        g.fire("ZONE_CHANGED_NEW_AREA")
        g.advance(6)
        self.panel(g).select("next")
        self.assertEqual(f.headline.text, LABEL + "Level 20 hunter.")
        self.assertEqual(to_py(f.lastRows)[0]["text"], "3 of 10 done")

    def test_generator_checks_the_place(self):
        for bad in ("Ironforge", {"zone": ""}, {"zone": "I" * 61}, {"snapshot": "x"}, {"zone": "Ironforge", "x": 1}):
            d = tempfile.mkdtemp()
            src, out = os.path.join(d, "plans.json"), os.path.join(d, "AICompanion_Data.lua")
            with open(src, "w", encoding="utf-8") as fh:
                json.dump(self.plan(bad), fh)
            p = subprocess.run([sys.executable, os.path.join(ROOT, "companion/gen_data.py"), src, out],
                               capture_output=True, text=True)
            self.assertNotEqual(p.returncode, 0, bad)
            self.assertIn("basedOn", p.stderr, bad)


class GearUpgradesFormat(PanelTest):
    """Issue #62: the companion's upgrade options per gear slot, checked by the generator and carried
    into the data add-on. The panel shows them once the owner has approved the mockup."""

    GOOD = {"Ranged": [{"item": "Hunting Bow", "reason": "5.7 DPS against your 1.5; a straight upgrade.",
                        "from": "bags", "how": "In your backpack now.", "tag": "game"},
                       {"item": "Heavy Recurve Bow", "reason": "Better damage for Marksmanship.", "from": "vendor",
                        "how": "Sold by the bowyer.", "cost": "28 silver", "tag": "lookup", "source": "example",
                        "where": {"zone": "Testvale", "x": 40.2, "y": 51.0, "label": "Bowyer"}}],
            "Chest": [{"item": "Guardian Armor", "reason": "Twice your armor.", "from": "crafted",
                       "how": "Leatherworking 175, recipe from the trainer.", "tag": "classic"}]}

    def gen(self, upgrades):
        d = tempfile.mkdtemp()
        src, out = os.path.join(d, "plans.json"), os.path.join(d, "AICompanion_Data.lua")
        with open(src, "w", encoding="utf-8") as fh:
            json.dump({"characters": {"Testchar": {"headline": "Plan.", "upgrades": upgrades}}}, fh)
        p = subprocess.run([sys.executable, os.path.join(ROOT, "companion/gen_data.py"), src, out],
                           capture_output=True, text=True)
        return p, (open(out, encoding="utf-8").read() if p.returncode == 0 else "")

    def test_upgrades_reach_the_data_add_on(self):
        p, text = self.gen(self.GOOD)
        self.assertEqual(p.returncode, 0, p.stderr)
        self.assertIn('["upgrades"]', text)
        self.assertIn('"Heavy Recurve Bow"', text)
        g = self.game(data_source=text)
        plan = to_py(g.lua.eval("AICompanionPlans.characters.Testchar.upgrades"))
        self.assertEqual(plan["Ranged"][1]["where"]["label"], "Bowyer")
        self.open(g)                       # the panel opens with them present

    def test_generator_refuses_a_malformed_upgrade(self):
        one = dict(self.GOOD["Ranged"][0])
        bad = [
            ["not a map"],
            {"Shirt": [one]},                                            # not a gear slot
            {"Ranged": one},                                             # not a list
            {"Ranged": [dict(one, **{"from": "mailbox"})]},              # unknown way to get it
            {"Ranged": [dict(one, item="")]},
            {"Ranged": [dict(one, reason="x" * 161)]},
            {"Ranged": [dict(one, tag="maybe")]},
            {"Ranged": [dict(one, colour="red")]},                       # unknown field
            {"Ranged": [dict(one), dict(one), dict(one), dict(one)]},    # more than three
            {"Ranged": [dict(one, where={"zone": "Testvale", "x": 140, "y": 1})]},
        ]
        for b in bad:
            p, _ = self.gen(b)
            self.assertNotEqual(p.returncode, 0, b)
            self.assertTrue("upgrades" in p.stderr or "where" in p.stderr, (b, p.stderr))


class GearTab(PanelTest):
    """Issue #62: the Gear tab shows the gear check instead of the plan's gear steps: one sentence,
    then one row per slot (broken first) with how far behind and the durability. A slot with the
    companion's upgrades opens on click to list them, each with a Waypoint button when it has a place.
    Warnings stay in the chat; the tab has no warning box."""

    UPGRADES = {"Ranged": [
        {"item": "Heavy Recurve Bow", "reason": "Better damage for Marksmanship.", "from": "vendor",
         "how": "Sold by the bowyer.", "cost": "28 silver", "tag": "lookup",
         "where": {"zone": "Elwynn Forest", "x": 40.2, "y": 51.0, "label": "Bowyer"}},
        {"item": "Old Longbow", "reason": "Free from a quest you have.", "from": "quest",
         "how": "Reward of Boar Trouble.", "tag": "classic"}]}

    def plan(self, upgrades=None):
        import copy
        plan = copy.deepcopy(PLAN)
        if upgrades is not None:
            plan["characters"]["Testchar"]["upgrades"] = upgrades
        return plan

    def rows(self, g):
        self.panel(g).select("gear")
        return to_py(g.lua.globals().AICompanionPanel.lastRows)

    def slot(self, rows, label):
        return next(r for r in rows if r.get("style") == "slot" and r.get("label") == label)

    def test_summary_then_one_row_per_slot(self):
        w = W.world()
        w["durability"] = {5: [0, 60], 18: [40, 40]}
        g = self.game(w, data_source=data_file(self.plan()))
        self.open(g)
        rows = self.rows(g)
        self.assertEqual((rows[0]["style"], rows[0]["text"]),
                         ("lead", "2 pieces are behind your level, your ranged weapon by 19 levels, and 1 piece is broken. "
                                  "Repair first."))
        self.assertTrue(rows[1]["header"])
        slots = [r for r in rows if r.get("style") == "slot" and not r.get("header")]
        self.assertEqual(len(slots), 17)
        chest = slots[0]                                         # broken first
        self.assertEqual((chest["label"], chest["text"], chest["lvl"], chest["dur"]),
                         ("Chest", "Rough Leather Vest", "15 levels behind", "Broken"))
        ranged = self.slot(rows, "Ranged")
        self.assertEqual((ranged["text"], ranged["lvl"], ranged["dur"]), ("Worn Shortbow", "19 levels behind", "100%"))
        self.assertEqual(self.slot(rows, "Head")["text"], "Empty")

    def test_no_warning_box_and_no_gear_steps(self):
        w = W.world()
        w["durability"] = {5: [0, 60]}
        g = self.game(w, data_source=data_file(self.plan()))
        self.open(g)
        texts = [r.get("text") for r in self.rows(g)]
        self.assertNotIn("Ranged: Hunting Bow", texts)          # the plan's gear step
        self.assertFalse(any("Repair first." == t or (t or "").startswith("Broken:") for t in texts))

    def test_shows_without_a_plan(self):
        g = self.game()
        self.open(g)
        rows = self.rows(g)
        self.assertEqual(rows[0]["text"], "2 pieces are behind your level, your ranged weapon by 19 levels.")

    def test_empty_slot_the_bags_can_fill(self):
        w = W.world()
        w["equipment"] = {5: W.VEST}
        g = self.game(w)
        self.open(g)
        r = self.slot(self.rows(g), "Ranged")
        self.assertEqual((r["text"], r["lvl"]), ("Empty \u00b7 Hunting Bow is in your bags", "Equip now"))

    def test_upgrades_open_on_click(self):
        g = self.game(data_source=data_file(self.plan(self.UPGRADES)))
        f = self.open(g)
        rows = self.rows(g)
        ranged = self.slot(rows, "Ranged")
        self.assertEqual(ranged["more"], "2 upgrades")
        self.assertTrue(ranged["expandable"])
        self.assertFalse(any(r.get("style") == "upgrade" for r in rows))
        self.assertFalse(self.slot(rows, "Chest").get("expandable"))
        fr = self.frame_for(g, "Worn Shortbow")
        fr.scripts.OnClick(fr)
        rows = to_py(f.lastRows)
        ups = [r for r in rows if r.get("style") == "upgrade"]
        self.assertEqual([u["text"] for u in ups], ["Heavy Recurve Bow", "Old Longbow"])
        self.assertEqual(ups[0]["sub"], "Vendor \u00b7 28 silver\nBetter damage for Marksmanship.\nSold by the bowyer.\n"
                                        "Bowyer \u2014 Elwynn Forest 40.2, 51.0")
        self.assertEqual(ups[1]["sub"], "Quest reward\nFree from a quest you have.\nReward of Boar Trouble.\n"
                                        "From the original game. Not confirmed for Forever.")
        self.assertIsNotNone(self.waypoint(g))                  # the first one has a place
        fr = self.frame_for(g, "Worn Shortbow")
        fr.scripts.OnClick(fr)                                  # closes again
        self.assertFalse(any(r.get("style") == "upgrade" for r in to_py(f.lastRows)))

    def test_waypoint_of_an_upgrade_sets_the_pin(self):
        w = W.world()
        w["tomtom"] = "ok"
        g = self.game(w, data_source=data_file(self.plan(self.UPGRADES)))
        self.open(g)
        self.rows(g)
        self.panel(g).expand("slot:Ranged")
        b = self.waypoint(g)
        b.scripts.OnClick(b)
        wps = to_py(g.lua.globals().TomTom.waypoints)
        self.assertEqual(wps[0]["title"], "Bowyer")

    def test_off_hand_beside_a_two_handed_weapon(self):
        w = W.world()
        w["items"] = dict(W.ITEMS)
        w["items"][2001] = dict(name="Worn Greataxe", quality=1, type="Weapon", subType="Two-Handed Axes",
                                equipLoc="INVTYPE_2HWEAPON", itemLevel=20, requiredLevel=15, tooltip=["(4.1 damage per second)"])
        w["equipment"] = {16: 2001, 18: W.OLD_BOW, 5: W.VEST}
        g = self.game(w)
        self.open(g)
        self.assertEqual(self.slot(self.rows(g), "Off hand")["text"], "Empty (two-handed weapon)")

    def test_slot_rows_draw_their_columns(self):
        w = W.world()
        w["durability"] = {5: [0, 60], 18: [40, 40]}
        g = self.game(w, data_source=data_file(self.plan(self.UPGRADES)))
        self.open(g)
        self.rows(g)
        fr = self.frame_for(g, "Worn Shortbow")
        self.assertEqual((fr.slotName.text, fr.lvl.text, fr.dur.text, fr.more.text),
                         ("Ranged", "19 levels behind", "100%", "2 upgrades"))
        self.assertTrue(fr.arrow.shown)
        self.assertEqual(fr.title.wordWrap, False)              # one line, cut off with a tooltip when too long
        chest = self.frame_for(g, "Rough Leather Vest")
        self.assertEqual(to_py(chest.dur.color)[:3], [1, 0.36, 0.36])     # broken in red
        self.assertEqual(to_py(chest.title.color)[:3], [1, 1, 1])         # common quality in white
        self.assertFalse(chest.arrow.shown)
        self.assertFalse(chest.more.shown)
        fr.scripts.OnClick(fr)
        up = self.frame_for(g, "Heavy Recurve Bow")
        self.assertGreater(up.title.point[4], fr.title.point[4] - 1)       # indented under the slot's item
        self.assertFalse(up.slotName.shown)
        self.assertTrue(up.sub.shown)
        lead = self.frame_for(g, "2 pieces are behind your level, your ranged weapon by 19 levels, and 1 piece is broken. "
                                 "Repair first.")
        self.assertTrue(lead.title.wordWrap)

    def test_dashboard_gets_the_gear_check_and_upgrades(self):
        """The dashboard's Gear section reads the same gear check and the plan's upgrades."""
        w = W.world()
        w["durability"] = {5: [0, 60]}
        g = self.game(w)
        g.slash("/aic save")
        d = tempfile.mkdtemp()
        sv, plans, out = (os.path.join(d, n) for n in ("AICompanion.lua", "plans.json", "index.html"))
        with open(sv, "w", encoding="utf-8") as fh:
            fh.write(g.saved["AICompanionDB"])
        plan = {"roster": ["Testchar"], "sources": {}, "characters": {"Testchar": {"headline": "Plan.", "upgrades": self.UPGRADES}}}
        with open(plans, "w", encoding="utf-8") as fh:
            json.dump(plan, fh)
        p = subprocess.run([sys.executable, os.path.join(ROOT, "companion/build.py"), sv, plans,
                            os.path.join(ROOT, "companion/template.html"), out], capture_output=True, text=True)
        self.assertEqual(p.returncode, 0, p.stderr)
        page = open(out, encoding="utf-8").read()
        data = json.loads(page.split("const DATA = ", 1)[1].split(";\n", 1)[0])
        c = data["chars"][0]
        self.assertIn("1 piece is broken", c["gear"]["summary"])
        self.assertEqual(c["gear"]["slots"][0]["condition"], "broken")
        self.assertEqual(c["plan"]["upgrades"]["Ranged"][0]["item"], "Heavy Recurve Bow")
        self.assertNotIn("p.gear ?", page)                      # the gear steps are no longer listed

    def frame_for(self, g, text):
        return g.lua.eval('''(function(t)
            for _, fr in ipairs(Mock.frames) do
                if fr.kind == "Button" and rawget(fr, "title") and rawget(fr.title, "text") == t and fr.shown then return fr end
            end end)''')(text)

    def waypoint(self, g):
        return g.lua.eval('''(function()
            for _, fr in ipairs(Mock.frames) do
                if fr.kind == "Button" and fr.text == "Waypoint" and fr.shown then return fr end
            end end)()''')


class WaypointButton(PanelTest):
    """Issue #45: a Waypoint button on an opened step with a place: TomTom's arrow, or the game's own map pin."""

    PLACE = {"zone": "Elwynn Forest", "x": 42.1, "y": 65.9, "label": "Innkeeper Farley"}

    def start(self, place=None, **world):
        import copy
        plan = copy.deepcopy(PLAN)
        plan["characters"]["Testchar"]["next"].append(
            {"id": "t-inn", "title": "Set your hearth", "tag": "lookup", "where": place or self.PLACE})
        w = W.world()
        w.update(world)
        g = self.game(w, data_source=data_file(plan))
        f = self.open(g)
        self.panel(g).expand("t-inn")
        return g, f

    def button(self, g):
        return g.lua.eval('''(function()
            for _, fr in ipairs(Mock.frames) do
                if fr.kind == "Button" and fr.text == "Waypoint" and fr.shown then return fr end
            end end)()''')

    def test_button_only_on_an_opened_step_with_a_place(self):
        g, f = self.start()
        self.assertIsNotNone(self.button(g))
        self.panel(g).expand("t-bow")                     # a step without a place
        self.assertIsNone(self.button(g))
        self.panel(g).expand(None)
        self.assertIsNone(self.button(g))

    def test_tomtom_gets_one_waypoint_with_the_label(self):
        g, f = self.start(tomtom="ok")
        b = self.button(g)
        b.scripts.OnClick(b)
        wps = to_py(g.lua.globals().TomTom.waypoints)
        self.assertEqual(len(wps), 1)
        wp = wps[0]
        self.assertEqual((wp["mapID"], wp["title"], wp["from"]), (1429, "Innkeeper Farley", "AI Companion"))
        self.assertAlmostEqual(wp["x"], 0.421)
        self.assertAlmostEqual(wp["y"], 0.659)
        self.assertIsNone(g.M.userWaypoint)                # TomTom handled it
        self.assertTrue(any("TomTom" in l for l in g.chat()))

    def test_without_tomtom_the_games_own_pin(self):
        g, f = self.start()
        b = self.button(g)
        b.scripts.OnClick(b)
        wp = to_py(g.M.userWaypoint)
        self.assertEqual(wp["mapID"], 1429)
        self.assertAlmostEqual(wp["x"], 0.421)
        self.assertAlmostEqual(wp["y"], 0.659)
        self.assertTrue(g.M.userWaypointTracked)
        self.assertTrue(any("Map pin set" in l for l in g.chat()))

    def test_failing_tomtom_falls_back_to_the_pin(self):
        g, f = self.start(tomtom="fails")
        b = self.button(g)
        b.scripts.OnClick(b)
        self.assertEqual(to_py(g.M.userWaypoint)["mapID"], 1429)

    def test_unknown_zone_says_so_and_sets_nothing(self):
        g, f = self.start(place={"zone": "Nowhere Vale", "x": 10, "y": 20, "label": "Someone"}, tomtom="ok")
        b = self.button(g)
        b.scripts.OnClick(b)
        self.assertEqual(to_py(g.lua.globals().TomTom.waypoints) or [], [])
        self.assertIsNone(g.M.userWaypoint)
        self.assertTrue(any("could not find the map for Nowhere Vale" in l for l in g.chat()))

    def test_zone_name_is_matched_without_case(self):
        g, f = self.start(place={"zone": "elwynn forest", "x": 42.1, "y": 65.9})
        b = self.button(g)
        b.scripts.OnClick(b)
        self.assertEqual(to_py(g.M.userWaypoint)["mapID"], 1429)

    def test_map_that_takes_no_pin(self):
        g, f = self.start(noPinMaps={1429: True})
        b = self.button(g)
        b.scripts.OnClick(b)
        self.assertIsNone(g.M.userWaypoint)
        self.assertTrue(any("does not take a map pin" in l for l in g.chat()))


class GoalsButton(PanelTest):
    """Issue #51: the panel opens the Goals window."""

    def test_goals_button_opens_the_window(self):
        g = self.game(data_source=data_file())
        f = self.open(g)
        b = f.goalsButton
        self.assertEqual(b.text, "Goals")
        b.scripts.OnClick(b)
        self.assertTrue(g.lua.globals().AICompanionGoalsFrame.shown)
        self.assertEqual(g.lua.eval("AICompanionGoalsFrame.strata"), "FULLSCREEN_DIALOG")   # above the panel


class LevelAndGoldRules(PanelTest):
    """Goal steps tick themselves: reach a level, hold an amount of money (copper)."""

    def test_level_and_money_rules(self):
        g = self.game(data_source=data_file())
        c = g.db()["characters"]["Testchar@Testrealm"]["snapshot"]["character"]
        P = self.panel(g)
        f = P.facts(g.lua.eval('AICompanionDB.characters["Testchar@Testrealm"]'))
        rule = lambda k, v: g.lua.table_from({k: v})
        self.assertTrue(P.check(rule("level", c["level"]), f))
        self.assertFalse(P.check(rule("level", c["level"] + 1), f))
        self.assertTrue(P.check(rule("money", c["money"]), f))
        self.assertFalse(P.check(rule("money", c["money"] + 1), f))



class PartlyChecked(PanelTest):
    """Issue #67: after a quick update the plan is only partly checked. The panel says what the quick
    update covered, greys the steps it did not check, and the footer says so too."""

    def plan(self, checked, extra_steps=()):
        import copy
        plan = copy.deepcopy(PLAN)
        if checked is not None:
            plan["characters"]["Testchar"]["checked"] = checked
        plan["characters"]["Testchar"]["next"] += list(extra_steps)
        return plan

    def mark(self, g, covered=("quests", "bags"), full_at="2026-12-15", at=None):
        today = g.lua.eval('date("%Y-%m-%d")')
        m = {"depth": "quick", "covered": list(covered), "at": at or today + " 14:33"}
        if full_at:
            m["fullAt"] = full_at
        return m

    def show(self, checked, extra_steps=()):
        probe = self.game()
        mark = checked(probe)
        g = self.game(data_source=data_file(self.plan(mark, extra_steps)))
        f = self.open(g)
        return g, f, to_py(f.lastRows)

    def row(self, rows, start):
        found = [r for r in rows if r.get("text", "").startswith(start)]
        self.assertEqual(len(found), 1, [r.get("text") for r in rows])
        return found[0]

    def test_banner_says_what_the_quick_update_covered(self):
        g, f, rows = self.show(lambda p: self.mark(p))
        self.assertEqual(rows[0]["text"], "Partly checked. The quick update at 14:33 covered your quests and bags. "
                                          "Gear, professions, talents and goals are from the full update on Dec 15.")
        self.assertEqual(rows[0]["color"], [1, 0.6, 0.2])          # orange, as in the mockup

    def test_steps_it_did_not_check_are_greyed(self):
        g, f, rows = self.show(lambda p: self.mark(p))
        bow = self.row(rows, "1. Equip the Hunting Bow")
        self.assertEqual(bow["text"], "1. Equip the Hunting Bow (gear not checked since Dec 15)")
        self.assertEqual(bow["color"], [0.66, 0.66, 0.66])
        boar = self.row(rows, "2. Finish Boar Trouble")
        self.assertEqual(boar["text"], "2. Finish Boar Trouble")          # quests were covered
        self.assertIsNone(boar.get("color"))
        eat = self.row(rows, "4. Eat before the fight")                    # no area: left as it is
        self.assertIsNone(eat.get("color"))

    def test_a_step_can_name_its_area(self):
        step = {"id": "t-tal", "title": "Spend your talent point", "tag": "judgment", "area": "talents"}
        g, f, rows = self.show(lambda p: self.mark(p), [step])
        r = self.row(rows, "11. Spend your talent point")
        self.assertTrue(r["text"].endswith("(talents not checked since Dec 15)"), r["text"])

    def test_footer_says_partly_checked(self):
        g, f, rows = self.show(lambda p: self.mark(p))
        self.assertTrue(f.footer.text.endswith(", partly checked"), f.footer.text)

    def test_without_an_earlier_full_update(self):
        g, f, rows = self.show(lambda p: self.mark(p, full_at=None))
        self.assertEqual(rows[0]["text"], "Partly checked. The quick update at 14:33 covered your quests and bags. "
                                          "Gear, professions, talents and goals are from an earlier full update.")
        bow = self.row(rows, "1. Equip the Hunting Bow")
        self.assertEqual(bow["text"], "1. Equip the Hunting Bow (gear not checked in the quick update)")

    def test_a_question_only(self):
        g, f, rows = self.show(lambda p: self.mark(p, covered=()))
        self.assertEqual(rows[0]["text"], "Partly checked. The quick update at 14:33 answered your question only. "
                                          "Quests, gear, bags, professions, talents and goals are from the full update on Dec 15.")

    def test_an_older_quick_update_names_its_day(self):
        g, f, rows = self.show(lambda p: self.mark(p, at="2026-12-14 09:05", full_at="2026-12-10"))
        self.assertTrue(rows[0]["text"].startswith("Partly checked. The quick update on Dec 14 covered"), rows[0]["text"])

    def test_a_fully_checked_plan_shows_nothing(self):
        g = self.game(data_source=data_file())
        f = self.open(g)
        rows = to_py(f.lastRows)
        self.assertFalse(any(r.get("text", "").startswith("Partly checked") for r in rows))
        self.assertNotIn("partly checked", f.footer.text)
        self.assertIsNone(self.row(rows, "1. Equip the Hunting Bow").get("color"))

    def gen(self, checked=None, area=None):
        plan = self.plan(checked)
        if area is not None:
            plan["characters"]["Testchar"]["next"][0]["area"] = area
        d = tempfile.mkdtemp()
        src, out = os.path.join(d, "plans.json"), os.path.join(d, "AICompanion_Data.lua")
        with open(src, "w", encoding="utf-8") as fh:
            json.dump(plan, fh)
        return subprocess.run([sys.executable, os.path.join(ROOT, "companion/gen_data.py"), src, out],
                              capture_output=True, text=True)

    def test_generator_checks_the_mark(self):
        good = {"depth": "quick", "covered": ["quests"], "at": "2026-12-16 14:33", "fullAt": "2026-12-15"}
        self.assertEqual(self.gen(good).returncode, 0)
        self.assertEqual(self.gen(dict(good, covered=[])).returncode, 0)
        self.assertEqual(self.gen({k: v for k, v in good.items() if k != "fullAt"}).returncode, 0)
        for bad in ("quick", dict(good, depth="full"), dict(good, covered=["weather"]), dict(good, covered="quests"),
                    {k: v for k, v in good.items() if k != "at"}, dict(good, at="yesterday"),
                    dict(good, fullAt="Dec 15"), dict(good, extra=1)):
            p = self.gen(bad)
            self.assertNotEqual(p.returncode, 0, bad)
            self.assertIn("checked", p.stderr, bad)

    def test_generator_checks_a_step_area(self):
        self.assertEqual(self.gen(area="gear").returncode, 0)
        for bad in ("weather", 3, ""):
            p = self.gen(area=bad)
            self.assertNotEqual(p.returncode, 0, bad)
            self.assertIn("area", p.stderr, bad)


class SettingsButton(PanelTest):
    """Issue #67: the panel's Settings button opens the add-on's settings window."""

    def test_settings_button_opens_the_window(self):
        g = self.game(data_source=data_file())
        f = self.open(g)
        b = f.settingsButton
        self.assertEqual(b.text, "Settings")
        b.scripts.OnClick(b)
        self.assertTrue(g.lua.globals().AICompanionSettingsFrame.shown)
        self.assertEqual(g.lua.eval("AICompanionSettingsFrame.strata"), "FULLSCREEN_DIALOG")
