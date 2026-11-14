"""Single-player stories on the big night-time map (no pygame here).

  Di's Night Raid   - you are Di the kitten: steal 5 treasures for your nest before dawn,
                      while Walter (computer) and the owners look for you.
  Walter's Good Boy - you are Walter the fox: catch the stray kitten 3 times before dawn,
                      without making a mess, or Janis puts you in the carrier.
"""
import math
import random

import logic
from logic import (ACT_COOLDOWN, CAT_SPEED, CATCH_DIST, FOX_SPEED, Game, Item, Shards, VASE_DELAY,
                   cell_center, cell_of, dist, dist_to, is_floor)

STORY_TIME = 300.0       # the night lasts 5 minutes
# Di's Night Raid
DI_LIVES = 3
SNACK_BONUS = 10.0       # a fish gives Di 10 more seconds of night
CARRY_SLOW = 0.85        # carrying a treasure slows Di down a little
NEST_RADIUS = 40
SAFE_TIME = 3.0          # after being sent back to the nest nobody can catch her for a moment
AI_FOX_SPEED = 120       # the computer Walter is a bit slower than Di...
AI_FOX_SIGHT = 150       # ...and in the dark he only sees so far
AI_FOX_MEMORY = 3.0
AI_FOX_REACT = 0.5       # "?" ... "!" - he needs a moment to realise it's the kitten
NIGHT_NOTICE = {"janis": {"fox": 170, "cat": 70}, "yolanta": {"cat": 120, "fox": 90}}   # owners at night
# Walter's Good Boy
CATCHES_TO_WIN = 3
AI_CAT_SPEED = 150       # the computer Di runs like a normal cat (Walter is faster), but she's sly
AI_CAT_SIGHT = 230
DI_REAPPEAR = 3.0
ZOOMIES = (1.35, 1.2, 6.0)   # the computer Di's burst of speed: x1.35 for 1.2 s, every 6 s        # after a catch Di slips out of the cat flap and sneaks back in elsewhere
BAD_TO_CARRIER = 3       # broken vases before Janis loses patience
SNIFF_TIME = 3.0
SNIFF_COOLDOWN = 7.0
TRAIL_EVERY = 0.2
TRAIL_LEN = 40           # 8 s of paw prints

NONE = {"dx": 0, "dy": 0, "act": False, "summon": False}


class Treasure:
    def __init__(self, key, name, cell):
        self.key, self.name, self.cell = key, name, cell
        self.state = "home"          # home | carried | nest

    @property
    def pos(self):
        return cell_center(*self.cell)


