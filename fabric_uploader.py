"""Upload Parquet files to Microsoft Fabric Lakehouse via OneLake (ADLS Gen2 API)."""
import io
import logging

from azure.identity import ClientSecretCredential
from azure.storage.filedatalake import DataLakeServiceClient

from .config import FabricConfig

logger = logging.getLogger(__name__)

# OneLake exposes an ADLS Gen2 compatible DFS endpoint
_ONELAKE_DFS_URL = "https://onelake.dfs.fabric.microsoft.com"


class FabricUploader:
    """Writes Parquet buffers into a Fabric Lakehouse's Files section."""

    def __init__(self, cfg: FabricConfig) -> None:
        self._cfg = cfg
        credential = ClientSecretCredential(
            tenant_id=cfg.tenant_id,
            client_id=cfg.client_id,
            client_secret=cfg.client_secret,
        )
        # In OneLake the "filesystem" is the workspace and the path starts with
        # the lakehouse name.
        self._service = DataLakeServiceClient(
            account_url=_ONELAKE_DFS_URL,
            credential=credential,
        )
        self._fs = self._service.get_file_system_client(cfg.workspace_name)

    def _lakehouse_path(self, filename: str) -> str:
        """Full path inside OneLake: <lakehouse>.Lakehouse/Files/<folder>/<file>"""
        return f"{self._cfg.lakehouse_name}.Lakehouse/Files/{self._cfg.destination_folder}/{filename}"

    def upload_parquet(self, buffer: io.BytesIO, filename: str) -> str:
        """Upload a Parquet buffer and return the OneLake path."""
        path = self._lakehouse_path(filename)
        logger.info("Uploading %s to OneLake path: %s", filename, path)
        file_client = self._fs.get_file_client(path)
        buffer.seek(0)
        file_client.upload_data(buffer, overwrite=True, length=buffer.getbuffer().nbytes)
        logger.info("Upload complete: %s", path)
        return path
