"""URL routes for the dashboard module."""
from django.urls import path

from . import views

app_name = 'dashboard'

urlpatterns = [
    path('', views.coordinator_dashboard, name='coordinator'),
    path('my-work/', views.my_work, name='my_work'),
    path('requests/<str:reference>/assign/', views.assign, name='assign'),
    path('appointments/<int:appointment_id>/outcome/', views.record_outcome, name='outcome'),
    path('follow-ups/<int:outcome_id>/done/', views.follow_up_done, name='follow_up_done'),
]
