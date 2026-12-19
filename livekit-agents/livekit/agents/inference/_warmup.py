"""Side-effect module: imported in the forkserver preload list so the
native ``livekit-local-inference`` model singletons are loaded inside the
forkserver process. Child job processes then inherit the resident weight
pages via COW.
"""

import os  # eidolon: preload opt-out

import livekit.local_inference as _li

# eidolon: preload opt-out -- the same switch as upstream's ipc._preload (1.8.6+): a falsy
# LIVEKIT_AGENTS_PRELOAD_LOCAL_INFERENCE skips both models; unset preloads them as before.
_preload = os.environ.get("LIVEKIT_AGENTS_PRELOAD_LOCAL_INFERENCE", "")
if _preload.strip().lower() not in ("0", "false", "no", "off"):
    _li.init_vad()
    _li.init_eot()
