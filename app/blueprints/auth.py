import re
from functools import wraps

import click
from email_validator import EmailNotValidError, validate_email
from flask import Blueprint, abort, flash, redirect, render_template, request, session, url_for
from flask.cli import with_appcontext
from flask_login import current_user, login_required, login_user, logout_user
from sqlalchemy import or_
from sqlalchemy.exc import IntegrityError
from werkzeug.security import check_password_hash, generate_password_hash

from ..extensions import db, limiter, login
from ..models import AuditLog, User, utcnow

bp = Blueprint("auth", __name__)
login.login_view = "auth.sign_in"
DUMMY_PASSWORD_HASH = generate_password_hash("unused timing fallback")


@login.user_loader
def load_user(value):
    try:
        user_id, epoch = map(int, value.split(":"))
    except (ValueError, AttributeError):
        return None
    user = db.session.get(User, user_id)
    return user if user and user.is_active and user.session_epoch == epoch else None


def admin_required(view):
    @wraps(view)
    @login_required
    def wrapped(*args, **kwargs):
        if current_user.role != "admin":
            abort(403)
        return view(*args, **kwargs)

    return wrapped


def audit(action, user_id=None):
    db.session.add(AuditLog(user_id=user_id, action=action, event_type="security"))


def identity(username, email):
    username = username.strip().lower()
    if not re.fullmatch(r"[a-z0-9_]{3,32}", username):
        raise ValueError("Use 3–32 letters, numbers or underscores for your username.")
    try:
        email = validate_email(email.strip(), check_deliverability=False).normalized.lower()
    except EmailNotValidError:
        raise ValueError("Enter a valid email address.") from None
    return username, email


def validate_password(password):
    if not 12 <= len(password) <= 128 or not password.strip():
        raise ValueError("Use a password between 12 and 128 characters.")


def ensure_unique(user):
    conflict = db.select(User.id).where(or_(User.email == user.email, User.username == user.username))
    if user.id is not None:
        conflict = conflict.where(User.id != user.id)
    with db.session.no_autoflush:
        if db.session.scalar(conflict) is not None:
            raise ValueError("That username or email is already registered.")


def create_user(username, email, password, role="user"):
    username, email = identity(username, email)
    validate_password(password)
    user = User(username=username, email=email, role=role)
    ensure_unique(user)
    user.set_password(password)
    db.session.add(user)
    db.session.flush()
    audit("account_created", user.id)
    return user


@bp.route("/register", methods=["GET", "POST"])
@limiter.limit("10 per minute", methods=["POST"])
def register():
    if current_user.is_authenticated:
        return redirect("/")
    if request.method == "POST":
        try:
            create_user(*(request.form.get(key, "") for key in ("username", "email", "password")))
            db.session.commit()
        except (ValueError, IntegrityError) as error:
            db.session.rollback()
            flash(
                str(error) if isinstance(error, ValueError) else "Registration could not be completed.",
                "error",
            )
        else:
            flash("Account created. Sign in to continue.", "success")
            return redirect(url_for("auth.sign_in"))
    return render_template("auth.html", mode="register")


@bp.route("/login", methods=["GET", "POST"])
@limiter.limit("8 per minute", methods=["POST"])
def sign_in():
    if current_user.is_authenticated:
        return redirect("/")
    if request.method == "POST":
        email = request.form.get("email", "").strip().lower()
        password = request.form.get("password", "")
        user = db.session.scalar(db.select(User).filter_by(email=email))
        valid = len(password) <= 128 and check_password_hash(
            user.password_hash if user else DUMMY_PASSWORD_HASH, password
        )
        if user and user.is_active and valid:
            session.clear()
            session.permanent = True
            login_user(user)
            user.last_login_at = utcnow()
            audit("login_succeeded", user.id)
            db.session.commit()
            return redirect("/dashboard")
        audit("login_failed")
        db.session.commit()
        flash("Email or password was incorrect.", "error")
    return render_template("auth.html", mode="login")


@bp.post("/logout")
@login_required
def sign_out():
    audit("logout", current_user.id)
    db.session.commit()
    logout_user()
    session.clear()
    return redirect("/")


@bp.route("/profile", methods=["GET", "POST"])
@login_required
@limiter.limit("8 per minute", methods=["POST"])
def profile():
    if request.method == "POST":
        action = request.form.get("action")
        old_password = request.form.get("current_password", "")
        if len(old_password) > 128 or not current_user.check_password(old_password):
            flash("Enter your current password to confirm.", "error")
            return redirect(url_for("auth.profile"))
        try:
            if action == "details":
                current_user.username, current_user.email = identity(
                    request.form.get("username", ""), request.form.get("email", "")
                )
                ensure_unique(current_user)
                audit("profile_updated", current_user.id)
            elif action == "password":
                new_password = request.form.get("password", "")
                validate_password(new_password)
                current_user.set_password(new_password)
                current_user.session_epoch += 1
                audit("password_changed", current_user.id)
            elif action == "delete" and request.form.get("confirm") == "DELETE":
                db.session.delete(current_user._get_current_object())
                audit("account_deleted")
            else:
                raise ValueError("Confirm the requested account action.")
            db.session.commit()
        except (ValueError, IntegrityError) as error:
            db.session.rollback()
            flash(
                str(error) if isinstance(error, ValueError) else "Profile update could not be saved.",
                "error",
            )
        else:
            if action in {"password", "delete"}:
                logout_user()
                session.clear()
                flash(
                    "Password updated. Sign in again." if action == "password" else "Account deleted.",
                    "success",
                )
                return redirect(url_for("auth.sign_in"))
            flash("Profile updated.", "success")
        return redirect(url_for("auth.profile"))
    return render_template("profile.html")


@click.command("create-admin")
@click.option("--username", prompt=True)
@click.option("--email", prompt=True)
@click.password_option()
@with_appcontext
def create_admin(username, email, password):
    try:
        create_user(username, email, password, role="admin")
        db.session.commit()
    except (ValueError, IntegrityError) as error:
        db.session.rollback()
        raise click.ClickException(
            str(error) if isinstance(error, ValueError) else "Account could not be created."
        ) from None
    click.echo("Administrator created.")
