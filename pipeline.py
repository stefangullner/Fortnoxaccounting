"""
Fortnox → Microsoft Fabric pipeline.

Hämtar räkenskapsår, kontoplan och verifikationsrader från Fortnox och
laddar upp som Parquet-filer i ett Fabric Lakehouse via OneLake.

Användning:
    python -m fortnox_fabric.pipeline                     # kör alla aktiva år
    python -m fortnox_fabric.pipeline --year 2024         # specifikt år
    python -m fortnox_fabric.pipeline --dry-run           # hämta men ladda inte upp
"""
import argparse
import io
import logging
import sys
from datetime import datetime

import pandas as pd
import pyarrow as pa
import pyarrow.parquet as pq

from .config import FabricConfig, FortnoxConfig
from .fabric_uploader import FabricUploader
from .fortnox_client import FortnoxClient

logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s %(levelname)s %(name)s – %(message)s",
    datefmt="%Y-%m-%dT%H:%M:%S",
)
logger = logging.getLogger(__name__)


def to_parquet_buffer(df: pd.DataFrame) -> io.BytesIO:
    buf = io.BytesIO()
    table = pa.Table.from_pandas(df, preserve_index=False)
    pq.write_table(table, buf, compression="snappy")
    buf.seek(0)
    return buf


def run(target_year: int | None = None, dry_run: bool = False) -> None:
    fortnox = FortnoxClient(FortnoxConfig())
    uploader = FabricUploader(FabricConfig()) if not dry_run else None

    # --- Räkenskapsår ---
    logger.info("Hämtar räkenskapsår från Fortnox…")
    financial_years = fortnox.get_financial_years()
    df_years = pd.DataFrame(financial_years)
    logger.info("Hittade %d räkenskapsår", len(df_years))

    if not dry_run and uploader:
        buf = to_parquet_buffer(df_years)
        uploader.upload_parquet(buf, "financial_years.parquet")

    # Filtrera på önskat år om angivet, annars kör alla aktiva år
    years_to_process = [
        y for y in financial_years
        if (target_year is None or str(target_year) in y.get("FromDate", ""))
    ]

    for fy in years_to_process:
        fy_id = fy["Id"]
        from_date = fy.get("FromDate", "")[:4]
        logger.info("Behandlar räkenskapsår %s (id=%s)", from_date, fy_id)

        # --- Kontoplan ---
        logger.info("  Hämtar kontoplan…")
        accounts = fortnox.get_accounts(fy_id)
        df_accounts = pd.DataFrame(accounts)
        df_accounts["financial_year_id"] = fy_id
        logger.info("  %d konton hämtade", len(df_accounts))

        if not dry_run and uploader:
            buf = to_parquet_buffer(df_accounts)
            uploader.upload_parquet(buf, f"accounts_{from_date}.parquet")

        # --- Verifikationsrader ---
        logger.info("  Hämtar verifikationsrader (kan ta ett tag)…")
        rows = list(fortnox.get_voucher_rows(fy_id))
        df_vouchers = pd.DataFrame(rows)
        logger.info("  %d verifikationsrader hämtade", len(df_vouchers))

        if df_vouchers.empty:
            logger.warning("  Inga verifikationsrader för år %s – hoppar över.", from_date)
            continue

        # Typkastning
        df_vouchers["transaction_date"] = pd.to_datetime(
            df_vouchers["transaction_date"], errors="coerce"
        )

        if not dry_run and uploader:
            buf = to_parquet_buffer(df_vouchers)
            uploader.upload_parquet(buf, f"voucher_rows_{from_date}.parquet")
        else:
            logger.info("  [dry-run] Skulle ha laddat upp voucher_rows_%s.parquet", from_date)

    logger.info("Pipeline klar.")


def main() -> None:
    parser = argparse.ArgumentParser(description="Fortnox → Microsoft Fabric pipeline")
    parser.add_argument("--year", type=int, help="Hämta specifikt räkenskapsår (t.ex. 2024)")
    parser.add_argument("--dry-run", action="store_true", help="Hämta data men ladda inte upp")
    args = parser.parse_args()
    run(target_year=args.year, dry_run=args.dry_run)


if __name__ == "__main__":
    main()
