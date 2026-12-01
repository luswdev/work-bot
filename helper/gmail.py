import base64
import logging
import os
import re

from google.auth.transport.requests import Request
from google.oauth2.credentials import Credentials
from google_auth_oauthlib.flow import InstalledAppFlow
from googleapiclient.discovery import build
from googleapiclient.errors import HttpError

SCOPES = ['https://www.googleapis.com/auth/gmail.readonly']


class gmail:
    def __init__(self, keyword, credentials_file='credentials.json', token_file='token.json'):
        self.keyword = keyword
        self.credentials_file = credentials_file
        self.token_file = token_file

    def _get_service(self):
        creds = None
        if os.path.exists(self.token_file):
            creds = Credentials.from_authorized_user_file(self.token_file, SCOPES)
        if not creds or not creds.valid:
            if creds and creds.expired and creds.refresh_token:
                creds.refresh(Request())
            else:
                flow = InstalledAppFlow.from_client_secrets_file(self.credentials_file, SCOPES)
                creds = flow.run_local_server(port=0)
            with open(self.token_file, 'w') as f:
                f.write(creds.to_json())
        # build a new service per call (httplib2 is not thread-safe)
        return build('gmail', 'v1', credentials=creds, cache_discovery=False)

    def search(self, date):
        try:
            service = self._get_service()
            query = f'in:inbox subject:"{self.keyword}"'  # server-side filter, much faster than looping everything
            found = False
            page_token = None

            while True:
                resp = service.users().messages().list(
                    userId='me', q=query, maxResults=100, pageToken=page_token
                ).execute()

                for m in resp.get('messages', []):
                    msg = service.users().messages().get(
                        userId='me', id=m['id'], format='full'
                    ).execute()
                    subject = self._get_header(msg, 'Subject')

                    if re.search(date, subject, re.IGNORECASE) and self.keyword in subject:
                        logging.info(f'match email: {subject}')
                        found = self.parse_body(self._get_body(msg['payload']))

                page_token = resp.get('nextPageToken')
                if not page_token:
                    break

            return found
        except HttpError as e:
            logging.error(f'Gmail API error: {e}')
            return False
        except Exception as ex:
            logging.error(f'unexpected error: {ex}')
            return False

    def parse_body(self, body):
        time_pattern = r'\b\d{2}:\d{2}:\d{2}\b'  # HH:MM:SS
        time_matches = re.findall(time_pattern, body)
        return time_matches[0] if time_matches else False

    @staticmethod
    def _get_header(msg, name):
        for h in msg['payload'].get('headers', []):
            if h['name'].lower() == name.lower():
                return h['value']
        return ''

    def _get_body(self, payload):
        """Return the plain-text body, falling back to HTML with tags stripped."""
        text = self._find_part(payload, 'text/plain')
        if text:
            return text
        html = self._find_part(payload, 'text/html')
        return re.sub(r'<[^>]+>', ' ', html) if html else ''

    def _find_part(self, payload, mime_type):
        if payload.get('mimeType') == mime_type and payload.get('body', {}).get('data'):
            return base64.urlsafe_b64decode(payload['body']['data']).decode('utf-8', errors='replace')
        for part in payload.get('parts', []):
            result = self._find_part(part, mime_type)
            if result:
                return result
        return ''