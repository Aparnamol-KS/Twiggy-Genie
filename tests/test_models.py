import uuid
from decimal import Decimal

import pytest
from sqlalchemy.exc import IntegrityError
from sqlalchemy import create_engine, inspect
from sqlalchemy.orm import Session

from app.db.models import Base, Cart, CartItem, Conversation, ConversationMessage, Diet, Dish, Restaurant, User


def test_all_model_tables_are_registered() -> None:
    assert set(Base.metadata.tables) == {
        "users",
        "restaurants",
        "dishes",
        "carts",
        "cart_items",
        "conversations",
        "conversation_messages",
        "orders",
        "order_items",
        "order_confirmations",
    }


def test_challenge_user_fields_and_checks_match_contract() -> None:
    users = Base.metadata.tables["users"]
    assert users.c.name.nullable
    assert users.c.email.nullable
    assert users.c.address.nullable
    assert not users.c.diet.nullable
    assert not users.c.allergens.nullable
    assert not users.c.city.nullable
    assert any(index.unique and "email" in index.columns for index in users.indexes)

    expected_checks = {
        "dishes": {
            "ck_dishes_price_nonnegative",
            "ck_dishes_spice_level_range",
            "ck_dishes_veg_type",
            "ck_dishes_rating_range",
        },
        "restaurants": {"ck_restaurants_price_band_range", "ck_restaurants_rating_range"},
        "cart_items": {"ck_cart_items_quantity_positive"},
        "order_items": {"ck_order_items_quantity_positive"},
    }
    for table_name, constraint_names in expected_checks.items():
        actual_names = {constraint.name for constraint in Base.metadata.tables[table_name].constraints}
        assert constraint_names <= actual_names


def test_models_create_and_relationships_work_with_sqlite() -> None:
    engine = create_engine("sqlite+pysqlite:///:memory:")
    Base.metadata.create_all(engine)

    with Session(engine) as session:
        user = User(
            name="Test User",
            email="test@example.com",
            diet=Diet.JAIN,
            allergens=["peanut"],
            city="Pune",
            address="Test address",
            default_budget=Decimal("500.00"),
        )
        restaurant = Restaurant(
            id="R001",
            name="Test Restaurant",
            city="Pune",
            cuisine="Indian",
            description="Test",
            latitude=Decimal("18.520000"),
            longitude=Decimal("73.850000"),
            rating=Decimal("4.5"),
            open_hours="10:00-22:00",
            is_open=True,
            price_band=2,
        )
        dish = Dish(
            id="D0001",
            restaurant=restaurant,
            name="Test Dish",
            veg_type="veg",
            jain_friendly=True,
            spice_level=1,
            allergens=[],
            price=Decimal("100.00"),
            prep_minutes=10,
            rating=Decimal("4.2"),
        )
        cart = Cart(user=user, items=[CartItem(dish=dish, quantity=2, unit_price=Decimal("100.00"))])
        conversation = Conversation(
            user=user,
            messages=[
                ConversationMessage(sequence=1, role="assistant", content="", tool_calls=[{"id": "call_1"}]),
                ConversationMessage(
                    sequence=2,
                    role="tool",
                    content='{"ok":true}',
                    tool_call_id="call_1",
                    tool_name="view_cart",
                    tool_result_metadata={"source": "mcp"},
                ),
            ],
        )
        session.add_all([user, restaurant, cart, conversation])
        session.commit()

        assert user.id is not None
        assert isinstance(user.id, uuid.UUID)
        assert cart.items[0].dish.id == "D0001"
        assert isinstance(conversation.id, uuid.UUID)
        assert conversation.messages[0].tool_calls == [{"id": "call_1"}]
        assert conversation.messages[1].tool_call_id == "call_1"
        assert conversation.messages[1].tool_result_metadata == {"source": "mcp"}
        assert inspect(engine).get_table_names() == sorted(Base.metadata.tables)

        session.add(ConversationMessage(conversation=conversation, sequence=1, role="user", content="duplicate"))
        with pytest.raises(IntegrityError):
            session.commit()

    engine.dispose()


def test_user_can_be_created_without_optional_identity_fields() -> None:
    engine = create_engine("sqlite+pysqlite:///:memory:")
    Base.metadata.create_all(engine)

    with Session(engine) as session:
        user = User(diet=Diet.VEG, allergens=[], city="Pune")
        session.add(user)
        session.commit()

        assert user.id is not None
        assert user.name is None
        assert user.email is None
        assert user.address is None

    engine.dispose()


@pytest.mark.parametrize(
    ("spice_level", "is_valid"),
    [(-1, False), (0, True), (5, True), (6, False)],
)
def test_dish_spice_level_range(spice_level: int, is_valid: bool) -> None:
    engine = create_engine("sqlite+pysqlite:///:memory:")
    Base.metadata.create_all(engine)

    with Session(engine) as session:
        restaurant = Restaurant(
            id="R001",
            name="Test Restaurant",
            city="Pune",
            cuisine="Indian",
            description="Test",
            latitude=Decimal("18.520000"),
            longitude=Decimal("73.850000"),
            rating=Decimal("4.5"),
            open_hours="10:00-22:00",
            is_open=True,
            price_band=2,
        )
        dish = Dish(
            id="D0001",
            restaurant=restaurant,
            name="Test Dish",
            veg_type="veg",
            jain_friendly=True,
            spice_level=spice_level,
            allergens=[],
            price=Decimal("100.00"),
            prep_minutes=10,
            rating=Decimal("4.2"),
        )
        session.add(dish)

        if is_valid:
            session.commit()
            assert dish.spice_level == spice_level
        else:
            with pytest.raises(IntegrityError):
                session.commit()

    engine.dispose()


def test_zero_spice_level_is_documented_as_unrated() -> None:
    spice_level = Base.metadata.tables["dishes"].c.spice_level

    assert spice_level.comment is not None
    assert "unrated or unspecified" in spice_level.comment
    assert "exclude it from confirmed spice-level filtering" in spice_level.comment
