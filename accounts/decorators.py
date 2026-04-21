from django.shortcuts import redirect
from django.contrib import messages

def hr_required(view_func):
    def wrapper(request, *args, **kwargs):
        if request.user.role not in ['hr', 'admin']:
            messages.error(request, "You are not authorized to access this page.")
            return redirect('login')
        return view_func(request, *args, **kwargs)
    return wrapper