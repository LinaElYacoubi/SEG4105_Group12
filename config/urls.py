"""URL configuration for the config project."""
from django.contrib import admin
from django.urls import include, path

from accounts.views import home

urlpatterns = [
    path('', home, name='home'),
    path('admin/', admin.site.urls),
    path('accounts/', include('accounts.urls')),
    path('requests/', include('requests_app.urls')),
    path('booking/', include('booking.urls')),
    path('dashboard/', include('dashboard.urls')),
]
