"""Live SSE streaming test against Railway production."""
import sys, time
sys.path.insert(0, '.')
from api.auth import generate_test_token
import requests

BASE = 'https://nevup-ai-engine-production.up.railway.app'
TOKEN = generate_test_token('f412f236-4edc-47a2-8f54-8763a6ed2ce8', 'Alex Mercer')
HEADERS = {'Authorization': f'Bearer {TOKEN}'}
SESSION = '4f39c2ea-8687-41f7-85a0-1fafd3e976df'

print('Testing live SSE streaming...')
start = time.time()
r = requests.get(
    f'{BASE}/sessions/{SESSION}/coaching',
    headers=HEADERS,
    stream=True,
    timeout=30,
)
print(f'HTTP Status: {r.status_code}')
ct = r.headers.get('content-type', '')
print(f'Content-Type: {ct}')

has_token = False
has_done = False
first_chunk_time = None
all_text = []

for chunk in r.iter_content(chunk_size=64):
    if first_chunk_time is None:
        first_chunk_time = time.time()
    text = chunk.decode('utf-8', errors='replace')
    if 'event: token' in text:
        has_token = True
    if 'event: done' in text:
        has_done = True
    all_text.append(text)
    if has_done:
        break

ttfb = round((first_chunk_time - start) * 1000) if first_chunk_time else 99999
full = ''.join(all_text)

print(f'TTFB: {ttfb}ms')
print(f'Has event:token: {has_token}')
print(f'Has event:done: {has_done}')
print(f'Total chunks received: {len(all_text)}')
print()
print('--- First 300 chars of stream ---')
print(full[:300])
