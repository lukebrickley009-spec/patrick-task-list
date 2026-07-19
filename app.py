import os
import sqlite3
from datetime import date, datetime, timedelta
from urllib.parse import urlencode

from flask import Flask, flash, g, redirect, render_template, request, url_for


DATABASE = os.path.join(os.path.dirname(__file__), "tasks.db")
URGENCY_ORDER = ("High", "Medium", "Low")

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


def init_db():
    db = get_db()
    db.execute(
        """
        CREATE TABLE IF NOT EXISTS tasks (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            title TEXT NOT NULL,
            urgency TEXT NOT NULL CHECK (urgency IN ('High', 'Medium', 'Low')),
            is_recurring INTEGER NOT NULL DEFAULT 0,
            created_at TEXT NOT NULL
        )
        """
    )
    db.commit()


def build_google_calendar_url(task):
    today = date.today()
    tomorrow = today + timedelta(days=1)
    params = {
        "action": "TEMPLATE",
        "text": task["title"],
        "dates": f"{today:%Y%m%d}/{tomorrow:%Y%m%d}",
        "details": (
            f"Urgency: {task['urgency']}\n"
            f"Type: {'Recurring' if task['is_recurring'] else 'One-time'}"
        ),
    }
    return "https://calendar.google.com/calendar/render?" + urlencode(params)


def fetch_grouped_tasks():
    db = get_db()
    rows = db.execute(
        """
        SELECT id, title, urgency, is_recurring, created_at
        FROM tasks
        ORDER BY
            CASE urgency
                WHEN 'High' THEN 1
                WHEN 'Medium' THEN 2
                WHEN 'Low' THEN 3
            END,
            created_at DESC
        """
    ).fetchall()

    grouped = {urgency: [] for urgency in URGENCY_ORDER}
    for row in rows:
        grouped[row["urgency"]].append(row)
    return grouped


@app.route("/")
def index():
    init_db()
    return render_template(
        "index.html",
        grouped_tasks=fetch_grouped_tasks(),
        urgency_options=URGENCY_ORDER,
        calendar_url_for_task=build_google_calendar_url,
    )


@app.route("/tasks", methods=["POST"])
def add_task():
    init_db()
    title = request.form.get("title", "").strip()
    urgency = request.form.get("urgency", "Medium")
    is_recurring = 1 if request.form.get("is_recurring") == "on" else 0

    if not title:
        flash("Task title is required.", "error")
        return redirect(url_for("index"))

    if urgency not in URGENCY_ORDER:
        flash("Choose a valid urgency.", "error")
        return redirect(url_for("index"))

    db = get_db()
    db.execute(
        """
        INSERT INTO tasks (title, urgency, is_recurring, created_at)
        VALUES (?, ?, ?, ?)
        """,
        (title, urgency, is_recurring, datetime.utcnow().isoformat()),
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
