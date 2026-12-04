"""Story stage: shadow-puppet style figures and objects that act out each line of a katha / seekh.
Each script line is read for words (raja, rishi, haathi, parvat, nadi, tapasya ...) and turned into a small scene:
one background (mountain, palace, forest, water, yagya fire, night sky) and up to two actors with a pose.
A Sheet column 'Scenes' can override this per line, e.g. "forest | child:pray, devta:bless".
Drawn at 2x and scaled down, so edges stay smooth."""
import math, re
import numpy as np
from PIL import Image, ImageDraw, ImageFilter

SW, SH = 1080, 760            # stage size on screen (1x)
K = 2                         # supersampling
GY = 640                      # ground line inside the stage (1x)
SIL = (96, 34, 52)            # figure fill (warm leather, like shadow puppets)
BGF = (38, 20, 50)            # background shapes
DIM = (150, 118, 80)          # dim rim for background shapes
RIM = (238, 192, 98)          # gold outline
SAF = (255, 150, 44)
CREAM = (252, 236, 205)
WATER = (90, 120, 200)


def _c(col, a): return col + (int(max(0, min(1, a)) * 255),)


class Pen:
    """Drawing helper in 1x stage coordinates. bg=True draws dimmer outlines and darker fills (scenery)."""
    def __init__(self, d, a=1.0, bg=False):
        self.d = d; self.a = a; self.bg = bg

    def _f(self, fill): return BGF if (self.bg and fill == SIL) else fill
    def _r(self, rim): return DIM if (self.bg and rim == RIM) else rim

    def P(self, x, y): return (x * K, y * K)

    def poly(self, pts, fill=SIL, rim=RIM, w=3):
        fill, rim = self._f(fill), self._r(rim)
        self.d.polygon([self.P(*p) for p in pts], fill=_c(fill, self.a) if fill else None)
        if rim and w: self.d.line([self.P(*p) for p in pts + [pts[0]]], fill=_c(rim, self.a), width=int(w * K), joint='curve')

    def circ(self, x, y, r, fill=SIL, rim=RIM, w=3):
        fill, rim = self._f(fill), self._r(rim)
        self.d.ellipse((K * (x - r), K * (y - r), K * (x + r), K * (y + r)), fill=_c(fill, self.a) if fill else None,
                       outline=_c(rim, self.a) if rim and w else None, width=int(w * K))

    def ell(self, x, y, rx, ry, fill=SIL, rim=RIM, w=3):
        fill, rim = self._f(fill), self._r(rim)
        self.d.ellipse((K * (x - rx), K * (y - ry), K * (x + rx), K * (y + ry)), fill=_c(fill, self.a) if fill else None,
                       outline=_c(rim, self.a) if rim and w else None, width=int(w * K))

    def line(self, pts, col=RIM, w=3):
        col = self._r(col)
        self.d.line([self.P(*p) for p in pts], fill=_c(col, self.a), width=int(w * K), joint='curve')

    def limb(self, a, b, w, fill=SIL, rim=RIM):
        """Thick limb with a gold edge: a rim line, then a fill line on top."""
        self.d.line([self.P(*a), self.P(*b)], fill=_c(rim, self.a), width=int((w + 5) * K))
        self.d.line([self.P(*a), self.P(*b)], fill=_c(fill, self.a), width=int(w * K))
        for p, r in ((a, w / 2), (b, w / 2)):
            self.circ(p[0], p[1], r, fill=fill, rim=None, w=0)


def _rot(p, c, ang):
    s, co = math.sin(ang), math.cos(ang)
    return (c[0] + (p[0] - c[0]) * co - (p[1] - c[1]) * s, c[1] + (p[0] - c[0]) * s + (p[1] - c[1]) * co)


