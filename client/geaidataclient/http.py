"""HTTP client for GEAI Data Platform API."""

from typing import Any, TypeVar
import httpx

from geaidataclient.exceptions import (
    AuthenticationError,
    AuthorizationError,
    ConflictError,
    GEAIError,
    NotFoundError,
    RateLimitError,
    ValidationError,
)

T = TypeVar("T")


class HTTPClient:
    """HTTP client wrapper for GEAI API calls."""

    def __init__(
        self,
        base_url: str,
        api_key: str,
        timeout: int = 30,
    ):
        self.base_url = base_url.rstrip("/")
        self.api_key = api_key
        self.timeout = timeout
        self._client = httpx.Client(
            base_url=self.base_url,
            headers={
                "Authorization": f"Bearer {api_key}",
                "Content-Type": "application/json",
                "User-Agent": "geaidataclient-sdk/0.1.0",
            },
            timeout=timeout,
        )

    def _handle_response(self, response: httpx.Response) -> dict[str, Any]:
        """Handle HTTP response and raise appropriate exceptions."""
        if response.status_code == 200 or response.status_code == 201:
            return response.json() if response.text else {}

        if response.status_code == 204:
            return {}

        try:
            error_data = response.json()
            message = error_data.get("message", response.text)
            details = error_data.get("details", {})
        except Exception:
            message = response.text
            details = {}

        if response.status_code == 400:
            raise ValidationError(message, details)
        elif response.status_code == 401:
            raise AuthenticationError(message, details)
        elif response.status_code == 403:
            raise AuthorizationError(message, details)
        elif response.status_code == 404:
            resource_type = details.get("resource_type", "Resource")
            resource_id = details.get("resource_id", "unknown")
            raise NotFoundError(resource_type, resource_id)
        elif response.status_code == 409:
            raise ConflictError(message, details)
        elif response.status_code == 429:
            retry_after = response.headers.get("Retry-After")
            raise RateLimitError(int(retry_after) if retry_after else None)
        else:
            raise GEAIError(f"HTTP {response.status_code}: {message}", details)

    def get(self, path: str, params: dict[str, Any] | None = None) -> dict[str, Any]:
        """Make GET request."""
        response = self._client.get(path, params=params)
        return self._handle_response(response)

    def post(
        self,
        path: str,
        data: dict[str, Any] | None = None,
        params: dict[str, Any] | None = None,
    ) -> dict[str, Any]:
        """Make POST request."""
        response = self._client.post(path, json=data, params=params)
        return self._handle_response(response)

    def put(
        self,
        path: str,
        data: dict[str, Any] | None = None,
    ) -> dict[str, Any]:
        """Make PUT request."""
        response = self._client.put(path, json=data)
        return self._handle_response(response)

    def patch(
        self,
        path: str,
        data: dict[str, Any] | None = None,
    ) -> dict[str, Any]:
        """Make PATCH request."""
        response = self._client.patch(path, json=data)
        return self._handle_response(response)

    def delete(self, path: str) -> dict[str, Any]:
        """Make DELETE request."""
        response = self._client.delete(path)
        return self._handle_response(response)

    def close(self) -> None:
        """Close the HTTP client."""
        self._client.close()

    def __enter__(self) -> "HTTPClient":
        return self

    def __exit__(self, *args: Any) -> None:
        self.close()
