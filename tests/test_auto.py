"""Automatic companion updates (companion/auto): change detection, the daily budget, the AI run
and the schedulers. A made-up game folder and a stand-in "claude" are used; no AI is called.
Runs on Windows, macOS and Linux (GitHub runs it on all three)."""
import datetime, io, json, os, shutil, subprocess, sys, tempfile, unittest
from contextlib import redirect_stdout

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
AUTO = os.path.join(ROOT, "companion", "auto")
sys.path.insert(0, AUTO)
import core  # noqa: E402

FAKE_CLAUDE = r'''
import json, os, sys
home = os.environ["AIC_AUTO_HOME"]
with open(os.path.join(home, "claude_args.json"), "w") as f:
    json.dump({"args": sys.argv[1:], "cwd": os.getcwd(),
               "marker": os.path.exists(os.path.join(os.getcwd(), ".automation-running"))}, f)
if "--version" in sys.argv:
    print("9.9.9 (stand-in)"); sys.exit(0)
if os.path.exists(os.path.join(home, "claude_fails")):
    print(json.dumps({"is_error": True, "result": "failed", "subtype": "error_during_execution"})); sys.exit(1)
# Issue #65: what the unattended run could see, and what it did to the plan.
extract = os.path.join(os.getcwd(), ".automation-snapshot.json")
seen = json.load(open(extract, encoding="utf-8")) if os.path.exists(extract) else None
with open(os.path.join(home, "claude_saw.json"), "w") as f:
    json.dump(seen, f)
mode_path = os.path.join(home, "claude_mode")
mode = open(mode_path).read() if os.path.exists(mode_path) else "update"
result = "Advice updated. Type /reload."
plan = json.load(open("plans.json"))
if mode == "noop":
    result = "I didn't change plans.json. I couldn't read the snapshot in this unattended run."
elif mode == "reformat":
    json.dump(plan, open("plans.json", "w"), indent=4)
else:
    count_path = os.path.join(home, "claude_count")
    count = int(open(count_path).read()) + 1 if os.path.exists(count_path) else 1
    open(count_path, "w").write(str(count))
    # Issue #67: a proper update reconciles every character the watcher handed over.
    chars = (seen or {}).get("characters") or {"Testchar@Testrealm": {}}
    for key, store in chars.items():
        snap = store.get("snapshot") or {}
        entry = plan["characters"].setdefault(key.split("@")[0], {})
        titles = [] if mode == "skip_quest" else [q["title"] for q in snap.get("quests") or [] if q.get("title")]
        entry["headline"] = "Plan update %d by the stand-in. Quests: %s." % (count, ", ".join(titles) or "none")
        entry["basedOn"] = {"zone": (snap.get("location") or {}).get("zone") or "Somewhere",
                            "snapshot": "long ago" if mode == "stale_basedon" else snap.get("takenAtText")}
        step = {"id": "s-1", "title": "A step", "detail": "Somewhere.", "tag": "game"}
        if mode == "done_step":
            entry["next"] = [dict(step, done={"questDone": "Old Errand"})]
        elif mode == "pickup":
            entry["next"] = [dict(step, done={"all": [{"level": 1}, {"questDone": "Wolf Hunt"}]})]
        elif mode == "step":
            wanted = json.load(open(os.path.join(home, "claude_step.json")))
            loc = snap.get("location") or {}
            for w in wanted:
                if w.get("where") == "HERE":
                    w["where"] = {"zone": loc.get("zone"), "x": loc.get("x"), "y": loc.get("y"), "label": "Here"}
            entry["next"] = [dict(step, id="s-%d" % (n + 1), **w) for n, w in enumerate(wanted)]
        elif mode == "ghost_item":
            entry["items"] = {"Ghost Item": {"action": "carry", "tip": "Keep it."}}
        elif mode == "wanted_item":
            entry["items"] = {"Ghost Item": {"action": "carry", "tip": "Keep it."}}
            entry["next"] = [dict(step, title="Buy the Ghost Item")]
        elif mode == "quest_steps":
            entry["next"] = [dict(step, id="s-1", done={"questDone": "Boar Trouble"}),
                             dict(step, id="s-2", done={"all": [{"questDone": "Old Errand"}, {"questDone": "Boar Trouble"}]}),
                             dict(step, id="s-3", done={"questDone": "Wolf Hunt"}),
                             dict(step, id="s-5", done={"all": [{"level": 30}, {"questDone": "Boar Trouble"}]})]
            entry["questing"] = [{"title": "Testvale", "steps": [dict(step, id="s-4", done={"questDone": "Boar Trouble"})]}]
    json.dump(plan, open("plans.json", "w"))
if mode == "helper":
    open("aic_read_tmp.py", "w").write("print('helper')")
print(json.dumps({"type": "result", "subtype": "success", "is_error": False, "num_turns": 4,
                  "result": result, "total_cost_usd": 0.12,
                  "usage": {"input_tokens": 10, "output_tokens": 500, "cache_read_input_tokens": 90000,
                            "cache_creation_input_tokens": 8000}}))
'''


def snapshot_lua(level=21, zone="Testvale", quests=(("101", "Boar Trouble", False),), talent=0,
                 bank="2026-11-01 10:00:00", free=10, questions=(), goals=None, taken="now",
                 completed=None, others=(), depth=None, later=(), pos=None):
    """completed: titles of finished quests (None: not captured). others: (name, takenAtText) of
    more characters on the realm, each with a small snapshot of its own (issue #67). depth: the
    player's update depth setting ("full" or "quick"), None for not set. later: IDs of steps the
    player put off with Do later. quests: (questID, title, ready to hand in[, objective text]).
    pos: the player's (x, y) on the map, 0 to 100."""
    q = ", ".join('{ questID = %s, title = "%s", complete = %s, readyForTurnIn = %s%s }' % (
        x[0], x[1], "true" if x[2] else "false", "true" if x[2] else "false",
        ', objectiveText = "%s"' % x[3] if len(x) > 3 else "") for x in quests)
    asks = ", ".join('{ character = "Testchar@Testrealm", text = "%s" }' % t for t in questions)
    done = "" if completed is None else "\n      completedQuests = { count = %d, quests = { %s } }," % (
        len(completed), ", ".join('{ id = %d, title = "%s" }' % (900 + n, t) for n, t in enumerate(completed)))
    more = "".join("""
    ["%s@Testrealm"] = { snapshot = { takenAtText = "%s", character = { name = "%s", level = 30 },
      location = { zone = "Otherdale" }, quests = { { questID = 7, title = "%s Errand" } } } },""" % (n, t, n, n)
                   for n, t in others)
    setting = "" if depth is None else '\n  updateDepth = "%s",' % depth
    put_off = "".join('\n    later = { %s },' % ", ".join('["%s"] = { title = "A step", atText = "x" }' % i for i in later)) \
        if later else ""
    return """AICompanionDB = {%s
  questions = { %s },
  characters = {%s ["Testchar@Testrealm"] = {
    bank = { seenAtText = "%s" },%s%s
    snapshot = {
      takenAtText = "%s",%s
      character = { name = "Testchar", level = %d, unspentTalentPoints = %d },
      location = { zone = "%s"%s },
      quests = { %s },
      bags = { { bag = 0, free = %d, slots = 16 } },
      equipment = { { slotName = "Chest", name = "Worn Vest", durability = 50, durabilityMax = 50 } },
      skills = { professions = { { name = "Skinning", rank = 40, max = 75 } } },
    },
  } },
}
""" % (setting, asks, more, bank, goals_lua(goals), put_off, taken, done, level, talent, zone,
       "" if pos is None else ", x = %s, y = %s" % pos, q, free)


