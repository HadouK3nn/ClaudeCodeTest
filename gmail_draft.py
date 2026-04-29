import os
import base64
from email.mime.text import MIMEText
from google.auth.transport.requests import Request
from google.oauth2.credentials import Credentials
from google_auth_oauthlib.flow import InstalledAppFlow
from googleapiclient.discovery import build

SCOPES = ["https://www.googleapis.com/auth/gmail.compose"]

SIGNATURE = """
--
Your Name
Xavvi Digital
+00 000 000 0000
you@yourcompany.com"""
CREDENTIALS_FILE = "gmail_credentials.json"
TOKEN_FILE = "gmail_token.json"


def get_gmail_service():
    creds = None
    if os.path.exists(TOKEN_FILE):
        creds = Credentials.from_authorized_user_file(TOKEN_FILE, SCOPES)
    if not creds or not creds.valid:
        if creds and creds.expired and creds.refresh_token:
            creds.refresh(Request())
        else:
            flow = InstalledAppFlow.from_client_secrets_file(CREDENTIALS_FILE, SCOPES)
            creds = flow.run_local_server(port=0)
        with open(TOKEN_FILE, "w") as f:
            f.write(creds.to_json())
    return build("gmail", "v1", credentials=creds)


def generate_subject(lead: dict) -> str:
    complaints = lead.get("review_signals", {}).get("complaints", [])
    closes_early = lead.get("closes_early")
    no_weekends = lead.get("no_weekends")
    has_booking = lead.get("has_booking")
    rating = lead.get("rating")
    review_count = lead.get("review_count")

    if complaints:
        return "saw a review on your profile"
    elif closes_early and no_weekends:
        return "weekend and after-hours leads"
    elif no_weekends:
        return "weekend calls going to voicemail?"
    elif closes_early:
        return "leads coming in after 5pm"
    elif not has_booking:
        return "no booking form on your site"
    elif review_count and int(review_count) < 50:
        return f"only {review_count} reviews — is that accurate?"
    else:
        return "question about your follow-up process"


def create_draft(service, to_email: str, subject: str, body: str) -> str:
    full_body = body + SIGNATURE
    message = MIMEText(full_body)
    message["to"] = to_email
    message["subject"] = subject
    raw = base64.urlsafe_b64encode(message.as_bytes()).decode()
    draft = service.users().drafts().create(
        userId="me",
        body={"message": {"raw": raw}}
    ).execute()
    return draft["id"]


def create_drafts_for_leads(leads: list[dict], niche: str):
    service = get_gmail_service()
    created = 0
    skipped = 0
    for lead in leads:
        if not lead.get("email_found"):
            skipped += 1
            continue
        subject = generate_subject(lead)
        draft_id = create_draft(service, lead["email_found"], subject, lead["outreach_email"])
        print(f"Draft created: {lead['name']} -> {lead['email_found']} (id: {draft_id})")
        created += 1
    print(f"\n{created} drafts created. {skipped} leads skipped (no email found).")
