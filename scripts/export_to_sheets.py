"""Export enriched facilities to Google Sheets"""

import json
import logging
from pathlib import Path
from typing import List
import gspread
from google.oauth2.service_account import Credentials
from models import EnrichedFacility

logging.basicConfig(level=logging.INFO)
logger = logging.getLogger(__name__)


def export_to_sheets(
    json_file: str,
    spreadsheet_id: str,
    credentials_file: str = 'google_credentials.json',
    sheet_name: str = 'Healthcare Facilities'
):
    """Export facilities to Google Sheets"""
    
    logger.info(f"Loading data from {json_file}")
    
    # Load facilities
    with open(json_file, 'r', encoding='utf-8') as f:
        data = json.load(f)
    
    facilities = [EnrichedFacility(**item) for item in data]
    logger.info(f"Loaded {len(facilities)} facilities")
    
    # Setup Google Sheets
    logger.info("Connecting to Google Sheets")
    
    scopes = [
        'https://www.googleapis.com/auth/spreadsheets',
        'https://www.googleapis.com/auth/drive'
    ]
    
    creds = Credentials.from_service_account_file(credentials_file, scopes=scopes)
    client = gspread.authorize(creds)
    
    # Open spreadsheet
    spreadsheet = client.open_by_key(spreadsheet_id)
    
    try:
        worksheet = spreadsheet.worksheet(sheet_name)
        worksheet.clear()
    except:
        worksheet = spreadsheet.add_worksheet(title=sheet_name, rows=1000, cols=20)
    
    logger.info(f"Writing to sheet: {sheet_name}")
    
    # Write header
    header = EnrichedFacility.sheets_header()
    worksheet.append_row(header)
    
    # Format header
    worksheet.format('A1:O1', {
        'textFormat': {'bold': True},
        'backgroundColor': {'red': 0.9, 'green': 0.9, 'blue': 0.9}
    })
    
    # Write data
    for i, facility in enumerate(facilities, 1):
        row = facility.to_sheets_row()
        worksheet.append_row(row)
        
        if i % 10 == 0:
            logger.info(f"Wrote {i}/{len(facilities)} rows")
    
    logger.info(f"Export complete: {len(facilities)} facilities")
    logger.info(f"URL: https://docs.google.com/spreadsheets/d/{spreadsheet_id}")


if __name__ == '__main__':
    import argparse
    
    parser = argparse.ArgumentParser(description='Export to Google Sheets')
    parser.add_argument('json_file', help='Input JSON file')
    parser.add_argument('spreadsheet_id', help='Google Sheets ID')
    parser.add_argument('--credentials', default='google_credentials.json', help='Google credentials file')
    parser.add_argument('--sheet', default='Healthcare Facilities', help='Sheet name')
    
    args = parser.parse_args()
    
    export_to_sheets(
        args.json_file,
        args.spreadsheet_id,
        args.credentials,
        args.sheet
    )
