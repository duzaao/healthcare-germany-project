"""
OSINT Agent - Data Enrichment Agent for German Healthcare Facilities
Specialized in extracting decision-makers and marketing information

Focus: DACH Market (Deutschland, Österreich, Schweiz)
"""
import json
import logging
import time
import os
import xml.etree.ElementTree as ET
from typing import List, Dict, Any, Optional
from pathlib import Path
from datetime import datetime

# Local imports
from .models import (
    EnrichedFacility, InputFacility, KeyPerson, ContactInfo, 
    BusinessInfo, ServicesOffered, MarketingIntel, DataSources, 
    EnrichmentMetadata, Address, Location, SocialMedia, OpeningHours
)
from .config import (
    OPENAI_API_KEY, FIRECRAWL_API_KEY, TAVILY_API_KEY,
    OPENAI_MODEL, OPENAI_TEMPERATURE,
    ROLE_MAPPING_DE, COMMON_PATHS,
    RATE_LIMIT_DELAY, MAX_RETRIES, RETRY_DELAY
)
from .scrapers import WebScraper, SearchEngine
from .extractor import LLMExtractor
from .utils import (
    normalize_phone, normalize_email, normalize_url,
    extract_emails_from_text, extract_phones_from_text,
    calculate_data_quality_score, dict_to_xml, rate_limit
)

# Logging configuration
logging.basicConfig(
    level=logging.INFO,
    format='%(asctime)s - %(name)s - %(levelname)s - %(message)s',
    handlers=[
        logging.FileHandler('osint_agent.log', encoding='utf-8'),
        logging.StreamHandler()
    ]
)
logger = logging.getLogger(__name__)


