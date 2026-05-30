from __future__ import annotations

import json
import re
from typing import Iterable
from urllib.parse import urlparse

from app.core.config import get_settings
from app.schemas.company import CompanyProfile
from app.services.scraper import extract_contacts, scrape_company
from app.utils.validators import empty_profile, ensure_profile

settings = get_settings()

SECTION_PATTERNS = {
    "company_name": [
        r"^(?:about|welcome to|who we are at)\s+(.+?)$",
        r"^(.+?)\s*\|\s*.*$",
    ],
    "core_service": [
        r"(?:we (?:help|build|provide|offer|deliver)|our company|our platform|we specialize in)\s+(.+?)(?:\.|\n|$)",
    ],
    "target_customer": [
        r"(?:for|to)\s+(startups|enterprises|small businesses|brands|customers|teams|founders|agencies|students|clinics|restaurants|retailers|manufacturers)",
    ],
}

SERVICE_KEYWORDS = [
    ("ai", "AI-powered software, automation, or data-driven solutions"),
    ("software", "software products or engineering services"),
    ("marketing", "marketing, growth, or outreach services"),
    ("consulting", "business or strategy consulting"),
    ("agency", "agency or client services"),
    ("ecommerce", "e-commerce or online retail"),
    ("health", "healthcare or wellness services"),
    ("finance", "financial or fintech services"),
    ("recruit", "recruitment or hiring services"),
]

PAIN_POINT_BY_SERVICE = [
    ("ai", "They likely need faster automation, better insights, and scalable decision-making."),
    ("software", "They likely need reliable product development, maintenance, and delivery speed."),
    ("marketing", "They likely need better lead generation, conversion, and campaign efficiency."),
    ("consulting", "They likely need clearer strategy, implementation support, and measurable outcomes."),
    ("agency", "They likely need consistent client acquisition and dependable delivery."),
    ("ecommerce", "They likely need higher conversion, retention, and smoother operations."),
    ("health", "They likely need trust, patient engagement, and operational efficiency."),
    ("finance", "They likely need secure workflows, compliance, and customer trust."),
    ("recruit", "They likely need faster hiring, better candidate matching, and lower cost per hire."),
]

OUTREACH_TEMPLATE = (
    "Hi {company}, I came across your website and noticed the way you focus on {service}. "
    "I thought there could be an opportunity to help you address {pain}. "
    "Would you be open to a quick conversation about how this could support your team?"
)


def _pick_first_match(patterns: Iterable[str], text: str) -> str:
    for pattern in patterns:
        match = re.search(pattern, text, re.IGNORECASE | re.MULTILINE)
        if match:
            return match.group(1).strip(" -|:.")
    return ""


def _title_from_text(text: str, url: str) -> str:
    title = ""
    lines = [line.strip() for line in text.splitlines() if line.strip()]
    if lines:
        title = lines[0]
    if title and len(title) <= 80:
        return title
    return urlparse(url).netloc


def _extract_company_name(text: str, url: str) -> str:
    hints = [
        r"^([A-Z][A-Za-z0-9&,\- ]{2,80})\s*$",
        r"(?i)^\s*welcome to\s+([A-Z][A-Za-z0-9&,\- ]{2,80})",
        r"(?i)^\s*about\s+([A-Z][A-Za-z0-9&,\- ]{2,80})",
    ]
    lines = [line.strip() for line in text.splitlines() if line.strip()]
    for line in lines[:15]:
        for pattern in hints:
            m = re.match(pattern, line)
            if m:
                candidate = m.group(1).strip()
                if 2 <= len(candidate.split()) <= 8:
                    return candidate
    title = _title_from_text(text, url)
    return title


def _extract_address(text: str) -> str:
    address_lines = []
    for line in text.splitlines():
        line_stripped = line.strip()
        if not line_stripped:
            continue
        if re.search(r"\b(address|located at|visit us|head office|office)\b", line_stripped, re.IGNORECASE):
            address_lines.append(line_stripped)
        elif re.search(r"\d{1,5}\s+[A-Za-z]", line_stripped) and re.search(r"\b(street|road|rd|lane|ln|avenue|ave|city|state|district|pin|zip)\b", line_stripped, re.IGNORECASE):
            address_lines.append(line_stripped)
    return address_lines[0] if address_lines else ""


