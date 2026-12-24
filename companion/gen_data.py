"""Writes the AICompanion_Data add-on file (shopping lists, per-item advice and the plan shown in
the in-game panel) from the plan file.
Usage: python3 gen_data.py plans.json <path to AICompanion_Data.lua> [--automatic]
--automatic marks the data as written by an automatic update (companion/auto). The mark stays on
later runs without the flag, and turns on the add-on's "load new advice" reminder by default.
The AICompanion_Data folder is not part of installing the add-on. If the folder or its .toc is
missing, this creates them and says so: a new folder needs a full game restart, once.
The data add-on's "## Interface:" always follows the installed AICompanion release's .toc, never
the game's own version: supporting a new game version is a tested add-on release."""
import json, sys, datetime, os, re
args = [a for a in sys.argv[1:] if a != "--automatic"]
plans, target = args[0], args[1]
# Automatic once means the player uses automatic updates; keep that when the companion writes by hand.
automatic = "--automatic" in sys.argv[1:]
if not automatic and os.path.exists(target):
    automatic = re.search(r"^AICompanionMeta = \{[^}]*\bautomatic = true", open(target, encoding="utf-8").read(), re.M) is not None
# The template's text, with the interface number filled in (a test checks it matches the repository's).
TOC = """## Interface: {interface}
## Title: AI Companion Data
## Notes: Your own shopping lists and item advice for AI Companion, written by your AI companion. Updating AI Companion never touches this folder.
## Version: 1

AICompanion_Data.lua
"""
INTERFACE_LINE = re.compile(r"^## Interface:[ \t]*(.*?)[ \t]*$", re.M)
def addon_interface(data_folder):
    """The "## Interface:" of the installed AICompanion next to the data folder; else the one
    released with this tool. Returns (value, path read)."""
    here = os.path.dirname(os.path.abspath(__file__))
    for toc in (os.path.join(os.path.dirname(data_folder), "AICompanion", "AICompanion.toc"),
                os.path.join(here, "..", "AddOns", "AICompanion", "AICompanion.toc")):
        if os.path.exists(toc):
            m = INTERFACE_LINE.search(open(toc, encoding="utf-8-sig").read())
            if m and m.group(1): return m.group(1), os.path.normpath(toc)
    sys.exit("cannot find AICompanion.toc to read its ## Interface: line")
d = json.load(open(plans, encoding="utf-8"))
ACTIONS = {"equip", "use", "craft", "sell", "auction", "mail", "bank", "quest", "carry", "check"}
REPL = {"\u2014": ", ", "\u2013": "-", "\u2018": "'", "\u2019": "'", "\u201c": '"', "\u201d": '"', "\u00d7": "x", "\u2026": "...", "\u00a0": " "}
def q(s):
    for a, b in REPL.items(): s = s.replace(a, b)
    s = s.encode("ascii", "ignore").decode().replace("|", "/")  # the game treats | as a formatting escape
    return '"' + s.replace("\\", "\\\\").replace('"', '\\"').replace("\n", " ") + '"'
PLAN_KEYS = ["headline", "headlineShort", "next", "questing", "professions", "gear", "talents", "bags", "blindspots",
             "suggestedTalents", "basedOn", "upgrades", "checked", "macros"]
# What a quick automatic update covered (issue #67); a step may name its area so the panel can grey it.
AREAS = ["quests", "gear", "bags", "professions", "talents", "goals"]
def check_checked(cname, c):
    ok = (isinstance(c, dict) and set(c) <= {"depth", "covered", "at", "fullAt"} and c.get("depth") == "quick"
          and isinstance(c.get("covered"), list) and all(a in AREAS for a in c["covered"])
          and isinstance(c.get("at"), str) and re.fullmatch(r"\d{4}-\d\d-\d\d \d\d:\d\d", c["at"]) is not None
          and (c.get("fullAt") is None or (isinstance(c["fullAt"], str)
                                           and re.fullmatch(r"\d{4}-\d\d-\d\d", c["fullAt"]) is not None)))
    if not ok:
        sys.exit("bad \"checked\" for %s: use {\"depth\": \"quick\", \"covered\": [areas from %s], \"at\": "
                 "\"YYYY-MM-DD HH:MM\", \"fullAt\": \"YYYY-MM-DD\"}; the companion's automatic updates write it"
                 % (cname, ", ".join(AREAS)))
