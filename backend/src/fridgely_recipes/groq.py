"""Explicit opt-in Groq adapter; no automatic provider or account rotation."""
import httpx

from .provider import CLOUDFLARE_SCHEMA, recipe_batch, recipe_input, recipe_instructions
from .service import GenerationInput


GROQ_URL = 'https://api.groq.com/openai/v1/chat/completions'
GROQ_MODEL = 'openai/gpt-oss-120b'


class GroqRecipeProvider:
    def __init__(self, client: httpx.AsyncClient, *, api_key: str):
        self.client, self.api_key = client, api_key

    async def generate(self, data: GenerationInput) -> object:
        # One complete full-pantry request fits the Free plan better than four
        # parallel completions. No count cap, background jobs, or paid fallback.
        response = await self.client.post(
            GROQ_URL,
            headers={'Authorization': f'Bearer {self.api_key}'},
            json={
                'model': GROQ_MODEL,
                'messages': [
                    {'role': 'system', 'content': recipe_instructions(data) +
                        ' Finish the complete JSON object within the output budget. '
                        'Never start a dish unless all its measured ingredients and steps fit.'},
                    {'role': 'user', 'content': recipe_input(data)},
                ],
                'response_format': {'type': 'json_schema', 'json_schema': {
                    'name': 'fridgely_recipe_batch', 'strict': True, 'schema': CLOUDFLARE_SCHEMA}},
                'max_completion_tokens': 2400 if data.requested_dish else 4800,
                'reasoning_effort': 'low',
            },
        )
        response.raise_for_status()
        if len(response.content) > 262144:
            return None
        try:
            payload = response.json()
        except (ValueError, RecursionError):
            return None
        choices = payload.get('choices') if isinstance(payload, dict) else None
        if not isinstance(choices, list) or len(choices) != 1:
            return None
        choice = choices[0]
        if not isinstance(choice, dict) or choice.get('finish_reason') != 'stop':
            return None
        message = choice.get('message')
        if not isinstance(message, dict) or message.get('refusal'):
            return None
        content = message.get('content')
        if not isinstance(content, str):
            return None
        # All semantic checks, allergen rules, portion scaling and atomic owned
        # persistence still run in the existing service after wire decoding.
        try:
            return recipe_batch(content)
        except RecursionError:
            return None
