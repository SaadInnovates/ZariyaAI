"""Root URLs: Django Admin and the public read-only API under /api/v1/."""
from django.contrib import admin
from django.urls import include, path

urlpatterns = [
    path("admin/", admin.site.urls),
    path("api/v1/assistant/", include("apps.assistant.urls")),
    path("api/v1/", include("apps.analytics.urls")),
]
