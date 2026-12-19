# Eidolon 的 livekit-agents 分支

这个仓是 [livekit/agents](https://github.com/livekit/agents) 的 fork（`eidolon-os/livekit-agents`）。
Eidolon Channel 用它替代 PyPI 上的 `livekit-agents`，只为一件事：**`import livekit.agents` 不再顺带载入
Channel 用不到的重库**（openai SDK、PyAV，以及 Linux forkserver 里 LiveKit 自带的 VAD/EOT 模型）。
行为、接口、依赖声明都和官方同版本一致。

背景与取舍见 eidolon 主仓 `docs/跨系统/安装版主机逐服务瘦身-分析与分步方案-20261219.md` 第 7 步。

## 规矩

- **只改 `livekit-agents/` 这一个包**，插件目录（`livekit-plugins/`）一律不碰，插件照用 PyPI 的。
- **补丁只做「延迟导入」**：把模块顶层的 import 挪进函数，或用 PEP 562 模块 `__getattr__` 按名取。
  不改行为、不改接口、不顺手重排格式；一处一个提交。
- 改动的行带标记注释 `# eidolon: lazy import`（补丁 3 是 `# eidolon: preload opt-out`），
  `git grep -n "# eidolon:"` 就能列出全部改动点。
- 提交说明写清：省多少（实测/推算）、为什么安全、上游状态。
- **我们自己的东西只放新文件**：本文件、`eidolon/`（导入测试、构建脚本）。官方文件里不加别的东西，
  `version.py` 也不改：版本号只在构建 wheel 时打进临时副本。

## 分支

| 分支 | 内容 |
|---|---|
| `main` | 只跟官方 `main`，不放我们的提交 |
| `eidolon/<官方版本>` | 从官方 tag `livekit-agents@<版本>` 开出，上面是补丁系列 + 本文件 + `eidolon/`。现行：`eidolon/1.7.1` |
| `proto/<版本>-<名>` | 量过但没定要不要带的原型，不进 `eidolon/*` |

**永远不把官方合并进我们的分支**。跟新版本＝从新 tag 开新分支，把补丁系列 rebase/cherry-pick 上去（见下文「同步官方」）。
旧分支保留，Channel 回退就是换回旧 wheel。

## 版本号

`eidolon/build_wheel.sh` 构建时把版本打成 `<官方版本>+eidolon.<N>`，如 `1.7.1+eidolon.4`：

- `<N>` = `git rev-list --count livekit-agents@<官方版本>..HEAD`，分支上每多一个提交就 +1；
- 本地版本段（`+…`）不影响区间比较：`1.7.1+eidolon.N` 同时满足 Channel 的 `>=1.7.1,<1.8` 和
  `livekit-plugins-openai 1.7.1` 的 `livekit-agents>=1.7.1`，插件不用跟着换；
- wheel 旁边生成同名 `.json`，记 sha256、对应 commit 和官方 tag；
- 只改 `EIDOLON.md`、`eidolon/` 的提交也会让 N 加一。`livekit-agents/` 没变就不必重出 wheel，
  Channel 里的 `.json` 记着它用的 wheel 实际出自哪个提交。

## 补丁清单（`eidolon/1.7.1`）

量法：macOS（M 系列，Python 3.13），新进程 `import livekit.agents` 后的 `ri_phys_footprint`，每项至少三次，
前后在同一批临时 venv 里比（官方 1.7.1 wheel vs 本分支 editable）。数字是**在前面补丁之上**的增量。

| # | 提交 | 改了什么 | 省多少 | 为什么安全 | 上游 |
|---|---|---|---|---|---|
| 1 | `11837f523` | `inference/__init__` 的 `LLM`/`LLMModels`/`LLMStream` 走模块 `__getattr__`；`voice/amd/detector` 只在建 `inference.LLM` 的分支里导入它 | **实测** 103–105 → 77.5–79 MB，模块 2242 → 1317，导入 0.66–0.75 → 0.46–0.50 s。openai SDK 不再载入 | `from livekit.agents.inference import LLM` 和 `inference.LLM` 照常可用、取到同一个对象（`eidolon/tests` 守着）；只有真建 `inference.LLM` 的会话才付这笔 | 官方分支 `jason/lazy-heavy-imports`（2026-11-04，未合入）做了同样的事；1.8.13+ 的 `ipc/_preload` 会逐名预载延迟导出（`eead8f554`） |
| 2 | `7e86e36a2` | `utils/codecs/decoder` 的 `av` 挪进 `_decode_loop`，`voice/recorder_io` 的挪进 `_encode_thread`；类型标注走 `TYPE_CHECKING` | **实测** 77.5–79 → 71.6–74 MB，模块 1317 → 1261，导入 → 0.34–0.36 s。PyAV 不再载入 | 只有解码非 PCM 音频流、开会话录音时才用 PyAV，那时在后台线程/任务里第一次导入；Channel 默认 TTS 是 PCM，音乐走 ffmpeg 可执行文件。注意 Linux forkserver 仍由 `worker.py` 显式预载 `av`，本补丁管不到那里 | 同上分支一并做了；1.9.6 里这两处还是顶层导入 |
| 3 | `330cc3756` | `inference/_warmup.py` 认 `LIVEKIT_AGENTS_PRELOAD_LOCAL_INFERENCE`：设成 `0/false/no/off` 就不在 forkserver 里预载 LiveKit 自带的 VAD 和 EOT | **实测**（Mac 上导入 `_warmup`）不设 +121.6 MB，设 `0` +0.0 MB（`init_eot` 占 119.7 MB）。只影响 Linux forkserver（Pi5 等）。Pi5 **实测**（channel `1cde9f4` 上机，`pi5-main-20261219-7`，三个补丁合起来）：forkserver Pss 181.8 → 70.7 MB，两个热备各 282.8 → 204.9 MB，Channel 合计 −298 MB | 不设开关时行为与官方完全相同；Channel 只在 `turn_policy.eot.provider != livekit_mini` 时设 `0`（它的 VAD、EOT 是自己的） | **官方 1.8.6+ 自带同名开关**（`ipc/_preload.py`），且删了 `_warmup.py`。升到 1.8.6 以上时**丢弃本补丁**，Channel 不用改 |

三个补丁加起来，Channel 入口 `eidolon.livekit.agent.server` 的导入（配合 Channel 端「openai 插件按配置注册」）：
**实测** 121 → 约 97.5 MB，模块 2488 → 1646；主进程（导入 + 注册插件，不用 direct LLM 时）130.7–138.7 → 约 105 MB。
数字波动较大，以分析文档里的实施记录为准。

## 原型：遥测 SDK 延迟导入（`proto/1.7.1-otel-lazy`，不采用）

提交 `7c8854df0`。`telemetry/traces.py` 顶层导入 requests、OTel SDK、三个 OTLP/HTTP 导出器（约 300 个模块），
只有接 LiveKit Cloud 观测（`_setup_cloud_tracer`）时才用。原型把四个继承 SDK/requests 的类原样挪进新文件
`telemetry/_eidolon_otel_sdk.py`，`traces.py` 在第一次用到时把名字填回本模块（`mock.patch("…traces.X")` 照样生效）。

- **实测**：71.6–74 → 67.0–67.4 MB，模块 1261 → 957，导入 → 0.29 s；LiveKit 单元测试前后同为 2006 passed，失败名单逐条相同。
- **代价**：`traces.py` 是官方改得最勤的文件（1.7.1 → 1.8.13 增 1010 行、删 260 行，又多了几个同类子类），
  每次同步都要重做，不是机械解冲突。
- 不采用（用户 12-19 定：不需要），也不给官方提 PR。分支留着备查。

## 测试

```bash
# 我们的导入测试：import 后 openai/av 不在 sys.modules、延迟名能取到、解码时才载 av、预载开关生效
python -m pytest eidolon/tests -p no:cacheprovider -o addopts=""

# 官方单元测试（需去掉代理环境变量，httpx 不认 socks）
env -u all_proxy -u ALL_PROXY -u http_proxy -u https_proxy -u HTTP_PROXY -u HTTPS_PROXY \
  python -m pytest --unit -n 8 -p no:cacheprovider \
  -o addopts="--import-mode=importlib --ignore=examples -p tests.concurrency"
```

基线（1.7.1，本机缺 rime/google/aws 等插件包）：官方 wheel 与本分支都是 **2006 passed, 3 failed, 12 errors**，失败名单逐条相同。
`eidolon/tests` 在官方 wheel 上跑会有 6 项失败——这正是它该守住的东西。

## 构建

```bash
eidolon/build_wheel.sh     # 输出 eidolon/dist/livekit_agents-<版本>+eidolon.<N>-py3-none-any.whl 和同名 .json
```

只从已提交的树构建（`livekit-agents/` 有未提交改动会拒绝）。产物文件清单与 PyPI 同版本 wheel 逐个相同（1.7.1 已核对）。
Channel 的用法：wheel 放在 `eidolon_channel/third_party/livekit-agents/`，由 `[tool.uv.sources]` 的 path 源接入
（channel `1cde9f4` 起，`1.7.1+eidolon.6`），换版本的步骤见那里的 README。上机实测见 eidolon 主仓分析文档第 7 步。

## 同步官方新版本

检出来自 eidolon-manifest 的 `repo sync`（`vendor/livekit-agents`）时，只有 `github` 一个远端，先补上官方远端，并禁止往官方推：

```bash
git remote add upstream https://github.com/livekit/agents.git
git remote set-url --push upstream DISABLED-do-not-push-to-upstream
git fetch upstream --tags
```

以升到 `X.Y.Z` 为例：

1. `git fetch upstream --tags && git fetch upstream main:refs/remotes/upstream/main`，`git push origin upstream/main:main`（推送由人做）。
2. 开新分支：`git switch -c eidolon/X.Y.Z livekit-agents@X.Y.Z`。
3. 把补丁系列搬过去：`git cherry-pick livekit-agents@<旧版本>..eidolon/<旧版本>`（或 `git rebase --onto livekit-agents@X.Y.Z livekit-agents@<旧版本> <临时分支>`）。逐个处理：
   - 官方已做了同样的事 → **丢弃**该补丁（`git cherry-pick --skip`），在上表「上游」栏记下；
   - 冲突 → 按新代码**重做**同一件事（看 `# eidolon:` 标记和提交说明），不要硬解冲突；
   - 本文件和 `eidolon/` 是新文件，不会冲突。
4. `git grep -n "# eidolon:"` 核对改动点都在。
5. 跑 `eidolon/tests` 和官方单元测试，失败名单与官方同版本 wheel 对比。按需调整 `eidolon/tests` 里的模块数预算。
6. 重新量（同一方法），更新上表。
7. `eidolon/build_wheel.sh` 出 wheel，交 Channel 换上，跑 Channel 全量测试。

### 演练记录：1.7.1 → 1.9.6（2026-12-19，未采用，只为验证流程）

- 补丁 2：干净套上。
- 补丁 3：modify/delete 冲突（官方删了 `_warmup.py`）→ 丢弃，官方 `ipc/_preload.py` 原生认同一个环境变量。
- 补丁 1：两处冲突，需按新代码重做，但会更简单：1.9.6 的 `amd/detector` 已改成运行时取 `inference.LLM`，
  模块 `__getattr__` 自动接住，detector 可能不用改；新增的 `inference/responses`（也导入 openai，且必须在 `.llm` 之后导入）要一并延迟。
- 另注意：1.9.6 的 `ipc/_preload.py` 在 forkserver 里**主动** `import av`，Linux 上要省 PyAV 得另看那一处。
- 1.8.13 起有 `ipc/_preload_freeze`（forkserver 预载后 `gc.freeze()`），与瘦身方案第 6 步相关。

## 上游状态（2026-12-19）

- 官方 `main` 仍在 `import livekit.agents` 时载入 openai SDK、PyAV、OTel SDK。
- `jason/lazy-heavy-imports`（`210a379a8`，"perf(agents): start workers without the openai SDK or PyAV"）未合入。合入后补丁 1、2 可丢弃。
- `LIVEKIT_AGENTS_PRELOAD_LOCAL_INFERENCE`：1.8.6 起官方自带（`1e7484416`、`f741fe286`、`11cd0a0b5`）。
- 不给官方提 PR（用户 12-19 定）。官方合入同类改动后，对应补丁按上面的规矩丢弃。
