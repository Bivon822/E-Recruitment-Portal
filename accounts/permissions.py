"""Role-based access for the HR workspace.

Roles (all are ``is_staff``):

* Administrator (superuser): everything, including approvals, team and settings.
* HR officer (role "hr"): manages jobs and applicants. Can be limited to some
  departments via ``user.departments``; no departments means all of them.
* Interviewer (role "interviewer"): only sees interviews they're on the panel
  for, the related candidate, and can submit feedback.

Every HR query goes through the ``scope_*`` helpers so the same rules apply to
lists, detail pages, exports, bulk actions and analytics.
"""


def department_ids(user):
    """Department ids this user is limited to, or None for "all departments"."""
    if user.is_superuser:
        return None
    cache_name = "_department_scope"
    if not hasattr(user, cache_name):
        ids = list(user.departments.values_list("id", flat=True))
        setattr(user, cache_name, ids or None)
    return getattr(user, cache_name)


def scope_departments(user, queryset):
    ids = department_ids(user)
    return queryset if ids is None else queryset.filter(id__in=ids)


def scope_jobs(user, queryset):
    ids = department_ids(user)
    return queryset if ids is None else queryset.filter(department_id__in=ids)


def scope_applications(user, queryset):
    if user.is_interviewer:
        return queryset.filter(interview__panel=user)
    ids = department_ids(user)
    return queryset if ids is None else queryset.filter(job__department_id__in=ids)


def scope_interviews(user, queryset):
    if user.is_interviewer:
        return queryset.filter(panel=user)
    ids = department_ids(user)
    return queryset if ids is None else queryset.filter(application__job__department_id__in=ids)
