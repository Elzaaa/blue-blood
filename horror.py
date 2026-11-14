"""The horror nights: hide-and-seek in the dark manor (no pygame here).

  Bath Time - you are Walter. Janis has run a bath and is looking for you.
  Dress-Up  - you are Di. Yolanta has a frilly bonnet ready and is looking for you.
  Nightmare - either story with BOTH owners hunting.

Find the three things that unlock the back door in the kitchen (a brass key, the oil can
for the rusty bolt and the missing door knob) and get out. They hear you: running steps,
creaky floorboards, doors and vases. Sneak, hide in wardrobes, use the secret passages.
"""
import math

import logic
from logic import (ACT_COOLDOWN, ACT_REACH, CAT_SPEED, FOX_SPEED, SNIFF_TIME, Game, Item,
                   cell_center, cell_of, dist, dist_to, is_floor)

LIVES = 3                # chances: caught three times and the night is over
SNEAK_MULT = 0.5         # sneaking is slow but silent
CARRY_MULT = 0.9         # carrying something slows you a little
SAFE_TIME = 3.0          # after waking up nobody grabs you for a moment
SCARE_TIME = 1.8         # the "GOTCHA" moment
CATCH_DIST = 24
PLAYER_LIGHT = 105       # how far you see in the dark

# noise radii (px): a hunter within this distance hears it (half as far through walls)
STEP_NOISE, STEP_EVERY = 90, 0.32
CREAK_LOUD, CREAK_SOFT = 300, 110
DOOR_LOUD, DOOR_SOFT = 190, 70
VASE_NOISE = 560
UNLOCK_NOISE = 220
WARD_NOISE = 80
CREAKS = 38              # creaky floorboards on the map

HUNTER = {               # speeds in px/s; chase speed is a share of the player's running speed
    "janis": dict(patrol=55, hunt=90, chase=0.76, sight=200, sense=50, lantern=70),
    "yolanta": dict(patrol=58, hunt=95, chase=0.76, sight=190, sense=50, lantern=60),
}
CONE = math.radians(55)  # half the angle they look across
REACT = 0.7             # "?" -> "!": a moment before they charge
KNOW_TIME = 0.6          # after losing sight they still know where you went for this long
SEARCH_TIME = 5.0
CHECK_CHANCE = 0.45      # searching next to a wardrobe: chance they open it

THINGS = [("key", "the brass key"), ("oil", "the oil can"), ("knob", "the door knob")]

MODES = {
    "bath": dict(player="fox", hunters=["janis"], title="BATH TIME"),
    "dressup": dict(player="cat", hunters=["yolanta"], title="DRESS-UP"),
}

LINES = {   # (hunter, prey) -> what they say when they spot you / hear you / search / catch you
    ("janis", "fox"): dict(spot=["There you are, Walter!", "Bath time, young man!", "Walter! Come here this instant!"],
                           hear=["Walter? Is that you?", "I heard that, my boy.", "What was that noise?"],
                           search=["Where's my good boy?", "The water's getting cold, Walter...",
                                   "I've got the rubber duck..."],
                           catch="BATH TIME!"),
    ("janis", "cat"): dict(spot=["You again, little stray!", "Stop right there!"],
                           hear=["Who's there?", "Is that the stray?"],
                           search=["Here, kitty... Yolanta wants you.", "I'll find you, you know."],
                           catch="GOT YOU, LITTLE STRAY!"),
    ("yolanta", "cat"): dict(spot=["Kitty-kitty-kitty!", "Come to Grandma, darling!", "There's my pretty kitty!"],
                             hear=["Was that you, kitty?", "Who's there, sweetheart?", "Pspspsps..."],
                             search=["Your little bonnet is waiting...", "Pspspsps... come out, darling.",
                                     "Grandma has a frilly dress for you..."],
                             catch="WHO'S A PRETTY KITTY?!"),
    ("yolanta", "fox"): dict(spot=["Walter, darling! Janis is looking for you!", "There you are, my boy!"],
                             hear=["Walter? Is that you, dear?", "What was that?"],
                             search=["Walter, dear... bath time!", "Come out, come out..."],
                             catch="FOUND YOU, DARLING!"),
}

