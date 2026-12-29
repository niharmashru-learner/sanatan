"""Content model shared by the Sheet builder and the daily runner.
A Sheet row (dict of column -> text) <-> an 'item' the renderer understands."""
import os, sys, re, json, datetime as dt
ROOT = os.path.abspath(os.path.join(os.path.dirname(__file__), '..')); sys.path.insert(0, os.path.join(ROOT, 'content'))

COLUMNS = ['ID', 'Date', 'Day', 'Slot', 'Publish At', 'Type', 'Title', 'Hook', 'Script', 'Seekh',
           'Q1', 'Q1 Options', 'Q1 Answer', 'Q1 Explain', 'Q2', 'Q2 Options', 'Q2 Answer', 'Q2 Explain',
           'Q3', 'Q3 Options', 'Q3 Answer', 'Q3 Explain', 'Source', 'Icon', 'Thumbnail Text',
           'YT Title', 'YT Description', 'YT Tags', 'IG Caption', 'IG Hashtags', 'Voice Text',
           'Status', 'Video Link', 'Video File ID', 'Thumbnail Link', 'Cover Link', 'Subtitles Link',
           'YouTube ID', 'YouTube Status', 'IG Posted', 'Last Error', 'Updated At', 'Notes']
ICONS = ['diya', 'flame', 'lotus', 'sun', 'star', 'wave', 'mountain', 'arrow', 'mandala']
TYPES = {'KATHA': 'Katha', 'SEEKH': 'Seekh', 'QUIZ': 'Quiz'}
SLOTS = {'KATHA': '08:30', 'SEEKH': '13:30', 'QUIZ': '18:30'}       # defaults only; change them in the Sheet
START = os.environ.get('SD_START', '2026-12-05')
plain = lambda s: re.sub(r'[{}]', '', s)


def row_to_item(r):
    """Validate a Sheet row and turn it into a render item. Raises ValueError with a message meant for the Sheet."""
    typ = str(r.get('Type', '')).strip().upper()
    typ = {'KATHA': 'KATHA', 'SEEKH': 'SEEKH', 'JEEVAN KI SEEKH': 'SEEKH', 'QUIZ': 'QUIZ'}.get(typ)
    if not typ: raise ValueError('Type must be Katha, Seekh or Quiz')
    g = lambda k: str(r.get(k, '') or '').strip()
    item = dict(id=g('ID'), type=typ, title=g('Title'), source=g('Source'), thumb=g('Thumbnail Text') or g('Title').upper(),
                icon=(g('Icon').lower() if g('Icon').lower() in ICONS else ('mandala' if typ == 'QUIZ' else 'diya')),
                voice_text=g('Voice Text'), seo={'yt_title': g('YT Title'), 'yt_description': g('YT Description')})
    if not item['title']: raise ValueError('Title is empty')
    if not item['source']: raise ValueError('Source is empty (every video shows its granth reference)')
    for k in ('Title', 'Hook', 'Script', 'Seekh'):
        if g(k).count('{') != g(k).count('}'): raise ValueError(f'{k}: every {{ needs a matching }}')
    if typ == 'QUIZ':
        qs = []
        for n in (1, 2, 3):
            q = g(f'Q{n}'); opts = [o.strip() for o in g(f'Q{n} Options').split('|') if o.strip()]
            ans = g(f'Q{n} Answer').upper()[:1]; ex = [x.strip() for x in g(f'Q{n} Explain').split('\n') if x.strip()]
            if not q: raise ValueError(f'Q{n} is empty')
            if len(opts) != 4 or len(set(o.lower() for o in opts)) != 4: raise ValueError(f'Q{n} Options needs 4 different options separated by |')
            if ans not in 'ABCD' or not ans: raise ValueError(f'Q{n} Answer must be A, B, C or D')
            if not ex: raise ValueError(f'Q{n} Explain is empty')
            qs.append(dict(q=q, opts=opts, ans='ABCD'.index(ans), expl=ex))
        item['quiz'] = qs
        if g('Hook'): item['hook'] = g('Hook')   # optional for a quiz: a question that opens the video
    else:
        lines = [x.strip() for x in g('Script').split('\n') if x.strip()]
        if len(lines) < 4: raise ValueError('Script needs at least 4 lines (one sentence per line)')
        if not g('Hook'): raise ValueError('Hook is empty')
        if not g('Seekh'): raise ValueError('Seekh is empty')
        item.update(hook=g('Hook'), lines=lines, seekh=g('Seekh'))
        sc = [x.strip() for x in g('Scenes').split('\n')] if g('Scenes') else None   # optional column: one scene per script line
        if sc: item['scenes'] = sc + [''] * (len(lines) - len(sc))
        ip = [x.strip() for x in g('Image Prompts').split('\n')] if g('Image Prompts') else None   # optional: extra details per picture
        if ip: item['image_prompts'] = ip
    return item


