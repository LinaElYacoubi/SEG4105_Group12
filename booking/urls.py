"""URL routes for the booking module."""
from django.urls import path

from . import views

app_name = 'booking'

urlpatterns = [
    path('', views.slot_list, name='slot_list'),
    path('appointments/', views.my_appointments, name='my_appointments'),
    path('slots/<int:slot_id>/book/', views.book, name='book'),
    path('appointments/<int:appointment_id>/cancel/', views.cancel, name='cancel'),
    path('appointments/<int:appointment_id>/reschedule/', views.reschedule, name='reschedule'),
]
