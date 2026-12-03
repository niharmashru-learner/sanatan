"""Builds the Google Sheet to import: data/Sanatan_Google_Sheet.xlsx (tabs Content, Log, Settings, How to)."""
import os, sys, json
from openpyxl import Workbook
from openpyxl.styles import Font, PatternFill, Alignment, Border, Side
from openpyxl.worksheet.datavalidation import DataValidation
from openpyxl.comments import Comment
ROOT = os.path.abspath(os.path.join(os.path.dirname(__file__), '..')); sys.path.insert(0, os.path.join(ROOT, 'tools'))
import content as C

rows = [C.item_to_row(i) for i in C.bank_items()]
wb = Workbook(); ws = wb.active; ws.title = 'Content'
HEAD = Font(name='Arial', bold=True, color='FFFFFF'); BODY = Font(name='Arial', size=10)
FILL_H = PatternFill('solid', fgColor='5A1E2E'); FILL_EDIT = PatternFill('solid', fgColor='FFF6E0'); FILL_AUTO = PatternFill('solid', fgColor='EEEEF2')
EDIT = {'Date', 'Slot', 'Type', 'Title', 'Hook', 'Script', 'Seekh', 'Source', 'Icon', 'Thumbnail Text', 'Notes'} | {f'Q{n}{s}' for n in (1, 2, 3) for s in ('', ' Options', ' Answer', ' Explain')}
AUTO = {'Day', 'Publish At', 'Voice Text', 'Status', 'Video Link', 'Video File ID', 'Thumbnail Link', 'Cover Link', 'Subtitles Link',
        'YouTube ID', 'YouTube Status', 'Last Error', 'Updated At'}
WIDTH = {'ID': 9, 'Date': 12, 'Day': 6, 'Slot': 7, 'Publish At': 22, 'Type': 8, 'Title': 26, 'Hook': 40, 'Script': 70, 'Seekh': 44,
         'Source': 36, 'Voice Text': 30, 'YT Description': 44, 'IG Caption': 44, 'YT Title': 44}
NOTES = {
    'Date': 'YYYY-MM-DD. Change it to move the video to another day.',
    'Slot': 'Time in India (HH:MM). YouTube publishes at this time. Change freely.',
    'Type': 'Katha (morning story), Seekh (prasang + life lesson) or Quiz (3 questions).',
    'Script': 'One sentence per line (Alt+Enter for a new line). {Curly brackets} show a word big in gold. Roman Hinglish.',
    'Hook': 'First line of the video. Make people stop scrolling.',
    'Q1 Options': '4 options separated by |   e.g.  12 | 16 | 18 | 24',
    'Q1 Answer': 'Letter of the correct option: A, B, C or D.',
    'Q1 Explain': 'One or two sentences, one per line. {Curly brackets} highlight a word.',
    'Icon': 'Picture in the middle: diya, flame, lotus, sun, star, wave, mountain, arrow, mandala.',
    'Voice Text': 'Filled automatically: the Hindi (Devanagari) text the voice reads. Fix a pronunciation here if needed; keep one line per sentence.',
    'Status': 'PENDING, QUEUED, READY, UPLOADED, FAILED, BLOCKED. Type RETRY to make the video again on the next run.',
    'Source': 'Granth reference shown at the end of every video.',
}
for c, h in enumerate(C.COLUMNS, 1):
    cell = ws.cell(1, c, h); cell.font = HEAD; cell.fill = FILL_H; cell.alignment = Alignment(vertical='center', wrap_text=True)
    if h in NOTES: cell.comment = Comment(NOTES[h], 'Setup')
    ws.column_dimensions[cell.column_letter].width = WIDTH.get(h, 16)
for r, row in enumerate(rows, 2):
    for c, h in enumerate(C.COLUMNS, 1):
        cell = ws.cell(r, c, row[h]); cell.font = BODY; cell.number_format = '@'
        cell.alignment = Alignment(vertical='top', wrap_text=h in ('Script', 'Hook', 'Seekh', 'YT Description', 'IG Caption') or h.endswith('Explain'))
        if h in EDIT: cell.fill = FILL_EDIT
        elif h in AUTO: cell.fill = FILL_AUTO
    ws.row_dimensions[r].height = 120
