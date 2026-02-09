import logging
from dataclasses import dataclass
from typing import Tuple
from math import radians, sin, cos, sqrt, atan2

logger = logging.getLogger(__name__)


@dataclass
class BoundingBox:
    min_lat: float
    max_lat: float
    min_lon: float
    max_lon: float

    def to_bbox_string(self) -> str:
        return f"{self.min_lat},{self.min_lon},{self.max_lat},{self.max_lon}"

    def center(self) -> Tuple[float, float]:
        return ((self.min_lat + self.max_lat) / 2, (self.min_lon + self.max_lon) / 2)


class SwissBorderService:
    """Filters facilities within 100km buffer of Swiss border"""
    
    SWISS_BORDER_POINTS = [
        (47.808, 5.956), (47.692, 6.144), (47.580, 6.990), (47.484, 7.588),
        (47.467, 8.500), (47.451, 9.094), (47.467, 9.531), (47.382, 9.817),
        (47.170, 10.172), (46.949, 10.442), (46.835, 10.392), (46.572, 10.191),
        (46.372, 10.091), (46.182, 9.029), (46.182, 8.838), (45.998, 7.867),
        (45.829, 6.822), (46.051, 6.138), (46.144, 6.022), (46.445, 6.133),
        (46.753, 6.138), (46.920, 6.123), (47.047, 6.424), (47.272, 6.720),
        (47.401, 7.003), (47.581, 7.260)
    ]
    BUFFER_KM = 100

    def __init__(self):
        self.border_points = self.SWISS_BORDER_POINTS
        self.buffer_km = self.BUFFER_KM
        logger.info(f"Swiss border service initialized with {len(self.border_points)} points, {self.buffer_km}km buffer")

    def _haversine_distance(self, lat1: float, lon1: float, lat2: float, lon2: float) -> float:
        """Calculate distance between two points using Haversine formula"""
        R = 6371.0
        
        lat1_rad = radians(lat1)
        lon1_rad = radians(lon1)
        lat2_rad = radians(lat2)
        lon2_rad = radians(lon2)
        
        dlat = lat2_rad - lat1_rad
        dlon = lon2_rad - lon1_rad
        
        a = sin(dlat / 2)**2 + cos(lat1_rad) * cos(lat2_rad) * sin(dlon / 2)**2
        c = 2 * atan2(sqrt(a), sqrt(1 - a))
        
        return R * c

    def is_within_range(self, lat: float, lon: float) -> bool:
        """Check if coordinates are within buffer distance of border"""
        for border_lat, border_lon in self.border_points:
            distance = self._haversine_distance(lat, lon, border_lat, border_lon)
            if distance <= self.buffer_km:
                return True
        return False

    def bbox_intersects_buffer(self, bbox: BoundingBox) -> bool:
        """Check if bounding box intersects with buffer zone"""
        corners = [
            (bbox.min_lat, bbox.min_lon),
            (bbox.min_lat, bbox.max_lon),
            (bbox.max_lat, bbox.min_lon),
            (bbox.max_lat, bbox.max_lon),
        ]
        center = bbox.center()
        
        for lat, lon in corners + [center]:
            if self.is_within_range(lat, lon):
                return True
        
        return False


def validate_german_postcode(postcode: str, tags: dict) -> bool:
    """Validate if postcode belongs to Germany"""
    if not postcode:
        return False
    
    postcode_clean = postcode.replace(" ", "").replace("-", "")
    
    if postcode.startswith(("CH-", "AT-", "FR-")):
        return False
    
    if len(postcode_clean) == 4 and postcode_clean.isdigit():
        return False
    
    if len(postcode_clean) == 5 and postcode_clean.isdigit():
        code_num = int(postcode_clean)
        if not (1000 <= code_num <= 99999):
            return False
    elif postcode_clean and not postcode_clean.isdigit():
        return False
    
    country = tags.get("addr:country", "").upper()
    if country and country not in ["DE", "DEU", "GERMANY", "DEUTSCHLAND"]:
        return False
    
    return True
