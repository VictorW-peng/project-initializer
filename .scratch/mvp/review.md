# 评审记录

## 评审摘要

- 当前轮次　2 / 3
- 本次操作　增量复审
- 评审结论　正式评审通过（适用版本：`master` 当前未提交工作区，含第 1 轮修复与回归测试）
- 未解决阻塞项　0 项
- 非阻塞建议　0 项（`R02` 至 `R05` 均已处理并核验）
- 必要验收　6 / 6（[spec.md](spec.md) 全部验收项已通过，本轮复跑 20/20 标准库测试与 wheel 打包验证均通过；验证限制见 `spec.md` 的“验证限制”）
- 下一步　结束评审，可进入人工验证测试并由用户决定何时提交工具仓初始版本

## 问题记录

| 编号 | 等级 | 状态 | 依据与触发条件 | 影响 | 验证方法 |
|---|---|---|---|---|---|
| `R01` | P1 | 已复验通过 | 依据：[设计文档](../../docs/design.md) §3.1/§3.2、[README.md](../../README.md) 交互向导与 Git 模式说明；[cli.py](../../src/project_init/cli.py#L110-L115)、[source.py](../../src/project_init/source.py#L125-L129)。<br>触发条件：执行 `project-init new --interactive --source-mode git`（或在交互向导中采用 `git` 模式），预览后输入 `y` 确认创建。`preview()` 先调用 `resolve(manifest, ..., work=None, mode="git")` 原地向 `manifest["sources"]["repos"]` 写入 `commit: None`；随后 `assembly.create()` 复用同一被修改的 `manifest` 再次调用 `resolve(..., work=work, mode="git")`，克隆取得真实提交后命中 `source.py:127` 校验 `repos[key]["commit"] != revision`（`None != <SHA>`），直接报错 `ERROR 已有 <key> 来源与当前提交不同，请提供原版本目录或 ref` 退出。现有 [test_cli.py](../../tests/test_cli.py#L62-L65) 仅测了输入 `n` 取消。 | 交互向导在 `--source-mode git` 下确认创建 100% 失败，核心用户路径不可用；在 `--source-mode local` 下也会重复解析并重复打印未提交提示。 | `preview()` 对 `manifest` 使用独立副本（或仅在确认后由 `assembly.create()` 写入 `sources.repos`），并在 `tests/test_cli.py` 补充 `--interactive --source-mode git` 输入 `y` 确认创建的集成测试，验证返回码 0、目录生成成功、`project-manifest.json` 记录真实 commit 且 `doctor` 通过。 |
| `R02` | P2 | 已处理（已核验） | [pyproject.toml](../../pyproject.toml#L15-L21) 将 `project_init.data` 指向仓库根目录 `.`，构建 wheel 时会将根目录启动脚本打包为 `project_init/data/project-init.py`。 | 不影响当前 CLI 入口和资源定位，但发行包夹带多余脚本，后续根目录若有临时 `.py` 文件也会被静默打入 wheel。 | 可选：将随包数据迁至独立包目录或在构建配置中排除根级 `.py`，重新核对 wheel 文件列表。 |
| `R03` | P2 | 已处理（已核验） | [cli.py](../../src/project_init/cli.py#L48-L49) 的 `capabilities()` 未清理逗号后空白，`--capabilities "agent, mcp"` 或交互输入 `agent, mcp` 会产生空项报错；[cli.py](../../src/project_init/cli.py#L58-L59) 在 `--config` 含 `"sources": null` 时抛出原始 `TypeError` 文案。 | 仅影响含空格逗号写法或手写 `null` 配置时的报错体验，不影响常规参数。 | 可选：清洗空白并过滤空段，对 `config["sources"] is None` 做判空或给出中文提示。 |
| `R04` | P2 | 已处理（已核验） | [doctor.py](../../src/project_init/doctor.py#L107-L119) 检查组件 `.env.*` 时，文件缺失在记录错误后仍直接调用 `value(path, ...)` 读取文件，触发 `FileNotFoundError` 被外层捕获并中止剩余检查。 | 缺失环境文件仍会返回非零退出码并报错，但无法一次报全后续组件的静态错误。 | 可选：在 `not path.is_file()` 时跳过该文件的值比对，继续检查其余项。 |
| `R05` | P2 | 已处理（已核验） | [root_assets.py](../../src/project_init/root_assets.py#L119-L122) 生成的 `deploy/nginx/default.conf` 中 Agent 路由已配置 `proxy_buffering off`、`proxy_cache off`、`proxy_read_timeout 60s`，尚未显式声明 `proxy_http_version 1.1;` 与 `proxy_set_header Connection "";`。 | 不影响静态配置检查与首版设计要求；真实 Nginx SSE 部署时 HTTP/1.0 默认代理可能影响长连接流式稳定性。 | 可选：在 Agent 代理块补充 HTTP/1.1 透传指令。 |

## 评审历史

### 第 1 轮 · 首次评审

- 比较基准与交付版本　分支 `master` 尚无历史提交，评审对象为当前全部未提交工作区交付物（`AGENTS.md`、`README.md`、`pyproject.toml`、`project-init.py`、`sources.default.json`、`manifests/*.json`、`templates/**`、`src/project_init/**`、`tests/*.py`、`.gitignore`、`.gitattributes`、`.scratch/mvp/spec.md`）。工作区另存在已忽略的 `.codex-temp/mvp-e2e-1221/`。
- 检查范围与证据　对照 [设计文档](../../docs/design.md)、[spec.md](spec.md) 与 [AGENTS.md](../../AGENTS.md) 全量审阅全部源码、六套模板清单、渲染模板与测试用例；在 Windows Python 3.13 环境实测：
  1. 完整标准库测试 `PYTHONPATH=src python -B -m unittest discover -s tests -v`：**17/17 通过**（91.3s）。
  2. 额外端到端探针：4 种 `flat` 服务真实 `git commit`（`.env.*` / `.env.example` 跟踪与忽略正确）；`java-react`、`python-react` 全栈单仓全量 Markdown 相对链接检查（0 断链）；自定义端口 + `/tools/` 下 `java-react` / `python-react` 依次 `add agent`、`add algorithm`、`add mcp` + `doctor` 全通过；`3d-app` 数字开头 ID 搭配 `mcp` 与 `java-react + agent` 通过；`none + agent` 追加 `mcp` 与 `algorithm` 通过；wheel 构建及跨目录解包执行 `--dry-run` 通过。
  3. 复现缺陷：执行 `new --interactive --source-mode git --sources <file:// 镜像>` 并输入 `y` 确认，稳定返回码 1 并报 `ERROR 已有 agent 来源与当前提交不同，请提供原版本目录或 ref`（`R01`）。
- 结论与依据　**评审未通过**。整体实现简洁扎实、严格遵守纯标准库与离线零侵入边界、对六套真实模板的导出与接线细节还原度高；但存在 1 项 P1 阻塞缺陷 `R01`（交互式 Git 模式确认创建必败），需修复并补回归测试后复审。另记录 4 项非阻塞改进建议 `R02`–`R05`。

### 第 2 轮 · 增量复审

- 比较基准与交付版本　以上轮未提交工作区为基准，复审本轮改动文件：[cli.py](../../src/project_init/cli.py)、[source.py](../../src/project_init/source.py)、[assembly.py](../../src/project_init/assembly.py)、[doctor.py](../../src/project_init/doctor.py)、[root_assets.py](../../src/project_init/root_assets.py)、[pyproject.toml](../../pyproject.toml)、`setup.py`（旧版构建脚本，现已移除）、[test_cli.py](../../tests/test_cli.py)、[test_assets.py](../../tests/test_assets.py) 及 [spec.md](spec.md)。上游三仓保持干净未改动。
- 检查范围与证据　逐项复查 `R01` 修复实现与 `R02`–`R05` 顺带改动，并独立复跑验证：
  1. `R01`：`preview()` 改为对 `deepcopy(manifest)` 执行预览；`git` 模式确认后使用未污染的原始 `manifest` 执行浅克隆并写入真实提交；`local` 模式复用已预览的提交（`use_local_plan=True`）且不重复触发 `rev-parse` 与脏仓提示；另单独验证普通目录（无 `.git`）交互确认创建返回码 0。
  2. 全量标准库测试 `PYTHONPATH=src python -B -m unittest discover -s tests -v`：**20/20 通过**（93.8s），含新增 `test_interactive_git_confirm`、`test_interactive_local_resolves_once`、`test_capabilities_whitespace_and_null_sources` 及扩展后的 `test_combined_services`、`test_full_stack`。
  3. `R02`–`R05` 核验：`pip wheel --no-build-isolation --no-deps` 生成的 wheel 共 40 项，`project_init/data/` 下无任何 `.py` 文件；逗号+空格能力输入与 `sources: null`、缺失环境文件持续检查、Nginx Agent 代理块 HTTP/1.1 透传指令均已通过测试验证。
- 结论与依据　**正式评审通过**。所有阻塞项（`R01`）已修复并复验通过，4 项 P2 建议亦已妥善处理，无新引入回归，工具已可交付人工验证使用。
