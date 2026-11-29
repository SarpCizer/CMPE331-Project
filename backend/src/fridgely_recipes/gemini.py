"""Explicit Gemini Free adapter with bounded retries and full-pantry input."""
import asyncio
import json
import logging

import httpx

from .provider import CLOUDFLARE_SCHEMA, COMPACT_SCHEMA, expand_compact, recipe_batch, recipe_input, recipe_instructions
from .service import GenerationInput, RecipeCandidates
from .wire import WireError
from .dish_contract import DISH_SCHEMA, DISH_INSTRUCTIONS, valid_contract, matches_contract

GEMINI_MODEL = 'gemini-3.5-flash-lite'
GEMINI_URL = 'https://generativelanguage.googleapis.com/v1beta/models/' + GEMINI_MODEL + ':generateContent'


def food_input(data):
    """Only food fields, without a user/profile identity or medical label."""
    body = json.loads(recipe_input(data))
    body['foodPreferences'] = body.pop('dietary')
    body['excludedIngredients'] = body.pop('allergens')
    return json.dumps(body, ensure_ascii=False)


def candidate_text(candidate):
    if not isinstance(candidate, dict) or candidate.get('finishReason') != 'STOP':
        return None
    content = candidate.get('content')
    if not isinstance(content, dict) or not isinstance(content.get('parts'), list):
        return None
    texts = []
    for part in content['parts']:
        if not isinstance(part, dict):
            return None
        if part.get('thought') is True:
            continue
        if not isinstance(part.get('text'), str):
            return None
        texts.append(part['text'])
    return ''.join(texts)


def response_text(response):
    if len(response.content) > 262144:
        return None
    try:
        payload = response.json()
        if not isinstance(payload, dict) or payload.get('promptFeedback', {}).get('blockReason'):
            return None
        candidates = payload.get('candidates')
        if not isinstance(candidates, list) or len(candidates) != 1:
            return None
        text = candidate_text(candidates[0])
        return text
    except (ValueError, AttributeError, RecursionError):
        return None


def gemini_candidates(response):
    text=response_text(response)
    if text is None:
        return None
    try:
        text=text.strip()
        if text.startswith('```json') and text.endswith('```'):
            text=text[7:-3].strip()
        value=json.loads(text)
        # Compact keys do not permit new root shapes or incomplete envelopes.
        if not isinstance(value,dict) or not isinstance(value.get('recipes'),list):
            return None
        return recipe_batch(expand_compact(value))
    except (WireError, ValueError, TypeError, KeyError, RecursionError):
        return None


class GeminiRecipeProvider:
    def __init__(self, client: httpx.AsyncClient, *, api_key: str):
        self.client, self.api_key = client, api_key

    async def generate(self, data: GenerationInput) -> object:
        # A single full-pantry batch avoids four parallel calls against a free
        # account. Recipe count is unconstrained; every accepted dish is whole.
        contract=await self.dish_contract(data) if data.requested_dish else None
        if data.requested_dish and contract is None:
            return None
        food=json.loads(food_input(data))
        instructions=recipe_instructions(data)
        if contract is not None:
            food['dishContract']=contract
            instructions += (
                ' Follow dishContract exactly: use its title and at least one real ingredient from every '
                'essentialIngredientGroups group. Include all other necessary ingredients, whether in stock or not. '
                'Incorporate every listed ingredient in the ordered preparation, naming it explicitly. '
                'Do not merely rename a pantry meal. Do not list a defining ingredient and then omit it in steps. '
                'All measured amounts are for the requested full portion count, not per serving.')
        else:
            instructions += (
                ' Explore compatible ingredient combinations and genuinely different preparation techniques '
                'across the whole pantry before finishing. Do not stop at a small representative sample. '
                'Keep every recipe complete and practical under the selected mood; no fixed recipe count. '
                'Do not inflate variety by renaming the same preparation or changing only portions. '
                'Use compact keys: t=title, i=ingredient names, a=measured strings in the same order '
                '(e.g. 150 g, 2 pcs), s=complete ordered steps, m=total minutes, k=kcal per serving, p=servings. '
                'Return minified JSON to spend the existing output budget on distinct complete dishes.')
        body = {
            'systemInstruction': {'parts': [{'text': instructions +
                ' foodPreferences are food constraints; excludedIngredients must never be used. '
                'Finish the complete JSON object within the output budget. '
                'Never start another dish unless its full measured ingredients and steps fit.'}]},
            'contents': [{'role': 'user', 'parts': [{'text': json.dumps(food,ensure_ascii=False)}]}],
            'generationConfig': {'responseMimeType': 'application/json',
                'responseJsonSchema': CLOUDFLARE_SCHEMA if contract is not None else COMPACT_SCHEMA,
                'maxOutputTokens': 2400 if data.requested_dish else 4800},
        }
        response=await self.request(body)
        recipes=gemini_candidates(response)
        if contract is not None:
            if not isinstance(recipes,list) or len(recipes)!=1 or not matches_contract(recipes[0],contract,data.requested_servings):
                logging.getLogger(__name__).warning('Gemini recipe rejected code=requested_dish_contract_mismatch')
                return None
            return recipes
        return RecipeCandidates(recipes,distinct=True) if isinstance(recipes,list) else None

    async def dish_contract(self,data):
        # Ground the requested food before pantry context can turn it into an
        # unrelated available meal. Same provider/model/key; no ingredient table.
        food=json.loads(food_input(data))
        food.pop('ingredients',None);food.pop('availableAmounts',None)
        body={'systemInstruction':{'parts':[{'text':DISH_INSTRUCTIONS}]},
            'contents':[{'role':'user','parts':[{'text':json.dumps(food,ensure_ascii=False)}]}],
            'generationConfig':{'responseMimeType':'application/json','responseJsonSchema':DISH_SCHEMA,'maxOutputTokens':768}}
        text=response_text(await self.request(body))
        try:
            value=json.loads(text).get('dishContract') if text is not None else None
            return value if valid_contract(value) else None
        except (ValueError,AttributeError,RecursionError):
            return None

    async def request(self,body):
        for attempt in range(2):
            try:
                response = await self.client.post(GEMINI_URL,
                    headers={'x-goog-api-key': self.api_key}, json=body,
                    timeout=httpx.Timeout(12, connect=5))
                response.raise_for_status()
                return response
            except httpx.HTTPStatusError as error:
                status = error.response.status_code
                # Never retry an auth/permission/quota failure and never rotate
                # providers/accounts. No private response message is logged.
                if status not in {500, 502, 503, 504} or attempt:
                    raise
                code = 'upstream_transient'
            except (httpx.TimeoutException, httpx.NetworkError, httpx.RemoteProtocolError):
                if attempt:
                    raise
                code = 'transport'
            logging.getLogger(__name__).warning('Gemini recipe retry code=%s', code)
            await asyncio.sleep(0.5)
