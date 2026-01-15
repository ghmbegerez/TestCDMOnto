"""Tests for CDM API."""

import pytest
from unittest.mock import MagicMock, PropertyMock

from geaidataserver.api.cdm_api import CDMApi
from geaidataserver.cdm.internals import CDMPack, CDMEntity, CDMField


@pytest.fixture
def mock_repository():
    """Create mock CDM repository."""
    repo = MagicMock()
    return repo


@pytest.fixture
def cdm_api(mock_repository):
    """Create CDM API with mock repository."""
    return CDMApi(mock_repository)


@pytest.fixture
def sample_entity():
    """Create sample CDM entity."""
    return CDMEntity(
        name="Customer",
        ref="cross.retail.Customer",
        fields=[
            CDMField(name="id", type="integer", primary_key=True),
            CDMField(name="name", type="string", nullable=False),
            CDMField(name="email", type="string"),
        ],
        version="1.0.0",
    )


@pytest.fixture
def sample_pack(sample_entity):
    """Create sample CDM pack."""
    return CDMPack(
        name="cross.retail",
        version="1.0.0",
        entities=[sample_entity],
    )


class TestCDMApiPackOperations:
    """Tests for pack operations."""

    def test_list_packs(self, cdm_api, mock_repository):
        """Test listing packs."""
        mock_repository.list_packs.return_value = [
            {"name": "cross.retail", "version": "1.0.0"},
            {"name": "cross.banking", "version": "1.0.0"},
        ]

        result = cdm_api.list_packs()

        assert len(result) == 2
        assert result[0]["name"] == "cross.retail"
        mock_repository.list_packs.assert_called_once()

    def test_get_pack(self, cdm_api, mock_repository, sample_pack):
        """Test getting pack."""
        mock_repository.get_pack.return_value = sample_pack

        result = cdm_api.get_pack("cross.retail", "1.0.0")

        assert result is not None
        assert result.name == "cross.retail"
        mock_repository.get_pack.assert_called_once_with("cross.retail", "1.0.0")

    def test_get_pack_not_found(self, cdm_api, mock_repository):
        """Test getting nonexistent pack."""
        mock_repository.get_pack.return_value = None

        result = cdm_api.get_pack("nonexistent", "1.0.0")

        assert result is None

    def test_pack_exists(self, cdm_api, mock_repository):
        """Test checking pack existence."""
        mock_repository.pack_exists.return_value = True

        assert cdm_api.pack_exists("cross.retail", "1.0.0") is True
        mock_repository.pack_exists.assert_called_once_with("cross.retail", "1.0.0")

    def test_install_pack(self, cdm_api, mock_repository, sample_pack):
        """Test installing pack."""
        mock_repository.get_pack.return_value = sample_pack

        result = cdm_api.install_pack("proj-1", "cross.retail", "1.0.0")

        assert result["pack"] == "cross.retail"
        assert result["version"] == "1.0.0"
        assert result["project_id"] == "proj-1"
        assert result["status"] == "installed"
        assert "cross.retail.Customer" in result["entities"]

    def test_install_pack_not_found(self, cdm_api, mock_repository):
        """Test installing nonexistent pack."""
        mock_repository.get_pack.return_value = None

        with pytest.raises(ValueError) as exc_info:
            cdm_api.install_pack("proj-1", "nonexistent", "1.0.0")

        assert "not found" in str(exc_info.value)


