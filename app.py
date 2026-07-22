import os
import sqlite3
from datetime import date, datetime, timedelta
from urllib.parse import urlencode

from flask import Flask, flash, g, redirect, render_template, request, url_for


DATABASE = os.path.join(os.path.dirname(__file__), "tasks.db")

URGENCY_LEVELS = ("High", "Medium", "Low")
RECURRENCE_UNITS = ("days", "weeks", "months")

CATEGORY_ORDER = (
    "Overdue",
    "Today",
    "This Week",
    "This Month",
    "Next Few Months",
    "No Due Date",
)

app = Flask(__name__)
app.config["SECRET_KEY"] = os.environ.get("SECRET_KEY", "dev-secret-key")


def get_db():
    if "db" not in g:
        g.db = sqlite3.connect(DATABASE)
        g.db.row_factory = sqlite3.Row
    return g.db


@app.teardown_appcontext
def close_db(error=None):
    db = g.pop("db", None)
    if db is not None:
        db.close()


SCHEMA = """
    CREATE TABLE tasks (
        id INTEGER PRIMARY KEY AUTOINCREMENT,
        title TEXT NOT NULL,
        urgency TEXT NOT NULL DEFAULT 'Medium' CHECK (urgency IN ('High', 'Medium', 'Low')),
        due_date TEXT,
        due_time TEXT,
        spot TEXT,
        location TEXT,
        recurs INTEGER NOT NULL DEFAULT 0,
        recurrence_interval INTEGER NOT NULL DEFAULT 1,
        recurrence_unit TEXT NOT NULL DEFAULT 'days'
            CHECK (recurrence_unit IN ('days', 'weeks', 'months')),
        created_at TEXT NOT NULL
    )
"""


def init_db():
    db = get_db()
    existing_tables = {
        row["name"]
        for row in db.execute("SELECT name FROM sqlite_master WHERE type='table'")
    }

    if "tasks" not in existing_tables:
        db.execute(SCHEMA)
        db.commit()
        return

    columns = {row["name"] for row in db.execute("PRAGMA table_info(tasks)")}
    if "spot" in columns and "urgency" in columns and "due_time" in columns:
        return

    # Migrate from an earlier schema generation.
    db.execute(SCHEMA.replace("CREATE TABLE tasks", "CREATE TABLE tasks_new"))
    for row in db.execute("SELECT * FROM tasks").fetchall():
        old = dict(row)

        urgency = old.get("urgency") if old.get("urgency") in URGENCY_LEVELS else "Medium"
        due_date = old.get("due_date")
        spot = old.get("location")  # earlier single "location" matches the new "spot" concept

        old_recurrence_type = old.get("recurrence_type")
        if old_recurrence_type is not None:
            recurs = 0 if old_recurrence_type == "none" else 1
            if old_recurrence_type == "every_n_days":
                recurrence_interval = old.get("recurrence_interval") or 2
                recurrence_unit = "days"
            elif old_recurrence_type == "weekly":
                recurrence_interval, recurrence_unit = 1, "weeks"
            elif old_recurrence_type == "monthly":
                recurrence_interval, recurrence_unit = 1, "months"
            else:
                recurrence_interval, recurrence_unit = 1, "days"
        else:
            recurs = 1 if old.get("is_recurring") else 0
            recurrence_interval, recurrence_unit = 1, "days"

        db.execute(
            """
            INSERT INTO tasks_new
                (id, title, urgency, due_date, due_time, spot, location,
                 recurs, recurrence_interval, recurrence_unit, created_at)
            VALUES (?, ?, ?, ?, NULL, ?, NULL, ?, ?, ?, ?)
            """,
            (
                old["id"],
                old["title"],
                urgency,
                due_date,
                spot,
                recurs,
                recurrence_interval,
                recurrence_unit,
                old["created_at"],
            ),
        )
    db.execute("DROP TABLE tasks")
    db.execute("ALTER TABLE tasks_new RENAME TO tasks")
    db.commit()


def parse_due_date(value):
    if not value:
        return None
    try:
        return datetime.strptime(value, "%Y-%m-%d").date()
    except ValueError:
        return None


def parse_due_time(value):
    if not value:
        return None
    try:
        hour, minute = map(int, value.split(":")[:2])
        if not (0 <= hour <= 23 and 0 <= minute <= 59):
            return None
        return hour, minute
    except (ValueError, TypeError):
        return None


def format_time_12h(due_time_str):
    parsed = parse_due_time(due_time_str)
    if parsed is None:
        return None
    hour, minute = parsed
    period = "AM" if hour < 12 else "PM"
    hour12 = hour % 12 or 12
    return f"{hour12}:{minute:02d} {period}"


def categorize(due_date_str):
    due = parse_due_date(due_date_str)
    if due is None:
        return "No Due Date"
    delta = (due - date.today()).days
    if delta < 0:
        return "Overdue"
    if delta == 0:
        return "Today"
    if delta <= 7:
        return "This Week"
    if delta <= 30:
        return "This Month"
    return "Next Few Months"


def format_due_date(due_date_str, due_time_str):
    due = parse_due_date(due_date_str)
    if due is None:
        return None
    date_part = f"{due:%b} {due.day}, {due.year}"
    time_label = format_time_12h(due_time_str)
    if time_label:
        date_part += f" at {time_label}"

    delta = (due - date.today()).days
    if delta < 0:
        days = abs(delta)
        return f"Overdue by {days} day{'s' if days != 1 else ''} ({date_part})"
    if delta == 0:
        return f"Today ({date_part})"
    if delta == 1:
        return f"Tomorrow ({date_part})"
    return date_part


