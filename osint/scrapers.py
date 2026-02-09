"""Web scrapers with footer extraction focus"""

import logging
import time
from typing import Optional, Dict, Any, List
from urllib.parse import urljoin
import requests
from bs4 import BeautifulSoup

logger = logging.getLogger(__name__)


class WebScraper:
    """Multi-backend scraper with footer extraction"""
    
    def __init__(self, firecrawl_key: Optional[str] = None, use_jina: bool = True):
        self.firecrawl_key = firecrawl_key
        self.use_jina = use_jina
        self.firecrawl_client = None
        
        if firecrawl_key:
            try:
                from firecrawl import FirecrawlApp
                self.firecrawl_client = FirecrawlApp(api_key=firecrawl_key)
                logger.info("Firecrawl initialized")
            except:
                pass
    
    def scrape_url(self, url: str, timeout: int = 30, extract_footer: bool = True) -> Optional[Dict[str, Any]]:
        """Scrape with footer extraction"""
        
        logger.info(f"Scraping: {url}")
        
        # Try Firecrawl
        if self.firecrawl_client:
            result = self._scrape_with_firecrawl(url, timeout, extract_footer)
            if result:
                return result
        
        # Try Jina Reader
        if self.use_jina:
            result = self._scrape_with_jina(url, timeout, extract_footer)
            if result:
                return result
        
        # Fallback to requests
        return self._scrape_with_requests(url, timeout, extract_footer)
    
    def _scrape_with_firecrawl(self, url: str, timeout: int, extract_footer: bool) -> Optional[Dict[str, Any]]:
        """Scrape with Firecrawl"""
        try:
            response = self.firecrawl_client.scrape_url(
                url,
                params={
                    'formats': ['markdown', 'html'],
                    'timeout': timeout * 1000,
                    'waitFor': 3000,
                }
            )
            
            if response and response.get('success'):
                html = response.get('html', '')
                footer = self._extract_footer_from_html(html) if extract_footer and html else ''
                
                logger.info("Firecrawl scrape OK")
                return {
                    'content': response.get('markdown', ''),
                    'html': html,
                    'footer': footer,
                    'metadata': response.get('metadata', {}),
                    'method': 'firecrawl'
                }
        except Exception as e:
            logger.warning(f"Firecrawl failed: {e}")
        
        return None
    
    def _scrape_with_jina(self, url: str, timeout: int, extract_footer: bool) -> Optional[Dict[str, Any]]:
        """Scrape with Jina Reader"""
        try:
            jina_url = f"https://r.jina.ai/{url}"
            headers = {
                'Accept': 'application/json',
                'X-Timeout': str(timeout)
            }
            
            response = requests.get(jina_url, headers=headers, timeout=timeout)
            
            if response.status_code == 200:
                data = response.json() if 'application/json' in response.headers.get('content-type', '') else {'content': response.text}
                
                # Get HTML to extract footer
                footer = ''
                if extract_footer:
                    html_response = requests.get(url, timeout=timeout)
                    if html_response.status_code == 200:
                        footer = self._extract_footer_from_html(html_response.text)
                
                logger.info("Jina Reader scrape OK")
                return {
                    'content': data.get('content', data.get('data', '')),
                    'html': '',
                    'footer': footer,
                    'metadata': {
                        'title': data.get('title', ''),
                        'description': data.get('description', ''),
                    },
                    'method': 'jina'
                }
        except Exception as e:
            logger.warning(f"Jina Reader failed: {e}")
        
        return None
    
    def _scrape_with_requests(self, url: str, timeout: int, extract_footer: bool) -> Optional[Dict[str, Any]]:
        """Fallback with requests"""
        try:
            headers = {
                'User-Agent': 'Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36',
                'Accept': 'text/html,application/xhtml+xml',
                'Accept-Language': 'de-DE,de;q=0.9,en;q=0.8',
            }
            
            response = requests.get(url, headers=headers, timeout=timeout, allow_redirects=True)
            response.raise_for_status()
            
            html = response.text
            footer = self._extract_footer_from_html(html) if extract_footer else ''
            
            logger.info("Requests scrape OK")
            return {
                'content': html,
                'html': html,
                'footer': footer,
                'metadata': {
                    'url': response.url,
                    'status_code': response.status_code,
                },
                'method': 'requests'
            }
        except Exception as e:
            logger.error(f"Requests failed: {e}")
        
        return None
    
    def _extract_footer_from_html(self, html: str) -> str:
        """Extract footer content from HTML"""
        try:
            soup = BeautifulSoup(html, 'html.parser')
            
            # Try multiple footer selectors
            footer = None
            
            # 1. <footer> tag
            footer = soup.find('footer')
            
            # 2. Class containing 'footer'
            if not footer:
                footer = soup.find(class_=lambda x: x and 'footer' in x.lower())
            
            # 3. ID containing 'footer'
            if not footer:
                footer = soup.find(id=lambda x: x and 'footer' in x.lower())
            
            # 4. <div> with role="contentinfo"
            if not footer:
                footer = soup.find(attrs={'role': 'contentinfo'})
            
            if footer:
                # Get text
                text = footer.get_text(separator='\n', strip=True)
                logger.info(f"Footer extracted: {len(text)} chars")
                return text
            
            logger.info("No footer found")
            return ''
            
        except Exception as e:
            logger.warning(f"Footer extraction error: {e}")
            return ''
    
    def find_and_scrape_impressum(self, base_url: str, common_paths: List[str]) -> Optional[Dict[str, Any]]:
        """Find and scrape Impressum page"""
        
        logger.info(f"Searching Impressum for: {base_url}")
        
        # Try scraping homepage first
        home_data = self.scrape_url(base_url)
        if home_data and home_data.get('html'):
            impressum_url = self._find_impressum_link(base_url, home_data['html'])
            
            if impressum_url:
                logger.info(f"Impressum found: {impressum_url}")
                return self.scrape_url(impressum_url)
        
        # Try common paths
        for path in common_paths:
            test_url = urljoin(base_url, path)
            
            try:
                response = requests.head(test_url, timeout=5, allow_redirects=True)
                if response.status_code == 200:
                    logger.info(f"Impressum found at: {test_url}")
                    return self.scrape_url(test_url)
            except:
                continue
            
            time.sleep(0.5)
        
        logger.warning("Impressum not found")
        return None
    
    def _find_impressum_link(self, base_url: str, html: str) -> Optional[str]:
        """Find Impressum link in HTML"""
        try:
            soup = BeautifulSoup(html, 'html.parser')
            
            # Search for links with Impressum-related text
            for link in soup.find_all('a', href=True):
                text = link.get_text(strip=True).lower()
                href = link['href']
                
                if any(keyword in text for keyword in ['impressum', 'imprint', 'legal']):
                    return urljoin(base_url, href)
            
            return None
            
        except Exception as e:
            logger.warning(f"Error finding Impressum link: {e}")
            return None