# ---------------- SEO ----------------
BASE_TAGS = ['sanatan dharma', 'hindu dharma', 'pauranik katha', 'hindi kahani', 'motivational story hindi', 'shorts', 'spiritual']
TYPE_TAGS = {'KATHA': ['pauranik kahani', 'puran katha', 'dharmik kahani'],
             'SEEKH': ['jeevan ki seekh', 'life lesson hindi', 'gita gyan', 'moral story'],
             'QUIZ': ['hindu quiz', 'sanatan quiz', 'gk quiz hindi', 'ramayan mahabharat quiz']}
HASH = {'KATHA': '#SanatanDharma #PauranikKatha #HinduMythology #Shorts',
        'SEEKH': '#JeevanKiSeekh #GitaGyan #SanatanDharma #Shorts',
        'QUIZ': '#SanatanQuiz #HinduQuiz #RamayanMahabharat #Shorts'}
ABOUT = 'Har din Sanatan Dharma ki ek katha, ek jeevan ki seekh aur ek gyaan quiz.'


def hook_title(item):
    """YouTube title: the hook question first, then the story's name when there is room."""
    hook = plain(item['hook']).rstrip('.'); q = [x.strip() for x in re.findall(r'[^.?!]+[.?!]?', hook) if x.strip()]
    for x in (f"{hook} | {item['title']}", hook, f"{q[-1]} | {item['title']}"):
        if len(x) <= 91: return x + ' #shorts'
    return item['title'] + ' #shorts'


def seo(item):
    t = item['type']; names = []
    src_lines = item.get('lines', []) + [item.get('hook', ''), item.get('seekh', '')]
    for s in src_lines:
        for m in re.findall(r'\{([^}]*)\}', s):
            if m[:1].isupper() and len(m) <= 24 and m.lower() not in [n.lower() for n in names]: names.append(m)
    if t == 'QUIZ':
        title = hook_title(item) if item.get('hook') else f"{item['title']}: 3 Sawal, Kitne Sahi? #shorts"
        qlist = '\n'.join(f"{i + 1}. {q['q']}" for i, q in enumerate(item['quiz']))
        desc = ((plain(item['hook']) + '\n\n' if item.get('hook') else '') + f"{item['title']}! Sanatan Dharma ke teen sawal. Video rok kar socho, phir jawab dekho.\n\n{qlist}\n\n"
                f"Apna score comment mein likhein.\n\nSandarbh: {item['source']}\n\n{ABOUT}\n\n{HASH[t]}")
        cap = (f"{item['title']} 🪔 3 sawal, kitne sahi kar paoge?\n\n{qlist}\n\nScore comment mein batao. Sandarbh: {item['source']}")
    else:
        title = hook_title(item)
        desc = (f"{plain(item['hook'])}\n\n{'Is katha ki seekh' if t == 'KATHA' else 'Aaj ki seekh'}: {plain(item['seekh'])}\n\n"
                f"Sandarbh: {item['source']}\n\n{ABOUT}\n\n{HASH[t]}")
        cap = (f"{item['title']} 🪔\n\n{plain(item['hook'])}\n\nSeekh: {plain(item['seekh'])}\n\nSandarbh: {item['source']}\n\n"
               f"Aapko is {'katha' if t == 'KATHA' else 'prasang'} se kya seekh mili? Comment mein likhein.")
    tags = list(dict.fromkeys([n.lower() for n in names][:8] + [item['title'].lower()] + TYPE_TAGS[t] + BASE_TAGS))
    ig_hash = HASH[t].replace(' #Shorts', '') + ' #Reels #Bhakti #HinduDharma #Spirituality'
    return dict(yt_title=title[:100], yt_description=desc[:4900], yt_tags=', '.join(tags), ig_caption=cap, ig_hashtags=ig_hash)