NONE = {"dx": 0, "dy": 0, "act": False, "summon": False, "sneak": False}


class Thing:
    def __init__(self, key, name, cell):
        self.key, self.name = key, name
        self.x, self.y = cell_center(*cell)
        self.state = "floor"            # floor | carried | used
        self.seen = False               # shows on the minimap once you've spotted it


class HorrorGame(Game):
    def __init__(self, mode, nightmare=False, seed=None):
        self.mode = mode
        self.nightmare = nightmare
        super().__init__(seed=seed, level="horror", round_time=None)

    # ------------------------------------------------------------------
    def new_round(self, level=None):
        super().new_round("horror")
        L = logic.LEVEL
        spec = MODES[self.mode]
        self.title = spec["title"]
        self.player = spec["player"]
        self.blackouts, self.fish, self.beds, self.shards = [], [], [], []
        self.chicken, self.chicken_timer = None, 1e9
        self.snacks = []
        self.passages = L["passages"]
        self.pass_cd = 0.0
        self.countdown = 1e9               # the intro waits for a key press (main sets it to 0)
        self.result = None
        self.lives = LIVES
        self.safe = 0.0
        self.scare, self.scare_by = 0.0, None
        self.says = []
        self.sneaking = False
        self.noises = []                   # this frame's noises: (x, y, radius, kind)
        self.step_t = 0.0
        self.caught_n = 0
        self.start = cell_center(*L["start"])
        self.door_cells = L["front_door"]
        dc = self.door_cells
        self.exit = ((dc[0][0] + dc[-1][0] + 1) / 2 * logic.TILE, (dc[0][1] + 1.5) * logic.TILE)
        self.locks = {k: False for k, _ in THINGS}

        me = self.me = self.cat if self.player == "cat" else self.fox
        other = self.fox if self.player == "cat" else self.cat
        other.x = other.y = -4000.0        # the other animal isn't in this story
        self.cat.hidden = self.player != "cat"
        me.x, me.y = self.start
        me.hidden, me.ward, me.act_cd, me.hold, me.sleep = False, None, 0.0, 0.0, 0.0
        me.speed = CAT_SPEED if self.player == "cat" else FOX_SPEED
        self.base_speed = me.speed
        self.fox.hidden = self.player != "fox"
        self.carried = None
        self.last_cell = cell_of(me)

        for d in self.doors.values():      # some doors are shut tonight
            d.open = self.rng.random() > 0.4
        self._place_things()
        self._place_creaks()
        kinds = ["janis", "yolanta"] if self.nightmare else spec["hunters"]
        self.npcs = []
        self.hunters = []
        for kind in kinds:
            n = logic.Npc(kind, 0, 0, HUNTER[kind]["patrol"], 1e9)
            n.mode = "patrol"
            self.npcs.append(n)
            self.hunters.append(Hunter(self, n))
        self._place_hunters()

    # --- setting up the night ---------------------------------------------
    def _floor(self):
        return [(c, r) for r in range(logic.ROWS) for c in range(logic.COLS) if logic.MAP[r][c] == "."]

    def _place_things(self):
        dmap, _ = self._bfs(cell_of(self.me))
        start_room = logic.room_of(*cell_of(self.me))

        def against_something(c, r):
            return any(logic.MAP[r + b][c + a] not in ".D" for a, b in ((1, 0), (-1, 0), (0, 1), (0, -1)))
        cands = [c for c in self._floor() if c in dmap and against_something(*c)
                 and logic.room_of(*c) not in (start_room, "gallery", "kitchen")
                 and all(c not in pair for pair in self.passages)]
        self.things, used_rooms = [], set()
        for key, name in THINGS:
            opts = [c for c in cands if logic.room_of(*c) not in used_rooms] or cands
            cell = self.rng.choice(opts)
            used_rooms.add(logic.room_of(*cell))
            self.things.append(Thing(key, name, cell))

    def _place_creaks(self):
        floor = [c for c in self._floor() if math.hypot(*(a - b for a, b in zip(cell_center(*c), self.start))) > 90]
        taken = {cell_of(t) for t in self.things}
        hot = [c for c in floor if logic.room_of(*c) == "gallery"
               or any(logic.MAP[c[1] + b][c[0] + a] == "D" for a, b in ((1, 0), (-1, 0), (0, 1), (0, -1)))]
        self.creaks = set()
        while len(self.creaks) < CREAKS:
            pool = hot if self.rng.random() < 0.45 else floor
            c = self.rng.choice(pool)
            if c not in taken:
                self.creaks.add(c)

    def _place_hunters(self):
        dmap, _ = self._bfs(cell_of(self.me))
        far = [c for c, d in dmap.items() if d >= 26 and is_floor(*c)] or list(dmap)
        used = []
        for h in self.hunters:
            opts = [c for c in far if all(abs(c[0] - u[0]) + abs(c[1] - u[1]) > 14 for u in used)] or far
            c = self.rng.choice(opts)
            used.append(c)
            h.n.x, h.n.y = cell_center(*c)
            h.reset()

    @property
    def dark(self):
        return True

    @property
    def dark_warning(self):
        return False

    def player_body(self):
        return self.me

    def fox_free(self):
        return False                                   # the base game's fox rules are off

    # --- the step ------------------------------------------------------
    def step(self, dt, inp):
        self.events = []
        self.says = []                                # what the hunters say this frame: (who, line, x, y)
        if self.result or self.countdown > 0:
            return
        if self.scare > 0:                            # GOTCHA!
            self.scare -= dt
            if self.scare <= 0:
                self._wake_up()
            return
        self.elapsed += dt
        self.safe = max(0.0, self.safe - dt)
        self.pass_cd = max(0.0, self.pass_cd - dt)
        inp = dict(NONE, **inp)
        self._update_player(dt, inp)
        if self.result:
            return
        for w in self.wardrobes:
            w.cool = max(0.0, w.cool - dt)
        for h in self.hunters:
            h.think(dt)
            if self.scare > 0:
                break
        self.noises = []
        for b in [self.me] + self.npcs:
            if b.moving:
                b.anim += dt * getattr(b, "anim_rate", 1.0)
        if self.scare <= 0 and not self.me.hidden and self.safe <= 0:
            for h in self.hunters:
                if dist(h.n, self.me) < CATCH_DIST:
                    self._caught(h)
                    break

    def noise(self, x, y, radius, kind):
        self.noises.append((x, y, radius, kind))
        self.events.append(("noise_" + kind, x, y))

    def _update_player(self, dt, inp):
        me = self.me
        me.act_cd = max(0.0, me.act_cd - dt)
        sneak = bool(inp.get("sneak"))
        self.sneaking = sneak
        if me.hidden:
            me.moving = False
            if inp.get("act") and me.act_cd <= 0:
                self._leave_wardrobe(sneak)
            return
        speed = self.base_speed * (SNEAK_MULT if sneak else 1.0) * (CARRY_MULT if self.carried else 1.0)
        mx, my = self._norm(inp.get("dx", 0), inp.get("dy", 0))
        self._move(me, mx, my, speed, dt)
        if self.carried:
            self.carried.x, self.carried.y = me.x, me.y
        if me.moving and not sneak:
            self.step_t -= dt
            if self.step_t <= 0:
                self.step_t = STEP_EVERY
                self.noise(me.x, me.y, STEP_NOISE, "step")
        cell = cell_of(me)
        if cell != self.last_cell:
            self.last_cell = cell
            if cell in self.creaks:
                self.noise(me.x, me.y, CREAK_SOFT if sneak else CREAK_LOUD, "creak_soft" if sneak else "creak")
        for t in self.things:                             # spotting things in your light
            if not t.seen and t.state == "floor" and dist_to(me, t.x, t.y) < PLAYER_LIGHT:
                t.seen = True
        if inp.get("act") and me.act_cd <= 0:
            self._action(sneak)

    # --- the action key: whatever is closest -----------------------------
    def _action(self, sneak):
        me = self.me
        cands = []
        if dist_to(me, *self.exit) < 60:
            cands.append((0, "exit", None))
        for t in self.things:
            if t.state == "floor" and dist_to(me, t.x, t.y) < 36:
                cands.append((dist_to(me, t.x, t.y) - 10, "thing", t))
        if self.pass_cd <= 0:
            for a, b in self.passages:
                for src, dst in ((a, b), (b, a)):
                    d = dist_to(me, *cell_center(*src))
                    if d < 24:
                        cands.append((d - 5, "pass", dst))
        for w in self.wardrobes:
            d = dist_to(me, *w.center)
            if d < ACT_REACH:
                cands.append((d, "ward", w))
        for v in self.vases:
            if not v.broken and dist_to(me, *v.center) < logic.VASE_REACH:
                cands.append((dist_to(me, *v.center), "vase", v))
        for d in self.doors.values():
            dd = dist_to(me, *d.center)
            if dd < ACT_REACH:
                cands.append((dd + 6, "door", d))
        if not cands:
            if self.carried:                              # nothing around: put it down
                self._drop()
                me.act_cd = ACT_COOLDOWN
            return
        _, kind, obj = min(cands, key=lambda c: c[0])
        me.act_cd = ACT_COOLDOWN
        if kind == "exit":
            self._use_exit()
        elif kind == "thing":
            if self.carried:
                self._drop()
            obj.state, self.carried, obj.seen = "carried", obj, True
            self.events.append(("pickup", obj.x, obj.y))
        elif kind == "pass":
            self.events.append(("passage", me.x, me.y))
            me.x, me.y = cell_center(*obj)
            self.last_cell = cell_of(me)
            if self.carried:
                self.carried.x, self.carried.y = me.x, me.y
            self.pass_cd = 1.0
            self.events.append(("passage", me.x, me.y))
            for h in self.hunters:                        # they lose your trail at the passage
                h.lost = KNOW_TIME
        elif kind == "ward":
            me.hidden, me.ward = True, obj
            me.x, me.y = cell_center(*obj.front)
            self.events.append(("ward_in", *obj.center))
            if not sneak:
                self.noise(me.x, me.y, WARD_NOISE, "ward")
            for h in self.hunters:                        # did anyone see you climb in?
                h.saw_hide = h.state == "chase" or (h.sees_player(ignore_hidden=True))
        elif kind == "vase":
            obj.broken = True
            self.events.append(("crash", *obj.center))
            self.noise(*obj.center, VASE_NOISE, "vase")
        elif kind == "door":
            if obj.open and any(self._overlaps_tile(b, obj.c, obj.r) for b in [me] + self.npcs):
                self.events.append(("blocked", *obj.center))
                return
            obj.open = not obj.open
            self.events.append(("open" if obj.open else "close", *obj.center))
            self.noise(*obj.center, DOOR_SOFT if sneak else DOOR_LOUD, "door")

    def _drop(self):
        t, me = self.carried, self.me
        t.state, t.x, t.y = "floor", me.x, me.y
        self.carried = None
        self.events.append(("drop", me.x, me.y))

    def _use_exit(self):
        if all(self.locks.values()):
            self._finish(True, "escaped")
            return
        if self.carried:
            t = self.carried
            self.locks[t.key] = True
            t.state = "used"
            self.carried = None
            self.events.append(("unlock_" + t.key, *self.exit))
            self.noise(*self.exit, UNLOCK_NOISE, "unlock")
            if all(self.locks.values()):
                self.events.append(("door_free", *self.exit))
        else:
            self.events.append(("locked", *self.exit))

    def _leave_wardrobe(self, sneak):
        me = self.me
        w = me.ward
        me.hidden, me.ward = False, None
        me.x, me.y = cell_center(*w.front)
        me.act_cd = ACT_COOLDOWN
        self.last_cell = cell_of(me)
        self.events.append(("ward_out", *w.center))
        if not sneak:
            self.noise(me.x, me.y, WARD_NOISE, "ward")

    # --- caught! ------------------------------------------------------------
    def _caught(self, h):
        me = self.me
        self.lives -= 1
        self.caught_n += 1
        self.scare, self.scare_by = SCARE_TIME, h.n.kind
        if self.carried:
            self._drop()
        if me.hidden:
            me.hidden, me.ward = False, None
        me.moving = False
        self.events.append(("scare", me.x, me.y))

    def _wake_up(self):
        if self.lives <= 0:
            self._finish(False, "caught")
            return
        me = self.me
        me.x, me.y = self.start
        me.hidden, me.ward = False, None
        self.last_cell = cell_of(me)
        self.safe = SAFE_TIME
        self._place_hunters()
        self.events.append(("wake", me.x, me.y))

    def _finish(self, win, reason):
        stars = 0
        if win:
            stars = 1 + (self.caught_n == 0) + (self.elapsed <= 300)
        self.result = {"win": win, "reason": reason, "stars": stars}
        self.winner = self.player if win else "hunter"
        self.events.append(("story_end", self.me.x, self.me.y))

    def lines(self, kind):
        return LINES[(kind, self.player)]

    # --- for the heartbeat ----------------------------------------------------
    def danger(self):
        """0..1: how close the nearest hunter is (1 = right behind you or chasing)."""
        best = 0.0
        for h in self.hunters:
            if h.state == "chase":
                return 1.0
            d = dist(h.n, self.me)
            best = max(best, min(1.0, max(0.0, (320 - d) / 240)))
        return best