# ======================= people =======================
def person(pen, cx, gy, h, kind='man', pose='stand', t=0.0, face=1):
    """kind: man, child, woman, king, sage, devta, warrior, vanar. pose: stand, walk, pray, bless, sit, bow, raise."""
    f = face; bob = math.sin(t * 2.2) * h * 0.006
    if pose == 'sit': return seated(pen, cx, gy, h * (0.85 if kind == 'child' else 1.0), kind, t, f)
    if kind == 'child': h *= 0.62
    r = h * 0.085; top = gy - h + bob
    hx, hy = cx, top + r
    sh_y = top + 2.2 * r; sw = h * 0.15; hip_y = gy - h * 0.47
    walk = pose == 'walk'; ph = t * 5.0
    # legs
    if kind in ('woman', 'sage', 'devta', 'king'):
        hem = h * (0.20 if kind == 'woman' else 0.17)
        pen.poly([(cx - sw * 0.9, sh_y + r * 0.4), (cx + sw * 0.9, sh_y + r * 0.4), (cx + hem, gy - 4), (cx - hem, gy - 4)])
        if kind == 'woman':   # pallu drape
            pen.line([(cx + f * sw * 0.8, sh_y + r * 0.3), (cx - f * hem * 0.6, hip_y + h * 0.1), (cx - f * hem * 0.9, gy - h * 0.12)], col=SAF, w=4)
        if kind in ('king', 'devta'):
            pen.line([(cx - hem * 0.75, gy - h * 0.12), (cx + hem * 0.75, gy - h * 0.12)], col=SAF, w=3)
    else:
        sw_l = math.sin(ph) * 0.35 if walk else 0.0
        for s in (-1, 1):
            a = sw_l * s; foot = (cx + s * h * 0.06 + math.sin(a) * h * 0.42, gy - 4 - max(0, math.cos(ph + (s > 0) * math.pi)) * (h * 0.03 if walk else 0))
            pen.limb((cx + s * h * 0.045, hip_y), foot, h * 0.06)
        pen.poly([(cx - sw * 0.85, sh_y + r * 0.3), (cx + sw * 0.85, sh_y + r * 0.3), (cx + h * 0.11, hip_y + h * 0.06), (cx - h * 0.11, hip_y + h * 0.06)])
        pen.poly([(cx - h * 0.12, hip_y - h * 0.02), (cx + h * 0.12, hip_y - h * 0.02), (cx + h * 0.10, hip_y + h * 0.16), (cx - h * 0.10, hip_y + h * 0.16)], fill=SIL, rim=SAF, w=2)
    # arms
    S = (cx - f * sw * 0.75, sh_y + r * 0.5); S2 = (cx + f * sw * 0.75, sh_y + r * 0.5); aw = h * 0.045; L = h * 0.33
    if pose == 'pray':
        mid = (cx + f * h * 0.09, sh_y + h * 0.12)
        pen.limb(S, mid, aw); pen.limb(S2, mid, aw)
        pen.poly([(mid[0], mid[1] - h * 0.07), (mid[0] - h * 0.02, mid[1] + h * 0.01), (mid[0] + h * 0.02, mid[1] + h * 0.01)], fill=CREAM, rim=None, w=0)
    elif pose == 'bless':
        pen.limb(S, (S[0] - f * h * 0.03, S[1] + L), aw)
        el = (S2[0] + f * h * 0.10, S2[1] + h * 0.10); pen.limb(S2, el, aw); pen.limb(el, (el[0] + f * h * 0.03, el[1] - h * 0.14), aw)
        pen.circ(el[0] + f * h * 0.035, el[1] - h * 0.17, h * 0.03, fill=SAF, rim=RIM, w=2)
    elif pose == 'raise':
        pen.limb(S, (S[0] - f * h * 0.03, S[1] + L), aw)
        pen.limb(S2, (S2[0] + f * h * 0.16, S2[1] - h * 0.26 + math.sin(t * 3) * h * 0.02), aw)
    elif pose == 'bow' or kind == 'warrior':
        hand = (S2[0] + f * h * 0.30, S2[1] + h * 0.02); pen.limb(S2, hand, aw)
        pen.limb(S, (S[0] + f * h * 0.10, S[1] + h * 0.03), aw)
        bx = hand[0]; pen.d.arc((K * (bx - h * 0.12), K * (hand[1] - h * 0.26), K * (bx + h * 0.12), K * (hand[1] + h * 0.26)),
                               -90 if f > 0 else 90, 90 if f > 0 else 270, fill=_c(RIM, pen.a), width=int(4 * K))
        pen.line([(bx, hand[1] - h * 0.26), (bx - f * h * 0.10, hand[1]), (bx, hand[1] + h * 0.26)], col=CREAM, w=1.5)
    else:
        sw_a = math.sin(ph) * 0.4 if walk else math.sin(t * 1.3) * 0.04
        for s, P0 in ((-1, S), (1, S2)):
            side = -f if P0 is S else f
            a = sw_a * s + (0 if walk else side * 0.22); end = (P0[0] + math.sin(a) * L, P0[1] + math.cos(a) * L)
            pen.limb(P0, end, aw); pen.circ(end[0], end[1], aw * 0.62, fill=CREAM, rim=None, w=0)
        if kind == 'vanar':   # mace
            hp = (S2[0], S2[1] + L); pen.line([hp, (hp[0] + f * h * 0.02, hp[1] - h * 0.30)], col=RIM, w=5); pen.circ(hp[0] + f * h * 0.02, hp[1] - h * 0.34, h * 0.06, fill=SAF)
    # head + extras
    if kind == 'devta':
        pen.circ(hx, hy, r * 2.3, fill=None, rim=SAF, w=3); pen.circ(hx, hy, r * 2.6, fill=None, rim=RIM, w=1.5)
    if kind == 'vanar':
        pen.line([(cx - f * h * 0.08, hip_y), (cx - f * h * 0.30, hip_y - h * 0.05), (cx - f * h * 0.33, hip_y - h * 0.28), (cx - f * h * 0.24, hip_y - h * 0.34)], col=RIM, w=6)
    pen.circ(hx, hy, r)
    if kind in ('king', 'devta'):
        pts = [(hx - r * 1.0, hy - r * 0.6)]
        for i in range(5): pts += [(hx - r + i * r * 0.5 + r * 0.25, hy - r * (2.2 if i == 2 else 1.7)), (hx - r + (i + 1) * r * 0.5, hy - r * 1.05)]
        pts += [(hx + r * 1.0, hy - r * 0.6)]
        pen.poly(pts, fill=SAF, rim=RIM, w=2)
    elif kind == 'sage':
        pen.circ(hx, hy - r * 1.15, r * 0.55)
        pen.poly([(hx - r * 0.7, hy + r * 0.3), (hx + r * 0.7, hy + r * 0.3), (hx + f * r * 0.1, hy + r * 2.4)], fill=CREAM, rim=RIM, w=1.5)
        pen.line([(cx - f * sw, sh_y + h * 0.05), (cx - f * sw * 1.4, gy)], col=RIM, w=4)   # staff
    elif kind == 'woman':
        pen.circ(hx - f * r * 0.9, hy - r * 0.1, r * 0.55)
        pen.circ(hx + f * r * 0.2, hy - r * 0.2, r * 0.12, fill=SAF, rim=None, w=0)
    elif kind == 'child':
        pen.circ(hx - f * r * 0.2, hy - r * 1.05, r * 0.32)
    elif kind == 'warrior':
        pen.poly([(hx - r, hy - r * 0.4), (hx, hy - r * 1.6), (hx + r, hy - r * 0.4)], fill=SIL, rim=RIM, w=2)
    elif kind == 'vanar':
        pen.ell(hx + f * r * 0.55, hy + r * 0.35, r * 0.6, r * 0.45, fill=CREAM, rim=RIM, w=1.5)
    pen.circ(hx + f * r * 0.45, hy - r * 0.1, r * 0.11, fill=CREAM, rim=None, w=0)   # eye


