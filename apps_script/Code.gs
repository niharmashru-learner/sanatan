/**
 * Sanatan channel: Google Sheet + Drive + YouTube backend, and the mobile app page.
 * Paste into Extensions > Apps Script of the Sanatan sheet (with Index.html).
 * One-time: run setup(), then Deploy > New deployment > Web app (Execute as: Me, Who has access: Anyone).
 */
var CONTENT = 'Content', LOG = 'Log', SETTINGS = 'Settings';
var UI_EDITABLE = ['Date', 'Slot', 'Title', 'Hook', 'Script', 'Seekh', 'Source', 'Thumbnail Text', 'Voice Text',
                   'Q1', 'Q1 Options', 'Q1 Answer', 'Q1 Explain', 'Q2', 'Q2 Options', 'Q2 Answer', 'Q2 Explain',
                   'Q3', 'Q3 Options', 'Q3 Answer', 'Q3 Explain',
                   'YT Title', 'YT Description', 'YT Tags', 'IG Caption', 'IG Hashtags', 'Notes', 'IG Posted', 'Status'];
var PUBLIC_SETTINGS = ['CHANNEL_NAME', 'SARVAM_MODEL', 'SARVAM_SPEAKER', 'SARVAM_PACE'];   // sent to GitHub; never secrets
var UI_STATUSES = ['RETRY', 'UPLOADED', 'READY'];
var WORKFLOW = 'sanatan-render.yml';

/* ---------------- one-time setup ---------------- */
var DEFAULT_SETTINGS = [
  ['APP_PIN', '', 'Set a 4 to 8 digit PIN. Needed to open the app page.'],
  ['CHANNEL_NAME', 'Sanatan Gyaan', 'Shown at the top of every video.'],
  ['SARVAM_SPEAKER', 'Prashant_Narula-Hindi_Reels', 'Sarvam voice id. If Sarvam refuses it, the video uses sunny_hi_reels and the Log says so.'],
  ['SARVAM_MODEL', 'bulbul:v4-flash', 'bulbul:v4-flash (cheaper) or bulbul:v3.'],
  ['SARVAM_PACE', '1.0', 'Speaking speed 0.5 to 2.0. Try 1.1 if videos run long.'],
  ['DRIVE_FOLDER', 'Sanatan Videos', 'Drive folder for finished videos.'],
  ['YT_AUTO_UPLOAD', 'FALSE', 'TRUE = upload each ready video to YouTube, scheduled at its time.'],
  ['YT_MODE', 'scheduled', 'scheduled, private or unlisted.'],
  ['YT_CATEGORY_ID', '27', '27 = Education, 22 = People & Blogs.'],
  ['TIMEZONE', 'Asia/Kolkata', 'Times in the Slot column use this timezone.'],
  ['GITHUB_REPO', '', 'For Generate now: your repo, e.g. yourname/brain-challenge'],
  ['GITHUB_TOKEN', '', 'For Generate now: fine-grained token, this repo only, Actions: Read and write.'],
  ['GITHUB_BRANCH', 'main', 'Branch the workflow runs on.'],
  ['IG_AUTO_POST', 'FALSE', 'TRUE = post each ready video to Instagram at its slot time.'],
  ['IG_TOKEN', '', 'Instagram access token from your Meta app (refreshed automatically).'],
  ['IG_USER_ID', '', 'Filled automatically by connectInstagram().'],
  ['IG_USERNAME', '', 'Filled automatically by connectInstagram().'],
  ['IG_TOKEN_SET_AT', '', 'Filled automatically. Used to refresh the token before it expires.'],
  ['IG_API_VERSION', 'v24.0', 'Instagram Graph API version.']
];
function ensureSettings_() {
  var have = settings_(), sh = sheet_(SETTINGS), rows = sh.getDataRange().getValues().map(function (r) { return String(r[0]).trim(); });
  DEFAULT_SETTINGS.forEach(function (d) { if (rows.indexOf(d[0]) < 0) sh.appendRow([d[0], d[1], d[2]]); });
}
function installTriggers_() {
  var want = { igTick: true, igRefreshToken: true }, have = {};
  ScriptApp.getProjectTriggers().forEach(function (t) { have[t.getHandlerFunction()] = true; });
  if (!have.igTick) ScriptApp.newTrigger('igTick').timeBased().everyMinutes(15).create();
  if (!have.igRefreshToken) ScriptApp.newTrigger('igRefreshToken').timeBased().everyDays(1).atHour(4).create();
}
function setup() {
  ensureSettings_(); installTriggers_();
  var s = settings_();
  if (!s.API_KEY) setSetting_('API_KEY', Utilities.getUuid().replace(/-/g, '') + Utilities.getUuid().replace(/-/g, '').slice(0, 8));
  rootFolder_(); ensureTz_();
  log_('', 'setup', 'API key ready, Drive folder ready, timezone ' + tz_());
  return 'Setup done. Copy API_KEY from the Settings tab into GitHub secret APPS_SCRIPT_KEY. Set APP_PIN too.';
}

