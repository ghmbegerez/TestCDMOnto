"""Tests for Ontology API."""

import pytest
from unittest.mock import MagicMock

from geaidataserver.api.ontology_api import OntologyApi
from geaidataserver.ontology.internals import (
    OntologyPack,
    ObjectType,
    RelationshipType,
    ActionContract,
)


@pytest.fixture
def mock_repository():
    """Create mock Ontology repository."""
    repo = MagicMock()
    return repo


@pytest.fixture
def ontology_api(mock_repository):
    """Create Ontology API with mock repository."""
    return OntologyApi(mock_repository)


@pytest.fixture
def sample_object_type():
    """Create sample object type."""
    return ObjectType(
        ref="cross.retail.Customer",
        backed_by_cdm="cross.retail.Customer",
        version="1.0.0",
        description="Customer object type",
    )


@pytest.fixture
def sample_relationship_type():
    """Create sample relationship type."""
    return RelationshipType(
        ref="CustomerPlacedOrder",
        from_object="cross.retail.Customer",
        to_object="cross.retail.Order",
        cardinality="ONE_TO_MANY",
        version="1.0.0",
        derived_by={
            "type": "KEY_MATCH",
            "query": "SELECT o.* FROM orders o WHERE o.customer_id = ?",
        },
    )


@pytest.fixture
def sample_pack(sample_object_type, sample_relationship_type):
    """Create sample ontology pack."""
    return OntologyPack(
        name="cross.retail",
        version="1.0.0",
        object_types=[sample_object_type],
        relationship_types=[sample_relationship_type],
    )


class TestOntologyApiPackOperations:
    """Tests for pack operations."""

    def test_list_packs(self, ontology_api, mock_repository):
        """Test listing packs."""
        mock_repository.list_packs.return_value = [
            {"name": "cross.retail", "version": "1.0.0"},
        ]

        result = ontology_api.list_packs()

        assert len(result) == 1
        mock_repository.list_packs.assert_called_once()

    def test_get_pack(self, ontology_api, mock_repository, sample_pack):
        """Test getting pack."""
        mock_repository.get_pack.return_value = sample_pack

        result = ontology_api.get_pack("cross.retail", "1.0.0")

        assert result is not None
        assert result.name == "cross.retail"

    def test_install_pack(self, ontology_api, mock_repository, sample_pack):
        """Test installing pack."""
        mock_repository.get_pack.return_value = sample_pack

        result = ontology_api.install_pack("proj-1", "cross.retail", "1.0.0")

        assert result["pack"] == "cross.retail"
        assert result["status"] == "installed"
        mock_repository.save_pack.assert_called_once_with(sample_pack)

    def test_install_pack_not_found(self, ontology_api, mock_repository):
        """Test installing nonexistent pack."""
        mock_repository.get_pack.return_value = None

        with pytest.raises(ValueError) as exc_info:
            ontology_api.install_pack("proj-1", "nonexistent", "1.0.0")

        assert "not found" in str(exc_info.value)


class TestOntologyApiObjectTypeOperations:
    """Tests for object type operations."""

    def test_get_object_type(self, ontology_api, mock_repository, sample_object_type):
        """Test getting object type."""
        mock_repository.get_object_type.return_value = sample_object_type

        result = ontology_api.get_object_type("cross.retail.Customer", "1.0.0")

        assert result is not None
        assert result.ref == "cross.retail.Customer"

    def test_get_object_type_not_found(self, ontology_api, mock_repository):
        """Test getting nonexistent object type."""
        mock_repository.get_object_type.return_value = None

        result = ontology_api.get_object_type("nonexistent", "1.0.0")

        assert result is None

    def test_list_object_types(self, ontology_api, mock_repository, sample_object_type):
        """Test listing object types."""
        mock_repository.list_object_types.return_value = [sample_object_type]

        result = ontology_api.list_object_types("cross.retail", "1.0.0")

        assert len(result) == 1
        assert result[0].ref == "cross.retail.Customer"


class TestOntologyApiRelationshipTypeOperations:
    """Tests for relationship type operations."""

    def test_get_relationship_type(self, ontology_api, mock_repository, sample_relationship_type):
        """Test getting relationship type."""
        mock_repository.get_relationship_type.return_value = sample_relationship_type

        result = ontology_api.get_relationship_type("CustomerPlacedOrder", "1.0.0")

        assert result is not None
        assert result.ref == "CustomerPlacedOrder"

    def test_get_relationship_type_not_found(self, ontology_api, mock_repository):
        """Test getting nonexistent relationship type."""
        mock_repository.get_relationship_type.return_value = None

        result = ontology_api.get_relationship_type("nonexistent", "1.0.0")

        assert result is None

    def test_list_relationship_types(self, ontology_api, mock_repository, sample_relationship_type):
        """Test listing relationship types."""
        mock_repository.list_relationship_types.return_value = [sample_relationship_type]

        result = ontology_api.list_relationship_types("cross.retail", "1.0.0")

        assert len(result) == 1


