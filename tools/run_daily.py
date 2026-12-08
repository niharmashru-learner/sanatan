"""Sanatan daily runner (GitHub Actions; also runs locally).
  python3 tools/run_daily.py                        # today + tomorrow (IST), from the Google Sheet
  python3 tools/run_daily.py --ids SD-004 --force    # make one video again
The Google Sheet is the source of truth: dates, times, scripts and quiz questions are read from it on every run.
A video is READY only if the MP4 passed every QC check and was uploaded to Drive."""
import os, sys, json, argparse, datetime as dt, traceback
ROOT = os.path.abspath(os.path.join(os.path.dirname(__file__), '..')); sys.path.insert(0, ROOT); sys.path.insert(0, os.path.join(ROOT, 'tools'))
from engine import sanatan, sarvam, gapps, aiimg
import content

IST = dt.timezone(dt.timedelta(hours=5, minutes=30))


def log_event(ev):
    os.makedirs(os.path.join(ROOT, 'data'), exist_ok=True)
    ev['at'] = dt.datetime.now(dt.timezone.utc).isoformat(timespec='seconds')
    with open(os.path.join(ROOT, 'data', 'production_log.jsonl'), 'a', encoding='utf-8') as f: f.write(json.dumps(ev, ensure_ascii=False) + '\n')


