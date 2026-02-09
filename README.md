# Healthcare Germany Project

Scan healthcare facilities in Germany and enrich with decision-maker contacts using OSINT.

---

## 📦 What It Does

**Pipeline:** Scanner → Cleaner → OSINT Agent → Enriched Data

1. **Scanner** extracts facilities from OpenStreetMap (nursing homes, hospitals, clinics, doctors)
2. **Cleaner** validates, deduplicates, and filters German facilities
3. **OSINT Agent** finds key people (Geschäftsführer, Heimleiter) with contact info (email, phone)

---

## 🗂️ Project Structure

```
healthcare-germany-project/
├── scanners/           # Geographic scanner (Overpass API)
├── osint/              # OSINT agent (web scraping + LLM extraction)
│   └── agent.py        # Main OSINT orchestration
├── scripts/            # Data cleaning utilities
├── shared/             # Shared models and utilities
├── run_scanner.py      # Step 1: Scan facilities
├── run_osint.py        # Step 2: Enrich with OSINT
└── run_pipeline.py     # Run complete pipeline
```

---

## 🔑 API Keys

### **Mandatory**
- **OPENAI_API_KEY** - GPT-4o for extracting key people from scraped content (zero-hallucination)
- **TAVILY_API_KEY** - Primary web scraper with JavaScript rendering

### **Optional**
- **GOOGLE_MAPS_API_KEY** - Validate addresses during cleaning (fallback: skip validation)

**Why these APIs?**
- **OpenAI**: Extracts structured data (names, roles, emails) from unstructured HTML/text with strict validation
- **Tavily**: Renders JavaScript-heavy websites and finds deep content (impressum, career pages)
- **Google Maps**: Verifies facility addresses and coordinates for data quality

---

## 🚀 Quick Start

### 1. Install
```bash
pip install -r requirements.txt
```

### 2. Set Keys
Create a `.env` file in the project root:
```bash
OPENAI_API_KEY=sk-...
TAVILY_API_KEY=tvly-...
GOOGLE_MAPS_API_KEY=...  # Optional
```

### 3. Run Pipeline
```bash
# Complete pipeline: Scan → Clean → Enrich
python3 run_pipeline.py nursing_homes
```

**Output Files:**
- `nursing_homes_output.json` (raw scan from OpenStreetMap)
- `nursing_homes_output_clean.json` (cleaned and deduplicated)
- `nursing_homes_enriched.json` (final enriched data with key people)

---

## 📋 Individual Steps

### Scanner Only
```bash
python3 run_scanner.py nursing_homes
# Output: nursing_homes_output.json
```

### OSINT Agent Only
```bash
python3 run_osint.py nursing_homes_output_clean.json
# Output: nursing_homes_output_clean_enriched.json
```

**Note:** OSINT agent expects clean data as input (output from cleaner or manually prepared)

---

## 🤖 OSINT Agent Details

**Location:** `osint/agent.py`

**What It Does:**
1. Scrapes facility website using Tavily API (renders JavaScript)
2. Searches for impressum, career pages, contact pages
3. Extracts key people using GPT-4o:
   - Geschäftsführer (Managing Director)
   - Heimleiter (Home Manager)
   - Pflegedienstleiter (Nursing Director)
   - Vorstand (Board Members)
   - HR Directors
4. Detects Anrede (Herr/Frau) automatically from titles/context
5. Finds email and phone from website content (footer, impressum)

**Zero-Hallucination:** LLM only extracts data present in scraped HTML/text, never invents information.

**Requirements:**
- Facility MUST have a website
- Website must be accessible
- Better results with German-language sites that have impressum/contact pages

---

## 🧪 Testing

### Quick Tests

**Test OSINT Agent:**
```bash
python3 run_osint.py test_single.json test_single_enriched.json
```

**Test Scanner:**
```bash
python3 test_scanner_quick.py
```

### Test Results

**OSINT Agent Test (St. Elisabethen Krankenhaus, Lörrach):**
- ✅ Success rate: 100%
- ✅ Website scraped: https://www.elikh.de
- ✅ Impressum found and analyzed
- ✅ Key person extracted: Mirko Schulz (Leiter Personal / HR Director)
- ✅ Deep Search activated (LinkedIn/Xing)
- ✅ Medical specialties: 8 specialties extracted
- ⏱️ Processing time: ~29 seconds

**Scanner Test (Baden-Württemberg region):**
- ✅ Found: Parkstift St. Ulrich (Haus Tuniberg)
- ✅ Location: 47.919°N, 7.700°E
- ✅ Query response time: < 5 seconds
- ✅ Format: Compatible with OSINT agent input