# ---------------- the first batch (from content/bank.py) ----------------
def bank_items():
    import bank
    items = []
    for day in range(20):
        k = bank.KATHA[day]; s = bank.SEEKH[day]; qt, qs = bank.quiz_items(day)
        items.append(dict(type='KATHA', title=k['title'], hook=k['hook'], lines=k['script'], seekh=k['seekh'], source=k['source'],
                          thumb=k['thumb'], icon=k['icon']))
        items.append(dict(type='SEEKH', title=s['title'], hook=s['hook'], lines=s['script'], seekh=s['seekh'], source=s['source'],
                          thumb=s['thumb'], icon=s['icon']))
        src = '; '.join(dict.fromkeys(q['source'] for q in qs))
        items.append(dict(type='QUIZ', title=qt, quiz=[dict(q=q['q'], opts=q['opts'], ans=q['ans'], expl=q['expl']) for q in qs],
                          source=src, thumb='KITNE SAHI?', icon='mandala'))
    d0 = dt.date.fromisoformat(START)
    for i, it in enumerate(items):
        it['id'] = f'SD-{i + 1:03d}'; it['date'] = (d0 + dt.timedelta(days=i // 3)).isoformat(); it['slot'] = SLOTS[it['type']]
        it['seo'] = seo(it)
    return items


def item_to_row(it):
    d = dt.date.fromisoformat(it['date'])
    r = {c: '' for c in COLUMNS}
    r.update({'ID': it['id'], 'Date': it['date'], 'Day': d.strftime('%a'), 'Slot': it['slot'], 'Publish At': f"{it['date']}T{it['slot']}:00+05:30",
              'Type': TYPES[it['type']], 'Title': it['title'], 'Source': it['source'], 'Icon': it['icon'], 'Thumbnail Text': it['thumb'],
              'YT Title': it['seo']['yt_title'], 'YT Description': it['seo']['yt_description'], 'YT Tags': it['seo']['yt_tags'],
              'IG Caption': it['seo']['ig_caption'], 'IG Hashtags': it['seo']['ig_hashtags'], 'Status': 'PENDING', 'IG Posted': 'FALSE'})
    if it['type'] == 'QUIZ':
        for n, q in enumerate(it['quiz'], 1):
            r[f'Q{n}'] = q['q']; r[f'Q{n} Options'] = ' | '.join(q['opts']); r[f'Q{n} Answer'] = 'ABCD'[q['ans']]
            r[f'Q{n} Explain'] = '\n'.join(q['expl'])
    else:
        r.update({'Hook': it['hook'], 'Script': '\n'.join(it['lines']), 'Seekh': it['seekh']})
    return r


def local_rows():
    p = os.path.join(ROOT, 'data', 'content.json')
    if os.path.exists(p): return json.load(open(p, encoding='utf-8'))
    return [item_to_row(i) for i in bank_items()]


def local_item(sid):
    r = next(r for r in local_rows() if r['ID'] == sid)
    it = row_to_item(r); it['seo'] = {'yt_title': r['YT Title'], 'yt_description': r['YT Description']}
    return it


if __name__ == '__main__':
    rows = [item_to_row(i) for i in bank_items()]
    for r in rows: row_to_item(r)                       # every row must validate
    os.makedirs(os.path.join(ROOT, 'data'), exist_ok=True)
    json.dump(rows, open(os.path.join(ROOT, 'data', 'content.json'), 'w', encoding='utf-8'), ensure_ascii=False, indent=1)
    print(len(rows), 'rows ->', 'data/content.json'); print(max(len(r['YT Title']) for r in rows), 'max title length')