ws.freeze_panes = 'C2'; ws.auto_filter.ref = f'A1:{ws.cell(1, len(C.COLUMNS)).column_letter}{len(rows) + 1}'
col = lambda name: ws.cell(1, C.COLUMNS.index(name) + 1).column_letter
dv = DataValidation(type='list', formula1='"Katha,Seekh,Quiz"', allow_blank=False); ws.add_data_validation(dv); dv.add(f'{col("Type")}2:{col("Type")}500')
dv2 = DataValidation(type='list', formula1='"' + ','.join(C.ICONS) + '"', allow_blank=True); ws.add_data_validation(dv2); dv2.add(f'{col("Icon")}2:{col("Icon")}500')
for n in (1, 2, 3):
    dv3 = DataValidation(type='list', formula1='"A,B,C,D"', allow_blank=True); ws.add_data_validation(dv3); dv3.add(f'{col(f"Q{n} Answer")}2:{col(f"Q{n} Answer")}500')

lg = wb.create_sheet('Log'); lg.append(['Time', 'ID', 'Event', 'Detail'])
for c in lg[1]: c.font = HEAD; c.fill = FILL_H
for k, w in zip('ABCD', (20, 10, 22, 90)): lg.column_dimensions[k].width = w

st = wb.create_sheet('Settings'); st.append(['Key', 'Value', 'What it does'])
for c in st[1]: c.font = HEAD; c.fill = FILL_H
SET = [('API_KEY', '', 'Filled by setup(). Copy it into the GitHub secret APPS_SCRIPT_KEY.'),
       ('APP_PIN', '', 'Choose a 4 to 8 digit PIN for the mobile app page.'),
       ('CHANNEL_NAME', 'Sanatan Gyaan', 'Shown at the top of every video.'),
       ('SARVAM_SPEAKER', 'Prashant_Narula-Hindi_Reels', 'Voice id. If Sarvam refuses it, sunny_hi_reels is used and the Log says so.'),
       ('SARVAM_MODEL', 'bulbul:v4-flash', 'bulbul:v4-flash (cheaper) or bulbul:v3.'),
       ('SARVAM_PACE', '1.0', 'Speaking speed 0.5 to 2.0.'),
       ('DRIVE_FOLDER', 'Sanatan Videos', 'Drive folder for finished videos.'),
       ('TIMEZONE', 'Asia/Kolkata', 'Times in the Slot column use this timezone.'),
       ('YT_AUTO_UPLOAD', 'FALSE', 'TRUE = upload each ready video to YouTube, scheduled at its time.'),
       ('YT_MODE', 'scheduled', 'scheduled, private or unlisted.'),
       ('YT_CATEGORY_ID', '27', '27 = Education, 22 = People & Blogs.'),
       ('GITHUB_REPO', '', 'For Generate now: yourname/sanatan-shorts'),
       ('GITHUB_TOKEN', '', 'Fine-grained token for this repo only, Actions: Read and write. Never paste it in chat.'),
       ('GITHUB_BRANCH', 'main', 'Branch the workflow runs on.'),
       ('IG_AUTO_POST', 'FALSE', 'TRUE = post to Instagram at the slot time (after connectInstagram).'),
       ('IG_TOKEN', '', 'Instagram token (optional).'), ('IG_USER_ID', '', 'Filled automatically.'), ('IG_USERNAME', '', 'Filled automatically.'),
       ('IG_TOKEN_SET_AT', '', 'Filled automatically.'), ('IG_API_VERSION', 'v24.0', 'Instagram Graph API version.')]
for k, v, d in SET:
    st.append([k, v, d])
for r in st.iter_rows(min_row=2):
    r[1].number_format = '@'
    for c in r: c.font = BODY
for k, w in zip('ABC', (18, 34, 90)): st.column_dimensions[k].width = w

how = wb.create_sheet('How to')
for line in ['Roz ka kaam', '1. App kholo (Apps Script web app link), PIN daalo.', '2. Aaj ke video download karo, caption copy karo, Instagram par post karo.',
             '3. YouTube auto upload chalu ho to woh khud schedule ho jaata hai.', '',
             'Content badalna', 'Content tab mein peeli cells badal sakte ho: Date, Slot (time), Title, Hook, Script, Seekh, Quiz ke sawal.',
             'Script: har line ek vakya. {Bracket} wala shabd video mein bada aur sunehra dikhta hai.',
             'Video ban chuka ho aur script badli: app mein "Make it again" dabao, ya Status mein RETRY likho.',
             'Naye din jodne ke liye: neeche nayi row, naya ID (SD-061...), Type, Date, Slot aur content bharo.', '',
             'Grey cells system bharta hai. Inhe mat badlo.']:
    how.append([line])
how.column_dimensions['A'].width = 120
for r in how.iter_rows():
    for c in r: c.font = Font(name='Arial', size=11, bold=c.value in ('Roz ka kaam', 'Content badalna'))
out = os.path.join(ROOT, 'data', 'Sanatan_Google_Sheet.xlsx'); wb.save(out); print('saved', out, len(rows), 'rows')
