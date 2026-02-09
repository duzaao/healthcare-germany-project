#!/usr/bin/env python3
"""Ultra-fast test: direct Overpass query for 1 facility"""
import requests
import json

# Larger area (Baden-Württemberg border region)
query = """
[out:json][timeout:60];
(
  node["amenity"="nursing_home"](47.4,7.5,48.0,9.0);
  way["amenity"="nursing_home"](47.4,7.5,48.0,9.0);
);
out body 1;
"""

print("🔍 Scanning large region for 1 nursing home...")
print("   Area: Baden-Württemberg border (may take 30-60s)")

response = requests.post(
    'https://overpass-api.de/api/interpreter',
    data=query,
    timeout=90
)

if response.status_code == 200:
    data = response.json()
    elements = [e for e in data['elements'] if e['type'] in ['node', 'way']]
    
    if elements:
        print(f"✓ Found facility!")
        
        # Format first one
        elem = elements[0]
        result = {
            "osm_id": f"{elem['type']}/{elem['id']}",
            "name": elem.get('tags', {}).get('name', 'Unnamed'),
            "facility_type": "nursing_home",
            "location": {
                "latitude": elem.get('lat') or elem.get('center', {}).get('lat'),
                "longitude": elem.get('lon') or elem.get('center', {}).get('lon')
            },
            "address": {
                "street": elem.get('tags', {}).get('addr:street'),
                "housenumber": elem.get('tags', {}).get('addr:housenumber'),
                "postcode": elem.get('tags', {}).get('addr:postcode'),
                "city": elem.get('tags', {}).get('addr:city')
            },
            "phone": elem.get('tags', {}).get('phone') or elem.get('tags', {}).get('contact:phone'),
            "website": elem.get('tags', {}).get('website') or elem.get('tags', {}).get('contact:website'),
            "country_code": "DE"
        }
        
        print(f"\n📍 {result['name']}")
        print(f"   City: {result['address']['city'] or 'N/A'}")
        print(f"   Website: {result['website'] or 'N/A'}")
        print(f"   Phone: {result['phone'] or 'N/A'}")
        
        # Save
        with open('test_scanner_output.json', 'w') as f:
            json.dump([result], f, indent=2)
        
        print("\n💾 Saved to test_scanner_output.json")
    else:
        print("✗ No facilities found")
else:
    print(f"✗ Error: {response.status_code}")
