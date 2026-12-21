"""Recruitment report: filters and figures for the HR Reports page and its exports.

Applications are selected by the date they were *received*. Interviews and offers
sections use their own dates (interview date, offer issue date) within the period,
so the report answers "what happened in this period".

Everything is scoped with accounts.permissions, so HR officers limited to some
departments only ever see those.
"""

import datetime
import statistics
from collections import Counter, defaultdict
from dataclasses import dataclass, field

from django.utils import timezone

from accounts.permissions import scope_applications, scope_departments, scope_interviews, scope_jobs
from applicants.models import ApplicantProfile
from departments.models import Department
from jobs.models import Job

from .models import Application, Interview, OfferLetter, StatusChange

PIPELINE = [value for value, _, _ in Application.PIPELINE]
STAGE_INDEX = {value: i for i, value in enumerate(PIPELINE)}
SHORTLISTED, INTERVIEW, SELECTED = (STAGE_INDEX["shortlisted"], STAGE_INDEX["interview"],
                                    STAGE_INDEX["selected"])

PRESETS = (
    ("30d", "Last 30 days"),
    ("month", "This month"),
    ("quarter", "Last 3 months"),
    ("year", "This year"),
)


@dataclass
class ReportFilters:
    date_from: datetime.date
    date_to: datetime.date
    department: str = ""
    job: str = ""
    status: str = ""
    source: str = ""
    preset: str = ""
    errors: list = field(default_factory=list)

    @property
    def is_filtered(self):
        return bool(self.department or self.job or self.status or self.source)


def _parse_date(value):
    try:
        return datetime.date.fromisoformat(value)
    except (TypeError, ValueError):
        return None


def parse_filters(request):
    today = timezone.localdate()
    get = request.GET
    preset = get.get("preset", "")
    date_from, date_to = _parse_date(get.get("from")), _parse_date(get.get("to"))
    errors = []

    if preset == "month":
        date_from, date_to = today.replace(day=1), today
    elif preset == "quarter":
        date_from, date_to = today - datetime.timedelta(days=90), today
    elif preset == "year":
        date_from, date_to = today.replace(month=1, day=1), today
    elif preset == "30d" or not (date_from or date_to):
        preset = "30d" if (preset == "30d" or not (get.get("from") or get.get("to"))) else ""
        date_from, date_to = date_from or today - datetime.timedelta(days=30), date_to or today
    else:
        preset = ""
        date_from = date_from or today - datetime.timedelta(days=30)
        date_to = date_to or today

    if date_from > date_to:
        errors.append("The start date was after the end date, so they were swapped.")
        date_from, date_to = date_to, date_from

    def clean(name, allowed):
        value = get.get(name, "")
        return value if value in allowed else ""

    return ReportFilters(
        date_from=date_from,
        date_to=date_to,
        department=get.get("department", "") if get.get("department", "").isdigit() else "",
        job=get.get("job", "") if get.get("job", "").isdigit() else "",
        status=clean("status", Application.Status.values),
        source=clean("source", Application.Source.values + ["none"]),
        preset=preset,
        errors=errors,
    )


def _period_bounds(f):
    start = timezone.make_aware(datetime.datetime.combine(f.date_from, datetime.time.min))
    end = timezone.make_aware(datetime.datetime.combine(f.date_to + datetime.timedelta(days=1), datetime.time.min))
    return start, end


def filtered_applications(user, f):
    """Applications received in the period that match the filters (scoped to the user)."""
    start, end = _period_bounds(f)
    qs = scope_applications(user, Application.objects.all()).filter(applied_at__gte=start, applied_at__lt=end)
    if f.department:
        qs = qs.filter(job__department_id=f.department)
    if f.job:
        qs = qs.filter(job_id=f.job)
    if f.status:
        qs = qs.filter(status=f.status)
    if f.source == "none":
        qs = qs.filter(source="")
    elif f.source:
        qs = qs.filter(source=f.source)
    return qs


def _share_rows(counter, labels, total, top=None):
    rows = [{"label": labels.get(key) or "Not recorded", "count": n,
             "share": round(n * 100 / total) if total else 0}
            for key, n in counter.most_common(top)]
    return rows


def _days(delta):
    return delta.total_seconds() / 86400


def _fmt_days(values):
    return round(statistics.mean(values), 1) if values else None


