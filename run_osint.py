#!/usr/bin/env python3
"""
Run OSINT enrichment on scanned facilities
"""

import json
import logging
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parent))

from osint.agent import OSINTAgent

logging.basicConfig(
    level=logging.INFO,
    format='%(asctime)s [%(levelname)s] %(message)s',
    datefmt='%Y-%m-%d %H:%M:%S',
    handlers=[
        logging.StreamHandler(sys.stdout),
        logging.FileHandler('osint_enrichment.log', encoding='utf-8')
    ]
)
logger = logging.getLogger(__name__)


def main():
    """Main enrichment workflow"""
    
    if len(sys.argv) < 2:
        print("Usage: python3 run_osint.py <input_file> [output_file] [--limit N] [--skip N]")
        print("\nExamples:")
        print("  python3 run_osint.py all_facilities_comprehensive_clean.json")
        print("  python3 run_osint.py nursing_homes_output_clean.json enriched_nursing.json")
        print("  python3 run_osint.py facilities.json output.json --limit 100")
        print("  python3 run_osint.py facilities.json output.json --skip 50 --limit 50")
        sys.exit(1)
    
    input_file = sys.argv[1]
    
    # Parse arguments
    output_file = None
    limit = None
    skip = 0
    
    i = 2
    while i < len(sys.argv):
        if sys.argv[i] == '--limit' and i + 1 < len(sys.argv):
            limit = int(sys.argv[i + 1])
            i += 2
        elif sys.argv[i] == '--skip' and i + 1 < len(sys.argv):
            skip = int(sys.argv[i + 1])
            i += 2
        elif not output_file:
            output_file = sys.argv[i]
            i += 1
        else:
            i += 1
    
    if not output_file:
        output_file = input_file.replace('.json', '_enriched.json')
    
    logger.info("="*80)
    logger.info("OSINT ENRICHMENT PIPELINE")
    logger.info("="*80)
    logger.info(f"Input: {input_file}")
    logger.info(f"Output: {output_file}")
    logger.info(f"Skip: {skip} facilities")
    logger.info(f"Limit: {limit if limit else 'No limit'}")
    logger.info("="*80)
    
    # Initialize agent and run batch processing
    agent = OSINTAgent()
    agent.process_batch(
        input_file=input_file,
        output_file=output_file,
        limit=limit,
        skip=skip
    )
    
    logger.info(f"\n[OK] Enrichment complete - {output_file}")


if __name__ == "__main__":
    main()
