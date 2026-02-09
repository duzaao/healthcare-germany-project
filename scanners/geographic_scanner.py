#!/usr/bin/env python3
"""
Geographic scanner for healthcare facilities using Overpass API
Supports multiple facility types with configurable queries
"""

import json
import time
import logging
import sys
import threading
from typing import List, Optional, Dict, Set
from pathlib import Path
from dataclasses import dataclass
from datetime import datetime
from concurrent.futures import ThreadPoolExecutor, as_completed

import requests
from requests.adapters import HTTPAdapter
from urllib3.util.retry import Retry

from shared.models import Facility, FacilityType, Address, GeoLocation
from shared.geo_utils import BoundingBox, SwissBorderService, validate_german_postcode
from scanners.config import FACILITY_CONFIGS, SCAN_REGIONS


logging.basicConfig(
    level=logging.INFO,
    format='%(asctime)s [%(levelname)s] %(message)s',
    datefmt='%Y-%m-%d %H:%M:%S',
    handlers=[
        logging.StreamHandler(sys.stdout),
        logging.FileHandler('scan_log.txt', encoding='utf-8')
    ]
)
logger = logging.getLogger(__name__)


@dataclass
class GridTile:
    id: int
    bbox: BoundingBox
    status: str = "pending"
    facility_count: int = 0
    processed_at: Optional[str] = None
    error: Optional[str] = None
    retry_count: int = 0


class GridManager:
    """Manages grid tiles and scan progress with state persistence"""
    
    def __init__(self, state_file: str = "scan_progress.json"):
        self.state_file = Path(state_file)
        self.tiles: List[GridTile] = []
        self.processed_facilities: Set[str] = set()
        self.saved_facilities: List[Dict] = []
        
    def generate_grid(self, min_lat: float, max_lat: float, min_lon: float, 
                     max_lon: float, tile_size: float = 0.1) -> List[GridTile]:
        """Generate grid tiles for the scan region"""
        tiles = []
        tile_id = 0
        
        lat = min_lat
        while lat < max_lat:
            lon = min_lon
            while lon < max_lon:
                bbox = BoundingBox(
                    min_lat=lat,
                    max_lat=min(lat + tile_size, max_lat),
                    min_lon=lon,
                    max_lon=min(lon + tile_size, max_lon)
                )
                tiles.append(GridTile(id=tile_id, bbox=bbox))
                tile_id += 1
                lon += tile_size
            lat += tile_size
        
        self.tiles = tiles
        logger.info(f"Generated {len(tiles)} grid tiles")
        return tiles

    def load_state(self) -> None:
        """Load previous scan state from disk"""
        if not self.state_file.exists():
            logger.info("No previous state found, starting fresh")
            return
        
        try:
            with open(self.state_file, 'r', encoding='utf-8') as f:
                data = json.load(f)
            
            for tile_data in data.get('tiles', []):
                tile = GridTile(
                    id=tile_data['id'],
                    bbox=BoundingBox(**tile_data['bbox']),
                    status=tile_data['status'],
                    facility_count=tile_data.get('facility_count', 0),
                    processed_at=tile_data.get('processed_at'),
                    error=tile_data.get('error'),
                    retry_count=tile_data.get('retry_count', 0)
                )
                self.tiles.append(tile)
            
            self.processed_facilities = set(data.get('processed_facilities', []))
            self.saved_facilities = data.get('saved_facilities', [])
            logger.info(f"Loaded state: {len(self.tiles)} tiles, {len(self.saved_facilities)} facilities")
        except Exception as e:
            logger.error(f"Failed to load state: {e}")

    def save_state(self) -> None:
        """Save current scan state to disk"""
        data = {
            'tiles': [
                {
                    'id': tile.id,
                    'bbox': {
                        'min_lat': tile.bbox.min_lat,
                        'max_lat': tile.bbox.max_lat,
                        'min_lon': tile.bbox.min_lon,
                        'max_lon': tile.bbox.max_lon
                    },
                    'status': tile.status,
                    'facility_count': tile.facility_count,
                    'processed_at': tile.processed_at,
                    'error': tile.error,
                    'retry_count': tile.retry_count
                }
                for tile in self.tiles
            ],
            'processed_facilities': list(self.processed_facilities),
            'saved_facilities': self.saved_facilities,
            'last_updated': datetime.now().isoformat()
        }
        
        with open(self.state_file, 'w', encoding='utf-8') as f:
            json.dump(data, f, indent=2, ensure_ascii=False)

    def get_pending_tiles(self) -> List[GridTile]:
        return [t for t in self.tiles if t.status == "pending"]

    def mark_completed(self, tile: GridTile, facility_count: int) -> None:
        tile.status = "completed"
        tile.facility_count = facility_count
        tile.processed_at = datetime.now().isoformat()

    def mark_failed(self, tile: GridTile, error: str, max_retries: int = 3) -> None:
        tile.retry_count += 1
        tile.error = error
        if tile.retry_count >= max_retries:
            tile.status = "failed"
            logger.warning(f"Tile {tile.id} permanently failed after {tile.retry_count} attempts")
        else:
            tile.status = "pending"
        tile.processed_at = datetime.now().isoformat()

    def get_statistics(self) -> Dict:
        total = len(self.tiles)
        completed = len([t for t in self.tiles if t.status == "completed"])
        failed = len([t for t in self.tiles if t.status == "failed"])
        skipped = len([t for t in self.tiles if t.status == "skipped"])
        pending = len([t for t in self.tiles if t.status == "pending"])
        
        return {
            'total': total,
            'completed': completed,
            'failed': failed,
            'skipped': skipped,
            'pending': pending,
            'progress_pct': (completed / total * 100) if total > 0 else 0
        }


