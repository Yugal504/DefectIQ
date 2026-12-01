# DefectIQ AI Solution – Setup & Run Guide (for Business Users)

This guide walks you through everything needed to configure the DefectIQ AI
Solution **with your own credentials** and run it on your Windows machine. No
prior coding experience is required — just follow the steps in order.

> **What this service does**
> It automatically logs in to **GitHub** and **Smartsheet**, exports the latest
> defects/issues from both, consolidates them into one Excel workbook, and then
> opens a web **dashboard + AI chatbot** so you can analyse everything in one
> place. Everything runs with **one command** and all your settings live in a
> single `.env` file.

---

## 1. What you need before you start

| Requirement | Details |
|-------------|---------|
| **Windows PC** | Windows 10 or 11. |
| **Python 3.12** | Download from [python.org/downloads](https://www.python.org/downloads/release/python-3120/). During install, tick **"Add Python to PATH"**. Use 3.12 specifically — other versions may break the pinned dependencies. |
| **Google Chrome** (recommended) or **Microsoft Edge** | Used to automate the logins and to open the dashboard. Chrome is strongly preferred (see the IE-mode note in Troubleshooting). |
| **Microsoft Excel** | Required only if you want dashboard edits written back into the workbook (`EXCEL_WRITEBACK_ENABLED=true`). |
| **A GitHub account** | With access to the repository whose issues you want to track, plus a **Personal Access Token** (see step 3). |
| **A Smartsheet account** | With access to the sheet you want to export. |
| **(Optional) Azure OpenAI** | Endpoint + API key. If you leave these blank, the chatbot still works in a simpler offline mode. |

---

## 2. One-time installation

Open **PowerShell**, go to the project folder, and create the Python
environment. Copy–paste these commands one block at a time:

```powershell
# Go to the project folder (adjust the path if yours is different)
cd "$env:USERPROFILE\OneDrive - NTT DATA, Inc\Desktop\DefectIQ_AI_Solution"

# Create the project virtual environment (one-time)
py -3.12 -m venv .venv

# Install all dependencies into that environment
.\.venv\Scripts\python.exe -m pip install --upgrade pip
.\.venv\Scripts\python.exe -m pip install -r requirements.txt
```

This installs everything the extraction bot and the dashboard need. You only do
this once per machine (re-run the last command if `requirements.txt` changes).

---

## 3. Create your GitHub Personal Access Token (PAT)

The export step calls GitHub's API, which needs a token (your password alone is
not enough).