class Hunter:
    """Janis or Yolanta looking for you: they stroll, listen, look, search and check wardrobes."""

    def __init__(self, g, n):
        self.g, self.n = g, n
        self.cfg = HUNTER[n.kind]
        self.cells = g._floor()
        self.reset()

    def reset(self):
        n = self.n
        self.state = "patrol"
        self.goal = None
        self.wait = 0.0
        self.alert = 0.0
        self.last_seen = None
        self.lost = 0.0
        self.search_t = 0.0
        self.center = None
        self.ward = None
        self.saw_hide = False
        self.checked = set()
        self.say_cd = 2.0
        self.look = 0.0
        n.hx, n.hy = 1.0, 0.0
        n.moving = False
        n.holding = 0.0
        n.door_t = 0.0
        n.mode = "patrol"

    # --- senses ------------------------------------------------------------
    def sees_player(self, ignore_hidden=False):
        g, n, me = self.g, self.n, self.g.me
        if (me.hidden and not ignore_hidden) or g.safe > 0:
            return False
        d = dist(n, me)
        if d > self.cfg["sight"] or not g._sees(n, me, self.cfg["sight"]):
            return False
        if d <= self.cfg["sense"]:
            return True
        vx, vy = (me.x - n.x) / d, (me.y - n.y) / d
        return vx * n.hx + vy * n.hy >= math.cos(CONE)

    def hears(self, x, y, radius):
        g, n = self.g, self.n
        d = math.hypot(n.x - x, n.y - y)
        if d > radius:
            return False
        return d <= radius * 0.5 or g._sees(n, Item(x, y), radius)    # walls muffle the sound

    def say(self, what, force=False):
        if self.say_cd > 0 and not force:
            return
        self.say_cd = 4.0
        lines = self.g.lines(self.n.kind)[what]
        self.g.says.append((self.n.kind, self.g.rng.choice(lines), self.n.x, self.n.y))

    # --- the brain -------------------------------------------------------------
    def think(self, dt):
        g, n, me = self.g, self.n, self.g.me
        self.say_cd = max(0.0, self.say_cd - dt)
        sees = self.sees_player()
        if sees:
            if self.state != "chase":
                self.alert += dt
                self._face(me.x - n.x, me.y - n.y)
                n.moving = False
                if self.alert < REACT:
                    n.mode = "alert"                       # "?"
                    return
                self.say("spot", force=True)
                g.events.append(("spotted", n.x, n.y))
            self.state, self.last_seen, self.lost = "chase", (me.x, me.y), 0.0
        else:
            self.alert = max(0.0, self.alert - dt * 0.5)
            if me.hidden and me.ward is not None and self.saw_hide and self.state != "check":
                self._start_check(me.ward)                 # saw you dive into that wardrobe
            elif self.state == "chase":
                self.lost += dt
                if self.lost < KNOW_TIME and not me.hidden:
                    self.last_seen = (me.x, me.y)          # still hears where you're running
        if self.state not in ("chase", "check"):
            loudest = None
            for x, y, radius, kind in g.noises:
                if self.hears(x, y, radius) and (loudest is None or radius > loudest[2]):
                    loudest = (x, y, radius)
            if loudest:
                if self.state != "investigate":
                    self.say("hear")
                self.state, self.goal, self.wait = "investigate", (loudest[0], loudest[1]), 0.0
        n.mode = self.state

        px, py = n.x, n.y
        getattr(self, "_" + self.state)(dt)
        mx, my = n.x - px, n.y - py
        if abs(mx) + abs(my) > 0.01:
            self._face(mx, my)
        elif self.state in ("search", "patrol", "investigate"):
            self.look += dt * 1.8                          # standing: looking around
            a = math.atan2(n.hy, n.hx) + math.sin(self.look) * dt * 2.2
            n.hx, n.hy = math.cos(a), math.sin(a)

    def _face(self, dx, dy):
        l = math.hypot(dx, dy)
        if l > 0.001:
            self.n.hx, self.n.hy = dx / l, dy / l
            if abs(dx) > 0.01:
                self.n.facing = 1 if dx > 0 else -1

    def _go(self, x, y, speed, dt):
        n = self.n
        n.speed = speed
        self.g._chase(n, Item(x, y), dt)
        return math.hypot(n.x - x, n.y - y) < 8

    def _chase(self, dt):
        n = self.n
        speed = self.g.base_speed * self.cfg["chase"]
        if self._go(*self.last_seen, speed, dt) and not self.sees_player():
            self._start_search(self.last_seen)

    def _investigate(self, dt):
        if self._go(*self.goal, self.cfg["hunt"], dt):
            self._start_search(self.goal)

    def _start_search(self, at):
        self.state, self.center, self.search_t, self.goal, self.wait = "search", at, SEARCH_TIME, None, 0.0
        self.checked = set()
        self.say("search")

    def _search(self, dt):
        g, n = self.g, self.n
        self.search_t -= dt
        if self.search_t <= 0:
            self.state, self.goal = "patrol", None
            return
        if self.goal is None:
            if self.wait > 0:
                self.wait -= dt
                n.moving = False
                return
            near = [w for w in g.wardrobes if w not in self.checked
                    and dist_to(n, *cell_center(*w.front)) < 150]
            if near and g.rng.random() < CHECK_CHANCE:
                self._start_check(min(near, key=lambda w: dist_to(n, *w.center)))
                return
            cx, cy = self.center
            c0 = (int(cx // logic.TILE), int(cy // logic.TILE))
            opts = [c for c in self.cells if abs(c[0] - c0[0]) + abs(c[1] - c0[1]) <= 5]
            self.goal = cell_center(*g.rng.choice(opts)) if opts else self.center
        if self._go(*self.goal, self.cfg["hunt"] * 0.8, dt):
            self.goal, self.wait = None, g.rng.uniform(0.4, 1.0)

    def _start_check(self, w):
        self.state, self.ward, self.wait = "check", w, 0.0
        self.saw_hide = False
        self.checked.add(w)

    def _check(self, dt):
        g, n, me = self.g, self.n, self.g.me
        w = self.ward
        fx, fy = cell_center(*w.front)
        if not self._go(fx, fy, self.cfg["hunt"], dt):
            return
        n.moving = False
        self._face(w.center[0] - n.x, w.center[1] - n.y)
        w.sniff += dt
        if w.sniff >= SNIFF_TIME * 1.4:
            w.sniff = 0.0
            if me.hidden and me.ward is w:
                me.hidden, me.ward = False, None
                me.x, me.y = fx, fy
                g._caught(self)
                return
            g.events.append(("empty", *w.center))
            self.state, self.center, self.goal = "search", (fx, fy), None
            self.search_t = max(self.search_t, 2.0)

    def _patrol(self, dt):
        g, n = self.g, self.n
        if self.goal is None:
            if self.wait > 0:
                self.wait -= dt
                n.moving = False
                return
            me = g.me                                       # they drift towards where you are
            if g.rng.random() < 0.35:
                opts = [c for c in self.cells if math.hypot(*(a - b for a, b in zip(cell_center(*c), (me.x, me.y)))) < 360]
            else:
                opts = self.cells
            self.goal = cell_center(*g.rng.choice(opts or self.cells))
        if self._go(*self.goal, self.cfg["patrol"], dt):
            self.goal, self.wait = None, g.rng.uniform(0.8, 2.2)
            if g.rng.random() < 0.25:
                self.say("search")
