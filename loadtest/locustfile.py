"""NFR-05 load test: 50 concurrent users browse, book, reschedule and cancel.

Run (headless):
    locust -f loadtest/locustfile.py --headless -u 50 -r 10 -t 120s \
        --host http://127.0.0.1:8000 --csv reports/load
Users load0..load49 are created by ``python manage.py seed_load_users``.
"""
import itertools
import random
import re

from locust import HttpUser, between, task

_counter = itertools.count()
_SLOT_RE = re.compile(r'/slots/(\d+)/book/')
_APPT_RE = re.compile(r'/appointments/(\d+)/cancel/')


class Client(HttpUser):
    """One simulated client of the booking system."""

    wait_time = between(0.5, 2)

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        self.slots = []

    # Bandit B105/B311 are expected: throwaway test accounts and load shaping only.
    def on_start(self):
        """Log in with a unique seeded account."""
        number = next(_counter) % 50
        self.client.get('/accounts/login/', name='GET login')
        token = self.client.cookies.get('csrftoken')
        self.client.post(
            '/accounts/login/',
            {
                'username': f'load{number}',
                'password': 'Load-test-pw-1',  # nosec B105
                'csrfmiddlewaretoken': token,
            },
            name='POST login',
        )

    def _post(self, url, data, name):
        data = dict(data, csrfmiddlewaretoken=self.client.cookies.get('csrftoken'))
        return self.client.post(url, data, name=name)

    @task(5)
    def browse_slots(self):
        """View the list of free slots."""
        resp = self.client.get('/booking/', name='GET slots')
        self.slots = _SLOT_RE.findall(resp.text) or self.slots

    @task(3)
    def book(self):
        """Book a random free slot."""
        if not self.slots:
            return
        slot_id = random.choice(self.slots)  # nosec B311
        self._post(f'/booking/slots/{slot_id}/book/', {}, 'POST book')

    @task(2)
    def my_appointments(self):
        """View own appointments."""
        self.client.get('/booking/appointments/', name='GET my appointments')

    @task(1)
    def cancel_one(self):
        """Cancel one of the user's active appointments."""
        resp = self.client.get('/booking/appointments/', name='GET my appointments')
        ids = _APPT_RE.findall(resp.text)
        if ids:
            self._post(f'/booking/appointments/{ids[0]}/cancel/', {}, 'POST cancel')
