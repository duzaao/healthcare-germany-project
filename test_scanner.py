#!/usr/bin/env python3
"""Quick test: scan only 1 facility"""
import sys
sys.path.insert(0, '.')

from scanners.geographic_scanner import GeographicScanner
import json

scanner = GeographicScanner(
    facility_type='nursing_homes',
    region='swiss_border',
    state_file='test_scan_state.json'
)

print("🔍 Scanning for nursing homes (will stop after finding some)...")

# Run scan but limit results
scanner.scan()

facilities = scanner.all_facilities[:3]  # Get only first 3

if facilities:
    print(f"\n✓ Found {len(facilities)} facility(ies)")
    for i, fac in enumerate(facilities, 1):
        print(f"\n{i}. {fac.name}")
        print(f"   City: {fac.address.city if fac.address else 'N/A'}")
        print(f"   Website: {fac.website or 'N/A'}")
    
    # Save test result
    facilities_dict = [f.dict() for f in facilities]
    with open('test_scanner_output.json', 'w') as f:
        json.dump(facilities_dict, f, indent=2)
    print(f"\n💾 Saved to test_scanner_output.json")
else:
    print("✗ No facilities found")