class OverpassClient:
    """HTTP client for Overpass API with retry logic"""
    
    OVERPASS_URL = "https://overpass-api.de/api/interpreter"
    DEFAULT_TIMEOUT = 180

    def __init__(self, max_retries: int = 3, backoff_factor: float = 2.0):
        self.session = requests.Session()
        retry_strategy = Retry(
            total=max_retries,
            backoff_factor=backoff_factor,
            status_forcelist=[429, 500, 502, 503, 504],
            allowed_methods=["POST"]
        )
        adapter = HTTPAdapter(max_retries=retry_strategy)
        self.session.mount("https://", adapter)
        self.session.mount("http://", adapter)
        self.session.headers.update({
            "Accept": "application/json",
            "User-Agent": "HealthcareScanner/3.0"
        })

    def execute_query(self, query: str, timeout: int = DEFAULT_TIMEOUT) -> Dict:
        try:
            response = self.session.post(
                self.OVERPASS_URL,
                data=query,
                timeout=timeout
            )
            response.raise_for_status()
            return response.json()
        except requests.exceptions.RequestException as e:
            raise RuntimeError(f"Overpass API request failed: {e}")


class NominatimAPI:
    """Reverse geocoding service for missing postcodes"""
    
    BASE_URL = "https://nominatim.openstreetmap.org/reverse"
    
    def __init__(self):
        self.cache = {}
        self.cache_lock = threading.Lock()
        self.rate_limit_lock = threading.Lock()
        self.last_request_time = 0
        
    def reverse_geocode(self, lat: float, lon: float) -> Optional[Dict]:
        cache_key = (round(lat, 5), round(lon, 5))
        
        with self.cache_lock:
            if cache_key in self.cache:
                return self.cache[cache_key]
        
        with self.rate_limit_lock:
            elapsed = time.time() - self.last_request_time
            if elapsed < 1.0:
                time.sleep(1.0 - elapsed)
            
            try:
                response = requests.get(
                    self.BASE_URL,
                    params={'lat': lat, 'lon': lon, 'format': 'json'},
                    headers={'User-Agent': 'HealthcareScanner/3.0'},
                    timeout=30
                )
                self.last_request_time = time.time()
                
                if response.status_code == 200:
                    data = response.json()
                    with self.cache_lock:
                        self.cache[cache_key] = data
                    return data
            except Exception as e:
                logger.debug(f"Nominatim request failed: {e}")
            
            return None


