import os
import re
import requests
import anthropic
import gspread
from dotenv import load_dotenv

load_dotenv()

GOOGLE_API_KEY = os.getenv("GOOGLE_PLACES_API_KEY")
ANTHROPIC_API_KEY = os.getenv("ANTHROPIC_API_KEY")
SPREADSHEET_ID = os.getenv("SPREADSHEET_ID")
CREDENTIALS_FILE = "credentials.json"
GHL_PRIVATE_TOKEN = os.getenv("GHL_PRIVATE_TOKEN")
GHL_LOCATION_ID = os.getenv("GHL_LOCATION_ID")

import urllib3
urllib3.disable_warnings(urllib3.exceptions.InsecureRequestWarning)

client = anthropic.Anthropic(api_key=ANTHROPIC_API_KEY)

EMAIL_REGEX = re.compile(r"[a-zA-Z0-9._%+\-]+@[a-zA-Z0-9.\-]+\.[a-zA-Z]{2,}")
SITE_HEADERS = {"User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36"}

BOOKING_KEYWORDS = ["book now", "book online", "schedule", "appointment", "calendly", "housecall", "jobber", "servicetitan", "booksy", "request a quote"]
CHAT_KEYWORDS = ["intercom", "drift", "tidio", "crisp", "livechat", "tawk.to", "freshchat"]

NICHE_QUERIES = {
    "hvac":    ["HVAC", "heating and cooling", "air conditioning repair", "furnace repair"],
    "plumber": ["plumber", "plumbing contractor", "drain cleaning", "pipe repair"],
    "roofer":  ["roofer", "roofing contractor", "roof repair", "roofing company"],
    "dentist": ["dentist", "dental clinic", "family dentist", "dental office"],
    "electrician": ["electrician", "electrical contractor", "electrical repair"],
}

CITY_TIMEZONE_MAP = {
    "new york": "America/New_York",
    "columbus": "America/New_York",
    "cleveland": "America/New_York",
    "philadelphia": "America/New_York",
    "boston": "America/New_York",
    "miami": "America/New_York",
    "atlanta": "America/New_York",
    "chicago": "America/Chicago",
    "houston": "America/Chicago",
    "dallas": "America/Chicago",
    "austin": "America/Chicago",
    "san antonio": "America/Chicago",
    "nashville": "America/Chicago",
    "minneapolis": "America/Chicago",
    "denver": "America/Denver",
    "phoenix": "America/Phoenix",
    "seattle": "America/Los_Angeles",
    "los angeles": "America/Los_Angeles",
    "san francisco": "America/Los_Angeles",
    "portland": "America/Los_Angeles",
    "san diego": "America/Los_Angeles",
    "las vegas": "America/Los_Angeles",
}


def get_timezone_for_city(city: str) -> str:
    city_lower = city.lower()
    for key, tz in CITY_TIMEZONE_MAP.items():
        if key in city_lower:
            return tz
    return "America/Chicago"  # Default to CST


def fetch_places(query: str, city: str) -> list[dict]:
    url = "https://places.googleapis.com/v1/places:searchText"
    headers = {
        "Content-Type": "application/json",
        "X-Goog-Api-Key": GOOGLE_API_KEY,
        "X-Goog-FieldMask": (
            "places.displayName,places.formattedAddress,places.nationalPhoneNumber,"
            "places.websiteUri,places.rating,places.userRatingCount,"
            "places.reviews,places.regularOpeningHours,nextPageToken"
        ),
    }

    places = []
    page_token = None

    while len(places) < 60:
        body = {"textQuery": f"{query} in {city}", "maxResultCount": 20}
        if page_token:
            body["pageToken"] = page_token
        response = requests.post(url, headers=headers, json=body)
        response.raise_for_status()
        data = response.json()
        places.extend(data.get("places", []))
        page_token = data.get("nextPageToken")
        if not page_token:
            break

    return places


