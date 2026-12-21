from .models import Notification


def notifications_processor(request):
    """Latest notifications and unread count for the signed-in user (HR or applicant)."""
    if not request.user.is_authenticated:
        return {}

    notifications = Notification.objects.filter(user=request.user)
    return {
        "notifications": notifications.order_by("-created_at")[:6],
        "unread_count": notifications.filter(is_read=False).count(),
    }
