# Generation: OpenRouter chat (DeepSeek V3.2); old Gemini cache entries are reused read-only. Jev decisions. Disk caches, keys never printed.
import json, os, time, hashlib, socket, urllib.request, urllib.error
from concurrent.futures import ThreadPoolExecutor, TimeoutError as _FutureTimeout
GEN, OLD, CACHE = 'deepseek/deepseek-v3.2', 'gemini-2.5-flash', 'data/llm'
os.makedirs(CACHE, exist_ok=True)
# Per-call LLM watchdog. urllib's socket timeout only bounds a SINGLE blocking read, so a server
# that trickles bytes (or a stalled keep-alive) can keep one call alive far past the intended cap --
# in phase 1 a single OpenRouter call hung ~13 min and wedged the whole run. We run each HTTP attempt
# in a worker thread and enforce a HARD wall-clock deadline via future.result(); the socket timeout
# stays a backstop so the abandoned thread eventually unwinds. Both the per-attempt cap (LLM_TIMEOUT)
# and the bounded retry count (LLM_RETRIES) are env-configurable; retries are finite so a stuck or
# slow endpoint can never hang the run forever.
LLM_TIMEOUT = float(os.environ.get('LLM_TIMEOUT', 180))        # hard wall-clock cap per attempt (seconds)
LLM_RETRIES = max(1, int(os.environ.get('LLM_RETRIES', 4)))    # bounded retries on transient failure / timeout
_POOL = ThreadPoolExecutor(max_workers=16)

# ---- provider routing: OpenRouter (default) or Akash ML ('akashml:' model-id prefix) ----
# A model id prefixed with 'akashml:' is served by Akash ML (api.akashml.com, OpenAI-compatible)
# with $AKASHML_API_KEY; everything else stays on OpenRouter with $OPENROUTER_API_KEY. Keys are
# read from the env per call and never printed.
def _provider(model):
    if model.startswith('akashml:'):
        return model[len('akashml:'):], 'https://api.akashml.com/v1/chat/completions', 'AKASHML_API_KEY'
    return model, 'https://openrouter.ai/api/v1/chat/completions', 'OPENROUTER_API_KEY'

def _attempt(url, body, key_env='OPENROUTER_API_KEY'):
    req = urllib.request.Request(url, json.dumps(body).encode(),
          {'Content-Type': 'application/json', 'Authorization': 'Bearer ' + os.environ[key_env]})
    with urllib.request.urlopen(req, timeout=LLM_TIMEOUT) as resp:
        return json.load(resp)

def post(url, body, key_env='OPENROUTER_API_KEY'):
    last = None
    for i in range(LLM_RETRIES):
        fut = _POOL.submit(_attempt, url, body, key_env)
        try:
            return fut.result(timeout=LLM_TIMEOUT)      # HARD per-attempt wall-clock cap
        except urllib.error.HTTPError as e:
            if e.code in (400, 401, 402, 403, 404): raise   # 402 == out of credit -> stop, never retry
            last = e; time.sleep(min(2 ** i, 30))
        except _FutureTimeout:
            last = TimeoutError('LLM call exceeded %.0fs wall-clock' % LLM_TIMEOUT)
            time.sleep(min(2 ** i, 30))
        except (urllib.error.URLError, TimeoutError, socket.timeout) as e:
            last = e; time.sleep(min(2 ** i, 30))
    raise RuntimeError('openrouter failed after %d attempts (%s)' % (LLM_RETRIES, type(last).__name__ if last else 'unknown'))
def _chat(model, prefix, dynamic, temp):
    """One chat call, routed to the right provider by the model id (see _provider). When a static
    `prefix` is given and the model is an Anthropic model, the prefix is sent as a separate content
    block with cache_control: ephemeral so the big static SYS+source head (shared across a case's
    turns) is prompt-cached (~80%% input-cost cut on it). Behavior is otherwise identical to sending
    `prefix + dynamic` as one string. Reasoning models (Qwen4/Ergo on Akash ML) put the answer in
    message.content; if that is empty we fall back to message.reasoning_content so a turn is never
    silently blank."""
    clean, url, key_env = _provider(model)
    if prefix and 'anthropic' in clean:
        content = [{'type': 'text', 'text': prefix, 'cache_control': {'type': 'ephemeral'}},
                   {'type': 'text', 'text': dynamic}]
    else:
        content = (prefix or "") + dynamic
    r = post(url, {'model': clean, 'temperature': temp, 'messages': [{'role': 'user', 'content': content}]}, key_env)
    msg = r['choices'][0]['message']
    out = msg.get('content')
    if not out:
        out = msg.get('reasoning_content') or msg.get('reasoning') or ''
    return out, r.get('usage')

def gen_model(model, prompt, temp=0, prefix=None):  # OpenRouter chat for an explicit model id; disk-cached under data/llm/
    # Disk key hashes the FULL logical prompt (prefix+prompt) so keys match the pre-caching single-string form.
    full = (prefix or "") + prompt
    key = f'{CACHE}/{hashlib.sha1((model + full + (f"|t{temp}" if temp else "")).encode()).hexdigest()}.json'
    if os.path.exists(key): return json.load(open(key))['text']
    if os.environ.get('CACHE_ONLY'): raise RuntimeError('not cached (CACHE_ONLY)')
    text, usage = _chat(model, prefix, prompt, temp)
    json.dump({'text': text, 'usage': usage, 'model': model}, open(key, 'w')); return text
def gen(prompt, temp=0):
    key = lambda m: f'{CACHE}/{hashlib.sha1((m + prompt + (f"|t{temp}" if temp else "")).encode()).hexdigest()}.json'
    for m in (OLD, GEN):
        if os.path.exists(key(m)): return json.load(open(key(m)))['text']
    if os.environ.get('CACHE_ONLY'): raise RuntimeError('not cached (CACHE_ONLY)')
    r = post('https://openrouter.ai/api/v1/chat/completions', {'model': GEN, 'temperature': temp, 'messages': [{'role': 'user', 'content': prompt}]})
    text = r['choices'][0]['message']['content']; json.dump({'text': text, 'usage': r.get('usage')}, open(key(GEN), 'w')); return text

def jev(state, questions):  # OpenRouter Jev decisions API, cached; returns answers dict
    p = f'data/jev/{hashlib.sha1(json.dumps([state, questions], sort_keys=True).encode()).hexdigest()}.json'
    os.makedirs('data/jev', exist_ok=True)
    if os.path.exists(p): return json.load(open(p))['answers']
    r = post('https://openrouter.ai/api/alpha/decisions', {'model': '~typesafe/jev-latest', 'state': state, 'questions': questions})
    json.dump(r, open(p, 'w')); return r['answers']