def seated(pen, cx, gy, h, kind, t, f):
    """Cross-legged meditation with a soft pulse of light."""
    glow = 0.5 + 0.5 * math.sin(t * 1.6)
    r = h * 0.075; base = gy - 6
    pen.circ(cx, base - h * 0.52, h * (0.42 + 0.02 * glow), fill=None, rim=SAF, w=2)
    pen.ell(cx, base - h * 0.05, h * 0.26, h * 0.08)
    pen.poly([(cx - h * 0.15, base - h * 0.10), (cx + h * 0.15, base - h * 0.10), (cx + h * 0.10, base - h * 0.48), (cx - h * 0.10, base - h * 0.48)])
    for s in (-1, 1):
        pen.limb((cx + s * h * 0.11, base - h * 0.44), (cx + s * h * 0.20, base - h * 0.17), h * 0.045)
    hy = base - h * 0.48 - r * 1.2
    pen.circ(cx, hy, r)
    if kind == 'sage' or kind == 'man':
        pen.circ(cx, hy - r * 1.15, r * 0.55)
    if kind == 'child':
        pen.circ(cx, hy - r * 1.0, r * 0.3)
    if kind in ('king', 'devta'):
        pen.poly([(cx - r, hy - r * 0.6), (cx - r * 0.5, hy - r * 1.8), (cx, hy - r * 1.2), (cx + r * 0.5, hy - r * 1.8), (cx + r, hy - r * 0.6)], fill=SAF, w=2)


# ======================= animals =======================
def elephant(pen, cx, gy, s, t, f=1, distress=False):
    b = s; bob = math.sin(t * 1.8) * 3
    for i, dx in enumerate((-0.55, -0.25, 0.22, 0.5)):
        lift = (math.sin(t * 6 + i) * 6 if distress else 0)
        pen.poly([(cx + f * dx * b - 0.09 * b, gy - 0.5 * b), (cx + f * dx * b + 0.09 * b, gy - 0.5 * b), (cx + f * dx * b + 0.08 * b, gy - 4 - lift), (cx + f * dx * b - 0.08 * b, gy - 4 - lift)])
    pen.ell(cx, gy - 0.62 * b + bob, 0.78 * b, 0.36 * b)
    hx = cx + f * 0.72 * b; hy = gy - 0.78 * b + bob
    sw = math.sin(t * (4 if distress else 1.6)) * 0.35
    tr = [(hx + f * 0.12 * b, hy + 0.05 * b), (hx + f * (0.30 + 0.1 * sw) * b, hy + 0.30 * b), (hx + f * (0.26 + 0.25 * sw) * b, hy + 0.55 * b),
          (hx + f * (0.36 + 0.30 * sw) * b, hy + (0.60 - (0.5 if distress else 0)) * b)]
    pen.line(tr, col=RIM, w=0.13 * b + 5); pen.line(tr, col=SIL, w=0.13 * b)
    pen.circ(hx, hy, 0.27 * b)
    pen.ell(hx - f * 0.12 * b, hy + 0.05 * b, 0.20 * b, 0.27 * b)                  # ear
    pen.line([(hx + f * 0.10 * b, hy + 0.15 * b), (hx + f * 0.30 * b, hy + 0.22 * b)], col=CREAM, w=6)   # tusk
    pen.circ(hx + f * 0.10 * b, hy - 0.06 * b, 4, fill=CREAM, rim=None, w=0)
    pen.line([(cx - f * 0.76 * b, gy - 0.66 * b), (cx - f * 0.86 * b, gy - 0.40 * b + math.sin(t * 3) * 6)], col=RIM, w=4)