/* ---------------- helpers ---------------- */
function ss_() { return SpreadsheetApp.getActiveSpreadsheet(); }
function sheet_(n) { var sh = ss_().getSheetByName(n); if (!sh) throw new Error('Missing tab: ' + n); return sh; }
function settings_() {
  var v = sheet_(SETTINGS).getDataRange().getValues(), o = {};
  for (var i = 1; i < v.length; i++) if (v[i][0]) o[String(v[i][0]).trim()] = String(v[i][1]).trim();
  return o;
}
function setSetting_(key, value) {
  var sh = sheet_(SETTINGS), v = sh.getDataRange().getValues();
  for (var i = 1; i < v.length; i++) if (String(v[i][0]).trim() === key) { sh.getRange(i + 1, 2).setNumberFormat('@').setValue(value); return; }
  sh.appendRow([key, value, '']);
}
function tz_() { return settings_().TIMEZONE || 'Asia/Kolkata'; }
function ensureTz_() {
  var tz = tz_(), ss = ss_();
  if (ss.getSpreadsheetTimeZone() !== tz) { ss.setSpreadsheetTimeZone(tz); log_('', 'timezone', 'Sheet timezone set to ' + tz); }
}
function norm_(h, v) {
  if (v instanceof Date) {
    if (h === 'Date') return Utilities.formatDate(v, tz_(), 'yyyy-MM-dd');
    if (h === 'Slot') return Utilities.formatDate(v, tz_(), 'HH:mm');
    return Utilities.formatDate(v, tz_(), "yyyy-MM-dd'T'HH:mm:ssXXX");
  }
  return v;
}
function table_() {
  var sh = sheet_(CONTENT), v = sh.getDataRange().getValues(), head = v[0].map(String);
  var rows = [];
  for (var r = 1; r < v.length; r++) {
    if (!v[r][0]) continue;
    var o = { _row: r + 1 };
    for (var c = 0; c < head.length; c++) o[head[c]] = norm_(head[c], v[r][c]);
    rows.push(o);
  }
  return { sh: sh, head: head, rows: rows };
}
function find_(id) {
  var t = table_();
  for (var i = 0; i < t.rows.length; i++) if (String(t.rows[i].ID) === String(id)) return { t: t, row: t.rows[i] };
  throw new Error('Unknown ID ' + id);
}
function setFields_(id, fields) {
  var f = find_(id), t = f.t;
  Object.keys(fields).forEach(function (k) {
    var c = t.head.indexOf(k);
    if (c < 0) throw new Error('Unknown column ' + k);
    t.sh.getRange(f.row._row, c + 1).setValue(fields[k]);
  });
  var u = t.head.indexOf('Updated At');
  if (u >= 0) t.sh.getRange(f.row._row, u + 1).setNumberFormat('@').setValue(Utilities.formatDate(new Date(), tz_(), 'yyyy-MM-dd HH:mm'));
}
function log_(id, event, detail) {
  try { sheet_(LOG).appendRow([Utilities.formatDate(new Date(), tz_(), 'yyyy-MM-dd HH:mm:ss'), id || '', event, String(detail || '').slice(0, 2000)]); } catch (e) {}
}
function json_(o) { return ContentService.createTextOutput(JSON.stringify(o)).setMimeType(ContentService.MimeType.JSON); }
function rootFolder_() {
  var name = settings_().DRIVE_FOLDER || 'Sanatan Videos', it = DriveApp.getFoldersByName(name);
  return it.hasNext() ? it.next() : DriveApp.createFolder(name);
}
function subFolder_(parent, name) {
  var it = parent.getFoldersByName(name);
  return it.hasNext() ? it.next() : parent.createFolder(name);
}
function checkKey_(k) { var s = settings_(); return s.API_KEY && k === s.API_KEY; }

