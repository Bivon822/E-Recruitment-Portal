"""Default wording for the automatic applicant emails.

HR can edit these in the app (HR > Settings > Email templates); the defaults are
seeded by a migration and used as a fallback if a template row is missing.

Placeholders in {curly_braces} are replaced when the email is sent. Unknown
placeholders are left as-is so a typo never breaks sending.
"""

PLACEHOLDERS = {
    "applicant_name": "Applicant's first name (\"Candidate\" if they haven't added one)",
    "applicant_full_name": "Applicant's full name",
    "job_title": "Job title",
    "job_reference": "Job reference number",
    "application_number": "Application number, e.g. APP-2026-00042",
    "portal_link": "Link to the applicant's application page",
    "interview_date": "Interview date (interview email only)",
    "interview_time": "Interview start time",
    "interview_duration": "Interview length, e.g. 1 hour or 45 minutes",
    "interview_mode": "In person / Video call / Phone call",
    "interview_location": "Room, address or meeting link",
    "interview_notes": "HR's additional instructions, or the default for the interview format if none were entered",
    "organisation": "Organisation name",
}

# Used for {interview_notes} when HR leaves "Additional instructions" empty.
DEFAULT_INTERVIEW_INSTRUCTIONS = {
    "in_person": "Please arrive 10 minutes early and bring your national ID and original certificates.",
    "video": "Please join a few minutes early and check your camera, microphone and internet connection.",
    "phone": "We will call you on the phone number in your profile at the scheduled time. "
             "Please make sure you can be reached.",
}

DEFAULTS = {
    "application_received": (
        "Application received: {job_title}",
        """Dear {applicant_name},

Thank you for applying for the position of {job_title} (ref {job_reference}).

Your application number is {application_number}. The hiring team will review applications after the closing date, and you can follow the status of your application at any time here:
{portal_link}

Kind regards,
The Recruitment Team
{organisation}""",
    ),
    "shortlisted": (
        "Good news: you've been shortlisted for {job_title}",
        """Dear {applicant_name},

We're pleased to let you know that you have been shortlisted for the position of {job_title} (application {application_number}).

If you are invited to an interview, you'll receive the details by email and in the portal:
{portal_link}

Kind regards,
The Recruitment Team
{organisation}""",
    ),
    "rejected": (
        "Your application for {job_title}",
        """Dear {applicant_name},

Thank you for your interest in the position of {job_title} and for the time you invested in your application.

After careful consideration, we have decided not to move forward with your application on this occasion. We encourage you to apply for future roles that match your skills and experience.

We wish you every success.

Kind regards,
The Recruitment Team
{organisation}""",
    ),
    "interview_invitation": (
        "Interview invitation: {job_title}",
        """Dear {applicant_name},

We are pleased to invite you to an interview for the position of {job_title}.

Date: {interview_date}
Time: {interview_time} ({interview_duration})
Format: {interview_mode}
Where: {interview_location}

What you need to know:
{interview_notes}

A calendar invitation is attached. Please let us know if you are unable to attend.

Kind regards,
The Recruitment Team
{organisation}""",
    ),
    "offer_letter": (
        "Offer of employment: {job_title}",
        """Dear {applicant_name},

Congratulations! We are delighted to offer you the position of {job_title}.

Your offer letter is attached. Please review it and accept or decline the offer in the portal:
{portal_link}

Kind regards,
The Recruitment Team
{organisation}""",
    ),
}
