from pathlib import Path
import json

import pytest

from fridgely_recipes.service import RecipeError, validate_batch


def candidate(name, steps):
    return {
        'title': name,
        'ingredients': ['fish', 'salt', 'oil'],
        'ingredientAmounts': ['200 g', '2 g', '5 ml'],
        'steps': steps,
        'cookingMinutes': 20,
        'caloriesPerServing': 150,
        'servings': 2,
    }


@pytest.mark.parametrize('setup', ['Now preheat the grill.', 'Coat the grill with the oil.'])
def test_grill_setup_is_not_fish_cooking(setup):
    bad = candidate('Incomplete fish', [setup, 'Season the fish with the salt.', 'Serve.'])
    good = candidate('Explicit grilled fish', ['Grill the fish.', 'Serve.'])
    good_names = [item.title for item in validate_batch([bad, good], (), curate=True)]
    assert good_names == ['Explicit grilled fish']


def test_accented_saute_is_a_cooking_action():
    item = candidate('Fish saute', ['Sauté the fish in the oil.', 'Serve.'])
    recipe, = validate_batch([item], (), curate=True)
    assert item['steps'][0] in recipe.steps


def test_original_observed_bad_and_usable_samples():
    samples = json.loads(Path(__file__).with_name('fixtures').joinpath('live-preparation-6ba6abc.json').read_text())
    for item in samples['bad'].values():
        with pytest.raises(RecipeError):
            validate_batch([item], ())
    for item in samples['valid'].values():
        assert validate_batch([item], ())[0].title == item['title']
