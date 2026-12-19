"""What `import livekit.agents` loads in Eidolon's build, and that what it defers still works.

Run against the installed (or editable) package, from the repository root:

    python -m pytest eidolon/tests -p no:cacheprovider -o addopts=""

Each check runs in a fresh interpreter, so nothing this process imported counts.
"""

from __future__ import annotations

import json
import os
import subprocess
import sys
from pathlib import Path

import pytest

REPO = Path(__file__).resolve().parents[2]

#: Loaded only where a session uses them (EIDOLON.md, patches 1-2).
NEVER_ON_IMPORT = ("openai", "av")

#: `import livekit.agents` on 1.7.1 with patches 1-3: 1261 modules, macOS arm64, Python 3.13
#: (was 2242). The budget leaves room for platform differences and catches a heavy library
#: creeping back in; re-measure it when rebasing onto a new upstream tag.
MODULE_BUDGET = 1400


def _run(code: str, env: dict[str, str] | None = None) -> str:
    result = subprocess.run(
        [sys.executable, "-I", "-c", code],
        capture_output=True,
        text=True,
        timeout=300,
        env={**os.environ, **(env or {})},
        check=True,
    )
    return result.stdout.strip().splitlines()[-1]


def test_import_leaves_the_heavy_libraries_out() -> None:
    loaded = json.loads(
        _run(
            "import json, sys, livekit.agents;"
            f"print(json.dumps({{'heavy': [m for m in {NEVER_ON_IMPORT!r} if m in sys.modules],"
            " 'modules': len(sys.modules)}))"
        )
    )
    assert loaded["heavy"] == []
    assert loaded["modules"] <= MODULE_BUDGET, loaded["modules"]


def test_the_server_entry_points_leave_them_out_too() -> None:
    # what a worker process imports before it registers: the CLI and the server
    out = _run(
        "import sys, livekit.agents.cli, livekit.agents.worker, livekit.agents.voice;"
        f"print([m for m in {NEVER_ON_IMPORT!r} if m in sys.modules])"
    )
    assert out == "[]"


def test_the_deferred_inference_names_resolve_to_the_same_objects() -> None:
    out = _run(
        "from livekit.agents import inference;"
        "from livekit.agents.inference import llm, LLM, LLMModels, LLMStream;"
        "print(LLM is llm.LLM and LLMStream is llm.LLMStream and LLMModels is llm.LLMModels"
        " and all(getattr(inference, n) is not None for n in inference.__all__))"
    )
    assert out == "True"


def test_decoding_loads_pyav_on_the_first_stream() -> None:
    opus = REPO / "tests" / "change-sophie.opus"
    out = _run(
        "import asyncio, sys\n"
        "from livekit.agents.utils.codecs import AudioStreamDecoder\n"
        "async def main():\n"
        "    before = 'av' in sys.modules\n"
        "    dec = AudioStreamDecoder(sample_rate=48000, num_channels=1)\n"
        f"    dec.push(open({str(opus)!r}, 'rb').read())\n"
        "    dec.end_input()\n"
        "    frames = [f async for f in dec]\n"
        "    await dec.aclose()\n"
        "    print(before, 'av' in sys.modules, len(frames) > 0)\n"
        "asyncio.run(main())\n"
    )
    assert out == "False True True"


_WARMUP = """
import json
import livekit.local_inference as li
calls = []
li.init_vad = lambda: calls.append("vad")
li.init_eot = lambda: calls.append("eot")
import livekit.agents.inference._warmup
print(json.dumps(calls))
"""


@pytest.mark.parametrize(
    "value,expected",
    [
        (None, ["vad", "eot"]),
        ("1", ["vad", "eot"]),
        ("0", []),
        ("false", []),
        (" Off ", []),
    ],
)
def test_the_forkserver_preload_honours_the_upstream_switch(
    value: str | None, expected: list[str]
) -> None:
    env = dict(os.environ)
    env.pop("LIVEKIT_AGENTS_PRELOAD_LOCAL_INFERENCE", None)
    if value is not None:
        env["LIVEKIT_AGENTS_PRELOAD_LOCAL_INFERENCE"] = value
    result = subprocess.run(
        [sys.executable, "-I", "-c", _WARMUP],
        capture_output=True,
        text=True,
        timeout=300,
        env=env,
        check=True,
    )
    assert json.loads(result.stdout.strip().splitlines()[-1]) == expected