def search_businesses(niche: str, city: str) -> list[dict]:
    queries = NICHE_QUERIES.get(niche.lower(), [niche])
    print(f"  Searching {len(queries)} query variants: {', '.join(queries)}")

    seen_phones = set()
    seen_names = set()
    leads = []

    for query in queries:
        places = fetch_places(query, city)
        for place in places:
            phone = place.get("nationalPhoneNumber", "")
            name = place.get("displayName", {}).get("text", "")
            dedup_key = phone if phone else name.lower().strip()
            if dedup_key in seen_phones or name.lower().strip() in seen_names:
                continue
            if phone:
                seen_phones.add(phone)
            seen_names.add(name.lower().strip())

            hours = place.get("regularOpeningHours", {})
            closes_early, no_weekends = analyze_hours(hours.get("periods", []))
            review_signals = extract_review_signals(place.get("reviews", []))

            leads.append({
                "name": name,
                "address": place.get("formattedAddress", ""),
                "phone": phone,
                "website": place.get("websiteUri", ""),
                "rating": place.get("rating", ""),
                "review_count": place.get("userRatingCount", ""),
                "closes_early": closes_early,
                "no_weekends": no_weekends,
                "review_signals": review_signals,
            })

    return leads


def analyze_hours(periods: list) -> tuple[bool, bool]:
    if not periods:
        return False, False

    closes_early = False
    days_open = set()
    for period in periods:
        open_day = period.get("open", {}).get("day")
        close_time = period.get("close", {}).get("hour", 24)
        if open_day is not None:
            days_open.add(open_day)
        if close_time and int(close_time) <= 17:
            closes_early = True

    # days 0=Sunday, 6=Saturday
    no_weekends = 0 not in days_open and 6 not in days_open
    return closes_early, no_weekends


def extract_review_signals(reviews: list) -> dict:
    complaint_keywords = ["no response", "didn't call", "never called", "voicemail", "hard to reach",
                          "slow", "waited", "wait", "no show", "cancelled", "unprofessional", "overpriced"]
    praise_keywords = ["fast", "quick", "responsive", "same day", "prompt", "on time"]

    complaints = []
    praises = []
    for review in reviews:
        text = review.get("text", {}).get("text", "").lower()
        rating = review.get("rating", 5)
        for kw in complaint_keywords:
            if kw in text and rating <= 3:
                complaints.append(review.get("text", {}).get("text", ""))
                break
        for kw in praise_keywords:
            if kw in text and rating >= 4:
                praises.append(kw)
                break

    return {
        "complaints": complaints[:2],
        "praised_for_speed": len(praises) > 0,
    }


def scrape_website_features(website: str) -> dict:
    features = {"email": "", "has_booking": False, "has_chat": False}
    if not website:
        return features

    base = website.rstrip("/")
    pages_to_try = [base, f"{base}/contact", f"{base}/contact-us", f"{base}/about"]

    found_emails = set()
    for url in pages_to_try:
        try:
            r = requests.get(url, headers=SITE_HEADERS, timeout=6, verify=False)
            html = r.text.lower()

            emails = EMAIL_REGEX.findall(r.text)
            emails = [e for e in emails if not any(e.endswith(ext) for ext in [".png", ".jpg", ".gif", ".svg", ".css", ".js"])]
            found_emails.update(emails)

            if any(kw in html for kw in BOOKING_KEYWORDS):
                features["has_booking"] = True
            if any(kw in html for kw in CHAT_KEYWORDS):
                features["has_chat"] = True

            if found_emails:
                break
        except Exception:
            continue

    fake_patterns = ["example.com", "domain.com", "sentry.", "wixpress.com", "yoursite", "yourdomain", "placeholder", "sample"]
    fake_usernames = {"noreply", "no-reply", "privacy", "support", "webmaster", "admin", "name", "email", "test", "user", "your", "hello", "info", "contact"}
    fake_exact = {"user@domain.com", "email@example.com", "name@domain.com", "test@test.com", "your@email.com"}

    valid = [
        e for e in found_emails
        if e.lower() not in fake_exact
        and not any(p in e.lower() for p in fake_patterns)
        and e.split("@")[0].lower() not in fake_usernames
        and not any(e.lower().endswith(ext) for ext in [".png", ".jpg", ".webp", ".gif", ".svg", ".avif"])
        and not e.startswith("%")
        and not e.startswith("u003")
        and "@" in e
        and "." in e.split("@")[-1]
    ]

    generic_usernames = {"info", "hello", "contact", "office", "sales", "mail"}
    preferred = [e for e in valid if e.split("@")[0].lower() not in generic_usernames]
    features["email"] = preferred[0] if preferred else (valid[0] if valid else "")
    return features


