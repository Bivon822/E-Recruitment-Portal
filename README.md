# E-Recruitment Portal

A full-stack **recruitment management system** built with Django. It runs the whole hiring process in one place, from posting a job to a signed offer, for three groups of people:

* **Candidates** find jobs, apply with a reusable profile and follow their progress live.
* **HR teams** review applicants, schedule panel interviews, collect scores, send offers and report on hiring.
* **Administrators** approve jobs, manage staff and roles, and control the wording of automatic emails.

![HR dashboard](screenshots/hr_dashboard.png)

---

## The problem it solves

Hiring by email and spreadsheet means lost CVs, candidates who never hear back, interview scores scattered across notes, and no reliable answer to "how long does it take us to hire?". This portal gives every application a clear status and a full history, keeps candidates informed automatically, and gives HR the tools and reports to hire faster and more fairly.

---

## 🚀 Features

### 👤 For candidates

* Register and sign in with an **email address**; password reset by email.
* **Reusable profile:** personal details, education, experience, certifications, referees, CV and ID. A completeness checker shows what's missing before they can apply.
* **Job search** by keyword, department, job type and location, with "days left" deadline badges.
* **One-click apply** with a unique application number (e.g. `APP-2026-00024`) and a confirmation page.
* **Live progress tracker:** Submitted → Under review → Shortlisted → Interview → Offer.
* **Email and in-app notifications** at key steps; interview invitations include a calendar (`.ics`) file.
* **Offer letters:** download the PDF and accept or decline online.
* Withdraw an application before a final decision.

### 🏢 For HR teams

* **Dashboard:** hiring pipeline, recent applications, upcoming interviews, feedback you owe, offers awaiting reply and jobs closing soon.
* **Job management with approvals:** HR officers draft jobs and submit them; administrators approve them or send them back with comments.
* **Applicant tracking:** stage tabs, search and filters, bulk status updates, internal notes, full status history, and CSV export.
* **Internal rejection reasons:** recorded for reporting, never shown to the candidate.
* **Interview scheduling:** in person, video or phone, with an interview panel, optional instructions (with sensible defaults), a live email preview and calendar invites for the candidate and panel.
* **Structured interview feedback:** each panel member scores four areas (1–5) and gives a hire recommendation; scores are averaged automatically.
* **Offer letters** generated as PDF and tracked (pending, accepted, declined).
* **Talent pool:** search everyone who has registered by skills, qualification or county, and invite them to apply for a new job.
* **Analytics:** time to hire, time to first review, stage conversion, offer acceptance, weekly trend, candidate sources and rejection reasons.
* **Reports:** filter by period, department, job, stage and source. Includes summary figures, tables by job and department, interviews and offers. Print-ready A4 / Save as PDF, plus Excel (CSV) export.
* **Built-in user guide:** a searchable help centre with 22 step-by-step topics, opened from the book icon in the top bar.

### 🛡️ For administrators

* **Role-based access:** Administrator, HR officer and Interviewer. HR officers can be limited to specific departments, and the limit applies everywhere (lists, exports, analytics and reports).
* **Team & roles:** add staff, set roles and departments, and deactivate accounts without losing their history.
* **Editable email templates** with placeholders (e.g. `{applicant_name}`, `{job_title}`), a preview and "send test to me".

### 💬 Help chat

A simple rule-based chat assistant answers common questions about registering, applying, profiles and application status.

---

## 👥 Roles

| Role | Can |
| --- | --- |
| **Applicant** | Build a profile, apply for jobs, track progress, respond to offers |
| **Interviewer** | See interviews they are on the panel for, view those candidates, give feedback |
| **HR officer** | Draft and submit jobs, manage applicants and interviews, send offers, use analytics and reports (optionally limited to some departments) |
| **Administrator** | Everything, including publishing/approving jobs, managing staff and editing email templates |

---

## 🔒 Security

* Secrets and settings come from environment variables (`.env`), never from code.
* Server-side permission checks on every HR action, scoped by role and department.
* Uploaded documents use random file names and are only served through views that check the user is the owner or authorised staff.
* CSV exports are protected against spreadsheet formula injection.
* Secure cookies, HTTPS redirect and HSTS switch on automatically in production.
* Every status change is recorded with who made it and when.

---

## 🛠️ Technologies

* **Backend:** Python, Django 6, django-crispy-forms (Bootstrap 5)
* **Frontend:** HTML, CSS, Bootstrap 5, Bootstrap Icons, vanilla JavaScript, FullCalendar
* **Database:** PostgreSQL on Neon (Django ORM); SQLite fallback for local development
* **Documents:** ReportLab, xhtml2pdf (PDF offer letters and profiles)
* **Email:** SMTP with HTML templates and calendar (`.ics`) attachments
* **Testing:** Django test framework (100 automated tests)

---

## 📂 Project structure

