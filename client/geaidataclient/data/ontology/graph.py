"""Ontology graph driver for Cypher queries."""

from typing import Any, Iterator, TYPE_CHECKING

if TYPE_CHECKING:
    from geaidataclient.http import HTTPClient


class OntologyRecord:
    """A single record from an ontology query result."""

    def __init__(self, data: dict[str, Any]):
        self._data = data

    def __getitem__(self, key: str) -> Any:
        return self._data[key]

    def get(self, key: str, default: Any = None) -> Any:
        return self._data.get(key, default)

    def keys(self) -> list[str]:
        return list(self._data.keys())

    def values(self) -> list[Any]:
        return list(self._data.values())

    def items(self) -> list[tuple[str, Any]]:
        return list(self._data.items())

    def __repr__(self) -> str:
        return f"OntologyRecord({self._data})"


class OntologyResult:
    """Result from an ontology query."""

    def __init__(self, records: list[dict[str, Any]]):
        self._records = [OntologyRecord(r) for r in records]
        self._position = 0

    def __iter__(self) -> Iterator[OntologyRecord]:
        return iter(self._records)

    def __len__(self) -> int:
        return len(self._records)

    def single(self) -> OntologyRecord | None:
        """Return single result or None."""
        if len(self._records) == 1:
            return self._records[0]
        return None

    def peek(self) -> OntologyRecord | None:
        """Peek at next record without consuming."""
        if self._position < len(self._records):
            return self._records[self._position]
        return None


class OntologySession:
    """Ontology session for executing Cypher queries.

    Provides a Neo4j-like interface for querying the ontology graph.
    """

    def __init__(
        self,
        http: "HTTPClient",
        project_id: str,
        ontology_scope: str,
        version: str,
    ):
        self._http = http
        self._project_id = project_id
        self._ontology_scope = ontology_scope
        self._version = version
        self._closed = False

    def run(self, query: str, **kwargs: Any) -> OntologyResult:
        """Execute a Cypher query.

        Args:
            query: Cypher query string
            **kwargs: Query parameters

        Returns:
            OntologyResult with query results

        Example:
            result = session.run(
                \"\"\"
                MATCH (c:Customer {id: $customer_id})-[:PLACED]->(o:SalesOrder)
                RETURN o
                ORDER BY o.createdAt DESC
                LIMIT 10
                \"\"\",
                customer_id=customer_id
            )
            for record in result:
                print(record["o"])
        """
        if self._closed:
            raise RuntimeError("Session is closed")

        data = {
            "ontology_scope": self._ontology_scope,
            "version": self._version,
            "query": query,
            "params": kwargs,
        }
        response = self._http.post(
            f"/projects/{self._project_id}/ontology:traverse",
            data=data,
        )
        return OntologyResult(response.get("records", []))

    def close(self) -> None:
        """Close the session."""
        self._closed = True

    def __enter__(self) -> "OntologySession":
        return self

    def __exit__(self, *args: Any) -> None:
        self.close()


class OntologyGraphDriver:
    """Driver for ontology graph queries.

    Provides a Neo4j-like interface for traversing the ontology.
    """

    def __init__(
        self,
        http: "HTTPClient",
        project_id: str,
        ontology_scope: str,
        version: str,
    ):
        self._http = http
        self._project_id = project_id
        self._ontology_scope = ontology_scope
        self._version = version

    def session(self) -> OntologySession:
        """Create a new ontology session.

        Returns:
            OntologySession for executing queries

        Example:
            with driver.session() as session:
                result = session.run(
                    "MATCH (c:Customer)-[:PLACED]->(o:SalesOrder) RETURN c, o LIMIT 10"
                )
                for record in result:
                    print(record["c"], record["o"])
        """
        return OntologySession(
            http=self._http,
            project_id=self._project_id,
            ontology_scope=self._ontology_scope,
            version=self._version,
        )

    def close(self) -> None:
        """Close the driver."""
        pass  # Stateless driver, nothing to close

    def __enter__(self) -> "OntologyGraphDriver":
        return self

    def __exit__(self, *args: Any) -> None:
        self.close()