def recurrence_display(row):
    if not row["recurs"]:
        return "One-time"
    n = row["recurrence_interval"] or 1
    unit = row["recurrence_unit"] or "days"
    unit_label = unit[:-1] if n == 1 else unit
    return f"Repeats every {n} {unit_label}"


def to_task_view(row):
    return {
        "id": row["id"],
        "title": row["title"],
        "urgency": row["urgency"],
        "due_date": row["due_date"],
        "due_time": row["due_time"],
        "due_display": format_due_date(row["due_date"], row["due_time"]),
        "spot": row["spot"],
        "location": row["location"],
        "recurrence_display": recurrence_display(row),
    }


def build_google_calendar_url(task):
    due = parse_due_date(task["due_date"]) or date.today()
    time_parts = parse_due_time(task["due_time"])

    if time_parts:
        hour, minute = time_parts
        start = datetime(due.year, due.month, due.day, hour, minute)
        end = start + timedelta(hours=1)
        dates_param = f"{start:%Y%m%dT%H%M%S}/{end:%Y%m%dT%H%M%S}"
    else:
        next_day = due + timedelta(days=1)
        dates_param = f"{due:%Y%m%d}/{next_day:%Y%m%d}"

    details_lines = [f"Urgency: {task['urgency']}"]
    if task["spot"]:
        details_lines.append(f"Doing it from: {task['spot']}")
    if task["location"]:
        details_lines.append(f"Location: {task['location']}")
    details_lines.append(task["recurrence_display"])

    params = {
        "action": "TEMPLATE",
        "text": task["title"],
        "dates": dates_param,
        "details": "\n".join(details_lines),
    }
    if task["location"]:
        params["location"] = task["location"]
    return "https://calendar.google.com/calendar/render?" + urlencode(params)


def fetch_grouped_tasks():
    db = get_db()
    rows = db.execute(
        """
        SELECT id, title, urgency, due_date, due_time, spot, location,
               recurs, recurrence_interval, recurrence_unit, created_at
        FROM tasks
        ORDER BY (due_date IS NULL), due_date ASC, due_time ASC, created_at DESC
        """
    ).fetchall()

    grouped = {category: [] for category in CATEGORY_ORDER}
    for row in rows:
        grouped[categorize(row["due_date"])].append(to_task_view(row))
    return grouped


def distinct_values(column):
    db = get_db()
    rows = db.execute(
        f"""
        SELECT DISTINCT {column} FROM tasks
        WHERE {column} IS NOT NULL AND {column} != ''
        ORDER BY {column}
        """
    ).fetchall()
    return [row[column] for row in rows]


@app.route("/")
def index():
    init_db()
    grouped_tasks = fetch_grouped_tasks()
    return render_template(
        "index.html",
        grouped_tasks=grouped_tasks,
        category_order=CATEGORY_ORDER,
        total_tasks=sum(len(tasks) for tasks in grouped_tasks.values()),
        urgency_levels=URGENCY_LEVELS,
        spots=distinct_values("spot"),
        locations=distinct_values("location"),
        calendar_url_for_task=build_google_calendar_url,
    )


@app.route("/tasks", methods=["POST"])
def add_task():
    init_db()
    title = request.form.get("title", "").strip()
    urgency = request.form.get("urgency", "Medium")
    due_date = request.form.get("due_date", "").strip() or None
    due_time = request.form.get("due_time", "").strip() or None
    spot = request.form.get("spot", "").strip() or None
    location = request.form.get("location", "").strip() or None
    recurs = 1 if request.form.get("recurs") == "on" else 0
    recurrence_interval_raw = request.form.get("recurrence_interval", "").strip()
    recurrence_unit = request.form.get("recurrence_unit", "days")

    if not title:
        flash("Task title is required.", "error")
        return redirect(url_for("index"))

    if urgency not in URGENCY_LEVELS:
        flash("Choose a valid urgency.", "error")
        return redirect(url_for("index"))

    if due_date and parse_due_date(due_date) is None:
        flash("Choose a valid due date.", "error")
        return redirect(url_for("index"))

    if due_time and parse_due_time(due_time) is None:
        flash("Choose a valid due time.", "error")
        return redirect(url_for("index"))

    if recurrence_unit not in RECURRENCE_UNITS:
        flash("Choose a valid recurrence unit.", "error")
        return redirect(url_for("index"))

    if recurs:
        try:
            recurrence_interval = int(recurrence_interval_raw)
        except ValueError:
            recurrence_interval = 1
        recurrence_interval = max(1, min(365, recurrence_interval))
    else:
        recurrence_interval = 1
        recurrence_unit = "days"

    db = get_db()
    db.execute(
        """
        INSERT INTO tasks
            (title, urgency, due_date, due_time, spot, location,
             recurs, recurrence_interval, recurrence_unit, created_at)
        VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
        """,
        (
            title,
            urgency,
            due_date,
            due_time,
            spot,
            location,
            recurs,
            recurrence_interval,
            recurrence_unit,
            datetime.utcnow().isoformat(),
        ),
    )
    db.commit()

    flash("Task added.", "success")
    return redirect(url_for("index"))


@app.route("/tasks/<int:task_id>/delete", methods=["POST"])
def delete_task(task_id):
    init_db()
    db = get_db()
    db.execute("DELETE FROM tasks WHERE id = ?", (task_id,))
    db.commit()
    flash("Task deleted.", "success")
    return redirect(url_for("index"))


if __name__ == "__main__":
    with app.app_context():
        init_db()
    app.run(debug=True)