def preflight():
    if os.environ.get('GITHUB_ACTIONS') != 'true': return 0
    url = os.environ.get('APPS_SCRIPT_URL', '').strip(); key = os.environ.get('APPS_SCRIPT_KEY', '').strip()
    print('================ PREFLIGHT ================')
    print('APPS_SCRIPT_URL found :', 'YES' if url else 'NO  <-- add repository secret APPS_SCRIPT_URL')
    print('APPS_SCRIPT_KEY found :', 'YES' if key else 'NO  <-- add repository secret APPS_SCRIPT_KEY')
    print('SARVAM_API_KEY found  :', 'YES' if sarvam.enabled() else 'NO  <-- add repository secret SARVAM_API_KEY')
    problem = None
    if not (url and key and sarvam.enabled()): problem = 'Missing secret(s): see lines above.'
    else:
        try: gapps.call('ping', retries=1); print('Apps Script answers   : YES, key accepted')
        except Exception as ex:
            problem = 'API key rejected: APPS_SCRIPT_KEY must equal API_KEY in the Settings tab.' if 'bad key' in str(ex) else str(ex)
            print('Apps Script answers   : NO ->', problem)
    print('===========================================')
    if problem and os.environ.get('GITHUB_STEP_SUMMARY'):
        open(os.environ['GITHUB_STEP_SUMMARY'], 'a').write(f'## ❌ Preflight failed\n{problem}\n')
    return 1 if problem else 0


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument('--date', default=''); ap.add_argument('--ids', default=''); ap.add_argument('--force', action='store_true')
    ap.add_argument('--retries', type=int, default=1)
    a = ap.parse_args()
    if preflight(): return 1
    online = gapps.enabled()
    if online:
        cfg = gapps.call('config').get('settings', {})
        sarvam.configure(cfg.get('SARVAM_MODEL'), cfg.get('SARVAM_SPEAKER'), cfg.get('SARVAM_PACE'))
        aiimg.configure(cfg.get('OPENAI_IMAGE_MODEL'), cfg.get('OPENAI_IMAGE_QUALITY'))
        if cfg.get('CHANNEL_NAME'): sanatan.CHANNEL = cfg['CHANNEL_NAME']
        rows = gapps.call('rows')['rows']
    else:
        rows = content.local_rows(); print('(offline: reading data/content.json)')
    print('pictures:', {'cloudflare': 'Cloudflare ' + aiimg.CF_IMG + ' (free quota)', 'openai': 'OpenAI ' + aiimg.MODEL}.get(aiimg.provider(), 'drawn scenes (no picture secrets set)'))
    print('voice:', sarvam.MODEL, sarvam.SPEAKER, 'pace', sarvam.PACE, '' if sarvam.enabled() else '(preview voice, SARVAM_API_KEY not set)')
    today = dt.datetime.now(IST).date()
    days = [a.date] if a.date else [today.isoformat(), (today + dt.timedelta(days=1)).isoformat()]
    ids = [x.strip() for x in a.ids.split(',') if x.strip()]
    st = lambda r: str(r.get('Status', '')).upper()
    has_video = lambda r: bool(str(r.get('Video File ID', '')).strip())
    if ids: targets = [r for r in rows if r['ID'] in ids]
    else: targets = [r for r in rows if str(r.get('Date')) in days or st(r) == 'RETRY']
    summary, failed = [], 0
    for r in targets:
        sid = r['ID']
        if not a.force and st(r) != 'RETRY' and st(r) in ('READY', 'UPLOADED') and has_video(r):
            summary.append((sid, 'skipped (already ready)')); continue
        try:
            item = content.row_to_item(r); item['seo'] = {'yt_title': r.get('YT Title', ''), 'yt_description': r.get('YT Description', '')}
        except ValueError as ex:
            failed += 1; summary.append((sid, f'BLOCKED: {ex}'))
            if online: gapps.call('status', id=sid, fields={'Status': 'BLOCKED', 'Last Error': f'Sheet content: {ex}'}, event='blocked', detail=str(ex))
            continue
        result, err = None, None
        for attempt in range(1, a.retries + 2):
            try:
                result = sanatan.produce(item)
                if result['status'] == 'COMPLETED': break
                err = '; '.join(c['check'] + ': ' + c['detail'] for c in result['qc']['checks'] if not c['passed'])
            except aiimg.QuotaError as ex:
                err = 'WAIT: ' + str(ex); break
            except Exception as ex:
                err = f'{type(ex).__name__}: {ex}'; traceback.print_exc()
                if 'rejected' in str(ex): break
            log_event(dict(id=sid, event='attempt_failed', attempt=attempt, error=err))
        if result and result['status'] == 'COMPLETED':
            try:
                if online:
                    out = result['out']; links = {}
                    for f in (f'{sid}.mp4', f'{sid}_cover_1080x1920.jpg', f'{sid}_thumb_1280x720.jpg', f'{sid}.srt'):
                        links[f] = gapps.upload(os.path.join(out, f), sid, str(r['Date']))
                    vid = links[f'{sid}.mp4']
                    fields = {'Status': 'READY', 'Video Link': vid['url'], 'Video File ID': vid['id'],
                              'Thumbnail Link': links[f'{sid}_thumb_1280x720.jpg']['url'], 'Cover Link': links[f'{sid}_cover_1080x1920.jpg']['url'],
                              'Subtitles Link': links[f'{sid}.srt']['url'], 'Last Error': '; '.join(sarvam.notes + aiimg.notes[-2:])[:400]}
                    if result.get('voice_text'): fields['Voice Text'] = result['voice_text']
                    gapps.call('status', id=sid, fields=fields, event='ready',
                               detail=f"{result['qc']['duration']}s, QC passed, voice {sarvam.MODEL}/{sarvam.SPEAKER}")
                    try:                     # a YouTube problem never undoes a finished video: it stays READY in Drive
                        yt = gapps.call('youtube', id=sid, retries=1)
                        if yt.get('status'): print(sid, 'YouTube:', yt['status'])
                    except Exception as ex:
                        print(sid, 'YouTube upload skipped:', ex); log_event(dict(id=sid, event='youtube_failed', error=str(ex)))
                summary.append((sid, f"READY {result['qc']['duration']}s")); log_event(dict(id=sid, event='ready', duration=result['qc']['duration'], picture_prompts=aiimg.last_descs[:20], notes=aiimg.notes[-3:]))
                continue
            except Exception as ex:
                err = f'upload failed: {ex}'
        if str(err).startswith('WAIT: '):          # free picture quota used up: not a failure, the next run continues
            summary.append((sid, 'waiting for picture quota')); log_event(dict(id=sid, event='waiting', error=err))
            if online: gapps.call('status', id=sid, fields={'Status': 'PENDING', 'Last Error': str(err)[6:400]}, event='waiting', detail=str(err)[6:300])
            continue
        failed += 1; summary.append((sid, f'FAILED: {str(err)[:200]}'))
        log_event(dict(id=sid, event='failed', error=err))
        if online:
            try: gapps.call('status', id=sid, fields={'Status': 'FAILED', 'Last Error': str(err)[:500]}, event='failed', detail=str(err)[:500])
            except Exception as ex: print('sheet update failed:', ex)
    lines = ['| Video | Result |', '|---|---|'] + [f'| {i} | {x} |' for i, x in summary] or ['nothing due']
    print('\n'.join(lines)); print('Sarvam characters used this run:', sarvam.used_chars[0], '| AI pictures made:', aiimg.made[0])
    for n in aiimg.notes[-5:]: print('OpenAI:', n)
    if os.environ.get('GITHUB_STEP_SUMMARY'):
        open(os.environ['GITHUB_STEP_SUMMARY'], 'a').write('## Sanatan render\n' + '\n'.join(lines) + f'\n\nSarvam characters: {sarvam.used_chars[0]} · OpenAI pictures: {aiimg.made[0]}\n' + ''.join(f'\n- {n}' for n in aiimg.notes[-5:]))
    return 1 if failed else 0


if __name__ == '__main__':
    sys.exit(main())
