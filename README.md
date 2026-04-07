# fortnox_fabric

ETL-pipeline som hämtar bokföringsdata från **Fortnox** och laddar upp det som Parquet-filer i ett **Microsoft Fabric Lakehouse** via OneLake.

## Vad pipelinen gör

1. Hämtar räkenskapsår → `financial_years.parquet`
2. Hämtar kontoplan per räkenskapsår → `accounts_<år>.parquet`
3. Hämtar verifikationsrader per räkenskapsår → `voucher_rows_<år>.parquet`

## Installation

```bash
pip install -r requirements.txt
```

## Konfiguration

Kopiera `.env.example` till `.env` och fyll i dina värden:

```bash
cp .env.example .env
```

| Variabel | Beskrivning |
|---|---|
| `FORTNOX_CLIENT_ID` | Fortnox OAuth 2.0 client ID |
| `FORTNOX_CLIENT_SECRET` | Fortnox OAuth 2.0 client secret |
| `FORTNOX_REFRESH_TOKEN` | Fortnox refresh token (OAuth-flöde) |
| `AZURE_TENANT_ID` | Azure AD tenant ID |
| `AZURE_CLIENT_ID` | Azure service principal client ID |
| `AZURE_CLIENT_SECRET` | Azure service principal client secret |
| `FABRIC_WORKSPACE_NAME` | Fabric workspace-namn eller GUID |
| `FABRIC_LAKEHOUSE_NAME` | Fabric lakehouse-namn eller GUID |
| `FABRIC_DESTINATION_FOLDER` | Målmapp i Lakehouse Files (standard: `fortnox/bokforing`) |

## Användning

```bash
# Kör för alla räkenskapsår
python -m fortnox_fabric.pipeline

# Kör för ett specifikt år
python -m fortnox_fabric.pipeline --year 2024

# Hämta data utan att ladda upp (dry-run)
python -m fortnox_fabric.pipeline --dry-run
```

## Filstruktur

```
fortnox_fabric/
├── __init__.py          # Paketinitiering
├── config.py            # Konfiguration via miljövariabler
├── fortnox_client.py    # Fortnox REST API-klient (OAuth 2.0 + paginering)
├── fabric_uploader.py   # Uppladdning till OneLake (ADLS Gen2)
└── pipeline.py          # Huvudorkestrering
```