def crocodile(pen, cx, gy, s, t, f=1):
    jaw = 0.10 + 0.08 * (0.5 + 0.5 * math.sin(t * 3))
    body = [(cx - f * 0.9 * s, gy - 0.10 * s)]
    for i in range(9):
        x = cx - f * 0.9 * s + f * i * 0.2 * s; body.append((x, gy - (0.20 + 0.06 * (i % 2)) * s))
    body += [(cx + f * 0.9 * s, gy - 0.15 * s), (cx + f * 1.35 * s, gy - (0.12 + jaw) * s), (cx + f * 0.95 * s, gy - 0.10 * s),
             (cx + f * 1.35 * s, gy - 0.02 * s), (cx + f * 0.8 * s, gy), (cx - f * 0.9 * s, gy)]
    pen.poly(body)
    pen.circ(cx + f * 0.95 * s, gy - 0.25 * s, 0.05 * s, fill=SIL); pen.circ(cx + f * 0.96 * s, gy - 0.26 * s, 3, fill=SAF, rim=None, w=0)
    for i in range(4):
        x = cx + f * (1.0 + i * 0.08) * s; pen.line([(x, gy - 0.11 * s), (x + f * 4, gy - (0.11 + jaw * 0.5) * s)], col=CREAM, w=2)


def snake(pen, cx, gy, s, t, f=1, hoods=1):
    pts = []
    for i in range(40):
        u = i / 39; x = cx - f * 0.8 * s + f * u * 0.9 * s; y = gy - 0.05 * s - math.sin(u * 3 * math.pi + t * 3) * 0.05 * s * (1 - u)
        pts.append((x, y))
    neck = [(cx + f * 0.10 * s, gy - 0.08 * s), (cx + f * 0.18 * s + math.sin(t * 2) * 6, gy - 0.40 * s), (cx + f * 0.12 * s + math.sin(t * 2) * 10, gy - 0.70 * s)]
    pen.line(pts + neck, col=RIM, w=0.10 * s + 5); pen.line(pts + neck, col=SIL, w=0.10 * s)
    hx, hy = neck[-1]
    if hoods > 1:   # one wide hood with several heads, like Kaliya
        pen.poly([(hx + 0.38 * s * math.cos(a), hy + 0.05 * s - 0.34 * s * math.sin(a)) for a in np.linspace(0.1, math.pi - 0.1, 18)] + [(hx, hy + 0.18 * s)])
        for k in range(hoods):
            a = 0.35 + k * (math.pi - 0.7) / (hoods - 1); px, py = hx + 0.30 * s * math.cos(a), hy + 0.02 * s - 0.30 * s * math.sin(a)
            pen.ell(px, py, 0.07 * s, 0.06 * s); pen.circ(px + f * 0.02 * s, py - 0.01 * s, 3, fill=SAF, rim=None, w=0)
    else:
        pen.ell(hx, hy, 0.14 * s, 0.18 * s)
        pen.circ(hx + f * 0.03 * s, hy - 0.02 * s, 3, fill=SAF, rim=None, w=0)
    tongue = 0.5 + 0.5 * math.sin(t * 9)
    pen.line([(hx + f * 0.10 * s, hy + 0.08 * s), (hx + f * (0.16 + 0.06 * tongue) * s, hy + 0.10 * s)], col=SAF, w=2)


def quadruped(pen, cx, gy, s, t, f=1, kind='cow'):
    lw = 0.07 * s; walk = math.sin(t * 2) * 0.05 * s
    for i, dx in enumerate((-0.42, -0.30, 0.28, 0.40)):
        pen.limb((cx + f * dx * s, gy - 0.42 * s), (cx + f * dx * s + (walk if i % 2 else -walk), gy - 4), lw)
    pen.ell(cx, gy - 0.52 * s, 0.52 * s, 0.20 * s)
    hx = cx + f * 0.60 * s; hy = gy - (0.70 if kind != 'dog' else 0.66) * s
    pen.poly([(cx + f * 0.40 * s, gy - 0.62 * s), (hx, hy - 0.06 * s), (hx + f * 0.18 * s, hy + 0.10 * s), (cx + f * 0.42 * s, gy - 0.42 * s)])
    pen.circ(hx, hy, 0.11 * s)
    if kind == 'cow':
        pen.line([(hx - 0.06 * s, hy - 0.08 * s), (hx - f * 0.04 * s, hy - 0.22 * s)], col=CREAM, w=4)
        pen.line([(hx + 0.06 * s, hy - 0.08 * s), (hx + f * 0.12 * s, hy - 0.20 * s)], col=CREAM, w=4)
        pen.circ(cx + f * 0.10 * s, gy - 0.30 * s, 0.05 * s, fill=SAF, rim=None, w=0)
    else:
        pen.poly([(hx - f * 0.02 * s, hy - 0.08 * s), (hx - f * 0.10 * s, hy - 0.22 * s), (hx + f * 0.05 * s, hy - 0.10 * s)])
    pen.line([(cx - f * 0.50 * s, gy - 0.58 * s), (cx - f * 0.62 * s, gy - 0.36 * s + math.sin(t * 3) * 0.05 * s)], col=RIM, w=4)


