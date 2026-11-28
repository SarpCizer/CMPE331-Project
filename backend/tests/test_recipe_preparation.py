"""Real 6ba6abc recipe-content regressions; no live provider/food-safety certification."""
import json
from pathlib import Path

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import func, select

from fridgely_recipes.service import RecipeError, validate_batch
from fridgely_recipes.storage import Recipe
from test_cloudflare_recipe_provider import RECIPE, cloudflare_host, cloudflare_result, sign_in

SAMPLES = json.loads((Path(__file__).parent/'fixtures/live-preparation-6ba6abc.json').read_text())


@pytest.mark.parametrize('name', list(SAMPLES['bad']))
def test_actual_incomplete_preparation_is_not_presented_as_a_complete_recipe(name):
    with pytest.raises(RecipeError) as failure:
        validate_batch([SAMPLES['bad'][name]], ())
    assert failure.value.status == 502


def test_curation_retains_every_complete_choice_without_inventing_salt_or_a_cooking_step():
    good = [{**RECIPE, 'title': f'Complete rice choice {i}'} for i in range(9)]
    result = validate_batch([*good, *SAMPLES['bad'].values()], (), curate=True)
    assert [r.title for r in result] == [r['title'] for r in good]
    for recipe in result:
        assert recipe.ingredients == RECIPE['ingredients']
        assert recipe.ingredientAmounts == RECIPE['ingredientAmounts']
        assert recipe.steps == RECIPE['steps']


def test_all_incomplete_preparations_fail_without_storing_or_changing_stock(cloudflare_host):
    cloudflare_host.respond = lambda: cloudflare_result({'recipes': list(SAMPLES['bad'].values())})
    app = cloudflare_host.new_app()
    with TestClient(app) as client:
        headers = sign_in(client)
        stock = client.get('/api/inventory', headers=headers).json()
        response = client.post('/api/recipes/generate', headers=headers, json={})
        assert response.status_code == 502
        assert client.get('/api/inventory', headers=headers).json() == stock
        assert client.get('/api/history', headers=headers).json() == []
        with app.state.sessions() as session:
            assert session.scalar(select(func.count()).select_from(Recipe)) == 0


@pytest.mark.parametrize('name', list(SAMPLES['valid']))
def test_actual_explicit_cooking_and_cut_preparation_remain_usable(name):
    candidate = SAMPLES['valid'][name]
    recipe, = validate_batch([candidate], ())
    assert recipe.ingredients == candidate['ingredients']
    assert recipe.ingredientAmounts == candidate['ingredientAmounts']
    assert all(step in recipe.steps for step in candidate['steps'])


def test_heating_only_one_of_two_raw_proteins_is_not_enough():
    candidate = {**RECIPE, 'ingredients': ['chicken','fish','salt'],
        'ingredientAmounts': ['200 g','1 pcs','2 g'],
        'steps': ['Grill the chicken for 20 minutes.', 'Season the fish.', 'Serve.']}
    with pytest.raises(RecipeError):
        validate_batch([candidate], ())


def test_generic_bake_step_after_placing_fish_remains_a_valid_preparation():
    candidate = {**RECIPE, 'ingredients': ['fish','salt'], 'ingredientAmounts': ['1 pcs','2 g'],
        'steps': ['Place the fish in a baking dish.','Bake for 20 minutes.','Serve.']}
    recipe, = validate_batch([candidate], ())
    assert all(step in recipe.steps for step in candidate['steps'])
    assert any('thermometer' in step for step in recipe.steps)


def test_cutting_a_different_ingredient_does_not_prepare_the_potatoes():
    candidate = {**RECIPE, 'ingredients': ['potatoes','tomatoes'], 'ingredientAmounts': ['200 g','100 g'],
        'cookingMinutes': 12, 'steps': ['Slice the tomatoes.', 'Bake the potatoes for 10 minutes.', 'Serve together.']}
    with pytest.raises(RecipeError):
        validate_batch([candidate], ())


@pytest.mark.parametrize('steps', [
    ['Slice the potatoes thinly.','Bake for 10 minutes.'],
    ['Microwave the potatoes until tender.','Let stand for 2 minutes.'],
])
def test_explicit_fast_potato_preparation_is_not_discarded(steps):
    candidate = {**RECIPE, 'ingredients': ['potatoes'], 'ingredientAmounts': ['200 g'],
        'cookingMinutes': 15, 'steps': steps}
    recipe, = validate_batch([candidate], ())
    assert recipe.steps == steps


def test_raw_stock_cannot_be_relabelled_precooked_in_a_step_to_hide_preparation_time():
    candidate = {**RECIPE, 'ingredients': ['potatoes'], 'ingredientAmounts': ['200 g'],
        'cookingMinutes': 12, 'steps': ['Use cooked potatoes.','Bake for 10 minutes.']}
    with pytest.raises(RecipeError):
        validate_batch([candidate], ())


@pytest.mark.parametrize('ingredient', ['cooked chicken','canned fish'])
def test_explicit_ready_to_eat_protein_does_not_need_an_invented_heating_step(ingredient):
    candidate = {**RECIPE, 'ingredients': [ingredient,'tomato'], 'ingredientAmounts': ['100 g','1 pcs'],
        'steps': ['Slice the tomato.','Combine ingredients and serve chilled.']}
    recipe, = validate_batch([candidate], ())
    assert recipe.steps == candidate['steps']


def test_temperature_check_or_a_negated_cooking_instruction_is_not_a_heating_step():
    candidate = {**RECIPE, 'ingredients': ['fish'], 'ingredientAmounts': ['1 pcs'],
        'steps': ['Never cook the fish.','Check 63 C with a thermometer.','Serve.']}
    with pytest.raises(RecipeError):
        validate_batch([candidate], ())


