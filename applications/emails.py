"""Templated applicant emails and calendar invitations.

Wording comes from EmailTemplate rows that HR can edit; see email_defaults.py
for the placeholders. Sending never raises: failures are logged so a mail
outage can't break an HR action.
"""

import datetime
import logging
import re

from django.conf import settings
from django.core.mail import EmailMultiAlternatives
from django.template.loader import render_to_string
from django.urls import reverse
from django.utils import timezone
from django.utils.html import linebreaks, urlize

from .email_defaults import DEFAULT_INTERVIEW_INSTRUCTIONS, DEFAULTS

logger = logging.getLogger(__name__)


class _KeepUnknown(dict):
    """format_map() helper: leave unknown {placeholders} untouched."""

    def __missing__(self, key):
        return "{" + key + "}"


def _fill(text, context):
    try:
        text = text.format_map(_KeepUnknown(context))
    except (ValueError, IndexError):
        # A stray "{" in the template: send it unformatted rather than fail.
        logger.warning("Email template contains invalid placeholders; sent unformatted.")
    # Empty optional placeholders (e.g. interview notes) leave gaps; tidy them.
    return re.sub(r"\n{3,}", "\n\n", text).strip()


def absolute_url(path):
    return settings.SITE_URL.rstrip("/") + path


def application_context(application, **extra):
    user = application.applicant.user
    context = {
        # "Dear Candidate" rather than an email prefix when no first name is set.
        "applicant_name": user.first_name.strip() or "Candidate",
        "applicant_full_name": user.display_name,
        "job_title": application.job.title,
        "job_reference": application.job.reference_number,
        "application_number": application.reference,
        "portal_link": absolute_url(reverse("my_application_detail", args=[application.id])),
        "organisation": settings.ORGANISATION_NAME,
    }
    context.update(extra)
    return context


def interview_instructions(interview):
    """HR's own instructions, or a sensible default for the interview format."""
    return (interview.notes or "").strip() or DEFAULT_INTERVIEW_INSTRUCTIONS.get(interview.mode, "")


def format_duration(minutes):
    minutes = minutes or 60
    hours, mins = divmod(minutes, 60)
    if hours and mins:
        return f"{hours} hour{'s' if hours > 1 else ''} {mins} minutes"
    if hours:
        return f"{hours} hour{'s' if hours > 1 else ''}" if hours > 1 else "1 hour"
    return f"{mins} minutes"


def interview_context(interview):
    local = timezone.localtime(interview.starts_at)
    return {
        "interview_date": local.strftime("%A, %d %B %Y"),
        "interview_time": local.strftime("%I:%M %p").lstrip("0"),
        "interview_duration": format_duration(interview.duration_minutes),
        "interview_mode": interview.get_mode_display(),
        "interview_location": interview.where,
        "interview_notes": interview_instructions(interview),
    }


def render_email(key, context):
    """Return (subject, text, html) for a template key, or None if it's switched off."""
    from .models import EmailTemplate

    template = EmailTemplate.objects.filter(key=key).first()
    if template is not None:
        if not template.is_active:
            return None
        subject, body = template.subject, template.body
    else:
        subject, body = DEFAULTS[key]

    subject = " ".join(_fill(subject, context).split())  # one line, no header injection
    text = _fill(body, context)
    html = render_to_string("emails/layout.html", {
        "body_html": linebreaks(urlize(text, nofollow=True, autoescape=True)),
        "organisation": settings.ORGANISATION_NAME,
        "subject": subject,
    })
    return subject, text, html


def send_templated_email(key, recipient, context, attachments=()):
    if not recipient:
        return False
    try:
        rendered = render_email(key, context)
        if rendered is None:
            return False
        subject, text, html = rendered
        message = EmailMultiAlternatives(subject, text, settings.DEFAULT_FROM_EMAIL, [recipient])
        message.attach_alternative(html, "text/html")
        for name, content, mimetype in attachments:
            message.attach(name, content, mimetype)
        message.send()
        return True
    except Exception:
        logger.exception("Failed to send '%s' email", key)
        return False


def send_plain_email(subject, body, recipients, attachments=()):
    """Internal emails (e.g. to interview panel members)."""
    recipients = [r for r in recipients if r]
    if not recipients:
        return False
    try:
        message = EmailMultiAlternatives(subject, body, settings.DEFAULT_FROM_EMAIL, recipients)
        for name, content, mimetype in attachments:
            message.attach(name, content, mimetype)
        message.send()
        return True
    except Exception:
        logger.exception("Failed to send internal email '%s'", subject)
        return False


# ---------------- Calendar invitation (.ics) ----------------

def _ics_escape(value):
    return (str(value or "").replace("\\", "\\\\").replace(";", "\\;").replace(",", "\\,")
            .replace("\r\n", "\\n").replace("\n", "\\n"))


def _ics_fold(line):
    # RFC 5545: lines longer than 75 octets are folded with CRLF + space.
    out = []
    while len(line.encode("utf-8")) > 74:
        cut = 74
        while len(line[:cut].encode("utf-8")) > 74:
            cut -= 1
        out.append(line[:cut])
        line = " " + line[cut:]
    out.append(line)
    return "\r\n".join(out)


def interview_ics(interview):
    """Calendar file for an interview (works with Outlook, Google and Apple calendars)."""
    application = interview.application
    start = interview.starts_at.astimezone(datetime.timezone.utc)
    end = start + datetime.timedelta(minutes=interview.duration_minutes or 60)
    stamp = timezone.now().astimezone(datetime.timezone.utc)
    fmt = "%Y%m%dT%H%M%SZ"

    description = "\n".join(filter(None, [
        f"Interview for {application.job.title} ({application.job.reference_number})",
        f"Candidate: {application.applicant.user.display_name}",
        f"Format: {interview.get_mode_display()}",
        f"Meeting link: {interview.meeting_link}" if interview.meeting_link else "",
        interview_instructions(interview),
    ]))

    lines = [
        "BEGIN:VCALENDAR",
        "VERSION:2.0",
        "PRODID:-//E-Recruitment Portal//Interviews//EN",
        "CALSCALE:GREGORIAN",
        "METHOD:PUBLISH",
        "BEGIN:VEVENT",
        f"UID:interview-{interview.id}@e-recruitment",
        f"DTSTAMP:{stamp:{fmt}}",
        f"SEQUENCE:{int(stamp.timestamp())}",
        f"DTSTART:{start:{fmt}}",
        f"DTEND:{end:{fmt}}",
        f"SUMMARY:{_ics_escape('Interview: ' + application.job.title)}",
        f"LOCATION:{_ics_escape(interview.where)}",
        f"DESCRIPTION:{_ics_escape(description)}",
    ]
    if interview.meeting_link:
        lines.append(f"URL:{interview.meeting_link}")
    lines += ["END:VEVENT", "END:VCALENDAR"]
    return ("\r\n".join(_ics_fold(line) for line in lines) + "\r\n").encode("utf-8")
