"""Blue Blood — the cat runs, the fox chases. A two-player game on one keyboard.

Run on desktop:     python main.py
Build for browser:  pygbag blueblood   (from the parent folder; see README)
"""
import asyncio
import json
import os
import sys
import math
import random

import pygame

import sprites
import levels
import logic
from logic import (COLS, ROWS, TILE, BLACKCAT_COOLDOWN, DASH_COOLDOWN,
                   FISH_WIN, FOX_HEARTS, GRAN_COOLDOWN, GRAN_HOLD, SCRATCH_TIME,
                   SNIFF_TIME, WARD_MAX, JANIS_HOLD, JANIS_KISS, CARRIER_TAPS, Game, cell_center)

HUD_H = 48
W, H = COLS * TILE, ROWS * TILE + HUD_H
WINS_NEEDED = 3

# --- controls: each player gets their own side of the keyboard ----------
# Physical keys (scancodes) are used, so it works with any keyboard layout.
SIDES = [
    dict(up=pygame.KSCAN_W, down=pygame.KSCAN_S, left=pygame.KSCAN_A, right=pygame.KSCAN_D,
         act=(pygame.KSCAN_E, pygame.KSCAN_SPACE), summon=(pygame.KSCAN_Q,),
         names=("WASD", "E", "Q"), move=("W", "A", "S", "D")),
    dict(up=pygame.KSCAN_UP, down=pygame.KSCAN_DOWN, left=pygame.KSCAN_LEFT, right=pygame.KSCAN_RIGHT,
         act=(pygame.KSCAN_PERIOD, pygame.KSCAN_RETURN, pygame.KSCAN_KP_0, pygame.KSCAN_L),
         summon=(pygame.KSCAN_SLASH, pygame.KSCAN_RSHIFT, pygame.KSCAN_KP_1, pygame.KSCAN_K),
         names=("Arrows", ".", "/"), move=("UP", "LEFT", "DOWN", "RIGHT")),
]
PLAYER = ["Player 1", "Player 2"]
# True: the cat always plays on WASD + E + Q and the fox on the arrows, players swap seats.
# False: each player keeps their side of the keyboard and the keys swap with the roles.
CONTROLS = {"follow_role": True}
TIMERS = [90, 180, None]               # round length options; None = no timer
SETTINGS = {"timer": 90, "nightmare": False}


def timer_label(t):
    return "off" if t is None else f"{t // 60}:{t % 60:02d}"

CAT_COL = (222, 172, 128)
FOX_COL = (255, 128, 48)
PINK = (240, 140, 180)

# --- the manor is drawn in manor.py ---------------------------------------
import manor  # noqa: E402
import story  # noqa: E402
import horror  # noqa: E402
import sfx  # noqa: E402
import net  # noqa: E402
from manor import DOOR_C, DOOR_D, GOLD, build_background, draw_fire  # noqa: E402


# --- the original "House" look (toggle with T in the menu) -----------------
STYLE = {"name": "manor"}       # "manor" or "classic" (simple house)
CLASSIC_DOOR = ((150, 86, 40), (110, 60, 28), (240, 210, 90))
MANOR_DOOR = (DOOR_C, DOOR_D, GOLD)


