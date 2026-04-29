import os
import csv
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


def generate_outreach(lead: dict, niche: str, city: str) -> str:
    has_website = bool(lead["website"])
    rating = lead["rating"]
    review_count = lead["review_count"]

    prompt = f"""You are writing a short, personalized cold outreach email on behalf of the sender, a marketing automation specialist.

Business details:
- Name: {lead["name"]}
- Location: {lead["address"]}
- Phone: {lead["phone"]}
- Website: {"Yes - " + lead["website"] if has_website else "No website found"}
- Google Rating: {rating if rating else "No rating"} ({review_count if review_count else 0} reviews)
- Niche: {niche}

Write a cold email that:
1. Opens with a specific observation about their business (use website, rating, or review count)
2. Identifies one clear pain point (missing leads, no follow-up system, slow response time)
3. Offers a specific solution: AI-powered lead follow-up + CRM automation using HighLevel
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


def save_to_sheets(results: list[dict]):
    gc = gspread.service_account(filename=CREDENTIALS_FILE)
    sh = gc.open_by_key(SPREADSHEET_ID)
    worksheet = sh.sheet1

    headers = ["Name", "Address", "Phone", "Website", "Rating", "Reviews", "Outreach Email"]
    if worksheet.row_count == 0 or worksheet.cell(1, 1).value != "Name":
        worksheet.clear()
        worksheet.append_row(headers)

    rows = [
        [
            r["name"], r["address"], r["phone"], r["website"],
            r["rating"], r["review_count"], r["outreach_email"]
        ]
        for r in results
    ]
    worksheet.append_rows(rows)
    print(f"Saved {len(rows)} leads to Google Sheets.")


def run(niche: str, city: str):
    print(f"\nSearching for {niche} businesses in {city}...")
    leads = search_businesses(niche, city)
    print(f"Found {len(leads)} leads. Generating outreach emails...\n")

    results = []
    for i, lead in enumerate(leads, 1):
        print(f"[{i}/{len(leads)}] {lead['name']}")
        email = generate_outreach(lead, niche, city)
        results.append({**lead, "outreach_email": email})

    save_to_sheets(results)
    print(f"\nDone. {len(results)} leads saved to Google Sheets.")


if __name__ == "__main__":
    niche = input("Niche (e.g. HVAC, plumber, roofer): ").strip()
    city = input("City (e.g. Dallas Texas): ").strip()
    run(niche, city)