def step_toward(g, body, tx, ty):
    """Direction (dx, dy) along the shortest path from body to the point."""
    start, goal = cell_of(body), (int(tx // logic.TILE), int(ty // logic.TILE))
    nxt = g._next_cell(start, goal)
    if nxt is None:
        px, py = tx, ty
    else:
        cx, cy = cell_center(*start)
        nx, ny = cell_center(*nxt)
        px, py = (nx, cy) if nxt[0] != start[0] else (cx, ny)
    dx, dy = px - body.x, py - body.y
    return (dx > 2) - (dx < -2), (dy > 2) - (dy < -2)


def floor_cells():
    return [(c, r) for r in range(logic.ROWS) for c in range(logic.COLS) if logic.MAP[r][c] == "."]


class StoryGame(Game):
    def __init__(self, mode, seed=None):
        self.mode = mode                         # "di" or "walter"
        super().__init__(seed=seed, level="story", round_time=STORY_TIME)

    # ------------------------------------------------------------------
    def new_round(self, level=None):
        super().new_round("story")
        L = logic.LEVEL
        self.blackouts = []                      # it's night anyway
        self.fish = []
        self.snacks = [Item(*cell_center(*c)) for c in L["snacks"]]
        self.snacks_got = 0
        self.passages = L["passages"]
        self.pass_cd = 0.0
        self.result = None                       # {"win": bool, "reason": str, "stars": int}
        self.last_events = []
        self.nest = cell_center(*L["nest"])
        self.cat.safe = 0.0
        self._was_held = False
        self.res_notice = NIGHT_NOTICE
        if self.mode == "di":
            self.player = "cat"
            self.lives = DI_LIVES
            self.treasures = [Treasure(*t) for t in L["treasures"]]
            self.carried = None
            self.fox.speed = AI_FOX_SPEED
            self.ai = FoxAI(self)
        else:
            self.player = "fox"
            self.catches = 0
            self.bad = 0
            self.times_in_carrier = 0
            self.sniff_t = self.sniff_cd = 0.0
            self.trail, self.trail_timer = [], 0.0
            self.cat.speed = AI_CAT_SPEED
            self.cat.zoom_t = self.cat.zoom_cd = 0.0
            self.cat_away = 0.0
            self._place_di_far()
            for n in self.npcs:                  # Walter's own family doesn't chase him...
                n.ignore["fox"] = 1e9
            self.ai = CatAI(self)

    @property
    def dark(self):
        return True                              # the whole story happens at night

    @property
    def dark_warning(self):
        return False

    def player_body(self):
        return self.cat if self.player == "cat" else self.fox

    def _place_di_far(self):
        dist_map, _ = self._bfs(cell_of(self.fox))
        cands = [c for c, d in dist_map.items() if d >= 18 and is_floor(*c)] or floor_cells()
        self.cat.x, self.cat.y = cell_center(*self.rng.choice(cands))
        self.cat.hidden, self.cat.ward, self.cat.hold, self.cat.sleep = False, None, 0.0, 0.0

    # --- the step ------------------------------------------------------
    def step(self, dt, inp):
        self.events = []
        if self.result:
            return
        if self.countdown > 0:
            self.countdown -= dt
            return
        self.elapsed += dt
        self.time_left -= dt
        if self.time_left <= 0:
            self.time_left = 0
            self._finish(False, "dawn")
            return

        ai = self.ai.think(dt)
        if self.player == "cat":
            ci, fi = dict(NONE, **inp), ai
        else:
            ci, fi = ai, dict(NONE, **inp)
            if fi.get("summon"):                 # Walter's perk here is his nose
                fi["summon"] = False
                if self.sniff_cd <= 0 and self.fox_free():
                    self.sniff_t, self.sniff_cd = SNIFF_TIME, SNIFF_COOLDOWN
                    self.events.append(("sniff", self.fox.x, self.fox.y))
            self.sniff_t = max(0.0, self.sniff_t - dt)
            self.sniff_cd = max(0.0, self.sniff_cd - dt)
        self.pass_cd = max(0.0, self.pass_cd - dt)
        self.cat.safe = max(0.0, self.cat.safe - dt)

        for p in list(self.pending):             # vase noise -> one of the owners comes
            if self.elapsed >= p[0]:
                self.pending.remove(p)
                if any((s.c, s.r) == p[1] for s in self.shards) and not self._vase_responder(p[1]):
                    self.pending.append([self.elapsed + 0.5, p[1]])

        if self.mode == "di":
            self.cat.speed = CAT_SPEED * (CARRY_SLOW if self.carried else 1.0)
            self._update_cat(dt, ci)
        elif self.cat_away > 0:
            self.cat_away -= dt
            if self.cat_away <= 0:
                self._place_di_far()
                self.events.append(("di_back", self.cat.x, self.cat.y))
        else:
            cat = self.cat                       # the computer Di's zoomies
            cat.zoom_t, cat.zoom_cd = max(0.0, cat.zoom_t - dt), max(0.0, cat.zoom_cd - dt)
            if ci.get("summon") and cat.zoom_cd <= 0:
                cat.zoom_t, cat.zoom_cd = ZOOMIES[1], ZOOMIES[2]
                self.events.append(("zoomies", cat.x, cat.y))
            ci["summon"] = False
            cat.speed = AI_CAT_SPEED * (ZOOMIES[0] if cat.zoom_t > 0 else 1.0)
            self._update_cat(dt, ci)
        self._update_fox(dt, fi)
        self._update_doors(dt)
        self._update_items(dt)
        if not self.result:
            self._update_wardrobes(dt)
        if not self.result:
            self._update_npcs(dt)
        if self.result:
            return
        for b in [self.cat, self.fox] + self.npcs:
            if b.moving:
                b.anim += dt * getattr(b, "anim_rate", 1.0)

        self._story_rules(dt)
        cat, fox = self.cat, self.fox
        away = self.mode == "walter" and self.cat_away > 0
        if (not self.result and not cat.hidden and not away and cat.safe <= 0
                and self.fox_free() and dist(cat, fox) < CATCH_DIST):
            self._on_catch()
        self.last_events = list(self.events)

    def _update_items(self, dt):
        self.fish_timer = 1e9                    # the 2-player fish are off; we have our own snacks
        super()._update_items(dt)

    def _story_rules(self, dt):
        cat, fox = self.cat, self.fox
        me = self.player_body()
        for s in list(self.snacks):              # fish snacks
            if not getattr(me, "hidden", False) and dist(me, s) < 20:
                self.snacks.remove(s)
                self.snacks_got += 1
                if self.mode == "di":
                    self.time_left += SNACK_BONUS
                self.events.append(("snack", s.x, s.y))
        if self.mode == "di":
            # the owners caught Di: they take the treasure back and carry her out to the boiler room
            if cat.hold > 0 and self.carried:
                self.carried.state = "home"
                self.carried = None
                self.events.append(("taken", cat.x, cat.y))
            if self._was_held and cat.hold <= 0:
                cat.x, cat.y = self.nest
                cat.safe = SAFE_TIME
                self.events.append(("put_back", cat.x, cat.y))
            self._was_held = cat.hold > 0
            if self.carried and dist_to(cat, *self.nest) < NEST_RADIUS:
                self.carried.state = "nest"
                self.events.append(("stashed", cat.x, cat.y))
                self.carried = None
                if all(t.state == "nest" for t in self.treasures):
                    self._finish(True, "treasures")
        else:
            self.trail_timer -= dt
            if self.trail_timer <= 0:
                self.trail_timer = TRAIL_EVERY
                if not cat.hidden and self.cat_away <= 0:
                    self.trail.append((cat.x, cat.y))
                    self.trail = self.trail[-TRAIL_LEN:]
            if fox.dash_t > 0:                   # crashing into a vase while dashing
                for v in self.vases:
                    if not v.broken and dist_to(fox, *v.center) < 38:
                        self._walter_breaks(v)

    def _walter_breaks(self, v):
        v.broken = True
        cells = [(v.c + dc, v.r + dr) for dc, dr in ((0, 1), (0, -1), (1, 0), (-1, 0)) if is_floor(v.c + dc, v.r + dr)]
        if cells:
            c = min(cells, key=lambda c: dist_to(self.fox, *cell_center(*c)))
            self.shards.append(Shards(*c))
            self.pending.append([self.elapsed + VASE_DELAY, c])
        self.bad += 1
        self.events.append(("crash", *v.center))
        self.events.append(("bad", self.fox.x, self.fox.y))
        if self.bad >= BAD_TO_CARRIER:
            self.bad = 0
            j = self.npc("janis")
            if j and not j.carrying:
                self.times_in_carrier += 1
                self.events.append(("npc_gone", j.x, j.y))
                j.x, j.y = self.fox.x, self.fox.y
                j.holding, j.carrying = 0.0, True
                j.goal_cell = logic.LEVEL["carrier"]
                j.goal = Item(*cell_center(*j.goal_cell))
                self.fox.hold, self.fox.held_by, self.fox.dash_t = 1.0, "janis", 0.0
                self.events.append(("helper_in_janis", j.x, j.y))
                self.events.append(("to_carrier", j.x, j.y))

    # --- secret passages and treasures (Di's action key) ----------------
    def _cat_action(self):
        cat = self.cat
        if self.pass_cd <= 0:
            for a, b in self.passages:
                for src, dst in ((a, b), (b, a)):
                    if dist_to(cat, *cell_center(*src)) < 24:
                        self.events.append(("passage", cat.x, cat.y))
                        cat.x, cat.y = cell_center(*dst)
                        self.pass_cd, cat.act_cd = 1.0, ACT_COOLDOWN
                        self.events.append(("passage", cat.x, cat.y))
                        return
        if self.mode == "di" and self.carried is None:
            for t in self.treasures:
                if t.state == "home" and dist_to(cat, *t.pos) < 38:
                    t.state, self.carried, cat.act_cd = "carried", t, ACT_COOLDOWN
                    self.events.append(("pickup", *t.pos))
                    return
        super()._cat_action()

    # --- catches and the end -------------------------------------------
    def _win(self, who, reason):
        if reason in ("caught", "wardrobe"):     # Walter got Di (from the wardrobe sniffing rule)
            self._on_catch()

    def _on_catch(self):
        cat = self.cat
        if self.mode == "di":
            if cat.safe > 0:
                return
            self.lives -= 1
            if self.carried:
                self.carried.state = "home"
                self.carried = None
            self.events.append(("di_caught", cat.x, cat.y))
            if self.lives <= 0:
                self._finish(False, "caught")
                return
            cat.hidden, cat.ward, cat.hold = False, None, 0.0
            cat.x, cat.y = self.nest
            cat.safe = SAFE_TIME
            self.ai.lose_track(SAFE_TIME + 1.0)
        else:
            self.catches += 1
            self.events.append(("walter_catch", cat.x, cat.y))
            if self.catches >= CATCHES_TO_WIN:
                self._finish(True, "catches")
                return
            cat.hidden, cat.ward, cat.hold = True, None, 0.0
            self.cat_away = DI_REAPPEAR

    def _finish(self, win, reason):
        stars = 0
        if win:
            stars = 1
            if self.mode == "di":
                stars += (self.lives == DI_LIVES) + (self.time_left >= 60)
            else:
                stars += (self.times_in_carrier == 0) + (not self.snacks)
        self.result = {"win": win, "reason": reason, "stars": stars}
        self.winner = "cat" if (win == (self.mode == "di")) else "fox"
        self.events.append(("story_end", self.player_body().x, self.player_body().y))


# --- the computer Walter (in Di's story) ---------------------------------
class FoxAI:
    def __init__(self, g):
        self.g = g
        self.state = "patrol"
        self.goal = None
        self.last_seen = None
        self.mem = 0.0
        self.wait = 0.0
        self.calm = 0.0
        self.saw = False
        self.alert = 0.0         # 0..AI_FOX_REACT while noticing
        self.cells = floor_cells()

    def lose_track(self, t):
        self.state, self.goal, self.calm, self.saw = "patrol", None, t, False

    def think(self, dt):
        g, fox, cat = self.g, self.g.fox, self.g.cat
        out = dict(NONE)
        if not g.fox_free() or fox.eat > 0:
            return out
        self.calm = max(0.0, self.calm - dt)
        sees = (self.calm <= 0 and not cat.hidden and cat.safe <= 0 and cat.hold <= 0
                and g._sees(fox, cat, AI_FOX_SIGHT))
        if self.state != "chase":            # noticing takes a moment
            self.alert = min(AI_FOX_REACT, self.alert + dt) if sees else max(0.0, self.alert - dt)
            if sees and self.alert < AI_FOX_REACT:
                fox.facing = 1 if cat.x > fox.x else -1
                return out                   # stops and stares: "?"
            if sees:
                g.events.append(("spotted", fox.x, fox.y))
        for kind, x, y in g.last_events:
            if kind == "crash" and self.state in ("patrol", "search"):
                self.state, self.goal, self.wait = "noise", (x, y), 0.0
        if sees:
            self.state, self.last_seen, self.mem = "chase", (cat.x, cat.y), AI_FOX_MEMORY
        elif self.state == "chase":
            if cat.hidden and self.saw and cat.ward is not None:      # saw her dive into a wardrobe
                self.state, self.goal, self.wait = "sniff", cell_center(*cat.ward.front), 0.0
            else:
                self.mem -= dt
                if self.mem <= 0:
                    self.state, self.goal, self.wait = "search", self.last_seen, 0.0
                    self.alert = 0.0
        self.saw = sees

        if self.state == "chase":
            tx, ty = (cat.x, cat.y) if sees else self.last_seen
            out["dx"], out["dy"] = step_toward(g, fox, tx, ty)
            if sees and dist(fox, cat) < 70 and fox.dash_cd <= 0:
                out["act"] = True
            if not sees and math.hypot(fox.x - tx, fox.y - ty) < 10:
                self.state, self.goal, self.wait = "search", (tx, ty), 0.0
            return out
        if self.state in ("sniff", "search", "noise"):
            gx, gy = self.goal
            if math.hypot(fox.x - gx, fox.y - gy) > 8:
                out["dx"], out["dy"] = step_toward(g, fox, gx, gy)
            else:
                self.wait += dt                  # sniffing / looking around
                if self.wait > (1.6 if self.state == "sniff" else 2.0):
                    self.state, self.goal = "patrol", None
            return out
        # patrol: wander from room to room
        if self.goal is None or math.hypot(fox.x - self.goal[0], fox.y - self.goal[1]) < 10:
            if self.goal is not None and self.wait < 0.8:
                self.wait += dt
                return out
            self.goal, self.wait = cell_center(*g.rng.choice(self.cells)), 0.0
        out["dx"], out["dy"] = step_toward(g, fox, *self.goal)
        return out


# --- the computer Di (in Walter's story) ---------------------------------
class CatAI:
    def __init__(self, g):
        self.g = g
        self.goal = None
        self.wait = 0.0
        self.scared = 0.0
        self.hide_t = 0.0
        self.moved = False
        self.dm = None
        self.cm = None
        self.dm_t = 0.0
        self.refuge = None
        self.pass_block = 0.0
        self.cells = floor_cells()

    def think(self, dt):
        g, cat, fox = self.g, self.g.cat, self.g.fox
        out = dict(NONE)
        if g.cat_away > 0 or cat.hold > 0 or cat.sleep > 0:
            return out
        if cat.hidden and cat.ward is not None:          # in a wardrobe
            if cat.travel > 0:
                return out
            self.hide_t -= dt
            fx, fy = cell_center(*cat.ward.front)
            near = math.hypot(fox.x - fx, fox.y - fy) < 110
            if near and not self.moved:                  # Walter is coming: sneak to another wardrobe
                self.moved = True
                ax, ay = fx - fox.x, fy - fox.y
                if abs(ax) > abs(ay):
                    out["dx"] = 1 if ax > 0 else -1
                else:
                    out["dy"] = 1 if ay > 0 else -1
            elif self.hide_t <= 0 and not near:
                out["act"] = True
            return out
        self.moved = False
        self.pass_block = max(0.0, self.pass_block - dt)
        for kind, x, y in g.last_events:
            if kind == "passage":                # just came through: don't hop straight back
                self.pass_block = 4.0
        sees = g._sees(cat, fox, AI_CAT_SIGHT)
        if sees:
            self.scared = 2.5
        self.scared = max(0.0, self.scared - dt)
        if self.scared > 0:
            return self._flee(dt, out)
        # roaming
        if self.goal is None or math.hypot(cat.x - self.goal[0], cat.y - self.goal[1]) < 10:
            if self.goal is not None and self.wait < 1.0:
                self.wait += dt
                return out
            self.goal, self.wait = cell_center(*g.rng.choice(self.cells)), 0.0
        out["dx"], out["dy"] = step_toward(g, cat, *self.goal)
        return out

    def _flee(self, dt, out):
        g, cat, fox = self.g, self.g.cat, self.g.fox
        d = dist(cat, fox)
        self.dm_t -= dt
        if self.dm is None or self.dm_t <= 0:            # path distances from Walter and from Di
            self.dm, _ = g._bfs(cell_of(fox))
            self.cm, _ = g._bfs(cell_of(cat))
            self.dm_t = 0.25
            self.refuge = self._pick_refuge()
        # tricks right here: a secret passage, a wardrobe, a door to slam, a vase in Walter's way
        if d < 110 and cat.zoom_cd <= 0:
            out["summon"] = True                 # zoomies!
        if cat.act_cd <= 0:
            if g.pass_cd <= 0 and self.pass_block <= 0:
                for a, b in g.passages:
                    for src in (a, b):
                        if dist_to(cat, *cell_center(*src)) < 22:
                            out["act"] = True
                            self.refuge = None
                            return out
            if cat.ward_cd <= 0 and self.refuge and self.refuge[1] == "ward" \
                    and dist_to(cat, *cell_center(*self.refuge[0])) < 14:
                out["act"] = True
                self.hide_t = g.rng.uniform(3.0, 5.0)
                self.refuge = None
                return out
            if d > 64:
                for door in g.doors.values():
                    if door.open and dist_to(cat, *door.center) < 46 and not g._overlaps_tile(cat, door.c, door.r) \
                            and dist_to(fox, *door.center) > dist_to(cat, *door.center):
                        out["act"] = True                # slam it in Walter's face
                        return out
            if d < 150:
                for v in g.vases:
                    if not v.broken and dist_to(cat, *v.center) < 44 and g.rng.random() < 0.05:
                        out["act"] = True
                        return out
        if self.refuge:                                   # run for the hiding place
            out["dx"], out["dy"] = step_toward(g, cat, *cell_center(*self.refuge[0]))
            return out
        # otherwise: to the neighbouring cell furthest from Walter (by the path)
        cc = cell_of(cat)
        opts = [(cc[0] + a, cc[1] + b) for a, b in ((1, 0), (-1, 0), (0, 1), (0, -1))
                if not g.solid(cc[0] + a, cc[1] + b)]
        if not opts:
            return out
        best = max(opts, key=lambda c: self.dm.get(c, 0) + g.rng.random() * 0.4)
        cx, cy = cell_center(*cc)
        bx, by = cell_center(*best)
        tx, ty = (bx, cy) if best[0] != cc[0] else (cx, by)
        out["dx"], out["dy"] = (tx - cat.x > 2) - (tx - cat.x < -2), (ty - cat.y > 2) - (ty - cat.y < -2)
        return out

    def _pick_refuge(self):
        """The closest wardrobe or secret passage Di can reach well before Walter."""
        g, cat = self.g, self.g.cat
        spots = [] if self.pass_block > 0 else [(p, "pass") for pair in g.passages for p in pair]
        if cat.ward_cd <= 0:
            spots += [(w.front, "ward") for w in g.wardrobes]
        best = None
        for cell, kind in spots:
            mine, his = self.cm.get(cell), self.dm.get(cell)
            if mine is None or his is None or mine > 14 or mine * 1.0 >= his * 0.8:
                continue
            if best is None or mine < best[0]:
                best = (mine, cell, kind)
        return (best[1], best[2]) if best else None
