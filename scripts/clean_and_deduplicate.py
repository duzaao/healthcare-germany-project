#!/usr/bin/env python3
"""
Clean and deduplicate facility data using geographic validation.

Validates facilities using:
1. German postcode format (5 digits, 01000-99999)
2. Coordinates within German bounding box (47.2-49.1 lat, 7.3-10.6 lon)
3. Google Maps API reverse geocoding to verify country when needed
"""

import json
import sys
import time
import os
from pathlib import Path
from typing import List, Dict, Set, Tuple, Optional

sys.path.insert(0, str(Path(__file__).parent.parent))

from shared.models import Facility

try:
    import googlemaps
    GOOGLE_MAPS_AVAILABLE = True
except ImportError:
    GOOGLE_MAPS_AVAILABLE = False
    print("[WARNING] googlemaps package not installed. Install with: pip install googlemaps")
    print("[WARNING] Will use coordinate-based validation only\n")


class GoogleMapsValidator:
    """Validate locations using Google Maps API reverse geocoding"""
    
    def __init__(self, api_key: Optional[str] = None):
        self.api_key = api_key or os.getenv('GOOGLE_MAPS_API_KEY')
        self.cache: Dict[Tuple[float, float], Optional[str]] = {}
        self.client = None
        
        if self.api_key and GOOGLE_MAPS_AVAILABLE:
            try:
                self.client = googlemaps.Client(key=self.api_key)
                print("[OK] Google Maps API initialized")
            except Exception as e:
                print(f"[WARNING] Could not initialize Google Maps API: {e}")
                self.client = None
        else:
            if not GOOGLE_MAPS_AVAILABLE:
                print("[INFO] Google Maps validation disabled (package not installed)")
            else:
                print("[INFO] Google Maps validation disabled (no API key)")
    
    def get_country_code(self, lat: float, lon: float) -> Optional[str]:
        """Get country code for coordinates using Google Maps reverse geocoding"""
        
        if not self.client:
            return None
        
        # Check cache
        cache_key = (round(lat, 4), round(lon, 4))
        if cache_key in self.cache:
            return self.cache[cache_key]
        
        try:
            # Reverse geocode
            result = self.client.reverse_geocode((lat, lon), result_type='country')
            
            if result and len(result) > 0:
                # Extract country code from address_components
                for component in result[0].get('address_components', []):
                    if 'country' in component.get('types', []):
                        country_code = component.get('short_name', '').upper()
                        self.cache[cache_key] = country_code
                        return country_code
            
            self.cache[cache_key] = None
            return None
            
        except Exception as e:
            print(f"  [WARNING] Google Maps API error for ({lat}, {lon}): {e}")
            self.cache[cache_key] = None
            return None


