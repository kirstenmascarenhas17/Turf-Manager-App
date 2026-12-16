"""Local models. No prompts, player names or payment data leave the app."""
from collections import Counter, defaultdict
from datetime import datetime
from itertools import combinations

from sqlalchemy import select

from store import IST, bookings, slots, memberships, profiles, players, ratings, availability, arrivals, results


def teams(roster):
    """Minimize differences in estimated ability and position counts."""
    if len(roster) < 2:
        return []
    def loss(indices):
        sides = [[p for i, p in enumerate(roster) if (i in indices) == left] for left in (True, False)]
        strength = [sum(p["skill"] for p in side) for side in sides]
        roles = [Counter(p["role"] for p in side if p["role"] != "Any") for side in sides]
        penalty = sum((roles[0][role]-roles[1][role])**2 * (2 if role == "Goalkeeper" else .25)
                      for role in roles[0].keys() | roles[1].keys())
        return (strength[0] - strength[1])**2 + penalty

    left = min(combinations(range(len(roster)), len(roster)//2), key=loss)
    return [[p["name"] for i, p in enumerate(roster) if (i in left) == side] for side in (True, False)]


def squad(db, booking):
    rows = db.execute(select(players.c.id, players.c.name, memberships.c.profile_id, profiles.c.position)
                      .select_from(players.outerjoin(memberships, memberships.c.player_id == players.c.id)
                                   .outerjoin(profiles, profiles.c.id == memberships.c.profile_id))
                      .where(players.c.booking_id == booking["id"], players.c.status == "in")
                      .order_by(players.c.id)).all()
    history = defaultdict(list)
    for profile, stars in db.execute(select(memberships.c.profile_id, ratings.c.stars)
            .select_from(memberships.join(ratings, ratings.c.player_id == memberships.c.player_id)
                         .join(bookings, bookings.c.id == memberships.c.booking_id))
            .where(memberships.c.profile_id.in_([r.profile_id for r in rows if r.profile_id]),
                   bookings.c.ends <= booking["starts"], bookings.c.status.in_(["confirmed", "completed"]))):
        history[profile].append(stars)
    # Two neutral performances prevent one exceptional game dominating a new profile.
    return [dict(id=r.id, name=r.name, role=r.position or "Any", samples=len(history[r.profile_id]),
                 skill=(6+sum(history[r.profile_id]))/(2+len(history[r.profile_id]))) for r in rows]


def candidates(db, booking, roster, viewer, now):
    """Rank actual open slots by maximum overlap, then proximity to the original time."""
    ids = [p["id"] for p in roster]
    counts = Counter()
    own = set()
    for player, slot in db.execute(select(availability).where(availability.c.player_id.in_(ids))):
        counts[slot] += 1
        if player == viewer:
            own.add(slot)
    busy = select(bookings.c.slot_id).where(
        (bookings.c.status.in_(["confirmed", "blocked", "completed", "no_show"])) |
        ((bookings.c.status == "held") & (bookings.c.expires > now)))
    original = datetime.fromtimestamp(booking["starts"], IST)
    options = []
    for row in db.execute(select(slots).where(slots.c.court_id == booking["court_id"],
            slots.c.starts >= max(booking["ends"], now+1), ~slots.c.id.in_(busy))):
        at = datetime.fromtimestamp(row.starts, IST)
        distance = abs(at.hour-original.hour) + 3*(at.weekday() != original.weekday())
        options.append(dict(id=row.id, starts=row.starts, votes=counts[row.id], mine=row.id in own,
                            distance=distance))
    return sorted(options, key=lambda x: (-x["votes"], x["distance"], x["starts"]))


def review(db, booking, roster, managing):
    ids = [p["id"] for p in roster]
    arrived = len(db.execute(select(arrivals).where(arrivals.c.player_id.in_(ids))).all())
    result = db.execute(select(results).where(results.c.booking_id == booking["id"])).first()
    data = dict(checked_in=arrived, score=[result.home, result.away] if result else None)
    if managing:
        marks = dict(db.execute(select(ratings).where(ratings.c.player_id.in_(ids))).all())
        data["players"] = [dict(id=p["id"], name=p["name"], stars=marks.get(p["id"])) for p in roster]
    return data


def recommend(options, history, size, hour, budget):
    """Content-based ranking with frequency-based personalization and explicit constraints."""
    choices = [s for s in options if s["status"] == "open" and s["capacity"] >= size
               and (not budget or s["price"] <= budget)]
    if not choices:
        return []
    cheapest = min(s["price"] for s in choices)
    def score(s):
        at = datetime.fromtimestamp(s["starts"], IST)
        affinity = sum((court == s["court_id"]) + (past.hour == at.hour) for court, past in history)
        return (abs(at.hour-hour) + .3*(s["capacity"]-size) + (s["price"]-cheapest)/50000
                - affinity/(len(history)+2), s["starts"], s["id"])
    return sorted(choices, key=score)[:3]


def forecast(db, court_ids, now):
    """Estimate occupancy with a beta-binomial model, pooling sparse weekday/hour groups."""
    past = defaultdict(list)
    base = []
    future = []
    occupied = {}
    cancelled = 0
    no_shows = 0
    for b in db.execute(select(bookings).where(bookings.c.court_id.in_(court_ids),
            bookings.c.starts >= now-84*86400, bookings.c.starts < now+7*86400)):
        if b.status == "no_show" and b.ends <= now:
            no_shows += 1
        if b.status == "cancelled" and b.starts < now:
            cancelled += 1
        if b.status in ("confirmed", "completed", "no_show", "blocked") or (
                b.status == "held" and b.expires > now):
            occupied[b.slot_id] = b.status
    for s in db.execute(select(slots).where(slots.c.court_id.in_(court_ids),
            slots.c.starts >= now-84*86400, slots.c.starts < now+7*86400).order_by(slots.c.starts)):
        state = occupied.get(s.id)
        if state == "blocked":
            continue
        at = datetime.fromtimestamp(s.starts, IST)
        key = (at.weekday(), at.hour)
        if s.ends <= now:
            taken = int(state in ("completed", "confirmed", "no_show"))
            past[key].append(taken)
            base.append(taken)
        elif s.starts > now:
            future.append((s.starts, key, state))
    output = dict(no_shows=no_shows, history=len(base), booked=sum(base), cancelled=cancelled, upcoming=len(future),
                  secured=sum(state == "confirmed" for _, _, state in future), expected=None, windows=[])
    if len(base) < 8 or not future:
        return output
    prior = (sum(base)+1)/(len(base)+2)
    expected = 0
    for start, key, state in future:
        sample = past[key]
        probability = (sum(sample)+4*prior)/(len(sample)+4)
        expected += 1 if state == "confirmed" else probability
        if not state and len(sample) >= 2:
            output["windows"].append(dict(starts=start, chance=round(100*probability), samples=len(sample)))
    output["expected"] = round(expected, 1)
    windows = sorted({w["starts"]: w for w in output["windows"]}.values(), key=lambda w: w["chance"])
    output["windows"] = [windows[-1], windows[0]] if windows and windows[-1]["chance"] != windows[0]["chance"] else []
    return output