def find_email_hunter(domain: str) -> str:
    hunter_key = os.getenv("HUNTER_API_KEY")
    if not hunter_key or not domain:
        return ""

    domain = domain.replace("https://", "").replace("http://", "").split("/")[0]

    # Priority roles to target — decision makers only
    owner_titles = ["owner", "founder", "co-founder", "president", "ceo", "principal", "partner"]
    manager_titles = ["manager", "director", "vice president", "vp", "general manager", "operations"]

    try:
        response = requests.get(
            "https://api.hunter.io/v2/domain-search",
            params={"domain": domain, "api_key": hunter_key, "limit": 10},
            timeout=10
        )
        data = response.json()
        emails = data.get("data", {}).get("emails", [])
        if not emails:
            return ""

        # Tier 1 — Owner/Founder level
        owners = [
            e for e in emails
            if any(title in (e.get("position") or "").lower() for title in owner_titles)
        ]
        if owners:
            return owners[0]["value"]

        # Tier 2 — Manager/Director level
        managers = [
            e for e in emails
            if any(title in (e.get("position") or "").lower() for title in manager_titles)
        ]
        if managers:
            return managers[0]["value"]

        # Tier 3 — Any personal email over generic
        generic = {"info", "hello", "contact", "office", "sales", "support"}
        personal = [e for e in emails if e["value"].split("@")[0].lower() not in generic]
        if personal:
            return personal[0]["value"]

        # Tier 4 — Last resort, take whatever is there
        return emails[0]["value"]

    except Exception:
        return ""


def push_to_ghl(lead: dict, outreach_subject: str, city: str) -> bool:
    if not GHL_PRIVATE_TOKEN or not GHL_LOCATION_ID:
        return False

    if not lead.get("email_found"):
        return False

    timezone = get_timezone_for_city(city)

    headers = {
        "Authorization": f"Bearer {GHL_PRIVATE_TOKEN}",
        "Content-Type": "application/json",
        "Version": "2021-07-28",
    }

    payload = {
        "locationId": GHL_LOCATION_ID,
        "firstName": lead["name"],
        "email": lead["email_found"],
        "phone": lead.get("phone", ""),
        "companyName": lead["name"],
        "address1": lead.get("address", ""),
        "website": lead.get("website", ""),
        "timezone": timezone,
        "tags": ["cold-outreach"],
        "customFields": [
            {
                "key": "contact.outreach_subject",
                "field_value": outreach_subject,
            }
        ],
    }

    try:
        response = requests.post(
            "https://services.leadconnectorhq.com/contacts/",
            headers=headers,
            json=payload,
            timeout=10
        )
        if response.status_code in [200, 201]:
            return True
        else:
            print(f"GHL error {response.status_code}: {response.text[:100]}")
            return False
    except Exception as e:
        print(f"GHL push failed: {e}")
        return False


def build_signals_summary(lead: dict) -> str:
    signals = []

    if lead["review_signals"]["complaints"]:
        complaint = lead["review_signals"]["complaints"][0]
        signals.append(f'A real customer left this complaint: "{complaint[:200]}"')

    if lead["closes_early"] and lead["no_weekends"]:
        signals.append("They close before 5pm and are closed on weekends — meaning any lead that comes in after hours is lost.")
    elif lead["closes_early"]:
        signals.append("They close before 5pm — leads that come in evenings go unanswered.")
    elif lead["no_weekends"]:
        signals.append("They're closed on weekends — a huge gap for emergency service calls.")

    if not lead.get("has_booking"):
        signals.append("Their website has no online booking or scheduling form — customers have no way to self-book.")

    if lead["rating"] and lead["review_count"]:
        signals.append(f"They have {lead['review_count']} Google reviews and a {lead['rating']} rating.")
    elif not lead["website"]:
        signals.append("They have no website.")

    return "\n".join(f"- {s}" for s in signals) if signals else f"- They have {lead['review_count']} Google reviews and a {lead['rating']} star rating."


