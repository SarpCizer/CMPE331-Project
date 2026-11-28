"""Observed 94e98ab consistency defects; real routes, no live inference."""
import json
from pathlib import Path

from fastapi.testclient import TestClient
import pytest
from sqlalchemy import func, select

from fridgely_recipes.service import RecipeError, validate_batch
from fridgely_recipes.storage import Recipe
from test_cloudflare_recipe_provider import RECIPE, cloudflare_host, cloudflare_result, sign_in

SAMPLES=json.loads((Path(__file__).parent/'fixtures/live-completeness-94e98ab.json').read_text(encoding='utf-8'))


@pytest.mark.parametrize('name',list(SAMPLES['bad']))
@pytest.mark.parametrize('curate',[False,True])
def test_observed_inconsistent_recipe_is_not_presented_as_complete(name,curate):
    with pytest.raises(RecipeError) as failure:
        validate_batch([SAMPLES['bad'][name]],(),curate=curate)
    assert failure.value.status==502


@pytest.mark.parametrize('name',list(SAMPLES['valid']))
def test_other_actual_recipes_preserve_quantities_and_preparation(name):
    candidate=SAMPLES['valid'][name]
    result,=validate_batch([candidate],())
    assert result.ingredients==candidate['ingredients']
    assert result.ingredientAmounts==candidate['ingredientAmounts']
    assert result.steps==candidate['steps']


@pytest.mark.parametrize('ingredient,steps',[
    ('cooked rice',['Heat the cooked rice.']),
    ('rice',['Boil the rice until tender.','Add the cooked rice to the bowl.']),
    ('rice',['Cook the rice according to its package.','Stir in the cooked rice.']),
])
def test_explicit_cooked_inventory_and_actually_prepared_raw_rice_remain_usable(ingredient,steps):
    candidate={**RECIPE,'ingredients':[ingredient],'ingredientAmounts':['150 g'],'steps':steps}
    result,=validate_batch([candidate],())
    assert result.steps==steps


def test_negating_rice_cooking_cannot_make_raw_inventory_already_cooked():
    candidate={**RECIPE,'steps':["Do not cook the rice.",'Add cooked rice and stir.']}
    with pytest.raises(RecipeError):validate_batch([candidate],())


def test_boiling_water_without_rice_does_not_prepare_later_assumed_cooked_rice():
    candidate={**RECIPE,'steps':['Boil water.','Add cooked rice and stir.']}
    with pytest.raises(RecipeError):validate_batch([candidate],())


@pytest.mark.parametrize('curate',[False,True])
@pytest.mark.parametrize('steps,usable',[
    (['Do not use cooked rice.','Boil the rice for 15 minutes until tender.','Serve.'],True),
    (['Rinse the rice.','Boil water separately.','Add cooked rice to a bowl.'],False),
    (['Rinse the rice.','Boil it for 15 minutes until tender.','Add the cooked rice to a bowl.'],True),
    (['Rinse rice.','Add it to boiling water.','Simmer for 15 minutes.','Add cooked rice to a bowl.'],True),
    (['Boil the rice for 15 minutes.','Add cooked rice to a bowl.'],True),
    (['Do not use cooked rice.','Add cooked rice to a bowl.'],False),
    (['Rinse the rice.','Boil water separately.','Cook it for 15 minutes.','Add cooked rice to a bowl.'],False),
    (['Rinse the rice.','Boil water in a separate pot.','Add cooked rice to a bowl.'],False),
])
def test_reviewed_rice_omissions_separate_water_and_real_continuations(steps,usable,curate):
    candidate={**RECIPE,'ingredients':['rice'],'ingredientAmounts':['150 g'],
        'steps':steps,'cookingMinutes':20,'servings':1}
    if usable:
        result,=validate_batch([candidate],(),curate=curate)
        assert result.steps==steps and result.ingredientAmounts==['150 g']
    else:
        with pytest.raises(RecipeError) as failure:validate_batch([candidate],(),curate=curate)
        assert failure.value.status==502


