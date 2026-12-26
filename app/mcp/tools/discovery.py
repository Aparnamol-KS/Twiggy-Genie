"""Restaurant search and menu retrieval MCP tools."""

from typing import Annotated

from mcp.server import MCPServer
from pydantic import BaseModel, Field
from app.db.models import Restaurant
from app.db.session import SessionLocal
from app.mcp.auth import get_current_mcp_user_id
from app.services.discovery import get_restaurant_menu_records, search_restaurant_records


class RestaurantResult(BaseModel):
    id: str
    name: str
    city: str
    cuisine: str
    description: str
    latitude: float
    longitude: float
    rating: float
    open_hours: str
    is_open: bool
    price_band: int


class RestaurantSearchResult(BaseModel):
    success: bool
    restaurants: list[RestaurantResult]


class MenuDishResult(BaseModel):
    id: str
    name: str
    price: float
    veg_type: str
    jain_friendly: bool
    spice_level: int
    allergens: list[str]
    prep_minutes: int
    rating: float


class MenuResult(BaseModel):
    success: bool
    error: str | None = None
    restaurant: RestaurantResult | None = None
    dishes: list[MenuDishResult] = Field(default_factory=list)


def _restaurant_result(restaurant: Restaurant) -> RestaurantResult:
    return RestaurantResult(
        id=restaurant.id,
        name=restaurant.name,
        city=restaurant.city,
        cuisine=restaurant.cuisine,
        description=restaurant.description,
        latitude=float(restaurant.latitude),
        longitude=float(restaurant.longitude),
        rating=float(restaurant.rating),
        open_hours=restaurant.open_hours,
        is_open=restaurant.is_open,
        price_band=restaurant.price_band,
    )


def register_discovery_tools(server: MCPServer) -> None:
    """Register the restaurant discovery tools on a fresh MCP server."""

    @server.tool(
        name="search_restaurants",
        description="Find restaurant options when the user needs discovery or the requested restaurant is not already known. Combine name, city, cuisine, availability, price, and rating filters. Use the returned restaurant IDs with get_menu; do not repeat a search when current results already answer the request.",
        structured_output=True,
    )
    def search_restaurants(
        name: Annotated[str | None, Field(min_length=1, max_length=200)] = None,
        city: Annotated[str | None, Field(min_length=1, max_length=100)] = None,
        cuisine: Annotated[str | None, Field(min_length=1, max_length=100)] = None,
        is_open: bool | None = None,
        price_band: Annotated[int | None, Field(ge=1, le=4)] = None,
        min_rating: Annotated[float | None, Field(ge=0, le=5)] = None,
        limit: Annotated[int, Field(ge=1, le=100)] = 50,
        offset: Annotated[int, Field(ge=0)] = 0,
    ) -> RestaurantSearchResult:
        """Find restaurants. Filters can be combined; results are ordered by restaurant ID."""
        get_current_mcp_user_id()
        with SessionLocal() as session:
            restaurants = search_restaurant_records(
                session,
                name=name,
                city=city,
                cuisine=cuisine,
                is_open=is_open,
                price_band=price_band,
                min_rating=min_rating,
                limit=limit,
                offset=offset,
            )
            return RestaurantSearchResult(
                success=True,
                restaurants=[_restaurant_result(restaurant) for restaurant in restaurants],
            )

    @server.tool(
        name="get_menu",
        description="Retrieve a restaurant's dishes by the actual R### restaurant ID returned by search_restaurants or already present in current conversation context. Inspect this menu before choosing a dish; it includes dish IDs, prices, dietary flags, and allergens. Reuse current menu results instead of fetching the same menu again.",
        structured_output=True,
    )
    def get_menu(
        restaurant_id: Annotated[str, Field(pattern=r"^R\d{3}$")],
    ) -> MenuResult:
        """Return dish prices, dietary flags, allergens, spice, preparation time, and ratings."""
        get_current_mcp_user_id()
        with SessionLocal() as session:
            restaurant, dishes = get_restaurant_menu_records(session, restaurant_id)
            if restaurant is None:
                return MenuResult(success=False, error="Restaurant not found")
            return MenuResult(
                success=True,
                restaurant=_restaurant_result(restaurant),
                dishes=[
                    MenuDishResult(
                        id=dish.id,
                        name=dish.name,
                        price=float(dish.price),
                        veg_type=dish.veg_type,
                        jain_friendly=dish.jain_friendly,
                        spice_level=dish.spice_level,
                        allergens=dish.allergens,
                        prep_minutes=dish.prep_minutes,
                        rating=float(dish.rating),
                    )
                    for dish in dishes
                ],
            )