def generate_outreach(lead: dict, niche: str) -> tuple[str, str]:
    signals = build_signals_summary(lead)

    prompt = f"""You are writing a cold email for {os.getenv("SENDER_NAME", "the sender")}, who helps local {niche} businesses set up automated lead follow-up so they stop losing jobs to faster competitors.

Business: {lead["name"]}, {lead["address"]}

What we know about them:
{signals}

Rules — follow every one:
- Under 80 words total
- First line: one hyper-specific observation using the most compelling signal above. Something that makes them think "how did they know that?" No greeting. No intro. Just the observation.
- One sentence: the real cost of this problem (lost jobs, lost revenue)
- One sentence: what I do — write in first person ("I help...", "I set up...", "I built...") — automated follow-up that responds to new leads in under 60 seconds, day or night
- Last line: casual low-pressure CTA. E.g. "Worth a quick call?" Never more than one sentence.
- Write like a sharp friend who noticed something. Not a salesperson.
- BANNED words: streamline, leverage, optimize, transformative, synergy, solutions, ensure, utilize, excited, pleased, I wanted to reach out, I hope this
- BANNED punctuation: em dashes (—), en dashes (–), ellipses (…). Use periods and short sentences instead.
- Start with "Hi," on its own line — nothing before it
- No sign-off or signature — that will be added separately
- Output only the email body including the greeting.

After the email body, on a new line write:
SUBJECT: [write a short compelling subject line under 8 words, specific to this business]"""

    message = client.messages.create(
        model="claude-haiku-4-5-20251001",
        max_tokens=400,
        messages=[{"role": "user", "content": prompt}],
    )
    text = message.content[0].text.strip()
    text = text.replace("—", ".").replace("–", "-").replace("…", ".")

    # Split email body and subject line
    if "SUBJECT:" in text:
        parts = text.split("SUBJECT:")
        email_body = parts[0].strip()
        subject = parts[1].strip()
    else:
        email_body = text
        subject = f"Quick question for {lead['name']}"

    return email_body, subject


SHEET_HEADERS = ["Name", "Address", "Phone", "Website", "Rating", "Reviews", "Email Found", "Closes Early", "No Weekends", "Has Booking Form", "Review Complaint", "Outreach Email", "Subject Line", "GHL Synced"]


def get_or_create_tab(sh, tab_name: str):
    try:
        return sh.worksheet(tab_name)
    except gspread.exceptions.WorksheetNotFound:
        return sh.add_worksheet(title=tab_name, rows=1000, cols=20)


def save_to_sheets(results: list[dict], tab_name: str):
    gc = gspread.service_account(filename=CREDENTIALS_FILE)
    sh = gc.open_by_key(SPREADSHEET_ID)
    worksheet = get_or_create_tab(sh, tab_name)

    if worksheet.row_values(1) != SHEET_HEADERS:
        worksheet.clear()
        worksheet.append_row(SHEET_HEADERS)

    rows = [
        [
            r["name"], r["address"], r["phone"], r["website"],
            r["rating"], r["review_count"], r["email_found"],
            "Yes" if r.get("closes_early") else "No",
            "Yes" if r.get("no_weekends") else "No",
            "Yes" if r.get("has_booking") else "No",
            r.get("review_signals", {}).get("complaints", [""])[0][:200] if r.get("review_signals", {}).get("complaints") else "",
            r["outreach_email"],
            r.get("outreach_subject", ""),
            "Yes" if r.get("ghl_synced") else "No",
        ]
        for r in results
    ]
    worksheet.append_rows(rows)
    print(f"Saved {len(rows)} leads to '{tab_name}' tab.")


def run(niche: str, city: str):
    print(f"\nSearching for {niche} businesses in {city}...")
    leads = search_businesses(niche, city)
    print(f"Found {len(leads)} leads. Analyzing and generating outreach...\n")

    results = []
    ghl_synced_count = 0

    for i, lead in enumerate(leads, 1):
        print(f"[{i}/{len(leads)}] {lead['name']}", end=" ", flush=True)
        features = scrape_website_features(lead["website"])
        lead["has_booking"] = features["has_booking"]
        email_found = features["email"]

        # Fallback to Hunter.io if no email found
        if not email_found and lead["website"]:
            email_found = find_email_hunter(lead["website"])
            if email_found:
                print(f"(Hunter.io: {email_found})", end=" ")

        lead["email_found"] = email_found
        outreach_email, outreach_subject = generate_outreach(lead, niche)

        # Push to GHL
        ghl_synced = push_to_ghl(lead, outreach_subject, city)
        if ghl_synced:
            ghl_synced_count += 1
            print(f"(GHL synced)", end=" ")

        status = f"— email: {email_found}" if email_found else "— no email found"
        print(status)

        results.append({
            **lead,
            "email_found": email_found,
            "outreach_email": outreach_email,
            "outreach_subject": outreach_subject,
            "ghl_synced": ghl_synced,
        })

    tab_name = niche.strip().title()
    save_to_sheets(results, tab_name)
    found_count = sum(1 for r in results if r["email_found"])
    print(f"\nDone. {len(results)} leads saved to '{tab_name}' tab.")
    print(f"Emails found: {found_count}/{len(results)}")
    print(f"GHL synced: {ghl_synced_count}/{len(results)}")

    print("\nCreating Gmail drafts...")
    from gmail_draft import create_drafts_for_leads
    create_drafts_for_leads(results, niche)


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