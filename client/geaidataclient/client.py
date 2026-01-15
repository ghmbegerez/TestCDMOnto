"""GEAI Client - CDM and Ontology focused."""

from geaidataclient.http import HTTPClient
from geaidataclient.data import DataNamespace


class GEAI:
    """Client for CDM and Ontology operations.

    Example:
        from geaidataclient import GEAI

        geai = GEAI(
            base_url="https://api.example.com",
            api_key="YOUR_API_KEY",
        )

        # List CDM packs
        packs = geai.data.cdm.list_packs()

        # Get ontology
        ontology = geai.data.ontology.list_packs()
    """

    def __init__(self, base_url: str, api_key: str, timeout: int = 30):
        """Initialize GEAI client.

        Args:
            base_url: API base URL
            api_key: API key for authentication
            timeout: HTTP request timeout in seconds
        """
        self.base_url = base_url.rstrip("/")
        self.api_key = api_key
        self._http = HTTPClient(self.base_url, api_key, timeout)
        self._data = DataNamespace(self._http)

    @property
    def data(self) -> DataNamespace:
        """Access CDM and Ontology services.

        Includes:
        - geai.data.cdm - Common Data Model operations
        - geai.data.ontology - Ontology operations and graph queries
        """
        return self._data

    def close(self) -> None:
        """Close the client and release resources."""
        self._http.close()

    def __enter__(self) -> "GEAI":
        """Context manager entry."""
        return self

    def __exit__(self, *args) -> None:
        """Context manager exit."""
        self.close()

    def __repr__(self) -> str:
        return f"GEAI(base_url='{self.base_url}')"
