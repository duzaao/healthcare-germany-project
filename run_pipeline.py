#!/usr/bin/env python3
"""
Complete pipeline: Scan → Clean → Enrich with OSINT
"""

import sys
import os
import subprocess
import json
import logging
from pathlib import Path

# Load .env file
try:
    from dotenv import load_dotenv
    load_dotenv()
except ImportError:
    pass

logging.basicConfig(
    level=logging.INFO,
    format='%(asctime)s [%(levelname)s] %(message)s'
)
logger = logging.getLogger(__name__)


def check_api_keys() -> bool:
    """Check required API keys"""
    required = ['OPENAI_API_KEY', 'TAVILY_API_KEY']
    missing = [k for k in required if not os.getenv(k)]
    
    if missing:
        logger.error(f"Missing API keys: {', '.join(missing)}")
        return False
    
    return True


def run_command(cmd: list, description: str) -> bool:
    """Run subprocess command"""
    logger.info(f"\n{'='*80}")
    logger.info(description)
    logger.info(f"{'='*80}")
    
    try:
        result = subprocess.run(cmd, check=True, capture_output=False)
        return result.returncode == 0
    except subprocess.CalledProcessError as e:
        logger.error(f"Command failed: {e}")
        return False


def count_facilities(json_file: str) -> int:
    """Count facilities in JSON file"""
    if not Path(json_file).exists():
        return 0
    
    with open(json_file, 'r') as f:
        data = json.load(f)
    
    return len(data)


def main():
    """Complete enrichment pipeline"""
    
    if len(sys.argv) < 2:
        print("Usage: python3 run_pipeline.py <facility_type> [--skip-scan] [--skip-clean] [--sheets]")
        print("\nExamples:")
        print("  python3 run_pipeline.py nursing_homes")
        print("  python3 run_pipeline.py hospitals --skip-scan")
        print("  python3 run_pipeline.py all_healthcare --sheets")
        sys.exit(1)
    
    facility_type = sys.argv[1]
    skip_scan = '--skip-scan' in sys.argv
    skip_clean = '--skip-clean' in sys.argv
    export_sheets = '--sheets' in sys.argv
    
    logger.info("="*80)
    logger.info("COMPLETE HEALTHCARE FACILITY PIPELINE")
    logger.info("="*80)
    logger.info(f"Facility type: {facility_type}")
    logger.info(f"Skip scan: {skip_scan}")
    logger.info(f"Skip clean: {skip_clean}")
    logger.info(f"Export sheets: {export_sheets}")
    logger.info("="*80)
    
    # Check API keys
    if not check_api_keys():
        logger.error("[ERROR] Missing required API keys")
        sys.exit(1)
    
    # File paths
    raw_file = f"{facility_type}_output.json"
    clean_file = f"{facility_type}_output_clean.json"
    enriched_file = f"{facility_type}_enriched.json"
    
    # Step 1: Geographic scan
    if not skip_scan:
        success = run_command(
            ['python3', 'run_scanner.py', facility_type],
            f"STEP 1: Scanning {facility_type}"
        )
        
        if not success:
            logger.error("[ERROR] Scan failed")
            sys.exit(1)
        
        count = count_facilities(raw_file)
        logger.info(f"[OK] Scanned {count} facilities")
    else:
        logger.info("STEP 1: Skipped (using existing scan)")
    
    # Step 2: Clean and deduplicate
    if not skip_clean:
        if not Path(raw_file).exists():
            logger.error(f"[ERROR] Scan file not found: {raw_file}")
            sys.exit(1)
        
        success = run_command(
            ['python3', 'scripts/clean_and_deduplicate.py', raw_file, clean_file],
            "STEP 2: Cleaning and deduplicating"
        )
        
        if not success:
            logger.error("[ERROR] Cleaning failed")
            sys.exit(1)
        
        count = count_facilities(clean_file)
        logger.info(f"[OK] Cleaned: {count} facilities")
    else:
        logger.info("STEP 2: Skipped (using existing clean)")
        clean_file = raw_file
    
    # Step 3: OSINT enrichment
    if not Path(clean_file).exists():
        logger.error(f"[ERROR] Clean file not found: {clean_file}")
        sys.exit(1)
    
    osint_cmd = ['python3', 'run_osint.py', clean_file, enriched_file]
    if export_sheets:
        osint_cmd.append('--sheets')
    
    success = run_command(
        osint_cmd,
        "STEP 3: OSINT enrichment (extracting key people, contacts)"
    )
    
    if not success:
        logger.error("[ERROR] OSINT enrichment failed")
        sys.exit(1)
    
    count = count_facilities(enriched_file)
    logger.info(f"[OK] Enriched: {count} facilities")
    
    # Final summary
    logger.info("\n" + "="*80)
    logger.info("PIPELINE COMPLETE")
    logger.info("="*80)
    logger.info(f"Raw scan: {raw_file}")
    logger.info(f"Cleaned: {clean_file}")
    logger.info(f"Enriched: {enriched_file}")
    
    if export_sheets:
        logger.info("Data exported to Google Sheets")
    
    logger.info("="*80)
    logger.info("[OK] All steps completed successfully")


if __name__ == "__main__":
    main()