class FacilityParser:
    """Parses OSM elements into Facility objects"""
    
    def __init__(self, facility_config: dict, border_service: SwissBorderService, 
                 nominatim: Optional[NominatimAPI] = None):
        self.config = facility_config
        self.border_service = border_service
        self.nominatim = nominatim
        
    def parse_element(self, element: Dict) -> Optional[Facility]:
        """Parse OSM element into Facility with optional reverse geocoding"""
        tags = element.get("tags", {})
        name = tags.get("name")
        
        if not name:
            return None

        lat = element.get("lat") or element.get("center", {}).get("lat")
        lon = element.get("lon") or element.get("center", {}).get("lon")
        
        if lat is None or lon is None:
            return None

        if not self.border_service.is_within_range(lat, lon):
            return None

        postcode = tags.get("addr:postcode")
        city = tags.get("addr:city")
        street = tags.get("addr:street")
        housenumber = tags.get("addr:housenumber")
        
        if self.config.get("use_nominatim") and not postcode and self.nominatim:
            geocode_data = self.nominatim.reverse_geocode(lat, lon)
            if geocode_data:
                address_data = geocode_data.get("address", {})
                country_code = address_data.get("country_code", "").upper()
                
                if country_code and country_code != "DE":
                    return None
                
                postcode = address_data.get("postcode")
                if not city:
                    city = address_data.get("city") or address_data.get("town") or address_data.get("village")
                if not street:
                    street = address_data.get("road")
                if not housenumber:
                    housenumber = address_data.get("house_number")

        if self.config.get("requires_postcode_validation"):
            if not validate_german_postcode(postcode, tags):
                return None

        address = Address(
            street=street,
            housenumber=housenumber,
            postcode=postcode,
            city=city
        )

        location = GeoLocation(latitude=lat, longitude=lon)
        osm_id = f"{element['type']}/{element['id']}"

        facility_type_str = self.config.get("facility_type", "unknown")
        facility_type = FacilityType(facility_type_str)

        return Facility(
            name=name,
            facility_type=facility_type,
            location=location,
            address=address,
            osm_id=osm_id,
            phone=tags.get("phone") or tags.get("contact:phone"),
            website=tags.get("website") or tags.get("contact:website"),
            beds=self._extract_beds(tags)
        )
    
    def _extract_beds(self, tags: Dict) -> Optional[int]:
        """Extract bed count from tags"""
        beds_str = tags.get("beds") or tags.get("capacity:beds")
        if beds_str:
            try:
                return int(beds_str)
            except ValueError:
                pass
        return None


