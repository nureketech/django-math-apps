"""Барлық бетке ортақ ақпарат: футердегі автор, мектеп, байланыс (.env арқылы)."""

from django.conf import settings
from django.utils import timezone


def platform(request):
    return {
        "platform": {
            "year": timezone.localdate().year,
            "author": settings.SITE_AUTHOR,
            "organization": settings.SITE_ORGANIZATION,
            "contact_email": settings.CONTACT_EMAIL,
            "contact_phone": settings.CONTACT_PHONE,
            "url": settings.SITE_URL,
        }
    }
