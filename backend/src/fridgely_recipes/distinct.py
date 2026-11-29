"""Remove presentation-only duplicates after every candidate passed validation."""
from decimal import Decimal
import re
from .dish_contract import words


def distinct_recipes(recipes):
    result,seen=[],set()
    for recipe in recipes:
        amounts=[]
        for name,amount in zip(recipe.ingredients,recipe.ingredientAmounts):
            number,unit=amount.split()
            factor=1000 if unit in {'kg','L'} else 1
            dimension={'kg':'g','L':'ml'}.get(unit,unit)
            dose=Decimal(number)*factor/recipe.servings
            amounts.append((words(name),dimension,dose.normalize()))
        # Durations and temperatures distinguish preparation, even with equal doses.
        steps=tuple((words(step),tuple(re.findall(r'\d+(?:[.,]\d+)?',step))) for step in recipe.steps)
        signature=(tuple(sorted(amounts)),steps)
        if signature not in seen:
            seen.add(signature);result.append(recipe)
    return result
