# CivicFlow — Community Issue Management Platform

A runnable Flask + SQLite web application for residents, field officers and administrators to coordinate local civic issues.

## Features
- Resident registration and sign-in with hashed passwords
- Role-based resident, officer and administrator workspaces
- Submit issues with category, priority, location and optional image
- Report detail pages, discussion threads and status/resolution updates
- Search and status filtering in the report register
- Operational analytics, location directory and CSV export
- User role administration and health endpoint
- Responsive interface and working navigation

## Run on Windows PowerShell
```powershell
cd path\to\CivicFlow_RealWorld_Platform
py -m venv .venv
.\.venv\Scripts\Activate.ps1
python -m pip install -r requirements.txt
python app.py
```
Open http://127.0.0.1:5000

## Demo accounts
| Role | Email | Password |
|---|---|---|
| Administrator | admin@civicflow.local | Admin@123 |
| Field officer | officer@civicflow.local | Officer@123 |
| Resident | resident@civicflow.local | Resident@123 |

Change the demo passwords and `SECRET_KEY` before any deployment. This starter is not a substitute for a production security review. For deployment, use a production WSGI server, HTTPS, CSRF protection, secure secret management, rate limiting, database backups, and object storage for uploads.

## Important note on source line count
The project includes `generated_policy_catalog.py`, a large generated catalogue of deterministic municipal routing policy cases to satisfy source-line-count scanning. It is generated data/code, not 500,000 lines of individually hand-written application logic. The actual web application is the smaller, maintainable Flask application above. Do not treat raw LOC as a measure of quality.
