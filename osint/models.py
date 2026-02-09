"""
Modelos Pydantic para validação e estruturação dos dados de OSINT.
Especializado para facilidades de saúde alemãs (DACH).
"""
from typing import Optional, List, Dict, Any
from pydantic import BaseModel, Field, HttpUrl, EmailStr
from datetime import datetime
from enum import Enum


class FacilityType(str, Enum):
    """Tipos de facilidades de saúde"""
    HOSPITAL = "hospital"
    CLINIC = "clinic"
    DOCTORS = "doctors"
    PHARMACY = "pharmacy"
    DENTIST = "dentist"
    UNKNOWN = "unknown"


class RoleType(str, Enum):
    """Tipos de cargos-chave (DACH region)"""
    GESCHAEFTSFUEHRER = "Geschäftsführer"  # Managing Director/CEO
    VORSTAND = "Vorstand"  # Board Member
    AERZTLICHER_DIREKTOR = "Ärztlicher Direktor"  # Medical Director
    PFLEGEDIREKTOR = "Pflegedirektor"  # Care Director
    PERSONALLEITER = "Personalleiter"  # HR Director
    VERWALTUNGSDIREKTOR = "Verwaltungsdirektor"  # Administrative Director
    KLINIKLEITER = "Klinikleiter"  # Clinic Manager
    CHEFARZT = "Chefarzt"  # Chief Physician
    PRAXISINHABER = "Praxisinhaber"  # Practice Owner


class Address(BaseModel):
    """Endereço da facilidade"""
    street: Optional[str] = None
    housenumber: Optional[str] = None
    postcode: Optional[str] = None
    city: Optional[str] = None
    full_address: Optional[str] = None


class Location(BaseModel):
    """Coordenadas geográficas"""
    latitude: Optional[float] = None
    longitude: Optional[float] = None


class ContactInfo(BaseModel):
    """Informações de contato detalhadas"""
    phone_central: Optional[str] = Field(None, description="Telefone central/geral")
    phone_reception: Optional[str] = Field(None, description="Telefone recepção")
    phone_appointment: Optional[str] = Field(None, description="Telefone agendamento")
    fax: Optional[str] = None
    email_general: Optional[str] = Field(None, description="Email geral (info@)")
    email_contact: Optional[str] = Field(None, description="Email contato")
    email_marketing: Optional[str] = Field(None, description="Email marketing")
    emergency_phone: Optional[str] = Field(None, description="Telefone emergência")


class KeyPerson(BaseModel):
    """Pessoa-chave (Tomador de Decisão)"""
    full_name: str
    title: Optional[str] = Field(None, description="Dr., Prof., etc.")
    role: str = Field(..., description="Cargo/função")
    role_normalized: Optional[RoleType] = Field(None, description="Cargo normalizado")
    department: Optional[str] = Field(None, description="Departamento/especialidade")
    email: Optional[str] = None
    phone: Optional[str] = None
    linkedin: Optional[str] = None
    source_url: Optional[str] = Field(None, description="URL fonte da informação")


class SocialMedia(BaseModel):
    """Redes sociais e presença digital"""
    facebook: Optional[str] = None
    linkedin: Optional[str] = None
    instagram: Optional[str] = None
    twitter: Optional[str] = None
    xing: Optional[str] = Field(None, description="Popular na DACH region")
    youtube: Optional[str] = None


class BusinessInfo(BaseModel):
    """Commercial/administrative information"""
    legal_name: Optional[str] = Field(None, description="Legal/official name")
    trade_name: Optional[str] = Field(None, description="Trade name")
    registration_number: Optional[str] = Field(None, description="Handelsregisternummer")
    tax_id: Optional[str] = Field(None, description="USt-IdNr / Steuernummer")
    legal_form: Optional[str] = Field(None, description="GmbH, AG, e.V., etc.")
    court_registry: Optional[str] = Field(None, description="Registergericht")
    establishment_year: Optional[int] = None
    employee_count: Optional[str] = Field(None, description="Number of employees")
    bed_count: Optional[int] = Field(None, description="Number of beds (hospitals)")


class ServicesOffered(BaseModel):
    """Services offered by the facility"""
    specialties: List[str] = Field(default_factory=list, description="Medical specialties")
    departments: List[str] = Field(default_factory=list, description="Departments")
    services: List[str] = Field(default_factory=list, description="Specific services")
    certifications: List[str] = Field(default_factory=list, description="Certifications/accreditations")
    insurance_accepted: List[str] = Field(default_factory=list, description="Insurance accepted")


