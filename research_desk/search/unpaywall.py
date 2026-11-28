"""Unpaywall: finds legal open-access PDFs for a DOI (needs an email address)."""

from __future__ import annotations

from .base import Provider


class UnpaywallProvider(Provider):
    key = "unpaywall"
    label = "Unpaywall"
    min_interval = 0.1

    def pdf_for_doi(self, doi: str) -> str:
        email = self.settings.unpaywall_email.strip()
        if not email or not doi:
            return ""
        data = self.get(f"https://api.unpaywall.org/v2/{doi}", params={"email": email}).json()
        locations = [data.get("best_oa_location") or {}] + (data.get("oa_locations") or [])
        for loc in locations:
            if loc and loc.get("url_for_pdf"):
                return loc["url_for_pdf"]
        return ""
