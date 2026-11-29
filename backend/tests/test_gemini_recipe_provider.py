"""Gemini's external wire is synthetic here; shared host validation is real."""
import asyncio
import json
from copy import deepcopy

import httpx
import pytest
from fastapi.testclient import TestClient

from fridgely_recipes.provider import configured_recipe_provider
from fridgely_recipes.service import GenerationInput
from test_cloudflare_recipe_provider import RECIPE, PREFERENCES, cloudflare_host, sign_in


def completion(recipes, *, finish='STOP', extra_parts=()):
    rows = deepcopy(recipes)
    for row in rows:
        row['ingredientAmounts'] = [{'quantity': 150, 'unit': 'g'}, {'quantity': 2, 'unit': 'pcs'}]
    return httpx.Response(200, json={'candidates': [{'finishReason': finish,
        'content': {'role': 'model', 'parts': [*extra_parts, {'text': json.dumps({'recipes': rows})}]}}]})


@pytest.fixture
def gemini_host(cloudflare_host, monkeypatch):
    monkeypatch.setenv('RECIPE_PROVIDER', 'gemini')
    monkeypatch.setenv('GEMINI_API_KEY', 'synthetic-gemini-secret')
    cloudflare_host.respond = lambda: completion([RECIPE])
    return cloudflare_host


@pytest.mark.parametrize('mood', [None, 'quick'])
def test_gemini_sends_full_pantry_and_generic_food_constraints_and_preserves_stock(gemini_host, mood):
    with TestClient(gemini_host.new_app()) as client:
        headers = sign_in(client)
        for name, quantity, unit in [('fish', 2, 'pcs'), ('milk', 1, 'L'), ('banana', 4, 'pcs'),
                                     ('egg', 6, 'pcs'), ('tomato', 500, 'g'), ('strawberry', 300, 'g')]:
            assert client.post('/api/inventory', headers=headers,
                json={'name': name, 'quantity': quantity, 'unit': unit}).status_code == 201
        before = client.get('/api/inventory', headers=headers).json()
        result = client.post('/api/recipes/generate', headers=headers, json={'mood': mood} if mood else {})
        assert result.status_code == 200, result.text
        row, = result.json()
        assert client.get('/api/recipes/'+row['id'], headers=headers).json() == row
        assert client.get('/api/inventory', headers=headers).json() == before
        assert client.get('/api/profile/preferences', headers=headers).json() == PREFERENCES
    request, = gemini_host.requests
    assert str(request.url) == 'https://generativelanguage.googleapis.com/v1beta/models/gemini-3.5-flash-lite:generateContent'
    assert request.headers['x-goog-api-key'] == 'synthetic-gemini-secret'
    assert 'authorization' not in request.headers
    body = json.loads(request.content)
    config = body['generationConfig']
    assert config['responseMimeType'] == 'application/json'
    assert config['responseJsonSchema']['required'] == ['recipes']
    assert config['maxOutputTokens'] == 4800
    assert 'no fixed recipe count' in body['systemInstruction']['parts'][0]['text']
    data = json.loads(body['contents'][0]['parts'][0]['text'])
    assert set(data['ingredients']) == {row['name'] for row in before}
    assert data['availableAmounts'][-1] == {'name': 'strawberry', 'quantity': 300, 'unit': 'g'}
    assert data['excludedIngredients'] == ['peanut'] and data['foodPreferences'] == ['vegan']
    assert set(data) == {'ingredients','availableAmounts','excludedIngredients','foodPreferences',*({'mood'} if mood else set())}
    assert 'cloudflare-test@example.test' not in json.dumps(body)
    if mood:
        assert data['mood'] == mood


