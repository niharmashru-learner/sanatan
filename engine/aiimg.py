"""AI pictures for Katha / Seekh videos: one picture per two script lines.
Two providers, first one with secrets wins:
  1. Cloudflare Workers AI (free daily quota): secrets CF_ACCOUNT_ID + CF_API_TOKEN.
     A small free Llama model turns the Hinglish lines into English picture descriptions, Flux draws them.
  2. OpenAI: secret OPENAI_API_KEY (paid).
Every picture is cached on disk by its prompt, so re-rendering a video does not use quota again.
If no provider is set up, videos use the drawn scenes. If a provider is set up but a picture cannot be made
(for example the free daily quota is used up), the video is NOT made now: the next run tries again."""
import os, io, json, time, base64, hashlib, re
import httpx
from PIL import Image

MODEL = os.environ.get('OPENAI_IMAGE_MODEL') or 'gpt-image-2.5-flare'
QUALITY = os.environ.get('OPENAI_IMAGE_QUALITY') or 'medium'
SIZE = '1024x1536'                     # portrait; cropped to 9:16 with slow camera moves
made = [0]; notes = []

STYLE = ('Cinematic 3D animated film still, rich detailed lighting, warm golden and saffron tones with deep blue shadows, '
         'volumetric light, shallow depth of field, epic but gentle mood, ancient India, respectful devotional depiction. '
         'Vertical 9:16 composition, main subject in the middle of the frame, empty space at the top and bottom. '
         'Family-friendly: everyone fully and modestly dressed, women in full sarees covering the shoulders, no romance, no blood. '
         'No text, no letters, no captions, no watermark, no logo.')


CF_IMG = os.environ.get('CF_IMAGE_MODEL') or '@cf/black-forest-labs/flux-1-schnell'
CF_LLM = os.environ.get('CF_TEXT_MODEL') or '@cf/meta/llama-3.3-70b-instruct-fp8-fast'
PER = int(os.environ.get('SD_LINES_PER_PICTURE') or 1)      # one picture per spoken line
last_descs = []
CF_STYLE = ('Cinematic photorealistic still from a big-budget Indian mythological film, dramatic soft lighting, rich warm colors, '
            'volumetric light, sharp detailed faces with clear emotion, shallow depth of field, 35mm film look. '
            'Family-friendly and devotional: everyone fully and modestly dressed in traditional ancient Indian clothing, '
            'women in full sarees with the pallu covering the shoulders and long-sleeved blouses, dignified poses, '
            'no romance, no blood, no gore. No text, no letters, no watermark')
# words that pull a picture toward something revealing or violent are swapped for modest ones before drawing
SAFE_WORDS = [(r'\b(nude|naked|topless|shirtless|bare[- ]chested|bare[- ]skinned|skimpy|revealing|low[- ]cut|cleavage|midriff|bikini|lingerie)\b', 'modestly dressed'),
              (r'\b(sensual|seductive|sexy|alluring|voluptuous|curvy|provocative|erotic|intimate|kissing|embrac(e|ing))\b', 'graceful'),
              (r'\b(blood(y|ied)?|gore|gory)\b', 'glowing'), (r'\b(corpse|dead body|severed|decapitat\w*)\b', 'fallen figure'),
              (r'\b(wound(s|ed)?)\b', 'weary'),
              (r'\b(beautiful|gorgeous|stunning)\b', 'graceful')]


def safe(text):
    for rx, rep in SAFE_WORDS: text = re.sub(rx, rep, text, flags=re.I)
    return text


def cf_enabled():
    return bool(os.environ.get('CF_ACCOUNT_ID', '').strip() and os.environ.get('CF_API_TOKEN', '').strip())


def provider():
    if cf_enabled(): return 'cloudflare'
    if os.environ.get('OPENAI_API_KEY', '').strip(): return 'openai'
    return None


def enabled():
    return provider() is not None


class QuotaError(RuntimeError):
    """Pictures could not be made now (free quota used up, or provider down). Try again in a later run."""


def _cf(model, body, timeout=180):
    url = f"https://api.cloudflare.com/client/v4/accounts/{os.environ['CF_ACCOUNT_ID'].strip()}/ai/run/{model}"
    err = None
    for i in range(3):
        try:
            r = httpx.post(url, json=body, timeout=timeout, headers={'Authorization': 'Bearer ' + os.environ['CF_API_TOKEN'].strip()})
        except httpx.HTTPError as ex:
            err = str(ex); time.sleep(4 * (i + 1)); continue
        if r.status_code == 200:
            js = r.json()
            if js.get('success', True): return js.get('result', js)
            err = str(js.get('errors'))[:300]
        else:
            err = f'HTTP {r.status_code}: {r.text[:300]}'
        low = (err or '').lower()
        if r.status_code in (401, 403) or 'authentication' in low:
            raise RuntimeError('Cloudflare rejected CF_ACCOUNT_ID / CF_API_TOKEN (token needs the "Workers AI" permission). ' + err)
        if r.status_code == 429 or 'neuron' in low or 'allocation' in low or 'limit' in low:
            raise QuotaError('Cloudflare free daily quota used up; the video will be made in a later run. ' + err[:160])
        if r.status_code == 400: raise ValueError(err)
        time.sleep(6 * (i + 1))
    raise QuotaError('Cloudflare not answering: ' + str(err)[:200])


