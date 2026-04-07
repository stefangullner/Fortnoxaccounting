"""Configuration loaded from environment variables."""
import os


class FortnoxConfig:
    client_id: str = os.environ["FORTNOX_CLIENT_ID"]
    client_secret: str = os.environ["FORTNOX_CLIENT_SECRET"]
    # Refresh token obtained via initial OAuth authorization code flow
    refresh_token: str = os.environ["FORTNOX_REFRESH_TOKEN"]
    base_url: str = "https://api.fortnox.se/api/3"
    token_url: str = "https://apps.fortnox.se/oauth-v1/token"


class FabricConfig:
    # Azure service principal for OneLake access
    tenant_id: str = os.environ["AZURE_TENANT_ID"]
    client_id: str = os.environ["AZURE_CLIENT_ID"]
    client_secret: str = os.environ["AZURE_CLIENT_SECRET"]
    # Fabric workspace and lakehouse names (or GUIDs)
    workspace_name: str = os.environ["FABRIC_WORKSPACE_NAME"]
    lakehouse_name: str = os.environ["FABRIC_LAKEHOUSE_NAME"]
    # Destination folder inside Lakehouse Files
    destination_folder: str = os.environ.get("FABRIC_DESTINATION_FOLDER", "fortnox/bokforing")
