# autopilot-run-2

An autopilot test run of the multi-agent pipeline from
[mphomaaga/lab-booking](https://github.com/mphomaaga/lab-booking).

One command builds the app from a plan in `plans/`: in Claude Code, send
`/autobuild plans/<plan>.md`. Intake writes the spec, the architect designs it and
files the build issues, builders and reviewers work them in parallel, and the
orchestrator merges each PR once CI passes and the reviewer finds nothing
blocking. The run report is posted on the plan issue.

This repo is test material and may be deleted at any time.

## Run the app

One command starts the whole app on your machine, without Docker:

```
./run.sh
```

Then open http://localhost:5173. Stop it with Ctrl+C, which stops both servers.

The first run installs the backend and frontend packages, so it takes a few minutes.
Later runs skip the installs unless `backend/pyproject.toml` or
`frontend/package-lock.json` changed. Logs are in `.run/api.log` and `.run/web.log`.

- **Requirements:** Python 3.12 or newer, Node 20.19 or newer, and npm. The script
  tells you if one is missing.
- **Ports:** the app uses port 5173 and the backend 8000. If one is busy, the script
  uses the next free port instead and prints the address to open, so read the
  "The app is running" line: the address can change from one run to the next. To
  choose the ports yourself, set `WEB_PORT` and `API_PORT`, for example
  `WEB_PORT=5200 ./run.sh`. A port you chose that is busy is an error.
- **Fresh start:** `./run.sh --reset` deletes the local database first, so only the
  sample data is loaded. Without `--reset`, the data is kept between runs.
- **Sample logins:** students `s0000001` to `s0000020` with password `student-pass`,
  and the admin `admin01` with password `admin-pass`. These exist when the sample
  file `backend/seed_data/accounts.sample.csv` is imported, which is what happens unless
  you add your own `backend/seed_data/accounts.csv`.
- **Locked admin:** run `./run.sh` again. The account import unlocks locked admin
  accounts.
- **Settings:** `JWT_SECRET` and the other values in `.env.example` are read from the
  environment, or from a `.env` file in the repo root. With no `JWT_SECRET`, the
  script makes a random one for that run only.

### Docker instead

```
JWT_SECRET=$(openssl rand -hex 32) docker compose up --build
```

The app is then at http://localhost:8080.
