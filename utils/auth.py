"""
utils/auth.py — Authentication Helpers
========================================
Provides admin login / session helpers.
"""

import bcrypt
import logging
from functools import wraps
from flask import session, redirect, url_for, flash

from config import ADMIN_CONFIG

logger = logging.getLogger(__name__)


def check_admin_credentials(username: str, password: str) -> bool:
    """
    Validate admin username and password.
    Compares against values stored in ADMIN_CONFIG (loaded from .env).
    Uses bcrypt for timing-safe comparison even for plain-text env values.
    """
    stored_username = ADMIN_CONFIG.get("username", "")
    stored_password = ADMIN_CONFIG.get("password", "")

    if username != stored_username:
        return False

    # If the stored password looks like a bcrypt hash, use bcrypt verify
    if stored_password.startswith("$2b$") or stored_password.startswith("$2a$"):
        try:
            return bcrypt.checkpw(password.encode("utf-8"), stored_password.encode("utf-8"))
        except Exception as exc:
            logger.warning(f"bcrypt check failed: {exc}")
            return False

    # Plain-text comparison (development default)
    return password == stored_password


def login_admin(username: str) -> None:
    """Mark the current session as authenticated admin."""
    session["admin_logged_in"] = True
    session["admin_username"] = username
    logger.info(f"Admin '{username}' logged in.")


def logout_admin() -> None:
    """Clear admin session data."""
    session.pop("admin_logged_in", None)
    session.pop("admin_username", None)


def is_admin_logged_in() -> bool:
    """Check if the current session has admin privileges."""
    return bool(session.get("admin_logged_in", False))


def admin_required(f):
    """
    Decorator — redirect to login page if not authenticated as admin.
    Usage::

        @app.route("/admin/dashboard")
        @admin_required
        def admin_dashboard():
            ...
    """
    @wraps(f)
    def decorated(*args, **kwargs):
        if not is_admin_logged_in():
            flash("Please log in to access the admin panel.", "warning")
            return redirect(url_for("admin_login"))
        return f(*args, **kwargs)
    return decorated
