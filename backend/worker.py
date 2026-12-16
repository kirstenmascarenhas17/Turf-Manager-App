"""Durable reminder jobs with a local delivery log."""
import argparse
import time

from sqlalchemy import insert, select, update

from store import bookings, players, reminders, transaction


def schedule(db, booking):
    for hours in (24, 3):
        due = booking["starts"] - hours * 3600
        if due > time.time():
            db.execute(insert(reminders).values(booking_id=booking["id"], hours=hours, due=due))


def preview(message):
    return message


def run_due(clock, deliver=preview):
    with transaction() as db:
        jobs = db.execute(select(reminders).where(
            reminders.c.status == "pending", reminders.c.due <= clock,
        ).order_by(reminders.c.due).limit(100).with_for_update(skip_locked=True)).all()
        for job in jobs:
            booking = db.execute(select(bookings).where(bookings.c.id == job.booking_id)).one()
            changes = {"status": "skipped"}
            if booking.status == "confirmed" and booking.starts > clock:
                going = db.execute(select(players.c.id).where(
                    players.c.booking_id == booking.id, players.c.status == "in",
                )).all()
                action = "Confirm your spot" if job.hours == 24 else "Check your share before kick-off"
                changes["attempts"] = job.attempts + 1
                try:
                    message = deliver(f"{action} · {len(going)} players in")
                    changes.update(status="previewed", message=message)
                except OSError:
                    changes.update(status="failed" if job.attempts >= 2 else "pending",
                                   due=clock + 60 * 2 ** job.attempts)
            db.execute(update(reminders).where(reminders.c.id == job.id).values(**changes))
        return len(jobs)


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("--once", action="store_true")
    options = parser.parse_args()
    while True:
        run_due(int(time.time()))
        if options.once:
            break
        time.sleep(30)