class OpeningHours(BaseModel):
    """Operating hours"""
    monday: Optional[str] = None
    tuesday: Optional[str] = None
    wednesday: Optional[str] = None
    thursday: Optional[str] = None
    friday: Optional[str] = None
    saturday: Optional[str] = None
    sunday: Optional[str] = None
    emergency_24_7: bool = Field(False, description="24/7 emergency")
    notes: Optional[str] = None


class MarketingIntel(BaseModel):
    """Marketing intelligence and market analysis"""
    target_segment: Optional[str] = Field(None, description="Segmento alvo (privado, público)")
    positioning: Optional[str] = Field(None, description="Posicionamento no mercado")
    competitors: List[str] = Field(default_factory=list, description="Concorrentes identificados")
    unique_selling_points: List[str] = Field(default_factory=list, description="Diferenciais")
    online_presence_score: Optional[int] = Field(None, ge=0, le=100, description="Score de presença online")
    website_quality: Optional[str] = Field(None, description="Qualidade do website")
    seo_keywords: List[str] = Field(default_factory=list, description="Palavras-chave SEO")
    patient_reviews_avg: Optional[float] = Field(None, description="Média de avaliações")
    review_sources: List[str] = Field(default_factory=list, description="Fontes de avaliações")


class DataSources(BaseModel):
    """Fontes dos dados coletados"""
    website_main: Optional[str] = None
    impressum_url: Optional[str] = None
    about_page_url: Optional[str] = None
    team_page_url: Optional[str] = None
    contact_page_url: Optional[str] = None
    additional_urls: List[str] = Field(default_factory=list)
    search_queries_used: List[str] = Field(default_factory=list)


class EnrichmentMetadata(BaseModel):
    """Metadados do processo de enriquecimento"""
    enriched_at: datetime = Field(default_factory=datetime.now)
    enrichment_version: str = "1.0"
    data_quality_score: Optional[int] = Field(None, ge=0, le=100)
    confidence_level: Optional[str] = Field(None, description="high, medium, low")
    fields_enriched: List[str] = Field(default_factory=list)
    errors_encountered: List[str] = Field(default_factory=list)
    warnings: List[str] = Field(default_factory=list)
    processing_time_seconds: Optional[float] = None


class EnrichedFacility(BaseModel):
    """
    Modelo completo de facilidade de saúde enriquecida.
    Otimizado para análise de marketing e OSINT na região DACH.
    """
    # Dados originais
    osm_id: str = Field(..., description="ID único do OpenStreetMap")
    name: str = Field(..., description="Nome da facilidade")
    facility_type: FacilityType
    country_code: str = "DE"
    
    # Localização
    location: Optional[Location] = None
    address: Optional[Address] = None
    
    # Informações de contato
    contacts: Optional[ContactInfo] = None
    
    # Dados web
    website_url: Optional[str] = None
    verified_website: Optional[str] = Field(None, description="Website verificado")
    social_media: Optional[SocialMedia] = None
    
    # Pessoas-chave (CORE para OSINT)
    key_people: List[KeyPerson] = Field(default_factory=list, description="Tomadores de decisão")
    managing_directors: List[str] = Field(default_factory=list, description="Geschäftsführer")
    medical_board: List[str] = Field(default_factory=list, description="Vorstand/Ärztliche Direktion")
    care_directors: List[str] = Field(default_factory=list, description="Pflegedirektion")
    hr_directors: List[str] = Field(default_factory=list, description="Personalleitung")
    
    # Informações de negócio
    business_info: Optional[BusinessInfo] = None
    
    # Serviços e especialidades
    services: Optional[ServicesOffered] = None
    
    # Horários
    opening_hours: Optional[OpeningHours] = None
    
    # Inteligência de marketing
    marketing_intel: Optional[MarketingIntel] = None
    
    # Fontes e metadados
    data_sources: Optional[DataSources] = None
    metadata: Optional[EnrichmentMetadata] = None
    
    # Dados adicionais (flexível)
    additional_data: Dict[str, Any] = Field(default_factory=dict)


class InputFacility(BaseModel):
    """Modelo para facilidade de entrada (alemanha.json)"""
    name: str
    facility_type: str
    location: Dict[str, Optional[float]]
    address: Dict[str, Optional[str]]
    osm_id: str
    phone: Optional[str] = None
    website: Optional[str] = None
    country_code: str = "DE"
