from functools import wraps

from django.contrib.auth.decorators import login_required
from django.core.exceptions import PermissionDenied


def hr_required(view_func):
    """Allow only logged-in, active staff (HR) users."""

    @wraps(view_func)
    @login_required
    def wrapper(request, *args, **kwargs):
        if not (request.user.is_active and request.user.is_staff):
            raise PermissionDenied
        return view_func(request, *args, **kwargs)

    return wrapper


def superuser_required(view_func):
    """Allow only logged-in superusers (e.g. for creating HR accounts)."""

    @wraps(view_func)
    @login_required
    def wrapper(request, *args, **kwargs):
        if not (request.user.is_active and request.user.is_superuser):
            raise PermissionDenied
        return view_func(request, *args, **kwargs)

    return wrapper


def manager_required(view_func):
    """HR officers and administrators. Interviewers are sent to their interviews."""

    @wraps(view_func)
    @login_required
    def wrapper(request, *args, **kwargs):
        user = request.user
        if not (user.is_active and user.is_staff):
            raise PermissionDenied
        if user.is_interviewer:
            from django.shortcuts import redirect
            if request.method == "GET":
                return redirect("hr_interviews")
            raise PermissionDenied
        return view_func(request, *args, **kwargs)

    return wrapper