class TestCDMApiEntityOperations:
    """Tests for entity operations."""

    def test_get_entity(self, cdm_api, mock_repository, sample_entity):
        """Test getting entity."""
        mock_repository.get_entity.return_value = sample_entity

        result = cdm_api.get_entity("cross.retail.Customer", "1.0.0")

        assert result is not None
        assert result.ref == "cross.retail.Customer"

    def test_get_entity_not_found(self, cdm_api, mock_repository):
        """Test getting nonexistent entity."""
        mock_repository.get_entity.return_value = None

        result = cdm_api.get_entity("nonexistent", "1.0.0")

        assert result is None

    def test_entity_exists(self, cdm_api, mock_repository):
        """Test checking entity existence."""
        mock_repository.entity_exists.return_value = True

        assert cdm_api.entity_exists("cross.retail.Customer", "1.0.0") is True

    def test_resolve_fields(self, cdm_api, mock_repository, sample_entity):
        """Test resolving entity fields."""
        mock_repository.resolve_entity_fields.return_value = sample_entity.fields

        fields = cdm_api.resolve_fields("cross.retail.Customer")

        assert len(fields) == 3
        field_names = [f.name for f in fields]
        assert "id" in field_names
        assert "name" in field_names
        assert "email" in field_names

    def test_register_entity(self, cdm_api):
        """Test registering custom entity."""
        schema = {
            "properties": {
                "id": {"type": "integer", "primary_key": True},
                "code": {"type": "string", "nullable": False},
            }
        }

        result = cdm_api.register_entity(
            project_id="proj-1",
            ref="proj.custom.Product",
            schema=schema,
            version="1.0.0",
        )

        assert result.name == "Product"
        assert result.ref == "proj.custom.Product"
        assert len(result.fields) == 2

    def test_register_entity_invalid_ref(self, cdm_api):
        """Test registering entity with invalid ref."""
        with pytest.raises(ValueError) as exc_info:
            cdm_api.register_entity(
                project_id="proj-1",
                ref="InvalidRef",  # No namespace
                schema={"properties": {}},
            )

        assert "Invalid entity ref" in str(exc_info.value)

    def test_register_entity_invalid_type(self, cdm_api):
        """Test registering entity with invalid field type."""
        schema = {
            "properties": {
                "id": {"type": "unknown_type"},  # Invalid type
            }
        }

        with pytest.raises(ValueError) as exc_info:
            cdm_api.register_entity(
                project_id="proj-1",
                ref="proj.custom.Product",
                schema=schema,
            )

        assert "Unknown field type" in str(exc_info.value)


class TestCDMApiSchemaGeneration:
    """Tests for DDL generation."""

    def test_generate_ddl(self, cdm_api, mock_repository, sample_entity):
        """Test generating DDL."""
        mock_repository.resolve_entity_fields.return_value = sample_entity.fields

        ddl = cdm_api.generate_ddl(sample_entity)

        assert "CREATE TABLE" in ddl
        assert "customer" in ddl.lower()
        assert "id" in ddl
        assert "name" in ddl
        assert "email" in ddl

    def test_generate_ddl_with_schema(self, cdm_api, mock_repository, sample_entity):
        """Test generating DDL with schema."""
        mock_repository.resolve_entity_fields.return_value = sample_entity.fields

        ddl = cdm_api.generate_ddl(sample_entity, schema="proj_123")

        assert "proj_123" in ddl

    def test_generate_ddl_for_pack(self, cdm_api, mock_repository, sample_pack, sample_entity):
        """Test generating DDL for entire pack."""
        mock_repository.get_pack.return_value = sample_pack
        mock_repository.resolve_entity_fields.return_value = sample_entity.fields

        result = cdm_api.generate_ddl_for_pack("cross.retail", "1.0.0")

        assert len(result) == 1
        table_name, ddl = result[0]
        assert table_name == "customer"
        assert "CREATE TABLE" in ddl

    def test_generate_ddl_for_pack_not_found(self, cdm_api, mock_repository):
        """Test generating DDL for nonexistent pack."""
        mock_repository.get_pack.return_value = None

        with pytest.raises(ValueError) as exc_info:
            cdm_api.generate_ddl_for_pack("nonexistent", "1.0.0")

        assert "not found" in str(exc_info.value)


class TestCDMApiCacheManagement:
    """Tests for cache management."""

    def test_clear_cache(self, cdm_api, mock_repository):
        """Test clearing cache."""
        cdm_api.clear_cache()

        mock_repository.clear_cache.assert_called_once()

    def test_invalidate_cache(self, cdm_api, mock_repository):
        """Test invalidating cache entries."""
        mock_repository.invalidate_cache.return_value = 5

        result = cdm_api.invalidate_cache("cross.*")

        assert result == 5
        mock_repository.invalidate_cache.assert_called_once_with("cross.*")
