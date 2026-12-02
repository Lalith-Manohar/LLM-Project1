"""Isolated unit tests for M03 Customer Management Pydantic v2 schemas."""

from datetime import datetime, timezone
from types import SimpleNamespace
import pytest
from pydantic import ValidationError

from app.schemas.customer import (
    CustomerCreate,
    CustomerListResponse,
    CustomerResponse,
    CustomerStatusUpdate,
    CustomerUpdate,
)


def _valid_create_payload() -> dict:
    return {
        "customer_name": "Orion Traders",
        "billing_address": "42 Industrial Estate, Phase II",
        "city": "Bengaluru",
        "postal_code": "560058",
    }


def _sample_customer_dict(**overrides) -> dict:
    now = datetime(2026, 11, 30, 10, 0, 0, tzinfo=timezone.utc)
    data = {
        "id": 1,
        "uci_customer_ref": None,
        "customer_name": "Orion Traders",
        "phone": "+91-9876543210",
        "email": "accounts@oriontraders.example",
        "billing_address": "42 Industrial Estate, Phase II",
        "shipping_address": None,
        "city": "Bengaluru",
        "state": None,
        "postal_code": "560058",
        "country": "India",
        "is_active": True,
        "selected_workspace": "store_manager",
        "action_source": "UI",
        "operator_ref": None,
        "created_at": now,
        "updated_at": now,
    }
    data.update(overrides)
    return data


class TestCustomerCreate:
    """Tests for CustomerCreate schema."""

    def test_valid_minimum_payload_defaults_country_and_optional_state(self):
        schema = CustomerCreate(**_valid_create_payload())
        assert schema.customer_name == "Orion Traders"
        assert schema.country == "India"
        assert schema.state is None
        assert schema.shipping_address is None
        assert schema.phone is None
        assert schema.email is None

    def test_valid_complete_payload_and_whitespace_normalization(self):
        payload = {
            **_valid_create_payload(),
            "customer_name": "  Orion Traders  ",
            "country": None,
            "state": "   ",
            "phone": " +91 9876543210 ",
            "email": " billing@orion.in ",
            "shipping_address": " Warehouse 7 ",
            "uci_customer_ref": " 17850 ",
        }
        schema = CustomerCreate(**payload)
        assert schema.customer_name == "Orion Traders"
        assert schema.country == "India"
        assert schema.state is None
        assert schema.phone == "+91 9876543210"
        assert schema.email == "billing@orion.in"
        assert schema.shipping_address == "Warehouse 7"
        assert schema.uci_customer_ref == "17850"

    @pytest.mark.parametrize("missing_field", ["customer_name", "billing_address", "city", "postal_code"])
    def test_missing_required_fields_rejected(self, missing_field):
        payload = _valid_create_payload()
        del payload[missing_field]
        with pytest.raises(ValidationError):
            CustomerCreate(**payload)

    @pytest.mark.parametrize("blank_field", ["customer_name", "billing_address", "city", "postal_code", "country"])
    def test_whitespace_only_required_fields_rejected(self, blank_field):
        payload = _valid_create_payload()
        payload[blank_field] = "   "
        with pytest.raises(ValidationError):
            CustomerCreate(**payload)

    @pytest.mark.parametrize("bad_email", ["not-an-email", "user@", "@domain.com", "a b@c.com"])
    def test_invalid_email_rejected(self, bad_email):
        with pytest.raises(ValidationError):
            CustomerCreate(**_valid_create_payload(), email=bad_email)

    def test_invalid_phone_rejected(self):
        with pytest.raises(ValidationError):
            CustomerCreate(**_valid_create_payload(), phone="abc")

    def test_max_length_boundaries(self):
        schema = CustomerCreate(
            customer_name="A" * 150,
            billing_address="123 Street",
            city="C" * 100,
            postal_code="P" * 20,
            country="N" * 100,
            state="S" * 100,
            uci_customer_ref="U" * 64,
        )
        assert len(schema.customer_name) == 150

        with pytest.raises(ValidationError):
            CustomerCreate(**{**_valid_create_payload(), "customer_name": "A" * 151})
        with pytest.raises(ValidationError):
            CustomerCreate(**{**_valid_create_payload(), "postal_code": "P" * 21})

    def test_unknown_and_unapproved_fields_rejected(self):
        with pytest.raises(ValidationError):
            CustomerCreate(**_valid_create_payload(), customer_type="walk_in")
        with pytest.raises(ValidationError):
            CustomerCreate(**_valid_create_payload(), customer_code="CUST-01")


