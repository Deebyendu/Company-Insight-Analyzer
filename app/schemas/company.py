from __future__ import annotations

from typing import List
from pydantic import BaseModel, Field


class CompanyProfile(BaseModel):
    website_name: str = ""
    company_name: str = ""
    address: str = ""
    mobile_number: str = ""
    mail: List[str] = Field(default_factory=list)
    core_service: str = ""
    target_customer: str = ""
    probable_pain_point: str = ""
    outreach_opener: str = ""


class AnalyzeRequest(BaseModel):
    urls: List[str]


class AnalyzeResponse(BaseModel):
    results: List[CompanyProfile]
