"""Requested-dish grounding and one-call variety, with synthetic Gemini transport."""
import json
from copy import deepcopy

import httpx
import pytest
from fastapi.testclient import TestClient

from test_cloudflare_recipe_provider import cloudflare_host, sign_in
from test_gemini_recipe_provider import gemini_host

WEEK = '2026-11-23'


def answer(value):
    return httpx.Response(200, json={'candidates': [{'finishReason': 'STOP',
        'content': {'parts': [{'text': json.dumps(value)}]}}]})


def dish(title='Kiwi Cake', servings=4):
    return {'title': title, 'ingredients': ['kiwi', 'flour', 'water', 'sugar'],
        'ingredientAmounts': [f'{servings} pcs', f'{50*servings} g', f'{50*servings} ml', f'{20*servings} g'],
        'steps': ['Mash the kiwi. Mix kiwi with flour, water and sugar into a batter.',
                  'Bake the batter in a cake pan for 30 minutes until set.'],
        'cookingMinutes': 40, 'caloriesPerServing': 220, 'servings': servings}


def install_replies(state, recipe, *, title='Kiwi Cake', groups=None):
    groups = groups or [['kiwi'], ['flour']]
    def respond():
        body = json.loads(state.requests[-1].content)
        schema = body['generationConfig']['responseJsonSchema']
        if 'dishContract' in schema.get('required', []):
            return answer({'dishContract': {'title': title, 'essentialIngredientGroups': groups}})
        return answer({'recipes': [deepcopy(recipe)]})
    state.respond = respond


def generate(client, headers, name='Kiwi Cake', servings=4):
    return client.post('/api/weekly-plan/0/dish-1/generate', headers=headers,
        json={'weekStart': WEEK, 'dish': name, 'servings': servings})


@pytest.mark.parametrize('name,anchor', [
    ('Kiwi Cake', 'kiwi'), ('Chocolate Cake', 'cocoa'), ('Carrot Soup', 'carrot'),
    ('Lentil Stew', 'lentil'), ('Mushroom Tart', 'mushroom'), ('Kivili kek', 'kiwi'),
])
def test_requested_dish_without_its_independently_grounded_ingredient_is_not_saved(gemini_host, name, anchor):
    wrong = dish(name)
    wrong.update(ingredients=['flour','water'], ingredientAmounts=['200 g','200 ml'],
        steps=['Mix flour with water into a batter.', 'Bake the batter for 30 minutes.'])
    install_replies(gemini_host, wrong, title=name, groups=[[anchor]])
    with TestClient(gemini_host.new_app()) as client:
        headers = sign_in(client)
        before = client.get('/api/inventory',headers=headers).json()
        response = generate(client,headers,name)
        assert response.status_code == 502, response.text
        assert client.get('/api/weekly-plan',headers=headers,params={'weekStart':WEEK}).json()['entries'] == []
        assert client.get('/api/weekly-plan/recipes',headers=headers).json() == []
        assert client.get('/api/inventory',headers=headers).json() == before


@pytest.mark.parametrize('change', ['wrong-title', 'unused-anchor', 'negated-anchor', 'wrong-portions'])
def test_requested_title_ingredients_steps_and_portions_must_agree(gemini_host, change):
    row=dish()
    if change == 'wrong-title':row['title']='Plain bread'
    elif change == 'wrong-portions':row['servings']=2
    else:
        row['steps']=['Mix flour, water and sugar into batter. Bake the batter for 30 minutes.']
        if change == 'negated-anchor':row['steps'].append('Do not add kiwi; kiwi is not used.')
    install_replies(gemini_host,row)
    with TestClient(gemini_host.new_app()) as client:
        response=generate(client,sign_in(client))
        assert response.status_code==502,response.text


