"""LLM extraction with footer focus and zero-hallucination"""

import json
import logging
from typing import Dict, Any, List, Optional
from openai import OpenAI

logger = logging.getLogger(__name__)


class LLMExtractor:
    """Extract structured data from text using GPT-4o"""
    
    def __init__(self, api_key: str, model: str = "gpt-4o", temperature: float = 0.1):
        self.client = OpenAI(api_key=api_key)
        self.model = model
        self.temperature = temperature
    
    def extract_key_people_from_footer(self, content: str, footer: str, facility_name: str) -> List[Dict[str, Any]]:
        """Extract key people focusing on footer section"""
        
        # Ensure content is string
        if not isinstance(content, str):
            content = str(content)
        if not isinstance(footer, str):
            footer = str(footer)
        
        content_slice = content[:3000]
        combined_text = f"FOOTER SECTION (PRIORITY):\n{footer}\n\nMAIN CONTENT:\n{content_slice}"
        
        prompt = f"""Extract ONLY real people with decision-making roles from this German healthcare facility website.

FACILITY: {facility_name}

FOCUS AREAS (in priority order):
1. FOOTER section (highest priority - often has CEO, management)
2. Impressum
3. Contact section
4. Team/Ansprechpartner section

TARGET ROLES (German):
- Geschäftsführer, CEO, Direktor (Priority 1)
- Heimleiter, Einrichtungsleiter (Priority 2)
- Pflegedienstleiter (Priority 2)
- HR Manager, Personalleiter (Priority 3)

ZERO HALLUCINATION RULES:
1. Extract ONLY if name is explicitly mentioned
2. Must have first AND last name
3. Detect Anrede (Herr/Frau) from title (Dr., Dipl.-Med., etc.) or context
4. Email/Phone optional but preferred
5. REJECT generic contacts (info@, kontakt@, bewerbung@)
6. Return empty array if uncertain

ANREDE DETECTION:
- "Herr" if: Dr., Prof., Dipl.-Ing., or male first names (Hans, Peter, Michael, etc.)
- "Frau" if: Dr., Prof., or female first names (Maria, Anna, Christine, etc.)
- Omit if uncertain

TEXT:
{combined_text}

Return JSON:
{{
  "key_people": [
    {{
      "name": "Full Name",
      "anrede": "Herr" or "Frau",
      "role": "Geschäftsführer",
      "email": "person@example.de",
      "phone": "+49...",
      "priority": 1,
      "found_in": "footer" or "impressum" or "contact"
    }}
  ]
}}
"""
        
        try:
            response = self.client.chat.completions.create(
                model=self.model,
                messages=[
                    {"role": "system", "content": "You extract ONLY factual information. Zero hallucination. If uncertain, omit field."},
                    {"role": "user", "content": prompt}
                ],
                temperature=self.temperature,
                response_format={"type": "json_object"}
            )
            
            result = json.loads(response.choices[0].message.content)
            people = result.get('key_people', [])
            
            logger.info(f"Extracted {len(people)} key people (footer priority)")
            return people
            
        except Exception as e:
            logger.error(f"LLM extraction failed: {e}")
            return []
    
    def extract_general_contacts(self, content: str, footer: str) -> Dict[str, Optional[str]]:
        """Extract general contacts with footer priority"""
        
        # Ensure content is string
        if not isinstance(content, str):
            content = str(content)
        if not isinstance(footer, str):
            footer = str(footer)
        
        content_slice = content[:2000]
        combined_text = f"FOOTER:\n{footer}\n\nCONTENT:\n{content_slice}"
        
        prompt = f"""Extract general contact information (NOT personal contacts).

PRIORITY: Footer section has highest priority
FOCUS: Main reception/office contacts

EXTRACT:
1. General phone (Telefon, Tel., Zentrale)
2. General email (info@, kontakt@, mail@)
3. Fax (if present)

RULES:
- Return null if not found
- German phone format: +49 or 0 prefix
- Prefer numbers with "Zentrale", "Empfang", "Reception"

TEXT:
{combined_text}

Return JSON:
{{
  "general_phone": "+49...",
  "general_email": "info@...",
  "fax": "+49..." or null
}}
"""
        
        try:
            response = self.client.chat.completions.create(
                model=self.model,
                messages=[
                    {"role": "system", "content": "Extract contact information accurately. Return null if uncertain."},
                    {"role": "user", "content": prompt}
                ],
                temperature=self.temperature,
                response_format={"type": "json_object"}
            )
            
            result = json.loads(response.choices[0].message.content)
            return result
            
        except Exception as e:
            logger.error(f"Contact extraction failed: {e}")
            return {"general_phone": None, "general_email": None, "fax": None}
    
    def extract_key_people(self, content: str, facility_name: str, role_mapping: Dict[str, List[str]]) -> Dict[str, Any]:
        """Legacy method for compatibility"""
        
        roles_list = "\n".join([f"- {role}: {', '.join(keywords)}" 
                               for role, keywords in role_mapping.items()])
        
        # Ensure content is a string
        if not isinstance(content, str):
            content = str(content)
        
        content_slice = content[:6000]
        
        prompt = f"""Extract key decision-makers from German text.

FACILITY: {facility_name}

ROLES:
{roles_list}

ZERO HALLUCINATION:
1. Extract ONLY explicitly mentioned people
2. Must have full name
3. Detect Anrede (Herr/Frau)
4. Priority: Geschäftsführer=1, Heimleiter=2, Others=3
5. Reject generic emails (info@, kontakt@)

TEXT:
{content_slice}

Return JSON:
{{
  "key_people": [
    {{"full_name": "...", "title": "Dr." or null, "role": "...", "department": "...", "email": "...", "phone": "...", "priority": 1}}
  ],
  "managing_directors": ["Name1", "Name2"],
  "medical_board": ["Name"],
  "care_directors": ["Name"],
  "hr_directors": ["Name"],
  "general_contacts": {{
    "phone_central": "+49...",
    "email_general": "..."
  }}
}}
"""
        
        try:
            response = self.client.chat.completions.create(
                model=self.model,
                messages=[
                    {"role": "system", "content": "Extract ONLY factual information. Zero hallucination."},
                    {"role": "user", "content": prompt}
                ],
                temperature=self.temperature,
                response_format={"type": "json_object"}
            )
            
            result = json.loads(response.choices[0].message.content)
            return result
            
        except Exception as e:
            logger.error(f"Extraction failed: {e}")
            return {
                "key_people": [],
                "managing_directors": [],
                "medical_board": [],
                "care_directors": [],
                "hr_directors": [],
                "general_contacts": {}
            }
    
    def extract_business_info(self, content: str, facility_name: str) -> Optional[Dict[str, Any]]:
        """Extract business information"""
        
        content_slice = content[:3000]
        prompt = f"""Extract business information from German healthcare facility.

FACILITY: {facility_name}

EXTRACT:
- Legal name (if different from facility name)
- Company type (GmbH, AG, etc.)
- Registration number (if mentioned)
- Address components

Return null if not found.

TEXT:
{content_slice}

Return JSON:
{{
  "legal_name": "...",
  "company_type": "GmbH",
  "registration_number": "...",
  "contact_email": "...",
  "contact_phone": "..."
}}
"""
        
        try:
            response = self.client.chat.completions.create(
                model=self.model,
                messages=[
                    {"role": "system", "content": "Extract business info. Return null if uncertain."},
                    {"role": "user", "content": prompt}
                ],
                temperature=self.temperature,
                response_format={"type": "json_object"}
            )
            
            result = json.loads(response.choices[0].message.content)
            return result if any(result.values()) else None
            
        except Exception as e:
            logger.error(f"Business info extraction failed: {e}")
            return None
    
    def extract_services_and_specialties(self, content: str) -> Optional[Dict[str, Any]]:
        """Extract services offered"""
        
        # Ensure content is string
        if not isinstance(content, str):
            content = str(content)
        
        content_slice = content[:3000]
        prompt = f"""Extract healthcare services and specialties from German text.

EXTRACT:
- Specialized care types (Kurzzeitpflege, Langzeitpflege, etc.)
- Medical specialties
- Number of beds/capacity (if mentioned)
- Special facilities (Demenzstation, Palliativstation, etc.)

TEXT:
{content_slice}

Return JSON:
{{
  "care_types": ["..."],
  "specialties": ["..."],
  "total_beds": 120 or null,
  "special_facilities": ["..."]
}}
"""
        
        try:
            response = self.client.chat.completions.create(
                model=self.model,
                messages=[
                    {"role": "system", "content": "Extract services. Return null if uncertain."},
                    {"role": "user", "content": prompt}
                ],
                temperature=self.temperature,
                response_format={"type": "json_object"}
            )
            
            result = json.loads(response.choices[0].message.content)
            return result if any(result.values()) else None
            
        except Exception as e:
            logger.error(f"Services extraction failed: {e}")
            return None
    
    def extract_marketing_intel(self, content: str, facility_name: str) -> Optional[Dict[str, Any]]:
        """Extract marketing intelligence"""
        
        # Ensure content is string  
        if not isinstance(content, str):
            content = str(content)
        
        content_slice = content[:3000]
        prompt = f"""Extract marketing-relevant information.

FACILITY: {facility_name}

EXTRACT:
- Recent expansions/renovations
- Awards/certifications
- Partnerships
- Special programs

TEXT:
{content_slice}

Return JSON:
{{
  "recent_news": ["..."],
  "certifications": ["..."],
  "partnerships": ["..."]
}}
"""
        
        try:
            response = self.client.chat.completions.create(
                model=self.model,
                messages=[
                    {"role": "system", "content": "Extract marketing intel. Return null if uncertain."},
                    {"role": "user", "content": prompt}
                ],
                temperature=self.temperature,
                response_format={"type": "json_object"}
            )
            
            result = json.loads(response.choices[0].message.content)
            return result if any(result.values()) else None
            
        except Exception as e:
            logger.error(f"Marketing intel extraction failed: {e}")
            return None