def bird(pen, cx, cy, s, t, f=1, big=False):
    flap = math.sin(t * (5 if not big else 3))
    pen.ell(cx, cy, 0.30 * s, 0.11 * s)
    pen.circ(cx + f * 0.30 * s, cy - 0.06 * s, 0.09 * s)
    pen.poly([(cx + f * 0.38 * s, cy - 0.08 * s), (cx + f * 0.52 * s, cy - 0.03 * s), (cx + f * 0.38 * s, cy - 0.01 * s)], fill=SAF, w=1.5)
    for side in (-1, 1):
        tip = (cx - f * 0.10 * s, cy - side * 0.0 - (0.55 * flap) * s * (1 if side > 0 else 0.6))
        pen.poly([(cx - f * 0.12 * s, cy - 0.02 * s), (cx + f * 0.12 * s, cy - 0.02 * s), (tip[0] - f * 0.30 * s, tip[1])])
    pen.poly([(cx - f * 0.28 * s, cy), (cx - f * 0.55 * s, cy - 0.10 * s), (cx - f * 0.55 * s, cy + 0.10 * s)])


# ======================= places & objects =======================
def mountain(pen, t, big=False):
    pen.poly([(-40, GY), (250, 200 if big else 260), (420, 430), (560, 140 if big else 180), (800, 420), (930, 300), (1120, GY)], fill=SIL, rim=RIM, w=3)
    for px, py in ((250, 200 if big else 260), (560, 140 if big else 180)):
        pen.poly([(px, py), (px - 46, py + 70), (px - 10, py + 52), (px + 20, py + 74), (px + 46, py + 66)], fill=CREAM, rim=None, w=0)


def palace(pen, t):
    base = SIL
    pen.poly([(150, GY), (150, 330), (930, 330), (930, GY)], fill=base, rim=RIM, w=3)
    for x in (200, 360, 540, 720, 880):
        pen.poly([(x - 34, GY), (x - 34, 410), (x, 370), (x + 34, 410), (x + 34, GY)], fill=SIL, rim=SAF, w=2)
    for x, w_, top in ((540, 170, 130), (260, 90, 230), (820, 90, 230)):
        pen.ell(x, 330, w_, w_ * 0.95, fill=base, rim=RIM, w=3)
        pen.poly([(x - 8, 330 - w_ * 0.9), (x, top - 30), (x + 8, 330 - w_ * 0.9)], fill=RIM, rim=None, w=0)
        fl = math.sin(t * 4 + x) * 8
        pen.poly([(x, top - 30), (x + 44, top - 20 + fl), (x, top - 6)], fill=SAF, rim=None, w=0)
    pen.poly([(130, 330), (950, 330), (950, 345), (130, 345)], fill=RIM, rim=None, w=0)


def tree(pen, x, h, t):
    pen.poly([(x - 14, GY), (x - 9, GY - h * 0.55), (x + 9, GY - h * 0.55), (x + 14, GY)], fill=SIL, rim=RIM, w=2)
    sway = math.sin(t * 1.2 + x) * 6
    for dx, dy, r in ((0, -0.78, 0.30), (-0.22, -0.62, 0.22), (0.22, -0.62, 0.22), (-0.10, -0.95, 0.20), (0.14, -0.92, 0.18)):
        pen.circ(x + dx * h + sway, GY + dy * h, r * h, fill=SIL, rim=RIM, w=2)


def forest(pen, t):
    for x, h in ((70, 430), (200, 320), (890, 360), (1020, 450)):
        tree(pen, x, h, t)


def water(pen, t, top=GY - 70):
    pen.poly([(-20, top), (1100, top), (1100, SH), (-20, SH)], fill=(30, 26, 70), rim=None, w=0)
    for j in range(5):
        y = top + 10 + j * 24; pts = [(x, y + math.sin(x / 70 + t * 2 + j) * 6) for x in range(-20, 1110, 30)]
        pen.line(pts, col=WATER if j % 2 else RIM, w=2.5 if j % 2 else 2)


def yagya(pen, cx, t):
    pen.poly([(cx - 110, GY), (cx - 90, GY - 60), (cx + 90, GY - 60), (cx + 110, GY)], fill=SIL, rim=RIM, w=3)
    for i in range(5):
        fx = cx - 60 + i * 30; fh = 90 + 40 * math.sin(t * 7 + i * 1.7) + (40 if i == 2 else 0)
        pen.poly([(fx - 22, GY - 60), (fx + math.sin(t * 5 + i) * 8, GY - 60 - fh), (fx + 22, GY - 60)], fill=SAF, rim=RIM, w=1.5)
        pen.poly([(fx - 9, GY - 60), (fx + math.sin(t * 5 + i) * 5, GY - 60 - fh * 0.5), (fx + 9, GY - 60)], fill=CREAM, rim=None, w=0)


def night(pen, t, moon=True):
    rng = np.random.default_rng(5)
    for i in range(34):
        x, y = rng.uniform(20, SW - 20), rng.uniform(20, GY - 220); tw = 0.5 + 0.5 * math.sin(t * 2 + i)
        pen.circ(x, y, 2 + 2 * tw, fill=CREAM, rim=None, w=0)
    if moon:
        pen.circ(860, 120, 56, fill=CREAM, rim=RIM, w=2); pen.circ(884, 104, 50, fill=(30, 16, 44), rim=None, w=0)