class DataCleaner:
    """Clean facility data using geographic validation"""
    
    def __init__(self, input_file: str, google_api_key: Optional[str] = None):
        self.input_file = input_file
        self.facilities: List[Dict] = []
        self.google_maps = GoogleMapsValidator(google_api_key)
        self.stats = {
            'total': 0,
            'removed_non_german': 0,
            'removed_duplicates': 0,
            'final': 0,
            'validated_by_postcode': 0,
            'validated_by_coordinates': 0,
            'validated_by_google_maps': 0
        }
    
    def load_data(self) -> None:
        """Load facilities from JSON file"""
        print(f"\nLoading data from: {self.input_file}")
        
        if not Path(self.input_file).exists():
            print(f"[ERROR] {self.input_file} not found!")
            sys.exit(1)
        
        with open(self.input_file, 'r', encoding='utf-8') as f:
            self.facilities = json.load(f)
        
        self.stats['total'] = len(self.facilities)
        print(f"[OK] Loaded {self.stats['total']} facilities")
    
    def is_german_postcode(self, postcode: Optional[str]) -> bool:
        """Validate German postcode format (5 digits, 01000-99999)"""
        if not postcode:
            return False
        
        postcode_clean = postcode.replace(" ", "").replace("-", "")
        
        # Reject non-German prefixes
        if postcode.startswith(("CH-", "AT-", "FR-", "NL-", "BE-", "PL-", "CZ-", "DK-", "LU-", "A-")):
            return False
        
        # Swiss postcode (4 digits) - reject
        if len(postcode_clean) == 4 and postcode_clean.isdigit():
            return False
        
        # German format (5 digits)
        if len(postcode_clean) == 5 and postcode_clean.isdigit():
            code_num = int(postcode_clean)
            return 1000 <= code_num <= 99999
        
        return False
    
    def coordinates_in_germany(self, lat: float, lon: float) -> bool:
        """Check if coordinates are within German scan area bounding box"""
        # German south bbox (scan area: 47.3-49.0 lat, 7.4-10.5 lon)
        # Slightly expanded for tolerance
        GERMANY_BBOX = {
            'min_lat': 47.2,
            'max_lat': 49.1,
            'min_lon': 7.3,
            'max_lon': 10.6
        }
        
        return (GERMANY_BBOX['min_lat'] <= lat <= GERMANY_BBOX['max_lat'] and
                GERMANY_BBOX['min_lon'] <= lon <= GERMANY_BBOX['max_lon'])
    
    def is_in_germany(self, facility: Dict) -> Tuple[bool, str]:
        """
        Validate if facility is in Germany using:
        1. German postcode validation (fastest, most reliable)
        2. Coordinate bounding box check
        3. Google Maps reverse geocoding (fallback when available)
        
        Returns (is_german, validation_method)
        """
        lat = facility["location"]["latitude"]
        lon = facility["location"]["longitude"]
        postcode = facility["address"].get("postcode", "")
        
        # Method 1: Validate by German postcode (most reliable)
        if postcode and self.is_german_postcode(postcode):
            return True, "postcode"
        
        # Method 2: Check if coordinates are outside scan area
        if not self.coordinates_in_germany(lat, lon):
            # Clearly outside German scan area
            return False, "outside_bbox"
        
        # Method 3: Coordinates are in bbox but no valid postcode
        # Use Google Maps to verify if available
        if self.google_maps.client:
            country_code = self.google_maps.get_country_code(lat, lon)
            if country_code == "DE":
                return True, "google_maps"
            elif country_code:
                # Google Maps says it's not Germany
                return False, "google_maps_rejected"
            else:
                # Google Maps failed, fallback to coordinates
                return True, "coordinates"
        else:
            # No Google Maps available, trust coordinates
            return True, "coordinates"
    
    def filter_germany_only(self) -> None:
        """Remove facilities outside Germany"""
        print(f"\nFiltering Germany-only facilities...")
        
        german_facilities = []
        rate_limit_counter = 0
        
        for i, facility in enumerate(self.facilities, 1):
            if i % 100 == 0:
                print(f"  Processing {i}/{len(self.facilities)}...", end='\r')
            
            is_german, method = self.is_in_germany(facility)
            
            if is_german:
                german_facilities.append(facility)
                
                if method == "postcode":
                    self.stats['validated_by_postcode'] += 1
                elif method == "coordinates":
                    self.stats['validated_by_coordinates'] += 1
                elif method == "google_maps":
                    self.stats['validated_by_google_maps'] += 1
                    rate_limit_counter += 1
                    
                    # Google Maps rate limiting (50 requests per second)
                    if rate_limit_counter % 40 == 0:
                        time.sleep(1)
            else:
                self.stats['removed_non_german'] += 1
        
        print()  # New line after progress
        self.facilities = german_facilities
        
        print(f"  Validated by postcode:    {self.stats['validated_by_postcode']}")
        print(f"  Validated by coordinates: {self.stats['validated_by_coordinates']}")
        print(f"  Validated by Google Maps: {self.stats['validated_by_google_maps']}")
        print(f"  Removed non-German:       {self.stats['removed_non_german']}")
        print(f"  Remaining:                {len(self.facilities)} German facilities")
    
    def deduplicate(self) -> None:
        """Remove duplicate facilities based on name and coordinates"""
        print(f"\nRemoving duplicates...")
        
        seen: Set[Tuple[str, float, float]] = set()
        unique_facilities = []
        
        for facility in self.facilities:
            name = facility["name"].lower().strip()
            lat = round(facility["location"]["latitude"], 4)
            lon = round(facility["location"]["longitude"], 4)
            
            key = (name, lat, lon)
            
            if key not in seen:
                seen.add(key)
                unique_facilities.append(facility)
            else:
                self.stats['removed_duplicates'] += 1
        
        self.facilities = unique_facilities
        self.stats['final'] = len(unique_facilities)
        
        print(f"  Removed {self.stats['removed_duplicates']} duplicates")
        print(f"  Final unique facilities: {self.stats['final']}")
    
    def save_cleaned(self, output_file: str) -> None:
        """Save cleaned data to file"""
        print(f"\nSaving cleaned data to: {output_file}")
        
        with open(output_file, 'w', encoding='utf-8') as f:
            json.dump(self.facilities, f, ensure_ascii=False, indent=2)
        
        print(f"[OK] Saved {len(self.facilities)} cleaned facilities")
    
    def print_summary(self) -> None:
        """Print cleaning summary"""
        print(f"\n{'=' * 60}")
        print("CLEANING SUMMARY")
        print(f"{'=' * 60}")
        print(f"Total input:              {self.stats['total']}")
        print(f"Validated by postcode:    {self.stats['validated_by_postcode']}")
        print(f"Validated by coordinates: {self.stats['validated_by_coordinates']}")
        print(f"Validated by Google Maps: {self.stats['validated_by_google_maps']}")
        print(f"Removed non-German:       {self.stats['removed_non_german']}")
        print(f"Removed duplicates:       {self.stats['removed_duplicates']}")
        print(f"{'=' * 60}")
        print(f"FINAL CLEAN:              {self.stats['final']}")
        print(f"{'=' * 60}")


def main():
    """Main cleaning process"""
    import sys
    
    if len(sys.argv) < 2:
        print("Usage: python3 clean_and_deduplicate.py <input_file> [output_file]")
        print("\nExample:")
        print("  python3 clean_and_deduplicate.py nursing_homes_output.json nursing_homes_clean.json")
        print("  python3 clean_and_deduplicate.py all_facilities_comprehensive.json all_clean.json")
        print("\nOptional: Set GOOGLE_MAPS_API_KEY environment variable for enhanced validation")
        sys.exit(1)
    
    input_file = sys.argv[1]
    output_file = sys.argv[2] if len(sys.argv) > 2 else input_file.replace('.json', '_clean.json')
    
    print("=" * 60)
    print("FACILITY DATA CLEANER")
    print("=" * 60)
    
    cleaner = DataCleaner(input_file)
    cleaner.load_data()
    cleaner.filter_germany_only()
    cleaner.deduplicate()
    cleaner.save_cleaned(output_file)
    cleaner.print_summary()
    
    print(f"\n[OK] Cleaning complete")


if __name__ == "__main__":
    main()
