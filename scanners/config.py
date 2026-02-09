"""
Overpass API query configurations for different facility types
Includes German and English search terms
"""

FACILITY_CONFIGS = {
    "nursing_homes": {
        "name": "Nursing Homes / Pflegeheime",
        "description": "Nursing homes, care facilities, retirement homes",
        "overpass_query": lambda bbox: f"""
        [out:json][timeout:120];
        (
          node["amenity"="nursing_home"]({bbox});
          way["amenity"="nursing_home"]({bbox});
          node["amenity"="social_facility"]["social_facility"="nursing_home"]({bbox});
          way["amenity"="social_facility"]["social_facility"="nursing_home"]({bbox});
          node["name"~"Pflegeheim|Altenheim|Seniorenheim|Nursing Home|Care Home",i]({bbox});
          way["name"~"Pflegeheim|Altenheim|Seniorenheim|Nursing Home|Care Home",i]({bbox});
        );
        out center tags;
        """,
        "facility_type": "nursing_home",
        "requires_postcode_validation": True,
        "use_nominatim": True,
        "parallel_workers": 3
    },
    
    "hospitals": {
        "name": "Hospitals / Krankenhäuser",
        "description": "General hospitals and medical centers",
        "overpass_query": lambda bbox: f"""
        [out:json][timeout:90];
        (
          node["amenity"="hospital"]({bbox});
          way["amenity"="hospital"]({bbox});
          relation["amenity"="hospital"]({bbox});
          node["healthcare"="hospital"]({bbox});
          way["healthcare"="hospital"]({bbox});
          relation["healthcare"="hospital"]({bbox});
          node["name"~"Krankenhaus|Klinikum|Hospital|Clinic",i]({bbox});
          way["name"~"Krankenhaus|Klinikum|Hospital|Clinic",i]({bbox});
        );
        out center tags;
        """,
        "facility_type": "hospital",
        "requires_postcode_validation": False,
        "use_nominatim": False,
        "parallel_workers": 1
    },
    
    "clinics": {
        "name": "Clinics / Kliniken",
        "description": "Medical clinics and specialized care centers",
        "overpass_query": lambda bbox: f"""
        [out:json][timeout:90];
        (
          node["amenity"="clinic"]({bbox});
          way["amenity"="clinic"]({bbox});
          relation["amenity"="clinic"]({bbox});
          node["healthcare"="clinic"]({bbox});
          way["healthcare"="clinic"]({bbox});
          relation["healthcare"="clinic"]({bbox});
          node["name"~"Klinik|Clinic|Medical Center",i]({bbox});
          way["name"~"Klinik|Clinic|Medical Center",i]({bbox});
        );
        out center tags;
        """,
        "facility_type": "clinic",
        "requires_postcode_validation": False,
        "use_nominatim": False,
        "parallel_workers": 1
    },
    
    "doctors": {
        "name": "Doctor Offices / Arztpraxen",
        "description": "Doctor offices and medical practices",
        "overpass_query": lambda bbox: f"""
        [out:json][timeout:90];
        (
          node["amenity"="doctors"]({bbox});
          way["amenity"="doctors"]({bbox});
          node["healthcare"="doctor"]({bbox});
          way["healthcare"="doctor"]({bbox});
          node["name"~"Arzt|Praxis|Doctor|Practice",i]({bbox});
          way["name"~"Arzt|Praxis|Doctor|Practice",i]({bbox});
        );
        out center tags;
        """,
        "facility_type": "doctors",
        "requires_postcode_validation": False,
        "use_nominatim": False,
        "parallel_workers": 1
    },
    
    "all_healthcare": {
        "name": "All Healthcare Facilities",
        "description": "Comprehensive search for all healthcare facilities",
        "overpass_query": lambda bbox: f"""
        [out:json][timeout:120];
        (
          node["amenity"="hospital"]({bbox});
          way["amenity"="hospital"]({bbox});
          node["amenity"="clinic"]({bbox});
          way["amenity"="clinic"]({bbox});
          node["amenity"="doctors"]({bbox});
          way["amenity"="doctors"]({bbox});
          node["amenity"="nursing_home"]({bbox});
          way["amenity"="nursing_home"]({bbox});
          node["healthcare"~"hospital|clinic|doctor"]({bbox});
          way["healthcare"~"hospital|clinic|doctor"]({bbox});
          node["amenity"="social_facility"]["social_facility"="nursing_home"]({bbox});
          way["amenity"="social_facility"]["social_facility"="nursing_home"]({bbox});
        );
        out center tags;
        """,
        "facility_type": "unknown",
        "requires_postcode_validation": True,
        "use_nominatim": True,
        "parallel_workers": 3
    }
}


SCAN_REGIONS = {
    "swiss_border": {
        "name": "German-Swiss Border Region",
        "min_lat": 47.3,
        "max_lat": 49.0,
        "min_lon": 7.4,
        "max_lon": 10.5,
        "tile_size": 0.08
    },
    
    "test_small": {
        "name": "Test Region (Small)",
        "min_lat": 47.6,
        "max_lat": 47.8,
        "min_lon": 9.0,
        "max_lon": 9.2,
        "tile_size": 0.08
    }
}