def check_areas(cname, v):
    if isinstance(v, list):
        for x in v: check_areas(cname, x)
    elif isinstance(v, dict):
        if "area" in v and v["area"] not in AREAS:
            sys.exit("bad \"area\" on step %s of %s: one of %s" % (v.get("id") or v.get("title") or "?", cname,
                                                                    ", ".join(AREAS)))
        for x in v.values(): check_areas(cname, x)
# Upgrade options per gear slot (issue #62): the slot names the snapshot's equipment uses.
GEAR_SLOTS = {"Head", "Neck", "Shoulder", "Back", "Chest", "Wrist", "Hands", "Waist", "Legs", "Feet", "Finger1",
              "Finger2", "Trinket1", "Trinket2", "MainHand", "OffHand", "Ranged"}
UPGRADE_FROM = {"bags", "bank", "quest", "vendor", "crafted", "dungeon", "world", "auction"}
TAGS = {"game", "lookup", "classic", "judgment", "unverified"}
UPGRADE_TEXT = {"item": 60, "reason": 160, "how": 160, "cost": 60, "source": 60}
def check_upgrades(cname, u):
    """{"<slot>": [up to 3 options]}; each {item, reason, from, tag, and optionally how, cost, where, source}."""
    def bad(why):
        sys.exit("bad \"upgrades\" for %s: %s. Use {\"<slot>\": [{\"item\", \"reason\", \"from\", \"how\", \"cost\", "
                 "\"where\", \"tag\", \"source\"}]}, at most 3 per slot" % (cname, why))
    if not isinstance(u, dict): bad("not a map of gear slots")
    for slot, opts in u.items():
        if slot not in GEAR_SLOTS: bad("%r is not a gear slot (one of %s)" % (slot, ", ".join(sorted(GEAR_SLOTS))))
        if not isinstance(opts, list) or not 1 <= len(opts) <= 3: bad("%s needs a list of one to three options" % slot)
        for o in opts:
            if not isinstance(o, dict): bad("an option for %s is not a map" % slot)
            extra = set(o) - set(UPGRADE_TEXT) - {"from", "tag", "where"}
            if extra: bad("unknown field %s in %s" % (", ".join(sorted(extra)), slot))
            for k, n in UPGRADE_TEXT.items():
                v = o.get(k)
                if k in ("item", "reason") and v is None: bad("%s in %s is missing" % (k, slot))
                if v is not None and not (isinstance(v, str) and 0 < len(v.strip()) and len(v) <= n):
                    bad("%s in %s must be text of 1 to %d characters" % (k, slot, n))
            if o.get("from") not in UPGRADE_FROM: bad("\"from\" in %s must be one of %s" % (slot, ", ".join(sorted(UPGRADE_FROM))))
            if o.get("tag") not in TAGS: bad("\"tag\" in %s must be one of %s" % (slot, ", ".join(sorted(TAGS))))
# Macros the add-on installs with /aic macros (issue #74): character macros named "AIC ...", using only
# these commands, so a macro casts, uses or targets and can never run code.
MACRO_COMMANDS = {"cast", "use", "castsequence", "startattack", "stopattack", "petattack", "petfollow", "petpassive",
                  "petdefensive", "cleartarget", "focus", "stopmacro", "stopcasting", "dismount", "equip"}
def macro_line_ok(line):
    word = line.split()[0].lower()
    if word == "#showtooltip": return True
    cmd = word[1:] if word.startswith("/") else None
    return cmd is not None and (cmd in MACRO_COMMANDS or cmd.startswith("target"))
