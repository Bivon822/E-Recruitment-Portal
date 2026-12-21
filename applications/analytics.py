"""Hiring analytics, computed from applications and their status history.

The "funnel" counts how many applications ever *reached* each stage (using the
furthest stage seen in the history or the current status), so conversion and
drop-off rates stay correct after candidates move on or are rejected.
"""

import datetime
import statistics
from collections import Counter, defaultdict

from django.db.models import Count
from django.utils import timezone

from accounts.permissions import scope_applications

from .models import Application, OfferLetter, StatusChange

PIPELINE = [value for value, _, _ in Application.PIPELINE]
STAGE_LABELS = dict(Application.Status.choices)


def _days(delta):
    return delta.total_seconds() / 86400


def _summary(values):
    if not values:
        return None
    return {"average": round(statistics.mean(values), 1), "median": round(statistics.median(values), 1),
            "count": len(values)}


def _bars(counter, labels, total):
    rows = [
        {"label": labels.get(key, "Not recorded") if key else "Not recorded", "count": n,
         "percent": round(n * 100 / total) if total else 0}
        for key, n in counter.most_common()
    ]
    top = max([r["count"] for r in rows] or [1])
    for row in rows:
        row["width"] = round(row["count"] * 100 / top)
    return rows


def build_report(user, days=None, job_id=None):
    applications = scope_applications(user, Application.objects.all())
    if days:
        applications = applications.filter(applied_at__gte=timezone.now() - datetime.timedelta(days=days))
    if job_id:
        applications = applications.filter(job_id=job_id)

    apps = list(applications.values("id", "status", "applied_at", "job_id", "job__title", "source",
                                     "rejection_reason"))
    ids = [a["id"] for a in apps]
    total = len(apps)

    history = defaultdict(list)
    for change in (StatusChange.objects.filter(application_id__in=ids)
                   .values("application_id", "to_status", "changed_at").order_by("changed_at")):
        history[change["application_id"]].append(change)

    # ---- Funnel: furthest pipeline stage each application reached ----
    furthest = {}
    time_to_hire, time_to_review = [], []
    for app in apps:
        seen = [c["to_status"] for c in history[app["id"]]] + [app["status"]]
        indexes = [PIPELINE.index(s) for s in seen if s in PIPELINE]
        furthest[app["id"]] = max(indexes or [0])

        changes = history[app["id"]]
        first_review = next((c for c in changes if c["to_status"] != Application.Status.SUBMITTED), None)
        if first_review:
            time_to_review.append(_days(first_review["changed_at"] - app["applied_at"]))
        hired = next((c for c in changes if c["to_status"] == Application.Status.SELECTED), None)
        if hired:
            time_to_hire.append(_days(hired["changed_at"] - app["applied_at"]))

    funnel = []
    previous = None
    for index, value in enumerate(PIPELINE):
        reached = sum(1 for i in furthest.values() if i >= index)
        funnel.append({
            "value": value,
            "label": STAGE_LABELS[value],
            "reached": reached,
            "percent_of_total": round(reached * 100 / total) if total else 0,
            "conversion": round(reached * 100 / previous) if previous else None,
            "drop_off": (previous - reached) if previous is not None else None,
        })
        previous = reached

    # ---- Offers ----
    offers = OfferLetter.objects.filter(application_id__in=ids)
    offer_counts = dict(offers.values_list("status").annotate(n=Count("id")).order_by())
    accepted = offer_counts.get(OfferLetter.Status.ACCEPTED, 0)
    declined = offer_counts.get(OfferLetter.Status.DECLINED, 0)

    # ---- Sources & rejection reasons ----
    sources = _bars(Counter(a["source"] for a in apps), dict(Application.Source.choices), total)
    rejected = [a for a in apps if a["status"] == Application.Status.REJECTED]
    reasons = _bars(Counter(a["rejection_reason"] for a in rejected), dict(Application.RejectionReason.choices),
                    len(rejected))

    # ---- Weekly trend: last 12 weeks ----
    today = timezone.localdate()
    this_monday = today - datetime.timedelta(days=today.weekday())
    weeks = [this_monday - datetime.timedelta(weeks=n) for n in range(11, -1, -1)]
    per_week = Counter()
    for app in apps:
        day = timezone.localtime(app["applied_at"]).date()
        per_week[day - datetime.timedelta(days=day.weekday())] += 1
    week_max = max([per_week[w] for w in weeks] or [1]) or 1
    weekly = [{"week": w, "count": per_week[w], "height": round(per_week[w] * 100 / week_max)} for w in weeks]

    # ---- Per job ----
    per_job = defaultdict(lambda: {"title": "", "total": 0, "in_progress": 0, "hired": 0, "rejected": 0, "tth": []})
    hire_days = {}
    for app in apps:
        hired = next((c for c in history[app["id"]] if c["to_status"] == Application.Status.SELECTED), None)
        if hired:
            hire_days[app["id"]] = _days(hired["changed_at"] - app["applied_at"])
    for app in apps:
        row = per_job[app["job_id"]]
        row["job_id"] = app["job_id"]
        row["title"] = app["job__title"]
        row["total"] += 1
        row["in_progress"] += app["status"] in Application.IN_PROGRESS
        row["hired"] += app["status"] == Application.Status.SELECTED
        row["rejected"] += app["status"] == Application.Status.REJECTED
        if app["id"] in hire_days:
            row["tth"].append(hire_days[app["id"]])
    jobs = sorted(per_job.values(), key=lambda r: -r["total"])
    for row in jobs:
        row["avg_tth"] = round(statistics.mean(row["tth"]), 1) if row["tth"] else None

    return {
        "total": total,
        "hired": sum(1 for a in apps if a["status"] == Application.Status.SELECTED),
        "in_progress": sum(1 for a in apps if a["status"] in Application.IN_PROGRESS),
        "time_to_hire": _summary(time_to_hire),
        "time_to_review": _summary(time_to_review),
        "offers": {"accepted": accepted, "declined": declined,
                   "pending": offer_counts.get(OfferLetter.Status.PENDING, 0),
                   "acceptance_rate": round(accepted * 100 / (accepted + declined)) if accepted + declined else None},
        "funnel": funnel,
        "sources": sources,
        "reasons": reasons,
        "rejected_total": len(rejected),
        "weekly": weekly,
        "jobs": jobs,
    }
