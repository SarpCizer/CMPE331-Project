"""The actual Cloudflare request schema must exclude the reported blank steps."""
import asyncio
import json
import re

import httpx
import pytest

from fridgely_recipes.provider import CloudflareRecipeProvider
from fridgely_recipes.service import GenerationInput
from test_cloudflare_recipe_provider import RECIPE, cloudflare_result


@pytest.mark.parametrize('mode',['normal','parallel','weekly'])
def test_cloudflare_step_contract_excludes_empty_array_and_blank_strings_in_every_wire_mode(mode):
    async def scenario():
        requests=[]
        def respond(request):
            requests.append(json.loads(request.content))
            return cloudflare_result({'recipes':[RECIPE]})
        ingredients=('rice','tomato','onion','milk','egg','spinach') if mode=='parallel' else ('rice','tomato')
        data=GenerationInput(ingredients,(),(),**(
            {'requested_dish':'Tomato rice','requested_servings':2} if mode=='weekly' else {}))
        async with httpx.AsyncClient(transport=httpx.MockTransport(respond)) as client:
            recipes=await CloudflareRecipeProvider(client,account_id='0'*32,api_token='synthetic').generate(data)
        assert recipes==[RECIPE]
        assert requests
        for request in requests:
            fields=request['response_format']['json_schema']['properties']['recipes']['items']['properties']
            steps=fields['s' if mode=='parallel' else 'steps']
            assert steps.get('minItems',0)>=1,'Provider schema must exclude an empty preparation list'
            pattern=steps['items'].get('pattern','')
            for invalid in ('','   ','\n\t'):
                assert re.search(pattern,invalid) is None,'Reported empty/whitespace step is still allowed by the provider schema'
            for usable in ('Cook the rice.','Sauté the fish.','\nServe warm.'):
                assert re.search(pattern,usable) is not None,'Real nonblank Unicode instructions must remain usable'
    asyncio.run(scenario())
