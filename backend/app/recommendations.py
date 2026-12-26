from math import asin, ceil, cos, radians, sin, sqrt

from app.models import MenuItem

AVERAGE_DELIVERY_SPEED_KMPH = 20
ROAD_DISTANCE_FACTOR = 1.3
HANDOFF_BUFFER_MINUTES = 5


def estimated_delivery_minutes(item: MenuItem, latitude: float, longitude: float) -> int:
    """Approximate kitchen prep plus travel; this is not a live traffic route estimate."""
    restaurant = item.restaurant
    lat1, lat2 = radians(restaurant.lat), radians(latitude)
    delta_lat = lat2 - lat1
    delta_lon = radians(longitude - restaurant.lng)
    haversine = sin(delta_lat / 2) ** 2 + cos(lat1) * cos(lat2) * sin(delta_lon / 2) ** 2
    straight_line_km = 6371 * 2 * asin(sqrt(haversine))
    road_km = straight_line_km * ROAD_DISTANCE_FACTOR
    travel_minutes = ceil(road_km / AVERAGE_DELIVERY_SPEED_KMPH * 60) + HANDOFF_BUFFER_MINUTES
    return item.prep_minutes + travel_minutes
