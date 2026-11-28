"""A complete named vegetable side must not look like an omitted bake ingredient."""
import pytest
from fridgely_recipes.service import RecipeError, validate_batch


@pytest.mark.parametrize('vegetable,instruction,usable',[
    ('tomato','Serve the egg bake with sliced tomato.',True),
    ('tomatoes','Serve hot with sliced tomatoes.',True),
    ('onion','Do not serve the onion.',False),
    ('tomato','Serve without the tomato.',False),
    ('tomato','Serve the egg bake without tomato.',False),
])
def test_explicit_named_side_and_its_omission_are_distinguished(vegetable,instruction,usable):
    candidate={'title':'Egg bake','ingredients':['egg',vegetable],
        'ingredientAmounts':['2 pcs','1 pcs'],'steps':['Whisk eggs.','Bake for 20 minutes.',instruction],
        'cookingMinutes':30,'caloriesPerServing':200,'servings':1}
    if not usable:
        with pytest.raises(RecipeError):validate_batch([candidate],())
    else:
        result,=validate_batch([candidate],())
        assert result.steps==candidate['steps']
        assert result.ingredients==candidate['ingredients']