def _infer_core_service(text: str) -> str:
    lowered = text.lower()
    for keyword, description in SERVICE_KEYWORDS:
        if keyword in lowered:
            return description

    for pattern in SECTION_PATTERNS["core_service"]:
        match = re.search(pattern, text, re.IGNORECASE | re.MULTILINE | re.DOTALL)
        if match:
            candidate = re.sub(r"\s+", " ", match.group(1)).strip()
            if candidate:
                return candidate[:220]
    return ""


def _infer_target_customer(text: str) -> str:
    match = _pick_first_match(SECTION_PATTERNS["target_customer"], text)
    if match:
        return match.capitalize()
    lowered = text.lower()
    if "enterprise" in lowered:
        return "Enterprises"
    if "startup" in lowered:
        return "Startups"
    if "small business" in lowered:
        return "Small businesses"
    if "customer" in lowered:
        return "Customers"
    return ""


def _infer_pain_point(core_service: str, text: str) -> str:
    lowered = (core_service + " " + text).lower()
    for keyword, pain in PAIN_POINT_BY_SERVICE:
        if keyword in lowered:
            return pain
    return "They likely need a clearer way to solve a business problem efficiently."


def _infer_outreach_opener(company_name: str, core_service: str, pain_point: str) -> str:
    company = company_name or "your team"
    service = core_service or "your offering"
    pain = re.sub(r"^they likely need\s+", "", pain_point, flags=re.IGNORECASE).rstrip(".")
    return OUTREACH_TEMPLATE.format(company=company, service=service, pain=pain.lower())


def _heuristic_profile(text: str, url: str) -> CompanyProfile:
    emails, phones = extract_contacts(text)
    company_name = _extract_company_name(text, url)
    core_service = _infer_core_service(text)
    target_customer = _infer_target_customer(text)
    pain_point = _infer_pain_point(core_service, text)
    opener = _infer_outreach_opener(company_name, core_service, pain_point)
    address = _extract_address(text)
    return CompanyProfile(
        website_name=urlparse(url).netloc,
        company_name=company_name,
        address=address,
        mobile_number=phones[0] if phones else "",
        mail=emails,
        core_service=core_service,
        target_customer=target_customer,
        probable_pain_point=pain_point,
        outreach_opener=opener,
    )


def _maybe_llm_profile(text: str, url: str) -> CompanyProfile | None:
    if not settings.enable_llm or not settings.groq_api_key:
        return None

    try:
        from langchain_groq import ChatGroq
        from langchain_core.prompts import ChatPromptTemplate
    except Exception:
        return None

    prompt = ChatPromptTemplate.from_messages(
        [
            (
                "system",
                """You are a B2B business analyst. Extract structured company information from website content.

STRICT RULES:
- Only use information explicitly present in the provided context.
- Do NOT invent email, phone, or address.
- If a field is not found, return "" or [] for arrays.
- For probable_pain_point and outreach_opener, infer logically from actual services only.
- Return ONLY valid JSON with these keys:
  website_name, company_name, address, mobile_number, mail, core_service, target_customer, probable_pain_point, outreach_opener
""",
            ),
            ("human", "{question}\n\nContext:\n{context}"),
        ]
    )

    llm = ChatGroq(
        model=settings.groq_model,
        groq_api_key=settings.groq_api_key,
        temperature=0.1,
        max_tokens=800,
    )

    question = (
        f"Extract the full company profile from this website: {url}. "
        "Return JSON with all fields: website_name, company_name, address, mobile_number, mail, core_service, target_customer, probable_pain_point, outreach_opener."
    )

    try:
        response = (prompt | llm).invoke({"question": question, "context": text})
        raw = getattr(response, "content", str(response)).strip()
        raw = re.sub(r"^```json\s*|^```\s*|```$", "", raw).strip()
        payload = json.loads(raw)
        return ensure_profile(payload, url)
    except Exception:
        return None



def analyze_text(text: str, url: str) -> CompanyProfile:
    llm_profile = _maybe_llm_profile(text, url)
    if llm_profile is not None:
        return llm_profile
    return _heuristic_profile(text, url)


def analyze_website(url: str) -> CompanyProfile:
    scraped_text = scrape_company(url)
    if not scraped_text.strip():
        return empty_profile(url)
    return analyze_text(scraped_text, url)


def analyze_many(urls: list[str]) -> list[CompanyProfile]:
    results = []
    for url in urls:
        try:
            results.append(analyze_website(url))
        except Exception:
            results.append(empty_profile(url))
    return results