/* ---------------- web entry points ---------------- */
function doGet(e) {
  var p = (e && e.parameter) || {};
  if (p.api) {
    if (!checkKey_(p.key)) return json_({ ok: false, error: 'bad key' });
    try { return json_(api_(p.api, p)); } catch (err) { log_(p.id, 'api_error', err); return json_({ ok: false, error: String(err) }); }
  }
  return HtmlService.createHtmlOutputFromFile('Index').setTitle(settings_().CHANNEL_NAME || 'Sanatan')
    .addMetaTag('viewport', 'width=device-width, initial-scale=1, viewport-fit=cover')
    .setXFrameOptionsMode(HtmlService.XFrameOptionsMode.ALLOWALL);
}
function doPost(e) {
  var b;
  try { b = JSON.parse(e.postData.contents); } catch (err) { return json_({ ok: false, error: 'bad json' }); }
  if (!checkKey_(b.key)) return json_({ ok: false, error: 'bad key' });
  var lock = LockService.getScriptLock(); lock.waitLock(30000);
  try { return json_(api_(b.action, b)); }
  catch (err) { log_(b.id, 'api_error', err); return json_({ ok: false, error: String(err) }); }
  finally { lock.releaseLock(); }
}

/* ---------------- API used by GitHub ---------------- */
function api_(action, b) {
  switch (action) {
    case 'ping': return { ok: true, time: new Date().toISOString() };
    case 'config': var st = settings_(), o = {}; PUBLIC_SETTINGS.forEach(function (k) { o[k] = st[k] || ''; }); return { ok: true, settings: o };
    case 'rows': return { ok: true, rows: table_().rows.filter(function (r) { return !b.date || r.Date === b.date; }) };
    case 'retries': return { ok: true, ids: table_().rows.filter(function (r) { return String(r.Status).toUpperCase() === 'RETRY'; }).map(function (r) { return r.ID; }) };
    case 'upload': return upload_(b);
    case 'status': setFields_(b.id, b.fields || {}); if (b.event) log_(b.id, b.event, b.detail); return { ok: true };
    case 'youtube': return youtube_(b.id, false);
    case 'log': log_(b.id, b.event, b.detail); return { ok: true };
  }
  throw new Error('unknown action ' + action);
}

function upload_(b) {
  if (!b.name || !b.data || !b.date) throw new Error('upload needs name, date, data');
  var folder = subFolder_(rootFolder_(), b.date);
  var old = folder.getFilesByName(b.name);
  while (old.hasNext()) old.next().setTrashed(true);            // regenerated video replaces the old file
  var blob = Utilities.newBlob(Utilities.base64Decode(b.data), b.mime || 'application/octet-stream', b.name);
  var file = folder.createFile(blob);
  return { ok: true, id: file.getId(), url: file.getUrl(), download: 'https://drive.google.com/uc?export=download&id=' + file.getId(), size: file.getSize() };
}