@pytest.mark.parametrize('title,ingredients,amounts,steps',[
    ('Potatoes without chives',['potato'],['200 g'],['Bake the potato until tender.']),
    ('Chive-free potatoes',['potato'],['200 g'],['Bake the potato until tender.']),
    ('Potato with chives',['potato','chives'],['200 g','2 g'],['Bake the potato.','Add the chives.']),
    ('Egg and onion bake',['egg','onion'],['2 pcs','1 pcs'],['Chop onion.','Mix all ingredients.','Bake for 20 minutes.']),
    ('Baked egg and tomato',['egg','tomato'],['2 pcs','1 pcs'],['Slice tomato.','Add tomato to the eggs.','Bake for 20 minutes.']),
    ('Tomato salad',['tomato'],['1 pcs'],['Slice the tomato.','Serve.']),
    ('Egg bake',['egg','olive oil'],['2 pcs','10 ml'],['Whisk eggs.','Pour into a greased pan.','Bake for 20 minutes.']),
])
def test_listed_herbs_omissions_complete_assembly_and_greased_pan_are_preserved(title,ingredients,amounts,steps):
    candidate={**RECIPE,'title':title,'ingredients':ingredients,'ingredientAmounts':amounts,'steps':steps,'cookingMinutes':30}
    result,=validate_batch([candidate],())
    assert result.steps==steps and result.ingredientAmounts==amounts


def test_real_route_keeps_every_usable_choice_without_rewriting_incomplete_dishes(cloudflare_host):
    rows=[*SAMPLES['bad'].values(),*SAMPLES['valid'].values()]
    cloudflare_host.respond=lambda:cloudflare_result({'recipes':rows})
    app=cloudflare_host.new_app()
    with TestClient(app) as client:
        headers=sign_in(client)
        before=client.get('/api/inventory',headers=headers).json()
        response=client.post('/api/recipes/generate',headers=headers,json={})
        assert response.status_code==200
        actual=response.json();expected=list(SAMPLES['valid'].values())
        assert [{k:v for k,v in row.items() if k!='id'} for row in actual]==expected
        with app.state.sessions() as database:
            assert database.scalar(select(func.count()).select_from(Recipe))==len(expected)
        for row in actual:
            assert client.get('/api/recipes/'+row['id'],headers=headers).json()==row
        assert client.get('/api/inventory',headers=headers).json()==before


def test_all_observed_bad_candidates_leave_storage_and_owned_collections_unchanged(cloudflare_host):
    cloudflare_host.respond=lambda:cloudflare_result({'recipes':list(SAMPLES['bad'].values())})
    app=cloudflare_host.new_app()
    with TestClient(app) as client:
        headers=sign_in(client)
        paths=['/api/inventory','/api/history','/api/favorites','/api/shopping-items','/api/weekly-plan/recipes']
        before={path:client.get(path,headers=headers).json() for path in paths}
        response=client.post('/api/recipes/generate',headers=headers,json={})
        assert response.status_code==502
        assert {path:client.get(path,headers=headers).json() for path in paths}==before
        with app.state.sessions() as database:
            assert database.scalar(select(func.count()).select_from(Recipe))==0


@pytest.mark.parametrize('blank',['','   ','\n\t'])
def test_reported_blank_step_rejection_preserves_existing_saved_data_and_sanitizes_logs(cloudflare_host,caplog,blank):
    cloudflare_host.respond=lambda:cloudflare_result({'recipes':[RECIPE]})
    app=cloudflare_host.new_app()
    with TestClient(app) as client:
        headers=sign_in(client)
        seed=client.post('/api/recipes/generate',headers=headers,json={}).json()[0]
        assert client.get('/api/recipes/'+seed['id'],headers=headers).status_code==200
        favorite=client.post('/api/favorites',headers=headers,json={'recipeId':seed['id']})
        assert favorite.status_code==200
        shopping=client.post('/api/shopping-items',headers=headers,json={'name':'cucumber','quantity':2,'unit':'pcs'})
        assert shopping.status_code==201
        paths=['/api/inventory','/api/history','/api/favorites','/api/shopping-items','/api/weekly-plan/recipes']
        before={path:client.get(path,headers=headers).json() for path in paths}
        invalid={**RECIPE,'title':'private-invalid-step-sentinel','steps':['Cook the rice.',blank]}
        cloudflare_host.respond=lambda:cloudflare_result({'recipes':[RECIPE,invalid]})
        response=client.post('/api/recipes/generate',headers=headers,json={})
        assert response.status_code==502
        assert response.json()=={'error':'The recipe service returned an invalid response.'}
        after={path:client.get(path,headers=headers).json() for path in paths}
        assert after==before
        with app.state.sessions() as database:
            assert database.scalar(select(func.count()).select_from(Recipe))==1
        assert 'Recipe validation rejected field=steps code=string_too_short' in caplog.text
        assert 'private-invalid-step-sentinel' not in caplog.text+response.text
