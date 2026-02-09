"""
Utilities for OSINT Agent
"""
import re
import time
import hashlib
import logging
from typing import Optional, List, Dict, Any
from urllib.parse import urljoin, urlparse
import xml.etree.ElementTree as ET
from xml.dom import minidom

logger = logging.getLogger(__name__)


def normalize_phone(phone: str) -> Optional[str]:
    """
    Normalize German phone numbers.
    
    Args:
        phone: Raw phone number
        
    Returns:
        Normalized number in format +49 XXX XXXXXXX
    """
    if not phone:
        return None
    
    # Remove spaces, parentheses, hyphens
    clean = re.sub(r'[\s\(\)\-\.]', '', phone)
    
    # If starts with 00, replace with +
    if clean.startswith('00'):
        clean = '+' + clean[2:]
    
    # If no +, add +49 (Germany)
    if not clean.startswith('+'):
        if clean.startswith('0'):
            clean = '+49' + clean[1:]
        else:
            clean = '+49' + clean
    
    return clean


def normalize_email(email: str) -> Optional[str]:
    """
    Normalize and validate emails.
    
    Args:
        email: Email bruto
        
    Returns:
        Email normalizado ou None se inválido
    """
    if not email:
        return None
    
    email = email.lower().strip()
    
    # Pattern básico de validação
    pattern = r'^[a-zA-Z0-9._%+-]+@[a-zA-Z0-9.-]+\.[a-zA-Z]{2,}$'
    
    if re.match(pattern, email):
        return email
    
    return None


def normalize_url(url: str, base_url: Optional[str] = None) -> Optional[str]:
    """
    Normaliza URLs.
    
    Args:
        url: URL bruta
        base_url: URL base para URLs relativas
        
    Returns:
        URL normalizada
    """
    if not url:
        return None
    
    url = url.strip()
    
    # Se é URL relativa e temos base_url
    if base_url and not url.startswith(('http://', 'https://')):
        url = urljoin(base_url, url)
    
    # Garante que tem protocolo
    if not url.startswith(('http://', 'https://')):
        url = 'https://' + url
    
    return url


def extract_domain(url: str) -> Optional[str]:
    """
    Extrai domínio de uma URL.
    
    Args:
        url: URL completa
        
    Returns:
        Domínio (ex: example.com)
    """
    if not url:
        return None
    
    try:
        parsed = urlparse(url)
        return parsed.netloc
    except:
        return None


def find_impressum_url(base_url: str, html_content: str) -> Optional[str]:
    """
    Tenta encontrar URL do Impressum na página.
    
    Args:
        base_url: URL base do site
        html_content: Conteúdo HTML da página
        
    Returns:
        URL do Impressum ou None
    """
    # Patterns comuns para links do Impressum
    patterns = [
        r'href=["\']([^"\']*impressum[^"\']*)["\']',
        r'href=["\']([^"\']*imprint[^"\']*)["\']',
        r'href=["\']([^"\']*legal[^"\']*)["\']',
    ]
    
    for pattern in patterns:
        matches = re.findall(pattern, html_content, re.IGNORECASE)
        if matches:
            # Pega a primeira match e normaliza
            impressum_path = matches[0]
            return normalize_url(impressum_path, base_url)
    
    return None


def extract_emails_from_text(text: str) -> List[str]:
    """
    Extrai todos os emails de um texto.
    
    Args:
        text: Texto para buscar emails
        
    Returns:
        Lista de emails encontrados
    """
    pattern = r'\b[A-Za-z0-9._%+-]+@[A-Za-z0-9.-]+\.[A-Z|a-z]{2,}\b'
    emails = re.findall(pattern, text)
    
    # Normaliza e remove duplicatas
    normalized = []
    for email in emails:
        norm = normalize_email(email)
        if norm and norm not in normalized:
            normalized.append(norm)
    
    return normalized


def extract_phones_from_text(text: str) -> List[str]:
    """
    Extrai números de telefone de um texto.
    
    Args:
        text: Texto para buscar telefones
        
    Returns:
        Lista de telefones encontrados
    """
    # Patterns para telefones alemães
    patterns = [
        r'\+49[\s\-\.]?\d{2,5}[\s\-\.]?\d{3,}',  # +49...
        r'0\d{2,5}[\s\-\./]\d{3,}',  # 0...
        r'\(\+49\)[\s\-\.]?\d{2,5}[\s\-\.]?\d{3,}',  # (+49)...
    ]
    
    phones = []
    for pattern in patterns:
        matches = re.findall(pattern, text)
        phones.extend(matches)
    
    # Normaliza e remove duplicatas
    normalized = []
    for phone in phones:
        norm = normalize_phone(phone)
        if norm and norm not in normalized:
            normalized.append(norm)
    
    return normalized


