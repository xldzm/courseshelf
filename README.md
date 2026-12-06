# CourseShelf

CourseShelf is a file library with a Django REST backend, a React frontend, and PostgreSQL storage.

## Requirements

- Python 3.14
- Node.js 24 and npm
- Microsoft Edge for the end-to-end tests
- PostgreSQL 18 for local development. The included development command starts an isolated local PostgreSQL instance.

## Local development

Run these commands from the repository root in PowerShell:

```powershell
python -m venv .venv
.\.venv\Scripts\python.exe -m pip install -r backend\requirements.txt
npm.cmd ci
npm.cmd --prefix frontend ci
Copy-Item .env.example .env
npm.cmd run db
```

Keep the database command running. In a second terminal, initialize the database:

```powershell
.\.venv\Scripts\python.exe backend\manage.py migrate
```

To create local sample accounts and files, run the following command. It prints a generated password when `DEMO_PASSWORD` is unset. Demo data is for local development only.

```powershell
.\.venv\Scripts\python.exe backend\manage.py seed_demo --allow-demo-data
```

Start the backend, background worker, and frontend in separate terminals:

```powershell
.\.venv\Scripts\python.exe backend\manage.py runserver 127.0.0.1:8000
```

```powershell
.\.venv\Scripts\python.exe backend\manage.py runworker
```

```powershell
npm.cmd --prefix frontend run dev
```

Open <http://127.0.0.1:5173/>. Local environment variables are documented in `.env.example`.

## Verification

Run the backend test suite and build the frontend from the repository root:

```powershell
.\.venv\Scripts\python.exe backend\manage.py test library.tests --noinput
npm.cmd --prefix frontend run build
```

Browser tests in `tests/e2e/` require the local database, backend, worker, frontend, demo accounts, and Microsoft Edge. Set the password printed by `seed_demo`, then run:

```powershell
$env:DEMO_PASSWORD = "your-local-demo-password"
node node_modules\@playwright\test\cli.js test
```

## Deployment

See [deploy/README.md](deploy/README.md) for the Docker Compose deployment setup.