@pytest.mark.parametrize('servings', [1,4])
def test_grounded_missing_ingredients_keep_full_portions_and_exact_shopping_deficit(gemini_host, servings):
    row=dish(servings=servings)
    install_replies(gemini_host,row)
    with TestClient(gemini_host.new_app()) as client:
        headers=sign_in(client)
        assert client.post('/api/inventory',headers=headers,json={'name':'kiwi','quantity':1,'unit':'pcs'}).status_code==201
        before=client.get('/api/inventory',headers=headers).json()
        response=generate(client,headers,servings=servings)
        assert response.status_code==200,response.text
        entry,=response.json()['entries']
        assert entry['recipe']['ingredients']==row['ingredients']
        assert entry['recipe']['ingredientAmounts']==row['ingredientAmounts']
        assert entry['recipe']['servings']==entry['servings']==servings
        shopping=client.post('/api/weekly-plan/shopping-items',headers=headers,json={'weekStart':WEEK})
        assert shopping.status_code==200,shopping.text
        items={item['name']:item for item in shopping.json()['shopping']}
        if servings==1:assert 'kiwi' not in items
        else:assert (items['kiwi']['quantity'],items['kiwi']['unit'])==(3,'pcs')
        assert (items['flour']['quantity'],items['flour']['unit'])==(50*servings,'g')
        assert client.get('/api/inventory',headers=headers).json()==before
    assert len(gemini_host.requests)==2
    plan,recipe=map(lambda r:json.loads(r.content),gemini_host.requests)
    contract_input=json.loads(plan['contents'][0]['parts'][0]['text'])
    assert 'ingredients' not in contract_input and 'availableAmounts' not in contract_input
    assert contract_input['requestedDish']=='Kiwi Cake'
    recipe_input=json.loads(recipe['contents'][0]['parts'][0]['text'])
    assert recipe_input['requestedServings']==servings
    assert recipe_input['dishContract']['essentialIngredientGroups']==[['kiwi'],['flour']]


def test_contract_alternative_is_real_ingredient_used_in_preparation(gemini_host):
    row=dish('Chocolate Cake')
    row['ingredients'][0]='cocoa';row['ingredientAmounts'][0]='30 g'
    row['steps']=[s.replace('kiwi','cocoa') for s in row['steps']]
    install_replies(gemini_host,row,title='Chocolate Cake',groups=[['chocolate','cocoa'],['flour']])
    with TestClient(gemini_host.new_app()) as client:
        assert generate(client,sign_in(client),'Chocolate Cake').status_code==200


@pytest.mark.parametrize('mood',[None,'lazy','high-protein','sweet','quick','healthy','budget'])
def test_every_discovery_mode_uses_one_compact_uncapped_full_pantry_request(gemini_host,mood):
    rows=[]
    for preparation in ['Boil rice then stir in tomato.', 'Steam rice then fold in tomato.',
                        'Simmer rice and tomato together.', 'Cook rice then bake with tomato.',
                        'Cook rice then fry rice with tomato.', 'Cook rice and serve chilled with tomato.',
                        'Cook rice then grill patties with tomato.', 'Cook rice then poach with tomato.',
                        'Cook rice then roast with tomato.']:
        rows.append({'t':'Tomato rice','i':['rice','tomato'],'a':['100 g','1 pcs'],
            's':[preparation],'m':15,'k':200,'p':1})
    gemini_host.respond=lambda:answer({'recipes':rows})
    with TestClient(gemini_host.new_app()) as client:
        response=client.post('/api/recipes/generate',headers=sign_in(client),json={'mood':mood} if mood else {})
        assert response.status_code==200,response.text
        assert len(response.json())==9
    request,=gemini_host.requests;body=json.loads(request.content)
    assert body['generationConfig']['maxOutputTokens']==4800
    fields=body['generationConfig']['responseJsonSchema']['properties']['recipes']['items']['properties']
    assert set(fields)=={'t','i','a','s','m','k','p'}
    assert 'maxItems' not in body['generationConfig']['responseJsonSchema']['properties']['recipes']
    prompt=body['systemInstruction']['parts'][0]['text']
    assert 'no fixed recipe count' in prompt and 'ingredient combinations' in prompt


