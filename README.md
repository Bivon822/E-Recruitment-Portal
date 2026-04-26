# E-Recruitment System (Django-Based)

A modern, full-stack **E-Recruitment Portal** designed to streamline the hiring process for both applicants and HR administrators. The system enables job posting, application tracking, interview scheduling, offer letter generation, and real-time notifications.

---

##  Features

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

###  HR/Admin Features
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

###  Notification System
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
e_recruitment/
│
├── accounts/ # Authentication & user management
├── applicants/ # Applicant profiles & data
├── jobs/ # Job postings
├── applications/ # Applications, interviews, offers, notifications
├── templates/ # HTML templates
├── static/ # CSS, JS, images
└── manage.py


---

##  Installation Guide

### 1. Clone the repository
```bash
git clone https://github.com/your-username/e-recruitment-system.git
cd e-recruitment-system

2. Create virtual environment
python -m venv venv
source venv/bin/activate   # Linux/Mac
venv\Scripts\activate      # Windows

3. Install dependencies
pip install -r requirements.txt

4. Apply migrations
python manage.py makemigrations
python manage.py migrate

5. Create superuser
python manage.py createsuperuser

6. Run the server
python manage.py runserver

## Default Roles
| Role      | Access                              |
| --------- | ----------------------------------- |
| Applicant | Apply for jobs, track status        |
| HR/Admin  | Manage jobs, applicants, interviews |



## 📸 Screenshots

### 👤 Applicant Side

####  Home page
![Home](screenshots/home.png)

####  Login Page
![Login](screenshots/login.png)


####  Registration Page
![Register](screenshots/register.png)

####  Applicant Dashboard
![Dashboard](screenshots/applicant_dashboard.png)

####  Job Listings
![Jobs](screenshots/job_list.png)

####  Job Details
![Job Details](screenshots/job_detail.png)

####  Offer Letter
![Offer Letter](screenshots/offer_letter.png)


###  HR/Admin Side

####HR Dashboard
![HR Dashboard](screenshots/hr_dashboard.png)

#### Applicant List
![Applicant List](screenshots/applicant_list.png)

####  Job Management
![Manage Jobs](screenshots/manage_jobs.png)




## Future Improvements

1. AI Chatbot integration
2. SMS notifications
3. Resume parsing (AI)
4. Advanced analytics dashboard
5. Multi-language support

---

## Author

Bivon Momanyi  
Full Stack Developer | IT Professional

---

## Support

If you like this project:

- Star the repository ⭐