def build_report(user, f):
    apps_qs = filtered_applications(user, f)
    apps = list(apps_qs.values(
        "id", "status", "applied_at", "source", "rejection_reason", "applicant_id",
        "job_id", "job__title", "job__reference_number", "job__department_id", "job__department__name",
    ))
    ids = [a["id"] for a in apps]
    total = len(apps)

    history = defaultdict(list)
    for change in (StatusChange.objects.filter(application_id__in=ids)
                   .values("application_id", "to_status", "changed_at").order_by("changed_at")):
        history[change["application_id"]].append(change)

    furthest, hire_days = {}, {}
    for app in apps:
        seen = [c["to_status"] for c in history[app["id"]]] + [app["status"]]
        furthest[app["id"]] = max([STAGE_INDEX[s] for s in seen if s in STAGE_INDEX] or [0])
        hired = next((c for c in history[app["id"]] if c["to_status"] == "selected"), None)
        if hired:
            hire_days[app["id"]] = _days(hired["changed_at"] - app["applied_at"])

    def reached(app, stage):
        return furthest[app["id"]] >= stage

    offers = OfferLetter.objects.filter(application_id__in=ids)
    offer_counts = Counter(offers.values_list("status", flat=True))
    accepted = offer_counts.get(OfferLetter.Status.ACCEPTED, 0)
    declined = offer_counts.get(OfferLetter.Status.DECLINED, 0)

    kpis = {
        "received": total,
        "shortlisted": sum(reached(a, SHORTLISTED) for a in apps),
        "interviewed": sum(reached(a, INTERVIEW) for a in apps),
        "selected": sum(reached(a, SELECTED) for a in apps),
        "rejected": sum(a["status"] == "rejected" for a in apps),
        "withdrawn": sum(a["status"] == "withdrawn" for a in apps),
        "in_progress": sum(a["status"] in Application.IN_PROGRESS for a in apps),
        "offers_accepted": accepted,
        "offers_declined": declined,
        "offers_pending": offer_counts.get(OfferLetter.Status.PENDING, 0),
        "acceptance_rate": round(accepted * 100 / (accepted + declined)) if accepted + declined else None,
        "avg_time_to_hire": _fmt_days(list(hire_days.values())),
        "applicants": len({a["applicant_id"] for a in apps}),
    }

    # ---- By job ----
    jobs = {}
    for app in apps:
        row = jobs.setdefault(app["job_id"], {
            "job_id": app["job_id"], "title": app["job__title"], "reference": app["job__reference_number"],
            "department": app["job__department__name"], "total": 0, "shortlisted": 0, "interviewed": 0,
            "selected": 0, "rejected": 0, "tth": [],
        })
        row["total"] += 1
        row["shortlisted"] += reached(app, SHORTLISTED)
        row["interviewed"] += reached(app, INTERVIEW)
        row["selected"] += reached(app, SELECTED)
        row["rejected"] += app["status"] == "rejected"
        if app["id"] in hire_days:
            row["tth"].append(hire_days[app["id"]])
    by_job = sorted(jobs.values(), key=lambda r: (-r["total"], r["title"]))
    for row in by_job:
        row["share"] = round(row["total"] * 100 / total) if total else 0
        row["avg_tth"] = _fmt_days(row.pop("tth"))

    # ---- By department ----
    departments = {}
    for app in apps:
        row = departments.setdefault(app["job__department_id"], {
            "name": app["job__department__name"], "total": 0, "selected": 0, "rejected": 0, "jobs": set()})
        row["total"] += 1
        row["selected"] += reached(app, SELECTED)
        row["rejected"] += app["status"] == "rejected"
        row["jobs"].add(app["job_id"])
    by_department = sorted(departments.values(), key=lambda r: (-r["total"], r["name"]))
    for row in by_department:
        row["share"] = round(row["total"] * 100 / total) if total else 0
        row["jobs"] = len(row["jobs"])
        row["conversion"] = round(row["selected"] * 100 / row["total"]) if row["total"] else 0

    # ---- Current stage, sources, reasons ----
    by_status = _share_rows(Counter(a["status"] for a in apps), dict(Application.Status.choices), total)
    by_source = _share_rows(Counter(a["source"] for a in apps), dict(Application.Source.choices), total)
    rejected = [a for a in apps if a["status"] == "rejected"]
    by_reason = _share_rows(Counter(a["rejection_reason"] for a in rejected),
                            dict(Application.RejectionReason.choices), len(rejected))

    # ---- Applicant profile (aggregate only) ----
    profiles = ApplicantProfile.objects.filter(id__in={a["applicant_id"] for a in apps}).values("gender", "county")
    profiles = list(profiles)
    by_gender = _share_rows(Counter(p["gender"] or "" for p in profiles),
                            dict(ApplicantProfile.GENDER_CHOICES), len(profiles))
    county_counter = Counter((p["county"] or "").strip().title() for p in profiles)
    by_county = _share_rows(county_counter, {k: k for k in county_counter if k}, len(profiles), top=10)

    # ---- Interviews and offers dated in the period ----
    interviews = scope_interviews(user, Interview.objects.filter(
        interview_date__range=(f.date_from, f.date_to)))
    offers_in_period = OfferLetter.objects.filter(
        application__in=scope_applications(user, Application.objects.all()),
        issued_at__gte=_period_bounds(f)[0], issued_at__lt=_period_bounds(f)[1])
    for name in ("department", "job"):
        value = getattr(f, name)
        if value:
            key = "job__department_id" if name == "department" else "job_id"
            interviews = interviews.filter(**{f"application__{key}": value})
            offers_in_period = offers_in_period.filter(**{f"application__{key}": value})
    interviews = (interviews.select_related("application__applicant__user", "application__job")
                  .prefetch_related("panel", "application__feedback").order_by("interview_date", "interview_time"))
    offers_in_period = offers_in_period.select_related(
        "application__applicant__user", "application__job").order_by("-issued_at")

    return {
        "kpis": kpis,
        "by_job": by_job,
        "by_department": by_department,
        "by_status": by_status,
        "by_source": by_source,
        "by_reason": by_reason,
        "rejected_total": len(rejected),
        "by_gender": by_gender,
        "by_county": by_county,
        "profiles_total": len(profiles),
        "interviews": list(interviews),
        "offers": list(offers_in_period),
    }


def filter_options(user):
    return {
        "departments": scope_departments(user, Department.objects.order_by("name")),
        "jobs": scope_jobs(user, Job.objects.select_related("department").order_by("title")),
        "statuses": Application.Status.choices,
        "sources": Application.Source.choices,
        "presets": PRESETS,
    }
