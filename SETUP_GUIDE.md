# DefectIQ AI Solution – Setup Guide

A simple, step-by-step guide to configure and run the service on your own
Windows PC or an organisation VM. **No coding needed** — just follow the steps
in order.

**What it does:** logs in to GitHub and Smartsheet, exports the latest issues
from both, merges them into one Excel workbook, and opens a web dashboard with
an AI chatbot. One command runs everything; all settings live in one `.env` file.

---

## 1. Install (once per machine)

You need **Windows 10/11**, **Python 3.12** ([download](https://www.python.org/downloads/release/python-3120/) — tick *"Add Python to PATH"*), and **Google Chrome**.

Open **PowerShell** in the project folder and run:

```powershell
cd "$env:USERPROFILE\OneDrive - NTT DATA, Inc\Desktop\DefectIQ_AI_Solution"
py -3.12 -m venv .venv
.\.venv\Scripts\python.exe -m pip install -r requirements.txt
```

---

## 2. Get a GitHub token

The export needs a token (your password alone isn't enough).

1. Go to [github.com/settings/tokens](https://github.com/settings/tokens) → **Generate new token (classic)**.
2. Tick the **`repo`** scope, generate it, and **copy the value** (starts with `ghp_...`).

---

## 3. Fill in your `.env`

Open the **`.env`** file in the project folder with Notepad and set these with
**your own** details (leave everything else as-is):

```dotenv
# GitHub
GITHUB_USERNAME=your-github-username
GITHUB_PASSWORD=your-github-password
GITHUB_TOKEN=ghp_your_token
GITHUB_REPO_URL=https://github.com/your-org/your-repo
GITHUB_REPO=your-org/your-repo

# Smartsheet
SERVICE_TYPE=personal          # use "org" on an organisation VM
SMARTSHEET_USERNAME=you@yourcompany.com
SMARTSHEET_PASSWORD=your-smartsheet-password
SMARTSHEET_SHEET_NAME=Your Sheet Name
SMARTSHEET_SHEET_URL=https://app.smartsheet.com/sheets/XXXX?view=grid
```

- **`SERVICE_TYPE`** = `personal` on your own PC, `org` on a company VM. (It only
  changes how the Smartsheet export menu is opened.)
- **Azure OpenAI** fields are optional — leave them blank and the chatbot still
  works in a simpler offline mode.

> Never share or commit your real `.env` — it holds passwords and tokens.

---

## 4. Switching accounts? Clear the cache first

The bot remembers logins in its own browser profile. If it keeps signing in as
the **old** account, reset the saved sessions (this only makes a backup — it
deletes nothing):

```powershell
.\.venv\Scripts\python.exe clear_sessions.py
```

Stop the service and close any automation browser window first.

---

## 5. Run it

```powershell
.\.venv\Scripts\python.exe main.py
```

This logs in to GitHub, then Smartsheet, merges the data into the master
workbook, and opens the dashboard at **http://127.0.0.1:8000**.

- **Logins:** two browser windows open so you can finish any MFA / SSO / CAPTCHA,
  then they close automatically. (This is normal — it's how data is fetched.)
- **Stop:** close the dashboard window, or press **Ctrl+C** in PowerShell.

### Other ways to run

```powershell
# Dashboard only (skip fetching, just open the web app):
.\.venv\Scripts\python.exe main.py --dashboard-only

# Fetch latest data only, do NOT open the dashboard
# (use this while a dashboard is already running, then click Refresh in it):
.\.venv\Scripts\python.exe main.py --extract-only
```

You can also set **`START_DASHBOARD=false`** in `.env` to make `python main.py`
always fetch-only (never open the dashboard).

---

## 6. Sign in

At **http://127.0.0.1:8000**, use a demo account (from `DEMO_USERS` in `.env`):

| User | Password | Role |
|------|----------|------|
| `admin` | `admin123` | Administrator |
| `pm` | `pm123` | Project Manager |
| `user` | `user123` | Business User |
| `viewer` | `viewer123` | Read-Only |

> Change these passwords before any real use.

---

## 7. Troubleshooting

| Problem | Fix |
|---------|-----|
| Signs in as the wrong/old account | Run the cache reset (step 4). |
| Dashboard looks broken / blank | Edge opened it in IE mode. Open **http://127.0.0.1:8000** in **Chrome** instead. |
| `GITHUB_TOKEN missing` | Fill the token in `.env` (steps 2–3). |
| Export ran but no data | The repo has no issues, or the token lacks the `repo` scope. Recreate it (step 2). |
| Smartsheet step skipped | `SMARTSHEET_USERNAME` / `PASSWORD` are blank in `.env`. |
| Wrong Smartsheet menu | Switch `SERVICE_TYPE` between `personal` and `org`. |
| `Missing dependency` | Re-run the install command in step 1. |

For anything else, check the newest file in the **`logs\`** folder and share it
with your technical contact.

---

## Good to know

- The master workbook is **`data\Cockpit_Issue_Tracker_MasterSheet.xlsm`** — the
  one the dashboard reads. A timestamped backup is saved to `data\Archive\`
  before each update.
- Exports land in `downloads\github\` and `downloads\smartsheet\`.
- Keep `.env` and any `..._backup_...` folders private. Don't email or commit them.