def cf_descriptions(item, groups, cache_dir):
    """One English picture prompt per group of Hinglish lines, written by a free Llama model on Cloudflare (cached).
    The model first fixes how every character looks, then repeats that look in every prompt, so people stay the same."""
    global last_descs
    plain = lambda s: re.sub(r'[{}]', '', s)
    key = hashlib.sha1(json.dumps(['v3', CF_LLM, item['title'], [[plain(l) for l in g] for g in groups]]).encode()).hexdigest()[:20]
    p = os.path.join(cache_dir, f'desc_{key}.json')
    if os.path.exists(p):
        last_descs = json.load(open(p)); return last_descs
    numbered = '\n'.join(f'{i + 1}. ' + ' '.join(plain(l) for l in g) for i, g in enumerate(groups))
    ask = (f'Hindu story: "{item["title"]}" (source: {item["source"]}).\n'
           f'Here are {len(groups)} narration lines in Hinglish (Hindi written in English letters):\n{numbered}\n\n'
           'Task: write prompts for a photorealistic image model, one picture per line, that show EXACTLY what that line says.\n'
           'Step 1: write a line starting with CAST: that fixes the look of every person or animal in the story '
           '(age, skin, hair, clothes, jewellery; for gods use their classic iconography, e.g. Vishnu: blue skin, four arms, '
           'yellow silk dhoti, golden crown, conch, discus, mace and lotus; Shiva: ash-smeared skin, blue throat, matted hair '
           'with crescent moon, rudraksha beads, tiger-skin garment, trident; Hanuman: strong monkey-faced hero with golden-orange fur, '
           'red dhoti, golden mace; goddesses: crowned, gold jewellery, full silk saree; rishis: white beard, saffron robes, rudraksha).\n'
           'Rules: family-friendly and devotional. Every woman wears a full saree with the pallu over the shoulders and a long-sleeved '
           'blouse; nobody is shown undressed; never describe bodies as sexy or sensual; no romance; battles and deaths are shown '
           'without blood or wounds (show the moment before, or the light of victory). Children are fully clothed.\n'
           f'Step 2: write exactly {len(groups)} numbered lines "1. ...", "2. ...". Each one: first the main subject and action, '
           'then their emotion and body language, then the place, the camera (close-up, wide shot, low angle) and the light. '
           'Repeat the CAST look of every person shown in that picture. Name what is visible, not abstract ideas: if a line is '
           'about an idea, show the character feeling or doing it. Vary the camera from picture to picture. 45 to 70 words each. '
           'English only. No text in the picture. Reply with nothing else.')
    out = None
    try:
        res = _cf(CF_LLM, {'messages': [{'role': 'system', 'content': 'You are an art director for a devotional Indian mythology film.'},
                                         {'role': 'user', 'content': ask}], 'max_tokens': 2600, 'temperature': 0.3}, timeout=120)
        txt = res.get('response') if isinstance(res, dict) else str(res)
        if not isinstance(txt, str): txt = json.dumps(txt)
        got = {}
        for m in re.finditer(r'^\s*\**(\d{1,2})[.):]\**\s*(.+)$', txt, re.M):
            got.setdefault(int(m.group(1)), m.group(2).strip().strip('"'))
        arr = [got.get(i + 1, '') for i in range(len(groups))]
        if sum(1 for x in arr if len(x) > 30) >= len(groups) - 1:
            out = [safe(x) if len(x) > 30 else f'Scene from the Hindu story {item["title"]}' for x in arr]
        else:
            notes.append(f'picture prompts: Llama gave {sum(1 for x in arr if x)} of {len(groups)}; used the script text instead')
    except (ValueError, KeyError) as ex:
        notes.append('picture prompts fell back to the script text: ' + str(ex)[:120])
    if out is None:
        out = [f'Scene from the Hindu story {item["title"]}: ' + ' '.join(plain(l) for l in g) for g in groups]
    os.makedirs(cache_dir, exist_ok=True); json.dump(out, open(p, 'w')); last_descs = out
    return out


