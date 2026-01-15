"""Usage Example for DataPlatformApi.

This script demonstrates how to use the internal API to:
1. Create database connections
2. Use CDM metadata (packs, entities, DDL generation)
3. Use Ontology metadata (object types, relationships)
4. Execute data operations via connections

Run this example:
    cd server
    python examples/usage_example.py
"""

from __future__ import annotations

import sys
from pathlib import Path

# Add server to path if running directly
server_path = Path(__file__).parent.parent
sys.path.insert(0, str(server_path))

from geaidataserver.api.internal import DataPlatformApi
from geaidataserver.cdm.repository import CDMRepository
from geaidataserver.ontology.repository import OntologyRepository
from geaidataserver.connections.repository import (
    ConnectionRepository,
    InMemoryConnectionAdapter,
)
from geaidataserver.adapters.duckdb import DuckDBAdapter


def main():
    """Demonstrate DataPlatformApi usage."""
    print("=" * 60)
    print("DataPlatformApi Usage Example")
    print("=" * 60)

    # -------------------------------------------------------------------------
    # 1. Initialize the API
    # -------------------------------------------------------------------------
    print("\n1. Initializing API...")

    # Create adapters and repositories
    # For this example, we use in-memory DuckDB for metadata
    duckdb_adapter = DuckDBAdapter(":memory:")

    cdm_repository = CDMRepository(duckdb_adapter)
    ontology_repository = OntologyRepository(duckdb_adapter)

    # For connections, we use in-memory storage
    conn_adapter = InMemoryConnectionAdapter()
    connection_repository = ConnectionRepository(conn_adapter)

    # Create the main API facade
    api = DataPlatformApi(
        cdm_repository=cdm_repository,
        ontology_repository=ontology_repository,
        connection_repository=connection_repository,
    )

    print("   API initialized successfully!")

    # -------------------------------------------------------------------------
    # 2. Create a Connection
    # -------------------------------------------------------------------------
    print("\n2. Creating database connection...")

    lakehouse = api.connections.create(
        project_id="demo-project",
        connector_type="duckdb",
        name="lakehouse",
        config={"path": ":memory:"},
        metadata={"description": "Demo lakehouse database"},
    )

    print(f"   Created connection: {lakehouse.name} (ID: {lakehouse.id})")
    print(f"   Connector type: {lakehouse.connector_type}")

    # -------------------------------------------------------------------------
    # 3. List Available Connector Types
    # -------------------------------------------------------------------------
    print("\n3. Available connector types:")

    connector_types = api.connections.list_connector_types()
    for ct in connector_types:
        caps = ", ".join(c.name for c in ct.capabilities[:3])
        print(f"   - {ct.id}: {ct.name}")
        print(f"     Capabilities: {caps}...")

    # -------------------------------------------------------------------------
    # 4. Execute DDL via Connection
    # -------------------------------------------------------------------------
    print("\n4. Creating tables via connection...")

    # Create a customers table
    result = api.connections.execute_ddl(
        project_id="demo-project",
        connection_id=lakehouse.id,
        sql="""
        CREATE TABLE customers (
            id INTEGER PRIMARY KEY,
            name VARCHAR NOT NULL,
            email VARCHAR,
            created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
        )
        """
    )
    print(f"   Created 'customers' table: success={result.success}")

    # Create an orders table
    result = api.connections.execute_ddl(
        project_id="demo-project",
        connection_id=lakehouse.id,
        sql="""
        CREATE TABLE orders (
            id INTEGER PRIMARY KEY,
            customer_id INTEGER,
            total DECIMAL(10,2),
            status VARCHAR DEFAULT 'pending'
        )
        """
    )
    print(f"   Created 'orders' table: success={result.success}")

    # -------------------------------------------------------------------------
    # 5. List Tables
    # -------------------------------------------------------------------------
    print("\n5. Listing tables in database...")

    result = api.connections.list_tables(
        project_id="demo-project",
        connection_id=lakehouse.id,
    )

    if result.success:
        for table in result.data:
            print(f"   - {table['table_name']}")

    # -------------------------------------------------------------------------
    # 6. Execute Mutations (Insert Data)
    # -------------------------------------------------------------------------
    print("\n6. Inserting sample data...")

    # Insert customers
    result = api.connections.execute_capability(
        project_id="demo-project",
        connection_id=lakehouse.id,
        capability="execute_mutation",
        params={
            "sql": """
            INSERT INTO customers (id, name, email) VALUES
                (1, 'Alice Smith', 'alice@example.com'),
                (2, 'Bob Johnson', 'bob@example.com'),
                (3, 'Carol Williams', 'carol@example.com')
            """
        }
    )
    print(f"   Inserted customers: success={result.success}")

    # Insert orders
    result = api.connections.execute_capability(
        project_id="demo-project",
        connection_id=lakehouse.id,
        capability="execute_mutation",
        params={
            "sql": """
            INSERT INTO orders (id, customer_id, total, status) VALUES
                (101, 1, 150.00, 'completed'),
                (102, 1, 75.50, 'pending'),
                (103, 2, 200.00, 'completed'),
                (104, 3, 99.99, 'shipped')
            """
        }
    )
    print(f"   Inserted orders: success={result.success}")

    # -------------------------------------------------------------------------
    # 7. Execute SQL Queries
    # -------------------------------------------------------------------------
    print("\n7. Querying data...")

    # Simple query
    result = api.connections.execute_sql(
        project_id="demo-project",
        connection_id=lakehouse.id,
        sql="SELECT * FROM customers ORDER BY id",
    )

    print("\n   Customers:")
    for row in result.data:
        print(f"     ID: {row['id']}, Name: {row['name']}, Email: {row['email']}")

    # Join query
    result = api.connections.execute_sql(
        project_id="demo-project",
        connection_id=lakehouse.id,
        sql="""
        SELECT c.name as customer, o.id as order_id, o.total, o.status
        FROM customers c
        JOIN orders o ON c.id = o.customer_id
        ORDER BY c.name, o.id
        """,
    )

    print("\n   Customer Orders:")
    for row in result.data:
        print(f"     {row['customer']}: Order #{row['order_id']} - ${row['total']} ({row['status']})")

    # -------------------------------------------------------------------------
    # 8. CDM Metadata Operations
    # -------------------------------------------------------------------------
    print("\n8. CDM Metadata operations...")

    # List available packs
    packs = api.cdm.list_packs()
    print(f"   Available CDM packs: {len(packs)}")

    # Register a custom entity
    custom_entity = api.cdm.register_entity(
        project_id="demo-project",
        ref="demo.custom.Product",
        schema={
            "properties": {
                "id": {"type": "integer", "primary_key": True},
                "name": {"type": "string", "nullable": False},
                "price": {"type": "decimal"},
                "category": {"type": "string"},
            }
        },
        version="1.0.0",
    )

    print(f"   Registered custom entity: {custom_entity.ref}")
    print(f"   Table name: {custom_entity.table_name}")

    # Generate DDL for the custom entity
    ddl = api.cdm.generate_ddl(custom_entity)
    print(f"\n   Generated DDL:\n{ddl}")

    # -------------------------------------------------------------------------
    # 9. Ontology Metadata Operations
    # -------------------------------------------------------------------------
    print("\n9. Ontology Metadata operations...")

    # Register an action contract
    action = api.ontology.register_action(
        ref="SendOrderConfirmation",
        version="1.0.0",
        target_object="demo.custom.Order",
        description="Send order confirmation email to customer",
        parameters={
            "order_id": "integer",
            "email_template": "string",
        },
        handler_ref="email.SendConfirmation",
        project_id="demo-project",
    )

    print(f"   Registered action: {action.ref}")
    print(f"   Target: {action.target_object}")
    print(f"   Parameters: {action.parameters}")

    # List actions
    actions = api.ontology.list_actions(project_id="demo-project")
    print(f"   Total actions in project: {len(actions)}")

    # -------------------------------------------------------------------------
    # 10. Multiple Connections
    # -------------------------------------------------------------------------
    print("\n10. Working with multiple connections...")

    # Create another connection for analytics
    analytics = api.connections.create(
        project_id="demo-project",
        connector_type="duckdb",
        name="analytics",
        config={"path": ":memory:"},
    )

    print(f"   Created second connection: {analytics.name}")

    # List all connections
    connections = api.connections.list("demo-project")
    print(f"   Total connections in project: {len(connections)}")
    for conn in connections:
        print(f"     - {conn.name} ({conn.connector_type})")

    # -------------------------------------------------------------------------
    # 11. Connection Validation
    # -------------------------------------------------------------------------
    print("\n11. Validating connections...")

    for conn in connections:
        success, error = api.connections.validate("demo-project", conn.id)
        status = "OK" if success else f"FAILED: {error}"
        print(f"   {conn.name}: {status}")

    # -------------------------------------------------------------------------
    # 12. Cleanup
    # -------------------------------------------------------------------------
    print("\n12. Cleanup...")

    api.close()
    print("   All connections closed.")

    print("\n" + "=" * 60)
    print("Example completed successfully!")
    print("=" * 60)


if __name__ == "__main__":
    main()