def calculate_data_quality_score(facility: Dict[str, Any]) -> int:
    """
    Calcula score de qualidade dos dados (0-100).
    
    Args:
        facility: Dicionário com dados da facilidade
        
    Returns:
        Score de 0 a 100
    """
    score = 0
    
    # Dados básicos (30 pontos)
    if facility.get('name'):
        score += 5
    if facility.get('website_url'):
        score += 10
    if facility.get('contacts', {}).get('phone_central'):
        score += 8
    if facility.get('contacts', {}).get('email_general'):
        score += 7
    
    # Pessoas-chave (40 pontos - MAIS IMPORTANTE)
    key_people = facility.get('key_people', [])
    if key_people:
        score += min(len(key_people) * 8, 40)
    
    # Informações de negócio (15 pontos)
    business = facility.get('business_info', {})
    if business.get('legal_name'):
        score += 5
    if business.get('registration_number'):
        score += 5
    if business.get('legal_form'):
        score += 5
    
    # Serviços (10 pontos)
    services = facility.get('services', {})
    if services.get('specialties'):
        score += 5
    if services.get('departments'):
        score += 5
    
    # Marketing intel (5 pontos)
    if facility.get('marketing_intel'):
        score += 5
    
    return min(score, 100)


def create_cache_key(url: str) -> str:
    """
    Cria chave de cache para URL.
    
    Args:
        url: URL para criar cache
        
    Returns:
        Hash MD5 da URL
    """
    return hashlib.md5(url.encode()).hexdigest()


def rate_limit(delay: float = 2.0):
    """
    Implementa rate limiting simples.
    
    Args:
        delay: Tempo de espera em segundos
    """
    time.sleep(delay)


def dict_to_xml(data: Dict[str, Any], root_tag: str = "facility") -> str:
    """
    Converte dicionário para XML formatado.
    
    Args:
        data: Dicionário com dados
        root_tag: Tag raiz do XML
        
    Returns:
        String XML formatada
    """
    def build_element(parent, key, value):
        """Constrói elemento XML recursivamente"""
        # Sanitiza nome da tag
        safe_key = re.sub(r'[^\w\-_]', '_', str(key))
        
        if value is None:
            elem = ET.SubElement(parent, safe_key)
            elem.text = ""
        elif isinstance(value, dict):
            elem = ET.SubElement(parent, safe_key)
            for k, v in value.items():
                build_element(elem, k, v)
        elif isinstance(value, list):
            elem = ET.SubElement(parent, safe_key)
            for item in value:
                if isinstance(item, dict):
                    item_elem = ET.SubElement(elem, "item")
                    for k, v in item.items():
                        build_element(item_elem, k, v)
                else:
                    item_elem = ET.SubElement(elem, "item")
                    item_elem.text = str(item)
        else:
            elem = ET.SubElement(parent, safe_key)
            elem.text = str(value)
        
        return elem
    
    # Cria elemento raiz
    root = ET.Element(root_tag)
    
    # Adiciona atributos especiais
    if 'osm_id' in data:
        root.set('osm_id', str(data['osm_id']))
    if 'facility_type' in data:
        root.set('type', str(data['facility_type']))
    
    # Constrói árvore
    for key, value in data.items():
        if key not in ['osm_id', 'facility_type']:  # Já estão como atributos
            build_element(root, key, value)
    
    # Converte para string com formatação bonita
    rough_string = ET.tostring(root, encoding='unicode')
    reparsed = minidom.parseString(rough_string)
    return reparsed.toprettyxml(indent="  ", encoding='utf-8').decode('utf-8')


def sanitize_text(text: str) -> str:
    """
    Limpa texto removendo caracteres especiais e espaços extras.
    
    Args:
        text: Texto bruto
        
    Returns:
        Texto limpo
    """
    if not text:
        return ""
    
    # Remove múltiplos espaços
    text = re.sub(r'\s+', ' ', text)
    
    # Remove espaços no início e fim
    text = text.strip()
    
    return text


def is_valid_german_postcode(postcode: str) -> bool:
    """
    Valida CEP alemão (5 dígitos).
    
    Args:
        postcode: CEP para validar
        
    Returns:
        True se válido
    """
    if not postcode:
        return False
    
    return bool(re.match(r'^\d{5}$', postcode.strip()))


logger.info("Utils module loaded successfully")
