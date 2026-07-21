import os
import sqlite3
from datetime import date, datetime, timedelta
from urllib.parse import urlencode

from flask import Flask, flash, g, redirect, render_template, request, url_for


DATABASE = os.path.join(os.path.dirname(__file__), "tasks.db")

RECURRENCE_TYPES = ("none", "daily", "every_n_days", "weekly", "monthly")
RECURRENCE_LABELS = {
    "none": "One-time",
    "daily": "Repeats daily",
    "weekly": "Repeats weekly",
    "monthly": "Repeats monthly",
}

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
        due_date TEXT,
        location TEXT,
        recurrence_type TEXT NOT NULL DEFAULT 'none'
            CHECK (recurrence_type IN ('none', 'daily', 'every_n_days', 'weekly', 'monthly')),
        recurrence_interval INTEGER,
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
    if "due_date" in columns:
        return

    # Migrate from the legacy High/Medium/Low + is_recurring schema.
    db.execute(SCHEMA.replace("CREATE TABLE tasks", "CREATE TABLE tasks_new"))
    for row in db.execute("SELECT * FROM tasks").fetchall():
        recurrence_type = "weekly" if row["is_recurring"] else "none"
        db.execute(
            """
            INSERT INTO tasks_new
                (id, title, due_date, location, recurrence_type, recurrence_interval, created_at)
            VALUES (?, ?, NULL, NULL, ?, NULL, ?)
            """,
            (row["id"], row["title"], recurrence_type, row["created_at"]),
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


def format_due_date(due_date_str):
    due = parse_due_date(due_date_str)
    if due is None:
        return None
    formatted = f"{due:%b} {due.day}, {due.year}"
    delta = (due - date.today()).days
    if delta < 0:
        days = abs(delta)
        return f"Overdue by {days} day{'s' if days != 1 else ''} ({formatted})"
    if delta == 0:
        return f"Today ({formatted})"
    if delta == 1:
        return f"Tomorrow ({formatted})"
    return formatted


def recurrence_display(row):
    recurrence_type = row["recurrence_type"]
    if recurrence_type == "every_n_days":
        n = row["recurrence_interval"] or 2
        return f"Repeats every {n} days"
    return RECURRENCE_LABELS.get(recurrence_type, "One-time")


def to_task_view(row):
    return {
        "id": row["id"],
        "title": row["title"],
        "due_date": row["due_date"],
        "due_display": format_due_date(row["due_date"]),
        "location": row["location"],
        "recurrence_display": recurrence_display(row),
    }


def build_google_calendar_url(task):
    due = parse_due_date(task["due_date"]) or date.today()
    next_day = due + timedelta(days=1)

    details_lines = []
    if task["location"]:
        details_lines.append(f"Location: {task['location']}")
    details_lines.append(task["recurrence_display"])

    params = {
        "action": "TEMPLATE",
        "text": task["title"],
        "dates": f"{due:%Y%m%d}/{next_day:%Y%m%d}",
        "details": "\n".join(details_lines),
    }
    if task["location"]:
        params["location"] = task["location"]
    return "https://calendar.google.com/calendar/render?" + urlencode(params)


def fetch_grouped_tasks():
    db = get_db()
    rows = db.execute(
        """
        SELECT id, title, due_date, location, recurrence_type, recurrence_interval, created_at
        FROM tasks
        ORDER BY (due_date IS NULL), due_date ASC, created_at DESC
        """
    ).fetchall()

    grouped = {category: [] for category in CATEGORY_ORDER}
    for row in rows:
        grouped[categorize(row["due_date"])].append(to_task_view(row))
    return grouped


def distinct_locations():
    db = get_db()
    rows = db.execute(
        """
        SELECT DISTINCT location FROM tasks
        WHERE location IS NOT NULL AND location != ''
        ORDER BY location
        """
    ).fetchall()
    return [row["location"] for row in rows]


@app.route("/")
def index():
    init_db()
    grouped_tasks = fetch_grouped_tasks()
    return render_template(
        "index.html",
        grouped_tasks=grouped_tasks,
        category_order=CATEGORY_ORDER,
        total_tasks=sum(len(tasks) for tasks in grouped_tasks.values()),
        locations=distinct_locations(),
        calendar_url_for_task=build_google_calendar_url,
    )


@app.route("/tasks", methods=["POST"])
def add_task():
    init_db()
    title = request.form.get("title", "").strip()
    due_date = request.form.get("due_date", "").strip() or None
    location = request.form.get("location", "").strip() or None
    recurrence_type = request.form.get("recurrence_type", "none")
    recurrence_interval_raw = request.form.get("recurrence_interval", "").strip()

    if not title:
        flash("Task title is required.", "error")
        return redirect(url_for("index"))

    if recurrence_type not in RECURRENCE_TYPES:
        flash("Choose a valid recurrence.", "error")
        return redirect(url_for("index"))

    if due_date and parse_due_date(due_date) is None:
        flash("Choose a valid due date.", "error")
        return redirect(url_for("index"))

    recurrence_interval = None
    if recurrence_type == "every_n_days":
        try:
            recurrence_interval = int(recurrence_interval_raw)
        except ValueError:
            recurrence_interval = 2
        recurrence_interval = max(2, min(365, recurrence_interval))

    db = get_db()
    db.execute(
        """
        INSERT INTO tasks (title, due_date, location, recurrence_type, recurrence_interval, created_at)
        VALUES (?, ?, ?, ?, ?, ?)
        """,
        (
            title,
            due_date,
            location,
            recurrence_type,
            recurrence_interval,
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
