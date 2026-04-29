import os
import re
import requests
import anthropic
import gspread
from dotenv import load_dotenv

load_dotenv()

GOOGLE_API_KEY = os.getenv("GOOGLE_PLACES_API_KEY")
ANTHROPIC_API_KEY = os.getenv("ANTHROPIC_API_KEY")
SPREADSHEET_ID = "1UrkAt6Rb2hjHTOWpQpQfdReLsuCwSqJxaVRsLlH03Bg"
CREDENTIALS_FILE = "credentials.json"

client = anthropic.Anthropic(api_key=ANTHROPIC_API_KEY)

EMAIL_REGEX = re.compile(r"[a-zA-Z0-9._%+\-]+@[a-zA-Z0-9.\-]+\.[a-zA-Z]{2,}")
HEADERS = {"User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36"}


def search_businesses(niche: str, city: str, max_results: int = 20) -> list[dict]:
    url = "https://places.googleapis.com/v1/places:searchText"
    headers = {
        "Content-Type": "application/json",
        "X-Goog-Api-Key": GOOGLE_API_KEY,
        "X-Goog-FieldMask": "places.displayName,places.formattedAddress,places.nationalPhoneNumber,places.websiteUri,places.rating,places.userRatingCount",
    }
    body = {
        "textQuery": f"{niche} in {city}",
        "maxResultCount": max_results,
    }

    response = requests.post(url, headers=headers, json=body)
    response.raise_for_status()
    data = response.json()

    leads = []
    for place in data.get("places", []):
        leads.append({
            "name": place.get("displayName", {}).get("text", ""),
            "address": place.get("formattedAddress", ""),
            "phone": place.get("nationalPhoneNumber", ""),
            "website": place.get("websiteUri", ""),
            "rating": place.get("rating", ""),
            "review_count": place.get("userRatingCount", ""),
        })
    return leads


def scrape_email(website: str) -> str:
    if not website:
        return ""

    base = website.rstrip("/")
    pages_to_try = [base, f"{base}/contact", f"{base}/contact-us", f"{base}/about"]

    found_emails = set()
    for url in pages_to_try:
        try:
            r = requests.get(url, headers=HEADERS, timeout=6, verify=False)
            emails = EMAIL_REGEX.findall(r.text)
            # filter out image/asset false positives
            emails = [e for e in emails if not any(e.endswith(ext) for ext in [".png", ".jpg", ".gif", ".svg", ".css", ".js"])]
            found_emails.update(emails)
            if found_emails:
                break
        except Exception:
            continue

    # prefer non-generic emails (not noreply, privacy, etc.)
    generic = {"noreply", "no-reply", "privacy", "support", "info", "webmaster", "admin"}
    preferred = [e for e in found_emails if e.split("@")[0].lower() not in generic]
    if preferred:
        return preferred[0]
    return next(iter(found_emails), "")


def generate_outreach(lead: dict, niche: str) -> str:
    prompt = f"""You are writing a short, personalized cold outreach email on behalf of the sender, a marketing automation specialist.

Business details:
- Name: {lead["name"]}
- Location: {lead["address"]}
- Phone: {lead["phone"]}
- Website: {"Yes - " + lead["website"] if lead["website"] else "No website found"}
- Google Rating: {lead["rating"] if lead["rating"] else "No rating"} ({lead["review_count"] if lead["review_count"] else 0} reviews)
- Niche: {niche}

Write a cold email that:
1. Opens with a specific observation about their business (use website, rating, or review count)
2. Identifies one clear pain point (missing leads, no follow-up system, slow response time)
3. Offers a specific solution: AI-powered lead follow-up + CRM automation
4. Ends with a simple, low-pressure call to action (15-min call)
5. Sounds human, not salesy — conversational tone
6. Is under 150 words

Output only the email body. No subject line. No placeholders like [Your Name]."""

    message = client.messages.create(
        model="claude-haiku-4-5-20251001",
        max_tokens=400,
        messages=[{"role": "user", "content": prompt}],
    )
    return message.content[0].text.strip()


SHEET_HEADERS = ["Name", "Address", "Phone", "Website", "Rating", "Reviews", "Email Found", "Outreach Email"]


def get_or_create_tab(sh, tab_name: str):
    try:
        return sh.worksheet(tab_name)
    except gspread.exceptions.WorksheetNotFound:
        worksheet = sh.add_worksheet(title=tab_name, rows=1000, cols=20)
        return worksheet


def save_to_sheets(results: list[dict], tab_name: str):
    gc = gspread.service_account(filename=CREDENTIALS_FILE)
    sh = gc.open_by_key(SPREADSHEET_ID)
    worksheet = get_or_create_tab(sh, tab_name)

    existing_headers = worksheet.row_values(1)
    if existing_headers != SHEET_HEADERS:
        worksheet.clear()
        worksheet.append_row(SHEET_HEADERS)

    rows = [
        [
            r["name"], r["address"], r["phone"], r["website"],
            r["rating"], r["review_count"], r["email_found"], r["outreach_email"]
        ]
        for r in results
    ]
    worksheet.append_rows(rows)
    print(f"Saved {len(rows)} leads to '{tab_name}' tab.")


def run(niche: str, city: str):
    print(f"\nSearching for {niche} businesses in {city}...")
    leads = search_businesses(niche, city)
    print(f"Found {len(leads)} leads. Scraping emails and generating outreach...\n")

    results = []
    for i, lead in enumerate(leads, 1):
        print(f"[{i}/{len(leads)}] {lead['name']}", end=" ", flush=True)
        email_found = scrape_email(lead["website"])
        outreach = generate_outreach(lead, niche)
        status = f"— email: {email_found}" if email_found else "— no email found"
        print(status)
        results.append({**lead, "email_found": email_found, "outreach_email": outreach})

    tab_name = niche.strip().title()
    save_to_sheets(results, tab_name)
    found_count = sum(1 for r in results if r["email_found"])
    print(f"\nDone. {len(results)} leads saved to '{tab_name}' tab. Emails found: {found_count}/{len(results)}")


if __name__ == "__main__":
    import sys
    if len(sys.argv) == 3:
        niche, city = sys.argv[1], sys.argv[2]
    elif len(sys.argv) == 1:
        from schedule_config import get_todays_target
        niche, city = get_todays_target()
        print(f"Auto mode: running today's target — {niche} in {city}")
    else:
        niche = input("Niche (e.g. HVAC, plumber, roofer): ").strip()
        city = input("City (e.g. Dallas Texas): ").strip()
    run(niche, city)