1. Sign in to GitHub in your normal browser.
2. Go to **Settings → Developer settings → Personal access tokens → Tokens (classic)**
   or open [github.com/settings/tokens](https://github.com/settings/tokens).
3. Click **Generate new token (classic)**.
4. Give it a name (e.g. `DefectIQ`), set an expiry, and tick the **`repo`**
   scope (this covers Issues read access).
5. Click **Generate token** and **copy the value** (it starts with `ghp_...`).
   You won't be able to see it again, so paste it into `.env` right away.

---

## 4. Configure your credentials in `.env`

All settings live in the file named **`.env`** in the project root. Open it in a
text editor (Notepad works) and fill in the values below with **your own**
details. Everything else can usually stay at its default.

> **Tip:** If there is no `.env` yet, copy `.env.example` to `.env` first, then
> edit `.env`.

### GitHub section
```dotenv
GITHUB_USERNAME=your-github-username
GITHUB_PASSWORD=your-github-password
GITHUB_TOKEN=ghp_your_personal_access_token
GITHUB_REPO_URL=https://github.com/your-org/your-repo
GITHUB_REPO=your-org/your-repo
```
- `GITHUB_REPO_URL` is the full web address of your repository.
- `GITHUB_REPO` is just the `owner/repo` part — it is used to build issue links
  in the dashboard. Keep both pointing at the same repository.

### Smartsheet section
```dotenv
SERVICE_TYPE=org
SMARTSHEET_USERNAME=you@yourcompany.com
SMARTSHEET_PASSWORD=your-smartsheet-password
SMARTSHEET_SHEET_NAME=Your Sheet Name
SMARTSHEET_SHEET_URL=https://app.smartsheet.com/sheets/XXXXXXXXXXXX?view=grid
```
- `SERVICE_TYPE` controls how the export menu is opened:
  - `org` → **File → Export → Export to Microsoft Excel**
  - `personal` → **More options (⋯) → Export → Microsoft Excel**
  - Choose the one that matches how **your** sheet's menu looks.
- `SMARTSHEET_SHEET_URL` is the address shown in your browser when the sheet is
  open.

### Browser section
```dotenv
BROWSER_PATH=
REMOTE_DEBUG_PORT=9222
CHROME_PATH=C:\Program Files\Google\Chrome\Application\chrome.exe
CHROME_PROFILE_DIR=C:\PortableApps\automation_profile
```
- Leave `BROWSER_PATH` blank to auto-use installed Edge, then Chrome.
- Set `CHROME_PATH` to **your** Chrome executable if the path differs.
- `CHROME_PROFILE_DIR` is a **dedicated automation profile** so the bot never
  touches your personal browser profile. You can leave it as-is.

### Azure OpenAI (optional – for the smarter chatbot)
```dotenv
AZURE_OPENAI_ENDPOINT=https://your-resource.openai.azure.com/
AZURE_OPENAI_API_KEY=your-azure-openai-key
AZURE_OPENAI_DEPLOYMENT=gpt-4.1
AZURE_OPENAI_API_VERSION=2024-12-01-preview
```
If you leave the endpoint and key **blank**, the dashboard and chatbot still run
— the chatbot just uses a built-in offline mode instead of Azure OpenAI.

### Dashboard login (optional – change the demo accounts)
The dashboard uses simple demo users defined in `DEMO_USERS`. For a quick start
you can keep the defaults (see [section 8](#8-sign-in-to-the-dashboard)); for
anything beyond a demo, replace them with your own.

> ⚠️ **Never share or commit your real `.env`** — it contains passwords and
> tokens. The project's `.gitignore` already excludes it.

---

## 5. Clear the previous browser cache (important before changing credentials)

The automation bot remembers logins in its dedicated browser profile
(`CHROME_PROFILE_DIR`). If a **previous user's** GitHub/Smartsheet session is
still cached, the bot may silently auto-login as the **old account** and ignore
the new credentials you just set in `.env`. **Always clear the cache when you
change accounts.**

The project ships a safe reset tool. It does **not** delete anything — it
renames the whole automation profile to a timestamped backup, so the next run
starts clean.

**Before running it:** close any automation browser window the service opened,
and make sure the service itself is stopped (so port `9222` is free).

```powershell
cd "$env:USERPROFILE\OneDrive - NTT DATA, Inc\Desktop\DefectIQ_AI_Solution"

# Optional: preview what will happen, without changing anything
.\.venv\Scripts\python.exe clear_sessions.py --dry-run

# Actually reset the saved sessions
.\.venv\Scripts\python.exe clear_sessions.py
```

What this does:
- Backs up `C:\PortableApps\automation_profile` to a `..._backup_<timestamp>`
  folder next to it.
- Resets **both** GitHub and Smartsheet saved sessions, saved account choices,
  and autofill in that automation profile.
- Leaves your **personal** browser profile, downloads, and workbooks untouched.
- Refuses to run if the debugging port is still in use (close the browser/service
  first).

> The backup folder still contains sensitive session data — keep it private and
> do not share or commit it. You can delete old backups once you're sure the new
> account works.

---

## 6. Run the whole service (one command)

```powershell
cd "$env:USERPROFILE\OneDrive - NTT DATA, Inc\Desktop\DefectIQ_AI_Solution"
.\.venv\Scripts\python.exe main.py
```

This runs four steps in order:

1. **GitHub** – opens the browser, logs in, and exports issues to a CSV.
2. **Smartsheet** – opens a fresh browser, logs in, and exports the sheet to Excel.
3. **Data load** – merges both exports into `data\Cockpit_Issue_Tracker.xlsm`
   (the workbook the dashboard reads).
4. **Dashboard** – starts the web app and opens `http://127.0.0.1:8000`.

### Completing MFA / SSO
During steps 1 and 2 the browser window will pause so **you** can complete any
two-factor authentication, SSO, CAPTCHA, or device verification. Finish those
prompts in the open browser window and the bot continues automatically.

### Stopping the service
Close the dashboard browser window (or press **Ctrl+C** in PowerShell) to stop
the service.

### Dashboard only (skip extraction)
If the workbook is already up to date and you just want the dashboard:

```powershell
.\.venv\Scripts\python.exe main.py --dashboard-only
# or:
.\.venv\Scripts\python.exe run.py
```

---

## 7. Where files end up

| Folder / file | Contents |
|---------------|----------|
| `downloads\github\` | Exported GitHub issues CSV |
| `downloads\smartsheet\` | Exported Smartsheet `.xlsx` |
| `data\Cockpit_Issue_Tracker.xlsm` | The master workbook the dashboard reads |
| `data\Archive\` | Timestamped backup of the workbook before each write |
| `logs\service_log_<timestamp>.txt` | Full log of each run (useful for support) |

---

## 8. Sign in to the dashboard

Once the dashboard opens at `http://127.0.0.1:8000`, sign in with one of the
built-in demo accounts (defined in `.env` under `DEMO_USERS`):

| User | Password | Role |
|------|----------|------|
| `admin` | `admin123` | Administrator (all + delete + audit) |
| `pm` | `pm123` | Project Manager |
| `dev` | `dev123` | Developer |
| `user` | `user123` | Business User |
| `viewer` | `viewer123` | Read-Only |

> Change these before using the dashboard for anything beyond a demo.

---

## 9. Troubleshooting

| Symptom | Likely cause & fix |
|---------|--------------------|
| **Bot logs in as the wrong / previous account** | Old session cached. Stop the service, then run the cache reset in [section 5](#5-clear-the-previous-browser-cache-important-before-changing-credentials). |
| **Dashboard looks broken / blank, sign-in does nothing** | Edge opened it in **Internet Explorer (IE) mode** (blue "e" icon). Open `http://127.0.0.1:8000` in **Chrome**, or set `DASHBOARD_BROWSER_PATH` / `CHROME_PATH` in `.env` to a Chrome `.exe`. |
| **`Port 9222 is in use` when resetting** | The automation browser or a previous run is still open. Close it, then retry. |
| **`No browser found`** | Set `BROWSER_PATH` or `CHROME_PATH` in `.env` to a valid Chrome/Edge executable. |
| **`GITHUB_USERNAME / GITHUB_PASSWORD missing`** or **`GITHUB_TOKEN missing`** | Fill those values in `.env` ([section 4](#4-configure-your-credentials-in-env)). |
| **Export ran but no CSV detected** | The repo may have no issues, or the token lacks Issues/Projects read access. Recreate the PAT with the `repo` scope ([section 3](#3-create-your-github-personal-access-token-pat)). |
| **Smartsheet step skipped** | `SMARTSHEET_USERNAME` / `SMARTSHEET_PASSWORD` are blank in `.env`. |
| **Wrong Smartsheet export menu** | Switch `SERVICE_TYPE` between `org` and `personal` to match your sheet. |
| **`Missing dependency`** | Re-run the install step: `.\.venv\Scripts\python.exe -m pip install -r requirements.txt`. |
| **Login window waits forever** | Complete the MFA/SSO/CAPTCHA prompt in the open browser window; it continues automatically once done. |

For anything else, open the newest file in `logs\` and share it with your
technical support contact.

---

## 10. Security reminders

- Treat `.env` and any `*_backup_*` profile folders as **secrets**. Do not email,
  share, or commit them.
- Rotate your GitHub token and Smartsheet password if you suspect they were
  exposed.
- Change `APP_SECRET_KEY` and the `DEMO_USERS` passwords before any real use.
