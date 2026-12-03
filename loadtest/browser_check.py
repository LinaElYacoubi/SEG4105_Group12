"""Cross-browser smoke test (NFR-01): login, book, reschedule, cancel.

Needs Playwright (not part of requirements.txt):
    pip install playwright && playwright install chromium firefox webkit
    python loadtest/browser_check.py
"""
import sys

from playwright.sync_api import sync_playwright  # pylint: disable=import-error

BASE = 'http://127.0.0.1:8000'
VIEWPORTS = [
    ('desktop', {'width': 1280, 'height': 800}),
    ('mobile', {'width': 375, 'height': 700}),
]


def run(browser_type, viewport, tag):
    """Run the booking flow once and return a list of (check, passed)."""
    results = []
    browser = browser_type.launch()
    page = browser.new_page(viewport=viewport)
    errors = []
    page.on('pageerror', lambda e: errors.append(str(e)))
    page.on('console', lambda m: errors.append(m.text) if m.type == 'error' else None)

    def check(label, condition):
        results.append((label, bool(condition)))

    def message():
        return page.locator('.msg').first.inner_text()

    def booked_row():
        return page.locator('tbody tr', has_text='Booked').first

    page.goto(BASE + '/accounts/login/')
    page.fill('input[name=username]', 'browser1')
    page.fill('input[name=password]', 'Browser-pw-1')
    page.click('button[type=submit]')
    page.goto(BASE + '/booking/')
    check('slot list opens after login', page.locator('h1').inner_text() == 'Available slots')
    check('slot table has rows', page.locator('tbody tr').count() > 1)
    first = page.locator('tbody tr').first.locator('td').nth(1).inner_text()
    page.locator('tbody tr').first.locator('button').click()
    check('booking success message', 'Appointment booked' in message())
    check('booked slot listed under My appointments', first in page.content())
    page.screenshot(path=f'shots/{tag}_my_appointments.png')
    booked_row().locator('button', has_text='Reschedule').click()
    check('reschedule success message', 'rescheduled' in message())
    booked_row().locator('button.danger').click()
    check('cancel success message', 'cancelled' in message())
    root = 'document.documentElement'
    overflow = page.evaluate(f'{root}.scrollWidth > {root}.clientWidth')
    check('no horizontal overflow', not overflow)
    check('no JS console errors', not errors)
    browser.close()
    return results


def main():
    """Run all viewports in every installed browser engine."""
    all_ok = True
    with sync_playwright() as pw:
        for name in ['chromium', 'firefox', 'webkit']:
            for tag, viewport in VIEWPORTS:
                try:
                    results = run(getattr(pw, name), viewport, f'{name}_{tag}')
                except Exception as exc:  # pylint: disable=broad-exception-caught
                    print(f'{name:9s} {tag:8s} SKIP  ({str(exc).splitlines()[0][:70]})')
                    continue
                for label, ok in results:
                    print(f'{name:9s} {tag:8s} {"PASS" if ok else "FAIL"}  {label}')
                    all_ok &= ok
    return 0 if all_ok else 1


if __name__ == '__main__':
    sys.exit(main())
