def get_profile_status(profile):

    # ✅ PERSONAL INFO
    personal_complete = all([
        profile.id_number,
        profile.date_of_birth,
        profile.gender,
        profile.county,
        profile.address,
    ])

    # ✅ EDUCATION (at least one valid entry)
    education_complete = profile.educations.exists()

    # ✅ EXPERIENCE (must have key fields)
    experience_complete = profile.experiences.filter(
        company_name__isnull=False,
        job_title__isnull=False,
        responsibilities__isnull=False
    ).exists()

    # ✅ CERTIFICATIONS
    certification_complete = profile.certifications.exists()

    # ✅ DOCUMENTS (IMPORTANT — must include key docs)
    required_docs = ["cv", "id"]
    uploaded_docs = profile.documents.values_list("document_type", flat=True)

    documents_complete = all(doc in uploaded_docs for doc in required_docs)

    # ✅ REFEREES
    referees_complete = profile.referees.exists()

    return {
        "personal": personal_complete,
        "education": education_complete,
        "experience": experience_complete,
        "certification": certification_complete,
        "documents": documents_complete,
        "referees": referees_complete,
    }

# Profile sections in the order applicants are asked to complete them.
PROFILE_SECTIONS = (
    # key,           label,            url name,             icon,                  what "complete" means
    ("personal",      "Personal info",  "profile_detail",     "bi-person-vcard",     "ID number, date of birth, gender, county and address"),
    ("education",     "Education",      "education_list",     "bi-mortarboard",      "At least one qualification"),
    ("experience",    "Experience",     "experience_list",    "bi-briefcase",        "At least one work experience"),
    ("certification", "Certifications", "certification_list", "bi-patch-check",      "At least one certification"),
    ("documents",     "Documents",      "document_list",      "bi-folder2-open",     "Your CV and National ID"),
    ("referees",      "Referees",       "referee_list",       "bi-person-lines-fill", "At least one referee"),
)


SECTION_URL_MATCH = {
    "personal": "profile",
    "education": "education",
    "experience": "experience",
    "certification": "certification",
    "documents": "document",
    "referees": "referee",
}


def profile_summary(profile):
    """Completion details for the sidebar, dashboard checklist and job pages."""
    status = get_profile_status(profile)
    items = [
        {"key": key, "label": label, "url_name": url_name, "icon": icon,
         "requirement": requirement, "done": status[key],
         # Substring of the URL names (list/add/edit pages) that belong to this section.
         "match": SECTION_URL_MATCH[key]}
        for key, label, url_name, icon, requirement in PROFILE_SECTIONS
    ]
    done = sum(item["done"] for item in items)
    missing = [item for item in items if not item["done"]]
    return {
        "items": items,
        "done": done,
        "total": len(items),
        "percent": round(done * 100 / len(items)),
        "complete": not missing,
        "missing": missing,
        "next": missing[0] if missing else None,
    }