def cf_generate(desc, cache_dir, seed):
    os.makedirs(cache_dir, exist_ok=True)
    prompt = (safe(desc.strip()) + '. ' + CF_STYLE)[:2000]
    key = hashlib.sha1(f'{CF_IMG}|{seed}|{prompt}'.encode()).hexdigest()[:20]
    p = os.path.join(cache_dir, f'cf_{key}.jpg')
    if os.path.exists(p): return Image.open(p).convert('RGB')
    try:
        res = _cf(CF_IMG, {'prompt': prompt, 'steps': 8})          # this model takes no seed
    except ValueError as ex:                       # refused prompt: one retry with a softer prompt
        notes.append('Cloudflare refused one picture: ' + str(ex)[:120])
        if 'properties' in str(ex) or 'Bad input' in str(ex) and 'prompt' not in str(ex): raise RuntimeError('Cloudflare picture request format: ' + str(ex)[:200])
        res = _cf(CF_IMG, {'prompt': 'Peaceful ancient Indian temple scene at golden hour, diyas glowing. ' + CF_STYLE, 'steps': 8})
    b64 = res.get('image') if isinstance(res, dict) else None
    if not b64: raise QuotaError('Cloudflare returned no picture')
    im = Image.open(io.BytesIO(base64.b64decode(b64))).convert('RGB'); im.save(p, quality=93); made[0] += 1
    return im


def configure(model=None, quality=None):
    global MODEL, QUALITY
    if model: MODEL = model.strip()
    if quality and quality.strip().lower() in ('low', 'medium', 'high', 'auto'): QUALITY = quality.strip().lower()


def prompt_for(item, lines, extra=''):
    plain = lambda s: re.sub(r'[{}]', '', s)
    scene = ' '.join(plain(l) for l in lines)
    return (f"{STYLE}\nStory: \"{item['title']}\" from {item['source']}. "
            f"Story so far, in Hinglish: {plain(item.get('hook', ''))}\n"
            f"Show this moment (narration in Hinglish): {scene}\n"
            + (f"Picture details: {extra}\n" if extra else '')
            + 'Show the characters and place of this exact moment, faces clear and expressive, period-correct clothing and jewellery.')


def generate(prompt, cache_dir, tries=3):
    """Returns a PIL image, or None if OpenAI refused or failed."""
    os.makedirs(cache_dir, exist_ok=True)
    key = hashlib.sha1(f'{MODEL}|{QUALITY}|{SIZE}|{prompt}'.encode()).hexdigest()[:20]
    p = os.path.join(cache_dir, f'img_{key}.jpg')
    if os.path.exists(p): return Image.open(p).convert('RGB')
    body = {'model': MODEL, 'prompt': prompt, 'size': SIZE, 'quality': QUALITY, 'n': 1}
    err = None
    for i in range(tries):
        try:
            r = httpx.post('https://api.openai.com/v1/images/generations', json=body, timeout=240,
                           headers={'Authorization': 'Bearer ' + os.environ['OPENAI_API_KEY'].strip()})
        except httpx.HTTPError as ex:
            err = str(ex); time.sleep(5 * (i + 1)); continue
        if r.status_code == 200:
            d = r.json()['data'][0]
            raw = base64.b64decode(d['b64_json']) if d.get('b64_json') else httpx.get(d['url'], timeout=120).content
            im = Image.open(io.BytesIO(raw)).convert('RGB'); im.save(p, quality=93); made[0] += 1
            return im
        err = f'HTTP {r.status_code}: {r.text[:300]}'
        if r.status_code in (401, 403):
            notes.append('OpenAI rejected the API key (check the OPENAI_API_KEY secret). ' + err); os.environ['OPENAI_API_KEY'] = ''; return None
        if r.status_code == 400:
            if 'size' in r.text and body['size'] != 'auto': body['size'] = 'auto'; continue
            if 'quality' in r.text and 'quality' in body: body.pop('quality'); continue
            notes.append('OpenAI refused one picture: ' + err[:200]); return None
        time.sleep(8 * (i + 1))                                     # 429 / 5xx
    notes.append('OpenAI picture failed: ' + str(err)[:200])
    return None


def groups_of(lines, per=2):
    out = []
    for a in range(0, len(lines), per):
        if out and a <= out[-1][1]: continue
        b = min(len(lines), a + per) - 1
        if b == len(lines) - 2 and len(lines) - a == per + 1: b = len(lines) - 1      # no lonely last line
        out.append((a, b))
    return out


def pictures(item, cache_dir, per=None):
    per = per or PER
    """[(first_line_index, last_line_index, PIL image or None)] covering every story line."""
    lines = item['lines']; extras = item.get('image_prompts') or []; gs = groups_of(lines, per)
    prov = provider()
    if prov == 'cloudflare':
        descs = cf_descriptions(item, [lines[a:b + 1] for a, b in gs], cache_dir)
        seed = int(hashlib.md5(item['id'].encode()).hexdigest()[:6], 16)
        return [(a, b, cf_generate((extras[g] + '. ' if g < len(extras) and extras[g] else '') + descs[g], cache_dir, seed + g))
                for g, (a, b) in enumerate(gs)]
    out = []
    for g, (a, b) in enumerate(gs):
        extra = extras[g] if g < len(extras) else ''
        im = generate(prompt_for(item, lines[a:b + 1], extra), cache_dir) if prov == 'openai' else None
        if prov == 'openai' and im is None and os.environ.get('OPENAI_API_KEY'): raise QuotaError('OpenAI picture failed: ' + (notes[-1] if notes else ''))
        out.append((a, b, im))
    return out