class OSINTAgent:
    """
    OSINT Agent for healthcare facility data enrichment.
    Focuses on extracting key people (Geschäftsführer, Vorstand, etc.) from Impressum pages.
    """
    
    def __init__(self):
        """Initialize agent with all required components"""
        logger.info("="*80)
        logger.info("🚀 Initializing OSINT Agent for DACH Market")
        logger.info("="*80)
        
        # API keys validation
        self._validate_api_keys()
        
        # Initialize components
        self.scraper = WebScraper(
            firecrawl_key=FIRECRAWL_API_KEY if FIRECRAWL_API_KEY else None,
            use_jina=True
        )
        
        # Initialize search engine (always available, even without Tavily)
        self.search_engine = SearchEngine(api_key=TAVILY_API_KEY if TAVILY_API_KEY else None)
        
        self.extractor = LLMExtractor(
            api_key=OPENAI_API_KEY,
            model=OPENAI_MODEL,
            temperature=OPENAI_TEMPERATURE
        )
        
        # Statistics
        self.stats = {
            'total_processed': 0,
            'successful': 0,
            'failed': 0,
            'key_people_found': 0,
            'impressum_found': 0,
        }
        
        logger.info("✓ Agent initialized successfully!\n")
    
    def _validate_api_keys(self):
        """Validate if required API keys are configured"""
        if not OPENAI_API_KEY:
            logger.error("✗ OPENAI_API_KEY not configured!")
            raise ValueError("OPENAI_API_KEY is required")
        
        if not TAVILY_API_KEY:
            logger.warning("⚠ TAVILY_API_KEY not configured - website search disabled")
        
        if not FIRECRAWL_API_KEY:
            logger.warning("⚠ FIRECRAWL_API_KEY not configured - using fallback")
    
    def enrich_facility(self, facility_data: Dict[str, Any]) -> Optional[EnrichedFacility]:
        """
        Enrich facility with OSINT data.
        
        Args:
            facility_data: Raw facility data (from scanner output)
            
        Returns:
            EnrichedFacility with enriched data or None if failed
        """
        start_time = time.time()
        self.stats['total_processed'] += 1
        
        # Parse input data
        try:
            input_facility = InputFacility(**facility_data)
        except Exception as e:
            logger.error(f"✗ Erro ao parsear facilidade: {e}")
            self.stats['failed'] += 1
            return None
        
        logger.info("="*80)
        logger.info(f"📍 Processing: {input_facility.name} ({input_facility.osm_id})")
        logger.info(f"   Type: {input_facility.facility_type}")
        
        # Handle both old format (dict) and new format (fields)
        if hasattr(input_facility, 'city'):
            city = input_facility.city
        elif hasattr(input_facility, 'address') and isinstance(input_facility.address, dict):
            city = input_facility.address.get('city', 'N/A')
        else:
            city = 'N/A'
        
        logger.info(f"   City: {city}")
        logger.info("="*80)
        
        # Create enriched object base (compatible with scanner data)
        enriched = EnrichedFacility(
            osm_id=input_facility.osm_id,
            name=input_facility.name,
            facility_type=input_facility.facility_type,
            country_code=getattr(input_facility, 'country_code', 'DE'),
            location=Location(**input_facility.location) if hasattr(input_facility, 'location') and input_facility.location else None,
            address=Address(**input_facility.address) if hasattr(input_facility, 'address') and isinstance(input_facility.address, dict) else None,
            website_url=getattr(input_facility, 'website', None),
            contacts=ContactInfo(phone_central=input_facility.phone) if hasattr(input_facility, 'phone') and input_facility.phone else ContactInfo(),
            data_sources=DataSources(),
            metadata=EnrichmentMetadata(),
        )
        
        # 1. Verifica/busca website oficial
        website_url = self._get_official_website(input_facility, enriched)
        
        if not website_url:
            logger.warning("⚠ No website - limited enrichment")
            if enriched.metadata.warnings is None:
                enriched.metadata.warnings = []
            enriched.metadata.warnings.append("No website found - limited enrichment")
            self._finalize_enrichment(enriched, start_time)
            return enriched
        
        enriched.verified_website = website_url
        enriched.data_sources.website_main = website_url
        
        # 2. Scrape main page with footer extraction
        logger.info("📄 Scraping main page...")
        main_page = self.scraper.scrape_url(website_url, extract_footer=True)
        
        if not main_page:
            logger.warning("⚠ Failed to scrape main page")
            if enriched.metadata.warnings is None:
                enriched.metadata.warnings = []
            enriched.metadata.warnings.append("Failed to scrape main page")
            self._finalize_enrichment(enriched, start_time)
            return enriched
        
        # 3. PRIORITY 1: Search for HR/Career pages (AGGRESSIVE)
        logger.info("🎯 Searching for HR/Career pages...")
        hr_pages = self._find_and_scrape_career_pages(website_url)
        
        if hr_pages:
            logger.info(f"✓ Found {len(hr_pages)} HR/Career pages")
            for page in hr_pages:
                self._extract_hr_contacts(page, enriched)
        
        # 4. Search and scrape IMPRESSUM (TOP PRIORITY for Managing Directors)
        logger.info("🎯 Searching for Impressum page...")
        impressum_data = self.scraper.find_and_scrape_impressum(website_url, COMMON_PATHS)
        
        if impressum_data:
            self.stats['impressum_found'] += 1
            enriched.data_sources.impressum_url = impressum_data.get('metadata', {}).get('url', '')
            logger.info(f"✓ Impressum found!")
            
            # EXTRACT DATA FROM IMPRESSUM (Core OSINT)
            self._extract_from_impressum(impressum_data, enriched)
        else:
            logger.warning("⚠ Impressum not found - using main page")
            if enriched.metadata.warnings is None:
                enriched.metadata.warnings = []
            enriched.metadata.warnings.append("Impressum not found")
        
        # 5. Extract data from IMPRESSUM + main page + footer (COMPREHENSIVE)
        logger.info("🧠 Extracting key people from all sources...")
        
        content_to_analyze = impressum_data['content'] if impressum_data else main_page['content']
        footer_text = main_page.get('footer', '')
        
        # Combine content: Impressum + Main + Footer for comprehensive extraction
        if impressum_data and footer_text:
            combined_content = f"IMPRESSUM:\n{impressum_data['content']}\n\nMAIN PAGE:\n{main_page['content']}\n\nFOOTER:\n{footer_text}"
        elif impressum_data:
            combined_content = f"IMPRESSUM:\n{impressum_data['content']}\n\nMAIN PAGE:\n{main_page['content']}"
        elif footer_text:
            combined_content = f"MAIN PAGE:\n{main_page['content']}\n\nFOOTER:\n{footer_text}"
        else:
            combined_content = main_page['content']
        
        # Extract key people if not already extracted from impressum
        if not enriched.key_people:
            self._extract_key_people(combined_content, enriched)
        
        # 6. Extract general contacts (from footer if available, otherwise from main)
        if footer_text:
            footer_contacts = self.extractor.extract_general_contacts(main_page.get('content', ''), footer_text)
            if footer_contacts:
                if not enriched.contacts:
                    enriched.contacts = ContactInfo()
                if footer_contacts.get('general_phone') and not enriched.contacts.phone_central:
                    enriched.contacts.phone_central = normalize_phone(footer_contacts['general_phone'])
                if footer_contacts.get('general_email') and not enriched.contacts.email_general:
                    enriched.contacts.email_general = normalize_email(footer_contacts['general_email'])
        
        # 7. DEEP SEARCH - If no HR contacts found, trigger detective mode
        if not enriched.hr_directors and self.search_engine:
            logger.info("🔍 No HR contacts found - activating Deep Search mode...")
            self._deep_search_hr(enriched)
        
        # 8. Extract business info
        self._extract_business_info(combined_content, enriched)
        
        # 9. Extract services and specialties
        self._extract_services(combined_content, enriched)
        
        # 10. Extract marketing intelligence
        self._extract_marketing_intel(combined_content, enriched)
        
        # 11. Extract additional contacts with REGEX (from all content)
        self._extract_additional_contacts(combined_content, enriched)
        
        # 12. Discover additional relevant pages
        self._discover_additional_pages(website_url, main_page, enriched)
        
        # Finalize enrichment
        self._finalize_enrichment(enriched, start_time)
        
        # Update statistics
        if len(enriched.key_people) > 0:
            self.stats['successful'] += 1
            self.stats['key_people_found'] += len(enriched.key_people)
        
        return enriched
    
    def _get_official_website(self, input_facility: InputFacility, enriched: EnrichedFacility) -> Optional[str]:
        """Get or search for facility's official website"""
        website = getattr(input_facility, 'website', None)
        if website:
            logger.info(f"✓ Website encontrado: {website}")
            return normalize_url(website)
        
        # Tenta buscar com Tavily
        if self.search_engine:
            logger.info("🔍 Buscando website oficial com Tavily...")
            
            # Handle different input formats
            if hasattr(input_facility, 'city'):
                city = input_facility.city
            elif hasattr(input_facility, 'address') and isinstance(input_facility.address, dict):
                city = input_facility.address.get('city', '')
            else:
                city = ''
            
            facility_type = input_facility.facility_type
            
            website = self.search_engine.find_official_website(
                input_facility.name,
                city,
                facility_type
            )
            
            if website:
                logger.info(f"✓ Website encontrado via busca: {website}")
                enriched.data_sources.search_queries_used.append(
                    f"{input_facility.name} {city} {facility_type}"
                )
                return website
        
        return None
    
    def _extract_from_impressum(self, impressum_data: Dict[str, Any], enriched: EnrichedFacility):
        """Extract critical data from Impressum page"""
        logger.info("🧠 Analyzing Impressum with LLM...")
        
        content = impressum_data.get('content', '')
        
        # Extrai pessoas-chave (foco principal)
        try:
            people_data = self.extractor.extract_key_people(
                content,
                enriched.name,
                ROLE_MAPPING_DE
            )
        except Exception as e:
            logger.error(f"Error in extract_key_people: {e}")
            import traceback
            traceback.print_exc()
            people_data = {"key_people": [], "managing_directors": [], "general_contacts": {}}
        
        # Processa pessoas-chave
        for person_data in people_data.get('key_people', []):
            person = KeyPerson(
                full_name=person_data.get('full_name'),
                title=person_data.get('title'),
                role=person_data.get('role'),
                department=person_data.get('department'),
                email=normalize_email(person_data.get('email')),
                phone=normalize_phone(person_data.get('phone')),
                source_url=enriched.data_sources.impressum_url
            )
            enriched.key_people.append(person)
        
        # Organiza por categoria
        enriched.managing_directors = people_data.get('managing_directors', [])
        enriched.medical_board = people_data.get('medical_board', [])
        enriched.care_directors = people_data.get('care_directors', [])
        enriched.hr_directors = people_data.get('hr_directors', [])
        
        # Contatos gerais
        general_contacts = people_data.get('general_contacts', {})
        if general_contacts:
            if not enriched.contacts:
                enriched.contacts = ContactInfo()
            
            # Telefones
            if general_contacts.get('phone_central'):
                enriched.contacts.phone_central = normalize_phone(general_contacts['phone_central'])
            if general_contacts.get('phone_reception'):
                enriched.contacts.phone_reception = normalize_phone(general_contacts['phone_reception'])
            if general_contacts.get('fax'):
                enriched.contacts.fax = normalize_phone(general_contacts['fax'])
            
            # Emails
            if general_contacts.get('email_general'):
                enriched.contacts.email_general = normalize_email(general_contacts['email_general'])
            if general_contacts.get('email_contact'):
                enriched.contacts.email_contact = normalize_email(general_contacts['email_contact'])
            
            # If there's a list of all contacts, use first available
            all_emails = general_contacts.get('all_emails_found', [])
            all_phones = general_contacts.get('all_phones_found', [])
            
            if all_emails and not enriched.contacts.email_general:
                for email in all_emails:
                    normalized = normalize_email(email)
                    if normalized:
                        enriched.contacts.email_general = normalized
                        break
            
            if all_phones and not enriched.contacts.phone_central:
                for phone in all_phones:
                    normalized = normalize_phone(phone)
                    if normalized:
                        enriched.contacts.phone_central = normalized
                        break
        
        logger.info(f"✓ Extracted {len(enriched.key_people)} key people from Impressum")
    
    def _extract_key_people(self, content: str, enriched: EnrichedFacility):
        """Extract key people from content"""
        logger.info("👥 Extracting key people...")
        
        people_data = self.extractor.extract_key_people(
            content,
            enriched.name,
            ROLE_MAPPING_DE
        )
        
        for person_data in people_data.get('key_people', []):
            person = KeyPerson(
                full_name=person_data.get('full_name'),
                title=person_data.get('title'),
                role=person_data.get('role'),
                department=person_data.get('department'),
                email=normalize_email(person_data.get('email')),
                phone=normalize_phone(person_data.get('phone')),
                source_url=enriched.data_sources.website_main
            )
            enriched.key_people.append(person)
        
        enriched.managing_directors.extend(people_data.get('managing_directors', []))
        enriched.medical_board.extend(people_data.get('medical_board', []))
        enriched.care_directors.extend(people_data.get('care_directors', []))
        enriched.hr_directors.extend(people_data.get('hr_directors', []))
    
    def _extract_business_info(self, content: str, enriched: EnrichedFacility):
        """Extract business information"""
        logger.info("🏢 Extracting business info...")
        
        business_data = self.extractor.extract_business_info(content, enriched.name)
        
        if business_data:
            # Extrai contatos antes de criar BusinessInfo
            contact_email = business_data.pop('contact_email', None)
            contact_phone = business_data.pop('contact_phone', None)
            contact_fax = business_data.pop('contact_fax', None)
            
            enriched.business_info = BusinessInfo(**business_data)
            enriched.metadata.fields_enriched.append('business_info')
            
            # Add contacts if they don't exist
            if not enriched.contacts:
                enriched.contacts = ContactInfo()
            
            if contact_email and not enriched.contacts.email_general:
                enriched.contacts.email_general = normalize_email(contact_email)
            if contact_phone and not enriched.contacts.phone_central:
                enriched.contacts.phone_central = normalize_phone(contact_phone)
            if contact_fax and not enriched.contacts.fax:
                enriched.contacts.fax = normalize_phone(contact_fax)
    
    def _extract_services(self, content: str, enriched: EnrichedFacility):
        """Extract services and specialties"""
        logger.info("🏥 Extracting services and specialties...")
        
        services_data = self.extractor.extract_services_and_specialties(content)
        
        if services_data:
            enriched.services = ServicesOffered(**services_data)
            enriched.metadata.fields_enriched.append('services')
    
    def _extract_marketing_intel(self, content: str, enriched: EnrichedFacility):
        """Extract marketing intelligence"""
        logger.info("📊 Extracting marketing intelligence...")
        
        marketing_data = self.extractor.extract_marketing_intel(content, enriched.name)
        
        if marketing_data:
            enriched.marketing_intel = MarketingIntel(**marketing_data)
            enriched.metadata.fields_enriched.append('marketing_intel')
    
    def _find_and_scrape_career_pages(self, base_url: str) -> List[Dict[str, Any]]:
        """Find and scrape career/HR pages - OTIMIZADO para velocidade"""
        # Reduced from 11 to 6 most relevant pages
        career_paths = [
            '/karriere', '/jobs', '/stellenangebote',
            '/team', '/kontakt', '/personal'
        ]
        
        found_pages = []
        
        for path in career_paths:
            try:
                from urllib.parse import urljoin
                test_url = urljoin(base_url, path)
                result = self.scraper.scrape_url(test_url)
                
                if result:
                    content = result.get('content', '').lower()
                    # Check if page contains HR-related keywords
                    if any(kw in content for kw in ['personal', 'karriere', 'recruiting', 'hr', 'stellenangebote']):
                        logger.info(f"   ✓ Found career page: {test_url}")
                        found_pages.append(result)
                        if len(found_pages) >= 2:  # Limit to 2 pages
                            break
            except:
                continue
            
            time.sleep(0.3)  # Rate limiting otimizado (era 0.5s)
        
        return found_pages
    
    def _extract_hr_contacts(self, page_data: Dict[str, Any], enriched: EnrichedFacility):
        """Extract HR contacts from career/team pages"""
        content = page_data.get('content', '')
        
        # Use LLM to extract HR contacts
        people_data = self.extractor.extract_key_people(
            content,
            enriched.name,
            ROLE_MAPPING_DE
        )
        
        # Look specifically for HR directors
        hr_people = []
        for person_data in people_data.get('key_people', []):
            role = person_data.get('role', '').lower()
            if any(kw in role for kw in ['personal', 'hr', 'recruiting', 'human resource']):
                hr_people.append(person_data)
        
        # Add HR people to enriched data
        for person_data in hr_people:
            person = KeyPerson(
                full_name=person_data.get('full_name'),
                title=person_data.get('title'),
                role=person_data.get('role'),
                department=person_data.get('department', 'HR'),
                email=normalize_email(person_data.get('email')),
                phone=normalize_phone(person_data.get('phone')),
                source_url=page_data.get('metadata', {}).get('url', '')
            )
            
            if person.full_name:
                enriched.key_people.append(person)
                
                # Categorize as HR director
                if person.full_name not in enriched.hr_directors:
                    enriched.hr_directors.append(person.full_name)
                    logger.info(f"   ✓ HR Contact found: {person.full_name} - {person.role}")
    
    def _deep_search_hr(self, enriched: EnrichedFacility):
        """Deep Search for HR contacts using Tavily search engine (Detective Mode) - OTIMIZADO"""
        facility_name = enriched.name
        city = enriched.address.city if enriched.address else ""
        
        logger.info(f"   🕵️ Detective Mode: Searching for HR contacts externally...")
        
        # Strategy A: Job Advertisement Search (PDF Hack) - max_results reduzido
        logger.info("   📄 Strategy A: Searching job postings (PDFs)...")
        query_a = f'"{facility_name}" "{city}" Stellenanzeige OR Stellenangebot "Ihr Ansprechpartner" filetype:pdf'
        results_a = self.search_engine.search(query_a, max_results=2, search_depth="advanced")  # Reduzido de 3 para 2
        
        if results_a:
            self._extract_hr_from_snippets(results_a, enriched, "Job Posting PDFs")
        
        # If HR found, stop searching
        if enriched.hr_directors:
            logger.info(f"   ✓ HR contact found via Strategy A!")
            return
        
        # Strategy B: Professional Network X-Ray (LinkedIn/Xing snippets) - max_results reduzido
        logger.info("   💼 Strategy B: Searching professional networks...")
        query_b = f'site:de.linkedin.com/in OR site:xing.com/profile "{facility_name}" ("Personalleitung" OR "HR Manager" OR "Recruiter" OR "Recruiting")'
        results_b = self.search_engine.search(query_b, max_results=3, search_depth="basic")  # Reduzido de 5 para 3
        
        if results_b:
            self._extract_hr_from_snippets(results_b, enriched, "Professional Networks")
        
        # If HR found, stop searching
        if enriched.hr_directors:
            logger.info(f"   ✓ HR contact found via Strategy B!")
            return
        
        # Strategy C: Direct Contact Search (only runs if not found yet) - reduced max_results
        logger.info("   📧 Strategy C: Direct contact search...")
        query_c = f'"{facility_name}" "Personalabteilung" Kontakt Email'
        results_c = self.search_engine.search(query_c, max_results=2, search_depth="basic")  # Reduzido de 3 para 2
        
        if results_c:
            self._extract_hr_from_snippets(results_c, enriched, "Direct Contact")
        
        if enriched.hr_directors:
            logger.info(f"   ✓ HR contact found via Strategy C!")
        else:
            logger.info("   ⚠ Deep Search complete - no HR contacts found")
    
    def _extract_hr_from_snippets(self, search_results: List[Dict[str, Any]], enriched: EnrichedFacility, source: str):
        """Extract HR contacts from search result snippets using LLM"""
        # Combine all snippets into text for analysis
        snippets_text = "\n\n".join([
            f"Title: {r.get('title', '')}\nURL: {r.get('url', '')}\nSnippet: {r.get('content', '')}"
            for r in search_results
        ])
        
        if not snippets_text.strip():
            return
        
        # Extract HR contacts from snippets
        people_data = self.extractor.extract_key_people(
            snippets_text,
            enriched.name,
            ROLE_MAPPING_DE
        )
        
        # Look for HR directors
        for person_data in people_data.get('key_people', []):
            role = person_data.get('role', '').lower()
            # Check if this is an HR role
            if any(kw in role for kw in ['personal', 'hr', 'recruiting', 'recruiter', 'human resource']):
                person = KeyPerson(
                    full_name=person_data.get('full_name'),
                    title=person_data.get('title'),
                    role=person_data.get('role'),
                    department=person_data.get('department', 'HR'),
                    email=normalize_email(person_data.get('email')),
                    phone=normalize_phone(person_data.get('phone')),
                    source_url=f"External Search ({source})"
                )
                
                if person.full_name:
                    # Check if not duplicate
                    if person.full_name not in [p.full_name for p in enriched.key_people]:
                        enriched.key_people.append(person)
                        
                        if person.full_name not in enriched.hr_directors:
                            enriched.hr_directors.append(person.full_name)
                            logger.info(f"      ✓ Found: {person.full_name} - {person.role} (via {source})")
    
    def _extract_additional_contacts(self, content: str, enriched: EnrichedFacility):
        """Extract additional emails and phones from text using REGEX"""
        logger.info("📧 Extracting additional contacts with regex...")
        
        # Convert content to string if not already
        if not isinstance(content, str):
            content = str(content)
        
        # Extract ALL emails and phones
        emails = extract_emails_from_text(content)
        phones = extract_phones_from_text(content)
        
        logger.info(f"   Found: {len(emails)} emails, {len(phones)} phones")
        
        if not enriched.contacts:
            enriched.contacts = ContactInfo()
        
        # === EMAILS ===
        if emails:
            # 1. Email geral (info@, kontakt@, contact@, praxis@)
            if not enriched.contacts.email_general:
                for email in emails:
                    if any(prefix in email.lower() for prefix in ['info@', 'kontakt@', 'contact@', 'praxis@', 'mail@']):
                        enriched.contacts.email_general = email
                        logger.info(f"   ✓ General email: {email}")
                        break
            
            # 2. If no general email found, use first one
            if not enriched.contacts.email_general and emails:
                enriched.contacts.email_general = emails[0]
                logger.info(f"   ✓ General email (fallback): {emails[0]}")
            
            # 3. Email de contato (se houver outro)
            if not enriched.contacts.email_contact and len(emails) > 1:
                # Pega um email diferente do geral
                for email in emails:
                    if email != enriched.contacts.email_general:
                        enriched.contacts.email_contact = email
                        logger.info(f"   ✓ Contact email: {email}")
                        break
        
        # === TELEFONES ===
        if phones:
            # 1. Telefone central
            if not enriched.contacts.phone_central:
                enriched.contacts.phone_central = phones[0]
                logger.info(f"   ✓ Central phone: {phones[0]}")
            
            # 2. Reception phone (if another exists)
            if not enriched.contacts.phone_reception and len(phones) > 1:
                enriched.contacts.phone_reception = phones[1]
                logger.info(f"   ✓ Reception phone: {phones[1]}")
            
            # 3. Fax (search for number with "fax" nearby)
            import re
            fax_pattern = r'(?:fax|telefax)[\s:]*(\+?[\d\s\-\(\)]+)'
            fax_matches = re.findall(fax_pattern, content.lower())
            if fax_matches and not enriched.contacts.fax:
                fax_normalized = normalize_phone(fax_matches[0])
                if fax_normalized:
                    enriched.contacts.fax = fax_normalized
                    logger.info(f"   ✓ Fax: {fax_normalized}")
    
    def _discover_additional_pages(self, base_url: str, main_page: Dict[str, Any], enriched: EnrichedFacility):
        """Discover and add URLs of relevant pages"""
        logger.info("🔗 Discovering additional pages...")
        
        html = main_page.get('html', '')
        
        # Busca URLs comuns
        import re
        patterns = {
            'team': r'href=["\']([^"\']*(?:team|mitarbeiter|personal)[^"\']*)["\']',
            'about': r'href=["\']([^"\']*(?:ueber-uns|about|unternehmen)[^"\']*)["\']',
            'contact': r'href=["\']([^"\']*(?:kontakt|contact)[^"\']*)["\']',
        }
        
        for page_type, pattern in patterns.items():
            matches = re.findall(pattern, html, re.IGNORECASE)
            if matches:
                url = normalize_url(matches[0], base_url)
                if page_type == 'team':
                    enriched.data_sources.team_page_url = url
                elif page_type == 'about':
                    enriched.data_sources.about_page_url = url
                elif page_type == 'contact':
                    enriched.data_sources.contact_page_url = url
    
    def _finalize_enrichment(self, enriched: EnrichedFacility, start_time: float):
        """Finaliza o enriquecimento calculando scores e metadados"""
        # Tempo de processamento
        enriched.metadata.processing_time_seconds = round(time.time() - start_time, 2)
        
        # Calcula score de qualidade
        try:
            enriched_dict = enriched.model_dump(mode='python')
            enriched.metadata.data_quality_score = calculate_data_quality_score(enriched_dict)
        except Exception as e:
            logger.warning(f"Erro ao calcular quality score: {e}")
            enriched.metadata.data_quality_score = 0
        
        # Define confidence level
        score = enriched.metadata.data_quality_score
        if score >= 80:
            enriched.metadata.confidence_level = "high"
        elif score >= 50:
            enriched.metadata.confidence_level = "medium"
        else:
            enriched.metadata.confidence_level = "low"
        
        logger.info(f"✓ Enrichment completed in {enriched.metadata.processing_time_seconds}s")
        logger.info(f"   Quality Score: {score}/100 ({enriched.metadata.confidence_level})")
        logger.info(f"   Key people: {len(enriched.key_people)}")
        logger.info("")
    
    def process_batch(self, input_file: str, output_file: str, limit: Optional[int] = None, skip: int = 0):
        """
        Process JSON file with multiple facilities.
        STREAMING MODE: Save each facility immediately after processing.
        
        Args:
            input_file: Input file path (scanner output)
            output_file: Output file path (JSON)
            limit: Limit number of facilities to process (None = all)
            skip: Skip first N facilities (for resuming)
        """
        logger.info("="*80)
        logger.info(f"📦 Batch Processing (STREAMING MODE)")
        logger.info(f"   Input: {input_file}")
        logger.info(f"   Output: {output_file}")
        logger.info(f"   Skip: {skip} facilities")
        logger.info(f"   Limit: {limit if limit else 'No limit'}")
        logger.info("="*80)
        
        # Carrega dados de entrada
        with open(input_file, 'r', encoding='utf-8') as f:
            facilities = json.load(f)
        
        # Skip facilities if resuming
        if skip > 0:
            facilities = facilities[skip:]
            logger.info(f"⏭️ Skipping first {skip} facilities (resuming from {skip+1})")
        
        if limit:
            facilities = facilities[:limit]
        
        total = len(facilities)
        total_original = len(json.load(open(input_file)))
        logger.info(f"\n📊 Total facilities to process: {total} (of {total_original} total)\n")
        
        # Change extension to .json if .xml
        if output_file.endswith('.xml'):
            output_file = output_file.replace('.xml', '.json')
        
        # Resume mode disabled - always create new file for simplicity
        is_resuming = False
        
        # Initialize output file with metadata and open facilities array
        self._initialize_streaming_json(output_file, total)
        
        # Processa cada facilidade e salva imediatamente
        for idx, facility_data in enumerate(facilities, 1):
            logger.info(f"\n{'='*80}")
            logger.info(f"Progress: {idx}/{total} ({idx/total*100:.1f}%)")
            logger.info(f"{'='*80}")
            
            try:
                enriched = self.enrich_facility(facility_data)
                
                if enriched:
                    # Salva imediatamente no arquivo (streaming)
                    self._append_to_streaming_json(enriched, output_file, is_last=(idx == total))
                    logger.info(f"✓ Saved to {output_file} ({skip + idx}/{total_original})")
                    
                    # Rate limiting
                    if idx < total:
                        rate_limit(RATE_LIMIT_DELAY)
                
            except Exception as e:
                logger.error(f"✗ Fatal error processing facility: {e}")
                self.stats['failed'] += 1
                continue
        
        # Finalize JSON structure
        self._finalize_streaming_json(output_file)
        
        # Final report
        self._print_final_report()
        
        file_size = os.path.getsize(output_file) / (1024 * 1024)
        logger.info(f"\n💾 Final file: {output_file} ({file_size:.2f} MB)")
    
    def _initialize_streaming_json(self, output_file: str, total: int):
        """Initialize JSON file with metadata and open facilities array"""
        with open(output_file, 'w', encoding='utf-8') as f:
            f.write('{\n')
            f.write('  "metadata": {\n')
            f.write(f'    "generated_at": "{datetime.now().isoformat()}",\n')
            f.write(f'    "total_facilities_expected": {total},\n')
            f.write('    "enrichment_version": "1.0",\n')
            f.write('    "region": "DACH (Germany, Austria, Switzerland)"\n')
            f.write('  },\n')
            f.write('  "facilities": [\n')
    
    def _append_to_streaming_json(self, facility: EnrichedFacility, output_file: str, is_last: bool = False):
        """Append a facility to the JSON file immediately"""
        facility_json = facility.model_dump_json(exclude_none=True, indent=2)
        
        # Parse and re-indent to match file structure (4 spaces)
        facility_dict = json.loads(facility_json)
        facility_str = json.dumps(facility_dict, ensure_ascii=False, indent=2)
        
        # Indent all lines by 4 spaces
        indented = '\n'.join('    ' + line if line else line for line in facility_str.split('\n'))
        
        with open(output_file, 'a', encoding='utf-8') as f:
            f.write(indented)
            if not is_last:
                f.write(',\n')
            else:
                f.write('\n')
    
    def _append_to_existing_json(self, facility: EnrichedFacility, output_file: str, is_last: bool = False):
        """Append to existing JSON file - SIMPLIFICADO"""
        
        # Read entire file
        with open(output_file, 'r', encoding='utf-8') as f:
            content = f.read()
        
        # Remove final closing: ]\n} or ]  }
        content = content.rstrip()
        if content.endswith('}'):
            content = content[:-1].rstrip()  # Remove }
        if content.endswith(']'):
            content = content[:-1].rstrip()  # Remove ]
        
        # Prepare new facility
        facility_json = facility.model_dump_json(exclude_none=True, indent=2)
        facility_dict = json.loads(facility_json)
        facility_str = json.dumps(facility_dict, ensure_ascii=False, indent=2)
        indented = '\n'.join('    ' + line if line else line for line in facility_str.split('\n'))
        
        # Rebuild file
        with open(output_file, 'w', encoding='utf-8') as f:
            f.write(content)
            f.write(',\n')  # Add comma before new item
            f.write(indented)
            if is_last:
                f.write('\n  ]\n}\n')
            else:
                f.write('\n  ]\n}\n')
    
    def _finalize_streaming_json(self, output_file: str):
        """Close the JSON structure"""
        with open(output_file, 'a', encoding='utf-8') as f:
            f.write('  ]\n')
            f.write('}\n')
    
    def _save_to_json(self, facilities: List[EnrichedFacility], output_file: str):
        """Save enriched facilities as JSON (LEGACY - not used in streaming mode)"""
        # Change extension to .json if .xml
        if output_file.endswith('.xml'):
            output_file = output_file.replace('.xml', '.json')
        
        logger.info(f"\n💾 Saving results to JSON: {output_file}")
        
        # Convert to dict
        output_data = {
            "metadata": {
                "generated_at": datetime.now().isoformat(),
                "total_facilities": len(facilities),
                "enrichment_version": "1.0",
                "region": "DACH (Germany, Austria, Switzerland)"
            },
            "facilities": [json.loads(facility.model_dump_json(exclude_none=True)) for facility in facilities]
        }
        
        with open(output_file, 'w', encoding='utf-8') as f:
            json.dump(output_data, f, ensure_ascii=False, indent=2)
        
        file_size = os.path.getsize(output_file) / (1024 * 1024)
        logger.info(f"✓ JSON saved successfully! ({len(facilities)} facilities, {file_size:.2f} MB)")
    
    def _print_final_report(self):
        """Print final statistics report"""
        logger.info("\n" + "="*80)
        logger.info("📊 FINAL PROCESSING REPORT")
        logger.info("="*80)
        logger.info(f"Total processed:        {self.stats['total_processed']}")
        logger.info(f"Successful:             {self.stats['successful']}")
        logger.info(f"Failed:                 {self.stats['failed']}")
        logger.info(f"Success rate:           {self.stats['successful']/max(self.stats['total_processed'],1)*100:.1f}%")
        logger.info(f"Total key people:       {self.stats['key_people_found']}")
        logger.info(f"Impressum found:        {self.stats['impressum_found']}")
        logger.info(f"Impressum rate:         {self.stats['impressum_found']/max(self.stats['total_processed'],1)*100:.1f}%")
        logger.info("="*80)


def main():
    """Main function"""
    import argparse
    
    parser = argparse.ArgumentParser(
        description="OSINT Agent - German healthcare facility data enrichment"
    )
    parser.add_argument(
        '--input',
        type=str,
        default='../alemanha.json',
        help='Arquivo JSON de entrada (default: ../alemanha.json)'
    )
    parser.add_argument(
        '--output',
        type=str,
        default='enriched_facilities_dach.json',
        help='Output JSON file (default: enriched_facilities_dach.json)'
    )
    parser.add_argument(
        '--limit',
        type=int,
        default=None,
        help='Limit number of facilities to process (default: all)'
    )
    parser.add_argument(
        '--skip',
        type=int,
        default=0,
        help='Skip first N facilities (for resuming from interruption)'
    )
    
    args = parser.parse_args()
    
    # If resuming (skip > 0), create new file with suffix
    if args.skip > 0:
        args.output = f'alemanha_final_parte{args.skip}.json'
        logger.info(f"🔄 Resume mode detected - creating new file: {args.output}")
    
    # Cria e executa agente
    agent = OSINTAgent()
    agent.process_batch(
        input_file=args.input,
        output_file=args.output,
        limit=args.limit,
        skip=args.skip
    )


if __name__ == "__main__":
    main()
