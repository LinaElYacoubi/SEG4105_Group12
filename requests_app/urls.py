from django.urls import path

from . import views

app_name = "requests"

urlpatterns = [
    path("", views.request_list, name="list"),
    path("new/", views.request_create, name="create"),
    path("<str:reference>/", views.request_detail, name="detail"),
    path("<str:reference>/status/", views.request_change_status, name="change_status"),
]
