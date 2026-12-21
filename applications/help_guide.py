"""In-app user guide for staff (HR officers, administrators and interviewers).

Each topic's text lives in templates/applications/help/topics/<slug>.html.
``audience`` decides who sees it:

* "staff"    every staff member, interviewers included
* "managers" HR officers and administrators
* "admins"   administrators only
"""

SECTIONS = [
    ("start", "Getting started"),
    ("jobs", "Jobs"),
    ("applicants", "Applicants"),
    ("interviews", "Interviews"),
    ("offers", "Offers and talent"),
    ("insights", "Insights"),
    ("admin", "Administration"),
]

TOPICS = [
    # Getting started
    {"slug": "how-it-works", "section": "start", "audience": "staff",
     "title": "How the portal works",
     "summary": "The short version: from posting a job to a signed offer, and where each step happens."},
    {"slug": "signing-in", "section": "start", "audience": "staff",
     "title": "Signing in and your account",
     "summary": "Sign in with your email address, change your password, or reset a forgotten one."},
    {"slug": "roles", "section": "start", "audience": "staff",
     "title": "Roles and who sees what",
     "summary": "Administrator, HR officer and interviewer: what each can see and do."},
    {"slug": "finding-your-way", "section": "start", "audience": "staff",
     "title": "Finding your way round",
     "summary": "The top bar, the side menu, the dashboard, search and notifications."},
    {"slug": "common-questions", "section": "start", "audience": "managers",
     "title": "Common questions",
     "summary": "Why a job isn't showing, why an email didn't arrive, why someone can't apply, and more."},

    # Jobs
    {"slug": "departments", "section": "jobs", "audience": "managers",
     "title": "Departments",
     "summary": "Set up departments before posting jobs; they also decide which HR officers see what."},
    {"slug": "posting-a-job", "section": "jobs", "audience": "managers",
     "title": "Posting a job",
     "summary": "Write the advert, then save a draft, send it for approval, or publish it."},
    {"slug": "approving-jobs", "section": "jobs", "audience": "admins",
     "title": "Approving jobs",
     "summary": "Check jobs HR officers have submitted, then approve them or send them back with a comment."},
    {"slug": "managing-live-jobs", "section": "jobs", "audience": "managers",
     "title": "Closing, reopening and editing live jobs",
     "summary": "Stop new applications, extend a deadline, or correct a job that is already live."},

    # Applicants
    {"slug": "applicant-list", "section": "applicants", "audience": "managers",
     "title": "Working through the applicant list",
     "summary": "Stage tabs, filters, search, moving many applicants at once, and exporting to Excel."},
    {"slug": "reviewing-a-candidate", "section": "applicants", "audience": "staff",
     "title": "Reviewing a candidate",
     "summary": "The profile, documents, internal notes, history and the PDF summary."},
    {"slug": "statuses", "section": "applicants", "audience": "staff",
     "title": "What each status means",
     "summary": "Where an application sits, what moves it on, and what the candidate is told."},
    {"slug": "rejecting", "section": "applicants", "audience": "managers",
     "title": "Rejecting applicants",
     "summary": "Rejection reasons are internal; the candidate gets a polite email without them."},

    # Interviews
    {"slug": "scheduling-interviews", "section": "interviews", "audience": "managers",
     "title": "Scheduling an interview",
     "summary": "Date, format, panel and instructions; the candidate and panel get calendar invites."},
    {"slug": "interview-feedback", "section": "interviews", "audience": "staff",
     "title": "Giving interview feedback",
     "summary": "Score the candidate from 1 to 5 on four areas and make a recommendation."},
    {"slug": "interview-calendar", "section": "interviews", "audience": "staff",
     "title": "The interview list and calendar",
     "summary": "See upcoming and past interviews as a list or on a calendar."},

    # Offers and talent
    {"slug": "offer-letters", "section": "offers", "audience": "managers",
     "title": "Offer letters",
     "summary": "Create an offer for a selected candidate and follow whether they accept."},
    {"slug": "talent-pool", "section": "offers", "audience": "managers",
     "title": "The talent pool",
     "summary": "Search everyone who has registered and invite good people to apply for a job."},

    # Insights
    {"slug": "analytics", "section": "insights", "audience": "managers",
     "title": "Analytics",
     "summary": "How quickly you hire, where candidates drop out, and where they hear about you."},
    {"slug": "reports", "section": "insights", "audience": "managers",
     "title": "Reports",
     "summary": "A printable recruitment report for any period, with filters and an Excel export."},

    # Administration
    {"slug": "team-and-roles", "section": "admin", "audience": "admins",
     "title": "Adding staff and setting roles",
     "summary": "Create staff accounts, choose their role and departments, and switch access off."},
    {"slug": "email-templates", "section": "admin", "audience": "admins",
     "title": "Email templates",
     "summary": "Change the wording of the automatic emails candidates receive, using placeholders."},
]

TOPIC_INDEX = {topic["slug"]: topic for topic in TOPICS}
SECTION_NAMES = dict(SECTIONS)


def can_see(user, topic):
    audience = topic["audience"]
    if audience == "admins":
        return user.is_superuser
    if audience == "managers":
        return not user.is_interviewer
    return True


def visible_topics(user):
    return [topic for topic in TOPICS if can_see(user, topic)]


def grouped_topics(user):
    """[(section name, [topics])] in guide order, skipping empty sections."""
    topics = visible_topics(user)
    groups = []
    for key, name in SECTIONS:
        items = [t for t in topics if t["section"] == key]
        if items:
            groups.append((name, items))
    return groups


def neighbours(user, slug):
    """(previous, next) topics in reading order for this user."""
    topics = visible_topics(user)
    slugs = [t["slug"] for t in topics]
    i = slugs.index(slug)
    return (topics[i - 1] if i > 0 else None, topics[i + 1] if i + 1 < len(topics) else None)
