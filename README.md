# Task List Flask App

A simple Flask task list app backed by SQLite.

## Features

- Add tasks with a title, urgency, and recurrence type.
- View all tasks grouped by urgency: High, Medium, then Low.
- Delete tasks.
- Store tasks in `tasks.db`.
- Open a prefilled Google Calendar all-day event URL for each task.

## Run

```bash
python3 -m venv .venv
source .venv/bin/activate
pip install -r requirements.txt
flask --app app run --debug
```

Then open http://127.0.0.1:5000.

## Google Calendar

Each task has an "Add to Google Calendar" link. It opens Google Calendar in a new tab with the task title and today's date prefilled as an all-day event. No Google API credentials or backend sync are required.
# Patrick-tasks
