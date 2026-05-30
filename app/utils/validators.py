from __future__ import annotations

from urllib.parse import urlparse

from app.schemas.company import CompanyProfile


def normalize_url(url: str) -> str:
    url = (url or "").strip().strip("'\"")
    if not url:
        return url
    if not url.startswith(("http://", "https://")):
        url = "https://" + url
    parsed = urlparse(url)
    path = parsed.path.rstrip("/")
    rebuilt = parsed._replace(path=path).geturl()
    return rebuilt.rstrip("/")


def empty_profile(url: str) -> CompanyProfile:
    parsed = urlparse(url)
    return CompanyProfile(
        website_name=parsed.netloc or url,
        company_name="",
        address="",
        mobile_number="",
        mail=[],
        core_service="",
        target_customer="",
        probable_pain_point="",
        outreach_opener="",
    )


def ensure_profile(payload: dict, url: str) -> CompanyProfile:
    base = empty_profile(url).model_dump()
    for key, default in base.items():
        if key not in payload or payload[key] in (None, ""):
            payload[key] = default
    if not isinstance(payload.get("mail"), list):
        payload["mail"] = [str(payload["mail"])] if payload.get("mail") else []
    payload["mail"] = [m.strip() for m in payload["mail"] if str(m).strip()]
    return CompanyProfile(**payload)
