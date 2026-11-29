"""Explicit Gemini Free adapter with bounded retries and full-pantry input."""
import asyncio
import json
import logging

import httpx

from .provider import CLOUDFLARE_SCHEMA, recipe_batch, recipe_input, recipe_instructions
from .service import GenerationInput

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


def gemini_candidates(response):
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
        return recipe_batch(text) if text is not None else None
    except (ValueError, AttributeError, RecursionError):
        return None


class GeminiRecipeProvider:
    def __init__(self, client: httpx.AsyncClient, *, api_key: str):
        self.client, self.api_key = client, api_key

    async def generate(self, data: GenerationInput) -> object:
        # A single full-pantry batch avoids four parallel calls against a free
        # account. Recipe count is unconstrained; every accepted dish is whole.
        body = {
            'systemInstruction': {'parts': [{'text': recipe_instructions(data) +
                ' foodPreferences are food constraints; excludedIngredients must never be used. '
                'Finish the complete JSON object within the output budget. '
                'Never start another dish unless its full measured ingredients and steps fit.'}]},
            'contents': [{'role': 'user', 'parts': [{'text': food_input(data)}]}],
            'generationConfig': {'responseMimeType': 'application/json',
                'responseJsonSchema': CLOUDFLARE_SCHEMA,
                'maxOutputTokens': 2400 if data.requested_dish else 4800},
        }
        for attempt in range(2):
            try:
                response = await self.client.post(GEMINI_URL,
                    headers={'x-goog-api-key': self.api_key}, json=body,
                    timeout=httpx.Timeout(12, connect=5))
                response.raise_for_status()
                return gemini_candidates(response)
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
