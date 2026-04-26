# E-Recruitment System (Django-Based)

A modern, full-stack **E-Recruitment Portal** designed to streamline the hiring process for both applicants and HR administrators. The system enables job posting, application tracking, interview scheduling, offer letter generation, and real-time notifications.

---

## 🚀 Features

### 👤 Applicant Features
- User registration & secure authentication
- Profile completion (Education, Experience, Certifications, Documents, Referees)
- Browse available jobs
- Apply for jobs (with validation for complete profiles)
- Track application status:
  - Submitted
  - Under Review
  - Shortlisted
  - Interview
  - Selected
  - Rejected
- Receive email notifications:
  - Application confirmation
  - Status updates
  - Interview invitations
- Download offer letters (PDF)
- Accept or decline job offers

---

### 🧑‍💼 HR/Admin Features
- Secure HR/Admin authentication
- Create and manage job postings
- View and filter applicants
- Update application status
- Schedule interviews
- Generate and send offer letters (PDF)
- Track offer responses (Accepted / Declined)
- Export applicant details as PDF
- Dashboard analytics (applications, job stats)
- Real-time notifications for new applications

---

### 🔔 Notification System
- HR receives alerts when new applications are submitted
- Notifications can be marked as read
- Timestamp display (e.g., “2 minutes ago”)

---

### 📧 Email System
- HTML-based email templates
- Application confirmation emails
- Interview invitations
- Status update notifications
- Offer letter delivery via email attachment

---

## 🛠️ Technologies Used

- **Backend:** Django (Python)
- **Frontend:** HTML, CSS, Bootstrap
- **Database:** SQLite / MySQL
- **PDF Generation:** ReportLab, xhtml2pdf
- **Email Service:** SMTP (Gmail / custom)
- **Authentication:** Django Auth System

---

## 📂 Project Structure
