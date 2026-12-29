"""Sanatan channel renderer: Katha (morning), Jeevan ki Seekh (afternoon), Gyaan Quiz (evening).
Hinglish voice (Sarvam Bulbul) + Roman Hinglish subtitles, 1080x1920 @ 30 fps, 60-90 s.
Usage (local preview): python3 -m engine.sanatan --id SD-001"""
import os, sys, re, json, math, hashlib, argparse, subprocess, shutil, time, datetime as dt
import numpy as np
from PIL import Image, ImageDraw, ImageFont, ImageFilter

ROOT = os.path.abspath(os.path.join(os.path.dirname(__file__), '..')); sys.path.insert(0, ROOT)
from engine import audio, sarvam, scenes as SC, aiimg

W, H, FPS = 1080, 1920, 30
FD = os.path.join(ROOT, 'assets', 'fonts')
INK1, INK2 = (22, 12, 38), (62, 14, 30)                # indigo night -> maroon
SAF, GOLD, IV, MUTE, CARD = (255, 150, 44), (238, 192, 98), (252, 244, 228), (196, 172, 150), (44, 24, 52)
GREEN = (120, 214, 140)
CHANNEL = os.environ.get('SD_CHANNEL_NAME', 'Jay Shree Kathaa')
_FC = {}


def F(name, size):
    files = {'disp': 'RozhaOne-Regular.ttf', 'label': 'YatraOne-Regular.ttf', 'bold': 'Inter-Bold.otf',
             'semi': 'Inter-SemiBold.otf', 'med': 'Inter-Medium.otf', 'black': 'InterDisplay-Black.otf'}
    k = (name, size)
    if k not in _FC: _FC[k] = ImageFont.truetype(os.path.join(FD, files[name]), size)
    return _FC[k]


_M = ImageDraw.Draw(Image.new('RGB', (8, 8)))
tw = lambda s, f: _M.textlength(s, font=f)
ease = lambda x: 1 - (1 - max(0.0, min(1.0, x))) ** 3
seg = lambda t, a, b: max(0.0, min(1.0, (t - a) / max(1e-6, b - a)))
plain = lambda s: re.sub(r'[{}]', '', s)


def wrap(text, f, maxw):
    lines, cur = [], ''
    for w in text.split():
        if cur and tw(plain(cur + ' ' + w), f) > maxw: lines.append(cur); cur = w
        else: cur = (cur + ' ' + w).strip()
    if cur: lines.append(cur)
    out, open_ = [], False                       # keep {highlight} groups balanced per line
    for l in lines:
        l2 = ('{' if open_ else '') + l; open_ = l2.count('{') > l2.count('}')
        out.append(l2 + ('}' if open_ else ''))
    return out


def fit(text, name, maxw, maxh, smax, smin, lh=1.22):
    for s in range(smax, smin - 1, -2):
        f = F(name, s); ls = wrap(text, f, maxw)
        if len(ls) * s * lh <= maxh: return f, ls
    return F(name, smin), wrap(text, F(name, smin), maxw)


def rich(d, cx, y, s, f, base=IV, hi=GOLD, alpha=255, anchor='center'):
    parts = re.split(r'(\{[^}]*\})', s); x = cx - tw(plain(s), f) / 2 if anchor == 'center' else cx
    for p in parts:
        if not p: continue
        isH = p.startswith('{'); q = p.strip('{}'); col = hi if isH else base
        d.text((x, y), q, font=f, fill=col + (alpha,)); x += tw(q, f)


# ---------------- art (drawn once, cached) ----------------
_ART = {}


def background():
    if 'bg' not in _ART:
        y = np.linspace(0, 1, H)[:, None]; x = np.linspace(-1, 1, W)[None, :]
        k = y ** 1.15
        img = np.zeros((H, W, 3), np.float32)
        for c in range(3): img[..., c] = INK1[c] * (1 - k) + INK2[c] * k
        glow = np.exp(-((x * 0.9) ** 2 + ((y - 0.40) * 2.2) ** 2) * 2.2)[..., None]
        img = img + glow * np.array([70, 34, 12], np.float32)
        vign = 1 - 0.35 * (x ** 2) * np.ones_like(y)
        img = img * vign[..., None]
        rng = np.random.default_rng(7); img += rng.normal(0, 2.2, img.shape)      # fine grain, avoids banding
        _ART['bg'] = Image.fromarray(np.clip(img, 0, 255).astype(np.uint8))
    return _ART['bg']


def mandala(size=1000):
    k = ('mandala', size)
    if k not in _ART:
        S = size * 2; im = Image.new('RGBA', (S, S), (0, 0, 0, 0)); d = ImageDraw.Draw(im); c = S / 2
        col = GOLD + (70,); col2 = SAF + (46,)
        for r, w in ((0.98, 6), (0.86, 3), (0.62, 4), (0.40, 3), (0.22, 3)):
            R = r * c; d.ellipse((c - R, c - R, c + R, c + R), outline=col, width=w)
        for i in range(24):                       # outer petals
            a = i * math.pi / 12
            pts = []
            for u in np.linspace(0, 1, 24):
                rr = c * (0.62 + 0.24 * math.sin(math.pi * u)); aa = a + (u - 0.5) * math.pi / 12 * 1.6
                pts.append((c + rr * math.cos(aa), c + rr * math.sin(aa)))
            d.line(pts, fill=col, width=4)
        for i in range(16):                       # inner lotus petals
            a = i * math.pi / 8; pts = []
            for u in np.linspace(0, 1, 20):
                rr = c * (0.22 + 0.18 * math.sin(math.pi * u)); aa = a + (u - 0.5) * math.pi / 8 * 1.5
                pts.append((c + rr * math.cos(aa), c + rr * math.sin(aa)))
            d.line(pts, fill=col2, width=5)
        for i in range(48):                       # dots ring
            a = i * math.pi / 24; R = c * 0.92; r = 7
            d.ellipse((c + R * math.cos(a) - r, c + R * math.sin(a) - r, c + R * math.cos(a) + r, c + R * math.sin(a) + r), fill=col)
        _ART[k] = im.resize((size, size), Image.LANCZOS)
    return _ART[k]


def _glow(im, radius=18, strength=1.6):
    a = im.split()[-1].filter(ImageFilter.GaussianBlur(radius)).point(lambda v: min(255, int(v * strength)))
    g = Image.new('RGBA', im.size, SAF + (0,)); g.putalpha(a)
    out = Image.new('RGBA', im.size, (0, 0, 0, 0)); out.alpha_composite(g); out.alpha_composite(im)
    return out


