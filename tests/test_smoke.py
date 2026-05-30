from app.services.extractor import analyze_text
from app.utils.validators import normalize_url


def test_normalize_url():
    assert normalize_url("example.com") == "https://example.com"


def test_analyze_text_heuristic():
    sample = """
    Example Corp
    We provide AI-powered automation and software solutions for startups and enterprises.
    Contact us at hello@example.com
    Address: 42 Market Road, Kolkata
    """
    profile = analyze_text(sample, "https://example.com")
    assert profile.website_name == "example.com"
    assert profile.mail == ["hello@example.com"]
    assert profile.company_name