class TestOntologyApiTraversalQueryGeneration:
    """Tests for traversal query generation."""

    def test_generate_traversal_query(self, ontology_api, mock_repository, sample_relationship_type):
        """Test generating traversal query."""
        mock_repository.get_relationship_type.return_value = sample_relationship_type

        result = ontology_api.generate_traversal_query(
            "CustomerPlacedOrder", "1.0.0", direction="outgoing"
        )

        assert result is not None
        assert result["relationship"] == "CustomerPlacedOrder"
        assert result["direction"] == "outgoing"
        assert result["from_type"] == "cross.retail.Customer"
        assert result["to_type"] == "cross.retail.Order"
        assert "query" in result

    def test_generate_traversal_query_not_found(self, ontology_api, mock_repository):
        """Test generating query for nonexistent relationship."""
        mock_repository.get_relationship_type.return_value = None

        result = ontology_api.generate_traversal_query(
            "nonexistent", "1.0.0", direction="outgoing"
        )

        assert result is None


class TestOntologyApiActionOperations:
    """Tests for action operations."""

    def test_register_action(self, ontology_api, mock_repository):
        """Test registering action."""
        result = ontology_api.register_action(
            ref="SendOrderConfirmation",
            version="1.0.0",
            target_object="cross.retail.Order",
            description="Send order confirmation email",
            parameters={"order_id": "string", "email": "string"},
            handler_ref="email.SendConfirmation",
        )

        assert result.ref == "SendOrderConfirmation"
        assert result.target_object == "cross.retail.Order"
        mock_repository.save_action.assert_called_once()

    def test_register_action_with_project(self, ontology_api, mock_repository):
        """Test registering project-scoped action."""
        result = ontology_api.register_action(
            ref="CustomAction",
            version="1.0.0",
            target_object="proj.custom.Entity",
            description="Custom action",
            parameters={"id": "integer"},
            handler_ref="proj.CustomHandler",
            project_id="proj-1",
        )

        assert result.project_id == "proj-1"

    def test_register_action_invalid_ref(self, ontology_api):
        """Test registering action with invalid ref."""
        with pytest.raises(ValueError):
            ontology_api.register_action(
                ref="",  # Invalid
                version="1.0.0",
                target_object="test",
                description="test",
                parameters={},
                handler_ref="test",
            )

    def test_register_action_invalid_param_type(self, ontology_api):
        """Test registering action with invalid parameter type."""
        with pytest.raises(ValueError) as exc_info:
            ontology_api.register_action(
                ref="TestAction",
                version="1.0.0",
                target_object="test",
                description="test",
                parameters={"param": "invalid_type"},
                handler_ref="test",
            )

        assert "Invalid parameter type" in str(exc_info.value)

    def test_get_action(self, ontology_api, mock_repository):
        """Test getting action."""
        action = ActionContract(
            id="action-1",
            ref="TestAction",
            version="1.0.0",
            target_object="test",
            description="test",
            parameters={},
            handler_ref="test",
        )
        mock_repository.get_action.return_value = action

        result = ontology_api.get_action("action-1")

        assert result is not None
        assert result.ref == "TestAction"

    def test_list_actions(self, ontology_api, mock_repository):
        """Test listing actions."""
        actions = [
            ActionContract(
                id="action-1",
                ref="Action1",
                version="1.0.0",
                target_object="test",
                description="test",
                parameters={},
                handler_ref="test",
            ),
        ]
        mock_repository.list_actions.return_value = actions

        result = ontology_api.list_actions()

        assert len(result) == 1


class TestOntologyApiCacheManagement:
    """Tests for cache management."""

    def test_clear_cache(self, ontology_api, mock_repository):
        """Test clearing cache."""
        ontology_api.clear_cache()

        mock_repository.clear_cache.assert_called_once()

    def test_invalidate_cache(self, ontology_api, mock_repository):
        """Test invalidating cache entries."""
        mock_repository.invalidate_cache.return_value = 3

        result = ontology_api.invalidate_cache("cross.*")

        assert result == 3