def emblem(kind, size=420):
    """Line-art icons in gold, with a soft saffron glow. kind: diya, lotus, sun, star, wave, mountain, arrow, flame, mandala."""
    k = ('em', kind, size)
    if k in _ART: return _ART[k]
    S = 1000; im = Image.new('RGBA', (S, S), (0, 0, 0, 0)); d = ImageDraw.Draw(im); c = S / 2; G = GOLD + (255,); w = 14
    if kind in ('diya', 'flame'):
        big = kind == 'flame'
        d.chord((c - 300, c - 40, c + 300, c + 300), 0, 180, outline=G, width=w)
        d.line((c - 300, c + 130, c + 300, c + 130), fill=G, width=w)
        d.ellipse((c - 40, c + 300, c + 40, c + 330), fill=G)
        fh = 330 if big else 250
        pts = [(c + 70 * math.sin(math.pi * u) * (1 - u) ** 0.3 * (1 if s > 0 else -1), c + 120 - fh * u) for s in (1, -1) for u in (np.linspace(0, 1, 30) if s > 0 else np.linspace(1, 0, 30))]
        d.polygon(pts, fill=SAF + (255,))
        inner = [(x * 0.5 + c * 0.5, y * 0.55 + (c + 120) * 0.45) for x, y in pts]
        d.polygon(inner, fill=(255, 226, 150, 255))
    elif kind == 'lotus':
        for i, (ang, sc) in enumerate(((0, 1.0), (-28, 0.86), (28, 0.86), (-56, 0.72), (56, 0.72))):
            pet = Image.new('RGBA', (S, S), (0, 0, 0, 0)); pd = ImageDraw.Draw(pet)
            hh = 520 * sc; ww = 170 * sc
            pts = [(c + ww * math.sin(math.pi * u) * (1 if s else -1), c + 230 - hh * u) for s in (1, 0) for u in (np.linspace(0, 1, 30) if s else np.linspace(1, 0, 30))]
            pd.polygon(pts, outline=G, width=w); pet = pet.rotate(ang, center=(c, c + 230), resample=Image.BICUBIC)
            im.alpha_composite(pet)
        d.arc((c - 330, c + 150, c + 330, c + 330), 10, 170, fill=G, width=w)
    elif kind == 'sun':
        d.ellipse((c - 170, c - 170, c + 170, c + 170), outline=G, width=w)
        d.ellipse((c - 90, c - 90, c + 90, c + 90), fill=SAF + (255,))
        for i in range(16):
            a = i * math.pi / 8; r0, r1 = 230, 330 if i % 2 == 0 else 290
            d.line((c + r0 * math.cos(a), c + r0 * math.sin(a), c + r1 * math.cos(a), c + r1 * math.sin(a)), fill=G, width=w)
    elif kind == 'star':
        pts = [(c + (330 if i % 2 == 0 else 130) * math.cos(-math.pi / 2 + i * math.pi / 5), c + (330 if i % 2 == 0 else 130) * math.sin(-math.pi / 2 + i * math.pi / 5)) for i in range(10)]
        d.polygon(pts, outline=G, width=w); d.ellipse((c - 40, c - 40, c + 40, c + 40), fill=SAF + (255,))
    elif kind == 'wave':
        for j, yy in enumerate((-120, 20, 160)):
            pts = [(c - 340 + 680 * u, c + yy + 60 * math.sin(u * 4 * math.pi + j)) for u in np.linspace(0, 1, 80)]
            d.line(pts, fill=G if j != 1 else SAF + (255,), width=w)
    elif kind == 'mountain':
        d.polygon([(c - 360, c + 240), (c - 90, c - 250), (c + 60, c + 10), (c + 160, c - 120), (c + 360, c + 240)], outline=G, width=w)
        d.polygon([(c - 90, c - 250), (c - 160, c - 120), (c - 20, c - 120)], fill=SAF + (255,))
    elif kind == 'arrow':
        d.arc((c - 300, c - 320, c + 100, c + 320), 270, 90, fill=G, width=w)
        d.line((c - 100, c - 320, c - 100, c + 320), fill=G, width=6)
        d.line((c - 260, c, c + 320, c), fill=G, width=w)
        d.polygon([(c + 340, c), (c + 260, c - 45), (c + 260, c + 45)], fill=SAF + (255,))
    else:   # mandala
        m = mandala(int(S * 0.8)).copy(); a = m.split()[-1].point(lambda v: min(255, v * 3)); m.putalpha(a)
        im.alpha_composite(m, (int(S * 0.1), int(S * 0.1)))
    im = _glow(im.resize((size, size), Image.LANCZOS), radius=max(6, size // 26))
    _ART[k] = im
    return im


class Embers:
    """Rising sparks (like diya embers): deterministic, cheap."""
    def __init__(self, n=34, seed=3):
        r = np.random.default_rng(seed)
        self.p = [(r.uniform(60, W - 60), r.uniform(0, H), r.uniform(22, 60), r.uniform(2, 5), r.uniform(0, 6.28)) for _ in range(n)]

    def draw(self, d, t):
        for x0, y0, v, s, ph in self.p:
            y = (y0 - v * t) % (H + 60) - 30; x = x0 + 14 * math.sin(t * 0.8 + ph)
            a = int(110 + 90 * math.sin(t * 2 + ph))
            d.ellipse((x - s, y - s, x + s, y + s), fill=SAF + (max(30, a),))


# ---------------- script -> timeline ----------------
TAG = {'KATHA': 'Aaj ki Katha', 'SEEKH': 'Jeevan ki Seekh', 'QUIZ': 'Gyaan Quiz'}
SEEKH_INTRO = {'KATHA': 'Is katha ki seekh:', 'SEEKH': 'Aaj ki seekh:'}
OUTRO = {'KATHA': 'Katha achhi lagi ho, to share karein, aur aisi kathaon ke liye follow karein.',
         'SEEKH': 'Yeh seekh kisi apne ke saath zaroor share karein.',
         'QUIZ': 'Aapke kitne jawab sahi hue? Comment mein zaroor batayein.'}


def chunk(sub, start, dur, maxw=6):
    words = sub.split(); ch, cur = [], []
    for w in words:
        cur.append(w)
        if len(cur) >= maxw or (w.endswith(('.', ',', '?', '!', ':')) and len(cur) >= 3): ch.append(' '.join(cur)); cur = []
    if cur:
        if ch and len(cur) <= 2: ch[-1] += ' ' + ' '.join(cur)
        else: ch.append(' '.join(cur))
    fixed, buf = [], ''
    for c in ch:
        buf = (buf + ' ' + c).strip()
        if buf.count('{') == buf.count('}'): fixed.append(buf); buf = ''
    if buf: fixed.append(buf)
    tot = sum(len(plain(c)) for c in fixed); t = start; out = []
    for c in fixed:
        d = dur * len(plain(c)) / tot; out.append((t, t + d, c)); t += d
    return out


def spoken_lines(item):
    """Every line the narrator says, in order, with its section. Subtitles show exactly these lines."""
    L = []
    if item['type'] == 'QUIZ':
        L.append(('hook', item['hook'] if item.get('hook') else f"{item['title']}! Teen sawal. Dekhte hain, aap kitne sahi kar paate hain."))
        for i, q in enumerate(item['quiz']):
            L.append((f'q{i}', f"Sawal {i + 1}. {q['q']}"))
            o = q['opts']; L.append((f'o{i}', f"{o[0]}, {o[1]}, {o[2]}, ya {o[3]}?"))
            L.append((f'r{i}', f"Sahi jawab: {{{o[q['ans']]}}}."))
            for e in q['expl']: L.append((f'e{i}', e))
        L.append(('outro', OUTRO['QUIZ']))
    else:
        L.append(('hook', item['hook']))
        for s in item['lines']: L.append(('story', s))
        L.append(('seekh', SEEKH_INTRO[item['type']] + ' ' + item['seekh']))
        L.append(('outro', OUTRO[item['type']]))
    return L


def script_hash(lines):
    return hashlib.sha1('\n'.join(plain(s) for _, s in lines).encode()).hexdigest()[:10]


def voice_text(item, lines, cache):
    """Devanagari text sent to TTS, one per spoken line. Uses the Sheet's 'Voice Text' if it matches the current script."""
    h = script_hash(lines); cell = (item.get('voice_text') or '').strip()
    if cell.startswith('#h:' + h):
        got = [x for x in cell.split('\n')[1:]]
        if len(got) == len(lines) and all(g.strip() for g in got): return got, None
    if not sarvam.enabled(): return [plain(s) for _, s in lines], None
    dev = [sarvam.to_devanagari(plain(s), cache) for _, s in lines]
    return dev, '#h:' + h + ' (auto; you may correct pronunciation, keep one line per sentence)\n' + '\n'.join(dev)


def speak(text, cache):
    if sarvam.enabled(): return sarvam.tts(text, cache)
    return audio.speak(text, cache, voice=os.environ.get('SD_PREVIEW_VOICE', 'hm_omega'), lang='en-us', speed=1.0)   # local preview only


def build_timeline(item, cache):
    lines = spoken_lines(item); dev, new_cell = voice_text(item, lines, cache)
    T = {'lines': []}; voice, cues, sfx = [], [], []
    t = 0.6; prev = None
    sfx.append((0.0, audio.sfx_bell(), 0.55))
    for (sec, sub), say in zip(lines, dev):
        if sec != prev:                                   # pauses between sections
            if prev == 'hook': t += 0.5
            if sec == 'seekh': t += 0.7; sfx.append((t - 0.4, audio.sfx_bell(), 0.45))
            if sec == 'outro': t += 0.6
            if sec.startswith('q') and prev != 'hook': t += 0.6; sfx.append((t - 0.3, audio.sfx_whoosh(0.4), 0.5))
            if sec.startswith('r'):                       # silent countdown before every reveal
                T.setdefault('cd', []).append((t + 0.2, t + 4.2))
                for k in range(4): sfx.append((t + 0.2 + k, audio.sfx_tick(), 0.8))
                t += 4.6; sfx.append((t - 0.05, audio.sfx_chime(), 0.6))
        a = speak(say, cache); d = len(a) / audio.SR
        voice.append((t, a)); cues.extend(chunk(sub, t, d)); T['lines'].append((sec, t, t + d, sub))
        if sec == 'story': sfx.append((t, audio.sfx_pop(), 0.25))
        t += d + (0.22 if sec in ('story', 'hook') else 0.32); prev = sec
    T['dur'] = t + 1.9
    for sec in {s for s, *_ in T['lines']}:
        xs = [(a, b) for s, a, b, _ in T['lines'] if s == sec]; T[sec] = (xs[0][0], xs[-1][1])
    return T, voice, cues, sfx, new_cell, lines


# ---------------- frames ----------------
def subs(d, t, cues, y0=1490):
    for a, b, c in cues:
        if a <= t < b:
            f = F('bold', 56); ls = wrap(c, f, 900); k = ease((t - a) / 0.12)
            for i, l in enumerate(ls):
                yy = y0 + i * 72 + (1 - k) * 10
                w = tw(plain(l), f)
                d.rounded_rectangle((W / 2 - w / 2 - 22, yy - 8, W / 2 + w / 2 + 22, yy + 66), 18, fill=(12, 6, 20, 150))
                rich(d, W / 2, yy, l, f, IV, GOLD)
            return


def header(d, t, item, alpha=255):
    f = F('disp', 42); tag = TAG[item['type']]; w = tw(tag, f)
    d.rounded_rectangle((W / 2 - w / 2 - 34, 128, W / 2 + w / 2 + 34, 204), 38, outline=SAF + (alpha,), width=3)
    d.text((W / 2 - w / 2, 138), tag, font=f, fill=SAF + (alpha,))
    fm = F('semi', 30); d.text((W / 2 - tw(CHANNEL, fm) / 2, 76), CHANNEL, font=fm, fill=MUTE + (int(alpha * 0.8),))


STAGE_Y = 460
PLACE_OF = {'mountain': 'mountain', 'wave': 'water', 'star': 'night', 'flame': 'palace', 'sun': 'palace', 'arrow': 'forest'}


def keyword(sub):
    m = re.findall(r'\{([^}]*)\}', sub)
    return m[-1] if m else None


# ---------------- OpenAI pictures (Katha / Seekh) ----------------
_SCRIM = {}


def scrims():
    if not _SCRIM:
        y = np.linspace(0, 1, H)[:, None] * np.ones((1, W))
        top = np.clip(1 - y / 0.33, 0, 1) ** 1.6 * 235                 # header + title area
        bot = np.clip((y - 0.56) / 0.30, 0, 1) ** 1.3 * 240            # keyword + subtitles area
        a = np.maximum(top, bot).astype(np.uint8)
        ov = Image.new('RGBA', (W, H), INK1 + (0,)); ov.putalpha(Image.fromarray(a)); _SCRIM['s'] = ov
        _SCRIM['dark'] = Image.new('RGBA', (W, H), INK1 + (165,))
    return _SCRIM


def prep_pictures(item):
    """Cover-fit each OpenAI picture once, a bit larger than the frame, for slow camera moves."""
    out = []
    for a, b, im in item.get('_pics', []):
        if im is None: out.append((a, b, None)); continue
        z = 1.16; tw_, th = int(W * z), int(H * z)
        if im.width / im.height > 0.72:
            # square picture (free Flux): blurred, darkened copy fills the frame, the sharp picture sits in the middle
            r = th / im.height; bg = im.resize((int(im.width * r + 1), th), Image.BILINEAR)
            L = (bg.width - tw_) // 2; bg = bg.crop((L, 0, L + tw_, th)).filter(ImageFilter.GaussianBlur(28))
            bg = Image.blend(bg, Image.new('RGB', bg.size, INK1), 0.45)
            fw = int(tw_ * 0.98); fh = int(im.height * fw / im.width); sharp = im.resize((fw, fh), Image.LANCZOS)
            mask = Image.new('L', (fw, fh), 255); md = ImageDraw.Draw(mask)
            for i in range(60):                                                 # soft top/bottom edges
                v = int(255 * i / 60); md.line((0, i, fw, i), fill=v); md.line((0, fh - 1 - i, fw, fh - 1 - i), fill=v)
            bg.paste(sharp, ((tw_ - fw) // 2, int(th * 0.45 - fh / 2)), mask)
            out.append((a, b, bg)); continue
        r = max(tw_ / im.width, th / im.height)
        big = im.resize((int(im.width * r + 1), int(im.height * r + 1)), Image.LANCZOS)
        L = (big.width - tw_) // 2; T_ = (big.height - th) // 2
        out.append((a, b, big.crop((L, T_, L + tw_, T_ + th))))
    item['_pics'] = out


def pic_at(item, T, t):
    """(picture frame RGBA or None, group index) for time t, with slow zoom/pan and a crossfade between pictures."""
    pics = item.get('_pics') or []
    if not pics: return None, -1
    story = [x for x in T['lines'] if x[0] == 'story']
    starts = [0.0 if g == 0 else story[a][1] - 0.35 for g, (a, b, _) in enumerate(pics)]
    g = max(i for i, s0 in enumerate(starts) if t >= s0 or i == 0)
    def cam(gi):
        big = pics[gi][2]
        if big is None: return None
        s0 = starts[gi]; s1 = starts[gi + 1] if gi + 1 < len(starts) else T['dur']
        u = seg(t, s0, s1 + 0.6); z = 1.0 + 0.10 * ease(u) if gi % 2 == 0 else 1.10 - 0.08 * ease(u)
        cw, ch = W / z, H / z                                   # picture is 1.16x the frame, so there is room to move
        dx = (big.width - cw) * (0.5 + 0.35 * math.sin(gi * 1.7) * (u - 0.5)); dy = (big.height - ch) * (0.45 + 0.1 * (u - 0.5))
        return big.crop((int(dx), int(dy), int(dx + cw), int(dy + ch))).resize((W, H), Image.BILINEAR).convert('RGBA')
    cur = cam(g)
    if cur is None: return None, g
    k = seg(t, starts[g], starts[g] + 0.6)
    if g > 0 and k < 1:
        prev = cam(g - 1)
        if prev is not None: prev.alpha_composite(Image.blend(prev, cur, ease(k))); return prev, g
    return cur, g


def frame_story(item, T, cues, t, em, emb):
    hs, he = T['hook']; ss, se = T.get('seekh', (1e9, 1e9)); os_, oe = T['outro']
    in_seekh = t >= ss - 0.7 and t < os_ - 0.3; in_outro = t >= os_ - 0.3
    pic, gi = pic_at(item, T, t) if item['type'] != 'QUIZ' else (None, -1)
    if pic is not None:
        im = pic; sc = scrims(); im.alpha_composite(sc['s'])
        if t < he + 0.4 or in_seekh or in_outro:                          # text-heavy parts: darker picture
            kd = 1.0 if (in_seekh or in_outro) else 1 - ease(seg(t, he, he + 0.4))
            dk = sc['dark'].copy(); dk.putalpha(int(165 * kd)); im.alpha_composite(dk)
        d = ImageDraw.Draw(im, 'RGBA')
    else:
        im = background().copy().convert('RGBA'); d = ImageDraw.Draw(im, 'RGBA')
        rot = t * 4.0; m = mandala(1000).rotate(rot, resample=Image.BILINEAR)
        pulse = 1 + 0.02 * math.sin(t * 1.6)
        mk = 1.0 + 0.12 * (1 - ease(seg(t, he, he + 1.2)))
        ms = int(1000 * mk * pulse); mm = m.resize((ms, ms), Image.BILINEAR)
        im.alpha_composite(mm, (W // 2 - ms // 2, 900 - ms // 2))
        emb.draw(d, t)
    header(d, t, item)
    # title
    ft, tl = fit(item['title'], 'disp', 900, 220, 92, 64, 1.12)
    for i, l in enumerate(tl):
        y = 236 + i * ft.size * 1.12
        rich(d, W / 2, y, l, ft, IV, GOLD)
    if t < he + 0.4 and not in_seekh:
        # hook: big words revealed in step with the voice
        k = ease(seg(t, 0.0, 0.8))
        f, ls = fit(item['hook'], 'disp', 900, 520, 96, 62, 1.18)
        words_total = sum(len(l.split()) for l in ls); shown = max(1, int(words_total * seg(t, hs, he) * 1.05) + 1)
        y = 640 - len(ls) * f.size * 1.18 / 2 + 220; n = 0
        for l in ls:
            ws = l.split(); vis = ' '.join(ws[:max(0, shown - n)]); n += len(ws)
            full_w = tw(plain(l), f); x = W / 2 - full_w / 2
            if vis: rich(d, x, y + (1 - k) * 30, vis, f, IV, GOLD, anchor='left')
            y += f.size * 1.18
        return im, d
    if not in_seekh and not in_outro:
        # acted scene for the current line + keyword + progress beads
        k = ease(seg(t, he, he + 0.8))
        story = [x for x in T['lines'] if x[0] == 'story']; cur = None; idx = 0
        for i, (_, a, b, sub) in enumerate(story):
            if a - 0.1 <= t: idx = i; kw = keyword(sub); cur = (kw, a) if kw else cur
        plan = item['_plan']; a0 = story[idx][1]
        if pic is None:                                                       # no OpenAI picture: drawn scene
            kin = ease(seg(t, a0 - 0.15, a0 + 0.45))
            if idx > 0 and kin < 1:
                im.alpha_composite(SC.draw_scene(plan[idx - 1], t, alpha=k), (0, STAGE_Y))
            same = idx > 0 and plan[idx]['actors'] == plan[idx - 1]['actors']
            im.alpha_composite(SC.draw_scene(plan[idx], t, alpha=k * (kin if idx > 0 else 1), enter=1.0 if same else ease(seg(t, a0 - 0.15, a0 + 0.7))), (0, STAGE_Y))
        if cur:
            kw, a = cur; pk = ease(seg(t, a, a + 0.35)); f = F('disp', 100)
            if tw(kw, f) > 940: f = F('disp', max(38, int(100 * 940 / tw(kw, f))))
            s = 0.85 + 0.15 * pk; ff = F('disp', max(40, int(f.size * s)))
            kx, ky = W / 2 - tw(kw, ff) / 2, 1250 + (1 - pk) * 30
            if pic is not None: d.text((kx + 3, ky + 4), kw, font=ff, fill=(0, 0, 0, int(170 * pk)))
            d.text((kx, ky), kw, font=ff, fill=GOLD + (int(255 * pk),))
        n = len(story); gap = min(46, 820 / max(1, n)); x0 = W / 2 - gap * (n - 1) / 2
        for i in range(n):
            r = 9 if i == idx else 6; col = SAF + (255,) if i <= idx else MUTE + (90,)
            d.ellipse((x0 + i * gap - r, 1410 - r, x0 + i * gap + r, 1410 + r), fill=col)
        subs(d, t, cues)
        return im, d
    if in_seekh:
        k = ease(seg(t, ss - 0.7, ss)); y0 = 520 + (1 - k) * 60
        d.rounded_rectangle((80, y0, W - 80, y0 + 820), 44, fill=CARD + (int(225 * k),), outline=GOLD + (int(255 * k),), width=4)
        lo = emblem('lotus', 180); lo2 = lo.copy(); lo2.putalpha(lo.split()[-1].point(lambda v: int(v * k)))
        im.alpha_composite(lo2, (W // 2 - 90, int(y0) - 90))
        f = F('label', 52); s = 'Seekh'; d.text((W / 2 - tw(s, f) / 2, y0 + 110), s, font=f, fill=SAF + (int(255 * k),))
        fb, ls = fit(item['seekh'], 'disp', 820, 560, 74, 50, 1.25)
        words_total = sum(len(l.split()) for l in ls)
        intro_w = len(SEEKH_INTRO[item['type']].split()); total_spoken = intro_w + words_total
        frac = seg(t, ss, se); shown = int(total_spoken * frac * 1.08) - intro_w + 1
        y = y0 + 210 + (560 - len(ls) * fb.size * 1.25) / 2; n = 0
        for l in ls:
            ws = l.split(); vis = ' '.join(ws[:max(0, shown - n)]); n += len(ws); full_w = tw(plain(l), fb)
            if vis: rich(d, W / 2 - full_w / 2, y, vis, fb, IV, GOLD, alpha=int(255 * k), anchor='left')
            y += fb.size * 1.25
        return im, d
    # outro
    k = ease(seg(t, os_ - 0.3, os_ + 0.5))
    e2 = emblem('diya', 300); im.alpha_composite(e2, (W // 2 - 150, 600))
    f = F('disp', 64); cta = 'Follow karein' if item['type'] != 'QUIZ' else 'Comment karein'
    d.rounded_rectangle((W / 2 - 300, 980, W / 2 + 300, 1090), 55, fill=SAF + (int(255 * k),))
    d.text((W / 2 - tw(cta, f) / 2, 990), cta, font=f, fill=(40, 16, 20, int(255 * k)))
    fs = F('med', 36); src = 'Sandarbh: ' + item['source']
    for i, l in enumerate(wrap(src, fs, 860)[:3]):
        d.text((W / 2 - tw(l, fs) / 2, 1150 + i * 48), l, font=fs, fill=MUTE + (int(230 * k),))
    subs(d, t, cues)
    return im, d


def option_cards(d, q, t, y0, t_in, state, k_state):
    f = F('semi', 50); fl = F('label', 46); h = 128; gap = 24
    for i, o in enumerate(q['opts']):
        k = ease(seg(t, t_in + i * 0.18, t_in + i * 0.18 + 0.4))
        if k <= 0: continue
        y = y0 + i * (h + gap) + (1 - k) * 40; ok = i == q['ans']
        fill, out, tc = CARD + (int(230 * k),), GOLD + (int(150 * k),), IV
        if state == 'reveal':
            if ok: fill = (int(44 + (190 - 44) * k_state), int(24 + (120 - 24) * k_state), int(52 - 40 * k_state), 240); out = GOLD + (255,)
            else: fill = CARD + (int(230 - 130 * k_state),); out = MUTE + (int(150 - 110 * k_state),); tc = tuple(int(c * (1 - 0.45 * k_state)) for c in IV)
        x0 = 100; x1 = W - 100
        if state == 'reveal' and ok: x0 -= 10 * k_state; x1 += 10 * k_state
        d.rounded_rectangle((x0, y, x1, y + h), 30, fill=fill, outline=out, width=4)
        L = 'ABCD'[i]; d.ellipse((x0 + 26, y + 24, x0 + 106, y + 104), outline=SAF + (int(255 * k),), width=4)
        d.text((x0 + 66 - tw(L, fl) / 2, y + 30), L, font=fl, fill=SAF + (int(255 * k),))
        ff = f if tw(o, f) < 700 else F('semi', 40)
        d.text((x0 + 140, y + h / 2 - ff.size * 0.62), o, font=ff, fill=tc + (int(255 * k),))
        if state == 'reveal' and ok and k_state > 0.5:
            cx, cy = x1 - 70, y + h / 2; d.ellipse((cx - 32, cy - 32, cx + 32, cy + 32), fill=GREEN + (255,))
            d.line((cx - 15, cy, cx - 4, cy + 12, cx + 17, cy - 12), fill=(20, 40, 20, 255), width=8)


def frame_quiz(item, T, cues, t, em, emb):
    im = background().copy().convert('RGBA'); d = ImageDraw.Draw(im, 'RGBA')
    m = mandala(1000).rotate(t * 4.0, resample=Image.BILINEAR); im.alpha_composite(m, (W // 2 - 500, 360))
    emb.draw(d, t); header(d, t, item)
    hs, he = T['hook']; os_, oe = T['outro']
    if t < T['q0'][0] - 0.3:
        k = ease(seg(t, 0, 0.8))
        if item.get('hook'):                          # the Sheet's Hook: a question, in step with the voice
            ft = F('label', 60); d.text((W / 2 - tw(item['title'], ft) / 2, 250), item['title'], font=ft, fill=GOLD + (int(255 * k),))
            e2 = emblem('mandala', 340); im.alpha_composite(e2, (W // 2 - 170, 400))
            f, ls = fit(item['hook'], 'disp', 900, 540, 100, 62, 1.18)
            shown = max(1, int(sum(len(l.split()) for l in ls) * seg(t, hs, he) * 1.05) + 1); y = 830; n = 0
            for l in ls:
                ws = l.split(); vis = ' '.join(ws[:max(0, shown - n)]); n += len(ws)
                if vis: rich(d, W / 2 - tw(plain(l), f) / 2, y + (1 - k) * 30, vis, f, IV, GOLD, anchor='left')
                y += f.size * 1.18
            fs = F('label', 60); s = '3 sawal. Kitne sahi?'
            d.text((W / 2 - tw(s, fs) / 2, 1450), s, font=fs, fill=SAF + (int(255 * seg(t, 0.6, 1.2)),))
            return im, d
        e2 = emblem('mandala', 420); im.alpha_composite(e2, (W // 2 - 210, 560))
        f, ls = fit(item['title'], 'disp', 900, 300, 120, 80, 1.1)
        for i, l in enumerate(ls): rich(d, W / 2, 1020 + i * f.size * 1.1 + (1 - k) * 40, l, f, IV, GOLD, alpha=int(255 * k))
        fs = F('label', 60); s = '3 sawal. Kitne sahi?'
        d.text((W / 2 - tw(s, fs) / 2, 1290), s, font=fs, fill=SAF + (int(255 * seg(t, 0.6, 1.2)),))
        subs(d, t, cues); return im, d
    if t >= os_ - 0.3:
        return frame_story(item, T, cues, t, em, emb)
    # which question?
    qi = max(i for i in range(len(item['quiz'])) if t >= T[f'q{i}'][0] - 0.6)
    q = item['quiz'][qi]; qs = T[f'q{qi}'][0]; rs, re_ = T[f'r{qi}']; cd0, cd1 = T['cd'][qi]
    es = T.get(f'e{qi}', (re_, re_))
    fb = F('label', 40); badge = f'Sawal {qi + 1} / {len(item["quiz"])}'; w = tw(badge, fb)
    d.rounded_rectangle((W / 2 - w / 2 - 26, 236, W / 2 + w / 2 + 26, 300), 32, fill=SAF + (255,))
    d.text((W / 2 - w / 2, 240), badge, font=fb, fill=(40, 16, 20, 255))
    k = ease(seg(t, qs - 0.6, qs))
    f, ls = fit(q['q'], 'disp', 900, 330, 78, 54, 1.18)
    y = 340 + (330 - len(ls) * f.size * 1.18) / 2
    for l in ls: rich(d, W / 2, y + (1 - k) * 30, l, f, IV, GOLD, alpha=int(255 * k)); y += f.size * 1.18
    state = 'reveal' if t >= rs - 0.05 else 'idle'; ks = ease(seg(t, rs - 0.05, rs + 0.4))
    opt_in = T[f'o{qi}'][0] - 0.2
    option_cards(d, q, t, 720, opt_in, state, ks)
    if cd0 - 0.2 <= t < rs:                          # countdown ring
        frac = seg(t, cd0, cd1); n = max(1, 4 - int((t - cd0))) if t >= cd0 else 4
        cx, cy, r = W / 2, 1400, 74
        d.ellipse((cx - r, cy - r, cx + r, cy + r), outline=MUTE + (120,), width=10)
        d.arc((cx - r, cy - r, cx + r, cy + r), -90, -90 + 360 * (1 - frac), fill=SAF + (255,), width=10)
        fn = F('disp', 76); s = str(n); d.text((cx - tw(s, fn) / 2, cy - 52), s, font=fn, fill=IV + (255,))
        fs = F('label', 44); s = 'Sochiye...'; d.text((W / 2 - tw(s, fs) / 2, 1500), s, font=fs, fill=GOLD + (255,))
    else:
        subs(d, t, cues)
    return im, d


def fade_edges(im, t, dur):
    a = max(seg(t, 0, 0.35) * -1 + 1, seg(t, dur - 0.5, dur))
    if a > 0:
        ov = Image.new('RGBA', im.size, INK1 + (int(255 * a),)); im.alpha_composite(ov)
    return im


def encode(frame_fn, dur, path):
    n = int(round(dur * FPS)); tmp = path[:-4] + '.part.mp4'
    p = subprocess.Popen(['ffmpeg', '-y', '-hide_banner', '-loglevel', 'error', '-f', 'rawvideo', '-pix_fmt', 'rgb24', '-s', f'{W}x{H}',
                          '-r', str(FPS), '-i', '-', '-c:v', 'libx264', '-preset', 'veryfast', '-crf', '18', '-pix_fmt', 'yuv420p',
                          '-r', str(FPS), tmp], stdin=subprocess.PIPE)
    for i in range(n): p.stdin.write(frame_fn(i / FPS).convert('RGB').tobytes())
    p.stdin.close()
    if p.wait() != 0: raise RuntimeError('ffmpeg failed')
    os.replace(tmp, path)


def thumbs(item, em, cover, yt):
    pic = next((p for _, _, p in item.get('_pics', []) if p is not None), None)
    if pic is not None:                       # OpenAI picture behind the thumbnail text
        return thumbs_pic(item, pic, cover, yt)
    im = background().copy().convert('RGBA'); d = ImageDraw.Draw(im, 'RGBA')
    im.alpha_composite(mandala(1000), (40, 360)); header(d, 0, item)
    e = emblem(item.get('icon') or 'diya', 460); im.alpha_composite(e, (W // 2 - 230, 560))
    f, ls = fit(item['thumb'], 'disp', 940, 420, 140, 80, 1.08)
    for i, l in enumerate(ls): rich(d, W / 2, 1080 + i * f.size * 1.08, l, f, GOLD, SAF)
    fs = F('label', 56); s = item['title']; d.text((W / 2 - tw(s, fs) / 2, 1500), s, font=fs, fill=IV + (255,))
    im.convert('RGB').save(cover, quality=92)
    T = Image.new('RGB', (1280, 720)); bg = background().resize((1280, 2276)).crop((0, 600, 1280, 1320)); T.paste(bg)
    t2 = T.convert('RGBA'); dd = ImageDraw.Draw(t2, 'RGBA')
    t2.alpha_composite(mandala(900), (680, -90)); t2.alpha_composite(emblem(item.get('icon') or 'diya', 440), (790, 140))
    f, ls = fit(item['thumb'], 'disp', 700, 420, 130, 70, 1.05)
    y = 360 - len(ls) * f.size * 1.05 / 2
    for l in ls: rich(dd, 60, y, l, f, GOLD, SAF, anchor='left'); y += f.size * 1.05
    fl = F('disp', 44); dd.text((60, 60), TAG[item['type']], font=fl, fill=SAF + (255,))
    t2.convert('RGB').save(yt, quality=92)



def thumbs_pic(item, big, cover, yt):
    L = (big.width - W) // 2; Tp = (big.height - H) // 2
    im = big.crop((L, Tp, L + W, Tp + H)).convert('RGBA')
    y = np.linspace(0, 1, H)[:, None] * np.ones((1, W)); a = (np.clip((y - 0.45) / 0.35, 0, 1) ** 1.2 * 230).astype(np.uint8)
    ov = Image.new('RGBA', (W, H), INK1 + (0,)); ov.putalpha(Image.fromarray(a)); im.alpha_composite(ov)
    d = ImageDraw.Draw(im, 'RGBA'); header(d, 0, item)
    f, ls = fit(item['thumb'], 'disp', 940, 420, 140, 80, 1.08)
    y0 = 1640 - len(ls) * f.size * 1.08
    for i, l in enumerate(ls):
        d.text((W / 2 - tw(plain(l), f) / 2 + 4, y0 + i * f.size * 1.08 + 5), plain(l), font=f, fill=(0, 0, 0, 170))
        rich(d, W / 2, y0 + i * f.size * 1.08, l, f, GOLD, SAF)
    fs = F('label', 56); s = item['title']; d.text((W / 2 - tw(s, fs) / 2, 1700), s, font=fs, fill=IV + (255,))
    im.convert('RGB').save(cover, quality=92)
    r = 1280 / big.width; t = big.resize((1280, int(big.height * r)), Image.LANCZOS)
    t = t.crop((0, int(t.height * 0.30), 1280, int(t.height * 0.30) + 720)).convert('RGBA')
    x = np.linspace(0, 1, 1280)[None, :] * np.ones((720, 1)); a = (np.clip(1 - x / 0.62, 0, 1) ** 1.1 * 225).astype(np.uint8)
    ov = Image.new('RGBA', (1280, 720), INK1 + (0,)); ov.putalpha(Image.fromarray(a)); t.alpha_composite(ov)
    dd = ImageDraw.Draw(t, 'RGBA')
    f, ls = fit(item['thumb'], 'disp', 640, 420, 130, 70, 1.05); y = 380 - len(ls) * f.size * 1.05 / 2
    for l in ls: rich(dd, 60, y, l, f, GOLD, SAF, anchor='left'); y += f.size * 1.05
    dd.text((60, 60), TAG[item['type']], font=F('disp', 44), fill=SAF + (255,))
    t.convert('RGB').save(yt, quality=92)


# ---------------- QC ----------------
SCHEDULE_RE = re.compile(r'\b(08:30|13:30|18:30|IST|morning slot|afternoon slot|evening slot)\b', re.I)


def ffprobe(path):
    return json.loads(subprocess.run(['ffprobe', '-v', 'error', '-show_streams', '-show_format', '-of', 'json', path], capture_output=True, text=True, check=True).stdout)


def loudness(path):
    r = subprocess.run(['ffmpeg', '-hide_banner', '-nostats', '-i', path, '-af', 'ebur128=peak=true', '-f', 'null', '-'], capture_output=True, text=True)
    s = r.stderr[r.stderr.rfind('Summary:'):]
    return float(re.search(r'I:\s+(-?[\d.]+) LUFS', s).group(1)), float(re.search(r'Peak:\s+(-?[\d.]+) dBFS', s).group(1))


def run_qc(video, item, T, cues, lines, mixinfo, images, work):
    checks = []; add = lambda n, ok, det='': checks.append(dict(check=n, passed=bool(ok), detail=str(det)))
    info = ffprobe(video); vs = next(s for s in info['streams'] if s['codec_type'] == 'video')
    aus = [s for s in info['streams'] if s['codec_type'] == 'audio']; dur = float(info['format']['duration'])
    fr = lambda x: (lambda a, b: float(a) / float(b) if float(b) else 0)(*(x.split('/') + ['1'])[:2])
    add('dimensions_1080x1920', (vs['width'], vs['height']) == (1080, 1920), f"{vs['width']}x{vs['height']}")
    add('frame_rate_30', vs['r_frame_rate'] == '30/1' and abs(fr(vs['avg_frame_rate']) - 30) < 0.05, vs['avg_frame_rate'])
    lo, hi = float(os.environ.get('SD_MIN_SEC', 38)), float(os.environ.get('SD_MAX_SEC', 170))
    add(f'duration_{int(lo)}_{int(hi)}s', lo <= dur <= hi, round(dur, 2))
    add('audio_aac', len(aus) == 1 and aus[0]['codec_name'] == 'aac')
    r = subprocess.run(['ffmpeg', '-v', 'error', '-i', video, '-f', 'null', '-'], capture_output=True, text=True)
    add('decodes_cleanly', r.returncode == 0 and not r.stderr.strip(), r.stderr[:200])
    I, tp = loudness(video)
    add('loudness_-14_LUFS', -16.5 <= I <= -12.5, I); add('true_peak_below_-1', tp <= -1.0, tp)
    ratio = 20 * math.log10(mixinfo['voice_rms'] / max(mixinfo['music_rms_under_voice'], 1e-9))
    add('voice_over_music_>=15dB', ratio >= 15, f'{ratio:.1f} dB')
    fdir = os.path.join(work, 'qc'); shutil.rmtree(fdir, ignore_errors=True); os.makedirs(fdir)
    subprocess.run(['ffmpeg', '-y', '-v', 'error', '-i', video, '-vf', 'fps=1,scale=270:480', os.path.join(fdir, 'f%03d.png')], check=True)
    arrs = [np.asarray(Image.open(os.path.join(fdir, f)).convert('L'), dtype=np.float32) for f in sorted(os.listdir(fdir))]
    add('no_blank_frames', not [i for i, a in enumerate(arrs[1:-1]) if a.std() < 6])
    static = sum(1 for a, b in zip(arrs, arrs[1:]) if np.abs(a - b).mean() < 0.15)
    add('motion_present', static <= len(arrs) * 0.25, f'{static}/{len(arrs)}')
    sub_text = re.sub(r'\s+', ' ', plain(' '.join(c[2] for c in cues))).strip()
    add('subtitles_cover_script', sub_text == re.sub(r'\s+', ' ', plain(' '.join(s for _, s in lines))).strip())
    add('subtitles_no_overlap', all(cues[i][1] <= cues[i + 1][0] + 1e-6 for i in range(len(cues) - 1)))
    add('no_schedule_labels', not SCHEDULE_RE.search(sub_text + json.dumps(item.get('seo', {}))))
    add('braces_balanced', all(s.count('{') == s.count('}') for _, s in lines))
    if item['type'] == 'QUIZ':
        ok = True
        for i, q in enumerate(item['quiz']):
            pre = ' '.join(c[2] for c in cues if c[0] < T[f'r{i}'][0] and c[0] >= T[f'q{i}'][0]).lower()
            ok &= 'sahi jawab' not in pre and T['cd'][i][1] <= T[f'r{i}'][0]
        add('reveal_after_countdown', ok)
    add('real_voice', sarvam.enabled() or os.environ.get('SD_REQUIRE_SARVAM') != '1', 'Sarvam' if sarvam.enabled() else 'preview voice')
    add('thumbnails', [Image.open(p).size for p in images] == [(1080, 1920), (1280, 720)])
    return dict(passed=all(c['passed'] for c in checks), checks=checks, duration=round(dur, 2), loudness=I, true_peak=tp)


# ---------------- produce ----------------
def srt(cues, path):
    ts = lambda s: f'{int(s // 3600):02}:{int(s % 3600 // 60):02}:{int(s % 60):02},{int(round(s % 1 * 1000)) % 1000:03}'
    with open(path, 'w', encoding='utf-8') as f:
        for i, (a, b, c) in enumerate(cues, 1): f.write(f'{i}\n{ts(a)} --> {ts(b)}\n{plain(c)}\n\n')


def produce(item, out_root=None):
    """item: normalised content (see tools/content.py). Returns dict(status, qc, files, voice_text)."""
    sid = item['id']; out = os.path.join(out_root or os.path.join(ROOT, 'out'), sid)
    shutil.rmtree(out, ignore_errors=True); os.makedirs(out)
    work = os.path.join(out, '_work'); os.makedirs(work)
    cache = os.environ.get('SD_VOICE_CACHE') or os.path.join(ROOT, 'cache', 'voice')
    t0 = time.time()
    T, voice, cues, sfx, new_cell, lines = build_timeline(item, cache)
    dur = T['dur']
    em = emblem(item.get('icon') or 'diya', 500); emb = Embers()
    if item['type'] != 'QUIZ':
        item['_plan'] = SC.plan(item['lines'], item.get('scenes'), PLACE_OF.get(item.get('icon')))
        if aiimg.enabled() and os.environ.get('SD_AI_IMAGES', '1') != '0':      # raises aiimg.QuotaError: try again later
            item['_pics'] = aiimg.pictures(item, os.environ.get('SD_IMAGE_CACHE') or os.path.join(ROOT, 'cache', 'images'))
            prep_pictures(item)
    fn = frame_quiz if item['type'] == 'QUIZ' else frame_story
    def frame(t):
        im, d = fn(item, T, cues, t, em, emb)
        return fade_edges(im, t, dur)
    v = os.path.join(work, 'video.mp4'); encode(frame, dur, v)
    wav = os.path.join(work, 'mix.wav')
    mixinfo = audio.mix(dur, voice, sfx, 'devotional', wav, seed=int(hashlib.md5(sid.encode()).hexdigest()[:6], 16))
    mp4 = os.path.join(out, f'{sid}.mp4')
    subprocess.run(['ffmpeg', '-y', '-hide_banner', '-loglevel', 'error', '-i', v, '-i', wav, '-map', '0:v', '-map', '1:a', '-c:v', 'copy',
                    '-c:a', 'aac', '-b:a', '192k', '-shortest', '-movflags', '+faststart', mp4], check=True)
    cover = os.path.join(out, f'{sid}_cover_1080x1920.jpg'); yt = os.path.join(out, f'{sid}_thumb_1280x720.jpg')
    thumbs(item, em, cover, yt); srt(cues, os.path.join(out, f'{sid}.srt'))
    qc = run_qc(mp4, item, T, cues, lines, mixinfo, [cover, yt], work)
    json.dump(dict(id=sid, qc=qc, voice='sarvam ' + sarvam.MODEL + '/' + sarvam.SPEAKER if sarvam.enabled() else 'preview',
                   sarvam_chars=sarvam.used_chars[0], openai_images=aiimg.made[0], openai_notes=aiimg.notes[-3:], seconds=round(time.time() - t0, 1)),
              open(os.path.join(out, 'manifest.json'), 'w'), indent=2, ensure_ascii=False)
    if not os.environ.get('SD_KEEP_WORK'): shutil.rmtree(work, ignore_errors=True)
    return dict(status='COMPLETED' if qc['passed'] else 'QC_FAILED', qc=qc, out=out, voice_text=new_cell,
                finished=dt.datetime.now(dt.timezone.utc).isoformat(timespec='seconds'))


if __name__ == '__main__':
    ap = argparse.ArgumentParser(); ap.add_argument('--id', required=True); ap.add_argument('--frames', default='')
    a = ap.parse_args()
    sys.path.insert(0, os.path.join(ROOT, 'tools')); import content
    item = content.local_item(a.id)
    if a.frames:
        cache = os.path.join(ROOT, 'cache', 'voice'); T, voice, cues, sfx, nc, lines = build_timeline(item, cache)
        em = emblem(item.get('icon') or 'diya', 500); emb = Embers(); fn = frame_quiz if item['type'] == 'QUIZ' else frame_story
        if item['type'] != 'QUIZ': item['_plan'] = SC.plan(item['lines'], item.get('scenes'), PLACE_OF.get(item.get('icon')))
        os.makedirs(os.path.join(ROOT, 'out', 'frames'), exist_ok=True)
        for ts in a.frames.split(','):
            t = float(ts); im, _ = fn(item, T, cues, t, em, emb)
            im.convert('RGB').save(os.path.join(ROOT, 'out', 'frames', f'{a.id}_{t:05.1f}.jpg'), quality=88)
        print(json.dumps({k: v for k, v in T.items() if k != 'lines'}, default=str)[:1500])
    else:
        r = produce(item); print(json.dumps(r['qc'], indent=1)); print(r['status'])