def bright_star(pen, t):
    r = 30 + 6 * math.sin(t * 2.5)
    pts = [(540 + (r if i % 2 == 0 else r * 0.4) * math.cos(-math.pi / 2 + i * math.pi / 4), 120 + (r if i % 2 == 0 else r * 0.4) * math.sin(-math.pi / 2 + i * math.pi / 4)) for i in range(8)]
    pen.poly(pts, fill=CREAM, rim=SAF, w=2)


def boat(pen, cx, t):
    y = GY - 40 + math.sin(t * 2) * 6
    pen.poly([(cx - 170, y - 20), (cx + 170, y - 20), (cx + 120, y + 30), (cx - 120, y + 30)], fill=SIL, rim=RIM, w=3)
    pen.line([(cx + 60, y - 20), (cx + 120, y - 160)], col=RIM, w=4)


def chariot(pen, cx, t):
    pen.poly([(cx - 140, GY - 80), (cx + 120, GY - 80), (cx + 140, GY - 190), (cx - 120, GY - 190)], fill=SIL, rim=RIM, w=3)
    pen.poly([(cx - 60, GY - 190), (cx, GY - 300), (cx + 60, GY - 190)], fill=SAF, rim=RIM, w=2)
    wc = (cx - 40, GY - 70); pen.circ(*wc, 70, fill=SIL, rim=RIM, w=4)
    for i in range(8):
        a = t * 3 + i * math.pi / 4; pen.line([wc, (wc[0] + 66 * math.cos(a), wc[1] + 66 * math.sin(a))], col=RIM, w=3)


def kalash(pen, cx, t):
    pen.ell(cx, GY - 60, 60, 56, fill=SAF, rim=RIM, w=3)
    pen.poly([(cx - 26, GY - 112), (cx + 26, GY - 112), (cx + 34, GY - 128), (cx - 34, GY - 128)], fill=SAF, rim=RIM, w=2)
    for i in range(5):
        a = math.pi + i * math.pi / 4; pen.ell(cx + 46 * math.cos(a), GY - 140 + 22 * math.sin(a), 22, 8, fill=(80, 140, 70), rim=RIM, w=1.5)
    pen.circ(cx, GY - 160, 22, fill=(150, 110, 60), rim=RIM, w=2)


def arrow_fly(pen, t, y=300):
    x = (t * 700) % (SW + 400) - 200
    pen.line([(x - 160, y), (x, y)], col=RIM, w=4)
    pen.poly([(x + 26, y), (x, y - 12), (x, y + 12)], fill=SAF, rim=None, w=0)
    pen.poly([(x - 160, y), (x - 180, y - 14), (x - 150, y)], fill=SAF, rim=None, w=0)


def light_rays(pen, t):
    for i in range(10):
        a = -math.pi / 2 + (i - 4.5) * 0.18 + math.sin(t * 0.6) * 0.04
        pen.line([(540, 40), (540 + 1200 * math.cos(a), 40 + 1200 * math.sin(a))], col=(255, 210, 120), w=10)


# ======================= words -> scene =======================
ACTORS = [   # (regex on the lowercased line, actor kind)  first match wins per actor slot, in order of appearance
    (r'\b(gajendra|haath(i|iyon)|airavat)\b', 'elephant'), (r'\bmagarmachh\b', 'croc'),
    (r'\b(kaliya|sheshnaag)\b', 'snake5'), (r'\b(naag|saanp|vasuki|surasa)\b', 'snake'),
    (r'\b(gaay|gaayein|gaayon|kamdhenu)\b', 'cow'), (r'\b(kutta|kutte)\b', 'dog'),
    (r'\b(jatayu|garud|giddh)\b', 'bigbird'), (r'\b(chidiya|pankh|pakshi)\b', 'bird'),
    (r'\b(hanuman|vaanar|sugriv|vali|angad|jambavan)\b', 'vanar'),
    (r'\b(vishnu|narayan|krishna|ram|shri ram|shiv|bhagwan|narasimha|vaman|brahma|indra|yamraj|yama|dharmaraj|devta|surya|lakshmi|dhanvantari|mohini|kartikeya|ganesh)\b', 'devta'),
    (r'\b(raja|maharaj|ravan|hiranyakashipu|bali|uttanapada|dushyant|janak|dashrath|duryodhan|dhritarashtra|vibhishan|bharat|harishchandra|shantanu|asur|vritrasur)\b', 'king'),
    (r'\b(rishi|muni|guru|narad|drona|dronacharya|vyas|vidur|dadhichi|vishvamitra|uddalak|gautam|ashtavakra|valmiki|sushen|shukracharya|vajashravas|kevat|brahman|yaksha)\b', 'sage'),
    (r'\b(arjun|karna|ekalavya|abhimanyu|bheem|yoddha|lakshman|jayadrath|bhishma|devavrat|yudhishthir|nakul|sahdev|pandav)\b', 'warrior'),
    (r'\b(rani|maa|mata|suniti|suruchi|sita|savitri|shabari|draupadi|kunti|parvati|yashoda|patni|stree|ganga ji)\b', 'woman'),
    (r'\b(bachcha|bachche|beta|baalak|dhruv|prahlad|nachiketa|satyakam|shvetaketu|rohitashva|sudama|nanhe|shishya|putra)\b', 'child'),
]
PLACES = [
    (r'\b(parvat|pahad|himalaya|govardhan|mandar|trikut|kailash|chitrakoot)\b', 'mountain'),
    (r'\b(mahal|singhasan|sabha|ayodhya|lanka|dwarka|raajya|darbar|kishkindha|mithila)\b', 'palace'),
    (r'\b(sarovar|samudra|sagar|nadi|ganga|yamuna|kund|paani|pralay)\b', 'water'),
    (r'\b(van|vanvaas|jungle|ped|madhuvan|ashram|kadamb)\b', 'forest'),
    (r'\b(yagya|agni|aag|havan)\b', 'yagya'),
    (r'\b(raat|tara|taare|aakash|swarg|lok|chand)\b', 'night'),
    (r'\b(yuddh|kurukshetra|sena|chakravyuh|rath)\b', 'battle'),
]
POSES = [(r'\b(tapasya|dhyan|samadhi)\w*', 'sit'), (r'\b(pranam\w*|prarthana|pukar\w*|pukaar\w*|sharan|kshama|haath jod\w*)\b', 'pray'),
         (r'\b(aashirvaad\w*|var|vardaan|tathastu|prasann\w*|prakat\w*)\b', 'bless'), (r'\b(chal\w*|daud\w*|nikal\w*|yatra|pahunch\w*|laut\w*|ude)\b', 'walk'),
         (r'\b(baan|nishana|dhanush|chalao)\w*', 'bow'), (r'\b(utha|uthaye|uthaya)\w*', 'raise')]
