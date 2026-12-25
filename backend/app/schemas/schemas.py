from pydantic import BaseModel, EmailStr, Field


class ProfileUpdate(BaseModel):
    name: str | None = Field(default=None, min_length=1, max_length=255)
    delivery_address: str | None = None
    delivery_latitude: float | None = Field(default=None, ge=-90, le=90)
    delivery_longitude: float | None = Field(default=None, ge=-180, le=180)
    diet: str | None = Field(default=None, pattern="^(veg|nonveg|jain|eggetarian)$")
    allergens: list[str] = Field(default_factory=list)
    default_budget: float | None = Field(default=None, ge=0)
    city: str | None = None


class SignupRequest(BaseModel):
    name: str = Field(min_length=1, max_length=255)
    email: EmailStr
    password: str = Field(min_length=8, max_length=128)


class LoginRequest(BaseModel):
    email: EmailStr
    password: str


class TokenResponse(BaseModel):
    token: str


class EvalTokenRequest(BaseModel):
    diet: str = Field(pattern="^(veg|nonveg|jain|eggetarian)$")
    allergens: list[str] = Field(default_factory=list)
    city: str = Field(min_length=1)
    budget: float = Field(gt=0)


class ProfileResponse(BaseModel):
    name: str
    email: str
    delivery_address: str | None = None
    delivery_latitude: float | None = None
    delivery_longitude: float | None = None
    diet: str | None = None
    allergens: list[str] = Field(default_factory=list)
    default_budget: float | None = None
    city: str | None = None