/* Publish time always comes from the Date + Slot columns, so editing them in the Sheet or app reschedules. */
function publishTime_(r) {
  if (!/^\d{4}-\d{2}-\d{2}$/.test(String(r.Date)) || !/^\d{1,2}:\d{2}$/.test(String(r.Slot))) return null;
  return Utilities.parseDate(r.Date + ' ' + r.Slot, tz_(), 'yyyy-MM-dd HH:mm');
}
function syncPublishAt_(id) {
  var r = find_(id).row, w = publishTime_(r);
  if (w) setFields_(id, { 'Publish At': Utilities.formatDate(w, tz_(), "yyyy-MM-dd'T'HH:mm:ssXXX") });
}
/* Runs automatically when you edit the Sheet by hand: keeps Publish At in step with Date/Slot. */
function onEdit(e) {
  try {
    var sh = e.range.getSheet(); if (sh.getName() !== CONTENT || e.range.getRow() < 2) return;
    var head = sh.getRange(1, 1, 1, sh.getLastColumn()).getValues()[0].map(String);
    var col = head[e.range.getColumn() - 1];
    var id = sh.getRange(e.range.getRow(), 1).getValue(); if (!id) return;
    if (col === 'Date' || col === 'Slot') { syncPublishAt_(id); return; }
    if (CONTENT_COLS.indexOf(col) >= 0) markChanged_(id);
  } catch (err) {}
}

/* Changing a script after its video exists: the app shows "Script changed - generate again". */
var CONTENT_COLS = ['Title', 'Hook', 'Script', 'Seekh', 'Source', 'Voice Text', 'Q1', 'Q1 Options', 'Q1 Answer', 'Q1 Explain',
                    'Q2', 'Q2 Options', 'Q2 Answer', 'Q2 Explain', 'Q3', 'Q3 Options', 'Q3 Answer', 'Q3 Explain'];
function markChanged_(id) {
  var r = find_(id).row;
  if (String(r['Video File ID'] || '').trim() && !r['YouTube ID'] && String(r.Status) === 'READY')
    setFields_(id, { Notes: 'Script changed after the video was made: tap Generate again.' });
}

/* ---------------- YouTube (optional) ---------------- */
function youtube_(id, manual) {
  var s = settings_(), r = find_(id).row;
  if (!manual && String(s.YT_AUTO_UPLOAD).toUpperCase() !== 'TRUE') return { ok: true, skipped: 'YT_AUTO_UPLOAD is off' };
  if (r['YouTube ID']) return { ok: true, skipped: 'already uploaded', youtubeId: r['YouTube ID'] };   // never upload twice
  if (!r['Video File ID']) throw new Error('no video file yet');
  var mode = (s.YT_MODE || 'scheduled').toLowerCase();
  var status = { selfDeclaredMadeForKids: false, embeddable: true };
  var when = publishTime_(r);
  if (mode === 'scheduled' && when && when.getTime() > Date.now() + 10 * 60 * 1000) {
    status.privacyStatus = 'private'; status.publishAt = when.toISOString();
  } else {
    status.privacyStatus = (mode === 'scheduled') ? 'public' : mode;
  }
  if (/^TEST/i.test(String(r.ID))) status = { selfDeclaredMadeForKids: false, embeddable: true, privacyStatus: 'private' };   // test videos never go public
  var tags = String(r['YT Tags'] || '').split(',').map(function (x) { return x.trim(); }).filter(String);
  var total = 0; tags = tags.filter(function (x) { total += x.length + 3; return total < 480; });
  var resource = {
    snippet: { title: String(r['YT Title']).slice(0, 100), description: String(r['YT Description']).slice(0, 4900),
               tags: tags, categoryId: s.YT_CATEGORY_ID || '27' },
    status: status
  };
  try {
    var v = YouTube.Videos.insert(resource, 'snippet,status', DriveApp.getFileById(r['Video File ID']).getBlob());
    var label = status.publishAt ? 'SCHEDULED ' + Utilities.formatDate(when, tz_(), 'dd MMM HH:mm') : status.privacyStatus.toUpperCase();
    setFields_(id, { 'YouTube ID': v.id, 'YouTube Status': label });
    log_(id, 'youtube', label + ' https://youtu.be/' + v.id);
    return { ok: true, youtubeId: v.id, status: label };
  } catch (err) {
    setFields_(id, { 'YouTube Status': 'ERROR' }); log_(id, 'youtube_error', err);
    return { ok: false, error: String(err) };
  }
}

