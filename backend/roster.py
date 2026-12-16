"""Call while holding the booking slot lock."""
from sqlalchemy import delete, insert, select, update

from store import invites, players, queue


def vacancies(db, booking, capacity, clock):
    booking_id = booking["id"]
    waiting = db.execute(select(queue).join(players).where(
        players.c.booking_id == booking_id
    ).order_by(queue.c.id)).all()
    confirmed = db.scalars(select(players.c.id).where(
        players.c.booking_id == booking_id, players.c.status == "in"
    )).all()
    remaining = capacity - len(confirmed)
    offers = {}
    for row in waiting:
        if row.expires and row.expires <= clock:
            db.execute(delete(queue).where(queue.c.id == row.id))
            db.execute(update(players).where(players.c.id == row.player_id).values(status="out"))
            continue
        expiry = row.expires
        if remaining > 0:
            remaining -= 1
            if not expiry:
                expiry = min(clock + 600, booking["starts"])
                db.execute(update(queue).where(queue.c.id == row.id).values(expires=expiry))
        offers[row.player_id] = {"position": len(offers) + 1, "expires": expiry}
    invite = db.execute(select(invites).where(invites.c.booking_id == booking_id)).first()
    if invite and (invite.expires <= clock or remaining <= 0):
        db.execute(delete(invites).where(invites.c.booking_id == booking_id))
        invite = None
    return remaining, offers, invite


def update_queue(db, player_id, status, offers):
    if status == "waiting" and player_id not in offers:
        db.execute(insert(queue).values(player_id=player_id))
    elif status != "waiting":
        db.execute(delete(queue).where(queue.c.player_id == player_id))