class SearchEngine:
    """Search engine using Tavily or DuckDuckGo"""
    
    def __init__(self, api_key: str = None):
        self.api_key = api_key
        self.client = None
        self.use_tavily = False
        
        if api_key:
            try:
                from tavily import TavilyClient
                self.client = TavilyClient(api_key=api_key)
                self.use_tavily = True
                logger.info("Tavily initialized")
            except:
                logger.info("Using DuckDuckGo (free)")
        else:
            logger.info("Using DuckDuckGo (free)")
    
    def search(self, query: str, max_results: int = 5, search_depth: str = "advanced") -> List[Dict[str, Any]]:
        """Search with Tavily or DuckDuckGo"""
        
        # Try Tavily
        if self.use_tavily and self.client:
            try:
                logger.info(f"Searching Tavily: {query}")
                
                response = self.client.search(
                    query=query,
                    max_results=max_results,
                    search_depth=search_depth,
                )
                
                results = response.get('results', [])
                logger.info(f"Found {len(results)} results")
                return results
                
            except Exception as e:
                logger.warning(f"Tavily failed: {e}")
        
        # Fallback to DuckDuckGo
        return self._search_duckduckgo(query, max_results)
    
    def _search_duckduckgo(self, query: str, max_results: int = 5) -> List[Dict[str, Any]]:
        """Search using DuckDuckGo HTML"""
        try:
            logger.info(f"Searching DuckDuckGo: {query}")
            
            headers = {
                'User-Agent': 'Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36',
            }
            
            search_url = f"https://lite.duckduckgo.com/lite/?q={requests.utils.quote(query)}"
            response = requests.get(search_url, headers=headers, timeout=10)
            
            if response.status_code != 200:
                return self._search_google_fallback(query, max_results)
            
            soup = BeautifulSoup(response.text, 'html.parser')
            
            results = []
            for link in soup.find_all('a', limit=max_results * 3):
                href = link.get('href', '')
                
                if href and href.startswith('http') and 'duckduckgo.com' not in href:
                    title = link.get_text(strip=True)
                    
                    results.append({
                        'url': href,
                        'title': title,
                        'content': ''
                    })
                    
                    if len(results) >= max_results:
                        break
            
            if not results:
                return self._search_google_fallback(query, max_results)
            
            logger.info(f"Found {len(results)} results")
            return results
            
        except Exception as e:
            logger.warning(f"DuckDuckGo failed: {e}")
            return self._search_google_fallback(query, max_results)
    
    def _search_google_fallback(self, query: str, max_results: int = 5) -> List[Dict[str, Any]]:
        """Google search fallback"""
        try:
            logger.info(f"Searching Google: {query}")
            
            headers = {
                'User-Agent': 'Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36',
            }
            
            search_url = f"https://www.google.com/search?q={requests.utils.quote(query)}"
            response = requests.get(search_url, headers=headers, timeout=10)
            
            if response.status_code != 200:
                return []
            
            soup = BeautifulSoup(response.text, 'html.parser')
            
            results = []
            for g in soup.find_all('div', class_='g', limit=max_results):
                link = g.find('a')
                if link and link.get('href'):
                    url = link['href']
                    title_elem = g.find('h3')
                    title = title_elem.get_text(strip=True) if title_elem else ''
                    
                    if url.startswith('http'):
                        results.append({
                            'url': url,
                            'title': title,
                            'content': ''
                        })
            
            logger.info(f"Found {len(results)} results")
            return results
            
        except Exception as e:
            logger.error(f"Google search failed: {e}")
            return []
    
    def find_official_website(self, facility_name: str, city: str, facility_type: str = "klinik") -> Optional[str]:
        """Find official website"""
        query = f'{facility_name} {city} {facility_type} Deutschland website'
        results = self.search(query, max_results=3, search_depth="basic")
        
        if results:
            return results[0].get('url')
        
        return None