def goals_lua(goals):
    """Issue #51: goals as the add-on saves them in characters[...].goals; None for no goals.
    goals: dict with any of talents=(main, second), role, focus=[...], target."""
    if goals is None:
        return ""
    parts = []
    if goals.get("talents"):
        main, second = goals["talents"]
        parts.append(' talents = { main = "%s"%s },' % (main, ', second = "%s"' % second if second else ""))
    if goals.get("role"):
        parts.append(' role = "%s",' % goals["role"])
    if goals.get("focus"):
        parts.append(" focus = { %s }," % ", ".join('"%s"' % f for f in goals["focus"]))
    if goals.get("target"):
        parts.append(' target = "%s",' % goals["target"])
    if goals.get("old_main"):                                   # what 0.15.0 saved: the class name
        parts.append(' main = { name = "%s" },' % goals["old_main"])
    if goals.get("source"):                                     # issue #57: default, companion or player
        parts.append(' source = "%s",' % goals["source"])
    return "\n    goals = {%s setAtText = \"now\" }," % "".join(parts)



class AutoTest(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.mkdtemp()
        self.home = os.path.join(self.tmp, "home")
        self.game = os.path.join(self.tmp, "World of Warcraft", "_forever_")
        self.sv_dir = os.path.join(self.game, "WTF", "Account", "TESTACCOUNT", "SavedVariables")
        os.makedirs(self.sv_dir)
        os.makedirs(os.path.join(self.game, "Interface", "AddOns", "AICompanion_Data"))
        self.companion = os.path.join(self.tmp, "My Companion")
        os.makedirs(self.companion)
        with open(os.path.join(self.companion, "plans.json"), "w") as f:
            json.dump({"characters": {}}, f)
        self.fake = os.path.join(self.tmp, "fake_claude.py")
        with open(self.fake, "w") as f:
            f.write(FAKE_CLAUDE)
        os.makedirs(self.home)
        with open(os.path.join(self.home, "config.json"), "w") as f:
            json.dump({"game_dir": self.game, "companion_dir": self.companion, "debounce_seconds": 0,
                       "max_runs_per_day": 3, "min_gap_hours": 2,           # fixed here, whatever the defaults
                       "claude_cmd": [sys.executable, self.fake], "python": sys.executable}, f)
        self.env = os.environ.get("AIC_AUTO_HOME")
        os.environ["AIC_AUTO_HOME"] = self.home
        self.t = 1_700_000_000
        self.write()

    def tearDown(self):
        if self.env is None:
            os.environ.pop("AIC_AUTO_HOME", None)
        else:
            os.environ["AIC_AUTO_HOME"] = self.env
        shutil.rmtree(self.tmp, ignore_errors=True)

    def write(self, **kw):
        """Write the snapshot file as the game would, with a newer timestamp each time."""
        p = os.path.join(self.sv_dir, "AICompanion.lua")
        with open(p, "w", encoding="utf-8") as f:
            f.write(snapshot_lua(**kw))
        self.t += 600
        os.utime(p, (self.t, self.t))

    def cfg(self):
        return core.Config()

    def decide(self, mode="now"):
        buf = io.StringIO()
        with redirect_stdout(buf):
            core.decide(self.cfg(), mode, out=print)
        return buf.getvalue()

    def store(self):
        return core.Store(self.cfg())

    def mode(self, name):
        with open(os.path.join(self.home, "claude_mode"), "w") as f:
            f.write(name)

    def claude_args(self):
        p = os.path.join(self.home, "claude_args.json")
        if not os.path.exists(p):
            return None
        with open(p) as f:
            return json.load(f)


class GoalChanges(AutoTest):
    """Issue #51: a new or changed goal is a real change; the notification names it."""

    HEAL = {"talents": ("Holy", "Shadow"), "role": "Healer", "focus": ["First mount", "Dungeons"]}

    def test_setting_goals_starts_a_run(self):
        self.decide()
        self.write(goals=self.HEAL)
        self.decide()
        runs = self.store().runs()
        self.assertEqual([r["kinds"] for r in runs], [["goals"]])
        prompt = self.claude_args()["args"][self.claude_args()["args"].index("-p") + 1]
        self.assertIn("Testchar set goals: talents Holy, second Shadow; role Healer; "
                      "working towards First mount, Dungeons", prompt)

    def test_changing_goals(self):
        self.write(goals=self.HEAL)
        self.decide()
        self.write(goals={"talents": ("Shadow", None), "role": "Damage", "focus": ["Level up"], "target": "60 by Friday"})
        self.assertIn("[goals] Testchar changed goals to: talents Shadow; role Damage; working towards Level up; "
                      "your goal: 60 by Friday (was: talents Holy, second Shadow; role Healer; working towards "
                      "First mount, Dungeons)", self.decide("dry"))

    def test_clearing_goals(self):
        self.write(goals=self.HEAL)
        self.decide()
        self.write(goals={})
        self.assertIn("[goals] Testchar cleared their goals", self.decide("dry"))

    def test_unchanged_goals_start_nothing(self):
        self.write(goals=self.HEAL)
        self.decide()
        self.write(goals=self.HEAL)
        self.decide()
        self.assertEqual(self.store().runs(), [])

    def test_a_state_from_before_goals_does_not_spend_a_run(self):
        """An older saved state has no goals at all: the first look at them is a baseline (rule 12)."""
        old = core.summarize("Testchar@Testrealm", {"snapshot": {}}, {}, core.Config())
        old.pop("aims", None)
        new = dict(old, aims="role Healer")
        self.assertEqual(core.changes(old, new, set(), core.Config()), [])

    def test_the_first_versions_class_name_is_no_goal(self):
        """0.15.0 saved the class name as a direction; it reads as no goal and starts nothing."""
        self.write(goals={"old_main": "Priest"})
        self.decide()
        self.write(goals={"old_main": "Priest"})
        self.decide()
        self.assertEqual(self.store().runs(), [])
        s = core.summarize("Testchar@Testrealm", {"goals": {"main": {"name": "Priest"}}}, {}, core.Config())
        self.assertEqual(s["aims"], "")

    def gear_summary(self, *pieces):
        eq = [{"slotName": slot, "name": name, "durability": cur, "durabilityMax": 50} for slot, name, cur in pieces]
        return core.summarize("Testchar@Testrealm", {"snapshot": {"character": {"level": 20}, "equipment": eq}}, {},
                              core.Config())

    def test_a_piece_that_breaks_is_a_change(self):
        """Issue #62: a piece reaching 0 durability changes the advice, even after it was already low."""
        low = self.gear_summary(("Chest", "Worn Vest", 10), ("Ranged", "Worn Shortbow", 40))
        broken = self.gear_summary(("Chest", "Worn Vest", 0), ("Ranged", "Worn Shortbow", 40))
        self.assertEqual(core.changes(low, broken, set(), core.Config()),
                         [("broken", "Testchar's Chest is broken (0 durability)")])
        fine = self.gear_summary(("Chest", "Worn Vest", 50), ("Ranged", "Worn Shortbow", 40))
        self.assertEqual(core.changes(fine, broken, set(), core.Config()),
                         [("broken", "Testchar's Chest is broken (0 durability)")])

    def test_a_slot_left_empty_is_a_change(self):
        both = self.gear_summary(("Chest", "Worn Vest", 50), ("Ranged", "Worn Shortbow", 40))
        one = self.gear_summary(("Chest", "Worn Vest", 50))
        self.assertEqual(core.changes(both, one, set(), core.Config()),
                         [("gear_empty", "Testchar's Ranged slot is now empty")])
        self.assertNotIn("gear_empty", core.QUIET)
        self.assertNotIn("broken", core.QUIET)

    def test_a_state_from_before_the_broken_list_is_a_baseline(self):
        broken = self.gear_summary(("Chest", "Worn Vest", 0))
        old = dict(broken)
        old.pop("broken")
        self.assertEqual(core.changes(old, broken, set(), core.Config()), [])

    def test_putting_a_step_off_starts_nothing(self):
        """"Do later" changes only the order on the panel, which already shows it; no run is paid for it."""
        store = {"snapshot": {"character": {"level": 20}}}
        before = core.summarize("Testchar@Testrealm", store, {}, core.Config())
        store["later"] = {"t-lw": {"title": "Leatherworking 50", "atText": "now"}}
        after = core.summarize("Testchar@Testrealm", store, {}, core.Config())
        self.assertEqual(core.changes(before, after, set(), core.Config()), [])

    def test_a_suggested_tree_starts_nothing(self):
        """Issue #57: the add-on's own default and the companion's suggestion are not the player's
        goals. Applying them must not start a run, or each suggestion would pay for the next."""
        self.decide()
        self.write(goals={"talents": ("Holy", None), "source": "default"})
        self.decide()
        self.write(goals={"talents": ("Holy", "Shadow"), "source": "companion"})
        self.decide()
        self.assertEqual(self.store().runs(), [])

    def test_the_player_choosing_starts_a_run(self):
        self.write(goals={"talents": ("Holy", None), "source": "default"})
        self.decide()
        self.write(goals={"talents": ("Holy", None), "source": "player"})
        self.assertIn("[goals] Testchar set goals: talents Holy", self.decide("dry"))

    def test_notification_names_the_change(self):
        with open(os.path.join(self.companion, "plans.json"), "w") as f:
            json.dump({"characters": {"Testchar": {"headline": "Old plan."}}}, f)
        self.write(goals={"talents": ("Holy", None)})
        self.decide()
        self.write(goals={"talents": ("Shadow", None)})
        notes = []
        buf = io.StringIO()
        with redirect_stdout(buf):
            core.decide(self.cfg(), "now", notify=lambda *a: notes.append(a), out=print)
        self.assertTrue(notes, buf.getvalue())
        self.assertIn("Testchar changed goals to: talents Shadow (was: talents Holy): advice updated for the new goals.",
                      notes[0][1])


class UnattendedRun(AutoTest):
    """Issue #65: on Windows without Git for Windows the AI has no Bash tool, so it could not run
    Python to read the save; the run changed nothing and was still reported as an update."""

    def trigger(self, mode="update"):
        self.mode(mode)
        self.decide()
        self.write(level=22)
        notes = []
        core.decide(self.cfg(), "now", notify=lambda *a: notes.append(a), out=lambda *a: None)
        return notes

    def saw(self):
        with open(os.path.join(self.home, "claude_saw.json")) as f:
            return json.load(f)

    def test_the_watcher_reads_the_save_for_the_ai(self):
        self.trigger()
        seen = self.saw()
        self.assertIsNotNone(seen, "the snapshot is handed over as JSON beside the plan")
        char = seen["characters"]["Testchar@Testrealm"]
        self.assertEqual(char["snapshot"]["character"]["level"], 22)
        self.assertEqual(char["snapshot"]["quests"][0]["title"], "Boar Trouble", "Lua lists become JSON lists")
        self.assertFalse(os.path.exists(os.path.join(self.companion, ".automation-snapshot.json")),
                         "and removed after the run")

    def test_the_ai_needs_no_shell_or_python(self):
        self.trigger()
        args = self.claude_args()["args"]
        allowed = args[args.index("--allowedTools") + 1:]
        self.assertFalse([a for a in allowed if a.startswith("Bash")], allowed)
        prompt = args[args.index("-p") + 1]
        self.assertIn(".automation-snapshot.json", prompt)
        self.assertNotIn("lupa", prompt)
        self.assertIn("Do not run programs", prompt)

    def prompt(self):
        args = self.claude_args()["args"]
        return args[args.index("-p") + 1]

    def inline(self):
        """The part of the save the watcher put in the prompt, as data."""
        text = self.prompt()
        start = text.index("```json\n") + len("```json\n")
        return json.loads(text[start:text.index("\n```", start)])

    def test_what_the_changes_need_is_in_the_prompt(self):
        """The owner's choice on #65: the changed parts go into the prompt itself, so the AI
        need not search for them (that search cost 9 turns and $0.47 on the first Windows run)."""
        self.trigger()
        char = self.inline()["Testchar@Testrealm"]
        self.assertEqual(char["snapshot"]["character"]["level"], 22)
        self.assertEqual(char["snapshot"]["quests"][0]["title"], "Boar Trouble")
        self.assertEqual(char["snapshot"]["location"]["zone"], "Testvale")
        # Issue #67: every update reconciles the whole character, so the bags and gear come too.
        self.assertEqual(char["snapshot"]["bags"][0]["free"], 10)
        self.assertEqual(char["snapshot"]["equipment"][0]["name"], "Worn Vest")
        self.assertEqual(char["snapshot"]["skills"]["professions"][0]["name"], "Skinning")
        self.assertNotIn("bank", char, "the bank only comes with a bank change")

    def test_each_kind_of_change_brings_its_own_part(self):
        self.decide()
        self.write(bank="2026-11-02 10:00:00", free=2, questions=("What should I craft?",))
        self.decide()
        data = self.inline()
        char = data["Testchar@Testrealm"]
        self.assertIn("bank", char)
        self.assertEqual(char["snapshot"]["bags"][0]["free"], 2)
        self.assertEqual(data["questions"][0]["text"], "What should I craft?")

    def test_a_very_large_part_stays_in_the_file(self):
        original = core.PROMPT_SAVE_LIMIT
        core.PROMPT_SAVE_LIMIT = 50
        try:
            self.trigger()
        finally:
            core.PROMPT_SAVE_LIMIT = original
        self.assertNotIn("```json", self.prompt())
        self.assertIn("too large to include here", self.prompt())
        self.assertIsNotNone(self.saw())

    def test_dry_run_shows_the_same_prompt(self):
        self.decide()
        self.write(level=22)
        out = self.decide("dry")
        self.assertIn("```json", out)
        self.assertIn('"level":22', out)

    def test_a_run_that_changes_nothing_is_not_an_update(self):
        with open(self.cfg().plans, "rb") as f:
            before = f.read()
        notes = self.trigger("noop")
        rec = self.store().runs()[-1]
        self.assertFalse(rec["ok"])
        self.assertEqual(rec["outcome"], "no change")
        self.assertFalse(os.path.exists(self.cfg().data_lua), "nothing published")
        with open(self.cfg().plans, "rb") as f:
            self.assertEqual(f.read(), before)
        self.assertEqual(len(notes), 1)
        self.assertTrue(notes[0][1].startswith("No update: the AI did not change your plan."), notes[0][1])
        self.assertIn("couldn't read the snapshot", notes[0][1])
        pending = self.store().load("pending.json", [])
        self.assertEqual([c["kind"] for c in pending], ["level_up"], "the change is not lost")
        with open(os.path.join(self.cfg().log_dir, "gatekeeper.log")) as f:
            log = f.read()
        self.assertIn("couldn't read the snapshot", log)
        self.assertIn("AI run made no plan change", log)

    def test_unchanged_changes_wait_for_a_new_one(self):
        """The same changes are not paid for again until something new happens; then they go along."""
        self.config_update(min_gap_hours=0)
        self.trigger("noop")
        self.mode("update")
        self.decide()
        self.write(level=22)                            # saved again, nothing new
        self.decide()
        self.assertEqual(len(self.store().runs()), 1)
        self.write(level=23)
        self.decide()
        self.assertEqual(len(self.store().runs()), 2)
        prompt = self.claude_args()["args"][self.claude_args()["args"].index("-p") + 1]
        self.assertIn("reached level 22", prompt)
        self.assertIn("reached level 23", prompt)
        self.assertEqual(self.store().load("pending.json", None), [])
        self.assertTrue(os.path.exists(self.cfg().data_lua))

    def test_a_reformatted_but_identical_plan_is_no_change(self):
        self.trigger("reformat")
        self.assertEqual(self.store().runs()[-1]["outcome"], "no change")
        self.assertFalse(os.path.exists(self.cfg().data_lua))

    def test_files_the_run_leaves_behind_are_removed(self):
        mine = os.path.join(self.companion, "my notes.txt")
        with open(mine, "w") as f:
            f.write("the player's own file")
        self.trigger("helper")
        self.assertFalse(os.path.exists(os.path.join(self.companion, "aic_read_tmp.py")))
        self.assertTrue(os.path.exists(mine), "files that were there before stay")
        self.assertEqual(self.store().runs()[-1]["removed_files"], ["aic_read_tmp.py"])
        self.assertTrue(os.path.exists(self.cfg().data_lua), "the plan update itself still goes out")

    def config_update(self, **values):
        p = os.path.join(self.home, "config.json")
        with open(p) as f:
            config = json.load(f)
        config.update(values)
        with open(p, "w") as f:
            json.dump(config, f)


class Reconciliation(AutoTest):
    """Issue #67: every automatic update brings the whole character plan up to date with the
    newest save, and the watcher refuses to publish a plan that visibly did not."""

    def plan(self, characters):
        with open(self.cfg().plans, "w") as f:
            json.dump({"characters": characters}, f)

    def run_once(self, mode="update", **snapshot):
        """A baseline, then a level-up with the given snapshot; returns the notifications."""
        self.mode(mode)
        self.write(**snapshot)
        self.decide()
        self.write(level=22, **snapshot)
        notes = []
        core.decide(self.cfg(), "now", notify=lambda *a: notes.append(a), out=lambda *a: None)
        return notes

    def prompt(self):
        args = self.claude_args()["args"]
        return args[args.index("-p") + 1]

    def saw(self):
        with open(os.path.join(self.home, "claude_saw.json")) as f:
            return json.load(f)

    def read_plan(self):
        with open(self.cfg().plans) as f:
            return json.load(f)

    def assert_refused(self, notes, *words):
        rec = self.store().runs()[-1]
        self.assertFalse(rec["ok"])
        self.assertEqual(rec["outcome"], "refused")
        self.assertFalse(os.path.exists(self.cfg().data_lua), "nothing published")
        self.assertEqual(self.read_plan(), {"characters": {}}, "the plan is put back as it was")
        self.assertTrue(os.path.exists(os.path.join(self.cfg().log_dir, "rejected_plan.json")),
                        "the refused plan is kept for a look")
        self.assertEqual(len(notes), 1)
        self.assertTrue(notes[0][1].startswith("Not published:"), notes[0][1])
        for w in words:
            self.assertIn(w, notes[0][1])
        pending = self.store().load("pending.json", [])
        self.assertEqual([c["kind"] for c in pending], ["level_up"], "the change is not lost")
        self.assertTrue(all(c.get("tried") for c in pending), "and not paid for again until a new change")

    def test_the_prompt_asks_for_a_full_reconciliation(self):
        self.run_once()
        prompt = self.prompt()
        self.assertNotIn("Update only the affected parts", prompt)
        self.assertIn("Bring each of these characters fully up to date", prompt)
        self.assertIn("Testchar@Testrealm", prompt)
        self.assertIn("every active quest", prompt)
        self.assertIn("basedOn", prompt)
        self.assertIn("unverified", prompt, "facts not in the save and not looked up are unverified")

    def test_a_careful_update_is_published(self):
        notes = self.run_once()
        self.assertTrue(self.store().runs()[-1]["ok"])
        self.assertTrue(os.path.exists(self.cfg().data_lua))
        self.assertEqual(self.read_plan()["characters"]["Testchar"]["basedOn"]["snapshot"], "now")
        self.assertNotIn("Check", notes[0][1])

    def test_a_plan_that_leaves_out_an_active_quest_is_refused(self):
        self.assert_refused(self.run_once("skip_quest"), "Boar Trouble")

    def test_a_plan_not_based_on_the_newest_save_is_refused(self):
        self.assert_refused(self.run_once("stale_basedon"), "basedOn")

    def test_a_step_for_a_quest_already_done_is_removed(self):
        """The watcher tidies it itself rather than paying for another run (issue #67)."""
        notes = self.run_once("done_step", completed=["Old Errand"])
        self.assertTrue(self.store().runs()[-1]["ok"])
        self.assertTrue(os.path.exists(self.cfg().data_lua))
        self.assertNotIn("next", self.read_plan()["characters"]["Testchar"])
        self.assertIn("Tidied: 1 old quest step", notes[0][1])

    def test_a_put_off_step_for_a_quest_already_done_is_refused(self):
        """A Do later step is the player's: the watcher does not remove it, and the AI should have."""
        self.assert_refused(self.run_once("done_step", completed=["Old Errand"], later=["s-1"]), "Old Errand")

    def test_without_the_completed_list_a_quest_step_is_only_noted(self):
        notes = self.run_once("done_step")
        self.assertTrue(self.store().runs()[-1]["ok"])
        self.assertIn("Old Errand", notes[0][1])

    def test_a_quest_step_neither_active_nor_done_is_only_noted(self):
        """It may be a quest to pick up: worth a look, not a refusal."""
        notes = self.run_once("pickup", completed=["Old Errand"])
        self.assertTrue(self.store().runs()[-1]["ok"])
        self.assertTrue(os.path.exists(self.cfg().data_lua))
        self.assertIn("Check:", notes[0][1])
        self.assertIn("Wolf Hunt", notes[0][1])

    def test_an_item_note_for_an_item_not_owned_is_removed(self):
        notes = self.run_once("ghost_item")
        self.assertTrue(self.store().runs()[-1]["ok"])
        self.assertNotIn("items", self.read_plan()["characters"]["Testchar"])
        self.assertIn("1 item note", notes[0][1])
        self.assertNotIn("Check:", notes[0][1])

    def test_an_item_the_plan_still_wants_keeps_its_note(self):
        """A step asks for it: the note may be for buying it, so it stays and is only noted."""
        notes = self.run_once("wanted_item")
        self.assertTrue(self.store().runs()[-1]["ok"])
        self.assertIn("Ghost Item", self.read_plan()["characters"]["Testchar"]["items"])
        self.assertIn("Check:", notes[0][1])
        self.assertNotIn("Tidied", notes[0][1])

    def test_steps_for_finished_or_dropped_quests_are_removed(self):
        """Issue #67: the watcher, not the AI, removes steps that wait only for quests the player
        no longer has: finished (in the completed list) or gone from the quest log."""
        self.mode("quest_steps")
        self.write()
        self.decide()
        self.write(level=22, quests=(), completed=["Old Errand"])
        notes = []
        core.decide(self.cfg(), "now", notify=lambda *a: notes.append(a), out=lambda *a: None)
        self.assertTrue(self.store().runs()[-1]["ok"])
        plan = self.read_plan()["characters"]["Testchar"]
        self.assertEqual([s["id"] for s in plan["next"]], ["s-3", "s-5"],
                         "a quest never seen may be one to pick up; a step that waits for more stays")
        self.assertNotIn("questing", plan, "a group with no steps left goes too")
        self.assertIn("Tidied: 3 old quest steps", notes[0][1])
        self.assertIn("Wolf Hunt", notes[0][1])
        self.assertEqual(self.store().runs()[-1]["tidied"], {"steps": 3, "items": 0})

    def test_a_put_off_step_is_not_tidied(self):
        self.mode("quest_steps")
        self.write(later=["s-1"])
        self.decide()
        self.write(level=22, quests=(), completed=["Old Errand"], later=["s-1"])
        core.decide(self.cfg(), "now", notify=lambda *a: None, out=lambda *a: None)
        self.assertTrue(self.store().runs()[-1]["ok"])
        self.assertIn("s-1", [s["id"] for s in self.read_plan()["characters"]["Testchar"]["next"]])

    # A real run told the player to "talk to the quest giver" for a delivery quest already in the
    # log and ready to hand in, at the player's own position (issue #67, 18 Dec).
    DELIVERY = (("102", "Into the Hills", True, "Travel to Bram on the border."),)

    def run_with_steps(self, steps, **snapshot):
        with open(os.path.join(self.home, "claude_step.json"), "w") as f:
            json.dump(steps, f)
        return self.run_once("step", **snapshot)

    def test_the_prompt_lists_each_quest_with_its_state(self):
        self.run_with_steps([{"title": "Hand in Into the Hills to Bram"}], quests=self.DELIVERY + (
            ("103", "Wolf Hunt", False, "Kill 8 wolves."),), completed=["Into the Hills", "Old Errand"])
        prompt = self.prompt()
        self.assertIn('Quest 102 "Into the Hills": in your log, ready to hand in. Objective: Travel to Bram on the border.',
                      prompt)
        self.assertIn('Quest 103 "Wolf Hunt": in your log, not finished. Objective: Kill 8 wolves.', prompt)
        self.assertIn('quest 900 with the same title is already done', prompt, "same titles told apart by quest ID")
        self.assertNotIn("Old Errand", prompt.split("Do this:")[1].split("Treat snapshots")[0],
                         "only finished quests that share a title with one in the log")
        self.assertIn("never a step to pick it up", prompt)
        self.assertIn("the step is the hand-in", prompt)
        self.assertIn("the player's own position", prompt)

    def test_a_step_to_pick_up_a_quest_already_in_the_log_is_refused(self):
        notes = self.run_with_steps([
            {"title": "Into the Hills is a level 27 quest from here",
             "detail": "No objective in your log yet, so talk to the quest giver and read what it asks.",
             "done": {"questDone": "Into the Hills"}},
            {"title": "Hand in Into the Hills to Bram", "done": {"questDone": "Into the Hills"}}],
            quests=self.DELIVERY, completed=["Into the Hills"])
        self.assert_refused(notes, "Into the Hills", "already in the quest log")

    def test_a_quest_ready_to_hand_in_needs_a_hand_in_step(self):
        notes = self.run_with_steps([{"title": "Into the Hills: look around", "done": {"questDone": "Into the Hills"}}],
                                    quests=self.DELIVERY)
        self.assert_refused(notes, "Into the Hills", "ready to hand in")

    def test_a_hand_in_step_for_a_ready_quest_is_published(self):
        notes = self.run_with_steps([{"title": "Hand in Into the Hills to Bram, Hillside 30.1, 40.2",
                                      "done": {"questDone": "Into the Hills"}}],
                                    quests=self.DELIVERY, completed=["Into the Hills"])
        self.assertTrue(self.store().runs()[-1]["ok"], notes)
        self.assertNotIn("Check:", notes[0][1])

    def test_picking_up_another_quest_beside_one_in_the_log_is_fine(self):
        notes = self.run_with_steps([{"title": "Hand in Into the Hills, then pick up Wolf Hunt from Bram",
                                      "done": {"questDone": "Into the Hills"}}], quests=self.DELIVERY)
        self.assertTrue(self.store().runs()[-1]["ok"], notes)

    def test_a_quest_step_at_the_players_own_position_is_noted(self):
        notes = self.run_with_steps([{"title": "Hand in Into the Hills to Bram", "where": "HERE",
                                      "done": {"questDone": "Into the Hills"}}],
                                    quests=self.DELIVERY, pos=(41.2, 60.5))
        self.assertTrue(self.store().runs()[-1]["ok"])
        self.assertIn("Check:", notes[0][1])
        self.assertIn("your own position", notes[0][1])

    def test_a_done_rule_may_name_the_quest_id(self):
        """Two quests of a chain can share a title; the ID tells them apart."""
        notes = self.run_with_steps([{"title": "Hand in Into the Hills to Bram", "done": {"questDone": 102}}],
                                    quests=self.DELIVERY, completed=["Into the Hills"])
        self.assertTrue(self.store().runs()[-1]["ok"], notes)
        self.assertEqual(self.read_plan()["characters"]["Testchar"]["next"][0]["done"], {"questDone": 102})
        self.assertNotIn("Check:", notes[0][1])

    def test_a_step_for_a_finished_quest_id_is_removed(self):
        notes = self.run_with_steps([{"title": "Hand in the first part", "done": {"questDone": 900}},
                                     {"title": "Hand in Into the Hills to Bram", "done": {"questDone": 102}}],
                                    quests=self.DELIVERY, completed=["Into the Hills"])
        self.assertTrue(self.store().runs()[-1]["ok"], notes)
        self.assertEqual([s["id"] for s in self.read_plan()["characters"]["Testchar"]["next"]], ["s-2"])
        self.assertIn("Tidied: 1 old quest step", notes[0][1])

    def test_the_next_run_hears_why_the_last_was_refused(self):
        self.config_update(min_gap_hours=0)
        self.run_once("skip_quest")
        self.mode("update")
        self.write(level=23)
        self.decide()
        self.assertIn("was not published", self.prompt())
        self.assertIn("Boar Trouble", self.prompt())
        self.assertTrue(self.store().runs()[-1]["ok"])
        self.assertFalse(os.path.exists(os.path.join(self.cfg().state_dir, "last_check.json")),
                         "cleared once published")

    def test_out_of_date_characters_come_along(self):
        self.plan({"Alt": {"headline": "Old.", "basedOn": {"zone": "Otherdale", "snapshot": "last week"}},
                   "Fresh": {"headline": "New.", "basedOn": {"zone": "Otherdale", "snapshot": "today"}}})
        self.run_once(others=[("Alt", "yesterday"), ("Fresh", "today")])
        seen = self.saw()["characters"]
        self.assertIn("Alt@Testrealm", seen, "its plan is older than its newest save")
        self.assertNotIn("Fresh@Testrealm", seen, "its plan is up to date")
        self.assertIn("Alt@Testrealm", self.prompt())
        plan = self.read_plan()["characters"]
        self.assertEqual(plan["Alt"]["basedOn"]["snapshot"], "yesterday")
        self.assertIn("Alt Errand", plan["Alt"]["headline"])
        self.assertTrue(self.store().runs()[-1]["ok"])

    def test_out_of_date_characters_are_capped_per_run(self):
        self.config_update(reconcile_max_characters=2)
        self.plan({n: {"headline": "Old.", "basedOn": {"zone": "Otherdale", "snapshot": "2026-12-0%d" % i}}
                   for i, n in enumerate(["Ann", "Bob", "Cid"], 1)})
        notes = self.run_once(others=[("Ann", "2026-12-15"), ("Bob", "2026-12-15"), ("Cid", "2026-12-15")])
        seen = set(self.saw()["characters"])
        self.assertEqual(seen, {"Testchar@Testrealm", "Ann@Testrealm"}, "the oldest plan first")
        self.assertIn("Bob", notes[0][1])
        self.assertIn("Cid", notes[0][1])

    def test_an_out_of_date_plan_alone_starts_no_run(self):
        """Every save changes the save time; that alone is no reason to spend tokens (rule 12)."""
        self.plan({"Testchar": {"headline": "Old.", "basedOn": {"zone": "Testvale", "snapshot": "last week"}}})
        self.decide()
        self.write(taken="later")
        self.decide()
        self.assertEqual(self.store().runs(), [])

    def config_update(self, **values):
        p = os.path.join(self.home, "config.json")
        with open(p) as f:
            config = json.load(f)
        config.update(values)
        with open(p, "w") as f:
            json.dump(config, f)


class UpdateDepth(AutoTest):
    """Issue #67: the player chooses full updates (the default: the whole plan against the newest
    save) or quick ones (only what changed, with a smaller turn limit). A quick update marks the
    plan partly checked until the next full update."""

    plan, run_once, prompt, saw = Reconciliation.plan, Reconciliation.run_once, Reconciliation.prompt, Reconciliation.saw
    read_plan, config_update = Reconciliation.read_plan, Reconciliation.config_update

    def quick_run(self, mode="update", **snapshot):
        """A baseline, then nearly full bags, with quick updates chosen; returns the notifications."""
        self.mode(mode)
        self.write(depth="quick", **snapshot)
        self.decide()
        self.write(depth="quick", free=2, **snapshot)
        notes = []
        core.decide(self.cfg(), "now", notify=lambda *a: notes.append(a), out=lambda *a: None)
        return notes

    def today(self):
        return datetime.date.today().isoformat()

    def test_the_depth_comes_from_the_save_and_is_full_by_default(self):
        self.write()
        cfg = self.cfg()
        self.assertEqual(core.depth_of(cfg, core.load_db(cfg.saved_variables)), "full")
        self.write(depth="quick")
        self.assertEqual(core.depth_of(cfg, core.load_db(cfg.saved_variables)), "quick")
        self.config_update(update_depth="full")
        cfg = self.cfg()
        self.assertEqual(core.depth_of(cfg, core.load_db(cfg.saved_variables)), "full",
                         "a setting in config.json wins")

    def test_a_quick_update_rewrites_only_what_changed(self):
        self.plan({"Testchar": {"headline": "Old.", "basedOn": {"zone": "Testvale", "snapshot": "earlier"}},
                   "Alt": {"headline": "Old.", "basedOn": {"zone": "Otherdale", "snapshot": "last week"}}})
        notes = self.quick_run("skip_quest", others=[("Alt", "yesterday")])
        rec = self.store().runs()[-1]
        self.assertTrue(rec["ok"], rec)
        self.assertEqual(rec["depth"], "quick")
        self.assertTrue(os.path.exists(self.cfg().data_lua))
        prompt = self.prompt()
        self.assertIn("Update only the affected parts", prompt)
        self.assertIn("quick update: bags", prompt)
        self.assertNotIn("Bring each of these characters fully up to date", prompt)
        args = self.claude_args()["args"]
        self.assertEqual(args[args.index("--max-turns") + 1], "15")
        self.assertEqual(set(self.saw()["characters"]), {"Testchar@Testrealm"},
                         "out-of-date characters wait for a full update")
        excerpt = prompt.split("```json")[1]
        self.assertIn('"bags"', excerpt)
        self.assertNotIn('"skills"', excerpt, "only the parts the change needs")
        plan = self.read_plan()["characters"]
        self.assertEqual(plan["Testchar"]["checked"]["depth"], "quick")
        self.assertEqual(plan["Testchar"]["checked"]["covered"], ["bags"])
        self.assertTrue(plan["Testchar"]["checked"]["at"].startswith(self.today()))
        self.assertNotIn("fullAt", plan["Testchar"]["checked"], "no full update yet")
        self.assertNotIn("checked", plan["Alt"])
        self.assertIn("Quick update", notes[0][1])
        self.assertNotIn("Still out of date", notes[0][1])

    def test_a_full_update_clears_the_mark_and_the_next_quick_one_names_it(self):
        self.config_update(min_gap_hours=0)
        self.plan({"Testchar": {"headline": "Old.", "basedOn": {"zone": "Testvale", "snapshot": "earlier"}}})
        self.quick_run()
        self.write(level=23, free=2)                     # full again: the setting is not in the save
        self.decide()
        self.assertTrue(self.store().runs()[-1]["ok"])
        self.assertEqual(self.store().runs()[-1]["depth"], "full")
        self.assertNotIn("checked", self.read_plan()["characters"]["Testchar"])
        self.assertEqual(self.store().load("full_updates.json", {}), {"Testchar@Testrealm": self.today()})
        self.write(level=24, free=2, depth="quick")
        self.decide()
        self.assertTrue(self.store().runs()[-1]["ok"])
        checked = self.read_plan()["characters"]["Testchar"]["checked"]
        self.assertEqual(checked["covered"], ["quests", "gear", "talents", "goals"])
        self.assertEqual(checked["fullAt"], self.today())

    def test_quick_updates_add_up_until_everything_is_checked(self):
        self.config_update(min_gap_hours=0)
        self.plan({"Testchar": {"headline": "Old.", "basedOn": {"zone": "Testvale", "snapshot": "earlier"}}})
        self.quick_run()
        self.write(depth="quick", free=2, level=22)
        self.decide()
        self.assertEqual(self.read_plan()["characters"]["Testchar"]["checked"]["covered"],
                         ["quests", "gear", "bags", "talents", "goals"])

    def test_a_quick_update_still_checks_the_quests_it_covers(self):
        self.plan({"Testchar": {"headline": "Old.", "basedOn": {"zone": "Testvale", "snapshot": "earlier"}}})
        notes = self.run_once("skip_quest", depth="quick")
        rec = self.store().runs()[-1]
        self.assertEqual(rec.get("outcome"), "refused")
        self.assertIn("Boar Trouble", notes[0][1])

    def test_a_character_without_a_plan_gets_a_full_look_even_in_quick_mode(self):
        self.quick_run()
        self.assertNotIn("checked", self.read_plan()["characters"]["Testchar"])
        self.assertIn("Bring each of these characters fully up to date", self.prompt())

    def test_a_partly_checked_plan_comes_along_in_the_next_full_update(self):
        self.plan({"Alt": {"headline": "Old.", "basedOn": {"zone": "Otherdale", "snapshot": "yesterday"},
                           "checked": {"depth": "quick", "covered": ["bags"], "at": "2026-12-15 10:00"}}})
        self.run_once(others=[("Alt", "yesterday")])
        self.assertIn("Alt@Testrealm", self.saw()["characters"], "its plan was only partly checked")
        self.assertNotIn("checked", self.read_plan()["characters"]["Alt"])


class Usage(AutoTest):
    """Issue #67: players run the updater on a subscription, so usage is told in turns and tokens,
    with a dollar figure only as a labelled pay-per-use equivalent for API-key sign-ins."""

    def setUp(self):
        super().setUp()
        self.key = os.environ.pop("ANTHROPIC_API_KEY", None)

    def tearDown(self):
        if self.key is not None:
            os.environ["ANTHROPIC_API_KEY"] = self.key
        super().tearDown()

    def run_once(self):
        self.decide()
        self.write(level=22)
        notes = []
        core.decide(self.cfg(), "now", notify=lambda *a: notes.append(a), out=lambda *a: None)
        return " ".join(n[1] for n in notes)

    def log(self):
        with open(os.path.join(self.cfg().log_dir, "gatekeeper.log"), encoding="utf-8") as f:
            return f.read()

    def set(self, **kw):
        p = os.path.join(self.home, "config.json")
        with open(p) as f:
            c = json.load(f)
        c.update(kw)
        with open(p, "w") as f:
            json.dump(c, f)

    def test_tokens_in_plain_numbers(self):
        self.assertEqual(core.tokens_text(512), "512")
        self.assertEqual(core.tokens_text(8934), "8.9k")
        self.assertEqual(core.tokens_text(96746), "97k")
        self.assertEqual(core.tokens_text(1323633), "1.3M")

    def test_the_notification_tells_turns_tokens_and_runs_left(self):
        msg = self.run_once()
        self.assertIn("4 turns", msg)
        self.assertIn("8.5k new tokens", msg)              # 10 input + 8,000 written to cache + 500 output
        self.assertIn("90k re-read from cache", msg)
        self.assertIn("run 1 of 3 today", msg)
        self.assertNotIn("$", msg)

    def test_the_log_and_last_result_give_the_breakdown_without_dollars(self):
        self.run_once()
        log = self.log()
        self.assertIn("4 turns; tokens: 500 output, 8.0k new input, 90k re-read from cache", log)
        self.assertNotIn("$", log)
        with open(os.path.join(self.cfg().log_dir, "last_result.txt"), encoding="utf-8") as f:
            self.assertIn("[usage] 4 turns; tokens: 500 output", f.read())

    def test_the_report_counts_turns_and_tokens_without_dollars(self):
        self.run_once()
        lines = []
        core.report(self.cfg(), out=lines.append)
        text = "\n".join(lines)
        self.assertIn("turns", text)
        self.assertIn("4 turns, 500 output, 8.0k new input, 90k re-read from cache tokens per run", text)
        self.assertIn("cap 40 turns per run", text)
        self.assertNotIn("$", text)

    def test_an_api_key_adds_the_pay_per_use_equivalent(self):
        os.environ["ANTHROPIC_API_KEY"] = "test-only"
        self.run_once()
        self.assertIn("pay-per-use equivalent $0.12", self.log())
        lines = []
        core.report(self.cfg(), out=lines.append)
        self.assertIn("pay-per-use equivalent $0.120 per run", "\n".join(lines))

    def test_the_player_can_turn_the_dollar_figure_on_or_off(self):
        self.set(show_cost=True)
        self.run_once()
        self.assertIn("pay-per-use equivalent", self.log())
        os.environ["ANTHROPIC_API_KEY"] = "test-only"
        self.set(show_cost=False)
        self.assertFalse(core.show_cost(self.cfg()))

    def test_the_per_run_cap_is_in_turns(self):
        self.run_once()
        args = self.claude_args()["args"]
        self.assertEqual(args[args.index("--max-turns") + 1], "40")
        self.assertNotIn("--max-budget-usd", args, "no dollar cap unless the player sets one")

    def test_a_dollar_cap_still_works_when_set(self):
        self.set(max_budget_usd_per_run=2)
        self.run_once()
        args = self.claude_args()["args"]
        self.assertEqual(args[args.index("--max-budget-usd") + 1], "2")


class FindsThings(AutoTest):
    def test_account_found_from_the_newest_snapshot(self):
        other = os.path.join(self.game, "WTF", "Account", "OLDACCOUNT", "SavedVariables")
        os.makedirs(other)
        with open(os.path.join(other, "AICompanion.lua"), "w") as f:
            f.write("AICompanionDB = {}")
        os.utime(os.path.join(other, "AICompanion.lua"), (1000, 1000))
        cfg = self.cfg()
        self.assertEqual(cfg["account"], "TESTACCOUNT")
        self.assertTrue(cfg.saved_variables.endswith(os.path.join("TESTACCOUNT", "SavedVariables", "AICompanion.lua")))

    def test_check_reports_everything_in_place(self):
        lines = []
        ok = core.check(self.cfg(), True, out=lines.append)
        self.assertTrue(ok, "\n".join(lines))
        self.assertTrue(any("9.9.9" in l for l in lines))

    def test_check_names_what_to_fix(self):
        os.remove(os.path.join(self.companion, "plans.json"))
        lines = []
        self.assertFalse(core.check(self.cfg(), False, out=lines.append))
        self.assertTrue(any(l.startswith("FIX") and "plan file" in l for l in lines))
        self.assertTrue(any(l.startswith("FIX") and "watcher" in l for l in lines))

    def test_paths_for_permission_rules_and_the_shell(self):
        self.assertEqual(core.rule_path("C:\\Users\\Pat\\Documents\\AI Companion") if os.name == "nt" else
                         core.rule_path("/Users/pat/AI Companion"),
                         "//c/Users/Pat/Documents/AI Companion" if os.name == "nt" else "//Users/pat/AI Companion")
        self.assertNotIn("\\", core.shell_path(self.companion))


class DecidesWhenToRun(AutoTest):
    def test_first_look_records_a_baseline_without_an_ai_run(self):
        self.decide()
        self.assertEqual(self.store().load("pending.json", None), [])
        self.assertIsNone(self.claude_args())

    def test_level_up_starts_one_ai_run(self):
        self.decide()
        self.write(level=22)
        self.decide()
        runs = self.store().runs()
        self.assertEqual(len(runs), 1)
        self.assertTrue(runs[0]["ok"])
        self.assertEqual(runs[0]["kinds"], ["level_up"])
        self.assertEqual(runs[0]["cost_usd"], 0.12)
        self.assertEqual(self.store().load("pending.json", None), [])
        a = self.claude_args()
        self.assertTrue(a["marker"], "the in-progress marker exists during the run")
        self.assertFalse(os.path.exists(self.cfg().running_marker), "and is gone afterwards")
        self.assertEqual(os.path.normcase(os.path.realpath(a["cwd"])), os.path.normcase(os.path.realpath(self.companion)))
        prompt = a["args"][a["args"].index("-p") + 1]
        self.assertIn("Testchar reached level 22 (was 21)", prompt)
        self.assertIn("Do not use web search", prompt)
        self.assertNotIn("WebSearch", a["args"])

    def test_unchanged_file_or_quiet_changes_start_nothing(self):
        self.decide()
        self.decide()                                  # same file again
        self.write(zone="Testvale")                    # rewritten, nothing new
        self.decide()
        self.assertEqual(self.store().runs(), [])

    def test_meaningful_changes_are_all_noticed(self):
        self.decide()
        self.write(level=26, zone="Newlands", quests=(("101", "Boar Trouble", True), ("102", "Wolves", False)),
                   talent=1, bank="2026-11-02 10:00:00", free=2, questions=("What should I craft?",))
        out = self.decide("dry")
        for kind in ("level_up", "new_zone", "quest_added", "quest_ready", "talents", "bank", "bags_full", "question"):
            self.assertIn("[%s]" % kind, out)
        self.assertIn("You may use web search", out)    # a new zone allows research
        self.assertEqual(self.store().runs(), [])       # dry runs nothing

    def test_known_zone_is_quiet_but_a_new_one_is_not(self):
        self.decide()
        self.write(zone="Newlands")
        self.assertIn("[new_zone]", self.decide("dry"))
        self.decide()
        self.write(zone="Testvale")                     # back to a zone seen before
        self.assertIn("new changes: 0", self.decide("dry"))

    def test_minimum_gap_defers_and_keeps_the_change(self):
        self.decide()
        self.write(level=22)
        self.decide()
        self.write(level=23)
        self.decide()
        self.assertEqual(len(self.store().runs()), 1)
        self.assertEqual(len(self.store().load("pending.json", [])), 1)
        self.assertIn("minimum gap", "".join(open(os.path.join(self.cfg().log_dir, "gatekeeper.log")).readlines()[-1:]))

    def test_daily_limit(self):
        store = self.store()
        today = core.now().strftime("%Y-%m-%d")
        for h in ("00:00:00", "03:00:00", "06:00:00"):
            store.add_run({"started": "%s %s" % (today, h), "ok": True})
        self.assertIn("daily limit", core.budget_block(self.cfg(), store))
        yesterday = (core.now() - datetime.timedelta(days=1)).strftime("%Y-%m-%d")
        self.assertIsNone(core.budget_block(self.cfg(), store, at=datetime.datetime.strptime(
            yesterday + " 12:00:00", "%Y-%m-%d %H:%M:%S") + datetime.timedelta(days=2)))

    def test_force_ignores_the_budget(self):
        self.decide()
        self.write(level=22)
        self.decide()
        self.write(level=23)
        self.decide()
        self.decide("force")
        self.assertEqual(len(self.store().runs()), 2)
        self.assertEqual(self.store().load("pending.json", None), [])

    def test_failed_run_keeps_the_changes_for_later(self):
        open(os.path.join(self.home, "claude_fails"), "w").close()
        self.decide()
        self.write(level=22)
        self.decide()
        self.assertFalse(self.store().runs()[0]["ok"])
        self.assertEqual(len(self.store().load("pending.json", [])), 1)

    def test_no_plan_yet_means_no_ai_run(self):
        os.remove(os.path.join(self.companion, "plans.json"))
        self.decide()
        self.write(level=22)
        self.decide()
        self.assertEqual(self.store().runs(), [])
        self.assertEqual(len(self.store().load("pending.json", [])), 1)

    def test_run_in_progress_defers(self):
        self.decide()
        self.write(level=22)
        open(self.cfg().running_marker, "w").close()
        self.decide()
        self.assertEqual(self.store().runs(), [])

    def test_disabled_does_nothing(self):
        with open(os.path.join(self.home, "config.json")) as f:
            c = json.load(f)
        c["enabled"] = False
        with open(os.path.join(self.home, "config.json"), "w") as f:
            json.dump(c, f)
        self.decide()
        self.write(level=22)
        self.decide()
        self.assertEqual(self.store().runs(), [])

    def test_report_totals(self):
        self.decide()
        self.write(level=22)
        self.decide()
        lines = []
        core.report(self.cfg(), out=lines.append)
        text = "\n".join(lines)
        self.assertIn("1.0 runs/day", text)


class CommandLine(AutoTest):
    def run_cli(self, *args):
        return subprocess.run([sys.executable, os.path.join(AUTO, "aic_auto.py"), *args], capture_output=True,
                              text=True, env=dict(os.environ, AIC_AUTO_HOME=self.home), timeout=120)

    def test_now_status_and_report(self):
        self.assertEqual(self.run_cli("now").returncode, 0)
        self.write(level=22)
        self.assertEqual(self.run_cli("now").returncode, 0)
        st = self.run_cli("status").stdout
        self.assertIn("AI runs today: 1 of 3", st)
        self.assertIn("1 runs/day", self.run_cli("report").stdout.replace(".0 runs", " runs"))
        self.assertIn("AI run ok", self.run_cli("log").stdout)

    def test_second_gatekeeper_is_turned_away(self):
        lock = core.Lock(os.path.join(self.store().cfg.state_dir, "gatekeeper.lock"))
        self.assertTrue(lock.acquire())
        self.assertEqual(self.run_cli("now").returncode, 0)
        self.assertIn("another check is already running", self.run_cli("log").stdout)


class Schedulers(AutoTest):
    def test_macos_launch_agent_file(self):
        import scheduler_macos as m
        text = m.plist("/py & co/python", "/x/aic_auto.py", "/game/SavedVariables", "/logs", home="/h")
        self.assertIn("<string>watch</string>", text)
        self.assertIn("<key>WatchPaths</key><array><string>/game/SavedVariables</string>", text)
        self.assertIn("<integer>1800</integer>", text)
        self.assertIn("/py &amp; co/python", text)             # escaped
        if sys.platform == "darwin" and shutil.which("plutil"):
            p = os.path.join(self.tmp, "a.plist")
            with open(p, "w") as f:
                f.write(text)
            self.assertEqual(subprocess.run(["plutil", "-lint", p], capture_output=True).returncode, 0)

    def test_windows_task_script(self):
        import scheduler_windows as w
        s = w.task_script("C:\\Py thon\\python.exe", "C:\\it's\\aic_auto.py", "C:\\it's")
        self.assertIn("-RepetitionInterval (New-TimeSpan -Minutes 5)", s)
        self.assertIn("'C:\\it''s'", s)                            # PowerShell quoting
        self.assertIn("poll", s)

    @unittest.skipUnless(os.name == "nt", "needs Windows Task Scheduler")
    def test_windows_task_is_created_found_and_removed(self):
        import scheduler_windows as w
        w.TASK = "AICompanionAutoTest"
        try:
            msg = w.install(self.cfg(), os.path.join(AUTO, "aic_auto.py"))
            self.assertIn("every 5 minutes", msg)
            self.assertTrue(w.installed())
        finally:
            w.uninstall()
        self.assertFalse(w.installed())

    @unittest.skipUnless(sys.platform == "darwin" and os.environ.get("AIC_TEST_LAUNCHD"), "set AIC_TEST_LAUNCHD=1")
    def test_macos_launch_agent_is_loaded_and_removed(self):
        import scheduler_macos as m
        m.LABEL = "local.aicompanion.auto.test"
        try:
            self.assertIn("Watching", m.install(self.cfg(), os.path.join(AUTO, "aic_auto.py")))
            self.assertTrue(m.installed())
        finally:
            m.uninstall()
        self.assertFalse(m.installed())


class MacRemovalWaits(unittest.TestCase):
    """launchctl bootout returns before the agent is gone; removal waits until launchctl confirms it.
    Runs everywhere: launchctl is imitated, so the race can be reproduced on purpose."""

    def fake_launchctl(self, m, gone_after):
        """A launchctl whose agent is still listed for gone_after checks after each bootout."""
        state = {"loaded": False, "left": 0, "calls": []}

        class R:
            def __init__(self, code): self.returncode, self.stdout, self.stderr = code, "", ""

        def run(args, **kw):
            state["calls"].append(args[1])
            if args[1] == "bootout":
                if state["loaded"]:
                    state["left"] = gone_after
                return R(0)
            if args[1] == "bootstrap":
                if state["loaded"]:
                    return R(5)                       # macOS refuses: the old agent is not gone yet
                state["loaded"] = True
                return R(0)
            if args[1] == "print":
                if state["left"] > 0:
                    state["left"] -= 1
                    if state["left"] == 0:
                        state["loaded"] = False
                    return R(0)
                return R(0 if state["loaded"] else 113)
            return R(0)
        return state, run

    def setUp(self):
        import scheduler_macos as m
        self.m = m
        self.saved = (m.subprocess.run, m.time.sleep, m.LABEL, m.plist_path, m._domain)
        m._domain = lambda: "gui/501"                  # imitated, as on a Mac (Windows has no os.getuid)
        self.tmp = tempfile.mkdtemp()
        m.LABEL = "local.aicompanion.auto.test"
        m.plist_path = lambda: os.path.join(self.tmp, "agent.plist")
        m.time.sleep = lambda s: None
        self.cfg = type("C", (), {"saved_variables": os.path.join(self.tmp, "SV", "AICompanion.lua"),
                                  "log_dir": self.tmp, "__getitem__": lambda s, k: sys.executable})()

    def tearDown(self):
        m = self.m
        m.subprocess.run, m.time.sleep, m.LABEL, m.plist_path, m._domain = self.saved
        shutil.rmtree(self.tmp, ignore_errors=True)

    def test_uninstall_returns_only_once_the_agent_is_gone(self):
        state, self.m.subprocess.run = self.fake_launchctl(self.m, gone_after=3)
        state["loaded"] = True
        self.m.uninstall()
        self.assertFalse(self.m.installed())

    def test_reinstall_waits_for_the_old_agent_before_starting_the_new_one(self):
        state, self.m.subprocess.run = self.fake_launchctl(self.m, gone_after=3)
        state["loaded"] = True                         # an older watcher is still installed
        self.assertIn("Watching", self.m.install(self.cfg, "aic_auto.py"))
        self.assertTrue(self.m.installed())

    def test_gives_up_after_a_bounded_wait(self):
        state, self.m.subprocess.run = self.fake_launchctl(self.m, gone_after=10 ** 6)
        state["loaded"] = True
        self.m.uninstall()                             # returns instead of hanging
        self.assertLessEqual(state["calls"].count("print"), 60)


class Defaults(unittest.TestCase):
    def test_defaults_are_valid_limits(self):
        self.assertGreaterEqual(core.DEFAULTS["max_runs_per_day"], 1)
        self.assertGreater(core.DEFAULTS["min_gap_hours"], 0)
        self.assertEqual(core.DEFAULTS["model"], "sonnet")

    def test_a_full_update_fits_the_per_run_cap(self):
        """Issue #67: the cap is in turns, roomy enough for a full reconciliation; no dollar cap by default."""
        self.assertEqual(core.DEFAULTS["max_turns_per_run"], 40)
        self.assertIsNone(core.DEFAULTS["max_budget_usd_per_run"])
        self.assertIsNone(core.DEFAULTS["show_cost"])
        self.assertEqual(core.DEFAULTS["reconcile_max_characters"], 2)

    def test_gap_in_plain_words(self):
        self.assertEqual(core.gap_text(5 / 60), "5 min")
        self.assertEqual(core.gap_text(2), "2h")


if __name__ == "__main__":
    unittest.main()