def test_title_only_padding_is_not_counted_as_distinct_recipes(gemini_host):
    row={'title':'Tomato rice','ingredients':['rice','tomato'],'ingredientAmounts':['100 g','1 pcs'],
        'steps':['Cook rice, then mix in tomato.'],'cookingMinutes':15,'caloriesPerServing':200,'servings':1}
    double={**row,'title':'Another impressive name','ingredientAmounts':['200 g','2 pcs'],'servings':2}
    gemini_host.respond=lambda:answer({'recipes':[row,double,{**row,'title':'Same dish again'}]})
    with TestClient(gemini_host.new_app()) as client:
        response=client.post('/api/recipes/generate',headers=sign_in(client),json={})
        assert response.status_code==200,response.text
        assert len(response.json())==1


@pytest.mark.parametrize('value',[[], {'t':'not a batch'}, {'recipes':None}])
def test_compact_transport_does_not_relax_the_required_batch_root(gemini_host,value):
    gemini_host.respond=lambda:answer(value)
    with TestClient(gemini_host.new_app()) as client:
        headers=sign_in(client)
        response=client.post('/api/recipes/generate',headers=headers,json={})
        assert response.status_code==502
        assert client.get('/api/weekly-plan/recipes',headers=headers).json()==[]


@pytest.mark.parametrize('groups',[None,[],[[]],['kiwi'],[[None]],[['']]])
def test_malformed_dish_contract_stops_before_recipe_generation(gemini_host,groups):
    gemini_host.respond=lambda:answer({'dishContract':{'title':'Kiwi Cake','essentialIngredientGroups':groups}})
    with TestClient(gemini_host.new_app()) as client:
        assert generate(client,sign_in(client)).status_code==502
    assert len(gemini_host.requests)==1


@pytest.mark.parametrize('accompaniment', [
    'Serve with kiwi.', 'Serve warm with kiwi.', 'Serve the cake with kiwi.',
    'Finally, serve warm with kiwi.',
])
def test_standalone_accompaniment_does_not_supply_requested_food_core(gemini_host, accompaniment):
    row=dish()
    row['steps']=['Mix flour, water and sugar into a batter.',
        'Bake the batter in a cake pan for 30 minutes until set.',accompaniment]
    install_replies(gemini_host,row)
    with TestClient(gemini_host.new_app()) as client:
        headers=sign_in(client)
        response=generate(client,headers)
        assert response.status_code==502,response.text
        assert client.get('/api/weekly-plan',headers=headers,params={'weekStart':WEEK}).json()['entries']==[]
        assert client.get('/api/weekly-plan/recipes',headers=headers).json()==[]


@pytest.mark.parametrize('numeric_kind', ['duration','temperature'])
def test_distinct_preparations_keep_meaningful_numeric_cooking_instructions(gemini_host,numeric_kind):
    if numeric_kind=='duration':
        names,amounts=['egg'],['1 pcs']
        instructions=['Boil the egg in water for 6 minutes.','Boil the egg in water for 12 minutes.']
    else:
        names,amounts=['potatoes','butter','salt'],['250 g','10 g','1 g']
        instructions=['Dice potatoes, mix with butter and salt and bake at 160 C until tender.',
            'Dice potatoes, mix with butter and salt and bake at 200 C until tender.']
    rows=[{'t':'Preparation '+str(i),'i':names,'a':amounts,'s':[step],'m':20,'k':200,'p':1}
        for i,step in enumerate(instructions)]
    gemini_host.respond=lambda:answer({'recipes':rows})
    with TestClient(gemini_host.new_app()) as client:
        headers=sign_in(client)
        for name,q,u in [('egg',4,'pcs'),('potatoes',1,'kg'),('butter',100,'g'),('salt',10,'g')]:
            assert client.post('/api/inventory',headers=headers,json={'name':name,'quantity':q,'unit':u}).status_code==201
        before=client.get('/api/inventory',headers=headers).json()
        response=client.post('/api/recipes/generate',headers=headers,json={})
        assert response.status_code==200,response.text
        assert [row['steps'][0] for row in response.json()]==instructions
        assert client.get('/api/inventory',headers=headers).json()==before
