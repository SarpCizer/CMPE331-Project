"""A 429 needs safe numeric context; never echo provider bodies or credentials."""
import asyncio
import logging

import httpx
import pytest

from fridgely_recipes.provider import CloudflareRecipeProvider
from fridgely_recipes.service import GenerationInput


@pytest.mark.parametrize(('payload', 'code', 'reason'), [
    ({'errors': [{'code': 3036, 'message': 'synthetic-private-message'}]}, '3036', 'daily_quota'),
    ({'errors': [{'code': 3040, 'message': 'synthetic-private-message'}]}, '3040', 'capacity'),
    ({'errors': [{'code': 4999, 'message': 'synthetic-private-message'}]}, '4999', 'other'),
    ({'errors': [{'code': True, 'message': 'synthetic-private-message'}]}, 'unknown', 'unknown'),
    ({'errors': [{'code': '3036\nsynthetic-private-message'}]}, 'unknown', 'unknown'),
    ({'errors': [{'code': 3036.0}]}, 'unknown', 'unknown'),
    ({'errors': [{'code': 999999999999999999999}]}, 'unknown', 'unknown'),
    ({'errors': ['synthetic-private-message']}, 'unknown', 'unknown'),
    ({'errors': [{'message': 'synthetic-private-message'}]}, 'unknown', 'unknown'),
    ({'errors': [{'code': 3036}], 'padding': 'x' * 17000}, 'unknown', 'unknown'),
    (None, 'unknown', 'unknown'),
], ids=['daily-quota', 'capacity', 'other-code', 'boolean', 'injected-string',
        'float', 'oversized-code', 'invalid-errors', 'missing-code', 'oversized-body', 'html-body'])
def test_429_retains_only_bounded_numeric_diagnostics(payload, code, reason, caplog):
    calls = []

    async def scenario():
        def respond(request):
            calls.append(request)
            if payload is None:
                return httpx.Response(429, text='synthetic-private-message <html>')
            return httpx.Response(429, json=payload)

        async with httpx.AsyncClient(transport=httpx.MockTransport(respond)) as client:
            provider = CloudflareRecipeProvider(client, account_id='0' * 32,
                                                api_token='synthetic-private-credential')
            with pytest.raises(RuntimeError, match='temporarily unavailable'):
                await provider.generate(GenerationInput(('rice',), (), ()))

    with caplog.at_level(logging.WARNING, logger='fridgely_recipes.provider'):
        asyncio.run(scenario())
    assert len(calls) == 1, 'A 429 must not trigger an immediate retry burst'
    warnings = '\n'.join(r.getMessage() for r in caplog.records
                         if r.name == 'fridgely_recipes.provider')
    assert f'upstream_code={code} reason={reason}' in warnings
    for forbidden in ('synthetic-private-message', 'synthetic-private-credential',
                      'Authorization', 'Bearer', '0' * 32, 'padding'):
        assert forbidden not in warnings