def build_background_classic():
    MAP = logic.MAP
    wood, wood_d = (214, 186, 140), (190, 160, 116)
    tile_a, tile_b = (206, 210, 220), (178, 186, 202)
    wall, wall_top = (66, 54, 78), (104, 88, 120)

    def kind(c, r):
        ch = MAP[r][c]
        if ch in ".,":
            return ch
        for dc, dr in ((1, 0), (-1, 0), (0, 1), (0, -1)):
            if 0 <= c + dc < COLS and 0 <= r + dr < ROWS and MAP[r + dr][c + dc] in ".,":
                return MAP[r + dr][c + dc]
        return "."

    COLS, ROWS = logic.COLS, logic.ROWS
    bg = pygame.Surface((COLS * TILE, ROWS * TILE))
    for r in range(ROWS):
        for c in range(COLS):
            ch = MAP[r][c]
            x, y = c * TILE, r * TILE
            if ch == "#":
                pygame.draw.rect(bg, wall, (x, y, TILE, TILE))
                for k in range(0, TILE, 8):
                    pygame.draw.line(bg, (56, 46, 66), (x, y + k), (x + TILE, y + k))
                    off = 8 if (k // 8 + c) % 2 else 0
                    pygame.draw.line(bg, (56, 46, 66), (x + off + 4, y + k), (x + off + 4, y + k + 8))
                    pygame.draw.line(bg, (56, 46, 66), (x + off + 20, y + k), (x + off + 20, y + k + 8))
                if r + 1 < ROWS and MAP[r + 1][c] != "#":
                    pygame.draw.rect(bg, wall_top, (x, y + TILE - 6, TILE, 6))
                continue
            if kind(c, r) == ",":
                for i in range(2):
                    for j in range(2):
                        col = tile_a if (i + j) % 2 == 0 else tile_b
                        pygame.draw.rect(bg, col, (x + i * 16, y + j * 16, 16, 16))
            else:
                rnd = random.Random(c * 97 + r * 31)
                pygame.draw.rect(bg, wood, (x, y, TILE, TILE))
                for k in range(4):
                    yy = y + k * 8
                    pygame.draw.line(bg, wood_d, (x, yy), (x + TILE, yy))
                    off = rnd.randint(0, TILE)
                    pygame.draw.line(bg, wood_d, (x + off, yy), (x + off, yy + 8))
            if ch in "fktoTLBdaPruxcSIRbheygHn":
                pygame.draw.rect(bg, (60, 40, 24), (x + 2, y + 4, 28, 26), border_radius=3)
                pygame.draw.rect(bg, (140, 92, 52), (x + 3, y + 3, 26, 24), border_radius=3)
                pygame.draw.rect(bg, (176, 124, 76), (x + 3, y + 3, 26, 6), border_radius=3)
                pygame.draw.circle(bg, (230, 200, 120), (x + 16, y + 18), 2)
            elif ch == "v":
                pygame.draw.rect(bg, (90, 56, 30), (x + 14, y + 18, 4, 12))
                pygame.draw.ellipse(bg, (60, 40, 24), (x + 2, y + 13, 28, 12))
                pygame.draw.ellipse(bg, (170, 112, 64), (x + 3, y + 12, 26, 10))
            elif ch == "s":
                pygame.draw.rect(bg, (90, 30, 40), (x + 1, y + 6, 30, 24), border_radius=6)
                pygame.draw.rect(bg, (190, 60, 70), (x + 2, y + 5, 28, 22), border_radius=6)
                pygame.draw.rect(bg, (220, 90, 100), (x + 6, y + 8, 20, 10), border_radius=4)
            elif ch == "b":
                pygame.draw.rect(bg, (40, 50, 90), (x + 1, y + 1, 30, 30))
                pygame.draw.rect(bg, (80, 110, 200), (x + 2, y + 2, 28, 28))
                if r > 0 and MAP[r - 1][c] == "#":
                    pygame.draw.rect(bg, (245, 245, 250), (x + 5, y + 4, 22, 10), border_radius=4)
            elif ch == "p":
                pygame.draw.rect(bg, (150, 70, 40), (x + 10, y + 18, 12, 11))
                pygame.draw.circle(bg, (30, 110, 50), (x + 16, y + 13), 10)
                pygame.draw.circle(bg, (60, 160, 70), (x + 13, y + 10), 5)
    return bg


def draw_door(surf, d, t):
    DOOR_C, DOOR_D, KNOB = MANOR_DOOR if STYLE["name"] == "manor" else CLASSIC_DOOR
    x, y = d.c * TILE, d.r * TILE + HUD_H
    if d.open:
        if d.horizontal:
            pygame.draw.rect(surf, DOOR_D, (x, y, 4, TILE))
            pygame.draw.rect(surf, DOOR_D, (x + TILE - 4, y, 4, TILE))
            pygame.draw.rect(surf, DOOR_C, (x + 4, y, 4, TILE - 6))
        else:
            pygame.draw.rect(surf, DOOR_D, (x, y, TILE, 4))
            pygame.draw.rect(surf, DOOR_D, (x, y + TILE - 4, TILE, 4))
            pygame.draw.rect(surf, DOOR_C, (x, y + 4, TILE - 6, 4))
        return
    shake = 0
    if d.scratch > 0:
        shake = int(math.sin(t * 60) * 2 * min(1, d.scratch / SCRATCH_TIME + 0.3))
    rect = pygame.Rect(x + shake, y, TILE, TILE)
    pygame.draw.rect(surf, DOOR_D, rect)
    pygame.draw.rect(surf, DOOR_C, rect.inflate(-4, -4))
    for k in (10, 21):
        if d.horizontal:
            pygame.draw.line(surf, DOOR_D, (rect.x + k, rect.y + 2), (rect.x + k, rect.bottom - 3))
        else:
            pygame.draw.line(surf, DOOR_D, (rect.x + 2, rect.y + k), (rect.right - 3, rect.y + k))
    pygame.draw.circle(surf, KNOB, (rect.right - 7, rect.centery), 3)
    if d.scratch > 0:
        n = int(d.scratch / SCRATCH_TIME * 4) + 1
        for i in range(n):
            xx = rect.x + 7 + i * 5
            pygame.draw.line(surf, (60, 30, 10), (xx, rect.y + 8), (xx + 4, rect.y + 22), 2)
        bar(surf, x, y - 7, TILE, 5, d.scratch / SCRATCH_TIME, FOX_COL)


def draw_wardrobe(surf, w, i, t, rustle):
    x, y = w.c * TILE, w.r * TILE + HUD_H
    if rustle:
        x += int(math.sin(t * 23 + i * 1.9) * 1.6)
    body = pygame.Rect(x + 2, y - 12, 28, 42)
    if STYLE["name"] == "classic":
        pygame.draw.rect(surf, (54, 34, 20), body, border_radius=2)
        pygame.draw.rect(surf, (128, 82, 46), body.inflate(-4, -4), border_radius=2)
        pygame.draw.rect(surf, (150, 100, 58), (body.x + 2, body.y + 2, body.w - 4, 5))
        pygame.draw.line(surf, (54, 34, 20), (body.centerx, body.y + 8), (body.centerx, body.bottom - 3), 2)
        pygame.draw.circle(surf, (236, 206, 110), (body.centerx - 4, body.centery + 4), 2)
        pygame.draw.circle(surf, (236, 206, 110), (body.centerx + 4, body.centery + 4), 2)
        if w.sniff > 0:
            bar(surf, x, y - 20, TILE, 5, w.sniff / SNIFF_TIME, FOX_COL)
        return
    pygame.draw.rect(surf, (72, 50, 34), body, border_radius=2)
    pygame.draw.rect(surf, (138, 100, 68), body.inflate(-4, -4), border_radius=2)
    pygame.draw.rect(surf, (158, 120, 84), (body.x + 1, body.y, body.w - 2, 6))
    pygame.draw.line(surf, GOLD, (body.x + 1, body.y + 6), (body.right - 2, body.y + 6))
    for px in (body.x + 4, body.centerx + 2):
        pygame.draw.rect(surf, (106, 76, 50), (px, body.y + 10, 10, body.h - 15), 1)
    pygame.draw.line(surf, (72, 50, 34), (body.centerx, body.y + 8), (body.centerx, body.bottom - 3), 2)
    pygame.draw.circle(surf, GOLD, (body.centerx - 3, body.centery + 4), 2)
    pygame.draw.circle(surf, GOLD, (body.centerx + 3, body.centery + 4), 2)
    if w.sniff > 0:
        bar(surf, x, y - 20, TILE, 5, w.sniff / SNIFF_TIME, FOX_COL)


def draw_pet_bed(surf, b):
    """A very fancy pet bed for a manor: carved gilt frame on little legs, tufted velvet cushion,
    a lace pillow and tassels. Step on it and you doze off."""
    x, y = b.c * TILE + 16, b.r * TILE + HUD_H + 16
    used = b.cool > 0
    gold, gold_d, gold_l = (206, 172, 96), (140, 108, 52), (240, 214, 150)
    velvet = (150, 92, 112) if not used else (128, 92, 104)
    for lx in (x - 13, x + 11):                                     # little carved legs
        pygame.draw.rect(surf, gold_d, (lx, y + 6, 3, 6))
        pygame.draw.circle(surf, gold, (lx + 1, y + 12), 2)
    frame = pygame.Rect(x - 18, y - 12, 36, 22)
    pygame.draw.ellipse(surf, (40, 30, 26), frame.move(0, 2))
    pygame.draw.ellipse(surf, gold, frame)
    pygame.draw.ellipse(surf, gold_d, frame, 1)
    for k in range(-14, 16, 6):                                     # carved scallops on the rim
        pygame.draw.circle(surf, gold_l, (x + k, y - 10 + abs(k) // 5), 2)
    cushion = frame.inflate(-8, -8)
    pygame.draw.ellipse(surf, velvet, cushion)
    pygame.draw.ellipse(surf, tuple(min(255, v + 26) for v in velvet), cushion.inflate(-10, -6))
    for bx, by in ((x - 6, y - 3), (x + 6, y - 3), (x, y + 1), (x - 6, y + 4), (x + 6, y + 4)):
        pygame.draw.circle(surf, tuple(max(0, v - 40) for v in velvet), (bx, by - 1), 1)     # tufting
    if not used:
        pygame.draw.ellipse(surf, (248, 242, 230), (x + 3, y - 8, 11, 7))                  # lace pillow
        pygame.draw.ellipse(surf, (220, 210, 196), (x + 3, y - 8, 11, 7), 1)
    else:
        pygame.draw.ellipse(surf, tuple(max(0, v - 20) for v in velvet), (x - 6, y - 4, 12, 7))  # a warm dent
    for tx in (x - 9, x + 9):                                       # tassels
        pygame.draw.line(surf, gold_d, (tx, y + 9), (tx, y + 13))
        pygame.draw.rect(surf, gold, (tx - 1, y + 13, 3, 4))
    pygame.draw.polygon(surf, (236, 150, 180), [(x - 2, y + 9), (x - 6, y + 6), (x - 6, y + 12)])   # bow
    pygame.draw.polygon(surf, (236, 150, 180), [(x + 2, y + 9), (x + 6, y + 6), (x + 6, y + 12)])
    pygame.draw.circle(surf, (210, 120, 150), (x, y + 9), 2)


def draw_carrier(surf, cx, cy, pet=None, tap=0.0):
    """A big pet carrier. With Walter inside, he shows through the grille and paws at the door."""
    rattle = int(round(math.sin(tap * 80))) if tap > 0 else 0
    box = pygame.Rect(0, 0, 58, 42)
    box.midbottom = (cx, cy + 14)
    sh = pygame.Surface((box.w - 4, 9), pygame.SRCALPHA)
    pygame.draw.ellipse(sh, (0, 0, 0, 70), sh.get_rect())
    surf.blit(sh, (box.x + 2, box.bottom - 5))
    pygame.draw.rect(surf, (52, 44, 38), box.inflate(2, 2), border_radius=8)
    pygame.draw.rect(surf, (222, 210, 184), box, border_radius=8)
    pygame.draw.rect(surf, (196, 182, 154), (box.x, box.bottom - 8, box.w, 8), border_radius=6)
    pygame.draw.line(surf, (196, 182, 154), (box.x + 3, box.y + 11), (box.right - 4, box.y + 11), 2)
    pygame.draw.arc(surf, (96, 84, 72), (box.centerx - 11, box.y - 11, 22, 18), 0, math.pi, 4)     # handle
    for k in (box.x + 6, box.x + 10, box.right - 11, box.right - 7):                                # air slots
        pygame.draw.line(surf, (170, 156, 130), (k, box.y + 16), (k, box.y + 28), 2)
    door = pygame.Rect(0, 0, 30, 26)
    door.center = (box.centerx + rattle, box.centery + 2)
    pygame.draw.rect(surf, (46, 38, 36), door, border_radius=4)
    if pet is not None:
        surf.set_clip(door)
        surf.blit(pet, pet.get_rect(midtop=(door.centerx - 2, door.y + 1)))
        surf.set_clip(None)
    for k in range(door.x + 6, door.right - 3, 6):
        pygame.draw.line(surf, (88, 80, 74), (k, door.y + 1), (k, door.bottom - 2), 1)
    pygame.draw.rect(surf, (88, 80, 74), door, 2, border_radius=4)
    pygame.draw.circle(surf, (150, 140, 128), (door.right - 3, door.centery), 2)                    # latch
    if pet is not None and tap > 0:                                     # paw tapping at the door
        px, py = door.right - 9, door.bottom - 13
        pygame.draw.rect(surf, (28, 22, 30), (px - 1, py - 1, 8, 9), border_radius=2)
        pygame.draw.rect(surf, (236, 112, 36), (px, py, 6, 7), border_radius=2)
        pygame.draw.rect(surf, (40, 30, 30), (px, py + 5, 6, 2))
    return box


def draw_treasure(surf, key, x, y, t=0.0, scale=1.0):
    """Di's treasures, drawn small (scale 1 = about one tile)."""
    k = scale
    x, y = int(x), int(y)
    if key == "spoon":
        pygame.draw.line(surf, (40, 36, 40), (x - int(9 * k), y + int(5 * k)), (x + int(4 * k), y - int(3 * k)), max(2, int(4 * k)))
        pygame.draw.line(surf, (214, 216, 224), (x - int(9 * k), y + int(5 * k)), (x + int(4 * k), y - int(3 * k)), max(1, int(2 * k)))
        pygame.draw.ellipse(surf, (40, 36, 40), (x + int(2 * k), y - int(8 * k), int(9 * k) + 2, int(7 * k) + 2))
        pygame.draw.ellipse(surf, (232, 234, 240), (x + int(3 * k), y - int(7 * k), int(9 * k), int(7 * k)))
    elif key == "yarn":
        r = int(8 * k)
        pygame.draw.circle(surf, (40, 30, 36), (x, y), r + 1)
        pygame.draw.circle(surf, (226, 130, 160), (x, y), r)
        for d in (-4, 0, 4):
            pygame.draw.arc(surf, (180, 90, 120), (x - r + int(d * k), y - r, r * 2, r * 2), 0.5, 2.6, 1)
        pygame.draw.line(surf, (226, 130, 160), (x + r - 1, y + 2), (x + r + int(6 * k), y + int(6 * k)), 2)
    elif key == "monocle":
        r = int(7 * k)
        pygame.draw.circle(surf, (40, 30, 26), (x, y), r + 2)
        pygame.draw.circle(surf, (214, 176, 90), (x, y), r + 1)
        pygame.draw.circle(surf, (190, 220, 236), (x, y), r - 1)
        pygame.draw.line(surf, (250, 252, 255), (x - 3, y - 2), (x, y - 4), 2)
        pygame.draw.line(surf, (214, 176, 90), (x + r, y + 2), (x + r + int(6 * k), y + int(8 * k)), 1)
    elif key == "pearls":
        for i in range(9):
            a = math.pi * 0.15 + i * math.pi * 0.7 / 8
            px, py = x + math.cos(a) * 9 * k, y - 4 * k + math.sin(a) * 9 * k
            pygame.draw.circle(surf, (40, 36, 40), (int(px), int(py)), int(3 * k) + 1)
            pygame.draw.circle(surf, (246, 244, 236), (int(px), int(py)), int(3 * k))
    elif key == "diamond":
        sh = 1 + 0.12 * math.sin(t * 6)
        w, h = 9 * k * sh, 10 * k * sh
        top = [(x - w, y - h * 0.3), (x - w * 0.5, y - h), (x + w * 0.5, y - h), (x + w, y - h * 0.3), (x, y + h)]
        pygame.draw.polygon(surf, (30, 40, 70), [(px, py + 1) for px, py in top])
        pygame.draw.polygon(surf, (110, 170, 255), top)
        pygame.draw.polygon(surf, (190, 225, 255), [(x - w * 0.5, y - h), (x, y - h * 0.3), (x - w, y - h * 0.3)])
        pygame.draw.line(surf, (240, 250, 255), (x - w * 0.3, y - h * 0.8), (x, y - h * 0.5), 1)


def draw_nest(surf, x, y):
    """Di's nest behind the boiler: a basket with a tartan blanket."""
    pygame.draw.ellipse(surf, (40, 30, 24), (x - 30, y - 16, 60, 36))
    pygame.draw.ellipse(surf, (150, 104, 60), (x - 29, y - 18, 58, 34))
    for k in range(-24, 26, 6):
        pygame.draw.line(surf, (120, 82, 46), (x + k, y - 15), (x + k, y + 13))
    pygame.draw.ellipse(surf, (168, 52, 60), (x - 21, y - 12, 42, 22))
    for k in (-12, 0, 12):
        pygame.draw.line(surf, (60, 90, 70), (x + k, y - 11), (x + k, y + 9), 2)
    pygame.draw.line(surf, (60, 90, 70), (x - 20, y - 1), (x + 20, y - 1), 2)


def draw_shards(surf, s, t):
    if s.life < 2 and int(t * 10) % 2:
        return
    rnd = random.Random(s.c * 31 + s.r * 7)
    x0, y0 = s.c * TILE, s.r * TILE + HUD_H
    for _ in range(9):
        x, y = x0 + rnd.randint(3, 27), y0 + rnd.randint(3, 27)
        col = rnd.choice([(90, 150, 214), (150, 200, 240), (240, 248, 255)])
        pts = [(x, y), (x + rnd.randint(2, 5), y + rnd.randint(-3, 1)), (x + rnd.randint(-1, 3), y + rnd.randint(2, 5))]
        pygame.draw.polygon(surf, col, pts)


def bar(surf, x, y, w, h, frac, col):
    pygame.draw.rect(surf, (40, 30, 40), (x, y, w, h), border_radius=2)
    pygame.draw.rect(surf, col, (x, y, int(w * max(0.0, min(1.0, frac))), h), border_radius=2)


# --- effects ----------------------------------------------------------------
class Spot:
    def __init__(self, x, y):
        self.x, self.y = x, y


class Particles:
    def __init__(self):
        self.items = []

    def burst(self, x, y, color, n=14, speed=120, life=0.6, size=3):
        for _ in range(n):
            a = random.uniform(0, math.tau)
            s = random.uniform(speed * 0.3, speed)
            self.items.append([x, y, math.cos(a) * s, math.sin(a) * s, life, life, color, size])

    def update(self, dt):
        for p in self.items:
            p[0] += p[2] * dt
            p[1] += p[3] * dt
            p[2] *= 0.9
            p[3] *= 0.9
            p[4] -= dt
        self.items = [p for p in self.items if p[4] > 0]

    def draw(self, surf):
        for x, y, _, _, life, total, col, size in self.items:
            s = max(1, int(size * life / total + 0.5))
            pygame.draw.rect(surf, col, (int(x) - s // 2, int(y) + HUD_H - s // 2, s, s))


# --- input ------------------------------------------------------------------
def read_side(held, keys, side):
    k = SIDES[side]
    return {
        "dx": (k["right"] in held) - (k["left"] in held),
        "dy": (k["down"] in held) - (k["up"] in held),
        "act": any(x in keys for x in k["act"]),
        "summon": any(x in keys for x in k["summon"]),
    }


class Match:
    """Match score. Roles swap every round."""
    def __init__(self):
        self.wins = [0, 0]
        self.cat_player = 0
        self.round = 1
        self.done = False
        self.last = None
        self.level = random.choice(levels.PLAYABLE)

    def player_of(self, role):
        return self.cat_player if role == "cat" else 1 - self.cat_player

    def side_of(self, role):
        """Which side of the keyboard plays this role."""
        if CONTROLS["follow_role"]:
            return 0 if role == "cat" else 1
        return self.player_of(role)

    def finish_round(self, winner_role):
        self.last = self.player_of(winner_role)
        self.wins[self.last] += 1
        self.done = self.wins[self.last] >= WINS_NEEDED

    def next_round(self):
        self.cat_player = 1 - self.cat_player
        self.round += 1
        # a new random location, never the same one twice in a row
        self.level = random.choice([n for n in levels.PLAYABLE if n != self.level])

    def inputs(self, held, keys):
        return {"cat": read_side(held, keys, self.side_of("cat")),
                "fox": read_side(held, keys, self.side_of("fox"))}


# --- online play --------------------------------------------------------------
ONLINE_MOVE = {"up": (pygame.KSCAN_W, pygame.KSCAN_UP), "down": (pygame.KSCAN_S, pygame.KSCAN_DOWN),
               "left": (pygame.KSCAN_A, pygame.KSCAN_LEFT), "right": (pygame.KSCAN_D, pygame.KSCAN_RIGHT)}
ONLINE_ACT = (pygame.KSCAN_E, pygame.KSCAN_SPACE, pygame.KSCAN_PERIOD)
ONLINE_PERK = (pygame.KSCAN_Q, pygame.KSCAN_SLASH, pygame.KSCAN_LSHIFT, pygame.KSCAN_RSHIFT)
SERVER_FILE = os.path.join(os.path.dirname(os.path.abspath(__file__)), "server.txt")


def load_server():
    try:
        with open(SERVER_FILE, encoding="utf-8") as f:
            return f.read().strip() or "localhost"
    except OSError:
        return "localhost"


def save_server(addr):
    try:
        with open(SERVER_FILE, "w", encoding="utf-8") as f:
            f.write(addr)
    except OSError:
        pass


def server_url(addr):
    """"1.2.3.4" -> ws://1.2.3.4:8765,  "my-game.onrender.com" -> wss://my-game.onrender.com"""
    addr = addr.strip()
    if addr.startswith(("ws://", "wss://")):
        return addr
    host = addr.split(":")[0]
    local = host == "localhost" or host.replace(".", "").isdigit() or host.endswith(".local")
    if ":" in addr or not local and "." not in host:
        return "ws://" + addr
    return f"ws://{addr}:{net.PORT}" if local else "wss://" + addr


class NetClient:
    """Talks to the server in the background while the game keeps drawing."""

    def __init__(self, addr):
        self.url = server_url(addr)
        self.status = "connecting"      # connecting | connected | left | error | closed
        self.error = None
        self.code = None
        self.meta = None
        self.snap = None
        self.events = []
        self.out = asyncio.Queue()
        self.started = None
        self.task = asyncio.ensure_future(self.run())

    async def run(self):
        try:
            import websockets
        except ImportError:
            self.status, self.error = "error", "Install the network library first:  pip install websockets"
            return
        try:
            # a free cloud server can take up to a minute to wake up
            timeout = 90 if self.url.startswith("wss://") else 10
            async with websockets.connect(self.url, open_timeout=timeout) as ws:
                self.status = "connected"
                sender = asyncio.ensure_future(self._send(ws))
                try:
                    async for raw in ws:
                        m = json.loads(raw)
                        if m["type"] == "room":
                            self.code = m["code"]
                        elif m["type"] == "state":
                            self.meta, self.snap = m["meta"], m["game"]
                            self.events.extend(m["game"]["ev"])
                        elif m["type"] == "error":
                            self.status, self.error = "error", m["text"]
                        elif m["type"] == "left":
                            self.status = "left"
                finally:
                    sender.cancel()
        except asyncio.CancelledError:
            raise
        except Exception as e:
            if self.status == "connecting":
                self.status, self.error = "error", f"Can't reach the server at {self.url}"
            elif self.status == "connected":
                self.status, self.error = "error", f"Lost connection ({e.__class__.__name__})"
            return
        if self.status == "connected":
            self.status = "closed"

    async def _send(self, ws):
        while True:
            await ws.send(json.dumps(await self.out.get()))

    def send(self, msg):
        self.out.put_nowait(msg)

    def take_events(self):
        ev, self.events = self.events, []
        return ev

    def close(self):
        self.task.cancel()


class StoryMatchView:
    """Stand-in for a match while playing a story (the renderer asks it about keys)."""
    wins, round, cat_player, last, done = [0, 0], 1, 0, None, False

    def player_of(self, role):
        return 0

    def side_of(self, role):
        return 0


STORY_MATCH = StoryMatchView()


class NetMatch:
    """The match as the server describes it (same fields the renderer uses for a local match)."""

    def __init__(self, meta):
        self.wins, self.round, self.cat_player = meta["wins"], meta["round"], meta["cat_player"]
        self.last, self.done, self.you = meta["last"], meta["state"] == "done", meta["you"]

    def player_of(self, role):
        return self.cat_player if role == "cat" else 1 - self.cat_player

    def side_of(self, role):
        return 0                        # online everyone plays on their own keyboard


def online_input(held, keys):
    def on(names):
        return any(k in held for k in names)
    return {"dx": on(ONLINE_MOVE["right"]) - on(ONLINE_MOVE["left"]),
            "dy": on(ONLINE_MOVE["down"]) - on(ONLINE_MOVE["up"]),
            "act": any(k in keys for k in ONLINE_ACT), "summon": any(k in keys for k in ONLINE_PERK)}


def dist_xy(b, x, y):
    return math.hypot(b.x - x, b.y - y)


def draw_thing(surf, key, x, y, scale=1.0, dim=False):
    """The three things that open the back door: a brass key, an oil can, a door knob."""
    x, y = int(x), int(y)
    gold, gold_d = ((206, 172, 96), (130, 100, 50)) if not dim else ((96, 86, 80), (60, 54, 52))
    s = scale
    if key == "key":
        pygame.draw.circle(surf, gold_d, (x - int(6 * s), y - int(6 * s)), int(6 * s))
        pygame.draw.circle(surf, gold, (x - int(6 * s), y - int(6 * s)), int(5 * s))
        pygame.draw.circle(surf, gold_d, (x - int(6 * s), y - int(6 * s)), max(1, int(2 * s)))
        pygame.draw.line(surf, gold_d, (x - int(2 * s), y - int(4 * s)), (x + int(8 * s), y + int(4 * s)), max(2, int(4 * s)))
        pygame.draw.line(surf, gold, (x - int(2 * s), y - int(4 * s)), (x + int(8 * s), y + int(4 * s)), max(1, int(2 * s)))
        pygame.draw.line(surf, gold, (x + int(5 * s), y + int(2 * s)), (x + int(3 * s), y + int(6 * s)), max(1, int(2 * s)))
        pygame.draw.line(surf, gold, (x + int(8 * s), y + int(4 * s)), (x + int(6 * s), y + int(8 * s)), max(1, int(2 * s)))
    elif key == "oil":
        body, dark = ((150, 70, 60), (90, 40, 34)) if not dim else ((90, 80, 80), (60, 54, 52))
        pygame.draw.rect(surf, dark, (x - int(7 * s), y - int(7 * s), int(13 * s), int(11 * s)), border_radius=3)
        pygame.draw.rect(surf, body, (x - int(6 * s), y - int(6 * s), int(11 * s), int(9 * s)), border_radius=3)
        pygame.draw.line(surf, gold_d, (x + int(4 * s), y - int(4 * s)), (x + int(11 * s), y - int(11 * s)), max(1, int(2 * s)))
        pygame.draw.arc(surf, dark, (x - int(8 * s), y - int(13 * s), int(10 * s), int(10 * s)), 0.3, 2.8, max(1, int(2 * s)))
    else:
        pygame.draw.circle(surf, gold_d, (x, y - int(2 * s)), int(8 * s))
        pygame.draw.circle(surf, gold, (x, y - int(2 * s)), int(6 * s))
        pygame.draw.circle(surf, (250, 230, 170) if not dim else (120, 110, 100),
                           (x - int(2 * s), y - int(4 * s)), max(1, int(2 * s)))
        pygame.draw.rect(surf, gold_d, (x - int(2 * s), y + int(5 * s), int(4 * s), int(4 * s)))


def draw_exit(surf, g, t):
    """The back door's three locks, shown over the darkness so you always know where to go."""
    (c0, r0), (c1, _) = g.door_cells[0], g.door_cells[-1]
    x0, x1 = c0 * TILE, (c1 + 1) * TILE
    y = r0 * TILE + HUD_H
    free = all(g.locks.values())
    if free:
        glow = pygame.Surface((x1 - x0 + 40, 60), pygame.SRCALPHA)
        pygame.draw.ellipse(glow, (160, 255, 160, 70 + int(40 * math.sin(t * 5))), glow.get_rect())
        surf.blit(glow, (x0 - 20, y - 10))
    pygame.draw.rect(surf, (90, 60, 40), (x0 + 3, y + 3, x1 - x0 - 6, TILE - 3), 2)
    for i, (k, _) in enumerate(horror.THINGS):
        cx = x0 + 12 + i * 20
        done = g.locks[k]
        pygame.draw.rect(surf, (40, 30, 30), (cx - 8, y + 8, 16, 18), border_radius=3)
        if done:
            pygame.draw.lines(surf, (130, 240, 130), False, [(cx - 5, y + 17), (cx - 1, y + 21), (cx + 6, y + 12)], 2)
        else:
            draw_thing(surf, k, cx, y + 18, 0.6, dim=True)


# --- rendering --------------------------------------------------------------
class Renderer:
    def __init__(self, window):
        # The game is drawn on a 1280x720 canvas and scaled up to the real window without blur.
        # All text is collected and drawn at the window's full resolution on top, so it stays sharp.
        self.window = window
        self.screen = pygame.Surface((W, H))
        self.texts = []
        self.text_offset = (0, 0)   # the camera shift while drawing a big map
        self._font_sizes = {}
        self._hi_fonts = {}
        self.bgs = {}     # (style, level) -> background, built on demand
        self.spr = sprites.load_all()
        self.spr["yolanta"] = self.spr["gran"]     # Yolanta as a house resident (vase noise)
        self.f_tiny = self.font(19)
        self.f_small = self.font(22)
        self.f_mid = self.font(30)
        self.f_big = self.font(56)
        self.f_huge = self.font(120)
        self.f_title = self.font(92)
        self.fx = Particles()
        self.popups = []
        self.trail = []
        self.shake = 0.0
        self.t = 0.0
        self.heart_t = 0.0
        self.idle = {}        # how long each character has been standing still
        self.world = None     # stories: the big map is drawn here, then the camera's view is shown
        self.cam = None
        self._mini_key = None
        self._mini = None
        self.big_hearts = []  # [x, y, life, size]
        self.tap_t = 0.0      # Walter pawing at the carrier door
        self.viewer = None    # online: "cat" or "fox" (whose eyes we see the dark through)
        self.night = 238      # how dark the darkness is (stories use a softer night)
        self.rings = []       # horror: noise ripples [x, y, radius, life]
        self.subs = []        # horror: what the hunters say [who, line, life]
        self.beat_t = 0.0
        self.step_t = {}
        self._vignette = None
        self.sound_on = False  # sounds are used in the horror nights
        self.fish_icon = pygame.transform.scale(self.spr["fish"], (18, 10))
        self.fish_icon_dim = self.fish_icon.copy()
        self.fish_icon_dim.set_alpha(60)

    @property
    def bg(self):
        key = (STYLE["name"], logic.LEVEL["name"])
        if key not in self.bgs:
            self.bgs[key] = build_background() if key[0] == "manor" else build_background_classic()
        return self.bgs[key]

    def font(self, size):
        f = pygame.font.Font(None, size)
        self._font_sizes[id(f)] = size
        return f

    def text(self, s, font, color, center=None, topleft=None, shadow=True):
        """Queue text; it's drawn sharp at full resolution in present()."""
        w, h = font.size(s)
        rect = pygame.Rect(0, 0, w, h)
        if center:
            rect.center = center
        if topleft:
            rect.topleft = topleft
        ox, oy = self.text_offset
        self.texts.append((s, self._font_sizes.get(id(font), 24), color, rect.move(ox, oy), bool(topleft), shadow))
        return rect

    def present(self):
        """Scale the canvas to the window (no blur) and draw the queued text on top, sharp."""
        win = self.window
        ww, wh = win.get_size()
        scale = min(ww / W, wh / H)
        sw, sh = max(1, int(W * scale)), max(1, int(H * scale))
        ox, oy = (ww - sw) // 2, (wh - sh) // 2
        win.fill((0, 0, 0))
        if (sw, sh) == (W, H):
            win.blit(self.screen, (ox, oy))
        else:
            win.blit(pygame.transform.scale(self.screen, (sw, sh)), (ox, oy))
        off = max(1, round(2 * scale))
        for s, size, color, rect, left, shadow in self.texts:
            px = max(6, round(size * scale))
            f = self._hi_fonts.get(px)
            if f is None:
                f = self._hi_fonts[px] = pygame.font.Font(None, px)
            img = f.render(s, True, color)
            if left:
                r = img.get_rect(topleft=(ox + round(rect.x * scale), oy + round(rect.y * scale)))
            else:
                r = img.get_rect(center=(ox + round(rect.centerx * scale), oy + round(rect.centery * scale)))
            if shadow:
                win.blit(f.render(s, True, (20, 16, 24)), r.move(off, off))
            win.blit(img, r)
        self.texts.clear()

    def popup(self, s, x, y, col):
        self.popups.append([s, x, y, 1.0, col])

    def reset(self):
        self.idle.clear()
        self.big_hearts.clear()
        self.fx.items.clear()
        self.popups.clear()
        self.trail.clear()
        self.rings.clear()
        self.subs.clear()

    def handle_events(self, g):
        if isinstance(g, horror.HorrorGame):
            self.horror_events(g)
        for kind, x, y in g.events:
            if kind == "break":
                self.fx.burst(x, y, (150, 86, 40), 22, 160, 0.8, 4)
                self.shake = 0.25
            elif kind == "close":
                self.fx.burst(x, y, (200, 200, 200), 8, 60, 0.3, 2)
            elif kind == "open":
                self.fx.burst(x, y, (230, 220, 200), 6, 50, 0.3, 2)
            elif kind == "blocked":
                self.fx.burst(x, y, (255, 60, 60), 6, 50, 0.3, 2)
            elif kind == "dash":
                self.fx.burst(x, y, (255, 255, 255), 10, 90, 0.35, 2)
            elif kind == "crash":
                self.fx.burst(x, y, (150, 200, 240), 24, 170, 0.7, 3)
                self.fx.burst(x, y, (70, 160, 80), 6, 90, 0.6, 3)
                self.popup("CRASH!", x, y - 20, (150, 200, 240))
                self.shake = 0.2
            elif kind in ("ward_in", "ward_out"):
                self.fx.burst(x, y + 10, (180, 150, 120), 10, 70, 0.4, 3)
            elif kind == "empty":
                self.popup("empty!", x, y - 26, (230, 230, 230))
            elif kind == "fish":
                self.fx.burst(x, y, (120, 180, 236), 16, 120, 0.6, 3)
                self.popup("+1", x, y - 16, (150, 210, 255))
            elif kind == "chicken":
                self.fx.burst(x, y, (255, 220, 160), 10, 70, 0.5, 2)
            elif kind == "chomp":
                self.fx.burst(x, y, (206, 128, 56), 14, 90, 0.6, 3)
                self.popup("yum!", x, y - 20, (255, 200, 120))
            elif kind == "summon_blackcat":
                self.fx.burst(x, y, (90, 70, 120), 26, 150, 0.7, 5)
                self.fx.burst(x, y, (250, 214, 60), 10, 90, 0.5, 2)
            elif kind == "summon_gran":
                self.fx.burst(x, y, (220, 200, 240), 26, 140, 0.7, 5)
                self.fx.burst(x, y, (255, 255, 255), 10, 90, 0.5, 2)
            elif kind == "npc_gone":
                self.fx.burst(x, y, (200, 200, 210), 16, 100, 0.5, 4)
            elif kind == "hold":                      # Yolanta scoops up the kitten: always a smooch
                self.fx.burst(x, y - 14, PINK, 20, 110, 0.8, 3)
                self.popup("Mwah!", x, y - 44, (255, 150, 190))
                self.big_hearts.append([x, y - 30, 1.0, 0.7])
            elif kind == "helper_in_janis":
                self.fx.burst(x, y, (200, 200, 210), 18, 110, 0.6, 4)
                self.popup("I say!", x, y - 34, (200, 210, 255))
            elif kind == "helper_in_yolanta":
                self.fx.burst(x, y, (220, 200, 240), 18, 110, 0.6, 4)
                self.popup("What was that?!", x, y - 34, PINK)
            elif kind == "grab_janis":
                self.fx.burst(x, y, (120, 140, 220), 16, 110, 0.6, 3)
                self.popup("Gotcha!", x, y - 30, (200, 210, 255))
                self.shake = 0.15
            elif kind == "grab_janis_fox":           # Janis has a soft spot for Walter the fox
                self.fx.burst(x, y - 10, (255, 120, 170), 22, 120, 0.9, 4)
                self.popup("Walter, my boy!", x, y - 32, (255, 150, 190))
                self.shake = 0.15
            elif kind == "grab_yolanta":              # ...and the fox gets a smooch too
                self.fx.burst(x, y - 14, PINK, 20, 110, 0.8, 3)
                self.popup("Mwah!", x, y - 44, (255, 150, 190))
                self.big_hearts.append([x, y - 30, 1.0, 0.7])
                self.shake = 0.15
            elif kind == "to_carrier":
                self.popup("That's it, Walter. The carrier!", x, y - 50, (200, 210, 255))
            elif kind == "carrier":
                self.popup("In you go!", x, y - 60, (200, 210, 255))
                self.fx.burst(x, y, (220, 210, 190), 16, 90, 0.5, 3)
            elif kind == "escape":
                self.popup("Free!", x, y - 40, (255, 200, 120))
                self.fx.burst(x, y, (255, 200, 120), 18, 120, 0.6, 3)
            elif kind == "tap":
                self.tap_t = 0.18
                self.fx.burst(x + 12, y - 4, (255, 236, 170), 4, 70, 0.3, 2)
            elif kind == "sleep":
                self.popup("Zzz...", x, y - 30, (200, 210, 255))
            elif kind == "pickup":
                self.fx.burst(x, y, (255, 230, 150), 16, 100, 0.6, 3)
                self.popup("Got it!", x, y - 30, (255, 230, 150))
            elif kind == "stashed":
                self.fx.burst(x, y, (255, 230, 150), 24, 120, 0.8, 3)
                self.popup("Into the nest!", x, y - 34, (160, 240, 160))
            elif kind == "taken":
                self.popup("Give that back!", x, y - 44, (255, 170, 160))
            elif kind == "put_back":
                self.popup("Back to the boiler room with you!", x, y - 30, (200, 210, 255))
            elif kind == "di_caught":
                self.fx.burst(x, y, FOX_COL, 30, 180, 0.8, 4)
                self.popup("Caught!", x, y - 34, (255, 120, 100))
                self.shake = 0.35
            elif kind == "walter_catch":
                self.fx.burst(x, y, FOX_COL, 30, 180, 0.8, 4)
                self.popup("Gotcha! She slips out of the cat flap...", x, y - 34, (255, 200, 120))
                self.shake = 0.3
            elif kind == "di_back":
                pass
            elif kind == "spotted":
                self.shake = 0.12
            elif kind == "passage":
                self.fx.burst(x, y, (255, 230, 150), 12, 90, 0.5, 2)
            elif kind == "snack":
                self.fx.burst(x, y, (150, 210, 255), 14, 100, 0.5, 3)
                self.popup("+10 s" if getattr(self, "_story_mode", None) == "di" else "Yum!", x, y - 20,
                           (150, 210, 255))
            elif kind == "sniff":
                self.popup("*sniff sniff*", x, y - 40, (255, 210, 150))
            elif kind == "bad":
                self.popup("Bad boy!", x, y - 44, (255, 120, 100))
            elif kind == "zoomies":
                self.fx.burst(x, y, (255, 255, 255), 10, 80, 0.4, 2)
            elif kind == "tidy":
                self.fx.burst(x, y, (240, 240, 250), 14, 80, 0.5, 2)
                self.popup("Tidy!", x, y - 30, (230, 230, 240))
            elif kind == "kiss":                      # Janis kisses Walter: a big heart
                self.fx.burst(x, y - 10, (255, 120, 170), 30, 140, 1.0, 4)
                self.popup("Mwah!", x, y - 58, (255, 140, 190))
                self.big_hearts.append([x, y - 34, 1.6, 1.0])
            elif kind == "lights_on":
                self.popup("Lights on!", W // 2, 40, (255, 240, 160))
                self.fx.burst(x, y - 20, (255, 240, 160), 20, 120, 0.6, 3)
            elif kind == "hit_fox":
                self.fx.burst(x, y, (232, 52, 72), 24, 170, 0.8, 4)
                self.fx.burst(x, y, (255, 230, 80), 12, 120, 0.6, 3)
                self.popup("-1 heart", x, y - 26, (255, 90, 110))
                self.shake = 0.35
            elif kind.startswith("win_"):
                col = FOX_COL if kind == "win_fox" else CAT_COL
                self.fx.burst(x, y, col, 50, 260, 1.2, 5)
                self.fx.burst(x, y, (255, 255, 255), 30, 200, 1.0, 3)
                self.shake = 0.5

    def draw_body(self, b, key, alpha=None, dt=0.0, closed_eyes=False):
        frames = self.spr[key][b.facing]
        poses = self.spr.get(key + "_pose", {}).get(b.facing)
        bid = id(b)
        idle = self.idle.get(bid, 0.0)
        idle = 0.0 if b.moving else idle + dt
        self.idle[bid] = idle
        phase = (bid % 97) / 97.0                       # so the characters don't blink in sync
        bob = 0
        if b.moving:
            if len(frames) > 2:                         # frame 0 = standing, the rest = walk cycle
                frame = frames[1 + int(b.anim * 10) % (len(frames) - 1)]
            else:
                frame = frames[int(b.anim * 8) % 2]
            bob = -abs(int(math.sin(b.anim * 16) * 2))
        elif poses:
            blink = closed_eyes or (self.t + phase * 3) % 3.4 < 0.14
            if idle > 2.5:                              # sat down after standing for a while
                frame = poses["sit_blink" if blink else "sit"]
            elif (self.t + phase * 5) % 4.0 < 0.35:     # a little tail flick
                frame = poses["tail"]
            else:
                frame = poses["stand_blink" if blink else "stand"]
            if math.sin(self.t * 2.6 + phase * 6) > 0.7:    # breathing
                bob = -1
        else:
            frame = frames[0]
        x, y = int(b.x), int(b.y) + HUD_H
        sw = max(24, frame.get_width() - 8)
        sh = pygame.Surface((sw, 8), pygame.SRCALPHA)
        pygame.draw.ellipse(sh, (0, 0, 0, 80), sh.get_rect())
        self.screen.blit(sh, (x - sw // 2, y + 8))
        if alpha is not None:
            frame = frame.copy()
            frame.set_alpha(alpha)
        r = frame.get_rect(midbottom=(x, y + 12 + bob))
        self.screen.blit(frame, r)
        return r

    def draw_carried(self, holder_rect, holder, role):
        """The kitten or the fox in someone's arms: head up, body and tail hanging down, swaying a little."""
        f = holder.facing
        img = self.spr[role + "_held"][f]
        sway = int(round(math.sin(self.t * 5) * 2))
        cx = holder_rect.centerx + f * 10 + sway
        top = holder_rect.top + int(holder_rect.h * 0.22)
        r = img.get_rect(midtop=(cx, top))
        self.screen.blit(img, r)
        # the holder's sleeve across the tummy, just under the front paws
        sleeve = (52, 60, 92) if holder.kind == "janis" else (178, 142, 214)
        arm = pygame.Rect(r.centerx - 11, r.top + 18, 22, 6)
        pygame.draw.rect(self.screen, sleeve, arm, border_radius=3)
        pygame.draw.rect(self.screen, (28, 22, 30), arm, 1, border_radius=3)
        return r

    def draw_story_items(self, g):
        scr, t = self.screen, self.t
        for a, b in g.passages:                          # secret passages: a little glint
            for c in (a, b):
                x, y = cell_center(*c)
                k = 2 + int(2 * (1 + math.sin(t * 3 + c[0])))
                py = int(y) + HUD_H - 14
                pygame.draw.line(scr, (255, 230, 150), (int(x) - k, py), (int(x) + k, py))
                pygame.draw.line(scr, (255, 230, 150), (int(x), py - k), (int(x), py + k))
        for sn in g.snacks:
            img = self.spr["fish"]
            scr.blit(img, img.get_rect(center=(int(sn.x), int(sn.y + math.sin(t * 4 + sn.x) * 3) + HUD_H)))
        if g.mode == "di":
            nx, ny = g.nest
            draw_nest(scr, int(nx), int(ny) + HUD_H)
            stashed = [tr for tr in g.treasures if tr.state == "nest"]
            for i, tr in enumerate(stashed):
                a = -math.pi * 0.9 + i * math.pi * 0.45
                draw_treasure(scr, tr.key, nx + math.cos(a) * 16, ny + HUD_H - 4 + math.sin(a) * 8, t, 0.8)

    def draw_story_marks(self, g):
        """Drawn over the darkness: treasures, what Di carries, Walter's "?"/"!", the sniffed trail."""
        scr, t = self.screen, self.t
        if g.mode == "di":
            for tr in g.treasures:                       # treasures twinkle even in the dark
                if tr.state == "home":
                    x, y = tr.pos
                    glow = pygame.Surface((44, 44), pygame.SRCALPHA)
                    pygame.draw.circle(glow, (255, 230, 150, 60 + int(30 * math.sin(t * 4))), (22, 22), 20)
                    scr.blit(glow, (int(x) - 22, int(y) + HUD_H - 24))
                    draw_treasure(scr, tr.key, x, y + HUD_H - 2, t)
            if g.carried and not g.cat.hidden:
                draw_treasure(scr, g.carried.key, g.cat.x, g.cat.y + HUD_H - 30 + math.sin(t * 6) * 2, t, 0.9)
            fox = g.fox
            if g.ai.state == "chase":
                self.text("!", self.f_big, (255, 90, 80), center=(int(fox.x), int(fox.y) + HUD_H - 40))
            elif g.ai.alert > 0:
                self.text("?", self.f_big, (255, 230, 120), center=(int(fox.x), int(fox.y) + HUD_H - 40))
        elif g.sniff_t > 0:
            n = len(g.trail)
            for i, (x, y) in enumerate(g.trail):
                a = int(60 + 190 * (i + 1) / n)
                dot = pygame.Surface((14, 10), pygame.SRCALPHA)
                pygame.draw.ellipse(dot, (255, 200, 120, a), (0, 0, 6, 5))
                pygame.draw.ellipse(dot, (255, 200, 120, a), (7, 4, 6, 5))
                scr.blit(dot, (int(x) - 7, int(y) + HUD_H - 2))
            if g.cat.hidden and g.cat.ward is not None and g.cat_away <= 0:      # smells her in a wardrobe
                w = g.cat.ward
                pygame.draw.rect(scr, (255, 200, 120), (w.c * TILE, w.r * TILE + HUD_H - 14, TILE, 44), 2, border_radius=4)

    def draw_minimap(self, g, camx, camy):
        key = (STYLE["name"], logic.LEVEL["name"])
        if self._mini_key != key:
            self._mini_key = key
            self._mini = pygame.transform.smoothscale(self.bg, (logic.COLS * 4, logic.ROWS * 4))
        mm = self._mini
        x0, y0 = W - mm.get_width() - 12, HUD_H + 10
        frame = pygame.Rect(x0 - 4, y0 - 4, mm.get_width() + 8, mm.get_height() + 8)
        pygame.draw.rect(self.screen, (22, 18, 26), frame, border_radius=6)
        self.screen.blit(mm, (x0, y0))
        pygame.draw.rect(self.screen, (236, 230, 216), frame, 1, border_radius=6)
        k = 4 / TILE
        def dot(x, y, col, r=3):
            pygame.draw.circle(self.screen, (20, 16, 24), (int(x0 + x * k), int(y0 + y * k)), r + 1)
            pygame.draw.circle(self.screen, col, (int(x0 + x * k), int(y0 + y * k)), r)
        pygame.draw.rect(self.screen, (255, 255, 255), (x0 + camx * k, y0 + camy * k, W * k, (H - HUD_H) * k), 1)
        if g.mode == "di":
            dot(*g.nest, (120, 220, 120), 4)
            for tr in g.treasures:
                if tr.state == "home":
                    dot(*tr.pos, (255, 220, 110))
            if g.ai.state == "chase":
                dot(g.fox.x, g.fox.y, (255, 90, 80))
            if not g.cat.hidden:
                dot(g.cat.x, g.cat.y, CAT_COL, 4)
        else:
            if g.sniff_t > 0 and g.cat_away <= 0:
                dot(g.cat.x, g.cat.y, CAT_COL, 4)
            dot(g.fox.x, g.fox.y, FOX_COL, 4)

    def draw_story_hud(self, g):
        scr = self.screen
        pygame.draw.rect(scr, (34, 28, 42), (0, 0, W, HUD_H))
        pygame.draw.line(scr, (80, 66, 96), (0, HUD_H - 1), (W, HUD_H - 1), 2)
        if g.mode == "di":
            scr.blit(self.spr["cat_icon"], (10, 8))
            self.text("DI'S NIGHT RAID", self.f_mid, CAT_COL, topleft=(44, 6))
            for i, tr in enumerate(g.treasures):
                cx = 54 + i * 26
                if tr.state == "home":
                    pygame.draw.circle(scr, (60, 52, 66), (cx, 36), 10)
                draw_treasure(scr, tr.key, cx, 36, self.t, 0.62)
                if tr.state == "home":
                    sh = pygame.Surface((24, 24), pygame.SRCALPHA)
                    pygame.draw.circle(sh, (34, 28, 42, 150), (12, 12), 12)
                    scr.blit(sh, (cx - 12, 24))
                elif tr.state == "carried" and int(self.t * 4) % 2:
                    pygame.draw.circle(scr, (255, 230, 150), (cx, 36), 12, 1)
            for i in range(story.DI_LIVES):
                img = self.spr["heart"] if i < g.lives else self.spr["heart_empty"]
                scr.blit(img, (196 + i * 20, 28))
            hint = [("E", "grab, door, vase, wardrobe, secret passage")]
        else:
            scr.blit(self.spr["fox_icon"], (10, 8))
            self.text("WALTER'S GOOD BOY", self.f_mid, FOX_COL, topleft=(44, 6))
            for i in range(story.CATCHES_TO_WIN):
                img = self.spr["cat_icon"].copy()
                if i >= g.catches:
                    img.set_alpha(70)
                scr.blit(img, (44 + i * 32, 25))
            self.text("mess:", self.f_tiny, (190, 180, 200), topleft=(150, 31))
            for i in range(story.BAD_TO_CARRIER):
                col = (255, 110, 100) if i < g.bad else (80, 70, 90)
                pygame.draw.circle(scr, col, (196 + i * 14, 37), 5)
            hint = [("E", "dash"), ("Q", "sniff" if g.sniff_cd <= 0 else f"sniff in {math.ceil(g.sniff_cd)}s")]
        tl = max(0, math.ceil(g.time_left))
        col = (255, 120, 100) if tl <= 30 else (255, 255, 255)
        self.text(f"Dawn in {tl // 60}:{tl % 60:02d}", self.f_mid, col, center=(W // 2, HUD_H // 2 + 1))
        x = W - 20
        for k, label in reversed(hint):
            w = self.f_tiny.size(label)[0]
            x -= w
            self.text(label, self.f_tiny, (210, 206, 200), topleft=(x, 17))
            kw = 18 if len(k) == 1 else self.f_tiny.size(k)[0] + 14
            x -= kw + 6
            self.key(x, 14, k, 18, self.f_tiny)
            x -= 16

    def draw_story(self, g, dt, state):
        """A story: the big map seen through a camera following the hero."""
        self.texts.clear()
        self._story_mode = g.mode
        ww, wh = logic.COLS * TILE, logic.ROWS * TILE
        if self.world is None or self.world.get_size() != (ww, wh + HUD_H):
            self.world = pygame.Surface((ww, wh + HUD_H))
        me = g.player_body()
        view_h = H - HUD_H
        tx = max(0, min(ww - W, me.x - W / 2))
        ty = max(0, min(wh - view_h, me.y - view_h / 2))
        if self.cam is None or abs(self.cam[0] - tx) > 400 or abs(self.cam[1] - ty) > 400:
            self.cam = [tx, ty]
        k = min(1.0, dt * 8)
        self.cam[0] += (tx - self.cam[0]) * k
        self.cam[1] += (ty - self.cam[1]) * k
        camx, camy = int(self.cam[0]), int(self.cam[1])
        canvas = self.screen
        self.screen, self.text_offset = self.world, (-camx, -camy)
        scary = isinstance(g, horror.HorrorGame)
        self.viewer, self.night = g.player, (246 if scary else 205)
        self.sound_on = scary
        if scary and g.scare <= 0:
            self.horror_audio(g, dt)
        self.draw_world(g, STORY_MATCH, dt)
        self.screen, self.text_offset = canvas, (0, 0)
        self.viewer, self.night = None, 238
        canvas.fill((20, 16, 24))
        canvas.blit(self.world, (0, HUD_H), area=pygame.Rect(camx, camy + HUD_H, W, view_h))
        if scary:
            self.draw_vignette(g)
            self.draw_horror_minimap(g, camx, camy)
            self.draw_horror_hud(g)
            self.draw_subtitles(dt)
            if g.scare > 0:
                self.draw_scare(g)
        else:
            self.draw_minimap(g, camx, camy)
            self.draw_story_hud(g)
        if g.result:
            self.draw_horror_end(g) if scary else self.draw_story_end(g)
        elif g.countdown > 0:
            self.draw_horror_intro(g) if scary else self.draw_story_intro(g)
        elif state == "pause":
            self.overlay()
            self.text("PAUSED", self.f_big, (255, 255, 255), center=(W // 2, H // 2 - 10))
            self.hints(W // 2, H // 2 + 30, [("P", "Resume"), ("Esc", "Menu")])

    def draw_story_intro(self, g):
        self.overlay(120)
        box = pygame.Rect(W // 2 - 380, H // 2 - 210, 760, 380)
        col = CAT_COL if g.mode == "di" else FOX_COL
        self.panel(box, col)
        if g.mode == "di":
            title, lines = "DI'S NIGHT RAID", [
                "Bring 5 treasures to your nest behind the boiler before dawn.",
                "Walter and the owners are about. If Walter catches you, you lose a life (3 in all).",
                "Hide in wardrobes, slip through secret passages (look for the glints),",
                "smash a vase to lure them away. Every fish gives you 10 more seconds."]
            keys = [("WASD", "move"), ("E", "grab, doors, wardrobes, passages")]
        else:
            title, lines = "WALTER'S GOOD BOY", [
                "A stray kitten has sneaked into the manor. Catch her 3 times before dawn!",
                "She hides in wardrobes and secret passages. Sniff to see her trail.",
                "Be a good boy: crash into 3 vases and Janis puts you in the carrier.",
                "Treats (fish) on the way are a bonus."]
            keys = [("WASD", "move"), ("E", "dash"), ("Q", "sniff")]
        self.text(title, self.f_big, col, center=(W // 2, box.y + 44))
        for i, ln in enumerate(lines):
            self.text(ln, self.f_small, (236, 232, 224), center=(W // 2, box.y + 104 + i * 30))
        self.hints(W // 2, box.y + 236, keys)
        self.text(str(math.ceil(g.countdown)), self.f_huge, (255, 230, 120), center=(W // 2, box.bottom - 60))

    def draw_story_end(self, g):
        self.overlay(160)
        res = g.result
        if g.mode == "di":
            msg = {"treasures": "DI'S NEST IS FULL!", "dawn": "THE SUN IS UP...", "caught": "CAUGHT ONE TIME TOO MANY..."}
        else:
            msg = {"catches": "GOOD BOY, WALTER!", "dawn": "THE SUN IS UP... SHE GOT AWAY"}
        col = (255, 230, 120) if res["win"] else (230, 200, 200)
        self.text(msg.get(res["reason"], "THE END"), self.f_big, col, center=(W // 2, H // 2 - 110))
        for i in range(3):                                   # stars
            cx, cy = W // 2 + (i - 1) * 90, H // 2 - 20
            pts = [(cx + math.cos(-math.pi / 2 + j * math.pi / 5) * (34 if j % 2 == 0 else 15),
                    cy + math.sin(-math.pi / 2 + j * math.pi / 5) * (34 if j % 2 == 0 else 15)) for j in range(10)]
            pygame.draw.polygon(self.screen, (20, 16, 24), [(x + 2, y + 3) for x, y in pts])
            pygame.draw.polygon(self.screen, (255, 210, 80) if i < res["stars"] else (70, 64, 78), pts)
        if g.mode == "di":
            stats = [f"treasures: {sum(t.state == 'nest' for t in g.treasures)}/5",
                     f"lives left: {g.lives}", f"fish: {g.snacks_got}"]
            tips = "Stars: finish, keep all 3 lives, finish with a minute to spare."
        else:
            stats = [f"catches: {g.catches}/3", f"times in the carrier: {g.times_in_carrier}",
                     f"treats: {g.snacks_got}/{g.snacks_got + len(g.snacks)}"]
            tips = "Stars: finish, never end up in the carrier, eat every treat."
        self.text("   ".join(stats), self.f_mid, (236, 232, 224), center=(W // 2, H // 2 + 50))
        self.text(tips, self.f_small, (190, 184, 176), center=(W // 2, H // 2 + 86))
        self.hints(W // 2, H // 2 + 124, [("Enter", "Play again"), ("Esc", "Menu")])

    def draw_stories_menu(self, dt, sel):
        self.texts.clear()
        self.t += dt
        scr = self.screen
        scr.blit(self.bg, (0, HUD_H))
        self.overlay(170)
        self.text("STORIES", self.f_title, (120, 160, 255), center=(W // 2, 62))
        self.text("Play alone: one night in the manor, about five minutes.", self.f_small,
                  (226, 222, 214), center=(W // 2, 112))
        red = (220, 70, 70)
        cards = [
            ("cat", None, "DI'S NIGHT RAID", CAT_COL, ["You are Di the kitten.", "Steal 5 treasures for", "your nest before dawn."]),
            ("fox", None, "WALTER'S GOOD BOY", FOX_COL, ["You are Walter the fox.", "Catch the stray kitten", "3 times. And no mess!"]),
            ("fox", "janis", "BATH TIME", red, ["Janis has run a bath...", "You are Walter: find 3 things", "and sneak out the back door."]),
            ("cat", "yolanta", "DRESS-UP", red, ["Yolanta has a bonnet ready...", "You are Di: find 3 things", "and sneak out the back door."]),
        ]
        cw, gap = 290, 16
        x0 = (W - (4 * cw + 3 * gap)) // 2
        for label, i0 in (("ADVENTURE", 0), ("HORROR", 2)):
            cx = x0 + i0 * (cw + gap) + cw + gap // 2
            self.text(label, self.f_small, (150, 170, 240) if i0 == 0 else red, center=(cx, 150))
        for i, (pet, hunter, title, col, lines) in enumerate(cards):
            rect = pygame.Rect(x0 + i * (cw + gap), 166, cw, 330)
            self.panel(rect, col if i == sel else (90, 84, 100))
            if hunter:
                glow = pygame.Surface((cw - 8, 150), pygame.SRCALPHA)
                pygame.draw.ellipse(glow, (255, 220, 150, 40), (cw // 2 - 90, 10, 180, 140))
                scr.blit(glow, (rect.x + 4, rect.y + 4))
                h = self.spr[hunter if hunter == "janis" else "gran"][-1][int(self.t * 3) % 2]
                h = pygame.transform.scale(h, (h.get_width() * 2, h.get_height() * 2))
                scr.blit(h, h.get_rect(midbottom=(rect.centerx + 46, rect.y + 146)))
                p = self.spr[pet][-1][1 + int(self.t * 10) % (len(self.spr[pet][-1]) - 1)]
                p = pygame.transform.scale(p, (p.get_width() * 2, p.get_height() * 2))
                scr.blit(p, p.get_rect(midbottom=(rect.centerx - 60, rect.y + 146)))
            else:
                img = self.spr[pet][1 if pet == "cat" else -1][int(self.t * 6) % 2]
                img = pygame.transform.scale(img, (img.get_width() * 3, img.get_height() * 3))
                scr.blit(img, img.get_rect(midbottom=(rect.centerx, rect.y + 146)))
            self.text(title, self.f_mid, col, center=(rect.centerx, rect.y + 178))
            for j, ln in enumerate(lines):
                self.text(ln, self.f_tiny, (226, 222, 214), center=(rect.centerx, rect.y + 214 + j * 26))
            self.key(rect.centerx - 13, rect.bottom - 44, str(i + 1), 28, self.f_mid)
        nm = SETTINGS["nightmare"]
        self.hints(x0 + 3 * cw + 2 * gap + gap // 2 - cw // 2 + cw // 2, 522,
                   [("N", "Nightmare, both owners hunt: " + ("ON" if nm else "OFF"))])
        self.hints(W // 2, H - 52, [("1-4", "Choose"), ("Enter", "Play"), ("Esc", "Back")])

    # --- the horror nights ------------------------------------------------------
    HUNTER_COL = {"janis": (170, 190, 255), "yolanta": (240, 160, 200)}
    HUNTER_NAME = {"janis": "Janis", "yolanta": "Yolanta"}
    RING = {"step": horror.STEP_NOISE, "creak": horror.CREAK_LOUD, "creak_soft": horror.CREAK_SOFT,
            "door": horror.DOOR_LOUD, "vase": horror.VASE_NOISE, "unlock": horror.UNLOCK_NOISE,
            "ward": horror.WARD_NOISE}

    def _snd(self, g, name, x, y, vol=1.0):
        me = g.me
        d = math.hypot(x - me.x, y - me.y)
        sfx.play(name, vol * max(0.12, 1 - d / 800), (x - me.x) / 500)

    def horror_events(self, g):
        for who, line, x, y in g.says:
            self.subs.append([who, line, 3.2])
            self.subs = self.subs[-2:]
        for kind, x, y in g.events:
            if kind.startswith("noise_"):
                nk = kind[6:]
                if nk == "door":
                    rad = horror.DOOR_SOFT if g.sneaking else horror.DOOR_LOUD
                else:
                    rad = self.RING.get(nk, 80)
                self.rings.append([x, y, rad, 0.7])
                if nk == "creak":
                    self.popup("*creak*", x, y - 24, (230, 200, 160))
                    self._snd(g, "creak", x, y, 0.9)
                elif nk == "creak_soft":
                    self._snd(g, "creak", x, y, 0.25)
            elif kind in ("open", "close"):
                self._snd(g, "door", x, y, 0.7)
            elif kind == "crash":
                self._snd(g, "crash", x, y, 0.9)
            elif kind == "pickup":
                self.popup("Got it!", x, y - 30, (255, 230, 150))
                self._snd(g, "pickup", x, y, 0.8)
            elif kind == "drop":
                self.popup("put down", x, y - 26, (220, 220, 220))
            elif kind.startswith("unlock_"):
                name = {"key": "Unlocked the padlock!", "oil": "Oiled the rusty bolt!", "knob": "Put the knob back!"}
                self.popup(name[kind[7:]], x, y - 6, (160, 240, 160))
                self.fx.burst(x, y, (255, 230, 150), 20, 110, 0.7, 3)
                self._snd(g, "unlock", x, y, 0.9)
            elif kind == "door_free":
                self.popup("The door is open! GO!", x, y + 20, (255, 236, 140))
                self._snd(g, "free", x, y, 0.8)
            elif kind == "locked":
                left = 3 - sum(g.locks.values())
                self.popup(f"Locked. {left} more thing{'s' if left > 1 else ''} to find.", x, y + 10, (230, 200, 200))
            elif kind in ("passage", "ward_in", "ward_out"):
                self._snd(g, "whoosh", x, y, 0.35)
            elif kind == "scare":
                sfx.play("sting", 1.0)
                self.shake = 0.6
            elif kind == "spotted":
                self._snd(g, "door", x, y, 0.5)
            elif kind == "wake":
                left = g.lives
                self.popup(f"{left} chance{'s' if left > 1 else ''} left", x, y - 40, (255, 200, 160))
            elif kind == "story_end" and g.result and g.result["win"]:
                sfx.play("free", 1.0)
        g.events = [e for e in g.events if not e[0].startswith(("noise_", "unlock_", "pickup", "wake", "drop"))]

    def horror_audio(self, g, dt):
        """Footsteps of the hunters (louder when close, from the left or right) and your heartbeat."""
        me = g.me
        for h in g.hunters:
            n = h.n
            d = math.hypot(n.x - me.x, n.y - me.y)
            t = self.step_t.get(id(n), 0.0) - dt
            if n.moving and d < 480 and t <= 0:
                t = 0.28 if h.state == "chase" else 0.45
                vol = (1 - d / 480) * (0.9 if g._sees(n, me, 2000) else 0.55)
                sfx.play("step", vol, (n.x - me.x) / 400)
            self.step_t[id(n)] = t
        danger = g.danger()
        self.danger = danger
        self.beat_t -= dt
        if danger > 0.2 and self.beat_t <= 0:
            self.beat_t = 1.1 - 0.6 * danger
            sfx.play("heart", 0.25 + 0.6 * danger)

    def horror_darkness(self, g, dark, base):
        me = g.me
        lights = [(me, 30)] if me.hidden else [(me, horror.PLAYER_LIGHT)]   # in a wardrobe: just a crack
        lights += [(h.n, h.cfg["lantern"]) for h in g.hunters]
        if STYLE["name"] == "manor":
            lights += [(Spot(*cell_center(c, r + 1)), 50) for c, r in manor.fireplaces()]
        steps = 6
        for i in range(steps):
            a = int(base * (steps - 1 - i) / steps)
            for b, rad in lights:
                pygame.draw.circle(dark, (5, 5, 15, a), (int(b.x), int(b.y)), int(rad * (1 - i / steps * 0.6)))
        for h in g.hunters:                               # their lanterns light up where they look
            pts = self.view_cone(g, h.n, h.cfg["sight"] * 0.8)
            xs, ys = [p[0] for p in pts], [p[1] for p in pts]
            box = pygame.Rect(int(min(xs)) - 2, int(min(ys)) - 2, int(max(xs) - min(xs)) + 4, int(max(ys) - min(ys)) + 4)
            if box.w < 4 or box.h < 4:
                continue
            cone = pygame.Surface(box.size, pygame.SRCALPHA)
            cone.fill((5, 5, 15, 255))
            chase = h.state == "chase"
            pygame.draw.polygon(cone, (5, 5, 15, base - (95 if chase else 75)), [(x - box.x, y - box.y) for x, y in pts])
            dark.blit(cone, box.topleft, special_flags=pygame.BLEND_RGBA_MIN)
        self.screen.blit(dark, (0, HUD_H))

    def view_cone(self, g, n, reach):
        pts = [(n.x, n.y)]
        a0 = math.atan2(n.hy, n.hx)
        M = logic.MAP
        for i in range(19):
            a = a0 - horror.CONE + 2 * horror.CONE * i / 18
            dx, dy = math.cos(a), math.sin(a)
            d, x, y = 0.0, n.x, n.y
            while d < reach:
                d += 8
                x, y = n.x + dx * d, n.y + dy * d
                c, r = int(x // TILE), int(y // TILE)
                if not (0 <= c < logic.COLS and 0 <= r < logic.ROWS):
                    break
                ch = M[r][c]
                if ch == "#" or (ch == "D" and not g.doors[(c, r)].open):
                    break
            pts.append((x, y))
        return pts

    def draw_horror_items(self, g):
        scr, t = self.screen, self.t
        me = g.me
        for c, r in g.creaks:                             # creaky boards: you notice them up close
            x, y = c * TILE, r * TILE + HUD_H
            if math.hypot(x + 16 - me.x, y + 16 - HUD_H - me.y) > horror.PLAYER_LIGHT:
                continue
            crack = pygame.Surface((TILE, TILE), pygame.SRCALPHA)
            pygame.draw.line(crack, (40, 26, 16, 120), (4, 11), (28, 11), 2)
            pygame.draw.line(crack, (40, 26, 16, 120), (6, 22), (26, 22), 2)
            pygame.draw.lines(crack, (40, 26, 16, 150), False, [(12, 12), (17, 17), (14, 21)])
            scr.blit(crack, (x, y))
        for a, b in g.passages:
            for c in (a, b):
                x, y = cell_center(*c)
                k = 2 + int(2 * (1 + math.sin(t * 3 + c[0])))
                py = int(y) + HUD_H - 14
                pygame.draw.line(scr, (255, 230, 150), (int(x) - k, py), (int(x) + k, py))
                pygame.draw.line(scr, (255, 230, 150), (int(x), py - k), (int(x), py + k))
        for th in g.things:
            if th.state == "floor":
                draw_thing(scr, th.key, th.x, th.y + HUD_H + 2)

    def draw_horror_marks(self, g, dt):
        scr, t = self.screen, self.t
        me = g.me
        for th in g.things:                               # a faint glint now and then
            if th.state == "floor" and dist_xy(me, th.x, th.y) < 330 and (t + th.x * 0.01) % 2.4 < 0.25:
                k = 3 + int(3 * math.sin(((t + th.x * 0.01) % 2.4) / 0.25 * math.pi))
                x, y = int(th.x), int(th.y) + HUD_H - 4
                pygame.draw.line(scr, (255, 240, 190), (x - k, y), (x + k, y))
                pygame.draw.line(scr, (255, 240, 190), (x, y - k), (x, y + k))
        draw_exit(scr, g, t)
        if g.carried and not me.hidden:
            draw_thing(scr, g.carried.key, me.x, me.y + HUD_H - 30 + math.sin(t * 6) * 2)
        for h in g.hunters:
            n = h.n
            if h.state == "chase":
                self.text("!", self.f_big, (255, 80, 70), center=(int(n.x), int(n.y) + HUD_H - 48))
            elif h.alert > 0.05 or h.state in ("investigate", "check"):
                self.text("?", self.f_big, (255, 230, 120), center=(int(n.x), int(n.y) + HUD_H - 48))
        if me.hidden:
            self.text("hiding", self.f_tiny, (200, 200, 220), center=(int(me.x), int(me.y) + HUD_H - 46))
        elif g.sneaking and me.moving:
            self.text("shh...", self.f_tiny, (190, 200, 230), center=(int(me.x), int(me.y) + HUD_H - 34))
        for rg in self.rings:                             # how far your noise carries
            rg[3] -= dt
            k = 1 - rg[3] / 0.7
            a = int(140 * rg[3] / 0.7)
            if a > 0:
                surf = pygame.Surface((int(rg[2] * 2) + 4, int(rg[2] * 2) + 4), pygame.SRCALPHA)
                pygame.draw.circle(surf, (230, 230, 255, a), (surf.get_width() // 2, surf.get_height() // 2),
                                   max(3, int(rg[2] * k)), 2)
                scr.blit(surf, (int(rg[0]) - surf.get_width() // 2, int(rg[1]) + HUD_H - surf.get_height() // 2))
        self.rings = [rg for rg in self.rings if rg[3] > 0]

    def draw_vignette(self, g):
        danger = getattr(self, "danger", 0.0) if g.scare <= 0 else 0.0
        if danger <= 0.05:
            return
        if self._vignette is None:
            small = pygame.Surface((64, 36), pygame.SRCALPHA)
            for y in range(36):
                for x in range(64):
                    d = math.hypot((x - 31.5) / 32, (y - 17.5) / 18)
                    small.set_at((x, y), (150, 0, 10, int(255 * max(0.0, min(1.0, (d - 0.68) / 0.45)))))
            self._vignette = pygame.transform.smoothscale(small, (W, H - HUD_H))
        pulse = 0.65 + 0.35 * abs(math.sin(self.t * (2.5 + 3 * danger)))
        self._vignette.set_alpha(int(150 * danger * pulse))
        self.screen.blit(self._vignette, (0, HUD_H))

    def draw_horror_minimap(self, g, camx, camy):
        key = (STYLE["name"], logic.LEVEL["name"], "dim")
        if self._mini_key != key:
            self._mini_key = key
            self._mini = pygame.transform.smoothscale(self.bg, (logic.COLS * 4, logic.ROWS * 4))
            shade_ = pygame.Surface(self._mini.get_size(), pygame.SRCALPHA)
            shade_.fill((10, 8, 20, 130))
            self._mini.blit(shade_, (0, 0))
        mm = self._mini
        x0, y0 = W - mm.get_width() - 12, HUD_H + 10
        frame = pygame.Rect(x0 - 4, y0 - 4, mm.get_width() + 8, mm.get_height() + 8)
        pygame.draw.rect(self.screen, (22, 18, 26), frame, border_radius=6)
        self.screen.blit(mm, (x0, y0))
        pygame.draw.rect(self.screen, (236, 230, 216), frame, 1, border_radius=6)
        k = 4 / TILE

        def dot(x, y, col, r=3):
            pygame.draw.circle(self.screen, (20, 16, 24), (int(x0 + x * k), int(y0 + y * k)), r + 1)
            pygame.draw.circle(self.screen, col, (int(x0 + x * k), int(y0 + y * k)), r)
        pygame.draw.rect(self.screen, (255, 255, 255), (x0 + camx * k, y0 + camy * k, W * k, (H - HUD_H) * k), 1)
        ex, ey = g.exit
        dot(ex, ey - 16, (120, 230, 120) if all(g.locks.values()) else (230, 200, 120), 4)
        for th in g.things:
            if th.seen and th.state == "floor":
                dot(th.x, th.y, (255, 220, 110), 2)
        dot(g.me.x, g.me.y, CAT_COL if g.player == "cat" else FOX_COL, 4)

    def draw_horror_hud(self, g):
        scr = self.screen
        pygame.draw.rect(scr, (24, 16, 22), (0, 0, W, HUD_H))
        pygame.draw.line(scr, (110, 40, 50), (0, HUD_H - 1), (W, HUD_H - 1), 2)
        scr.blit(self.spr["cat_icon" if g.player == "cat" else "fox_icon"], (10, 8))
        self.text(g.title, self.f_mid, (230, 90, 90), topleft=(44, 4))
        if g.nightmare:
            self.text("NIGHTMARE", self.f_tiny, (255, 120, 120), topleft=(44 + self.f_mid.size(g.title)[0] + 10, 10))
        for i in range(horror.LIVES):
            img = self.spr["heart"] if i < g.lives else self.spr["heart_empty"]
            scr.blit(img, (44 + i * 20, 28))
        x = 120
        self.text("door:", self.f_tiny, (190, 180, 200), topleft=(x, 30))
        for i, (k, _) in enumerate(horror.THINGS):
            cx, cy = x + 62 + i * 30, 36
            done = g.locks[k]
            carried = g.carried is not None and g.carried.key == k
            pygame.draw.circle(scr, (60, 70, 50) if done else (50, 40, 50), (cx, cy), 11)
            draw_thing(scr, k, cx, cy + 3, 0.85, dim=not (done or carried))
            if done:
                pygame.draw.lines(scr, (130, 240, 130), False, [(cx + 3, cy + 6), (cx + 6, cy + 9), (cx + 12, cy + 1)], 2)
            elif carried and int(self.t * 4) % 2:
                pygame.draw.circle(scr, (255, 230, 150), (cx, cy), 13, 1)
        tl = int(g.elapsed)
        self.text(f"{tl // 60}:{tl % 60:02d}", self.f_mid, (230, 220, 220), center=(W // 2, HUD_H // 2 + 1))
        hint = [("WASD", "move"), ("Shift", "sneak"), ("E", "use"), ("M", "sound " + ("off" if sfx.STATE["muted"] else "on"))]
        x = W - 20
        for k, label in reversed(hint):
            w = self.f_tiny.size(label)[0]
            x -= w
            self.text(label, self.f_tiny, (210, 206, 200), topleft=(x, 17))
            kw = 18 if len(k) == 1 else self.f_tiny.size(k)[0] + 14
            x -= kw + 6
            self.key(x, 14, k, 18, self.f_tiny)
            x -= 16

    def draw_subtitles(self, dt):
        for sb in self.subs:
            sb[2] -= dt
        self.subs = [sb for sb in self.subs if sb[2] > 0]
        for i, (who, line, life) in enumerate(reversed(self.subs)):
            col = self.HUNTER_COL[who]
            if life < 0.5:
                col = tuple(int(c * life * 2) for c in col)
            self.text(f"{self.HUNTER_NAME[who]}:  “{line}”", self.f_mid, col, center=(W // 2, H - 34 - i * 34))

    def draw_scare(self, g):
        k = 1 - g.scare / horror.SCARE_TIME
        self.texts.clear()                                # nothing else on screen now
        scr = self.screen
        red = 50 + int(70 * abs(math.sin(self.t * 25))) if k < 0.4 else 34
        scr.fill((red, 0, 6))
        key = "janis" if g.scare_by == "janis" else "gran"
        img = self.spr[key][1][0]
        head = img.subsurface(pygame.Rect(0, 0, img.get_width(), int(img.get_height() * 0.42)))
        target = int(H * (0.5 + 0.22 * min(1.0, k * 4)))      # lunges at you
        sc = target / head.get_height()
        big = pygame.transform.scale(head, (int(head.get_width() * sc), target))
        jx, jy = (random.randint(-12, 12), random.randint(-8, 8)) if k < 0.5 else (0, 0)
        glow = pygame.Surface((big.get_width() + 160, big.get_height() + 160), pygame.SRCALPHA)
        pygame.draw.ellipse(glow, (255, 210, 150, 50), glow.get_rect())
        scr.blit(glow, glow.get_rect(center=(W // 2 + jx, H // 2 + 70 + jy)))
        scr.blit(big, big.get_rect(center=(W // 2 + jx, H // 2 + 70 + jy)))
        line = g.lines(g.scare_by)["catch"]
        self.text(line, self.f_huge if len(line) < 14 else self.f_big, (255, 230, 230),
                  center=(W // 2 + jx // 2, 90 + jy // 2))

    def draw_horror_intro(self, g):
        self.overlay(150)
        box = pygame.Rect(W // 2 - 420, H // 2 - 230, 840, 440)
        red = (220, 70, 70)
        self.panel(box, red)
        if g.player == "fox":
            lines = ["Janis has run a bath, and you are Walter: you would rather not.",
                     "Get out of the house through the back door in the kitchen."]
        else:
            lines = ["Yolanta has a frilly bonnet ready, and you are Di: you would rather not.",
                     "Get out of the house through the back door in the kitchen."]
        who = "Janis and Yolanta are" if g.nightmare else ("Janis is" if g.player == "fox" else "Yolanta is")
        lines += ["It is locked three ways: find the brass key, the oil can and the door knob.",
                  f"{who} listening. Running, creaky boards, doors and vases make noise.",
                  "Sneak, hide in wardrobes, use the secret passages. Three chances."]
        self.text(g.title + ("  (NIGHTMARE)" if g.nightmare else ""), self.f_big, red, center=(W // 2, box.y + 44))
        for i, ln in enumerate(lines):
            self.text(ln, self.f_small, (236, 232, 224), center=(W // 2, box.y + 100 + i * 30))
        self.hints(W // 2, box.y + 268, [("WASD", "move"), ("Shift", "sneak (silent)"), ("E", "pick up, use, hide")])
        self.hints(W // 2, box.y + 312, [("N", "Nightmare: " + ("ON" if g.nightmare else "OFF")), ("M", "sound")])
        if int(self.t * 2) % 2:
            self.text("Press Enter to begin... if you dare", self.f_mid, (255, 230, 120), center=(W // 2, box.bottom - 50))

    def draw_horror_end(self, g):
        self.overlay(170)
        res = g.result
        if res["win"]:
            msg = "FREE! NO BATH TONIGHT!" if g.player == "fox" else "FREE! NO BONNET TONIGHT!"
        else:
            msg = "BATH TIME AFTER ALL..." if g.player == "fox" else "A PRETTY BONNET AFTER ALL..."
        col = (255, 230, 120) if res["win"] else (230, 160, 160)
        self.text(msg, self.f_big, col, center=(W // 2, H // 2 - 110))
        for i in range(3):
            cx, cy = W // 2 + (i - 1) * 90, H // 2 - 20
            pts = [(cx + math.cos(-math.pi / 2 + j * math.pi / 5) * (34 if j % 2 == 0 else 15),
                    cy + math.sin(-math.pi / 2 + j * math.pi / 5) * (34 if j % 2 == 0 else 15)) for j in range(10)]
            pygame.draw.polygon(self.screen, (20, 16, 24), [(x + 2, y + 3) for x, y in pts])
            pygame.draw.polygon(self.screen, (255, 210, 80) if i < res["stars"] else (70, 64, 78), pts)
        tl = int(g.elapsed)
        stats = [f"locks open: {sum(g.locks.values())}/3", f"caught: {g.caught_n}", f"time: {tl // 60}:{tl % 60:02d}"]
        if g.nightmare:
            stats.append("NIGHTMARE")
        self.text("   ".join(stats), self.f_mid, (236, 232, 224), center=(W // 2, H // 2 + 50))
        self.text("Stars: get out, never get caught, get out within 5 minutes.", self.f_small, (190, 184, 176),
                  center=(W // 2, H // 2 + 86))
        self.hints(W // 2, H // 2 + 124, [("Enter", "Play again"), ("Esc", "Menu")])

    def stars(self, x, top):
        for i in range(3):
            a = self.t * 5 + i * math.tau / 3
            self.screen.blit(self.spr["star"], (x + math.cos(a) * 14 - 5, top - 4 + math.sin(a) * 4 - 5))

    def draw_darkness(self, g):
        if g.dark_warning:
            if int(self.t * 12) % 3 == 0:
                o = pygame.Surface((W, H - HUD_H), pygame.SRCALPHA)
                o.fill((5, 5, 15, 150))
                self.screen.blit(o, (0, HUD_H))
            return
        if not g.dark:
            return
        dark = pygame.Surface((logic.COLS * TILE, logic.ROWS * TILE), pygame.SRCALPHA)
        base = self.night
        dark.fill((5, 5, 15, base))
        if isinstance(g, horror.HorrorGame):
            self.horror_darkness(g, dark, base)
            return
        if self.viewer == "cat":                    # online: you only see around yourself
            lights = [] if g.cat.hidden else [(g.cat, 110)]
            if isinstance(g, story.StoryGame):          # Walter's glowing eyes
                lights.append((g.fox, 46))
        elif self.viewer == "fox":
            lights = [(g.fox, 110)]
        else:
            lights = [(g.fox, 110)]
            if not g.cat.hidden:
                lights.append((g.cat, 110))
        lights += [(n, 85 if n.kind == "janis" else 55) for n in g.npcs]
        lights += [(f, 20) for f in g.fish]
        lights += [(f, 22) for f in getattr(g, "snacks", [])]
        if STYLE["name"] == "manor":
            lights += [(Spot(*cell_center(c, r + 1)), 60) for c, r in manor.fireplaces()]
        steps = 6
        for i in range(steps):
            a = int(base * (steps - 1 - i) / steps)
            for b, rad in lights:
                r = int(rad * (1 - i / steps * 0.6))
                pygame.draw.circle(dark, (5, 5, 15, a), (int(b.x), int(b.y)), r)
        self.screen.blit(dark, (0, HUD_H))

    def draw_world(self, g, m, dt):
        """Everything on the map (not the top bar or the overlays)."""
        self.t += dt
        self.fx.update(dt)
        self.shake = max(0.0, self.shake - dt)
        scr = self.screen
        scr.fill((20, 16, 24))

        ox = oy = 0
        if self.shake > 0:
            ox, oy = random.randint(-4, 4), random.randint(-4, 4)
        scr.blit(self.bg, (ox, HUD_H + oy))
        for d in g.doors.values():
            draw_door(scr, d, self.t)
        if STYLE["name"] == "manor":
            draw_fire(scr, self.t, HUD_H)
        for c, r in logic.SWITCHES:                 # light switches on the wall
            sx, sy = c * TILE + 11, (r - 1) * TILE + HUD_H + TILE - 16
            pygame.draw.rect(scr, (60, 50, 50), (sx - 1, sy - 1, 12, 14))
            pygame.draw.rect(scr, (236, 228, 206), (sx, sy, 10, 12))
            pygame.draw.rect(scr, (60, 50, 50), (sx + 4, sy + (7 if g.dark else 2), 2, 4))
        for s in g.shards:
            draw_shards(scr, s, self.t)
        for v in g.vases:
            if not v.broken:
                x, y = v.center
                scr.blit(self.spr["vase"], self.spr["vase"].get_rect(midbottom=(int(x), int(y) + HUD_H + 4)))
        for i, w in enumerate(g.wardrobes):
            draw_wardrobe(scr, w, i, self.t, g.cat.hidden and not isinstance(g, horror.HorrorGame))
        for b in g.beds:
            draw_pet_bed(scr, b)
        self.tap_t = max(0.0, self.tap_t - dt)
        if "carrier" in logic.LEVEL:
            ccx, ccy = cell_center(*logic.LEVEL["carrier"])
            caged = g.fox.cage > 0
            cbox = draw_carrier(scr, int(ccx), int(ccy) + HUD_H,
                                self.spr["fox_held"][1] if caged else None, self.tap_t)
            if caged:                                                   # tap tap tap!
                bar(scr, cbox.centerx - 24, cbox.y - 22, 48, 5, g.fox.cage_taps / CARRIER_TAPS, (255, 200, 120))
                kr = self.key(cbox.centerx - 36, cbox.y - 52 - (2 if int(self.t * 8) % 2 else 0),
                              SIDES[m.side_of("fox")]["names"][1], 22, self.f_small)
                self.text("TAP!", self.f_mid, (255, 236, 170) if int(self.t * 8) % 2 else (255, 170, 90),
                          topleft=(kr.right + 6, kr.y))

        for f in g.fish:
            img = self.spr["fish"]
            bob = math.sin(self.t * 4 + f.x) * 3
            scr.blit(img, img.get_rect(center=(int(f.x), int(f.y + bob) + HUD_H)))
        if g.chicken:
            x, y = int(g.chicken.x), int(g.chicken.y) + HUD_H
            pygame.draw.ellipse(scr, (120, 120, 130), (x - 14, y - 2, 28, 12))
            pygame.draw.ellipse(scr, (250, 250, 250), (x - 13, y - 3, 26, 10))
            scr.blit(self.spr["chicken"], self.spr["chicken"].get_rect(midbottom=(x, y + 4)))

        # fox dash trail
        if g.fox.dash_t > 0:
            self.trail.append([g.fox.x, g.fox.y, 0.25, g.fox.facing])
        for tr in self.trail:
            tr[2] -= dt
        self.trail = [tr for tr in self.trail if tr[2] > 0]
        for x, y, life, facing in self.trail:
            ghost = self.spr["fox"][facing][0].copy()
            ghost.set_alpha(int(life * 400))
            scr.blit(ghost, ghost.get_rect(midbottom=(int(x), int(y) + HUD_H + 12)))

        if isinstance(g, story.StoryGame):
            self.draw_story_items(g)
        elif isinstance(g, horror.HorrorGame):
            self.draw_horror_items(g)
        # who is being carried in Janis's or Yolanta's arms?
        carried = {}
        for role, b in (("cat", g.cat), ("fox", g.fox)):
            if b.hold > 0 and not (role == "cat" and g.cat.hidden):
                holder = next((n for n in g.npcs if n.kind == b.held_by
                               and (n.holding > 0 or getattr(n, "carrying", False))), None)
                if holder is not None:
                    carried[id(holder)] = (role, b)
        carried_bodies = {id(b) for _, b in carried.values()}
        bodies = [(n, n.kind) for n in g.npcs]
        if id(g.fox) not in carried_bodies and not getattr(g.fox, "hidden", False):
            bodies.append((g.fox, "fox"))
        if not g.cat.hidden and id(g.cat) not in carried_bodies:
            bodies.append((g.cat, "cat"))
        for b, key in sorted(bodies, key=lambda e: e[0].y):
            alpha = None
            if key in ("blackcat", "gran") and b.life < 1.5 and b.holding <= 0:
                alpha = 255 if int(self.t * 10) % 2 else 110
            if key == "fox" and g.fox.cage > 0:      # drawn inside the carrier
                continue
            if key in ("cat", "fox") and getattr(b, "sleep", 0) > 0:
                fr = self.spr[key + "_sleep"][b.facing]
                scr.blit(fr, fr.get_rect(midbottom=(int(b.x), int(b.y) + HUD_H + 8)))
                zt = (self.t * 1.2) % 1.0
                self.text("z", self.f_small, (220, 228, 255), center=(int(b.x) + 10 + int(zt * 8), int(b.y) + HUD_H - 18 - int(zt * 18)))
                self.text("z", self.f_tiny, (220, 228, 255), center=(int(b.x) + 18, int(b.y) + HUD_H - 30 - int(zt * 10)))
                continue
            r = self.draw_body(b, key, alpha, dt, closed_eyes=(key == "fox" and g.fox.kiss > 0))
            if id(b) in carried:
                role, pet = carried[id(b)]
                pr = self.draw_carried(r, b, role)
                if not getattr(b, "carrying", False):
                    total = GRAN_HOLD if pet.held_by == "gran" else JANIS_HOLD
                    col = (150, 170, 240) if pet.held_by == "janis" else PINK
                    bar(scr, pr.centerx - 16, r.top - 10, 32, 5, pet.hold / total, col)
                if pet.held_by == "janis" and role == "fox" and int(self.t * 6) % 2:
                    self.fx.burst(pr.centerx, pr.top - HUD_H, (255, 120, 170), 1, 40, 0.8, 3)
                continue
            if key == "fox":
                if g.fox.stun > 0:
                    self.stars(int(b.x), r.top)
                elif g.fox.kiss > 0:
                    if int(self.t * 6) % 2:
                        self.fx.burst(b.x, b.y - 18, (255, 120, 170), 1, 40, 0.8, 3)
                    bar(scr, int(b.x) - 16, r.top - 8, 32, 5, g.fox.kiss / JANIS_KISS, (255, 120, 170))
                elif g.fox.hold > 0:
                    bar(scr, int(b.x) - 16, r.top - 8, 32, 5, g.fox.hold / JANIS_HOLD, (150, 170, 240))
                    if g.fox.held_by == "janis" and int(self.t * 6) % 2:      # hearts while Janis holds him
                        self.fx.burst(b.x, b.y - 18, (255, 120, 170), 1, 40, 0.8, 3)
                elif g.fox.eat > 0:
                    scr.blit(self.spr["chicken"], self.spr["chicken"].get_rect(midbottom=(int(b.x), r.top)))
                elif g.fox.boost > 0 and int(self.t * 8) % 2:
                    self.fx.burst(b.x, b.y + 6, (255, 200, 120), 1, 30, 0.4, 2)
            if key == "cat" and g.cat.hold > 0:
                total = GRAN_HOLD if g.cat.held_by == "gran" else JANIS_HOLD
                col = (150, 170, 240) if g.cat.held_by == "janis" else PINK
                bar(scr, int(b.x) - 16, r.top - 8, 32, 5, g.cat.hold / total, col)

        if g.cat.hold > 0 and g.cat.held_by in ("gran", "yolanta"):
            self.heart_t -= dt
            if self.heart_t <= 0:
                self.heart_t = 0.25
                self.fx.burst(g.cat.x, g.cat.y - 16, PINK, 2, 40, 0.8, 3)

        self.fx.draw(scr)
        for h in self.big_hearts:
            h[2] -= dt
            h[1] -= 18 * dt
        self.big_hearts = [h for h in self.big_hearts if h[2] > 0]
        for x, y, life, size in self.big_hearts:
            k = size * (1.0 + 0.15 * math.sin(self.t * 10))         # pulsing
            img = pygame.transform.scale(self.spr["heart"], (int(40 * k), int(36 * k)))
            img.set_alpha(int(255 * min(1.0, life * 2)))
            scr.blit(img, img.get_rect(center=(int(x), int(y) + HUD_H)))
        self.draw_darkness(g)
        if isinstance(g, story.StoryGame):
            self.draw_story_marks(g)
        elif isinstance(g, horror.HorrorGame):
            self.draw_horror_marks(g, dt)

        for p in self.popups:
            p[3] -= dt
            p[2] -= 25 * dt
            if p[3] > 0:
                self.text(p[0], self.f_mid, p[4], center=(int(p[1]), int(p[2]) + HUD_H))
        self.popups = [p for p in self.popups if p[3] > 0]

    def draw_game(self, g, m, dt, state):
        self.texts.clear()
        self.draw_world(g, m, dt)
        self.draw_hud(g, m)

        if state == "play" and g.countdown > 0:
            self.overlay(110)
            box = pygame.Rect(W // 2 - 330, H // 2 - 200, 660, 330)
            self.panel(box, (150, 130, 96))
            self.text(f"Round {m.round}", self.f_big, (255, 255, 255), center=(W // 2, box.y + 40))
            self.text(logic.LEVEL["title"], self.f_mid, (236, 222, 190), center=(W // 2, box.y + 80))
            for i, role in enumerate(("cat", "fox")):
                y = box.y + 120 + i * 62
                side = SIDES[m.side_of(role)]
                icon = self.spr["cat_icon" if role == "cat" else "fox_icon"]
                self.screen.blit(icon, icon.get_rect(midleft=(box.x + 40, y + 13)))
                col = CAT_COL if role == "cat" else FOX_COL
                self.text(f"{PLAYER[m.player_of(role)]}  {'DI' if role == 'cat' else 'WALTER'}", self.f_mid, col, topleft=(box.x + 82, y + 1))
                kx = box.x + 330
                r = self.keys(kx, y, side["move"])
                r = self.key(r.right + 14, y, side["names"][1])
                self.key(r.right + 6, y, side["names"][2])
            self.text(str(math.ceil(g.countdown)), self.f_huge, (255, 230, 120), center=(W // 2, box.bottom - 50))
        if g.dark and int(self.t * 2) % 2 and state == "play":
            self.text("LIGHTS OUT!", self.f_mid, (255, 240, 160), center=(W // 2, HUD_H + 20))
        if state == "pause":
            self.overlay()
            self.text("PAUSED", self.f_big, (255, 255, 255), center=(W // 2, H // 2 - 10))
            r = self.key(W // 2 - 130, H // 2 + 28, "P")
            self.text("Resume", self.f_mid, (220, 220, 220), topleft=(r.right + 8, r.y + 2))
            r = self.key(W // 2 + 20, H // 2 + 28, "Esc")
            self.text("Menu", self.f_mid, (220, 220, 220), topleft=(r.right + 8, r.y + 2))
        if state == "over":
            self.draw_round_over(g, m)

    def draw_round_over(self, g, m):
        self.overlay(150)
        msg, col = {
            "caught": ("WALTER CAUGHT DI!", FOX_COL),
            "wardrobe": ("WALTER SNIFFED OUT DI!", FOX_COL),
            "time": ("DI GOT AWAY!", CAT_COL),
            "fish": ("DI GOT ALL THE FISH!", CAT_COL),
            "hearts": ("THE BLACK CAT CHASED OFF WALTER!", CAT_COL),
        }[g.reason]
        cy = H // 2
        self.text(msg, self.f_big, col, center=(W // 2, cy - 70))
        self.text(f"point goes to {PLAYER[m.last]}", self.f_mid, (230, 230, 230), center=(W // 2, cy - 30))
        self.text(f"{PLAYER[0]}   {m.wins[0]} : {m.wins[1]}   {PLAYER[1]}", self.f_big,
                  (255, 255, 255), center=(W // 2, cy + 20))
        if m.done:
            self.text(f"{PLAYER[m.last].upper()} WINS THE MATCH!", self.f_big, (255, 230, 120),
                      center=(W // 2, cy + 75))
            self.hints(W // 2, cy + 105, [("Enter", "New match"), ("Esc", "Menu")])
        else:
            self.text(f"First to {WINS_NEEDED} wins. Roles swap next round.",
                      self.f_small, (210, 210, 210), center=(W // 2, cy + 65))
            self.hints(W // 2, cy + 90, [("Enter", "Next round"), ("Esc", "Menu")])

    def overlay(self, alpha=120):
        o = pygame.Surface((W, H), pygame.SRCALPHA)
        o.fill((10, 8, 14, alpha))
        self.screen.blit(o, (0, 0))

    def key(self, x, y, label, h=26, font=None):
        """Draw a keyboard key (rounded box with its label). Returns its rect."""
        font = font or self.f_small
        scr = self.screen
        arrow = label in ("UP", "DOWN", "LEFT", "RIGHT")
        w = h if (arrow or len(label) == 1) else font.size(label)[0] + 14
        rect = pygame.Rect(x, y, w, h)
        pygame.draw.rect(scr, (20, 16, 24), rect.move(0, 3), border_radius=6)
        pygame.draw.rect(scr, (236, 230, 216), rect, border_radius=6)
        pygame.draw.rect(scr, (150, 140, 128), rect, 1, border_radius=6)
        if arrow:
            cx, cy, k = rect.centerx, rect.centery, h // 4
            pts = {"UP": [(cx, cy - k), (cx - k, cy + k // 2), (cx + k, cy + k // 2)],
                   "DOWN": [(cx, cy + k), (cx - k, cy - k // 2), (cx + k, cy - k // 2)],
                   "LEFT": [(cx - k, cy), (cx + k // 2, cy - k), (cx + k // 2, cy + k)],
                   "RIGHT": [(cx + k, cy), (cx - k // 2, cy - k), (cx - k // 2, cy + k)]}[label]
            pygame.draw.polygon(scr, (44, 38, 46), pts)
        else:
            self.text(label, font, (44, 38, 46), center=rect.center, shadow=False)
        return rect

    def keys(self, x, y, labels, h=26, font=None, gap=4):
        r = None
        for lab in labels:
            r = self.key(x, y, lab, h, font)
            x = r.right + gap
        return r

    def hints(self, cx, y, items, font=None, h=26):
        """A centred row of  [key] label   [key] label ..."""
        font = font or self.f_small
        def kw(k):
            return h if len(k) == 1 or k in ("UP", "DOWN", "LEFT", "RIGHT") else font.size(k)[0] + 14
        total = sum(kw(k) + 8 + font.size(t)[0] for k, t in items) + 34 * (len(items) - 1)
        x = cx - total // 2
        for k, t in items:
            r = self.key(x, y, k, h, font)
            tr = self.text(t, font, (226, 222, 214), topleft=(r.right + 8, y + (h - font.get_height()) // 2 + 1))
            x = tr.right + 34

    def panel(self, rect, accent=(96, 84, 104)):
        s = pygame.Surface(rect.size, pygame.SRCALPHA)
        pygame.draw.rect(s, (22, 18, 26, 228), s.get_rect(), border_radius=14)
        self.screen.blit(s, rect)
        pygame.draw.rect(self.screen, accent, rect, 2, border_radius=14)

    def ability(self, x, y, icon, label, key, cd, total, active=False):
        """Ability badge: icon, label with key, and a cooldown bar."""
        self.screen.blit(icon, icon.get_rect(midleft=(x, y + 8)))
        x += icon.get_width() + 5
        if active:
            self.text(f"{label}: active!", self.f_tiny, (255, 230, 120), topleft=(x, y + 1))
        elif cd <= 0:
            r = self.key(x, y, key, 16, self.f_tiny)
            self.text(label, self.f_tiny, (160, 240, 160), topleft=(r.right + 4, y + 1))
        else:
            self.text(label, self.f_tiny, (150, 140, 160), topleft=(x, y + 1))
            lw = self.f_tiny.size(label)[0]
            bar(self.screen, x + lw + 5, y + 6, 40, 5, 1 - cd / total, (200, 190, 120))

    def draw_hud(self, g, m):
        scr = self.screen
        pygame.draw.rect(scr, (34, 28, 42), (0, 0, W, HUD_H))
        pygame.draw.line(scr, (80, 66, 96), (0, HUD_H - 1), (W, HUD_H - 1), 2)
        cat_side, fox_side = SIDES[m.side_of("cat")]["names"], SIDES[m.side_of("fox")]["names"]

        # cat
        scr.blit(self.spr["cat_icon"], (10, 8))
        r = self.text(f"DI  {PLAYER[m.cat_player]}", self.f_mid, CAT_COL, topleft=(44, 6))
        for i in range(FISH_WIN):
            scr.blit(self.fish_icon if i < g.fish_got else self.fish_icon_dim, (r.right + 8 + i * 19, 12))
        if g.cat.hidden:
            r = self.text(f"In wardrobe {math.ceil(g.cat.hide_t)}s.  Move: next wardrobe", self.f_tiny, PINK,
                          topleft=(44, 31))
            k = self.key(r.right + 10, 29, cat_side[1], 16, self.f_tiny)
            self.text("get out", self.f_tiny, PINK, topleft=(k.right + 4, 31))
        elif g.cat.sleep > 0:
            self.text("fast asleep on a comfy bed...", self.f_tiny, (200, 210, 255), topleft=(44, 31))
        elif g.cat.hold > 0:
            who = "Janis" if g.cat.held_by == "janis" else "Yolanta"
            self.text(f"{who} has you!", self.f_tiny, PINK, topleft=(44, 31))
        else:
            self.ability(44, 29, self.spr["blackcat_icon"], "black cat", cat_side[2], g.cat.summon_cd,
                         BLACKCAT_COOLDOWN, active=g.npc("blackcat") is not None)
            k = self.key(186, 29, cat_side[1], 16, self.f_tiny)
            if g.cat.ward_cd > 0:
                self.text(f"door, vase  (wardrobe in {math.ceil(g.cat.ward_cd)}s)", self.f_tiny,
                          (150, 140, 160), topleft=(k.right + 4, 31))
            else:
                self.text("door, vase, wardrobe", self.f_tiny, (200, 200, 210), topleft=(k.right + 4, 31))

        # timer
        if g.time_left is None:
            self.text("NO TIMER", self.f_mid, (200, 200, 210), center=(W // 2 + 30, HUD_H // 2 + 2))
        else:
            tl = max(0, math.ceil(g.time_left))
            col = (255, 90, 90) if tl <= 10 else (255, 255, 255)
            self.text(f"{tl // 60}:{tl % 60:02d}", self.f_big, col, center=(W // 2 + 30, HUD_H // 2 + 2))

        # fox
        rx = W - 290
        scr.blit(self.spr["fox_icon"], (rx, 8))
        r = self.text(f"WALTER  {PLAYER[1 - m.cat_player]}", self.f_mid, FOX_COL, topleft=(rx + 34, 6))
        for i in range(FOX_HEARTS):
            img = self.spr["heart"] if i < g.fox.hearts else self.spr["heart_empty"]
            scr.blit(img, (r.right + 8 + i * 20, 8))
        if g.fox.cage > 0:
            k = self.key(rx + 34, 29, fox_side[1], 16, self.f_tiny)
            self.text(f"In the carrier! Tap to get out ({math.ceil(g.fox.cage)}s)", self.f_tiny,
                      (255, 200, 120), topleft=(k.right + 4, 31))
        elif g.fox.sleep > 0:
            self.text("fast asleep...", self.f_tiny, (200, 210, 255), topleft=(rx + 34, 31))
        elif g.fox.stun > 0:
            self.text("stunned!", self.f_tiny, (255, 230, 80), topleft=(rx + 34, 31))
        elif g.fox.kiss > 0:
            self.text("kissed by Janis!", self.f_tiny, (255, 140, 190), topleft=(rx + 34, 31))
        elif g.fox.hold > 0:
            who = "Janis" if g.fox.held_by == "janis" else "Yolanta"
            self.text(f"{who} has you!", self.f_tiny, (170, 190, 255), topleft=(rx + 34, 31))
        elif g.fox.eat > 0:
            self.text("eating chicken...", self.f_tiny, (255, 200, 120), topleft=(rx + 34, 31))
        else:
            self.ability(rx + 34, 29, self.spr["star"], "dash", fox_side[1], g.fox.dash_cd, DASH_COOLDOWN)
            self.ability(rx + 146, 29, self.spr["gran_icon"], "Yolanta", fox_side[2], g.fox.summon_cd,
                         GRAN_COOLDOWN, active=g.perk_active())

    def draw_menu(self, dt):
        self.texts.clear()
        self.t += dt
        scr = self.screen
        scr.blit(self.bg, (0, HUD_H))
        self.overlay(150)
        f = int(self.t * 6) % 2

        def show(key, facing, cx, by, scale=1.0):
            img = self.spr[key][facing][f]
            img = pygame.transform.scale(img, (int(img.get_width() * scale), int(img.get_height() * scale)))
            scr.blit(img, img.get_rect(midbottom=(cx, by)))

        # title
        bob = math.sin(self.t * 2) * 3
        r = self.text("BLUE BLOOD", self.f_title, (120, 160, 255), center=(W // 2, 54 + bob))
        pygame.draw.line(scr, (230, 196, 90), (r.left + 10, r.bottom + 2), (r.right - 10, r.bottom + 2), 2)
        self.text("Di the kitten runs, Walter the fox chases. Roles swap every round. First to 3 wins.",
                  self.f_small, (226, 222, 214), center=(W // 2, 112))

        follow = CONTROLS["follow_role"]

        def role_card(rect, role, title, goal, rows, tips, col):
            self.panel(rect, col)
            show(role, 1 if role == "cat" else -1, rect.x + 62, rect.y + 84, 1.9)
            self.text(title, self.f_big, col, topleft=(rect.x + 120, rect.y + 14))
            self.text(goal, self.f_small, (236, 232, 224), topleft=(rect.x + 122, rect.y + 58))
            side = SIDES[0 if role == "cat" else 1]
            y = rect.y + 100
            for kind, label in rows:
                if kind == "move":
                    k = self.keys(rect.x + 24, y, side["move"]) if follow else \
                        self.key(rect.x + 24, y, "Move")
                else:
                    idx = 1 if kind == "action" else 2
                    k = self.key(rect.x + 24, y, side["names"][idx] if follow else kind.capitalize())
                self.text(label, self.f_small, (236, 232, 224), topleft=(max(k.right, rect.x + 140) + 12, y + 4))
                y += 36
            y += 4
            for tip in tips:
                pygame.draw.circle(scr, col, (rect.x + 30, y + 9), 3)
                self.text(tip, self.f_small, (196, 190, 182), topleft=(rect.x + 44, y))
                y += 25

        cw, ch, top = 556, 318, 136
        role_card(pygame.Rect(W // 2 - cw - 12, top, cw, ch), "cat", "DI THE KITTEN",
                  ("Collect 5 fish" if SETTINGS["timer"] is None
                   else f"Survive {timer_label(SETTINGS['timer'])} or collect 5 fish"),
                  [("move", "Run"), ("action", "Door, vase or wardrobe"), ("perk", "Call the black cat")],
                  ["Smashed vases slow the fox, but the noise brings help",
                   "Hide in a wardrobe, sneak to another one",
                   "Careful: a comfy pet bed makes you doze off"], CAT_COL)
        role_card(pygame.Rect(W // 2 + 12, top, cw, ch), "fox", "WALTER THE FOX",
                  "Catch the kitten! You have 3 hearts",
                  [("move", "Run"), ("action", "Dash"), ("perk", "Call Yolanta to grab the kitten")],
                  ["Wait at a wardrobe to sniff out the kitten",
                   "Roast chicken makes you faster",
                   "Caught by Janis 3 times: the carrier. Tap to get out"], FOX_COL)

        # the residents
        strip = pygame.Rect(W // 2 - cw - 12, top + ch + 14, cw * 2 + 24, 64)
        self.panel(strip, (120, 112, 128))
        show("janis", 1, strip.x + 36, strip.bottom - 8, 0.9)
        show("gran", 1, strip.x + 74, strip.bottom - 8, 0.9)
        self.text("Janis and Yolanta, Walter's owners, wander the house and grab anyone they spot.",
                  self.f_small, (236, 232, 224), topleft=(strip.x + 110, strip.y + 12))
        self.text("Janis adores Walter the fox. When the lights go out, he goes to switch them back on.",
                  self.f_small, (196, 190, 182), topleft=(strip.x + 110, strip.y + 36))

        # controls & settings
        y = strip.bottom + 18
        if not follow:
            self.hints(W // 2, y, [("WASD", "Player 1 moves"), ("E", "action"), ("Q", "perk"),
                                   ("Arrows", "Player 2 moves"), (".", "action"), ("/", "perk")], self.f_tiny, 22)
            y += 30
        style = "Manor" if STYLE["name"] == "manor" else "House"
        keys_mode = "follow the role" if follow else "stay with the player"
        self.hints(W // 2, y, [("R", f"Timer: {timer_label(SETTINGS['timer'])}"), ("T", f"Style: {style}"),
                               ("C", f"Keys {keys_mode}"), ("F11", "Fullscreen")],
                   self.f_small, 24)
        self.hints(W // 2, H - 44, [("Enter", "Play together"), ("O", "Play online"), ("S", "Stories")],
                   self.f_mid, 32)

def draw_online(rnd, dt, addr, editing, mode, code, msg):
    """The "Play online" screen."""
    rnd.texts.clear()
    rnd.t += dt
    rnd.screen.blit(rnd.bg, (0, HUD_H))
    rnd.overlay(170)
    box = pygame.Rect(W // 2 - 360, 110, 720, 470)
    rnd.panel(box, (120, 160, 255))
    rnd.text("PLAY ONLINE", rnd.f_big, (120, 160, 255), center=(W // 2, box.y + 46))
    rnd.text("Two computers, one match. Each player sees their own screen.", rnd.f_small,
             (214, 210, 202), center=(W // 2, box.y + 88))
    y = box.y + 130
    rnd.text("Server", rnd.f_small, (180, 176, 170), topleft=(box.x + 50, y + 4))
    field = pygame.Rect(box.x + 140, y, 420, 32)
    pygame.draw.rect(rnd.screen, (40, 34, 46), field, border_radius=6)
    pygame.draw.rect(rnd.screen, (255, 230, 150) if editing else (90, 84, 100), field, 2, border_radius=6)
    caret = "|" if editing and int(rnd.t * 2) % 2 else ""
    rnd.text(addr + caret, rnd.f_small, (240, 236, 228), topleft=(field.x + 10, field.y + 7), shadow=False)
    if not editing:
        k = rnd.key(field.right + 16, y + 3, "A")
        rnd.text("change", rnd.f_tiny, (180, 176, 170), topleft=(k.right + 6, y + 8))
    y += 70
    if mode == "join":
        rnd.text("Type the room code your friend got:", rnd.f_mid, (236, 232, 224), center=(W // 2, y + 10))
        cf = pygame.Rect(W // 2 - 110, y + 40, 220, 64)
        pygame.draw.rect(rnd.screen, (40, 34, 46), cf, border_radius=10)
        pygame.draw.rect(rnd.screen, (255, 230, 150), cf, 2, border_radius=10)
        rnd.text((code + ("_" if int(rnd.t * 2) % 2 else " ")).ljust(4), rnd.f_big, (255, 236, 170),
                 center=cf.center, shadow=False)
        rnd.hints(W // 2, y + 130, [("Enter", "Join"), ("Esc", "Back")])
    elif editing:
        rnd.text("Type the server address (an IP like 192.168.1.20, or a web address),", rnd.f_small,
                 (214, 210, 202), center=(W // 2, y + 10))
        rnd.text("then press Enter.", rnd.f_small, (214, 210, 202), center=(W // 2, y + 36))
        rnd.hints(W // 2, y + 80, [("Enter", "Save"), ("Esc", "Cancel")])
    else:
        r = rnd.key(box.x + 120, y, "H", 34, rnd.f_mid)
        rnd.text("Host a game", rnd.f_mid, (236, 232, 224), topleft=(r.right + 14, y + 4))
        rnd.text("You get a room code to send to your friend", rnd.f_small, (180, 176, 170),
                 topleft=(r.right + 14, y + 36))
        y += 86
        r = rnd.key(box.x + 120, y, "J", 34, rnd.f_mid)
        rnd.text("Join a game", rnd.f_mid, (236, 232, 224), topleft=(r.right + 14, y + 4))
        rnd.text("Type the code your friend got", rnd.f_small, (180, 176, 170), topleft=(r.right + 14, y + 36))
        y += 96
        rnd.text(f"Round timer: {timer_label(SETTINGS['timer'])}  (the host's setting, change it with R in the menu)",
                 rnd.f_tiny, (170, 166, 160), center=(W // 2, y))
        rnd.hints(W // 2, box.bottom - 46, [("Esc", "Back to the menu")])
    if msg:
        rnd.text(msg, rnd.f_small, (255, 140, 130), center=(W // 2, box.bottom + 30))


def draw_waiting(rnd, dt, client):
    rnd.texts.clear()
    rnd.t += dt
    rnd.screen.blit(rnd.bg, (0, HUD_H))
    rnd.overlay(170)
    box = pygame.Rect(W // 2 - 330, 150, 660, 380)
    rnd.panel(box, (120, 160, 255))
    if client.status == "error":
        rnd.text("Something went wrong", rnd.f_big, (255, 150, 140), center=(W // 2, box.y + 70))
        rnd.text(client.error or "", rnd.f_small, (236, 232, 224), center=(W // 2, box.y + 140))
        rnd.text("Check the server address and that the server is running.", rnd.f_small,
                 (180, 176, 170), center=(W // 2, box.y + 175))
    elif client.code:
        rnd.text("Room code", rnd.f_mid, (214, 210, 202), center=(W // 2, box.y + 60))
        rnd.text(client.code, rnd.f_huge, (255, 236, 170), center=(W // 2, box.y + 140))
        rnd.text("Send this code to your friend. They choose Join and type it.", rnd.f_small,
                 (236, 232, 224), center=(W // 2, box.y + 220))
        dots = "." * (1 + int(rnd.t * 2) % 3)
        rnd.text("Waiting for the second player" + dots, rnd.f_small, (180, 176, 170), center=(W // 2, box.y + 256))
    else:
        if client.started is None:
            client.started = rnd.t
        dots = "." * (1 + int(rnd.t * 2) % 3)
        rnd.text("Connecting" + dots, rnd.f_big, (236, 232, 224), center=(W // 2, box.y + 150))
        rnd.text(client.url, rnd.f_small, (180, 176, 170), center=(W // 2, box.y + 210))
        if rnd.t - client.started > 5:
            rnd.text("The server is waking up. A free cloud server can take up to a minute.",
                     rnd.f_small, (214, 210, 202), center=(W // 2, box.y + 250))
    rnd.hints(W // 2, box.bottom - 50, [("Esc", "Cancel")])


SNEAK_KEYS = (pygame.KSCAN_LSHIFT, pygame.KSCAN_RSHIFT, pygame.KSCAN_LCTRL, pygame.KSCAN_RCTRL, pygame.KSCAN_Q)


def new_story(sel):
    if sel == 0:
        return story.StoryGame("di")
    if sel == 1:
        return story.StoryGame("walter")
    return horror.HorrorGame("bath" if sel == 2 else "dressup", SETTINGS["nightmare"])


def make_window(fullscreen):
    if sys.platform == "emscripten":              # browser build
        return pygame.display.set_mode((W, H))
    if fullscreen:                                # the real screen resolution
        return pygame.display.set_mode((0, 0), pygame.FULLSCREEN)
    return pygame.display.set_mode((W, H), pygame.RESIZABLE)


def dpi_aware():
    """On Windows with display scaling (125%, 150%...) stop the system from blurring the window."""
    if sys.platform == "win32":
        try:
            import ctypes
            try:
                ctypes.windll.shcore.SetProcessDpiAwareness(2)
            except Exception:
                ctypes.windll.user32.SetProcessDPIAware()
        except Exception:
            pass


async def main():
    dpi_aware()
    try:
        pygame.mixer.pre_init(sfx.RATE, -16, 2, 512)
    except Exception:
        pass
    pygame.init()
    sfx.init()
    pygame.display.set_caption("Blue Blood")
    fullscreen = True
    screen = make_window(fullscreen)
    clock = pygame.time.Clock()
    rnd = Renderer(screen)
    game = Game()
    match = Match()
    state = "menu"
    held = set()   # physical keys currently held down
    # online
    client = None
    mirror = None
    addr, editing, mode, code, msg = load_server(), False, None, "", ""
    addr_backup = addr
    last_sent, send_timer, net_round = None, 0.0, None
    sgame, story_sel, story_paused = None, 0, False

    while True:
        dt = min(clock.tick(60) / 1000.0, 0.05)
        keys_down = set()
        typed = ""
        for e in pygame.event.get():
            if e.type == pygame.TEXTINPUT:
                typed += e.text
            if e.type == pygame.QUIT:
                pygame.quit()
                return
            if e.type == pygame.KEYDOWN:
                if e.scancode == pygame.KSCAN_F11 and sys.platform != "emscripten":
                    fullscreen = not fullscreen
                    rnd.window = make_window(fullscreen)
                keys_down.add(e.scancode)
                held.add(e.scancode)
            elif e.type == pygame.KEYUP:
                held.discard(e.scancode)
            elif e.type == getattr(pygame, "WINDOWFOCUSLOST", -1):
                held.clear()

        if state == "menu":
            if pygame.KSCAN_S in keys_down:
                state = "stories"
            if pygame.KSCAN_O in keys_down:
                state, editing, mode, code, msg = "online", False, None, "", ""
                typed = ""
            if pygame.KSCAN_R in keys_down:
                SETTINGS["timer"] = TIMERS[(TIMERS.index(SETTINGS["timer"]) + 1) % len(TIMERS)]
            if pygame.KSCAN_C in keys_down:
                CONTROLS["follow_role"] = not CONTROLS["follow_role"]
            if pygame.KSCAN_T in keys_down:
                STYLE["name"] = "classic" if STYLE["name"] == "manor" else "manor"
            if pygame.KSCAN_RETURN in keys_down:
                match = Match()
                game = Game(level=match.level, round_time=SETTINGS["timer"])
                rnd.reset()
                state = "play"
            rnd.draw_menu(dt)
        elif state == "play":
            if pygame.KSCAN_P in keys_down or pygame.KSCAN_ESCAPE in keys_down:
                state = "pause"
            else:
                game.step(dt, match.inputs(held, keys_down))
                rnd.handle_events(game)
                if game.winner:
                    match.finish_round(game.winner)
                    state = "over"
            rnd.draw_game(game, match, dt, state)
        elif state == "pause":
            if pygame.KSCAN_P in keys_down:
                state = "play"
            elif pygame.KSCAN_ESCAPE in keys_down:
                state = "menu"
            rnd.draw_game(game, match, 0, state)
        elif state == "stories":
            for i, k in enumerate((pygame.KSCAN_1, pygame.KSCAN_2, pygame.KSCAN_3, pygame.KSCAN_4)):
                if k in keys_down:
                    story_sel = i
            if pygame.KSCAN_LEFT in keys_down or pygame.KSCAN_A in keys_down:
                story_sel = (story_sel - 1) % 4
            if pygame.KSCAN_RIGHT in keys_down or pygame.KSCAN_D in keys_down:
                story_sel = (story_sel + 1) % 4
            if pygame.KSCAN_N in keys_down:
                SETTINGS["nightmare"] = not SETTINGS["nightmare"]
            picked = any(k in keys_down for k in (pygame.KSCAN_1, pygame.KSCAN_2, pygame.KSCAN_3, pygame.KSCAN_4))
            if pygame.KSCAN_RETURN in keys_down or picked:
                sgame = new_story(story_sel)
                rnd.reset()
                rnd.cam = None
                story_paused = False
                state = "story"
            elif pygame.KSCAN_ESCAPE in keys_down:
                state = "menu"
            if state == "stories":
                rnd.draw_stories_menu(dt, story_sel)
        elif state == "story":
            scary = isinstance(sgame, horror.HorrorGame)
            if pygame.KSCAN_M in keys_down:
                sfx.STATE["muted"] = not sfx.STATE["muted"]
            if sgame.result:
                if pygame.KSCAN_RETURN in keys_down:
                    sgame = new_story(story_sel)
                    rnd.reset()
                    rnd.cam = None
                elif pygame.KSCAN_ESCAPE in keys_down:
                    state = "menu"
            elif scary and sgame.countdown > 0:            # the horror intro waits for you
                if pygame.KSCAN_N in keys_down:
                    SETTINGS["nightmare"] = not SETTINGS["nightmare"]
                    sgame = new_story(story_sel)
                elif pygame.KSCAN_RETURN in keys_down or pygame.KSCAN_SPACE in keys_down:
                    sgame.countdown = 0
                elif pygame.KSCAN_ESCAPE in keys_down:
                    state = "menu"
            elif pygame.KSCAN_P in keys_down or (pygame.KSCAN_ESCAPE in keys_down and not story_paused):
                story_paused = not story_paused
            elif pygame.KSCAN_ESCAPE in keys_down and story_paused:
                state = "menu"
            if state == "story":
                if not story_paused:
                    inp = online_input(held, keys_down)
                    inp["sneak"] = any(k in held for k in SNEAK_KEYS)
                    sgame.step(dt, inp)
                    rnd.handle_events(sgame)
                rnd.draw_story(sgame, 0 if story_paused else dt, "pause" if story_paused else "play")
        elif state == "online":
            if editing:
                if pygame.KSCAN_BACKSPACE in keys_down:
                    addr = addr[:-1]
                addr += "".join(ch for ch in typed if ch.isprintable() and ch != " ")
                if pygame.KSCAN_RETURN in keys_down and addr:
                    editing = False
                    save_server(addr)
                elif pygame.KSCAN_ESCAPE in keys_down:
                    editing, addr = False, addr_backup
            elif mode == "join":
                if pygame.KSCAN_BACKSPACE in keys_down:
                    code = code[:-1]
                code = (code + "".join(ch for ch in typed.upper() if ch.isalpha()))[:4]
                if pygame.KSCAN_RETURN in keys_down and len(code) == 4:
                    client = NetClient(addr)
                    client.send({"type": "join", "code": code})
                    state, mirror, net_round = "net", None, None
                elif pygame.KSCAN_ESCAPE in keys_down:
                    mode = None
            else:
                if pygame.KSCAN_A in keys_down:
                    editing, addr_backup, msg = True, addr, ""
                elif pygame.KSCAN_J in keys_down:
                    mode, code, msg = "join", "", ""
                elif pygame.KSCAN_H in keys_down:
                    client = NetClient(addr)
                    client.send({"type": "host", "timer": SETTINGS["timer"]})
                    state, mirror, net_round = "net", None, None
                elif pygame.KSCAN_ESCAPE in keys_down:
                    state = "menu"
            if state == "online":
                draw_online(rnd, dt, addr, editing, mode, code, msg)
        elif state == "net":
            leave = pygame.KSCAN_ESCAPE in keys_down
            if client.snap is None or client.meta is None:
                draw_waiting(rnd, dt, client)
                if client.status == "error" and client.error == "No game with this code":
                    msg = "No game with this code. Check it and try again."
                    leave = True
                    state = "online"
            else:
                meta = client.meta
                if mirror is None:
                    mirror = net.MirrorGame(client.snap["lvl"])
                if meta["round"] != net_round:
                    net_round = meta["round"]
                    rnd.reset()
                mirror.apply(client.snap)
                mirror.events = client.take_events()
                rnd.handle_events(mirror)
                mirror.smooth(dt)
                you = meta["you"]
                PLAYER[:] = ["You", "Friend"] if you == 0 else ["Friend", "You"]
                rnd.viewer = "cat" if meta["cat_player"] == you else "fox"
                if meta["state"] == "play":
                    inp = online_input(held, keys_down)
                    send_timer -= dt
                    if inp["act"] or inp["summon"] or (inp["dx"], inp["dy"]) != last_sent or send_timer <= 0:
                        client.send(dict(inp, type="input"))
                        last_sent, send_timer = (inp["dx"], inp["dy"]), 0.25
                elif pygame.KSCAN_RETURN in keys_down:
                    client.send({"type": "next"})
                view = "play" if meta["state"] == "play" else "over"
                rnd.draw_game(mirror, NetMatch(meta), dt, view)
                if client.status in ("left", "error", "closed"):
                    rnd.overlay(150)
                    text = "Your friend left the game." if client.status == "left" else \
                        (client.error or "The connection was closed.")
                    rnd.text(text, rnd.f_big, (255, 236, 170), center=(W // 2, H // 2 - 20))
                    rnd.hints(W // 2, H // 2 + 40, [("Esc", "Back to the menu")])
            if leave and state == "net":
                client.close()
                client, mirror = None, None
                PLAYER[:] = ["Player 1", "Player 2"]
                rnd.viewer = None
                state = "menu"
            elif leave:
                client.close()
                client, mirror = None, None
        elif state == "over":
            if pygame.KSCAN_RETURN in keys_down:
                if match.done:
                    match = Match()
                else:
                    match.next_round()
                game.new_round(match.level)
                rnd.reset()
                state = "play"
            elif pygame.KSCAN_ESCAPE in keys_down:
                state = "menu"
            rnd.draw_game(game, match, dt, state)

        rnd.present()
        pygame.display.flip()
        await asyncio.sleep(0)  # required for the browser build (pygbag)


if __name__ == "__main__":
    asyncio.run(main())
