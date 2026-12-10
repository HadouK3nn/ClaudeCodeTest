import os
import re
import base64
from email.mime.text import MIMEText
from google.auth.transport.requests import Request
from google.oauth2.credentials import Credentials
from google_auth_oauthlib.flow import InstalledAppFlow
from googleapiclient.discovery import build
from dotenv import load_dotenv

# Read settings (API keys, signature details) from the local .env file
load_dotenv()

SCOPES = ["https://www.googleapis.com/auth/gmail.compose"]

VALID_EMAIL_RE = re.compile(r"^[a-zA-Z0-9._%+\-]+@[a-zA-Z0-9.\-]+\.[a-zA-Z]{2,}$")
FAKE_PATTERNS = ["example.com", "domain.com", "sentry.", "wixpress.com", "yoursite", "yourdomain"]
FAKE_USERNAMES = {"noreply", "no-reply", "privacy", "your", "name", "email", "test", "user", "webmaster", "admin"}
BAD_EXTENSIONS = (".png", ".jpg", ".webp", ".gif", ".svg", ".avif", ".jpeg")


def is_valid_email(email: str) -> bool:
    if not email or not VALID_EMAIL_RE.match(email):
        return False
    if email.startswith("%") or email.startswith("u003"):
        return False
    if any(p in email.lower() for p in FAKE_PATTERNS):
        return False
    if email.split("@")[0].lower() in FAKE_USERNAMES:
        return False
    if email.lower().endswith(BAD_EXTENSIONS):
        return False
    return True

# Signature details come from .env so personal contact info never lives in the code
SIGNATURE = f"""
--
{os.getenv("SENDER_NAME", "Your Name")}
{os.getenv("SENDER_COMPANY", "Your Company")}
{os.getenv("SENDER_PHONE", "+00 000 000 0000")}
{os.getenv("SENDER_EMAIL", "you@yourcompany.com")}"""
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
    invalid = 0
    for lead in leads:
        email = lead.get("email_found", "")
        if not email:
            skipped += 1
            continue
        if not is_valid_email(email):
            print(f"Skipped (invalid email): {lead['name']} -> {email}")
            invalid += 1
            continue
        subject = generate_subject(lead)
        draft_id = create_draft(service, email, subject, lead["outreach_email"])
        print(f"Draft created: {lead['name']} -> {email} (id: {draft_id})")
        created += 1
    print(f"\n{created} drafts created. {skipped} skipped (no email). {invalid} skipped (invalid email).")