class GeographicScanner:
    """Main scanner for healthcare facilities using grid-based approach"""
    
    def __init__(self, facility_type: str = "nursing_homes", region: str = "swiss_border",
                 rate_limit_seconds: float = 3.0, state_file: str = "scan_progress.json"):
        
        if facility_type not in FACILITY_CONFIGS:
            raise ValueError(f"Unknown facility type: {facility_type}")
        if region not in SCAN_REGIONS:
            raise ValueError(f"Unknown region: {region}")
        
        self.facility_config = FACILITY_CONFIGS[facility_type]
        self.region_config = SCAN_REGIONS[region]
        self.rate_limit_seconds = rate_limit_seconds
        
        self.overpass = OverpassClient(max_retries=3, backoff_factor=2.0)
        self.border_service = SwissBorderService()
        self.nominatim = NominatimAPI() if self.facility_config.get("use_nominatim") else None
        self.parser = FacilityParser(self.facility_config, self.border_service, self.nominatim)
        self.grid_manager = GridManager(state_file=state_file)
        self.all_facilities: List[Facility] = []
        
        logger.info(f"Scanner initialized: {self.facility_config['name']}")
        logger.info(f"Region: {self.region_config['name']}")

    def scan(self) -> List[Facility]:
        """Execute grid scan for configured facility type and region"""
        logger.info("=" * 80)
        logger.info(f"STARTING SCAN: {self.facility_config['name']}")
        logger.info("=" * 80)
        
        self.grid_manager.load_state()
        
        if self.grid_manager.saved_facilities:
            logger.info(f"Restoring {len(self.grid_manager.saved_facilities)} facilities from previous session")
            for fac_data in self.grid_manager.saved_facilities:
                try:
                    facility = Facility(**fac_data)
                    self.all_facilities.append(facility)
                except Exception as e:
                    logger.warning(f"Failed to restore facility: {e}")
        
        if not self.grid_manager.tiles:
            self.grid_manager.generate_grid(
                self.region_config['min_lat'],
                self.region_config['max_lat'],
                self.region_config['min_lon'],
                self.region_config['max_lon'],
                self.region_config['tile_size']
            )
        
        pending_tiles = self.grid_manager.get_pending_tiles()
        total_tiles = len(self.grid_manager.tiles)
        
        logger.info(f"Grid Status: {total_tiles} total tiles, {len(pending_tiles)} pending")
        
        workers = self.facility_config.get("parallel_workers", 1)
        
        if workers > 1:
            self._scan_parallel(pending_tiles, total_tiles, workers)
        else:
            self._scan_sequential(pending_tiles, total_tiles)
        
        self._retry_failed_tiles()
        
        logger.info("\n" + "=" * 80)
        logger.info("SCAN COMPLETED")
        final_stats = self.grid_manager.get_statistics()
        logger.info(f"Total tiles: {final_stats['total']}")
        logger.info(f"Completed: {final_stats['completed']}")
        logger.info(f"Skipped: {final_stats['skipped']}")
        logger.info(f"Failed: {final_stats['failed']}")
        logger.info(f"Total unique facilities: {len(self.all_facilities)}")
        logger.info("=" * 80)
        
        return self.all_facilities

    def _scan_sequential(self, pending_tiles: List[GridTile], total_tiles: int) -> None:
        """Sequential scanning (single thread)"""
        for idx, tile in enumerate(pending_tiles):
            self._process_tile(tile, idx, total_tiles)
            
            if idx < len(pending_tiles) - 1:
                time.sleep(self.rate_limit_seconds)

    def _scan_parallel(self, pending_tiles: List[GridTile], total_tiles: int, workers: int) -> None:
        """Parallel scanning with thread pool"""
        logger.info(f"Using {workers} parallel workers")
        
        with ThreadPoolExecutor(max_workers=workers) as executor:
            futures = {executor.submit(self._process_tile, tile, idx, total_tiles): tile 
                      for idx, tile in enumerate(pending_tiles)}
            
            for future in as_completed(futures):
                tile = futures[future]
                try:
                    future.result()
                except Exception as e:
                    logger.error(f"Tile {tile.id} processing failed: {e}")
                    self.grid_manager.mark_failed(tile, str(e))
                    self.grid_manager.save_state()

    def _process_tile(self, tile: GridTile, idx: int, total_tiles: int) -> None:
        """Process a single grid tile"""
        stats = self.grid_manager.get_statistics()
        logger.info(f"\nProcessing Tile {tile.id + 1}/{total_tiles} (Progress: {stats['progress_pct']:.1f}%)")
        
        if not self.border_service.bbox_intersects_buffer(tile.bbox):
            logger.info(f"Tile {tile.id} skipped (outside buffer)")
            tile.status = "skipped"
            self.grid_manager.save_state()
            return
        
        try:
            query = self.facility_config['overpass_query'](tile.bbox.to_bbox_string())
            data = self.overpass.execute_query(query, timeout=120)
            
            elements = data.get("elements", [])
            facilities = []
            
            for element in elements:
                facility = self.parser.parse_element(element)
                if facility and facility.osm_id not in self.grid_manager.processed_facilities:
                    facilities.append(facility)
                    self.grid_manager.processed_facilities.add(facility.osm_id)
            
            self.all_facilities.extend(facilities)
            self.grid_manager.mark_completed(tile, len(facilities))
            logger.info(f"Tile {tile.id}: Found {len(facilities)} facilities (Total: {len(self.all_facilities)})")
            
        except Exception as e:
            logger.error(f"Tile {tile.id} failed: {e}")
            self.grid_manager.mark_failed(tile, str(e))
        
        self.grid_manager.saved_facilities = [f.model_dump(mode='json') for f in self.all_facilities]
        self.grid_manager.save_state()

    def _retry_failed_tiles(self) -> None:
        """Retry tiles that failed in first pass"""
        retry_tiles = self.grid_manager.get_pending_tiles()
        if retry_tiles:
            logger.info(f"\nRETRYING {len(retry_tiles)} FAILED TILES")
            time.sleep(10)
            
            for idx, tile in enumerate(retry_tiles):
                logger.info(f"Retry {idx + 1}/{len(retry_tiles)} - Tile {tile.id}")
                self._process_tile(tile, idx, len(retry_tiles))
                time.sleep(self.rate_limit_seconds * 2)

    def export_json(self, filepath: str = "output.json") -> None:
        """Export facilities to JSON file"""
        data = [f.model_dump(mode='json') for f in self.all_facilities]
        Path(filepath).write_text(
            json.dumps(data, ensure_ascii=False, indent=2),
            encoding='utf-8'
        )
        logger.info(f"Exported {len(self.all_facilities)} facilities to {filepath}")


def main():
    import sys
    
    facility_type = sys.argv[1] if len(sys.argv) > 1 else "nursing_homes"
    region = sys.argv[2] if len(sys.argv) > 2 else "swiss_border"
    
    scanner = GeographicScanner(
        facility_type=facility_type,
        region=region,
        rate_limit_seconds=3.0,
        state_file=f"scan_{facility_type}.json"
    )
    
    facilities = scanner.scan()
    scanner.export_json(f"{facility_type}_output.json")
    
    logger.info(f"\nScan complete. Found {len(facilities)} facilities.")


if __name__ == "__main__":
    main()