class TestCustomerUpdate:
    """Tests for CustomerUpdate schema."""

    def test_partial_update_and_optional_null_fields(self):
        schema = CustomerUpdate(city="Mumbai", state=None, shipping_address="")
        assert schema.city == "Mumbai"
        assert schema.state is None
        assert schema.shipping_address is None
        assert "customer_name" not in schema.model_fields_set

    @pytest.mark.parametrize("required_field", ["customer_name", "billing_address", "city", "postal_code", "country"])
    def test_explicit_null_on_required_column_rejected(self, required_field):
        with pytest.raises(ValidationError):
            CustomerUpdate(**{required_field: None})

    def test_db_managed_and_unknown_fields_rejected(self):
        with pytest.raises(ValidationError):
            CustomerUpdate(id=99)
        with pytest.raises(ValidationError):
            CustomerUpdate(created_at=datetime.now(timezone.utc))
        with pytest.raises(ValidationError):
            CustomerUpdate(unknown_field="x")


class TestCustomerStatusUpdate:
    """Tests for CustomerStatusUpdate schema."""

    @pytest.mark.parametrize("status_val", [True, False])
    def test_valid_status_values(self, status_val):
        schema = CustomerStatusUpdate(is_active=status_val)
        assert schema.is_active is status_val

    @pytest.mark.parametrize("bad_status", ["true", 1, 0, None, "active"])
    def test_invalid_status_types_rejected(self, bad_status):
        with pytest.raises(ValidationError):
            CustomerStatusUpdate(is_active=bad_status)


class TestCustomerResponses:
    """Tests for CustomerResponse and CustomerListResponse."""

    def test_response_from_attributes_orm_like_object(self):
        orm_like = SimpleNamespace(**_sample_customer_dict())
        resp = CustomerResponse.model_validate(orm_like)
        assert resp.id == 1
        assert resp.state is None
        assert resp.country == "India"
        assert resp.is_active is True

    def test_response_ignores_extra_attributes_and_serializes_documented_fields(self):
        resp_from_dict = CustomerResponse(**_sample_customer_dict(), extra_internal_flag=True)
        assert "extra_internal_flag" not in resp_from_dict.model_dump()
        assert resp_from_dict.customer_name == "Orion Traders"

        orm_like_with_extra = SimpleNamespace(**_sample_customer_dict(), _sa_instance_state="internal")
        resp_from_orm = CustomerResponse.model_validate(orm_like_with_extra)
        assert resp_from_orm.id == 1
        assert not hasattr(resp_from_orm, "_sa_instance_state")

    def test_list_response_empty_and_populated(self):
        empty = CustomerListResponse(items=[], total=0, page=1, page_size=25, total_pages=0)
        assert empty.items == []
        assert empty.total_pages == 0

        item = CustomerResponse(**_sample_customer_dict())
        populated = CustomerListResponse(items=[item], total=1, page=1, page_size=25, total_pages=1)
        assert len(populated.items) == 1
        assert populated.items[0].customer_name == "Orion Traders"

    def test_list_response_invalid_pagination_rejected(self):
        with pytest.raises(ValidationError):
            CustomerListResponse(items=[], total=-1, page=1, page_size=25, total_pages=0)
        with pytest.raises(ValidationError):
            CustomerListResponse(items=[], total=0, page=0, page_size=25, total_pages=0)
        with pytest.raises(ValidationError):
            CustomerListResponse(items=[], total=0, page=1, page_size=101, total_pages=0)
