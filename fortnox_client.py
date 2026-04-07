"""Fortnox API client with OAuth 2.0 token refresh and paginated fetching."""
import base64
import logging
from dataclasses import dataclass, field
from datetime import datetime, timedelta
from typing import Any, Generator

import requests

from .config import FortnoxConfig

logger = logging.getLogger(__name__)


@dataclass
class TokenState:
    access_token: str = ""
    refresh_token: str = ""
    expires_at: datetime = field(default_factory=datetime.utcnow)

    def is_expired(self) -> bool:
        return datetime.utcnow() >= self.expires_at - timedelta(seconds=60)


class FortnoxClient:
    """Client for the Fortnox REST API v3."""

    def __init__(self, cfg: FortnoxConfig) -> None:
        self._cfg = cfg
        self._token = TokenState(refresh_token=cfg.refresh_token)
        self._session = requests.Session()
        self._session.headers.update({"Accept": "application/json"})

    # ------------------------------------------------------------------
    # Authentication
    # ------------------------------------------------------------------

    def _basic_auth_header(self) -> str:
        credentials = f"{self._cfg.client_id}:{self._cfg.client_secret}"
        return "Basic " + base64.b64encode(credentials.encode()).decode()

    def _refresh_access_token(self) -> None:
        logger.debug("Refreshing Fortnox access token")
        resp = requests.post(
            self._cfg.token_url,
            headers={
                "Authorization": self._basic_auth_header(),
                "Content-Type": "application/x-www-form-urlencoded",
            },
            data={
                "grant_type": "refresh_token",
                "refresh_token": self._token.refresh_token,
            },
            timeout=30,
        )
        resp.raise_for_status()
        data = resp.json()
        self._token.access_token = data["access_token"]
        # Fortnox returns a new refresh token each time — persist it
        self._token.refresh_token = data.get("refresh_token", self._token.refresh_token)
        expires_in = int(data.get("expires_in", 3600))
        self._token.expires_at = datetime.utcnow() + timedelta(seconds=expires_in)
        self._session.headers["Authorization"] = f"Bearer {self._token.access_token}"
        logger.info("Fortnox access token refreshed, expires in %ds", expires_in)

    def _ensure_token(self) -> None:
        if self._token.is_expired():
            self._refresh_access_token()

    # ------------------------------------------------------------------
    # Low-level request
    # ------------------------------------------------------------------

    def _get(self, path: str, params: dict | None = None) -> dict:
        self._ensure_token()
        url = f"{self._cfg.base_url}{path}"
        resp = self._session.get(url, params=params, timeout=30)
        resp.raise_for_status()
        return resp.json()

    # ------------------------------------------------------------------
    # Pagination helper
    # ------------------------------------------------------------------

    def _paginate(
        self, path: str, collection_key: str, params: dict | None = None
    ) -> Generator[dict, None, None]:
        """Yield every item from a paginated Fortnox endpoint."""
        params = dict(params or {})
        params.setdefault("limit", 500)
        page = 1
        while True:
            params["page"] = page
            data = self._get(path, params)
            items = data.get(collection_key, [])
            yield from items
            meta = data.get("MetaInformation", {})
            total_pages = int(meta.get("@TotalPages", 1))
            if page >= total_pages:
                break
            page += 1

    # ------------------------------------------------------------------
    # Public API
    # ------------------------------------------------------------------

    def get_financial_years(self) -> list[dict]:
        data = self._get("/financialyears")
        return data.get("FinancialYears", [])

    def get_accounts(self, financial_year_id: int) -> list[dict]:
        return list(
            self._paginate(
                "/accounts",
                "Accounts",
                params={"financialyear": financial_year_id},
            )
        )

    def get_vouchers(self, financial_year_id: int) -> Generator[dict, None, None]:
        """Yield voucher summaries for the given financial year."""
        yield from self._paginate(
            "/vouchers",
            "Vouchers",
            params={"financialyear": financial_year_id},
        )

    def get_voucher_detail(
        self, series: str, number: int, financial_year_id: int
    ) -> dict:
        data = self._get(
            f"/vouchers/{series}/{number}",
            params={"financialyear": financial_year_id},
        )
        return data.get("Voucher", {})

    def get_voucher_rows(self, financial_year_id: int) -> Generator[dict, None, None]:
        """Yield individual voucher rows (debet/kredit) for a full year."""
        for voucher in self.get_vouchers(financial_year_id):
            series = voucher["VoucherSeries"]
            number = voucher["VoucherNumber"]
            detail = self.get_voucher_detail(series, number, financial_year_id)
            year = detail.get("Year", financial_year_id)
            description = detail.get("Description", "")
            transaction_date = detail.get("TransactionDate", "")
            for row in detail.get("VoucherRows", []):
                yield {
                    "financial_year_id": financial_year_id,
                    "voucher_series": series,
                    "voucher_number": number,
                    "transaction_date": transaction_date,
                    "description": description,
                    "account": row.get("Account"),
                    "cost_center": row.get("CostCenter"),
                    "project": row.get("Project"),
                    "debit": float(row.get("Debit", 0) or 0),
                    "credit": float(row.get("Credit", 0) or 0),
                    "transaction_information": row.get("TransactionInformation", ""),
                }
