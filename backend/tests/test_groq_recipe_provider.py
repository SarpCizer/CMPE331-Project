"""Optional real-provider wire, exercised with synthetic transport only."""
import asyncio
import json
from copy import deepcopy
from types import SimpleNamespace

import httpx
import pytest
from fastapi.testclient import TestClient

from fridgely_app import host
from fridgely_app.database import make_engine, migrate
from fridgely_recipes.provider import configured_recipe_provider
from fridgely_recipes.service import GenerationInput
from test_cloudflare_recipe_provider import RECIPE, PREFERENCES, sign_in


def completion(recipes, *, finish='stop'):
    rows = deepcopy(recipes)
    for row in rows:
        row['ingredientAmounts'] = [{'quantity': 150, 'unit': 'g'}, {'quantity': 2, 'unit': 'pcs'}]
    return httpx.Response(200, json={'choices': [{'finish_reason': finish,
        'message': {'role': 'assistant', 'content': json.dumps({'recipes': rows})}}]})


@pytest.fixture
def groq_host(tmp_path, monkeypatch):
    monkeypatch.setenv('RECIPE_PROVIDER', 'groq')
    monkeypatch.setenv('GROQ_API_KEY', 'synthetic-groq-secret')
    monkeypatch.setenv('OPENAI_API_KEY', 'must-not-use-openai')
    monkeypatch.setenv('CLOUDFLARE_AI_TOKEN', 'must-not-use-cloudflare')
    state = SimpleNamespace(requests=[], respond=lambda: completion([RECIPE]))
    def respond(request):
        state.requests.append(request)
        return state.respond()
    def wire(**kwargs):
        return httpx.AsyncClient(transport=httpx.MockTransport(respond), **kwargs)
    monkeypatch.setattr(host, 'httpx', SimpleNamespace(AsyncClient=wire, Timeout=httpx.Timeout))
    database_url = f"sqlite:///{tmp_path / 'groq.db'}"
    engine = make_engine(database_url)
    migrate(engine)
    engine.dispose()
    state.new_app = lambda: host.create_app(database_url=database_url,
        jwt_secret='synthetic-groq-test-signing-secret-32bytes', frontend_dir=tmp_path)
    state.app = state.new_app()
    return state


@pytest.mark.parametrize('mood', [None, 'quick'])
def test_groq_generates_persists_and_sends_full_measured_inventory_without_stock_changes(groq_host, mood):
    with TestClient(groq_host.app) as client:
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
    request, = groq_host.requests
    assert str(request.url) == 'https://api.groq.com/openai/v1/chat/completions'
    assert request.headers['Authorization'] == 'Bearer synthetic-groq-secret'
    body = json.loads(request.content)
    assert body['model'] == 'openai/gpt-oss-120b'
    assert body['response_format']['json_schema']['strict'] is True
    assert body['max_completion_tokens'] == 4800
    assert body['reasoning_effort'] == 'low'
    assert 'no fixed recipe count' in body['messages'][0]['content']
    data = json.loads(body['messages'][1]['content'])
    assert set(data['ingredients']) == {row['name'] for row in before}
    assert data['availableAmounts'][-1] == {'name': 'strawberry', 'quantity': 300, 'unit': 'g'}
    assert data['allergens'] == ['peanut']
    if mood:
        assert data['mood'] == mood


@pytest.mark.parametrize('reply,status', [
    (lambda: httpx.Response(429, text='synthetic-groq-secret private quota'), 503),
    (lambda: httpx.Response(503, text='synthetic-groq-secret private outage'), 503),
    (lambda: httpx.Response(401, text='synthetic-groq-secret private auth'), 503),
    (lambda: httpx.Response(200, text='not json'), 502),
    (lambda: httpx.Response(200, json={'choices': []}), 502),
    (lambda: httpx.Response(200, json={'choices': [None]}), 502),
    (lambda: httpx.Response(200, json={'choices': [{'finish_reason': 'stop', 'message': None}]}), 502),
    (lambda: httpx.Response(200, json={'choices': [{'finish_reason': 'stop', 'message': {'refusal': 'No'}}]}), 502),
    (lambda: httpx.Response(200, json={'choices': [{'finish_reason': 'stop', 'message': {'content': {}}}]}), 502),
    (lambda: httpx.Response(200, content=b' ' * 262145), 502),
    (lambda: completion([RECIPE], finish='length'), 502),
    (lambda: completion([RECIPE], finish='content_filter'), 502),
    (lambda: completion([{**RECIPE, 'steps': []}]), 502),
    (lambda: completion([{**RECIPE, 'ingredients': ['peanut', 'rice']}]), 422),
])
def test_groq_errors_are_atomic_private_and_never_trigger_another_provider(groq_host, reply, status, caplog):
    groq_host.respond = reply
    with TestClient(groq_host.app) as client:
        headers = sign_in(client)
        paths = ['/api/inventory', '/api/profile/preferences', '/api/shopping-items', '/api/favorites', '/api/history']
        before = [client.get(path, headers=headers).json() for path in paths]
        response = client.post('/api/recipes/generate', headers=headers, json={})
        assert response.status_code == status
        assert 'private' not in response.text and 'synthetic-groq-secret' not in response.text
        assert [client.get(path, headers=headers).json() for path in paths] == before
    assert len(groq_host.requests) == 1
    assert 'synthetic-groq-secret' not in caplog.text


def test_missing_groq_key_does_not_fall_back_to_paid_openai(groq_host, monkeypatch):
    monkeypatch.delenv('GROQ_API_KEY')
    with TestClient(groq_host.new_app()) as client:
        headers = sign_in(client)
        assert client.post('/api/recipes/generate', headers=headers, json={}).status_code == 503
    assert groq_host.requests == []


def test_groq_preserves_requested_weekly_dish_and_individual_portions(groq_host):
    async def scenario():
        async with httpx.AsyncClient(transport=httpx.MockTransport(lambda request:
                (groq_host.requests.append(request), completion([RECIPE]))[1])) as client:
            data = GenerationInput(('rice', 'tomato'), ('vegan',), ('peanut',),
                requested_dish='Tomato rice', requested_servings=4)
            rows = await configured_recipe_provider(client).generate(data)
        assert rows
        body = json.loads(groq_host.requests[0].content)
        prompt = json.loads(body['messages'][1]['content'])
        assert prompt['requestedDish'] == 'Tomato rice' and prompt['requestedServings'] == 4
        assert body['max_completion_tokens'] == 2400
        assert 'exactly requestedServings' in body['messages'][0]['content']
    asyncio.run(scenario())


def test_groq_does_not_trim_large_valid_recipe_batches(groq_host):
    groq_host.respond = lambda: completion([{**RECIPE, 'title': f'Tomato rice variation {i}'} for i in range(9)])
    with TestClient(groq_host.app) as client:
        headers = sign_in(client)
        response = client.post('/api/recipes/generate', headers=headers, json={})
        assert response.status_code == 200
        assert len(response.json()) == 9
