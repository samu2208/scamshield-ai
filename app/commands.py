import click
from flask.cli import with_appcontext

from .blueprints.scanner import registry
from .extensions import db
from .models import Scan, User
from .services.inference import analyse
from .services.records import store_scan

EXAMPLES = {
    "job": {
        "title": "Remote part-time assistant",
        "company": "North Grove Example",
        "description": "Guaranteed job with no interview. An onboarding fee is due before joining.",
    },
    "message": {"text": "Meet me at the library after class. I can bring the notebook."},
    "upi": {"text": "Approve the collect request immediately to receive your refund."},
    "email": {
        "sender": "Example Support <support@example.org>",
        "reply_to": "lab@example.net",
        "subject": "Urgent account notice",
        "body": "Confirm your password to avoid a locked account.",
    },
    "url": {"url": "https://example.org"},
    "auto": {"text": "Your parcel is held. Pay the customs fee today to reschedule delivery."},
}


@click.command("seed-demo")
@click.option("--email", required=True, help="Existing demo account that will own the example scans.")
@with_appcontext
def seed_demo(email):
    user = db.session.scalar(db.select(User).filter_by(email=email.strip().lower()))
    if not user:
        raise click.ClickException("Create the demo account before seeding its scans.")
    added = 0
    for kind, payload in EXAMPLES.items():
        result, manifest = analyse(kind, payload, registry())
        result["preview"] = "Synthetic demonstration · " + result["preview"]
        existing = db.session.scalar(
            db.select(Scan.id)
            .filter_by(user_id=user.id, scanner_type=kind, redacted_input=result["preview"])
            .limit(1)
        )
        if not existing:
            store_scan(user.id, result, manifest)
            added += 1
    click.echo(f"Saved {added} synthetic demonstration scans.")
