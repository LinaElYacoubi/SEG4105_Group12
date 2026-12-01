"""URL configuration for the config project."""
from django.contrib import admin
from django.urls import include, path
from django.views.generic import RedirectView

urlpatterns = [
    path('admin/', admin.site.urls),
    # Login and logout from django.contrib.auth; the accounts module can replace these.
    path('accounts/', include('django.contrib.auth.urls')),
    path('requests/', include('requests_app.urls')),
    path('', RedirectView.as_view(pattern_name='requests:list', permanent=False)),
]
