from pydantic import BaseModel, Field


class ToolErrorResult(BaseModel):
    error: str


class RestaurantResult(BaseModel):
    id: str
    name: str
    cuisine: str | None = None
    rating: float | None = None
    is_open: bool
    price_band: int | None = None
    representative_eta_minutes: int | None = None
    eta_type: str


class DishResult(BaseModel):
    id: str
    name: str
    restaurant_id: str
    veg_type: str | None = None
    jain_friendly: bool
    spice_level: int | None = None
    allergens: list[str]
    price: float
    prep_minutes: int | None = None
    rating: float | None = None


class SearchRestaurantsOutput(BaseModel):
    restaurants: list[RestaurantResult]


class MenuOutput(BaseModel):
    dishes: list[DishResult]


class CartOutput(BaseModel):
    items: list[dict]
    subtotal: float
    total: float
