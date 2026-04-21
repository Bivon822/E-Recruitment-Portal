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