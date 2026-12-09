# Deploying the FinLens app (Streamlit Community Cloud, free)

Checked on 9 Dec: a fresh clone of this repo installs from `requirements.txt`, passes all tests, starts with
`streamlit run app.py`, and opens all three samples with **no API key**. The deploy itself needs your Streamlit
account, so it's the one step done by hand.

## 1. Create the app (about 3 minutes)
1. Go to https://share.streamlit.io and sign in with GitHub (account `Vinit230606`).
2. Choose **Create app** → **Deploy a public app from GitHub**:
   - Repository: `Vinit230606/finlens`
   - Branch: `main`
   - Main file path: `app.py`
   - App URL: for example `finlens` (gives `https://finlens.streamlit.app`)
3. **Advanced settings:** Python **3.12**, then paste into **Secrets** (use a *new* Gemini key from
   https://aistudio.google.com/apikey; the old one was shared in a chat):
   ```toml
   GEMINI_API_KEY = "your-new-key"
   SEC_USER_AGENT = "Vinit Parmar vinit230606@gmail.com"
   GEMINI_MODELS = "gemini-3.5-flash-lite,gemini-3.6-flash,gemini-3.5-flash,gemini-3.1-flash-lite"
   MAX_CALLS_PER_SESSION = "40"
   MAX_CALLS_PER_DAY = "200"
   ```
4. Click **Deploy**. The first build takes a few minutes.

Without secrets the app still works in demo mode: samples, Excel downloads and reading the analysis all work, but
new reports, Q&A and the assistant are disabled.

## 2. Check it
- `https://<your-app>.streamlit.app/?sample=TCS` opens the TCS sample directly (`MARUTI` and `INFY` work too).
- Analysing a new report: use **Upload a PDF**. NSE often blocks cloud servers, and the app then shows a manual
  download link.

## 3. Connect the website
In `site/index.html`, set the app address near the bottom:
```js
var APP_URL = "https://<your-app>.streamlit.app/";
```
Commit and push: every "Analyse a report" button then opens the app, each "Open the sample" button opens its
sample, and the "opening soon" notice disappears. Also replace the "Live app" placeholder at the top of README.md.
