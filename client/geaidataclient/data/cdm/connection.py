"""CDM database connection with cursor API."""

from typing import Any, TYPE_CHECKING, Iterator

if TYPE_CHECKING:
    from geaidataclient.http import HTTPClient


class CDMCursor:
    """CDM database cursor for executing SQL queries."""

    def __init__(
        self,
        http: "HTTPClient",
        project_id: str,
        cdm_scope: str,
        version: str,
    ):
        self._http = http
        self._project_id = project_id
        self._cdm_scope = cdm_scope
        self._version = version
        self._results: list[dict[str, Any]] = []
        self._position = 0
        self._closed = False
        self._arraysize = 1000  # Default batch size (DB-API 2.0)
        self._has_more = False

    @property
    def arraysize(self) -> int:
        """Number of rows to fetch per request."""
        return self._arraysize

    @arraysize.setter
    def arraysize(self, value: int) -> None:
        """Set number of rows to fetch per request."""
        self._arraysize = max(1, min(value, 10000))  # Clamp between 1 and 10000

    def execute(self, query: str, params: tuple[Any, ...] | None = None) -> None:
        """Execute a SQL query.

        Args:
            query: SQL query string with ? or %s placeholders (both supported)
            params: Query parameters

        Raises:
            RuntimeError: If cursor is closed
        """
        if self._closed:
            raise RuntimeError("Cursor is closed")

        # Normalize placeholders: %s → ? for DuckDB compatibility
        normalized_query = query.replace("%s", "?")

        data = {
            "cdm_scope": self._cdm_scope,
            "version": self._version,
            "sql": normalized_query,
            "params": list(params) if params else [],
            "limit": self._arraysize,
            "offset": 0,
        }
        response = self._http.post(
            f"/projects/{self._project_id}/query/cdm",
            data=data,
        )
        self._results = response.get("rows", [])
        self._has_more = response.get("has_more", False)
        self._position = 0

    def fetchone(self) -> dict[str, Any] | None:
        """Fetch the next row from the result set.

        Returns:
            Row as dictionary or None if no more rows
        """
        if self._position >= len(self._results):
            return None
        row = self._results[self._position]
        self._position += 1
        return row

    def fetchall(self) -> list[dict[str, Any]]:
        """Fetch all remaining rows.

        Returns:
            List of rows as dictionaries
        """
        rows = self._results[self._position :]
        self._position = len(self._results)
        return rows

    def fetchmany(self, size: int = 1) -> list[dict[str, Any]]:
        """Fetch the next batch of rows.

        Args:
            size: Number of rows to fetch

        Returns:
            List of rows as dictionaries
        """
        rows = self._results[self._position : self._position + size]
        self._position += len(rows)
        return rows

    def close(self) -> None:
        """Close the cursor."""
        self._closed = True
        self._results = []

    def __iter__(self) -> Iterator[dict[str, Any]]:
        """Iterate over result rows."""
        return iter(self._results[self._position :])

    def __enter__(self) -> "CDMCursor":
        return self

    def __exit__(self, *args: Any) -> None:
        self.close()


class CDMDBConnection:
    """CDM database connection providing cursor-based access.

    This class provides a DB-API 2.0 style interface for querying CDM data.
    """

    def __init__(
        self,
        http: "HTTPClient",
        project_id: str,
        cdm_scope: str,
        version: str,
    ):
        self._http = http
        self._project_id = project_id
        self._cdm_scope = cdm_scope
        self._version = version
        self._closed = False

    def cursor(self) -> CDMCursor:
        """Create a new cursor.

        Returns:
            CDMCursor instance

        Raises:
            RuntimeError: If connection is closed
        """
        if self._closed:
            raise RuntimeError("Connection is closed")

        return CDMCursor(
            http=self._http,
            project_id=self._project_id,
            cdm_scope=self._cdm_scope,
            version=self._version,
        )

    def close(self) -> None:
        """Close the connection."""
        self._closed = True

    def __enter__(self) -> "CDMDBConnection":
        return self

    def __exit__(self, *args: Any) -> None:
        self.close()