@pytest.mark.parametrize('reply,status,requests', [
    (lambda: httpx.Response(429, text='synthetic-gemini-secret private quota'), 503, 1),
    (lambda: httpx.Response(503, text='synthetic-gemini-secret private outage'), 503, 2),
    (lambda: httpx.Response(401, text='synthetic-gemini-secret private auth'), 503, 1),
    (lambda: httpx.Response(200, text='not json'), 502, 1),
    (lambda: httpx.Response(200, json={'candidates': []}), 502, 1),
    (lambda: httpx.Response(200, json={'candidates': [None]}), 502, 1),
    (lambda: httpx.Response(200, json={'candidates': [{'finishReason': 'STOP', 'content': None}]}), 502, 1),
    (lambda: httpx.Response(200, json={'candidates': [{'finishReason': 'STOP', 'content': {'parts': [{'inlineData': {}}]}}]}), 502, 1),
    (lambda: httpx.Response(200, json={'candidates': [{'finishReason': 'STOP', 'content': {'parts': [{'text': {}}]}}]}), 502, 1),
    (lambda: httpx.Response(200, content=b' ' * 262145), 502, 1),
    (lambda: completion([RECIPE], finish='MAX_TOKENS'), 502, 1),
    (lambda: completion([RECIPE], finish='SAFETY'), 502, 1),
    (lambda: completion([{**RECIPE, 'steps': []}]), 502, 1),
    (lambda: completion([{**RECIPE, 'ingredients': ['peanut', 'rice']}]), 422, 1),
])
def test_gemini_errors_preserve_all_collections_and_hide_private_payloads(gemini_host, reply, status, requests, caplog):
    gemini_host.respond = reply
    with TestClient(gemini_host.new_app()) as client:
        headers = sign_in(client)
        paths = ['/api/inventory','/api/profile/preferences','/api/shopping-items','/api/favorites','/api/history']
        before = [client.get(path, headers=headers).json() for path in paths]
        response = client.post('/api/recipes/generate', headers=headers, json={})
        assert response.status_code == status
        assert 'private' not in response.text and 'synthetic-gemini-secret' not in response.text
        assert [client.get(path, headers=headers).json() for path in paths] == before
    assert len(gemini_host.requests) == requests
    assert 'synthetic-gemini-secret' not in caplog.text


def test_missing_gemini_key_never_uses_the_configured_other_provider_keys(gemini_host, monkeypatch):
    monkeypatch.delenv('GEMINI_API_KEY')
    with TestClient(gemini_host.new_app()) as client:
        headers = sign_in(client)
        assert client.post('/api/recipes/generate', headers=headers, json={}).status_code == 503
    assert gemini_host.requests == []


def test_gemini_preserves_requested_dish_and_per_recipe_weekly_portions(gemini_host):
    async def scenario():
        def respond(request):
            gemini_host.requests.append(request)
            schema=json.loads(request.content)['generationConfig']['responseJsonSchema']
            if 'dishContract' in schema['required']:
                value={'dishContract':{'title':'Tomato rice','essentialIngredientGroups':[['rice'],['tomato']]}}
                return httpx.Response(200,json={'candidates':[{'finishReason':'STOP',
                    'content':{'parts':[{'text':json.dumps(value)}]}}]})
            return completion([{**RECIPE,'servings':4}])
        async with httpx.AsyncClient(transport=httpx.MockTransport(respond)) as client:
            rows = await configured_recipe_provider(client).generate(GenerationInput(
                ('rice','tomato'), ('vegan',), ('peanut',), requested_dish='Tomato rice', requested_servings=4))
        assert rows
        assert len(gemini_host.requests)==2
        body = json.loads(gemini_host.requests[1].content)
        data = json.loads(body['contents'][0]['parts'][0]['text'])
        assert data['requestedDish'] == 'Tomato rice' and data['requestedServings'] == 4
        assert body['generationConfig']['maxOutputTokens'] == 2400
    asyncio.run(scenario())


def test_gemini_keeps_more_than_six_valid_recipes_without_reasoning_text(gemini_host):
    preparations=['steam','bake','fry','grill','poach','roast','simmer','stew','broil']
    gemini_host.respond = lambda: completion([{**RECIPE,'title':method+' tomato rice',
        'steps':['Cook the rice.',f'Add tomato and {method} the rice.']} for method in preparations],
        extra_parts=[{'thought':True,'text':'private model reasoning, not JSON'}])
    with TestClient(gemini_host.new_app()) as client:
        headers = sign_in(client)
        response = client.post('/api/recipes/generate', headers=headers, json={})
        assert response.status_code == 200
        assert len(response.json()) == 9


def test_gemini_recovers_from_one_upstream_503_without_changing_provider(gemini_host):
    replies = iter([httpx.Response(503), completion([RECIPE])])
    gemini_host.respond = lambda: next(replies)
    with TestClient(gemini_host.new_app()) as client:
        headers = sign_in(client)
        assert client.post('/api/recipes/generate', headers=headers, json={}).status_code == 200
    assert len(gemini_host.requests) == 2
    assert {r.url.host for r in gemini_host.requests} == {'generativelanguage.googleapis.com'}
