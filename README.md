# CampusFind — College Lost & Found Management System

A full-stack Flask + SQLite project. Student accounts can report lost/found items, search reports and submit ownership claims. An administrator can approve or reject claims. Data is stored in a persistent SQLite database (`campusfind.db`), not browser local storage.

## Features
- Student registration and login (passwords are securely hashed)
- Report lost or found items
- Browse, search and filter item reports
- Submit ownership claims for found items
- Students can view their own claim statuses
- Protected administrator dashboard to approve/reject claims
- SQLite persistence; data remains after restarting the app

## Requirements
- Python 3.10 or newer
- pip

## Run on Windows (PowerShell)

```powershell
cd CampusFind_Complete_Project
py -m venv .venv
.\.venv\Scripts\Activate.ps1
pip install -r requirements.txt
python app.py
```

Open **http://127.0.0.1:5000** in your browser.

## Demo administrator login
- Email: `admin@campusfind.local`
- Password: `Admin@12345`

Change these before sharing/deploying. You can set custom values before first run:

```powershell
$env:CAMPUSFIND_ADMIN_EMAIL="admin@yourcollege.edu"
$env:CAMPUSFIND_ADMIN_PASSWORD="Use-A-Strong-Password"
$env:CAMPUSFIND_SECRET="replace-with-a-long-random-secret"
python app.py
```

The default admin account is created automatically when the database is initialized. If you change the admin environment variables after the first run, the existing admin account is not automatically renamed or reset. For a fresh setup, stop the app and remove `campusfind.db` before starting again (this deletes all stored project data).

## Database
SQLite creates `campusfind.db` in the project folder on first startup. Back up this file to preserve reports and claims. Do not delete it unless you intentionally want to reset the application.

## Important deployment notes
This is a working academic project suitable for local demonstration. Before public production use, configure a strong `CAMPUSFIND_SECRET`, use HTTPS, set `COOKIE_SECURE=1`, use a strong admin password, and deploy with a production WSGI server. The app currently uses SQLite, which is appropriate for a small college demo; a larger deployment may use PostgreSQL.
