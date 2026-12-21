# 接入业务工具

在 MCP 服务目录下操作。先按[运行与配置](guide.md)准备 Python 和 uv，Windows 使用 [PowerShell 脚本](../windows/README.md)。下面以订单查询为例，完整的多数据源实现见[设备巡检示例](../examples/equipment/README.md)。

## 声明并注册工具

在 `src/app/modules/order/mcp.py` 声明模块配置和工具。工具名称在整个服务内唯一。

```python
from pydantic import Field
from app.extensions import ModuleContext, ModuleSettings, ToolMetadata, ToolRegistry


class OrderSettings(ModuleSettings):
    max_items: int = Field(default=50, ge=1, le=1000)


def register_tools(tools: ToolRegistry, context: ModuleContext[OrderSettings]):
    @tools.tool(metadata=ToolMetadata(read_only=True))
    def order_limit() -> int:
        """查询单次订单处理上限。"""
        return context.settings.max_items
```

在 `src/app/modules/order/module.py` 定义模块。

```python
from app.extensions import ModuleDefinition
from .mcp import OrderSettings, register_tools

module = ModuleDefinition("order", register_tools, settings_type=OrderSettings)
```

在 `src/app/modules/application.py` 导入 `from .order.module import module as order`，将 `order` 加入 `BusinessApp` 的 `modules` 元组。若只保留订单模块，使用 `application = BusinessApp(modules=(order,))`。

## 配置与验证

在 `.env.local`、`.env.test` 和 `.env.production` 中同步加入以下配置。真实凭据只通过进程环境或私有 `.env.<环境>.local` 注入。

```ini
# 每次允许处理的订单上限，单位条，默认 50，非敏感。
ORDER_MAX_ITEMS=50
```

1. 将业务逻辑放入 `service.py`，按[模块边界](structure.md)注册外部客户端，遵守[结果契约](results.md)、[访问控制](access.md)和[调用审计](observability.md)要求。
2. 替换 demo 时同步移除其注册、源码、配置及注释，按模块边界说明替换专测和快照。为业务工具补充协议测试，用官方客户端验证 `initialize`、`tools/list`、`tools/call` 和错误返回。
3. 增删工具或变更契约时提升三份配置中的 `APP_SERVICE_VERSION`。定义版本与 `application.json` 的软件版本相互独立。审阅契约后，用服务虚拟环境的 Python 执行 `python scripts/contract_snapshot.py --snapshot tests/contracts/order-tools.json --write`。日常检查去掉 `--write`。
4. 执行 `bash ./verify.sh`，本地启动后检查 `/health/readiness` 并调用 `order_limit`，默认应返回 50。默认直连 `/mcp`，无需 Nacos。

## 可选的 Nacos 注册

在私有配置中启用 `NACOS_ENABLED`，按[注册配置](guide.md#nacos-注册)填写地址、命名空间 ID 和凭据。确保主端口和 gRPC 端口（主端口加 1000）可达，`MCP_ALLOWED_HOSTS` 覆盖登记给调用方的地址和端口。

启动后检查 `/health/readiness` 中的 `capabilities.nacos` 为 `ready`。在调用端配置发现凭据和入口令牌后，用实际定义版本替换下例中的 `1.1.0`，按版本发现并调用工具。

```bash
python scripts/verify_nacos.py --env test --version 1.1.0 --tool order_limit --args '{}' --expect '50'
```
