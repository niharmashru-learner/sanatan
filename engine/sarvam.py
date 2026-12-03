"""Sarvam AI voice: Roman Hinglish -> Devanagari (transliterate) -> Bulbul TTS.
Secret: SARVAM_API_KEY (GitHub secret). Optional env: SARVAM_MODEL, SARVAM_SPEAKER, SARVAM_PACE.
Every call is cached on disk, so re-rendering a video does not spend credits again."""
import os, io, json, time, base64, hashlib
import numpy as np, soundfile as sf, httpx

API = 'https://api.sarvam.ai'
SR = 24000
MODEL = os.environ.get('SARVAM_MODEL') or 'bulbul:v4-flash'
# Wanted: 'Prashant_Narula-Hindi_Reels' (Reel Voice from Sarvam Samvaad). The public TTS API lists its voices as
# lowercase ids such as sunny_hi_reels; if the wanted id is refused we fall back down this list and log which one spoke.
SPEAKER = os.environ.get('SARVAM_SPEAKER') or 'Prashant_Narula-Hindi_Reels'
PACE = float(os.environ.get('SARVAM_PACE') or '1.0')
FALLBACKS = [('bulbul:v4-flash', 'sunny_hi_reels'), ('bulbul:v4-flash', 'shubh_hi_devotional'), ('bulbul:v3', 'shubh')]
notes = []
_last = [0.0]
used_chars = [0]


def enabled():
    return bool(os.environ.get('SARVAM_API_KEY', '').strip())


def _post(path, body, tries=4):
    key = os.environ['SARVAM_API_KEY'].strip()
    err = None
    for i in range(tries):
        wait = 1.05 - (time.time() - _last[0])           # stay under 60 requests / minute
        if wait > 0: time.sleep(wait)
        _last[0] = time.time()
        try:
            r = httpx.post(API + path, json=body, headers={'api-subscription-key': key}, timeout=90)
        except httpx.HTTPError as ex:
            err = str(ex); time.sleep(2 * (i + 1)); continue
        if r.status_code == 200: return r.json()
        err = f'HTTP {r.status_code}: {r.text[:300]}'
        if r.status_code in (401, 403): raise RuntimeError('Sarvam rejected the API key (check the SARVAM_API_KEY secret). ' + err)
        if r.status_code in (400, 404, 422): raise ValueError(err)          # bad request: retrying will not help
        time.sleep(3 * (i + 1))                                               # 429 / 5xx
    raise RuntimeError('Sarvam failed: ' + err)


def _cache(cache_dir, kind, payload):
    os.makedirs(cache_dir, exist_ok=True)
    return os.path.join(cache_dir, kind + '_' + hashlib.sha1(json.dumps(payload, sort_keys=True).encode()).hexdigest()[:20])


def to_devanagari(roman, cache_dir):
    """One line of Roman Hinglish -> Devanagari. Falls back to the Roman text if the API refuses."""
    p = _cache(cache_dir, 'tl', roman) + '.txt'
    if os.path.exists(p): return open(p, encoding='utf-8').read()
    out = None
    for src in ('en-IN', 'hi-IN'):
        try:
            out = _post('/transliterate', {'input': roman[:1000], 'source_language_code': src, 'target_language_code': 'hi-IN',
                                           'numerals_format': 'international'})['transliterated_text'].strip()
            if out: break
        except ValueError:
            continue
    if not out:
        print('  transliterate unavailable, sending Roman text to TTS:', roman[:60]); return roman
    open(p, 'w', encoding='utf-8').write(out)
    return out


def tts(text, cache_dir):
    """Speak one line; returns float32 mono at 24 kHz, silence-trimmed."""
    global MODEL, SPEAKER
    body = {'text': text[:2500], 'language_code': 'hi-IN', 'target_language_code': 'hi-IN', 'model': MODEL, 'speaker': SPEAKER,
            'pace': PACE, 'speech_sample_rate': SR, 'output_audio_codec': 'wav', 'enable_preprocessing': True}
    p = _cache(cache_dir, 'tts', body) + '.wav'
    if not os.path.exists(p):
        try:
            js = _post('/text-to-speech', body)
        except ValueError as ex:
            nxt = next((f for f in FALLBACKS if f != (MODEL, SPEAKER) and FALLBACKS.index(f) >= _pos()), None)
            if not nxt: raise
            msg = f'voice {MODEL}/{SPEAKER} refused by Sarvam ({str(ex)[:100]}); using {nxt[0]}/{nxt[1]}'
            print('  ' + msg); notes.append(msg)
            MODEL, SPEAKER = nxt
            return tts(text, cache_dir)
        used_chars[0] += len(text)
        chunks = [sf.read(io.BytesIO(base64.b64decode(a)), dtype='float32') for a in js['audios']]
        x = np.concatenate([c[0] if c[0].ndim == 1 else c[0].mean(1) for c in chunks])
        sr = chunks[0][1]
        if sr != SR:
            from scipy.signal import resample_poly
            x = resample_poly(x, SR, sr).astype(np.float32)
        sf.write(p, _trim(x), SR)
    x, _ = sf.read(p, dtype='float32')
    return x


def _pos():
    return FALLBACKS.index((MODEL, SPEAKER)) + 1 if (MODEL, SPEAKER) in FALLBACKS else 0


def configure(model=None, speaker=None, pace=None):
    """Settings from the Sheet (SARVAM_MODEL / SARVAM_SPEAKER / SARVAM_PACE) override the defaults."""
    global MODEL, SPEAKER, PACE
    if model: MODEL = model.strip()
    if speaker: SPEAKER = speaker.strip()
    if pace:
        try: PACE = min(2.0, max(0.5, float(pace)))
        except ValueError: pass


def _trim(x, thr=0.008, pad=0.04):
    idx = np.where(np.abs(x) > thr)[0]
    if len(idx) == 0: raise RuntimeError('Sarvam returned silence')
    a = max(0, idx[0] - int(pad * SR)); b = min(len(x), idx[-1] + int(pad * SR))
    return x[a:b].astype(np.float32)