/* ---------------- Instagram (optional) ---------------- */
function igUrl_(path) { var s = settings_(); return 'https://graph.instagram.com/' + (s.IG_API_VERSION || 'v24.0') + path; }
function igCall_(method, path, params) {
  var s = settings_();
  if (!s.IG_TOKEN) throw new Error('Add IG_TOKEN in the Settings tab first.');
  var q = Object.keys(params || {}).map(function (k) { return encodeURIComponent(k) + '=' + encodeURIComponent(params[k]); }).join('&');
  var res = UrlFetchApp.fetch(igUrl_(path) + (method === 'get' && q ? '?' + q : ''), {
    method: method, muteHttpExceptions: true, headers: { Authorization: 'Bearer ' + s.IG_TOKEN },
    payload: method === 'post' ? q : undefined, contentType: method === 'post' ? 'application/x-www-form-urlencoded' : undefined });
  var body = {}; try { body = JSON.parse(res.getContentText()); } catch (e) {}
  if (res.getResponseCode() >= 300 || body.error) throw new Error('Instagram: ' + ((body.error && body.error.message) || res.getContentText().slice(0, 200)));
  return body;
}
/** Run once after pasting IG_TOKEN into Settings. */
function connectInstagram() {
  var me = igCall_('get', '/me', { fields: 'user_id,username' });
  setSetting_('IG_USER_ID', String(me.user_id || me.id)); setSetting_('IG_USERNAME', me.username || '');
  setSetting_('IG_TOKEN_SET_AT', Utilities.formatDate(new Date(), tz_(), 'yyyy-MM-dd'));
  installTriggers_(); log_('', 'instagram_connected', '@' + me.username);
  return 'Connected to @' + me.username + '. Now set IG_AUTO_POST to TRUE.';
}
/** Daily: long-lived tokens last 60 days; refresh every 20 days. */
function igRefreshToken() {
  var s = settings_(); if (!s.IG_TOKEN) return 'no token';
  var set = s.IG_TOKEN_SET_AT ? Utilities.parseDate(s.IG_TOKEN_SET_AT, tz_(), 'yyyy-MM-dd') : new Date(0);
  if (Date.now() - set.getTime() < 20 * 86400000) return 'fresh';
  var res = UrlFetchApp.fetch('https://graph.instagram.com/refresh_access_token?grant_type=ig_refresh_token&access_token=' + encodeURIComponent(s.IG_TOKEN), { muteHttpExceptions: true });
  var b = {}; try { b = JSON.parse(res.getContentText()); } catch (e) {}
  if (!b.access_token) { log_('', 'instagram_token_error', res.getContentText().slice(0, 300)); return 'error'; }
  setSetting_('IG_TOKEN', b.access_token); setSetting_('IG_TOKEN_SET_AT', Utilities.formatDate(new Date(), tz_(), 'yyyy-MM-dd'));
  log_('', 'instagram_token_refreshed', 'valid for about ' + Math.round((b.expires_in || 0) / 86400) + ' days'); return 'refreshed';
}
function share_(fileId, on) {
  var f = DriveApp.getFileById(fileId);
  if (on) f.setSharing(DriveApp.Access.ANYONE_WITH_LINK, DriveApp.Permission.VIEW);
  else f.setSharing(DriveApp.Access.PRIVATE, DriveApp.Permission.NONE);
}
/** Post one video. Waits for Instagram to process it (up to ~4 min), then publishes. */
function igPost_(id) {
  var s = settings_(), r = find_(id).row, props = PropertiesService.getScriptProperties();
  if (String(r['IG Posted']).toUpperCase() === 'TRUE') return { ok: true, skipped: 'already posted' };
  if (!String(r['Video File ID'] || '').trim()) throw new Error('no video file yet');
  if (!s.IG_USER_ID) throw new Error('Run connectInstagram() first.');
  var fid = r['Video File ID'], key = 'igc_' + id, container = props.getProperty(key);
  share_(fid, true);
  try {
    if (!container) {
      var caption = String(r['IG Caption'] || '').slice(0, 2150);
      container = igCall_('post', '/' + s.IG_USER_ID + '/media', { media_type: 'REELS', share_to_feed: 'true', caption: caption,
        video_url: 'https://drive.google.com/uc?export=download&id=' + fid }).id;
      props.setProperty(key, container); log_(id, 'instagram_uploading', 'container ' + container);
    }
    var status = 'IN_PROGRESS';
    for (var i = 0; i < 16 && status === 'IN_PROGRESS'; i++) {
      Utilities.sleep(i ? 15000 : 5000);
      status = igCall_('get', '/' + container, { fields: 'status_code' }).status_code;
    }
    if (status === 'IN_PROGRESS') return { ok: true, pending: true };          // next tick continues with the same container
    if (status !== 'FINISHED') { props.deleteProperty(key); throw new Error('Instagram could not process the video (' + status + ')'); }
    var media = igCall_('post', '/' + s.IG_USER_ID + '/media_publish', { creation_id: container });
    props.deleteProperty(key); props.setProperty('igm_' + id, media.id);
    setFields_(id, { 'IG Posted': true, Status: 'UPLOADED', 'Last Error': '' });
    log_(id, 'instagram_posted', 'media ' + media.id);
    share_(fid, false);
    return { ok: true, mediaId: media.id };
  } catch (err) {
    share_(fid, false);
    var n = Number(props.getProperty('igfail_' + id) || 0) + 1; props.setProperty('igfail_' + id, String(n));
    setFields_(id, { 'Last Error': String(err.message || err).slice(0, 300) }); log_(id, 'instagram_error', 'attempt ' + n + ': ' + err);
    throw err;
  }
}
/** Every 15 min (time trigger): post today's videos whose slot time has arrived. */
function igTick() {
  var s = settings_(); if (String(s.IG_AUTO_POST).toUpperCase() !== 'TRUE' || !s.IG_TOKEN) return 'off';
  var lock = LockService.getScriptLock(); if (!lock.tryLock(1000)) return 'busy';
  try {
    var today = Utilities.formatDate(new Date(), tz_(), 'yyyy-MM-dd'), props = PropertiesService.getScriptProperties(), done = [];
    table_().rows.forEach(function (r) {
      if (r.Date !== today || String(r['IG Posted']).toUpperCase() === 'TRUE' || /^TEST/i.test(String(r.ID))) return;
      if (!String(r['Video File ID'] || '').trim()) return;
      var when = publishTime_(r); if (!when) return;
      var late = Date.now() - when.getTime();
      if (late < 0 || late > 6 * 3600000) return;                            // only from slot time up to 6 h after
      if (Number(props.getProperty('igfail_' + r.ID) || 0) >= 3) return;     // stop after 3 failures (shown in Issues)
      try { done.push(r.ID + ':' + JSON.stringify(igPost_(r.ID))); } catch (e) { done.push(r.ID + ':error'); }
    });
    return done.join(', ') || 'nothing due';
  } finally { lock.releaseLock(); }
}

