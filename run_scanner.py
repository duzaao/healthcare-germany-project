#!/usr/bin/env python3
"""
Main scanner for healthcare facilities in German-Swiss border region
Scans all facility types: nursing homes, hospitals, clinics, doctors
"""

import sys
import json
import os
from pathlib import Path
from typing import Dict, List

# Load .env file
try:
    from dotenv import load_dotenv
    load_dotenv()
except ImportError:
    pass

sys.path.insert(0, '.')

from scanners.geographic_scanner import GeographicScanner
from shared.models import Facility


def check_api_keys() -> bool:
    """Check if required API keys are present"""
    print("\n" + "=" * 60)
    print("CHECKING API KEYS")
    print("=" * 60)
    
    required_keys = {
        'OPENAI_API_KEY': 'OpenAI API',
        'TAVILY_API_KEY': 'Tavily API',
    }
    
    optional_keys = {
        'GOOGLE_SHEETS_CREDENTIALS': 'Google Sheets',
    }
    
    missing_required = []
    missing_optional = []
    
    for key, name in required_keys.items():
        if os.getenv(key):
            print(f"  [OK] {name}")
        else:
            print(f"  [MISSING] {name}")
            missing_required.append(name)
    
    for key, name in optional_keys.items():
        if os.getenv(key):
            print(f"  [OK] {name} (optional)")
        else:
            print(f"  [SKIP] {name} (optional)")
            missing_optional.append(name)
    
    if missing_required:
        print("\n" + "=" * 60)
        print("ERROR: Missing required API keys")
        print("=" * 60)
        print("\nPlease set the following environment variables:")
        for name in missing_required:
            print(f"  - {name}")
        print("\nExample:")
        print("  export OPENAI_API_KEY='your-key-here'")
        print("  export TAVILY_API_KEY='your-key-here'")
        print("=" * 60)
        return False
    
    if missing_optional:
        print(f"\nNote: {len(missing_optional)} optional key(s) not set (features may be limited)")
    
    print("\n" + "=" * 60)
    print("API Keys: OK")
    print("=" * 60)
    return True

FACILITY_TYPES = {
    "nursing_homes": {
        "name": "Nursing Homes",
        "output": "nursing_homes_output.json",
        "state": "scan_nursing_homes.json"
    },
    "hospitals": {
        "name": "Hospitals",
        "output": "hospitals_output.json",
        "state": "scan_hospitals.json"
    },
    "clinics": {
        "name": "Clinics",
        "output": "clinics_output.json",
        "state": "scan_clinics.json"
    },
    "doctors": {
        "name": "Doctor Offices",
        "output": "doctors_output.json",
        "state": "scan_doctors.json"
    }
}


def scan_facility_type(facility_type: str, config: Dict) -> List[Facility]:
    """Scan a specific facility type"""
    print(f"\n{'=' * 80}")
    print(f"SCANNING: {config['name']}")
    print(f"{'=' * 80}")
    
    scanner = GeographicScanner(
        facility_type=facility_type,
        region="swiss_border",
        rate_limit_seconds=3.0,
        state_file=config['state']
    )
    
    facilities = scanner.scan()
    scanner.export_json(config['output'])
    
    print(f"\n[OK] {config['name']} scan complete")
    print(f"Found {len(facilities)} facilities")
    print(f"Saved to: {config['output']}")
    
    return facilities


def clean_file(input_file: str) -> str:
    """Clean a single file using the cleaner script"""
    import subprocess
    
    output_file = input_file.replace('.json', '_clean.json')
    
    print(f"\nCleaning {input_file}...")
    
    script_path = Path(__file__).parent / "scripts" / "clean_and_deduplicate.py"
    
    result = subprocess.run(
        [sys.executable, str(script_path), input_file, output_file],
        capture_output=True,
        text=True
    )
    
    if result.returncode == 0:
        print(f"[OK] Cleaned file saved: {output_file}")
        return output_file
    else:
        print(f"[WARNING] Cleaning failed for {input_file}")
        print(result.stderr)
        return input_file


def merge_results(all_facilities: Dict[str, List[Facility]]) -> None:
    """Merge all results into a single comprehensive file"""
    print(f"\n{'=' * 80}")
    print("MERGING ALL RESULTS")
    print(f"{'=' * 80}")
    
    merged = []
    stats = {}
    
    for facility_type, facilities in all_facilities.items():
        stats[facility_type] = len(facilities)
        for facility in facilities:
            merged.append(facility.model_dump(mode='json'))
    
    output_file = "all_facilities_comprehensive.json"
    Path(output_file).write_text(
        json.dumps(merged, ensure_ascii=False, indent=2),
        encoding='utf-8'
    )
    
    print(f"\nFINAL STATISTICS:")
    for facility_type, count in stats.items():
        config = FACILITY_TYPES[facility_type]
        print(f"  {config['name']}: {count} facilities")
    print(f"\nTOTAL: {len(merged)} facilities")
    print(f"Comprehensive file: {output_file}")
    
    clean_file(output_file)


def main():
    """Main scanner - searches all facility types sequentially"""
    import sys
    
    print("=" * 80)
    print("HEALTHCARE FACILITIES SCANNER")
    print("German-Swiss Border Region")
    print("=" * 80)
    
    if not check_api_keys():
        sys.exit(1)
    
    print("\nThis scanner will search for:")
    for config in FACILITY_TYPES.values():
        print(f"  - {config['name']}")
    print("\nPress Ctrl+C to cancel...\n")
    
    all_facilities = {}
    
    if len(sys.argv) > 1:
        facility_type = sys.argv[1]
        if facility_type in FACILITY_TYPES:
            config = FACILITY_TYPES[facility_type]
            facilities = scan_facility_type(facility_type, config)
            clean_file(config['output'])
            print(f"\n[OK] Single scan complete: {config['name']}")
            return
        else:
            print(f"[ERROR] Unknown facility type: {facility_type}")
            print(f"Available types: {', '.join(FACILITY_TYPES.keys())}")
            return
    
    for facility_type, config in FACILITY_TYPES.items():
        facilities = scan_facility_type(facility_type, config)
        all_facilities[facility_type] = facilities
        
        clean_file(config['output'])
    
    merge_results(all_facilities)
    
    print("\n" + "=" * 80)
    print("[OK] ALL SCANS COMPLETED SUCCESSFULLY")
    print("=" * 80)


if __name__ == "__main__":
    main()
