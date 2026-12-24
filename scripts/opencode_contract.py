"""Offline command contract; no subprocess or live authorization."""
MODELS = frozenset({'opencode/deepseek-v4.1-flash-free', 'opencode/mimo-v2.6-flash-free'})

def build_command(model):
    if not isinstance(model, str) or model not in MODELS:
        raise ValueError('unapproved model')
    return ('opencode', 'run', '--standalone', '--format', 'json', '--model', model, 'Return the integer 89 only.')

def live_worker_allowed():
    return False