/* ---------------- functions called by the app page (google.script.run) ---------------- */
function checkPin_(pin) {
  var p = settings_().APP_PIN;
  if (!p) throw new Error('Set APP_PIN in the Settings tab first.');
  if (String(pin) !== p) throw new Error('Wrong PIN');
}
function uiLogin(pin) { checkPin_(pin); return true; }
function uiData(pin) {
  checkPin_(pin); ensureTz_();
  var s = settings_();
  var keep = ['ID', 'Date', 'Day', 'Slot', 'Type', 'Title', 'Hook', 'Script', 'Seekh', 'Q1', 'Q1 Options', 'Q1 Answer', 'Q1 Explain',
              'Q2', 'Q2 Options', 'Q2 Answer', 'Q2 Explain', 'Q3', 'Q3 Options', 'Q3 Answer', 'Q3 Explain', 'Source',
              'Thumbnail Text', 'YT Title', 'YT Description', 'YT Tags', 'IG Caption', 'IG Hashtags', 'Voice Text', 'Status',
              'Video Link', 'Video File ID', 'Thumbnail Link', 'Cover Link', 'YouTube ID', 'YouTube Status', 'IG Posted',
              'Last Error', 'Updated At', 'Notes'];
  var rows = table_().rows.map(function (r) { var o = {}; keep.forEach(function (k) { o[k] = r[k] === undefined ? '' : r[k]; }); return o; });
  var logv = sheet_(LOG).getDataRange().getValues().slice(1).slice(-40).reverse();
  return { channel: s.CHANNEL_NAME || 'Sanatan Gyaan', rows: rows, today: Utilities.formatDate(new Date(), tz_(), 'yyyy-MM-dd'), ytAuto: String(s.YT_AUTO_UPLOAD).toUpperCase() === 'TRUE',
           igAuto: String(s.IG_AUTO_POST).toUpperCase() === 'TRUE' && !!s.IG_USER_ID, igUser: s.IG_USERNAME || '',
           log: logv.map(function (l) { return { time: String(l[0]), id: l[1], event: l[2], detail: l[3] }; }) };
}
function uiSave(pin, id, fields) {
  checkPin_(pin);
  var clean = {};
  Object.keys(fields || {}).forEach(function (k) {
    if (UI_EDITABLE.indexOf(k) < 0) throw new Error('Field not editable from the app: ' + k);
    if (k === 'Status' && UI_STATUSES.indexOf(String(fields[k])) < 0) throw new Error('Status can only be set to ' + UI_STATUSES.join(', '));
    if (k === 'Date' && !/^\d{4}-\d{2}-\d{2}$/.test(String(fields[k]))) throw new Error('Date must look like 2026-12-04');
    if (k === 'Slot' && !/^([01]?\d|2[0-3]):[0-5]\d$/.test(String(fields[k]))) throw new Error('Time must look like 08:30');
    if (/^Q\d Answer$/.test(k) && !/^[ABCD]$/.test(String(fields[k]).trim().toUpperCase())) throw new Error(k + ' must be A, B, C or D');
    if (/^Q\d Options$/.test(k) && String(fields[k]).split('|').filter(function (x) { return x.trim(); }).length !== 4) throw new Error(k + ': write 4 options separated by |');
    clean[k] = fields[k];
  });
  setFields_(id, clean);
  if ('Date' in clean || 'Slot' in clean) syncPublishAt_(id);
  if (Object.keys(clean).some(function (k) { return CONTENT_COLS.indexOf(k) >= 0; })) markChanged_(id);
  log_(id, 'edited_in_app', Object.keys(clean).join(', '));
  return true;
}
function uiYoutube(pin, id) { checkPin_(pin); return youtube_(id, true); }
function uiInstagram(pin, id) {
  checkPin_(pin);
  PropertiesService.getScriptProperties().deleteProperty('igfail_' + id);
  return igPost_(id);
}

