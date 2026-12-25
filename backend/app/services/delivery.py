import math
from app.core.config import settings


def haversine_km(lat1: float, lng1: float, lat2: float, lng2: float) -> float:
    radius_km = 6371.0
    phi1, phi2 = math.radians(lat1), math.radians(lat2)
    dphi = math.radians(lat2 - lat1)
    dlambda = math.radians(lng2 - lng1)
    a = math.sin(dphi / 2) ** 2 + math.cos(phi1) * math.cos(phi2) * math.sin(dlambda / 2) ** 2
    return radius_km * 2 * math.atan2(math.sqrt(a), math.sqrt(max(0.0, 1 - a)))


def calculate_eta(preparation_minutes: int, restaurant_lat: float | None, restaurant_lng: float | None,
                  customer_lat: float | None, customer_lng: float | None) -> int | None:
    if None in (restaurant_lat, restaurant_lng, customer_lat, customer_lng):
        return None
    travel_hours = haversine_km(restaurant_lat, restaurant_lng, customer_lat, customer_lng) / settings.delivery_speed_kmh
    travel_minutes = math.ceil(travel_hours * 60)
    return int(preparation_minutes + travel_minutes)


def calculate_order_preparation_minutes(items_with_dishes) -> int:
    weighted_sum = 0
    quantity_sum = 0
    for item, dish in items_with_dishes:
        quantity = item.quantity
        weighted_sum += (dish.prep_minutes or 0) * quantity
        quantity_sum += quantity
    if not quantity_sum:
        return 0
    return math.ceil(weighted_sum / quantity_sum)
