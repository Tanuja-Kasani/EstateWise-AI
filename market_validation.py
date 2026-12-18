"""Validate seller-entered facts independently from the prediction model."""
from decimal import Decimal, InvalidOperation
import re
from urllib.parse import urlsplit

from services.prediction_service import CATEGORIES, HOMES, BUILT, DETACHED, SQFT

UNITS = {"sq ft": "Square feet", "sq yd": "Square yards", "acre": "Acres", "cent": "Cents"}
CONTACT = re.compile(r"\+91[6-9][0-9]{9}")
EMAIL = re.compile(r"[^\s@]+@[^\s@]+\.[^\s@]+")


def default_unit(category):
    return {"Agricultural Land": "acre", "Residential Plots": "sq yd"}.get(category, "sq ft")


def amount(value, minimum, maximum):
    try:
        number = Decimal(value)
    except (InvalidOperation, TypeError, ValueError):
        raise ValueError("Enter a valid number.") from None
    if not number.is_finite() or not minimum <= number <= maximum:
        raise ValueError("Check the amount and unit.")
    return number


def map_link(value):
    if not value:
        return ""
    try:
        url = urlsplit(value)
        if (url.scheme == "https" and url.netloc in {"maps.google.com", "www.google.com", "maps.app.goo.gl"}
                and (url.netloc != "www.google.com" or url.path == "/maps" or url.path.startswith("/maps/"))
                and not any(ch.isspace() or ch == chr(92) for ch in value)):
            return value
    except ValueError:
        pass
    raise ValueError("Enter a valid Google Maps link.")


def listing(form, locations, complete=False):
    limits = dict(category=40, subtype=60, title=100, description=2500, location_id=60,
                  locality=120, area=20, area_unit=10, price=20, price_unit=10, bhk=3,
                  bathrooms=3, building_age=3, amenities=500, road_access=20, irrigation=20,
                  water_source=70, land_use=70, phone=30, maps=500, visits=400,
                  plot_area=20, plot_unit=10, road_width=12, latitude=20, longitude=20)
    fields = {name: form.get(name, "").strip() for name in limits}
    if any(len(value) > limits[name] for name, value in fields.items()):
        raise ValueError("One or more fields are too long.")
    for name in ("negotiable", "publish_phone", "whatsapp", "authorized", "publish_consent"):
        fields[name] = form.get(name) == "yes"
    category = fields["category"]
    if category and category not in CATEGORIES:
        raise ValueError("Choose a property type.")
    if complete and not all(fields[key] for key in ("category", "title", "description", "location_id", "area", "price")):
        raise ValueError("Fill in the property type, title, description, location, area and price.")
    if fields["location_id"]:
        try:
            if locations.get(fields["location_id"])["kind"] not in ("mandal", "village"):
                raise ValueError()
        except (KeyError, ValueError, TypeError):
            raise ValueError("Choose a mandal or village.") from None
    unit = fields["area_unit"] or default_unit(category)
    if unit not in SQFT or fields["price_unit"] not in ("", "rupees", "lakh", "crore"):
        raise ValueError("Check the amount and unit.")
    fields["area_unit"] = unit
    area = float(amount(fields["area"], Decimal("0.0001"), 10000000)) * SQFT[unit] if fields["area"] else 0
    factors = {"rupees": 1, "lakh": 100000, "crore": 10000000}
    price = amount(fields["price"], Decimal("0.000001"), 10000000000) * factors.get(fields["price_unit"], 1) if fields["price"] else 0
    if price and (price != int(price) or not 1 <= price <= 1000000000000):
        raise ValueError("Enter a whole-rupee asking price.")
    for name, enabled, maximum in (("bhk", category in HOMES, 30), ("bathrooms", category in BUILT, 50),
                                   ("building_age", category in BUILT, 300)):
        if not enabled:
            fields[name] = ""
        if fields[name] and not re.fullmatch(r"[0-9]{1,3}", fields[name]):
            raise ValueError("Enter a valid number.")
        if fields[name]:
            amount(fields[name], 0, maximum)
    if category not in DETACHED:
        fields["plot_area"] = fields["plot_unit"] = ""
    if fields["plot_area"]:
        if fields["plot_unit"] not in SQFT:
            raise ValueError("Check the amount and unit.")
        amount(fields["plot_area"], Decimal("0.0001"), 10000000)
    if fields["road_width"]:
        amount(fields["road_width"], 0, 1000)
    if category != "Agricultural Land":
        fields["irrigation"] = fields["water_source"] = ""
    if category in BUILT:
        fields["land_use"] = ""
    if fields["road_access"] not in ("", "paved", "gravel", "unpaved"):
        raise ValueError("Choose a road type.")
    if fields["irrigation"] not in ("", "irrigated", "rainfed"):
        raise ValueError("Choose an irrigation type.")
    if fields["phone"] and not CONTACT.fullmatch(fields["phone"]):
        raise ValueError("Use an Indian mobile number with +91.")
    if fields["whatsapp"] and not fields["publish_phone"]:
        raise ValueError("Allow the phone number to be published before enabling WhatsApp.")
    if fields["publish_phone"] and not fields["phone"]:
        raise ValueError("Enter the phone number you want to publish.")
    fields["maps"] = map_link(fields["maps"])
    if bool(fields["latitude"]) != bool(fields["longitude"]):
        raise ValueError("Enter both latitude and longitude.")
    if fields["latitude"]:
        amount(fields["latitude"], -90, 90)
        amount(fields["longitude"], -180, 180)
    if complete and not (fields["authorized"] and fields["publish_consent"]):
        raise ValueError("Confirm your authority and permission to publish.")
    return fields, int(price), area
