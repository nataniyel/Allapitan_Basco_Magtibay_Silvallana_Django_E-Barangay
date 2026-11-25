import io
import re
from datetime import timedelta

from django.conf import settings
from django.utils import timezone
from django.utils.safestring import mark_safe

REFERENCE_RE = re.compile(r"BRGY-\d{4}-\d{4,}")


def available_pickup_dates():
    """Open days starting tomorrow. 'n' counts open days (1 = first open day)."""
    today = timezone.localdate()
    options = []
    for offset in range(1, settings.PICKUP_DAYS_AHEAD + 1):
        day = today + timedelta(days=offset)
        if day.weekday() in settings.PICKUP_OPEN_WEEKDAYS:
            options.append({"date": day, "n": len(options) + 1})
    return options


def qr_svg(data):
    """Return the QR code as inline SVG (safe to place in a template)."""
    try:
        import qrcode
        import qrcode.image.svg
    except ImportError:
        return ""
    image = qrcode.make(
        data, image_factory=qrcode.image.svg.SvgPathImage, box_size=10, border=2
    )
    buffer = io.BytesIO()
    image.save(buffer)
    svg = buffer.getvalue().decode("utf-8")
    svg = svg[svg.find("<svg"):]
    return mark_safe(svg.replace("<svg ", '<svg role="img" aria-label="QR code" ', 1))