def check_macros(cname, ms):
    """[{name, body, why}]: 1 to 30 macros. Returns them with each body as its list of lines."""
    def bad(why):
        sys.exit("bad \"macros\" for %s: %s. Use [{\"name\": \"AIC ...\" (at most 16 characters), \"body\": \"macro text, "
                 "at most 255 characters\", \"why\": \"at most 80 characters\"}]; lines may start only with #showtooltip, "
                 "/%s or /target..." % (cname, why, ", /".join(sorted(MACRO_COMMANDS))))
    if not isinstance(ms, list) or not 1 <= len(ms) <= 30: bad("not a list of one to 30 macros")
    out, seen = [], set()
    for m in ms:
        if not isinstance(m, dict) or set(m) != {"name", "body", "why"}: bad("each macro needs exactly name, body and why")
        name, body, why = m["name"], m["body"], m["why"]
        if not all(isinstance(x, str) for x in (name, body, why)): bad("name, body and why are text")
        label = name if isinstance(name, str) else "?"
        if not (name.startswith("AIC ") and len(name) <= 16 and name.isascii() and "|" not in name and name.strip() == name):
            bad("%r: a name starts with \"AIC \" and has at most 16 plain characters" % label)
        if name in seen: bad("%r appears twice" % name)
        seen.add(name)
        if len(body) > 255 or not body.isascii() or "|" in body: bad("%s: the body has at most 255 plain characters, no |" % name)
        lines = [l.strip() for l in body.replace("\r", "").split("\n") if l.strip()]
        if not lines: bad("%s has an empty body" % name)
        for l in lines:
            if not macro_line_ok(l): bad("%s: the line %r is not allowed" % (name, l))
        if not 0 < len(why.strip()) <= 80: bad("%s: why needs 1 to 80 characters" % name)
        out.append({"name": name, "lines": lines, "why": why})
    return out
def lua(v, indent="    "):
    """A JSON value as a Lua literal. Strings go through q(), so they are plain ASCII."""
    if isinstance(v, bool): return "true" if v else "false"
    if isinstance(v, (int, float)): return repr(v)
    if isinstance(v, str): return q(v)
    if isinstance(v, list): return "{ " + ", ".join(lua(x, indent) for x in v if x is not None) + " }"
    if isinstance(v, dict):
        inner = indent + "    "
        parts = ["%s[%s] = %s," % (inner, q(str(k)), lua(x, inner)) for k, x in v.items() if x is not None]
        return "{\n" + "\n".join(parts) + "\n" + indent + "}" if parts else "{}"
    raise ValueError("cannot write %r to the data file" % (v,))
out = ["-- AI Companion data: shopping lists, per-item advice and plans for your characters.",
       "-- Generated from the plan file by gen_data.py. Do not edit by hand; regenerate instead.",
       "-- Keys are character first names, exactly as the game shows them.", "",
       "AICompanionShopping = {"]
for cname, c in d.get("characters", {}).items():
    names = c.get("shopping") or []
    if names: out.append("    [%s] = { %s }," % (q(cname), ", ".join(q(n) for n in names)))
out += ["}", "", "AICompanionAdvice = {",
        "    asOf = %s," % q(datetime.date.today().strftime("%b %d").replace(" 0", " ")),
        "    characters = {"]
n = 0
for cname, c in d.get("characters", {}).items():
    items = c.get("items") or {}
    if not items: continue
    out.append("        [%s] = {" % q(cname))
    for item, p in items.items():
        assert p["action"] in ACTIONS, (cname, item, p["action"])
        tip = p.get("tip") or p.get("note", "")
        assert len(tip) <= 48, "tooltip text over 48 characters for %s: add a short \"tip\"" % item
        out.append("            [%s] = { %s, %s }," % (q(item), q(p["action"]), q(tip)))
        n += 1
    out.append("        },")
out += ["    },", "}", ""]
def check_places(cname, v):
    """A step's optional place: {"zone", "x", "y", "label"}, coordinates on the game's 0-100 map scale."""
    if isinstance(v, list):
        for x in v: check_places(cname, x)
    elif isinstance(v, dict):
        if "where" in v:
            w, step = v["where"], v.get("id") or v.get("title") or "?"
            ok = (isinstance(w, dict) and isinstance(w.get("zone"), str) and w["zone"].strip() != ""
                  and all(isinstance(w.get(k), (int, float)) and not isinstance(w.get(k), bool)
                          and 0 <= w[k] <= 100 for k in ("x", "y"))
                  and (w.get("label") is None or (isinstance(w["label"], str) and len(w["label"]) <= 48)))
            if not ok:
                sys.exit("bad \"where\" on step %s of %s: use {\"zone\": \"Zone\", \"x\": 42.1, \"y\": 65.9, "
                         "\"label\": \"who or what is there, at most 48 characters\"}, x and y from 0 to 100" % (step, cname))
        for k, x in v.items():
            if k != "where": check_places(cname, x)
