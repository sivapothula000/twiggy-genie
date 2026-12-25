from fastapi import HTTPException, status


def validate_dish_for_user(dish, user_profile):
    allergens = dish.allergens
    if allergens is None:
        raise HTTPException(status_code=400, detail=f"Dish {dish.id} has missing allergen information")

    diet = (user_profile.diet or "").lower()
    veg_type = (dish.veg_type or "").lower()
    if diet == "veg" and veg_type != "veg":
        raise HTTPException(status_code=400, detail=f"Dish {dish.id} is incompatible with vegetarian diet")
    if diet == "eggetarian" and veg_type not in ("veg", "egg"):
        raise HTTPException(status_code=400, detail=f"Dish {dish.id} is incompatible with eggetarian diet")
    if diet == "jain" and not dish.jain_friendly:
        raise HTTPException(status_code=400, detail=f"Dish {dish.id} is not explicitly Jain-friendly")

    user_allergens = {str(a).strip().lower() for a in (user_profile.allergens or [])}
    dish_allergens = {str(a).strip().lower() for a in allergens}
    if user_allergens and not dish_allergens:
        raise HTTPException(status_code=400, detail=f"Dish {dish.id} allergen information is missing or unknown")
    conflicts = sorted(user_allergens & dish_allergens)
    if conflicts:
        raise HTTPException(status_code=400, detail=f"Dish {dish.id} contains user allergens: {', '.join(conflicts)}")