PROPS = [(r'\b(naav|kevat)\b', 'boat'), (r'\b(rath|pahiya)\b', 'chariot'), (r'\b(kalash|amrit)\b', 'kalash'), (r'\b(baan|teer)\b', 'arrow'),
         (r'\b(dhruv tara|tara)\b', 'star'), (r'\b(prakat|divya|tej|roshni)\w*', 'rays')]


def parse(line):
    s = re.sub(r'[{}]', '', line).lower()
    acts = []
    for rx, kind in ACTORS:
        m = re.search(rx, s)
        if m and kind not in [k for k, _ in acts]: acts.append((kind, m.start()))
    if re.search(r'(haathiyon|pakshiyon|naagon|vaanaron|asuron)\s+ka\s+raja', s): acts = [a for a in acts if a[0] != 'king']
    acts = [k for k, _ in sorted(acts, key=lambda x: x[1])][:2]
    place = next((p for rx, p in PLACES if re.search(rx, s)), None)
    pose = next((p for rx, p in POSES if re.search(rx, s)), None)
    props = [p for rx, p in PROPS if re.search(rx, s)]
    return dict(actors=acts, place=place, pose=pose, props=props, pron=bool(re.search(r'\b(uska|uske|unka|unke|use|unhe|usne|unhone|unki|uski)\b', s)))


def override(text):
    """'forest | child:pray, devta:bless | kalash' -> scene dict."""
    parts = [p.strip() for p in text.split('|')]
    sc = dict(actors=[], place=None, pose=None, props=[], poses={})
    for p in parts:
        for tok in [x.strip().lower() for x in p.split(',') if x.strip()]:
            name, _, pose = tok.partition(':')
            if name in ('mountain', 'palace', 'water', 'forest', 'yagya', 'night', 'battle'): sc['place'] = name
            elif name in ('boat', 'chariot', 'kalash', 'arrow', 'star', 'rays'): sc['props'].append(name)
            else: sc['actors'].append(name); sc['poses'][name] = pose or None
    sc['actors'] = sc['actors'][:2]
    return sc


def plan(lines, overrides=None, default_place=None):
    """One scene per line. Missing parts carry over from the previous line so the story stays in one place."""
    out, prev = [], dict(actors=[], place=default_place or 'forest', pose=None, props=[])
    for i, l in enumerate(lines):
        ov = (overrides or [None] * len(lines))[i] if overrides and i < len(overrides) else None
        sc = override(ov) if ov and ov.strip() else parse(l)
        if not sc['place'] and (set(sc['actors']) & {'croc', 'snake5'} or 'boat' in sc['props']): sc['place'] = 'water'
        if not sc['actors']: sc['actors'] = prev['actors'] or ['sage']
        elif len(sc['actors']) == 1 and sc.get('pron') and prev['actors'] and prev['actors'][0] != sc['actors'][0]:
            sc['actors'] = [prev['actors'][0], sc['actors'][0]]          # 'uska', 'unhe': the hero stays on stage
        if not sc['place']: sc['place'] = prev['place']
        out.append(sc); prev = sc
    return out


# ======================= render one scene =======================
_STATIC = {}


def _backdrop():
    if 'bd' not in _STATIC:
        im = Image.new('RGBA', (SW * K, SH * K), (0, 0, 0, 0)); d = ImageDraw.Draw(im)
        d.ellipse((K * 190, K * 40, K * 890, K * 700), fill=(255, 150, 44, 34))
        d.ellipse((K * 300, K * 150, K * 780, K * 600), fill=(255, 190, 100, 30))
        im = im.filter(ImageFilter.GaussianBlur(40 * K))
        d = ImageDraw.Draw(im)
        d.rectangle((0, K * GY, SW * K, SH * K), fill=(26, 12, 32, 235))
        d.line((0, K * GY, SW * K, K * GY), fill=RIM + (200,), width=3 * K)
        _STATIC['bd'] = im
    return _STATIC['bd']