```text
E-Recruitment-Portal/
├── accounts/        # Users, email sign-in, roles and permissions
├── applicants/      # Candidate profiles, documents, applicant dashboard
├── applications/    # Applications, interviews, feedback, offers, emails,
│                    # analytics, reports and the staff help guide
├── jobs/            # Job postings, approvals and departments pages
├── departments/     # Department model
├── chatbot/         # Help chat assistant
├── config/          # Django settings and URLs
├── templates/       # Shared page layouts
├── static/          # CSS, JavaScript and images
├── screenshots/     # Images used in this README
├── .env.example     # Every setting, documented
├── manage.py
└── requirements.txt
```

---

## ⚙️ Getting started

### 1. Clone the repository

```bash
git clone https://github.com/Bivon822/E-Recruitment-Portal.git
cd E-Recruitment-Portal
```

### 2. Create and activate a virtual environment

```bash
python -m venv venv
```

**Windows**

```bash
venv\Scripts\activate
```

**Mac/Linux**

```bash
source venv/bin/activate
```

### 3. Install dependencies

```bash
pip install -r requirements.txt
```

### 4. Configure settings

```bash
cp .env.example .env
```

Then edit `.env`:

* `DJANGO_DEBUG=True` for local development.
* `DJANGO_SECRET_KEY`: generate one with
  `python -c "from django.core.management.utils import get_random_secret_key as g; print(g())"`
* `EMAIL_HOST_USER` / `EMAIL_HOST_PASSWORD`: SMTP credentials (for Gmail, use an app password). In development, emails are printed to the console unless you set `EMAIL_BACKEND`.
* `DATABASE_URL`: your PostgreSQL connection string (see [Database: Neon PostgreSQL](#-database-neon-postgresql)). Leave it empty to use a local SQLite file.
* `ORGANISATION_NAME`, `SITE_URL` and the other options are explained in `.env.example`.

Never commit `.env`, `db.sqlite3` or the `media/` folder.

### 5. Create the database and an administrator

```bash
python manage.py migrate
python manage.py createsuperuser
```

Sign in with the administrator's **email address**. Add HR officers and interviewers from **Team & roles → Add team member**.

### 6. Run the tests

```bash
python manage.py test
```

### 7. Start the server

```bash
python manage.py runserver
```

Open <http://127.0.0.1:8000>.

---

## 🐘 Database: Neon PostgreSQL

The portal uses **PostgreSQL hosted on [Neon](https://neon.tech)** through Django's ORM. Without `DATABASE_URL` it falls back to SQLite.

1. Create a Neon project and copy its connection string from **Connect** (Neon dashboard).
2. Put it in `.env`:

   ```bash
   DATABASE_URL=postgresql://USER:PASSWORD@ep-xxxx.REGION.aws.neon.tech/neondb?sslmode=require&channel_binding=require
   ```

3. Create the tables:

   ```bash
   python manage.py migrate
   python manage.py createsuperuser
   ```

**Moving existing SQLite data to Neon** (run the export *before* setting `DATABASE_URL`):

```bash
# 1. Export from SQLite
python -X utf8 manage.py dumpdata --natural-foreign --natural-primary --exclude contenttypes --exclude auth.permission --exclude sessions --indent 2 -o db_export.json

# 2. Set DATABASE_URL in .env, then create the tables in Neon and import
python manage.py migrate
python -X utf8 manage.py loaddata db_export.json
```

Delete `db_export.json` afterwards: it contains personal data and password hashes (git ignores it).

Connections are reused for 60 seconds with health checks, because Neon suspends idle databases. Neon's pooled endpoint (`-pooler` in the host) also works; server-side cursors are switched off for it automatically.

---

## 🌐 Production notes

* Set `DJANGO_DEBUG=False`, a strong `DJANGO_SECRET_KEY`, `DJANGO_ALLOWED_HOSTS`, `DJANGO_CSRF_TRUSTED_ORIGINS` and `SITE_URL`.
* Run `python manage.py check --deploy` before deploying.
* **Do not let the web server serve the `media/` folder.** Uploaded CVs, IDs, certificates and offer letters are only served through views that check permissions.
* Run `python manage.py collectstatic` and serve `staticfiles/`.
* Use PostgreSQL (Neon) rather than SQLite for real use.

---

## 📸 Screenshots

### 👤 Candidate side

#### Sign in

![Sign in](screenshots/login.png)

#### Find jobs

![Job listings](screenshots/job_list.png)

#### Applicant dashboard

![Applicant dashboard](screenshots/applicant_dashboard.png)

#### My applications: live progress tracker

![My applications](screenshots/my_applications.png)

### 🏢 HR side

#### Hiring overview (dashboard)

![HR dashboard](screenshots/hr_dashboard.png)

#### Applicants

![Applicant list](screenshots/applicant_list.png)

#### Hiring analytics

![Hiring analytics](screenshots/hr_analytics.png)

---

## 🚧 Future improvements

1. AI-assisted chat and resume parsing
2. SMS notifications
3. Multi-language support
4. Rate limiting and a Content Security Policy

---

## 👨‍💻 Author

**Bivon Momanyi**
Full Stack Developer | IT Graduate

* GitHub: [https://github.com/Bivon822](https://github.com/Bivon822)
* Email: [bivonmomanyi03@gmail.com](mailto:bivonmomanyi03@gmail.com)

---

## 📝 License

This project is licensed under the **Apache 2.0 License**. See [LICENSE](LICENSE).