plans = {}
for cname, c in d.get("characters", {}).items():
    p = {k: c[k] for k in PLAN_KEYS if c.get(k) not in (None, "", [], {})}
    check_places(cname, p)
    if "basedOn" in p:   # where the player was in the snapshot this plan was made from
        b = p["basedOn"]
        ok = (isinstance(b, dict) and set(b) <= {"zone", "snapshot"} and isinstance(b.get("zone"), str)
              and 0 < len(b["zone"].strip()) <= 60 and (b.get("snapshot") is None or isinstance(b["snapshot"], str)))
        if not ok:
            sys.exit("bad \"basedOn\" for %s: use {\"zone\": \"<snapshot.location.zone>\", \"snapshot\": "
                     "\"<snapshot.takenAtText>\"}" % cname)
    if "upgrades" in p: check_upgrades(cname, p["upgrades"])
    if "checked" in p: check_checked(cname, p["checked"])
    if "macros" in p: p["macros"] = check_macros(cname, p["macros"])
    check_areas(cname, [p.get("next"), p.get("questing")])
    if "suggestedTalents" in p:   # the companion's main and second talent tree, while the player has not chosen
        st = p["suggestedTalents"]
        ok = (isinstance(st, dict) and set(st) <= {"main", "second"}
              and all(isinstance(st.get(k), str) and 0 < len(st[k].strip()) <= 40 for k in st)
              and "main" in st and st.get("second") != st["main"])
        if not ok:
            sys.exit("bad \"suggestedTalents\" for %s: use {\"main\": \"Tree\", \"second\": \"Other tree\"}, the talent "
                     "trees as the snapshot names them; \"second\" is optional and differs from \"main\"" % cname)
    assert len(p.get("headlineShort", "")) <= 100, "headlineShort over 100 characters for %s" % cname
    if p: plans[cname] = p
# Feedback the player left with /aic feedback that the companion has filed: entry id -> issue ("#34").
reported = d.get("reported") or {}
assert isinstance(reported, dict) and all(isinstance(v, str) for v in reported.values()), \
    "\"reported\" maps a feedback id to its issue, for example {\"20261116-101500-3\": \"#34\"}"
out += ["AICompanionPlans = {",
        "    asOf = %s," % q(datetime.date.today().strftime("%b %d").replace(" 0", " ")),
        "    sources = %s," % lua(d.get("sources") or {}, "    "),
        "    characters = %s," % lua(plans, "    "),
        "    reported = %s," % lua(reported, "    "),
        "}", "",
        "-- How this file was written. automatic = true: the player uses automatic updates.",
        "AICompanionMeta = { automatic = %s, writtenAt = %d }" % ("true" if automatic else "false", int(datetime.datetime.now().timestamp())),
        ""]
folder = os.path.dirname(os.path.abspath(target))
interface, interface_from = addon_interface(folder)
restart = None
os.makedirs(folder, exist_ok=True)
toc = os.path.join(folder, "AICompanion_Data.toc")
if not os.path.exists(toc):
    open(toc, "w", encoding="utf-8", newline="\n").write(TOC.format(interface=interface))
    restart = "created the AICompanion_Data add-on in %s" % folder
else:
    text = open(toc, encoding="utf-8-sig").read()
    m = INTERFACE_LINE.search(text)
    if not m or m.group(1) != interface:       # only the interface line changes; the rest is kept
        line = "## Interface: " + interface
        text = INTERFACE_LINE.sub(line, text, count=1) if m else line + "\n" + text
        open(toc + ".new", "w", encoding="utf-8", newline="\n").write(text)
        os.replace(toc + ".new", toc)
        restart = "updated AICompanion_Data.toc to interface %s (from %s)" % (interface, interface_from)
tmp = target + ".new"
open(tmp, "w", encoding="utf-8", newline="\n").write("\n".join(out))
os.replace(tmp, target)
print("wrote", target, "advice entries:", n, "plans:", len(plans))
if restart:
    print(restart, "- the player must fully restart the game and tick AI Companion Data under AddOns")
