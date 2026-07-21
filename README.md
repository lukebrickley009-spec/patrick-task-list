# Task List Flask App

A Flask task list app backed by SQLite, with due-date-driven urgency, locations, and flexible recurrence.

## Features

- Add tasks with a title, optional due date, optional location, and recurrence.
- Recurrence supports: does not repeat, daily, every N days (custom interval), weekly, monthly.
- Tasks are grouped automatically by due date into: Overdue, Today, This Week, This Month, Next Few Months, and No Due Date.
- Each group is color-coded, from red (Overdue) through orange/amber (soon) to blue/gray (later or undated).
- Location is a free-text field with autocomplete suggestions drawn from locations you've already used (e.g. Kitchen, Office, Plane, In Bed).
- Delete tasks.
- Store tasks in `tasks.db`. Older databases (from the original High/Medium/Low schema) are migrated automatically on first run.
- Open a prefilled Google Calendar all-day event URL for each task, using its due date (or today, if undated).

## Run

```bash
python3 -m venv .venv
source .venv/bin/activate
pip install -r requirements.txt
flask --app app run --debug
```

Then open http://127.0.0.1:5000.

## Google Calendar

Each task has an "Add to Google Calendar" link. It opens Google Calendar in a new tab with the task title, due date (as an all-day event), and location prefilled. No Google API credentials or backend sync are required.
# Patrick-tasks
