import os

# Testy bez przegladarki: szybkie i deterministyczne. Testy silnika wlaczaja ja same (test_browser_audit.py).
os.environ.setdefault("WCAG_BROWSER", "0")