/* ---------------- "Generate now": start the GitHub render immediately ---------------- */
function gh_(method, path, body) {
  var s = settings_();
  if (!s.GITHUB_REPO || !s.GITHUB_TOKEN) throw new Error('Add GITHUB_REPO and GITHUB_TOKEN in the Settings tab first.');
  var opt = { method: method, muteHttpExceptions: true,
    headers: { Authorization: 'Bearer ' + s.GITHUB_TOKEN, Accept: 'application/vnd.github+json', 'X-GitHub-Api-Version': '2022-11-28' } };
  if (body) { opt.contentType = 'application/json'; opt.payload = JSON.stringify(body); }
  var res = UrlFetchApp.fetch('https://api.github.com/repos/' + s.GITHUB_REPO + path, opt);
  return { code: res.getResponseCode(), text: res.getContentText() };
}
function dispatch_(inputs) {
  var r = gh_('post', '/actions/workflows/' + WORKFLOW + '/dispatches', { ref: settings_().GITHUB_BRANCH || 'main', inputs: inputs });
  if (r.code !== 204) throw new Error('GitHub refused (' + r.code + '): ' + r.text.slice(0, 200));
}
function recentlyQueued_(r) {
  if (String(r.Status) !== 'QUEUED') return false;
  var t = Number(PropertiesService.getScriptProperties().getProperty('queued_' + r.ID) || 0);
  return Date.now() - t < 20 * 60 * 1000;                      // a render normally finishes within 20 min
}
function markQueued_(id) {
  PropertiesService.getScriptProperties().setProperty('queued_' + id, String(Date.now()));
  setFields_(id, { Status: 'QUEUED', 'Last Error': '' });
}
function uiGenerate(pin, id) {
  checkPin_(pin);
  var r = find_(id).row;
  if (recentlyQueued_(r)) throw new Error('Already generating ' + id + '. Wait a few minutes, then refresh.');
  dispatch_({ ids: String(id), force: true });
  markQueued_(id); log_(id, 'generate_now', 'started from app');
  return { ok: true };
}
/* ---------------- Queue manager ---------------- */
function uiQueue(pin) {
  checkPin_(pin);
  var props = PropertiesService.getScriptProperties(), now = Date.now();
  var items = table_().rows.filter(function (r) { return /QUEUED|RETRY/.test(String(r.Status)); }).map(function (r) {
    var t = Number(props.getProperty('queued_' + r.ID) || 0);
    return { ID: r.ID, Date: r.Date, Slot: r.Slot, Title: r['YT Title'], Status: r.Status,
             minutes: t ? Math.round((now - t) / 60000) : null };
  });
  var runs = null, ghError = null;
  try {
    var r = gh_('get', '/actions/workflows/' + WORKFLOW + '/runs?per_page=12');
    if (r.code !== 200) throw new Error('GitHub ' + r.code + ': ' + r.text.slice(0, 150));
    runs = JSON.parse(r.text).workflow_runs.map(function (x) {
      return { id: x.id, number: x.run_number, title: x.display_title, event: x.event, status: x.status,
               conclusion: x.conclusion, created: x.created_at, updated: x.updated_at, url: x.html_url };
    });
  } catch (err) { ghError = String(err.message || err); }
  var active = (runs || []).some(function (x) { return x.status !== 'completed'; });
  items.forEach(function (it) { it.stuck = it.Status === 'QUEUED' && !active && (it.minutes === null || it.minutes >= 20); });
  return { items: items, runs: runs, ghError: ghError, active: active };
}
function uiCancelRun(pin, runId) {
  checkPin_(pin);
  var r = gh_('post', '/actions/runs/' + Number(runId) + '/cancel');
  if (r.code !== 202) throw new Error('Could not cancel (' + r.code + '): ' + r.text.slice(0, 150));
  log_('', 'run_cancelled', 'GitHub run ' + runId); return true;
}
function uiClearQueued(pin, id) {
  checkPin_(pin);
  var r = find_(id).row;
  if (!/QUEUED|RETRY/.test(String(r.Status))) return false;
  PropertiesService.getScriptProperties().deleteProperty('queued_' + id);
  setFields_(id, { Status: String(r['Video File ID'] || '').trim() ? 'READY' : 'PENDING' });
  log_(id, 'queue_cleared', 'removed from queue in app'); return true;
}
function uiClearStuck(pin) {
  var q = uiQueue(pin), n = 0;
  q.items.forEach(function (it) { if (it.stuck) { uiClearQueued(pin, it.ID); n++; } });
  return n;
}

function uiGenerateDay(pin, date) {
  checkPin_(pin);
  if (!/^\d{4}-\d{2}-\d{2}$/.test(String(date))) throw new Error('Bad date');
  var rows = table_().rows.filter(function (r) { return r.Date === date; });
  if (!rows.length) throw new Error('Nothing scheduled on ' + date);
  var todo = rows.filter(function (r) {
    var done = ['READY', 'UPLOADED'].indexOf(String(r.Status)) >= 0 && String(r['Video File ID'] || '').trim();
    return !done && !recentlyQueued_(r);
  });
  if (!todo.length) return { ok: true, skipped: 'All videos for this day are already ready.' };
  dispatch_({ ids: todo.map(function (r) { return r.ID; }).join(','), force: true });
  todo.forEach(function (r) { markQueued_(r.ID); });
  log_('', 'generate_day', date + ': ' + todo.map(function (r) { return r.ID; }).join(', '));
  return { ok: true, count: todo.length };
}