def draw_scene(sc, t, alpha=1.0, enter=1.0):
    """Returns an RGBA stage image (SW x SH). enter: 0..1 entrance progress for actors."""
    im = _backdrop().copy(); d = ImageDraw.Draw(im); fg = Pen(d, alpha); pen = Pen(d, alpha, bg=True)
    pl = sc['place']
    if pl == 'night': night(pen, t)
    if 'star' in sc['props']: bright_star(pen, t)
    if 'rays' in sc['props']:
        rp = Pen(d, alpha * 0.18); light_rays(rp, t)
    if pl == 'mountain': mountain(pen, t, big=True)
    elif pl == 'palace': palace(pen, t)
    elif pl == 'forest': forest(pen, t)
    elif pl == 'battle':
        for i, x in enumerate((90, 990)):
            pen.line([(x, GY), (x, GY - 330)], col=RIM, w=4)
            fl = math.sin(t * 4 + i) * 10; pen.poly([(x, GY - 330), (x + (60 if i == 0 else -60), GY - 310 + fl), (x, GY - 280)], fill=SAF, rim=None, w=0)
        arrow_fly(Pen(d, alpha * 0.8), t, 220); arrow_fly(Pen(d, alpha * 0.6), t + 0.7, 300)
    elif pl == 'night': pass
    if pl == 'yagya': yagya(pen, 540, t)
    if pl == 'water': water(pen, t)
    if 'chariot' in sc['props']: chariot(fg, 800, t)
    if 'boat' in sc['props']: boat(fg, 560, t)
    if 'arrow' in sc['props'] and pl != 'battle': arrow_fly(fg, t, 260)
    acts = sc['actors']; poses = sc.get('poses', {})
    n = len(acts); xs = [540] if n == 1 else [330, 760]
    gy = GY - (34 if pl == 'water' else 0)
    for i, kind in enumerate(acts):
        face = 1 if (n == 1 or i == 0) else -1
        e = enter; dx = (1 - e) * (-120 if face > 0 else 120); ap = Pen(d, alpha * e)
        x = xs[i] + dx; pose = poses.get(kind) or (sc['pose'] if i == 0 or sc['pose'] == 'pray' else None) or 'stand'
        tt = t + i * 0.9
        if kind == 'elephant': elephant(ap, x, gy, 230 if n == 1 else 180, tt, face, distress=any(a == 'croc' for a in acts))
        elif kind == 'croc': crocodile(ap, x, gy + 20, 300 if n == 1 else 220, tt, face)
        elif kind in ('snake', 'snake5'): snake(ap, x, gy, 300, tt, face, hoods=5 if kind == 'snake5' else 1)
        elif kind in ('cow', 'dog'): quadruped(ap, x, gy, 260 if kind == 'cow' else 200, tt, face, kind)
        elif kind in ('bird', 'bigbird'):
            by = 230 + math.sin(t * 1.5) * 30; bird(ap, x + math.sin(t * 0.7) * 80, by, 210 if kind == 'bigbird' else 130, tt, face, big=kind == 'bigbird')
        else:
            if pose == 'bow' and kind not in ('warrior',): pose = 'stand'
            person(ap, x, gy, 430 if n == 1 else 400, kind if kind != 'warrior' or pose == 'bow' else 'warrior', pose, tt, face)
    if 'kalash' in sc['props']: kalash(fg, 540 if n != 1 else 800, t)
    return im.resize((SW, SH), Image.BILINEAR)


if __name__ == '__main__':
    import sys
    tests = ['Raja Uttanapada ki do raniyan thin: {Suniti} aur {Suruchi}.', 'Madhuvan mein nanhe Dhruv ne kathor {tapasya} shuru ki.',
             'Tabhi ek {magarmachh} ne uska pair pakad liya.', 'Pukaar sunte hi {Garud} par savaar Bhagwan Vishnu aaye.',
             'Tab Krishna ne Govardhan parvat apni {chhoti ungli} par utha liya.', 'Kaliya ne unhe lapet liya.',
             'Ram ne Vibhishan ka swagat kiya.', 'Dronacharya ne ped par ek nakli {chidiya} rakhi.', 'Kevat ne naav laane se pehle ek shart rakhi.']
    pl = plan(tests)
    tiles = []
    for i, sc in enumerate(pl):
        print(tests[i][:50], sc)
        bg = Image.new('RGBA', (SW, SH), (28, 14, 40, 255)); bg.alpha_composite(draw_scene(sc, 1.3 + i)); tiles.append(bg.convert('RGB').resize((360, 253)))
    sheet = Image.new('RGB', (1080, 253 * 3))
    for i, tl in enumerate(tiles): sheet.paste(tl, ((i % 3) * 360, (i // 3) * 253))
    sheet.save(sys.argv[1] if len(sys.argv) > 1 else '/tmp/scenes.jpg')