def test_preheating_an_empty_grill_is_not_cooking_the_fish():
    candidate = {**RECIPE, 'ingredients': ['fish'], 'ingredientAmounts': ['1 pcs'],
        'steps': ['Preheat the grill.','Season the fish.','Check 63 C with a thermometer.','Serve.']}
    with pytest.raises(RecipeError):
        validate_batch([candidate], ())


@pytest.mark.parametrize('instruction', [
    'Serve without salt.',
    'Do not add salt.',
    'No salt is needed.',
    'Skip the pepper.',
    'Serve without salt and pepper.',
    'Bake without adding black pepper.',
])
def test_explicit_seasoning_omissions_preserve_complete_recipes(instruction):
    candidate = {**RECIPE, 'ingredients': ['fish'], 'ingredientAmounts': ['200 g'],
        'steps': ['Place the fish in a baking dish.', 'Bake for 20 minutes.', instruction]}
    recipe, = validate_batch([candidate], (), curate=True)
    assert recipe.ingredients == candidate['ingredients']
    assert recipe.ingredientAmounts == candidate['ingredientAmounts']
    assert all(step in recipe.steps for step in candidate['steps'])


@pytest.mark.parametrize('instruction', [
    'Serve without salt; add pepper.',
    'Do not add salt, but season with pepper.',
    'Serve without salt and season with pepper.',
    'Do not forget to add salt.',
])
def test_an_omission_does_not_hide_a_separate_required_unlisted_seasoning(instruction):
    candidate = {**RECIPE, 'ingredients': ['fish'], 'ingredientAmounts': ['200 g'],
        'steps': ['Bake the fish for 20 minutes.', instruction]}
    with pytest.raises(RecipeError):
        validate_batch([candidate], (), curate=True)


@pytest.mark.parametrize('first_food,other_food', [('chicken','fish'),('potatoes','fish')])
def test_generic_baking_only_applies_to_the_food_previously_placed(first_food,other_food):
    candidate = {**RECIPE, 'ingredients': [first_food,other_food,'salt'],
        'ingredientAmounts': ['200 g','200 g','2 g'],
        'steps': [f'Place the {first_food} in a baking dish.', 'Bake for 20 minutes.',
                  f'Season the {other_food} with salt.', 'Serve.']}
    with pytest.raises(RecipeError):
        validate_batch([candidate], (), curate=True)


def test_a_shared_generic_cooking_step_can_apply_to_both_named_proteins():
    candidate = {**RECIPE, 'ingredients': ['chicken','fish','salt'],
        'ingredientAmounts': ['200 g','200 g','2 g'],
        'steps': ['Place the chicken and fish in a baking dish.', 'Season with salt.',
                  'Bake for 25 minutes.', 'Serve.']}
    recipe, = validate_batch([candidate], (), curate=True)
    assert all(step in recipe.steps for step in candidate['steps'])


@pytest.mark.parametrize('instruction,omitted', [
    ("Don't add salt.",True),
    ("Salt isn't needed.",True),
    ("Don't forget to add salt.",False),
    ("Salt isn't optional.",False),
])
def test_contracted_omissions_and_positive_controls(instruction,omitted):
    candidate = {**RECIPE, 'ingredients': ['fish'], 'ingredientAmounts': ['200 g'],
        'steps': ['Bake the fish for 20 minutes.', instruction]}
    if omitted:
        recipe, = validate_batch([candidate], (), curate=True)
        assert instruction in recipe.steps
    else:
        with pytest.raises(RecipeError):validate_batch([candidate], (), curate=True)


@pytest.mark.parametrize('curate',[False,True])
@pytest.mark.parametrize('instruction,usable',[
    ('Now preheat the grill.',False),
    ('First preheat the grill.',False),
    ('Please preheat the grill.',False),
    ('Now preheat the oven to bake the fish.',False),
    ('Coat the grill with the oil.',False),
    ('Wipe your microwave with the oil.',False),
    ('Place the fish on the grill.',False),
    ('Place the fish on grill.',False),
    ('Sauté the fish in the oil.',True),
    ('Saute the fish in the oil.',True),
    ('SAUTÉ the fish in the oil.',True),
    ('Saute\u0301 the fish in the oil.',True),
    ('Now grill the fish for 20 minutes.',True),
    ('Use a grill to grill the fish for 20 minutes.',True),
    ('Preheat the grill and gently cook the fish for 20 minutes.',True),
    ('Grill the fish for 20 minutes and preheat the oven.',True),
])
def test_equipment_setup_and_accents_do_not_replace_or_hide_actual_cooking(instruction,usable,curate):
    candidate={**RECIPE,'title':'Fish preparation review','ingredients':['fish','olive oil'],
        'ingredientAmounts':['200 g','10 ml'],'cookingMinutes':25,
        'steps':['Brush the fish with the oil.',instruction,'Serve.']}
    if not usable:
        with pytest.raises(RecipeError) as failure:validate_batch([candidate],(),curate=curate)
        assert failure.value.status==502
        return
    recipe,=validate_batch([candidate],(),curate=curate)
    assert recipe.ingredients==candidate['ingredients']
    assert recipe.ingredientAmounts==candidate['ingredientAmounts']
    assert all(step in recipe.steps for step in candidate['steps'])


def test_accented_new_action_ends_the_previous_seasoning_omission_scope():
    candidate={**RECIPE,'ingredients':['fish'],'ingredientAmounts':['200 g'],
        'steps':['Bake the fish for 20 minutes.','Do not add salt and sauté the fish in oil.']}
    with pytest.raises(RecipeError) as failure:validate_batch([candidate],(),curate=True)
    assert failure.value.status==502
