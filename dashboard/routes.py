"""Dashboard routes: login, device/domain views, analytics, CSV export."""

from __future__ import annotations

import functools
from datetime import date

from flask import (
    Blueprint,
    current_app,
    flash,
    redirect,
    render_template,
    request,
    send_file,
    session,
    url_for,
)

from dashboard.auth import (
    is_dashboard_configured,
    set_dashboard_password,
    verify_dashboard_password,
)


def login_required(view):
    @functools.wraps(view)
    def wrapped(*args, **kwargs):
        if not session.get("authenticated"):
            return redirect(url_for("dashboard.login"))
        return view(*args, **kwargs)

    return wrapped


def build_routes() -> Blueprint:
    bp = Blueprint("dashboard", __name__, template_folder="templates")

    @bp.route("/login", methods=["GET", "POST"])
    def login():
        storage = current_app.config["MWT_STORAGE"]
        if not is_dashboard_configured(storage):
            return render_template(
                "login.html",
                error=(
                    "No dashboard password is configured. Run "
                    "'python main.py set-dashboard-password' on the server."
                ),
            )
        if request.method == "POST":
            password = request.form.get("password", "")
            if verify_dashboard_password(storage, password):
                session.clear()
                session["authenticated"] = True
                return redirect(url_for("dashboard.index"))
            flash("Invalid password.")
        return render_template("login.html", error=None)

    @bp.route("/logout", methods=["POST"])
    def logout():
        session.clear()
        return redirect(url_for("dashboard.login"))

    @bp.route("/")
    @login_required
    def index():
        statistics = current_app.config["MWT_STATISTICS"]
        return render_template(
            "dashboard.html",
            summary=statistics.dashboard_summary(),
            recent_events=statistics.recent_events(limit=25),
        )

    @bp.route("/devices", methods=["GET", "POST"])
    @login_required
    def devices():
        device_manager = current_app.config["MWT_DEVICE_MANAGER"]
        if request.method == "POST":
            action = request.form.get("action")
            if action == "add":
                device_manager.register(
                    request.form["name"],
                    request.form["mac"],
                    request.form.get("ip") or None,
                    description=request.form.get("description", ""),
                )
            elif action == "toggle":
                device_id = int(request.form["device_id"])
                enabled = request.form.get("enabled") == "1"
                device_manager.enable(device_id, enabled)
            elif action == "delete":
                device_manager.remove(int(request.form["device_id"]))
            return redirect(url_for("dashboard.devices"))
        return render_template("devices.html", devices=device_manager.devices())

    @bp.route("/domains")
    @login_required
    def domains():
        statistics = current_app.config["MWT_STATISTICS"]
        device_id = request.args.get("device_id", type=int)
        domain_filter = request.args.get("domain") or None
        top_domains = statistics.top_domains(limit=50, device_id=device_id)
        if domain_filter:
            top_domains = [
                row for row in top_domains if domain_filter in row["domain"]
            ]
        return render_template(
            "domains.html",
            domains=top_domains,
            devices=current_app.config["MWT_DEVICE_MANAGER"].devices(),
            selected_device_id=device_id,
            domain_filter=domain_filter or "",
        )

    @bp.route("/analytics")
    @login_required
    def analytics():
        statistics = current_app.config["MWT_STATISTICS"]
        return render_template(
            "analytics.html",
            hourly_counts=statistics.hourly_counts(),
            top_domains=statistics.top_domains(limit=10),
            device_activity=statistics.device_activity(),
        )

    @bp.route("/export/<kind>")
    @login_required
    def export(kind: str):
        exporter = current_app.config["MWT_CSV_EXPORTER"]
        if kind == "today":
            path = exporter.export_day(date.today())
        elif kind == "week":
            path = exporter.export_week(date.today())
        elif kind == "all":
            path = exporter.export_all()
        else:
            return ("Unknown export kind", 404)
        return send_file(path, as_attachment=True, download_name=path.name)

    return bp
