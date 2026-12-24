-- AI Companion rules: item advice worked out from the character snapshot alone, with no AI involved.
-- Pure functions over the saved snapshot, so the same code can be checked outside the game.
-- A rule returns nothing when it cannot be sure; no advice is better than wrong advice.

AICompanionRules = { version = 1 }
local R = AICompanionRules

-- Which professions consume each kind of trade good (the game's own item sub-category).
local CONSUMERS = {
    ["Cooking"] = { "Cooking" },
    ["Leather"] = { "Leatherworking" },
    ["Herb"] = { "Alchemy" },
    ["Cloth"] = { "Tailoring", "First Aid" },
    ["Metal & Stone"] = { "Blacksmithing", "Engineering" },
    ["Enchanting"] = { "Enchanting" },
    ["Parts"] = { "Engineering" },
    ["Devices"] = { "Engineering" },
    ["Explosives"] = { "Engineering" },
}

-- Which Well Fed stats matter to each class. Anything else is treated as a spare food.
local FOOD_STATS = {
    HUNTER = { ["Attack Power"] = true, ["Agility"] = true },
    ROGUE = { ["Attack Power"] = true, ["Agility"] = true, ["Strength"] = true },
    WARRIOR = { ["Attack Power"] = true, ["Strength"] = true, ["Stamina"] = true },
    PALADIN = { ["Attack Power"] = true, ["Strength"] = true, ["Stamina"] = true, ["Intellect"] = true },
    SHAMAN = { ["Attack Power"] = true, ["Strength"] = true, ["Intellect"] = true, ["Agility"] = true },
    DRUID = { ["Attack Power"] = true, ["Strength"] = true, ["Intellect"] = true, ["Agility"] = true },
    MAGE = { ["Intellect"] = true, ["Spirit"] = true },
    PRIEST = { ["Intellect"] = true, ["Spirit"] = true },
    WARLOCK = { ["Intellect"] = true, ["Spirit"] = true, ["Stamina"] = true },
}
local NO_MANA = { WARRIOR = true, ROGUE = true }
local CLOTH_ONLY = { MAGE = true, PRIEST = true, WARLOCK = true }
local WEAPON_DPS_CLASSES = { WARRIOR = true, ROGUE = true, HUNTER = true, PALADIN = true }
local ARMOR_KINDS = { Cloth = 1, Leather = 2, Mail = 3, Plate = 4 }
-- The weapon skills each class can learn from a weapon master in Forever. Source: the Forever client table
-- SkillRaceClassInfo, build 1.60.1.70862 (read through wago.tools), as tabulated in
-- github.com/Huijting/MidnightHelper docs/forever/FOREVER_WEAPON_MASTERS_2026-11-10.md, section 3; it agrees with
-- Warcraft Tavern's Forever weapon-trainers guide. Forever differs from the original game: Rogues learn
-- One-Handed Axes, Shamans Two-Handed Axes and Maces, Druids Polearms. Refresh after a game patch.
local W, P, H, RO, PR, SH, M, WL, D = "WARRIOR", "PALADIN", "HUNTER", "ROGUE", "PRIEST", "SHAMAN", "MAGE", "WARLOCK", "DRUID"
local function classes(...)
    local t = {}
    for _, c in ipairs({ ... }) do t[c] = true end
    return t
end
local CLASS_WEAPONS = {
    ["One-Handed Axes"] = classes(W, P, H, RO, SH),
    ["Two-Handed Axes"] = classes(W, P, H, SH),
    ["One-Handed Maces"] = classes(W, P, RO, PR, SH, D),
    ["Two-Handed Maces"] = classes(W, P, SH, D),
    ["One-Handed Swords"] = classes(W, P, H, RO, M, WL),
    ["Two-Handed Swords"] = classes(W, P, H),
    ["Polearms"] = classes(W, P, H, D),
    ["Staves"] = classes(W, H, PR, SH, M, WL, D),
    ["Daggers"] = classes(W, H, RO, PR, SH, M, WL, D),
    ["Fist Weapons"] = classes(W, H, RO, SH, D),
    ["Bows"] = classes(W, H, RO),
    ["Crossbows"] = classes(W, H, RO),
    ["Guns"] = classes(W, H, RO),
    ["Thrown"] = classes(W, H, RO),
    ["Wands"] = classes(PR, M, WL),
}
-- Weapon masters teach every skill from level 1, except Polearms.
local LEARN_LEVEL = { Polearms = 20 }
-- What to call a worn weapon in a note: "Your gun is better".
local WEAPON_WORD = {
    Bows = "bow", Crossbows = "crossbow", Guns = "gun", Thrown = "thrown weapon", Wands = "wand", Daggers = "dagger",
    ["Fist Weapons"] = "fist weapon", ["One-Handed Axes"] = "axe", ["Two-Handed Axes"] = "axe",
    ["One-Handed Maces"] = "mace", ["Two-Handed Maces"] = "mace", ["One-Handed Swords"] = "sword",
    ["Two-Handed Swords"] = "sword", Polearms = "polearm", Staves = "staff",
}
local KEEP_FOOD = 20
-- Food, drink, potions and bandages restoring less than this share of the character's maximum health or mana
-- are not worth carrying.
local WEAK_RESTORE = 0.25
-- Weaker ammunition is sold once the character carries at least this much of a stronger kind.
local AMMO_ENOUGH = 400
-- Stats a class gets nothing from, on gear and from elixirs and scrolls. Only stats that are clearly of no use.
local USELESS_STATS = {
    MAGE = { Strength = true, Agility = true, ["Attack Power"] = true },
    PRIEST = { Strength = true, Agility = true, ["Attack Power"] = true },
    WARLOCK = { Strength = true, Agility = true, ["Attack Power"] = true },
    WARRIOR = { Intellect = true },
    ROGUE = { Intellect = true },
}
local KNOWN_STATS = { Strength = true, Agility = true, Stamina = true, Intellect = true, Spirit = true, Armor = true, ["Attack Power"] = true }
-- "Equip:" effects on gear, and the classes that get something from each. An effect not listed here is unknown.
local CASTERS = { MAGE = true, PRIEST = true, WARLOCK = true, DRUID = true, SHAMAN = true, PALADIN = true }
local HEALERS = { PRIEST = true, DRUID = true, SHAMAN = true, PALADIN = true }
local MANA_USERS = { MAGE = true, PRIEST = true, WARLOCK = true, DRUID = true, SHAMAN = true, PALADIN = true, HUNTER = true }
local EFFECTS = {
    { "Holy spells", "Holy spell damage", { PRIEST = true, PALADIN = true } },
    { "Fire spells", "Fire spell damage", { MAGE = true, WARLOCK = true, SHAMAN = true } },
    { "Frost spells", "Frost spell damage", { MAGE = true, SHAMAN = true } },
    { "Shadow spells", "Shadow spell damage", { PRIEST = true, WARLOCK = true } },
    { "Nature spells", "Nature spell damage", { DRUID = true, SHAMAN = true } },
    { "Arcane spells", "Arcane spell damage", { MAGE = true, DRUID = true } },
    { "healing done by spells", "Spell healing", HEALERS },
    { "magical spells", "Spell damage", CASTERS },
    { "Attack Power", "Attack Power", { WARRIOR = true, ROGUE = true, HUNTER = true, PALADIN = true, SHAMAN = true, DRUID = true } },
    { "mana per 5", "Mana regeneration", MANA_USERS },
    { "mana every 5", "Mana regeneration", MANA_USERS },
}
-- Gathering and crafting tools, by name, and the profession each one serves.
local TOOLS = {
    ["Mining Pick"] = "Mining", ["Skinning Knife"] = "Skinning", ["Blacksmith Hammer"] = "Blacksmithing",
    ["Arclight Spanner"] = "Engineering", ["Gyromatic Micro-Adjustor"] = "Engineering",
}
-- Words in a container's name that mark a special bag (it holds one kind of item only).
local SPECIAL_BAG = { "Quiver", "Pouch", "Reagent", "Soul", "Herb", "Enchant", "Bandolier", "Ammo", "Mining", "Gem", "Satchel of Cenarius" }
-- Words in an imbue scroll's tooltip, and the weapon skills each one names.
local IMBUE_WEAPONS = {
    { "dagger", "a dagger", { "Daggers" } },
    { "sword", "a sword", { "One-Handed Swords", "Two-Handed Swords" } },
    { "mace", "a mace", { "One-Handed Maces", "Two-Handed Maces" } },
    { "axe", "an axe", { "One-Handed Axes", "Two-Handed Axes" } },
    { "staff", "a staff", { "Staves" } },
    { "polearm", "a polearm", { "Polearms" } },
}
local RANGED_WORD = { Bows = "bow", Crossbows = "crossbow", Guns = "gun", Thrown = "thrown weapon", Wands = "wand" }
local TIGHT_BAGS = 6

local function list(t) return type(t) == "table" and t or {} end

local function money(c)
    c = math.floor(tonumber(c) or 0)
    local g, s, cp = math.floor(c / 10000), math.floor((c % 10000) / 100), c % 100
    local parts = {}
    if g > 0 then parts[#parts + 1] = g .. " gold" end
    if s > 0 then parts[#parts + 1] = s .. " silver" end
    if cp > 0 or #parts == 0 then parts[#parts + 1] = cp .. " copper" end
    return table.concat(parts, " ")
end
R.money = money

local function tipFind(item, pattern)
    for _, line in ipairs(list(item.tooltip)) do
        if type(line) == "string" then
            local a, b = line:match(pattern)
            if a then return a, b end
        end
    end
end

local function tipHas(item, text)
    for _, line in ipairs(list(item.tooltip)) do
        if type(line) == "string" and line:find(text, 1, true) then return true end
    end
    return false
end

local function slotGroup(equipSlot)
    if equipSlot == "INVTYPE_ROBE" then return "INVTYPE_CHEST" end
    if equipSlot == "INVTYPE_RANGEDRIGHT" or equipSlot == "INVTYPE_THROWN" then return "INVTYPE_RANGED" end
    if equipSlot == "INVTYPE_2HWEAPON" or equipSlot == "INVTYPE_WEAPONMAINHAND" then return "INVTYPE_WEAPON" end
    return equipSlot
end

local function firstName(key) return (tostring(key):match("^([^@]+)")) or tostring(key) end
local function realmOf(key) return tostring(key):match("@(.+)$") end

-- Everything the rules need to know about one character, read from the saved data.
function R.context(db, charKey)
    local store = type(db) == "table" and type(db.characters) == "table" and db.characters[charKey] or nil
    local s = type(store) == "table" and store.snapshot or nil
    if type(s) ~= "table" or type(s.character) ~= "table" then return nil end
    local c = s.character
    local ctx = {
        name = c.name or firstName(charKey), class = c.classFile, className = c.class, level = tonumber(c.level) or 1, faction = c.faction,
        takenAt = s.takenAt, profs = {}, armor = nil, weapons = nil, equipped = {}, others = {},
        prices = {}, foods = {}, freeSlots = 0, bagCount = 0, smallestBag = nil, counts = {},
    }
    for _, p in ipairs(list(type(s.skills) == "table" and s.skills.professions)) do
        if type(p) == "table" and p.name then ctx.profs[p.name] = { rank = tonumber(p.rank) or 0, max = tonumber(p.max) or 0 } end
    end
    local all = type(s.skillsModern) == "table" and s.skillsModern.allSkills or nil
    if type(all) == "table" and #all > 0 then
        ctx.armor, ctx.weapons = {}, {}
        for _, k in ipairs(all) do
            if type(k) == "table" and not k.isHeader and k.name then
                if k.skillLineCategoryID == 8 then ctx.armor[k.name] = true end
                if k.skillLineCategoryID == 6 then ctx.weapons[k.name] = true end
            end
        end
    end
    for _, e in pairs(list(s.equipment)) do
        if type(e) == "table" and e.equipSlot then
            local g = slotGroup(e.equipSlot)
            ctx.equipped[g] = ctx.equipped[g] or {}
            table.insert(ctx.equipped[g], e)
        end
    end
    for _, b in ipairs(list(s.bags)) do
        if type(b) == "table" then
            local special = b.bag == 5 or (type(b.name) == "string" and (b.name:find("Quiver") or b.name:find("Ammo") or b.name:find("Reagent")))
            if not special then ctx.freeSlots = ctx.freeSlots + (tonumber(b.free) or 0) end
            if b.bag and b.bag >= 1 and b.bag <= 4 then
                ctx.bagCount = ctx.bagCount + 1
                local n = tonumber(b.slots)
                if not special and n and (not ctx.smallestBag or n < ctx.smallestBag) then ctx.smallestBag = n end
            end
            for _, it in ipairs(list(b.items)) do
                if type(it) == "table" and it.name then ctx.counts[it.name] = (ctx.counts[it.name] or 0) + (tonumber(it.count) or 1) end
            end
        end
    end
    -- the player's other characters on the same realm and faction (for mailing)
    for key, st in pairs(db.characters) do
        local os = type(st) == "table" and st.snapshot or nil
        if key ~= charKey and type(os) == "table" and type(os.character) == "table" and realmOf(key) == realmOf(charKey)
            and (os.character.faction == nil or ctx.faction == nil or os.character.faction == ctx.faction) then
            local o = { name = os.character.name or firstName(key), profs = {} }
            for _, p in ipairs(list(type(os.skills) == "table" and os.skills.professions)) do
                if type(p) == "table" and p.name then o.profs[p.name] = true end
            end
            table.insert(ctx.others, o)
        end
        local a = type(st) == "table" and st.auction or nil
        if type(a) == "table" and type(a.results) == "table" then
            for name, r in pairs(a.results) do
                if type(r) == "table" and type(r.checkedAt) == "number" and not r.error then
                    local cur = ctx.prices[name]
                    if not cur or r.checkedAt > cur.checkedAt then ctx.prices[name] = r end
                end
            end
        end
    end
    table.sort(ctx.others, function(a, b) return a.name < b.name end)
    -- Well Fed foods carried, to decide which one is worth keeping
    local wanted = FOOD_STATS[ctx.class or ""] or {}
    for _, b in ipairs(list(s.bags)) do
        for _, it in ipairs(list(type(b) == "table" and b.items)) do
            if type(it) == "table" and it.subType == "Food & Drink" and tipHas(it, "well fed") then
                local amount, stat = tipFind(it, "gain (%d+) ([%a ]-) for")
                local f = ctx.foods[it.name] or { count = 0 }
                f.count = f.count + (tonumber(it.count) or 1)
                f.stat, f.amount, f.wanted = stat, tonumber(amount) or 0, stat ~= nil and wanted[stat] == true
                ctx.foods[it.name] = f
            end
        end
    end
    -- Plain food and drink: how much each restores, against the character's maximum (issue #70)
    local num = function(v) v = tonumber(v); return v and v > 0 and v or nil end
    ctx.healthMax = num(c.healthMax)
    local pt = c.powerType
    local token = type(pt) == "table" and pt[2] or nil
    local ptype = type(pt) == "table" and pt[1] or pt
    if token == "MANA" or (token == nil and tonumber(ptype) == 0) then ctx.manaMax = num(c.powerMax) end
    ctx.plain = { health = {}, mana = {}, wellFed = {} }
    for _, b in ipairs(list(s.bags)) do
        for _, it in ipairs(list(type(b) == "table" and b.items)) do
            if type(it) == "table" and it.name and it.subType == "Food & Drink" then
                if tipHas(it, "well fed") then ctx.plain.wellFed[it.name] = true end
                for kind in pairs({ health = true, mana = true }) do
                    local n = tipFind(it, "[Rr]estores ([%d,]+) " .. kind)
                    n = n and tonumber((n:gsub(",", "")))
                    if n then ctx.plain[kind][it.name] = n end
                end
            end
        end
    end
    -- the quest log, when the snapshot has one (nil otherwise: quest advice then stays silent)
    if type(s.quests) == "table" then ctx.quests = s.quests end
    -- learned recipes, per profession, from the profession windows the player opened
    ctx.recipes = {}
    for prof, rec in pairs(list(store.recipes)) do
        if type(rec) == "table" and type(rec.recipes) == "table" then
            local names = {}
            for _, r in ipairs(rec.recipes) do
                if type(r) == "table" and r.learned and type(r.name) == "string" then names[#names + 1] = r.name end
            end
            ctx.recipes[prof] = names
        end
    end
    -- the ranged weapon worn, and the ammunition carried (damage per second, count)
    local ranged = ctx.equipped.INVTYPE_RANGED
    ctx.ranged = type(ranged) == "table" and type(ranged[1]) == "table" and ranged[1].subType or nil
    ctx.ammo = {}
    for _, b in ipairs(list(s.bags)) do
        for _, it in ipairs(list(type(b) == "table" and b.items)) do
            if type(it) == "table" and it.name and it.type == "Projectile" then
                local dps = tonumber((tipFind(it, "Adds ([%d%.]+) damage per second")))
                local need = tonumber(it.requiredLevel) or 0
                if dps and need <= ctx.level then
                    ctx.ammo[it.name] = { kind = it.subType, dps = dps, count = ctx.counts[it.name] or 0 }
                end
            end
        end
    end
    ctx.bestFood, ctx.wantedFoodCount = nil, 0
    for name, f in pairs(ctx.foods) do
        if f.wanted then
            ctx.wantedFoodCount = ctx.wantedFoodCount + f.count
            local best = ctx.bestFood and ctx.foods[ctx.bestFood]
            if not best or f.amount > best.amount or (f.amount == best.amount and name < ctx.bestFood) then ctx.bestFood = name end
        end
    end
    return ctx
end

-- Tooltip advice text is at most this long.
local MAX_NOTE = 48
R.MAX_NOTE = MAX_NOTE

-- Add the first hint that still fits in the tooltip, or none.
local function fitHint(text, ...)
    for i = 1, select("#", ...) do
        local hint = select(i, ...)
        if #text + #hint <= MAX_NOTE then return text .. hint end
    end
    return text
end

-- Last resort for text that is still too long: cut at a word boundary.
local function fitNote(text)
    if type(text) ~= "string" or #text <= MAX_NOTE then return text end
    local cut = text:sub(1, MAX_NOTE - 3):match("^(.*%S)%s") or text:sub(1, MAX_NOTE - 3)
    return (cut:gsub("[%s%p]+$", "")) .. "..."
end

-- Sell to a vendor or list on the auction house, for something the character has no use for.
local function dispose(ctx, item, why)
    local vendor = tonumber(item.sellPriceEach) or 0
    if item.bound then
        if vendor <= 0 then return nil end
        return "sell", why
    end
    local p = ctx.prices[item.name]
    if type(p) == "table" and p.found and type(p.minPrice) == "number" then
        if p.minPrice * 0.95 >= vendor * 2 and p.minPrice > 0 then
            return "auction", why
        end
        if vendor <= 0 then return nil end
        return "sell", why
    end
    if vendor <= 0 then return nil end
    if (tonumber(item.quality) or 0) >= 2 then
        return "auction", fitHint(why, " Check the price first.", " Check price.")
    end
    return "sell", why
end

-- An item the character is too low to use: bank it until then.
local function levelGate(ctx, item)
    local need = tonumber((tipFind(item, "^Requires Level (%d+)"))) or tonumber(item.requiredLevel) or 0
    if need > ctx.level then return "bank", "Use at level " .. need .. "; you are level " .. ctx.level .. "." end
end

local function statName(text)
    text = text:gsub("^your ", ""):gsub("^%l", string.upper)
    if text == "armor" then return "Armor" end
    return text
end

-- What the item's stats are worth to this class: any useful, the first useless, any unknown "Equip:" effect.
local function statsFor(ctx, item)
    local useless = USELESS_STATS[ctx.class or ""] or {}
    local useful, bad, unknown, any = false, nil, false, false
    for _, line in ipairs(list(item.tooltip)) do
        if type(line) == "string" then
            local stat = line:match("^%+%d+ (%a[%a ]*)$")
            if stat then
                any = true
                if useless[stat] then bad = bad or stat else useful = true end
            elseif line:find("^Equip:") then
                any = true
                local known = false
                for _, e in ipairs(EFFECTS) do
                    if line:find(e[1], 1, true) then
                        known = true
                        if e[3][ctx.class or ""] then useful = true else bad = bad or e[2] end
                        break
                    end
                end
                if not known then unknown = true end
            end
        end
    end
    return any, useful, bad, unknown
end

local function className(ctx)
    local c = ctx.className or tostring(ctx.class or "you"):lower():gsub("^%l", string.upper)
    return c
end

-- The first note that fits the tooltip.
local function firstFit(...)
    local last
    for _, text in ipairs({ ... }) do
        if #text <= MAX_NOTE then return text end
        last = text
    end
    return fitNote(last)
end

-- A weapon's stats the class gets something from, by name and amount; nil when it has an effect that cannot be
-- counted ("Chance on hit:", an "Equip:" line other than plain Attack Power, a "Use:" line).
local function weaponStats(ctx, item)
    local useless = USELESS_STATS[ctx.class or ""] or {}
    local out = {}
    for _, line in ipairs(list(item.tooltip)) do
        if type(line) == "string" then
            local n, stat = line:match("^%+(%d+) (%a[%a ]*)$")
            if not n then
                n = line:match("^Equip: %+(%d+) Attack Power%.?$") or line:match("^Equip: Increases attack power by (%d+)%.?$")
                stat = n and "Attack Power"
            end
            if n then
                if not useless[stat] then out[stat] = (out[stat] or 0) + tonumber(n) end
            elseif line:find("^Equip:") or line:find("^Chance on hit:") or line:find("^Use:") then
                return nil
            end
        end
    end
    return out
end

local function hasConsumer(profs, kinds)
    for _, p in ipairs(kinds) do if profs[p] then return p end end
end

local function gearRule(ctx, item)
    local slot = item.equipSlot
    if type(slot) ~= "string" or slot == "" or slot:find("NON_EQUIP") then return nil end
    local sub = item.subType or ""
    -- gathering tools
    if sub == "Fishing Pole" then
        if ctx.profs["Fishing"] then return "carry", "Needed for Fishing.", "tool" end
        return dispose(ctx, item, "You have no Fishing.")
    end
    local tool = TOOLS[item.name]
    if tool then
        if ctx.profs[tool] then return "carry", "Needed for " .. tool .. ".", "tool" end
        if not item.bound then
            for _, o in ipairs(ctx.others) do
                if o.profs[tool] then return "mail", "To " .. o.name .. ", for " .. tool .. ".", "tool" end
            end
        end
        return dispose(ctx, item, "You have no " .. tool .. ".")
    end
    if item.type == "Weapon" and sub == "Miscellaneous" then return nil end   -- a tool not listed above: unknown
    if slot == "INVTYPE_BAG" then
        -- only a plain bag compares with plain bags; a quiver, pouch or special bag holds one kind of item
        if item.type ~= "Container" or sub ~= "Bag" then return nil end
        for _, word in ipairs(SPECIAL_BAG) do
            if item.name:find(word, 1, true) then return nil end
        end
        local n = tonumber((tipFind(item, "(%d+) Slot")))
        if not n then return nil end
        if ctx.bagCount < 4 then return "equip", n .. " slots, and a bag slot is empty.", "bag" end
        if ctx.smallestBag and n > ctx.smallestBag then return "equip", n .. " slots. Replaces your " .. ctx.smallestBag .. "-slot bag.", "bag" end
        if ctx.smallestBag then return dispose(ctx, item, "No bigger than your bags.") end
        return nil
    end
    if slot == "INVTYPE_AMMO" or slot == "INVTYPE_QUIVER" then return nil end
    if item.type ~= "Armor" and item.type ~= "Weapon" then return nil end
    local learn   -- a weapon skill the character must learn first
    -- can this character use it?
    if item.type == "Armor" and ARMOR_KINDS[sub] and slot ~= "INVTYPE_CLOAK" then
        if ctx.armor then
            if not ctx.armor[sub] then return dispose(ctx, item, sub .. " armor; you can't wear it.") end
        elseif CLOTH_ONLY[ctx.class or ""] then
            if sub ~= "Cloth" then return dispose(ctx, item, sub .. " armor; you can't wear it.") end
        else
            return nil
        end
        local best = 0
        for kind in pairs(ctx.armor or {}) do if (ARMOR_KINDS[kind] or 0) > best then best = ARMOR_KINDS[kind] end end
        if best > 0 and ARMOR_KINDS[sub] < best then return nil end   -- lighter armor than the class wears: do not judge
    elseif item.type == "Armor" and sub == "Shields" then
        if not ctx.armor then return nil end
        if not ctx.armor["Shield"] and not ctx.armor["Shields"] then return dispose(ctx, item, "You can't use shields.") end
    elseif item.type == "Weapon" then
        if not ctx.weapons then return nil end
        if not ctx.weapons[sub] then
            local can = CLASS_WEAPONS[sub]
            if not can or not ctx.class then return nil end   -- unknown weapon kind or class: cannot be sure
            if not can[ctx.class] then
                local what = sub == "Thrown" and "thrown weapons" or sub:lower()
                return dispose(ctx, item, className(ctx) .. "s can't use " .. what .. ".")
            end
            learn = sub   -- the class can learn it from a weapon master
        end
        if not WEAPON_DPS_CLASSES[ctx.class or ""] then return nil end   -- casters choose weapons for stats, not damage
    end
    local need = tonumber(item.requiredLevel) or 0
    local worn = ctx.equipped[slotGroup(slot)]
    if item.type == "Weapon" then
        local ds = tipFind(item, "%(([%d%.]+) damage per second%)")
        local dps = tonumber(ds)
        if not dps then return nil end
        local stats = weaponStats(ctx, item)
        if not stats then return nil end
        if learn then need = math.max(need, LEARN_LEVEL[learn] or 0) end
        if not worn or #worn == 0 then
            if learn then
                if need > ctx.level then return "carry", firstFit("Learn " .. learn .. "; equip at level " .. need .. "."), "gear" end
                return "carry", firstFit("Learn " .. learn .. "; that slot is empty.", "Learn " .. learn .. " first."), "gear"
            end
            if need > ctx.level then return "carry", "Equip at level " .. need .. "; that slot is empty.", "gear" end
            return "equip", "That weapon slot is empty.", "gear"
        end
        local ws = tipFind(worn[1], "%(([%d%.]+) damage per second%)")
        local wdps = tonumber(ws)
        if not wdps then return nil end
        local wstats = weaponStats(ctx, worn[1])
        if not wstats then return nil end
        -- damage alone decides only when the stats agree: better needs more damage and no stat lower; worse needs
        -- no more damage and no stat higher. A trade-off cannot be weighed, so it stays silent.
        local more, less = false, false
        for k, v in pairs(stats) do if v > (wstats[k] or 0) then more = true elseif v < (wstats[k] or 0) then less = true end end
        for k, v in pairs(wstats) do if not stats[k] and v > 0 then less = true end end
        if dps > wdps and not less then
            if learn then
                if need > ctx.level then return "carry", firstFit("Learn " .. learn .. "; equip at level " .. need .. "."), "gear" end
                return "carry", firstFit("Learn " .. learn .. ", then equip: " .. ds .. " vs " .. ws .. " DPS.",
                    "Learn " .. learn .. " first: " .. ds .. " vs " .. ws .. " DPS.",
                    "Learn " .. learn .. ", then equip it."), "gear"
            end
            if need > ctx.level then return "carry", "Equip at level " .. need .. ": " .. ds .. " DPS vs " .. ws .. ".", "gear" end
            return "equip", ds .. " DPS vs " .. ws .. " equipped.", "gear"
        end
        if dps <= wdps and not more then
            if learn then
                local word = WEAPON_WORD[worn[1].subType or ""] or "weapon"
                return dispose(ctx, item, firstFit("Your " .. word .. " is better: " .. ws .. " vs " .. ds .. " DPS.",
                    "Yours is better: " .. ws .. " vs " .. ds .. " DPS.", "The weapon you wear is better."))
            end
            return dispose(ctx, item, ds .. " DPS vs " .. ws .. " equipped.")
        end
        return nil
    end
    -- armor: its stats must suit the class before anything else is compared
    local any, useful, bad, unknown = statsFor(ctx, item)
    if any then
        if unknown then return nil end
        if bad and not useful then return dispose(ctx, item, bad .. " is no use to a " .. className(ctx) .. ".") end
    end
    -- then compare with the weakest piece worn in that slot
    if slot == "INVTYPE_FINGER" or slot == "INVTYPE_TRINKET" or slot == "INVTYPE_NECK" or sub == "Miscellaneous" then return nil end
    if not worn or #worn == 0 then
        if need > ctx.level then return "carry", "Equip at level " .. need .. "; that slot is empty.", "gear" end
        return "equip", "Nothing worn in that slot.", "gear"
    end
    local w = worn[1]
    local a, wa = tonumber((tipFind(item, "^(%d+) Armor"))), tonumber((tipFind(w, "^(%d+) Armor")))
    local il, wil = tonumber(item.itemLevel) or 0, tonumber(w.itemLevel) or 0
    local hasStats = tipHas(item, "+") or tipHas(w, "+") or tipHas(item, "Equip:") or tipHas(w, "Equip:")
    if hasStats then
        if il > wil + 2 and (tonumber(item.quality) or 0) >= (tonumber(w.quality) or 0) then
            if need > ctx.level then return "carry", "Equip at level " .. need .. ": item level " .. il .. " vs " .. wil .. ".", "gear" end
            return "equip", "Item level " .. il .. " vs " .. wil .. " worn. Compare stats.", "gear"
        end
        if il + 2 < wil then return dispose(ctx, item, "Item level " .. il .. " vs " .. wil .. " worn.") end
        return nil
    end
    if a and wa then
        if a > wa then
            if need > ctx.level then return "carry", "Equip at level " .. need .. ": " .. a .. " armor vs " .. wa .. ".", "gear" end
            return "equip", a .. " armor vs " .. wa .. " worn. Then sell the old one.", "gear"
        end
        return dispose(ctx, item, a .. " armor vs " .. wa .. " worn.")
    end
    return nil
end

-- Plain food or drink against the character's maximum health or mana, and against the best one carried.
-- Silent when the amount or the maximum is unknown.
-- Restores less than a quarter of the maximum: sell it, or "silent" when it cannot be sold.
local function tooWeak(ctx, item, n, max, kind)
    if n < max * WEAK_RESTORE then
        local a, why = dispose(ctx, item, "Too weak: " .. n .. " of your " .. max .. " " .. kind .. ".")
        return a or "silent", why
    end
end

local function num(text) return tonumber((tostring(text or ""):gsub(",", ""))) end

-- Made for a character more than OUTGROWN levels lower: its fixed bonus no longer proves anything.
local OUTGROWN = 20
local function outgrown(ctx, item)
    local il = tonumber(item.itemLevel)
    return il ~= nil and il > 0 and il + OUTGROWN < ctx.level
end

local function restoreRule(ctx, item, kind, max, verb, otherwise, rule)
    local n = ctx.plain[kind][item.name]
    if not n or not max then return nil end
    local a, why = tooWeak(ctx, item, n, max, kind)
    if a == "silent" then return nil end
    if a then return a, why end
    local best, most = nil, n
    for name, m in pairs(ctx.plain[kind]) do
        if not ctx.plain.wellFed[name] and (m > most or (best and m == most and name < best)) then best, most = name, m end
    end
    if best then
        local more = kind == "health" and " heals more." or " restores more."
        local text = verb .. " first: " .. best .. more
        if #text > MAX_NOTE then text = verb .. " first: you carry a stronger one." end
        return "carry", text, rule
    end
    return "carry", otherwise, rule
end

local function foodRule(ctx, item)
    if tipHas(item, "mana") and not tipHas(item, "health") then
        if NO_MANA[ctx.class or ""] then return dispose(ctx, item, "Mana drink; your class has no mana.") end
        return restoreRule(ctx, item, "mana", ctx.manaMax, "Drink", "Restores mana between fights.", "drink")
    end
    local f = ctx.foods[item.name]
    if f then
        if outgrown(ctx, item) then
            return restoreRule(ctx, item, "health", ctx.healthMax, "Eat", "Food; its buff is too small for you.", "food")
        end
        if not ctx.bestFood then
            if tipHas(item, "experience") then return "carry", "Well Fed: +5% XP from kills for 15 min.", "food" end
            return restoreRule(ctx, item, "health", ctx.healthMax, "Eat", "Food; its buff is no use to you.", "food")
        end
        if item.name == ctx.bestFood then
            local extra = f.count - KEEP_FOOD
            return "carry", "Best food: " .. f.amount .. " " .. tostring(f.stat) .. "."
                .. (extra > 0 and (" Keep " .. KEEP_FOOD .. "; vendor " .. extra .. ".") or ""), "food"
        end
        local best = ctx.foods[ctx.bestFood]
        if f.wanted and ctx.foods[ctx.bestFood].count < KEEP_FOOD then
            return "carry", f.amount .. " " .. tostring(f.stat) .. ". Reserve food.", "food"
        end
        if not tipHas(item, "experience") or (best and ctx.wantedFoodCount >= 5) then
            return dispose(ctx, item, tostring(f.stat or "Its stat") .. " is no use to you; you carry better.")
        end
        return "carry", "Well Fed: +5% XP from kills for 15 min.", "food"
    end
    if tipHas(item, "health") then
        if ctx.bestFood and ctx.wantedFoodCount >= 5 then return dispose(ctx, item, "No buff; you carry better food.") end
        return restoreRule(ctx, item, "health", ctx.healthMax, "Eat", "Plain food. Eat between fights.", "food")
    end
    return nil
end

local function recipeRule(ctx, item)
    if tipHas(item, "Already known") then return dispose(ctx, item, "Already known.") end
    local prof, rank = tipFind(item, "Requires ([%a ]-) %((%d+)%)")
    if not prof then return nil end
    local mine = ctx.profs[prof]
    if mine then
        if mine.rank >= (tonumber(rank) or 0) then return "use", "Learn it now (needs " .. prof .. " " .. rank .. ").", "recipe" end
        return "bank", "Learn at " .. prof .. " " .. rank .. "; you are at " .. mine.rank .. ".", "recipe"
    end
    if not item.bound then
        for _, o in ipairs(ctx.others) do
            if o.profs[prof] then return "mail", "To " .. o.name .. ", for " .. prof .. ".", "recipe" end
        end
    end
    return dispose(ctx, item, "None of your characters has " .. prof .. ".")
end

local function potionRule(ctx, item)
    local mana, health = tipHas(item, "mana"), tipHas(item, "health")
    local kind = (mana and not health and "mana") or (health and not mana and "health") or nil
    if not kind then return nil end
    if kind == "mana" and NO_MANA[ctx.class or ""] then return dispose(ctx, item, "Mana potion; your class has no mana.") end
    local _, top = tipFind(item, "[Rr]estores ([%d,]+) to ([%d,]+) " .. kind)
    top = num(top) or num((tipFind(item, "[Rr]estores ([%d,]+) " .. kind)))
    local max = kind == "mana" and ctx.manaMax or ctx.healthMax
    if not top or not max then return nil end
    local a, why = tooWeak(ctx, item, top, max, kind)
    if a == "silent" then return nil end
    if a then return a, why end
    return "carry", "Emergency use; put it on a bar."
end

local function bandageRule(ctx, item)
    local fa = ctx.profs["First Aid"]
    if not fa then return nil end
    local need = tonumber((tipFind(item, "Requires First Aid %((%d+)%)")))
    if need and need > fa.rank then return "bank", "Needs First Aid " .. need .. "; you are at " .. fa.rank .. "." end
    local heals = num((tipFind(item, "[Hh]eals ([%d,]+) damage")))
    if not heals or not ctx.healthMax then return nil end
    local a, why = tooWeak(ctx, item, heals, ctx.healthMax, "health")
    if a == "silent" then return nil end
    if a then return a, why end
    return "carry", "Use between pulls."
end

-- Every weapon the character has equipped, by its subtype ("Daggers", "Staves", "Guns").
local function wielded(ctx)
    local out = {}
    for _, group in pairs(ctx.equipped) do
        for _, e in ipairs(group) do
            if type(e) == "table" and e.type == "Weapon" and e.subType then out[e.subType] = true end
        end
    end
    return out
end

local function buffRule(ctx, item)
    -- a weapon imbue: only for the weapon it names
    if tipHas(item, "mbue") then
        local text = ""
        for _, line in ipairs(list(item.tooltip)) do if type(line) == "string" then text = text .. " " .. line:lower() end end
        for _, w in ipairs(IMBUE_WEAPONS) do
            if text:find("%f[%a]" .. w[1] .. "%f[%A]") then
                local held, skill = wielded(ctx), false
                for _, sub in ipairs(w[3]) do
                    if held[sub] then return "carry", "For your " .. w[1] .. "; use it before a fight." end
                    if ctx.weapons and ctx.weapons[sub] then skill = true end
                end
                if not ctx.weapons then return nil end
                if skill then return "bank", "For " .. w[2] .. "; you don't wield one." end
                return dispose(ctx, item, "For " .. w[2] .. "; you can't use one.")
            end
        end
        return nil
    end
    -- a stat bonus: only when the class gets something from that stat, and not from an item long outgrown
    local stat
    for _, line in ipairs(list(item.tooltip)) do
        if type(line) == "string" then
            local low = line:lower()
            if low:find("increases") then
                for name in pairs(KNOWN_STATS) do
                    if low:find(name:lower(), 1, true) then stat = name end
                end
            end
        end
    end
    if not stat then return nil end
    if (USELESS_STATS[ctx.class or ""] or {})[stat] then
        return dispose(ctx, item, stat .. " is no use to a " .. className(ctx) .. ".")
    end
    if outgrown(ctx, item) then return nil end
    return "carry", "Use it when it helps; don't hoard it."
end

local function ammoRule(ctx, item)
    if not ctx.weapons then return nil end
    local sub = item.subType or ""
    local fits = (sub == "Arrow" and (ctx.weapons["Bows"] or ctx.weapons["Crossbows"])) or (sub == "Bullet" and ctx.weapons["Guns"])
    if not fits then
        -- a class that can still learn a weapon for it at a weapon master: not proven useless
        local learnable = sub == "Arrow" and { "Bows", "Crossbows" } or sub == "Bullet" and { "Guns" } or {}
        for _, w in ipairs(learnable) do
            if not ctx.class or CLASS_WEAPONS[w][ctx.class] then return nil end
        end
        return dispose(ctx, item, "For a weapon you can't use.")
    end
    if not ctx.ranged then return nil end
    local takes = (ctx.ranged == "Guns" and "Bullet") or ((ctx.ranged == "Bows" or ctx.ranged == "Crossbows") and "Arrow") or nil
    if takes ~= sub then
        if not RANGED_WORD[ctx.ranged] then return nil end
        local wants = sub == "Arrow" and "a bow" or "a gun"
        return "bank", "For " .. wants .. "; you have a " .. RANGED_WORD[ctx.ranged] .. " equipped."
    end
    local gate, why = levelGate(ctx, item)
    if gate then return gate, why end
    local mine = ctx.ammo[item.name]
    if not mine then return "carry", "Ammunition for your weapon." end   -- fits the weapon worn; nothing to compare
    local best, top
    for name, a in pairs(ctx.ammo) do
        if a.kind == sub and a.dps > (top and top.dps or mine.dps) then best, top = name, a end
    end
    if best then
        if top.count >= AMMO_ENOUGH then
            local a2, w2 = dispose(ctx, item, "Weaker than the " .. best .. " you carry.")
            if a2 and #w2 > MAX_NOTE then a2, w2 = dispose(ctx, item, "Weaker than other ammo you carry.") end
            return a2, w2
        end
        local text = "Backup; " .. best .. " hits harder."
        if #text > MAX_NOTE then text = "Backup; you carry stronger ammo." end
        return "carry", text
    end
    return "carry", "Ammunition for your weapon."
end

local function questRule(ctx, item)
    if tipHas(item, "This Item Begins a Quest") then return "quest", "Starts a quest." end
    if not ctx.quests then return nil end
    local name = item.name:lower()
    for _, q in ipairs(ctx.quests) do
        if type(q) == "table" then
            local texts = { q.objectiveText }
            for _, o in ipairs(list(q.objectives)) do texts[#texts + 1] = type(o) == "table" and o.text or o end
            for _, t in ipairs(texts) do
                if type(t) == "string" and t:lower():find(name, 1, true) then
                    local title = tostring(q.title or "")
                    local note = "For " .. title .. "."
                    if title == "" or #note > MAX_NOTE then note = "For a quest in your log." end
                    return "quest", note
                end
            end
        end
    end
    return nil
end

-- A learned recipe of that profession whose name starts with the material's first word (Wool Cloth -> Wool Bandage).
local function usesIt(recipes, item)
    local word = tostring(item.name):match("^(%a+)")
    if not word or #word < 4 then return false end
    for _, r in ipairs(recipes) do
        if r:find("%f[%a]" .. word .. "%f[%A]") then return true end
    end
    return false
end

local function tradeRule(ctx, item)
    if not tipHas(item, "Crafting Reagent") then return nil end
    local kinds = CONSUMERS[item.subType or ""]
    if not kinds then return nil end
    local mine = hasConsumer(ctx.profs, kinds)
    if mine then
        -- the character has a profession that uses this kind of material; it is kept only if a learned recipe uses it
        local checked = false
        for _, p in ipairs(kinds) do
            local recipes = ctx.profs[p] and ctx.recipes[p]
            if recipes then
                checked = true
                if usesIt(recipes, item) then
                    if ctx.freeSlots < TIGHT_BAGS then return "bank", p .. " material; bags are nearly full.", "trade" end
                    return "carry", p .. " material.", "trade"
                end
            end
        end
        if not checked then return nil end
    end
    if not item.bound then
        for _, o in ipairs(ctx.others) do
            local theirs = hasConsumer(o.profs, kinds)
            if theirs then return "mail", "To " .. o.name .. ", for " .. theirs .. ".", "trade" end
        end
    end
    if mine then return nil end
    return dispose(ctx, item, "None of your characters uses it.")
end

-- Advice for one item record from the snapshot. Returns action, note, rule name; or nothing.
function R.advise(ctx, item)
    if type(ctx) ~= "table" or type(item) ~= "table" or not item.name then return nil end
    local t, sub, q = item.type or "", item.subType or "", tonumber(item.quality) or 1
    if item.itemID == 6948 or item.name == "Hearthstone" then return "carry", "Your way home.", "hearthstone" end
    if t == "Quest" or tipHas(item, "Quest Item") or tipHas(item, "This Item Begins a Quest") then
        local a, n = questRule(ctx, item)
        if a then return a, n, "quest" end
        return nil
    end
    local a, n, rule = gearRule(ctx, item)
    if a then return a, n, rule or "gear" end
    if t == "Armor" or t == "Weapon" or t == "Container" then
        return nil
    end
    if t == "Projectile" then
        local a2, n2 = ammoRule(ctx, item)
        if a2 then return a2, n2, "ammo" end
        return nil
    end
    if t == "Recipe" then
        a, n, rule = recipeRule(ctx, item)
        if a then return a, n, rule or "recipe" end
        return nil
    end
    if q == 0 and not tipHas(item, "Crafting Reagent") then
        if (tonumber(item.sellPriceEach) or 0) > 0 then return "sell", "Poor quality. Nothing uses it.", "junk" end
        return nil
    end
    if t == "Consumable" then
        local classes = tipFind(item, "^Classes: (.+)$")
        if classes and ctx.class then
            local mine = false
            for word in classes:gmatch("[^,]+") do
                if word:gsub("%s", ""):upper() == ctx.class then mine = true end
            end
            if not mine then
                a, n = dispose(ctx, item, "Only usable by " .. classes .. ".")
                if a then return a, n, "class" end
                return nil
            end
        end
        local handlers = {
            ["Food & Drink"] = { foodRule, "food" }, Potions = { potionRule, "potion" }, Bandages = { bandageRule, "bandage" },
            Elixirs = { buffRule, "buff" }, Scrolls = { buffRule, "buff" },
        }
        local h = handlers[sub]
        if not h then return nil end
        -- a mana item for a class without mana is never worth keeping, whatever its level
        local mana = tipHas(item, "mana") and not tipHas(item, "health")
        if not (mana and NO_MANA[ctx.class or ""]) then
            local gate, why = levelGate(ctx, item)
            if gate then return gate, why, h[2] end
        end
        a, n, rule = h[1](ctx, item)
        if a then return a, n, rule or h[2] end
        return nil
    end
    if t == "Trade Goods" or t == "Reagent" then
        a, n, rule = tradeRule(ctx, item)
        if a then return a, n, rule or "trade" end
        return nil
    end
    return nil
end

local LOW_DURABILITY = 25   -- percent; the same as automatic updates use

-- A worn piece's durability: "broken" at 0, "low" at a quarter or less, else nothing; and the percent.
local function condition(e)
    local cur, max = tonumber(e.durability), tonumber(e.durabilityMax)
    if not cur or not max or max <= 0 then return nil end
    local pct = math.floor(100 * cur / max + 0.5)
    if cur <= 0 then return "broken", 0 end
    if 100 * cur / max <= LOW_DURABILITY then return "low", pct end
    return nil, pct
end

-- Advice for everything the character carries or has banked, by item name.
function R.adviseAll(db, charKey)
    local ctx = R.context(db, charKey)
    if not ctx then return {}, nil end
    local out = {}
    local store = db.characters[charKey]
    local function run(bags)
        for _, b in ipairs(list(bags)) do
            for _, it in ipairs(list(type(b) == "table" and b.items)) do
                if type(it) == "table" and it.name and not out[it.name] then
                    local ok, a, n, rule = pcall(R.advise, ctx, it)
                    if ok and a then out[it.name] = { a, fitNote(n), rule } end
                end
            end
        end
    end
    for _, e in ipairs(list(store.snapshot.equipment)) do   -- worn pieces: only their durability (issue #62)
        if type(e) == "table" and e.name and not out[e.name] then
            local cond, pct = condition(e)
            if cond == "broken" then out[e.name] = { "repair", "Broken (0 durability). Repair it now.", "repair" }
            elseif cond == "low" then out[e.name] = { "repair", "Durability " .. pct .. "%. Repair soon.", "repair" } end
        end
    end
    run(store.snapshot.bags)
    run(type(store.bank) == "table" and store.bank.bags or nil)
    return out, ctx
end

-------------------------------------------------------------------------------
-- Gear status (issue #62): for every equipment slot, what is worn, how far it is behind the
-- character's level, its durability, and empty slots that something in the bags can fill now.
-- Worked out from the snapshot alone; anything it cannot tell is left out.
-------------------------------------------------------------------------------

local GEAR_SLOTS = {
    { "Head", "Head" }, { "Neck", "Neck" }, { "Shoulder", "Shoulders" }, { "Back", "Back" }, { "Chest", "Chest" },
    { "Wrist", "Wrists" }, { "Hands", "Hands" }, { "Waist", "Waist" }, { "Legs", "Legs" }, { "Feet", "Feet" },
    { "Finger1", "Ring 1" }, { "Finger2", "Ring 2" }, { "Trinket1", "Trinket 1" }, { "Trinket2", "Trinket 2" },
    { "MainHand", "Main hand" }, { "OffHand", "Off hand" }, { "Ranged", "Ranged" },
}
R.GEAR_SLOTS = GEAR_SLOTS
local WEAPON_SLOTS = { MainHand = "main hand", OffHand = "off hand", Ranged = "ranged" }
local WEAPON_WORDS = { MainHand = "main hand weapon", OffHand = "off-hand item", Ranged = "ranged weapon" }
-- Which slots an item from the bags can go in. A one-handed weapon goes in the main hand only:
-- the off hand needs Dual Wield, which the snapshot does not show.
local FITS = {
    INVTYPE_HEAD = { "Head" }, INVTYPE_NECK = { "Neck" }, INVTYPE_SHOULDER = { "Shoulder" }, INVTYPE_CLOAK = { "Back" },
    INVTYPE_CHEST = { "Chest" }, INVTYPE_ROBE = { "Chest" }, INVTYPE_WRIST = { "Wrist" }, INVTYPE_HAND = { "Hands" },
    INVTYPE_WAIST = { "Waist" }, INVTYPE_LEGS = { "Legs" }, INVTYPE_FEET = { "Feet" },
    INVTYPE_FINGER = { "Finger1", "Finger2" }, INVTYPE_TRINKET = { "Trinket1", "Trinket2" },
    INVTYPE_WEAPON = { "MainHand" }, INVTYPE_WEAPONMAINHAND = { "MainHand" }, INVTYPE_2HWEAPON = { "MainHand" },
    INVTYPE_WEAPONOFFHAND = { "OffHand" }, INVTYPE_SHIELD = { "OffHand" }, INVTYPE_HOLDABLE = { "OffHand" },
    INVTYPE_RANGED = { "Ranged" }, INVTYPE_RANGEDRIGHT = { "Ranged" }, INVTYPE_THROWN = { "Ranged" },
    INVTYPE_RELIC = { "Ranged" },
}
local BEHIND, FAR_BEHIND = 6, 12      -- levels between the item's level and the character's
R.BEHIND, R.FAR_BEHIND, R.LOW_DURABILITY = BEHIND, FAR_BEHIND, LOW_DURABILITY
local RESURRECTION_SICKNESS = 15007

-- The level an item is meant for: its required level, or about its item level less five for
-- items with no level requirement (the original game's quest rewards sit about there).
local function itemLevelFor(e)
    local req, il = tonumber(e.requiredLevel), tonumber(e.itemLevel)
    if req and req > 1 then return req end
    if il then return math.max(1, il - 5) end
    return req
end

-- Can the character put this bag item on now? Only when the snapshot shows it can.
local function canWear(ctx, it)
    if (tonumber(it.requiredLevel) or 999) > ctx.level then return false end
    local t, sub = it.type, it.subType or ""
    local classes = tipFind(it, "^Classes: (.+)$")
    if classes then
        if not ctx.class then return false end
        local mine = false
        for word in classes:gmatch("[^,]+") do if word:gsub("%s", ""):upper() == ctx.class then mine = true end end
        if not mine then return false end
    end
    if t == "Weapon" then
        if sub == "Fishing Pole" or sub == "Miscellaneous" then return false end
        return ctx.weapons ~= nil and ctx.weapons[sub] == true
    end
    if t ~= "Armor" then return false end
    if sub == "Shields" then return ctx.armor ~= nil and (ctx.armor["Shield"] or ctx.armor["Shields"]) == true end
    if ARMOR_KINDS[sub] and sub ~= "Cloth" and it.equipSlot ~= "INVTYPE_CLOAK" then
        return ctx.armor ~= nil and ctx.armor[sub] == true
    end
    return true
end

local function plural(n, one, many) return n .. " " .. (n == 1 and one or many) end

function R.gearStatus(db, charKey)
    local ctx = R.context(db, charKey)
    if not ctx then return nil end
    local s = db.characters[charKey].snapshot
    local bySlot = {}
    for _, e in ipairs(list(s.equipment)) do
        if type(e) == "table" and e.slotName then bySlot[e.slotName] = e end
    end
    local st = { level = ctx.level, slots = {}, broken = {}, low = {}, behind = {}, fillNow = {}, warnings = {} }
    local used, rows = {}, {}
    for i, def in ipairs(GEAR_SLOTS) do
        local key, label = def[1], def[2]
        local e, row = bySlot[key], { slot = key, label = label, order = i }
        if e then
            row.item, row.quality, row.qualityName = e.name, e.quality, e.qualityName
            row.itemLevel, row.requiredLevel = e.itemLevel, e.requiredLevel
            local lvl = itemLevelFor(e)
            if lvl then
                row.behind = math.max(0, ctx.level - lvl)
                row.verdict = (row.behind >= FAR_BEHIND and "far behind") or (row.behind >= BEHIND and "behind") or "on level"
                if row.behind >= BEHIND then st.behind[#st.behind + 1] = key end
            end
            row.durability, row.durabilityMax = e.durability, e.durabilityMax
            local cond, pct = condition(e)
            row.condition, row.durabilityPercent = cond, pct
            if cond == "broken" then st.broken[#st.broken + 1] = key elseif cond == "low" then st.low[#st.low + 1] = key end
        else
            row.empty = true
            local main = bySlot.MainHand
            if key == "OffHand" and type(main) == "table" and main.equipSlot == "INVTYPE_2HWEAPON" then
                row.normal = true
            else
                for _, b in ipairs(list(s.bags)) do
                    for _, it in ipairs(list(type(b) == "table" and b.bag ~= 5 and b.items)) do
                        if not row.fill and type(it) == "table" and it.name and not used[it] then
                            for _, k in ipairs(FITS[it.equipSlot or ""] or {}) do
                                if k == key and canWear(ctx, it) then row.fill = it.name; used[it] = true; break end
                            end
                        end
                    end
                end
                if row.fill then st.fillNow[#st.fillNow + 1] = { slot = key, item = row.fill } end
            end
        end
        rows[#rows + 1] = row
    end
    -- broken pieces first, then nearly broken, then the rest in slot order
    local rank = { broken = 1, low = 2 }
    table.sort(rows, function(a, b)
        local ra, rb = rank[a.condition] or 3, rank[b.condition] or 3
        if ra ~= rb then return ra < rb end
        return a.order < b.order
    end)
    for _, r in ipairs(rows) do r.order = nil; st.slots[#st.slots + 1] = r end
    for _, a in ipairs(list(type(s.auras) == "table" and s.auras.debuffs)) do
        if type(a) == "table" and (a.spellID == RESURRECTION_SICKNESS or a.name == "Resurrection Sickness") then
            st.resurrectionSickness = true
        end
    end
    -- warnings: one sentence each, most urgent first
    local labels, brokenArmor = {}, {}
    for _, def in ipairs(GEAR_SLOTS) do labels[def[1]] = def[2] end
    for _, def in ipairs(GEAR_SLOTS) do
        for _, k in ipairs(st.broken) do
            if k == def[1] then
                if WEAPON_SLOTS[k] then
                    st.warnings[#st.warnings + 1] = "Your " .. WEAPON_WORDS[k] .. " is broken. Repair it."
                else
                    brokenArmor[#brokenArmor + 1] = labels[k]
                end
            end
        end
    end
    if #brokenArmor > 0 then st.warnings[#st.warnings + 1] = "Broken: " .. table.concat(brokenArmor, ", ") .. ". Repair first." end
    if st.resurrectionSickness then st.warnings[#st.warnings + 1] = "Resurrection Sickness: rest until it ends." end
    for _, f in ipairs(st.fillNow) do
        st.warnings[#st.warnings + 1] = "Equip " .. f.item .. " from your bags: your " .. labels[f.slot]:lower() .. " slot is empty."
    end
    -- the summary: how far behind, then the one thing to do first
    local worn, behindN, worst = 0, #st.behind, nil
    for _, r in ipairs(st.slots) do
        if r.verdict then worn = worn + 1 end
        if WEAPON_SLOTS[r.slot] and r.verdict == "far behind" and (not worst or r.behind > worst.behind) then worst = r end
    end
    local lead, good
    if worn == 0 then
        lead, good = "You wear no gear the add-on can judge", false
    elseif behindN == 0 then
        lead, good = "Your gear is on level", true
    else
        lead = plural(behindN, "piece is", "pieces are") .. " behind your level"
        if worst then lead = lead .. ", your " .. WEAPON_WORDS[worst.slot] .. " by " .. worst.behind .. " levels" end
        good = false
    end
    if #st.broken > 0 then
        st.summary = lead .. (good and ", but " or ", and ") .. plural(#st.broken, "piece is", "pieces are") .. " broken. Repair first."
    elseif st.resurrectionSickness then
        st.summary = lead .. ". Rest until Resurrection Sickness ends."
    elseif #st.fillNow > 0 then
        st.summary = lead .. ". Equip " .. st.fillNow[1].item .. " from your bags."
    elseif #st.low > 0 then
        st.summary = lead .. (good and ", but " or ", and ") .. plural(#st.low, "piece is", "pieces are") .. " nearly broken. Repair soon."
    else
        st.summary = lead .. "."
    end
    return st
end
