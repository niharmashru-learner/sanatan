# Sanatan channel: setup (ek baar, ~30 minute)

Yeh bilkul Brain Challenge jaisa hi hai: Google Sheet mein content, GitHub video banata hai, Google Drive mein save hota hai, app se download karte ho.
Farak sirf itna: awaaz **Sarvam AI** se aati hai (Hinglish), aur har din 3 video: subah **Katha**, dopahar **Jeevan ki Seekh**, shaam **Gyaan Quiz** (3 sawal).

> Secrets (API keys, tokens) kabhi chat mein ya repo ki files mein mat daalna. Sirf GitHub Secrets ya Sheet ke Settings tab mein.

## Step 1: Nayi GitHub repo
1. github.com → New repository → naam: `sanatan-shorts` → **Private** rakho (achha hai) → Create.
2. Is zip ki saari files upload karo (Add file → Upload files), folder `.github/workflows` samet.
   - `.github` folder chhupa (hidden) hota hai. Agar upload na ho to GitHub par **Add file → Create new file** mein naam likho
     `.github/workflows/sanatan-render.yml` aur file ka content paste karo.

## Step 2: Sarvam API key (nayi banao)
1. dashboard.sarvam.ai → API Keys → **purani key delete karo** (jo chat mein paste hui thi) → **Create new key**.
2. GitHub repo → Settings → Secrets and variables → Actions → **New repository secret**
   - Name: `SARVAM_API_KEY`  Value: nayi key

## Step 3: Google Sheet
1. drive.google.com → New → File upload → `Sanatan_Google_Sheet.xlsx`.
2. Usko kholo → **File → Save as Google Sheets**. (Ab yahi asli Sheet hai.)
3. Extensions → Apps Script → `Code.gs` ka saara content paste karo.
   Phir **+ (Add file) → HTML** → naam `Index` → `Index.html` ka content paste karo. Save.
4. Left side **Services (+)** → **YouTube Data API v3** → Add. (YouTube auto upload ke liye)
5. Upar function list mein `setup` chuno → **Run** → permissions Allow karo.
6. Sheet ke **Settings** tab mein:
   - `API_KEY` khud bhar gaya hoga → copy karo.
   - `APP_PIN` mein apna PIN likho (jaise 4826).
   - `CHANNEL_NAME` mein apne channel ka naam.

## Step 4: Web app (aapka mobile app)
1. Apps Script → **Deploy → New deployment** → type **Web app**
   - Execute as: **Me**,  Who has access: **Anyone** → Deploy.
2. `/exec` wala URL copy karo. Yahi aapka app link hai (phone par bookmark / Home screen par add karo).

## Step 5: GitHub secrets (total 3)
| Name | Value |
|---|---|
| `SARVAM_API_KEY` | Step 2 wali nayi key |
| `APPS_SCRIPT_URL` | Step 4 ka `/exec` URL |
| `APPS_SCRIPT_KEY` | Settings tab ka `API_KEY` |

Naam bilkul aise hi likhne hain (capital letters, underscore).

## Step 6: Generate now button (app se turant video)
1. github.com → Settings (profile) → Developer settings → Fine-grained tokens → Generate new token
   - Repository access: sirf `sanatan-shorts`  ·  Permissions: **Actions: Read and write**
2. Sheet Settings: `GITHUB_REPO` = `aapkaname/sanatan-shorts`, `GITHUB_TOKEN` = token.

## Step 7: Pehla video test
GitHub repo → **Actions → Sanatan render → Run workflow** → ids mein `SD-001` → Run.
5-10 minute mein Sheet mein Status **READY** aur app mein Download button aa jayega.
Run ke upar **PREFLIGHT** box dikhega: koi secret missing ho to wahi bata dega.

## Awaaz (voice)
- Settings → `SARVAM_SPEAKER` = `Prashant_Narula-Hindi_Reels` (aapki chuni hui Reel Voice).
- Yeh ID Sarvam ke Samvaad (agent) platform ki hai. Agar Sarvam ka text-to-speech API ise nahi maanta, to video
  `sunny_hi_reels` (Sarvam ki Hindi reels voice) se banega aur **Log** tab + **Last Error** mein likha aayega.
  Tab aap Settings mein koi aur voice likh sakte ho, jaise `ritu_hi_reels`, `shubh_hi_devotional`, `shubh_hi_stories_dramatic`.
- `SARVAM_PACE` = 1.0 normal. Video 90 second se lamba ho to 1.1 karo.
- Kisi shabd ka uchcharan galat ho: app → Details → Pronunciation → us line mein Hindi (Devanagari) theek karo → Make it again.

## Kharcha (Sarvam)
Ek video ≈ 1,000-1,300 characters. 60 video ≈ 75,000 characters ≈ **₹150-200** (bulbul:v4-flash, ₹20 / 10k chars).
Transliteration (Roman → Hindi) ka thoda alag kharcha. Har run ke summary mein "Sarvam characters used" dikhta hai.
Ek baar bani awaaz cache hoti hai, isliye same line dobara banane par paisa nahi lagta.

## Roz ka kaam
App kholo → aaj ke 3 video → Download → Copy IG caption → Instagram par post → "Posted on Instagram" tick.
YouTube auto upload chalu karna ho: Settings `YT_AUTO_UPLOAD` = TRUE (Brain Challenge wale tareeke se, isi Google account ka channel).

## Content badalna
- Sheet ki **peeli** cells badal sakte ho: Date, Slot (time), Title, Hook, Script, Seekh, Quiz ke sawal, Source.
- Time badla → YouTube ka publish time bhi badal jata hai (agar abhi upload nahi hua).
- Script badli aur video pehle ban chuka → app mein **Make it again**.
- Naye video: neeche nayi row, ID `SD-061`, `SD-062`… Type (Katha/Seekh/Quiz), Date, Slot, content.
