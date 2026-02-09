from enum import Enum
from typing import Optional, Tuple
from pydantic import BaseModel, Field, field_validator


class FacilityType(str, Enum):
    HOSPITAL = "hospital"
    CLINIC = "clinic"
    DOCTORS = "doctors"
    NURSING_HOME = "nursing_home"
    CENTRE = "centre"
    UNKNOWN = "unknown"


class Address(BaseModel):
    street: Optional[str] = None
    housenumber: Optional[str] = None
    postcode: Optional[str] = None
    city: Optional[str] = None

    def format(self) -> str:
        parts = []
        if self.street:
            street_part = self.street
            if self.housenumber:
                street_part += f" {self.housenumber}"
            parts.append(street_part)
        if self.postcode:
            parts.append(self.postcode)
        if self.city:
            parts.append(self.city)
        return ", ".join(parts) if parts else "Address not available"


class GeoLocation(BaseModel):
    latitude: float = Field(..., ge=-90, le=90)
    longitude: float = Field(..., ge=-180, le=180)

    @field_validator('latitude', 'longitude')
    @classmethod
    def round_coordinates(cls, v: float) -> float:
        return round(v, 6)


class Facility(BaseModel):
    name: str
    facility_type: FacilityType
    location: GeoLocation
    address: Address
    osm_id: str
    phone: Optional[str] = None
    website: Optional[str] = None
    beds: Optional[int] = None

    def get_dedup_key(self) -> Tuple[str, float, float]:
        return (
            self.name.lower(),
            round(self.location.latitude, 4),
            round(self.location.longitude, 4)
        )
