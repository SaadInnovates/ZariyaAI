from django.urls import path

from apps.assistant import views

urlpatterns = [
    path("query/", views.AssistantQueryView.as_view(), name="assistant-query"),
    path("status/", views.AssistantStatusView.as_view(), name="assistant-status"),
]
