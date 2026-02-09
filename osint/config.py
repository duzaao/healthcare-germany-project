"""
OSINT Agent Configuration
"""
import os
from typing import Dict, List
from pathlib import Path

# Load environment variables from .env in project root
try:
    from dotenv import load_dotenv
    # Load .env from project root (2 levels up from this file)
    env_path = Path(__file__).parent.parent / '.env'
    load_dotenv(dotenv_path=env_path)
except ImportError:
    pass  # python-dotenv not installed, use system environment variables

# API Keys
OPENAI_API_KEY = os.getenv("OPENAI_API_KEY", "")
FIRECRAWL_API_KEY = os.getenv("FIRECRAWL_API_KEY", "")
TAVILY_API_KEY = os.getenv("TAVILY_API_KEY", "")

# OpenAI Configuration
OPENAI_MODEL = "gpt-4o"
OPENAI_TEMPERATURE = 0.1  # Low for higher accuracy
OPENAI_MAX_TOKENS = 4096

# Search Configuration
TAVILY_MAX_RESULTS = 5
TAVILY_SEARCH_DEPTH = "advanced"  # "basic" ou "advanced"

# Firecrawl Configuration
FIRECRAWL_TIMEOUT = 30
FIRECRAWL_FORMATS = ["markdown", "html"]

# German role mapping (for LLM extraction)
ROLE_MAPPING_DE = {
    "managing_director": [
        "Geschäftsführer",
        "Geschäftsführerin",
        "Geschäftsleitung",
        "Managing Director",
        "CEO",
        "Klinikleiter",
        "Klinikleiterin",
        "Verwaltungsdirektor",
        "Verwaltungsdirektorin",
    ],
    "medical_board": [
        "Vorstand",
        "Ärztlicher Direktor",
        "Ärztliche Direktorin",
        "Chefarzt",
        "Chefärztin",
        "Medizinischer Direktor",
        "Medizinische Direktorin",
    ],
    "care_director": [
        "Pflegedirektor",
        "Pflegedirektorin",
        "Pflegedienstleitung",
        "Pflegemanagement",
        "Leitung Pflege",
    ],
    "hr_director": [
        "Personalleiter",
        "Personalleiterin",
        "Personaldirektor",
        "Personaldirektorin",
        "Leitung Personal",
        "HR Manager",
        "HR Managerin",
    ],
}

# Default URLs for search (Impressum, etc.)
COMMON_PATHS = [
    "/impressum",
    "/impressum.html",
    "/de/impressum",
    "/ueber-uns",
    "/about",
    "/team",
    "/kontakt",
    "/contact",
    "/unternehmen",
    "/klinik",
    "/leitung",
    "/vorstand",
    "/management",
]

# Palavras-chave para identificar seções relevantes
KEYWORDS_LEADERSHIP = [
    "geschäftsführung",
    "leitung",
    "direktion",
    "vorstand",
    "management",
    "verantwortlich",
    "inhaber",
]

# Headers para web scraping
HTTP_HEADERS = {
    "User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36",
    "Accept": "text/html,application/xhtml+xml,application/xml;q=0.9,*/*;q=0.8",
    "Accept-Language": "de-DE,de;q=0.9,en;q=0.8",
}

# Timeout para requests
REQUEST_TIMEOUT = 20

# Rate limiting (segundos entre requisições) - Otimizado para velocidade
RATE_LIMIT_DELAY = 0.8  # Reduzido de 2s para 0.8s (ainda seguro para APIs)

# Log Configuration
LOG_LEVEL = "INFO"
LOG_FILE = "osint_agent.log"

# XML Output Configuration
XML_ROOT_TAG = "healthcare_facilities"
XML_FACILITY_TAG = "facility"
XML_ENCODING = "utf-8"
XML_INDENT = 2

# Score de qualidade de dados
MIN_QUALITY_SCORE = 40  # 0-100
HIGH_QUALITY_THRESHOLD = 80

# Retry Configuration
MAX_RETRIES = 3
RETRY_DELAY = 5  # segundos

# Cache
ENABLE_CACHE = True
CACHE_EXPIRY_HOURS = 24
