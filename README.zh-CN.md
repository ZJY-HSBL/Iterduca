<p align="center">
  <img src="docs/branding/logo.png" alt="Iterduca logo" width="420">
</p>

# Iterduca

Iterduca 是使用 Python 和 PyQt6 编写的 Windows Mihomo 客户端，可以管理配置文件、订阅、代理组、连接、TUN 和内核进程。

[下载 v1.10.0](https://github.com/ZJY-HSBL/Iterduca/releases/tag/v1.10.0) · [English README](README.md)

## 界面预览

以下截图由 Windows GitHub Runner 直接启动真实 PyQt6 程序后生成，不是概念图。截图仅使用固定演示数据，不包含真实订阅 URL、节点凭据、流量记录或连接信息。

### Overview

![Iterduca Overview](docs/screenshots/overview.png)

### Proxies

![Iterduca Proxies](docs/screenshots/proxies.png)

### Connections

![Iterduca Connections](docs/screenshots/connections.png)

### Settings

![Iterduca Settings](docs/screenshots/settings.png)

### 快速切换（Ctrl+K）

![Iterduca Quick Switcher](docs/screenshots/quick-switcher.png)

按 **Ctrl+K** 或点击侧边栏搜索按钮，可以按照页面名称或分组查找并跳转。较小窗口下，左侧导航支持滚动。

桌面应用层为独立实现，通过 Core Adapter 与 Mihomo 交互，并将界面、配置与内核进程分开。

## v1.10.0 更新亮点

- 会话隔离的后台 Controller 查询与有界网络任务，停止或重启后丢弃过期结果。
- 显式内核生命周期与有次数限制的异常恢复。
- 配置和订阅操作串行化，备份预校验与写入异常回滚。
- 单任务更新控制、安装包版本绑定与内核候选文件预验证。
- Connections 改用模型/视图架构，缓存搜索键、数值排序及刷新后的选中项恢复。

### 实测性能

| 指标 | 优化前 | 优化后 |
|---|---:|---:|
| 1,000 条连接加载 | 75.83 ms | 6.56 ms |
| 10,000 条连接加载 | 658.51 ms | 58.98 ms |
| 10,000 条连接过滤 | 102.18 ms | 0.92 ms |
| 10,000 条连接客户端 RSS | 157.05 MiB | 97.62 MiB |

测试环境为 Windows Server 2025 Runner、Python 3.12、Mihomo v1.19.34，使用合成连接快照与 Qt 离屏渲染。数据来自两次独立 CI 运行，并非所有桌面设备的性能保证。参见[优化前](https://github.com/ZJY-HSBL/Iterduca/actions/runs/47647622421)、[优化后](https://github.com/ZJY-HSBL/Iterduca/actions/runs/47648458037)及[复现说明](docs/RUNTIME-ACCEPTANCE.md)。

## 已有功能

- 配置：导入 YAML、管理订阅及更新、运行时覆写、备份和恢复。
- 连接与代理：代理组切换、测速、连接过滤、规则和 Provider 管理、DNS 查询。
- Windows：系统代理、TUN、系统托盘、开机启动和内核生命周期管理。
- 发布与更新：Windows 安装包、便携版、校验文件及经校验的内核和应用更新。

<details>
<summary>完整功能清单</summary>

- Ctrl+K 页面快速切换，支持按名称或分组进行不区分大小写的搜索
- 分组侧边栏在小尺寸窗口下可滚动，避免菜单被遮挡
- 快速切换弹窗支持回车打开、Esc 关闭
- 五张 Windows 原生 PyQt6 界面截图（使用无敏感信息的演示数据）
- 订阅下载流式大小限制与公开安全策略

- PyQt6 桌面客户端与深色界面
- YAML 配置导入与本地管理
- 原始 Profile 保持不变，运行时单独生成配置
- Mihomo Core 启动、停止与日志读取
- 本地 Controller API 与随机 Secret
- Rule / Global / Direct 模式实时切换
- 代理组读取与节点切换
- 单节点延迟测试与当前代理组批量测速
- Connections 实时连接查看、单连接关闭与全部关闭
- Rules 规则表格与客户端过滤
- 订阅 URL 导入、原位更新与一键更新全部订阅
- Runtime YAML 覆写编辑器与嵌套 deep-merge
- Connections 页面可见时自动刷新
- Windows TUN 管理页面、管理员权限状态与 UAC 提权重启
- 支持 mips / system / gvisor / mixed 四种 TUN 协议栈
- TUN Auto Route、出口网卡自动检测、DNS Hijack 与 Strict Route 控制
- 可选绕过私网与链路本地网段，保留局域网访问
- 每次启动 Core 前执行 Mihomo `-t` 完整配置预检
- TUN 安全降级：停止 Core、关闭 TUN、回到普通代理模式
- TUN 运行时不会额外叠加 Windows WinINet 系统代理
- 单实例运行与本地 IPC 唤醒，避免重复启动多个 Core
- Windows 开机启动，支持后台直接驻留系统托盘
- 自动从应用目录、当前目录和 PATH 查找 Mihomo Core
- Settings 中一键检测 Mihomo 版本
- Windows 打包 EXE 写入正式文件版本信息
- Release 同时生成独立 EXE、Portable ZIP 与 SHA256SUMS
- Rule Providers 页面，支持刷新、单个更新和批量更新
- Overview 实时显示 Mihomo Core 内存占用
- Profile 安全删除；删除活动配置时先停止 Core
- 删除 Profile 时同步清理对应订阅元数据
- 订阅请求 User-Agent 自动跟随 Iterduca 当前版本
- Proxy Providers 页面，支持刷新、单个更新、批量更新和健康检查
- Provider 表格显示节点总数与当前可用节点数
- Tools 页面支持清理 DNS Cache 与 Fake-IP Cache
- Rules 表格显示规则索引、启用/禁用状态和命中次数
- 支持当前 Mihomo 会话内临时启用/禁用单条规则
- DNS Query 支持 A / AAAA / CNAME / MX / TXT 查询
- Tools 中以结构化格式展示 DNS 返回结果
- 应用与 Core 日志持久化保存并自动轮转
- 程序重启后 Logs 页面恢复最近持久日志
- 支持日志导出与清空持久日志
- Connections 可查看选中连接的完整 Controller 原始详情
- Rules 可查看选中规则的完整 Controller 原始详情
- 基于 GitHub Releases 的只读更新检查与语义版本比较
- Windows 系统代理接管状态持久化与崩溃后安全恢复
- 配置/Profile 备份导出与受控恢复
- 隐私优先的诊断包：不包含 Profile、订阅 URL、Runtime Config、Controller Secret 或原始日志内容
- Mihomo 启动前检查 Mixed Port / Controller Port 本地端口冲突
- Settings 正式提供最小化到系统托盘选项
- UI 版本号统一由应用版本常量驱动
- 持久化上传/下载流量历史，并在 Overview 绘制轻量曲线
- 持久化节点延迟历史，并按当前选中节点展示历史曲线
- 流量历史先在内存采样，再定时原子落盘，避免频繁磁盘 IO
- Connections 支持 Host / Process / Network / Chain / Rule 搜索
- Connections 支持稳定列排序，上传/下载按数值排序
- Profile 统计节点、代理组、规则、Proxy Providers、Rule Providers 与文件大小
- 订阅型 Profile 显示最近更新时间
- 支持一次选择多个 YAML 文件并支持拖拽导入
- 使用 Inno Setup 生成当前用户级 Windows Setup 安装程序
- Installer CI 真实执行 PyInstaller + Inno Setup 完整打包验证
- 解析常见的 subscription-userinfo 响应头并持久化订阅用量信息
- Profiles 可显示已用流量、总流量、剩余流量和到期时间
- 订阅距离到期不足 7 天时显示到期提醒
- 支持 1–168 小时可配置的订阅自动更新
- 自动更新完全后台执行，不阻塞界面，失败只写日志
- 手动与自动 Update All 共用防重入机制，避免重复并发刷新
- 内置 Windows x64 Mihomo Core Manager
- 通过 MetaCubeX/mihomo 官方 GitHub Release API 查询最新 Core
- 精确选择通用 windows-amd64 资产，不误用 v1/v2/v3 CPU 优化变体
- 下载完成后必须通过 GitHub Release Asset 官方 SHA-256 digest 校验才允许安装
- 托管 Core 存放于 Iterduca 应用数据目录，不覆盖用户手动指定的外部 Core
- 安装后实际执行 mihomo -v 二次确认版本才切换为当前 Core
- Settings 中 Core 路径失效时自动回退到托管 Core、本地发现或 PATH
- 通过 GitHub Releases 检查 Iterduca 自身更新
- 精确选择目标版本的 Windows Setup 安装包
- 更新下载使用临时文件并设置 256 MiB 安全上限
- 安装前同时校验 GitHub Release Asset digest、SHA256SUMS.txt 与实际下载文件，三者 SHA-256 必须完全一致
- 非 GitHub HTTPS 更新资产地址在下载前直接拒绝
- 更新安装必须由用户明确确认，不执行静默后台安装
- 启动已验证的 Setup 前先停止 Mihomo，并恢复 Iterduca 接管的运行时/系统网络状态
- 可选在 Iterduca 启动后自动启动 Mihomo Core
- 可选在 Mihomo 异常退出后自动恢复运行
- 异常恢复限制为 60 秒内最多 3 次，防止 Core 启动失败导致无限重启循环
- 用户手动 Stop 会取消已经排队的异常恢复重启
- 后台自动启动失败只写日志并通过系统托盘提示，不弹阻塞式对话框
- 系统托盘 Tooltip 与 Start / Stop 菜单状态跟随 Core 实际运行状态
- Core 异常退出、计划恢复、后台启动成功和重启限流均通过托盘通知提示
- 隐私诊断包记录 Core 自动启动/恢复开关，便于排查运行行为
- 节点列表支持不区分大小写搜索
- 节点支持配置原序、名称字母序、延迟最快优先三种排序
- 搜索/排序后的节点操作绑定真实节点名，不再依赖脆弱的列表行号
- 支持只对当前筛选可见节点批量测速
- 代理组摘要显示可见、已测速和可达节点数量
- 延迟历史显示 min / avg / max 统计，并自动忽略 timeout 样本
- 创建已验证的 release/vX.Y.Z 分支后自动生成对应 Git Tag 与 GitHub Release
- Connections 显示当前可见/总连接数以及筛选结果的总上传、总下载
- Close visible 仅按稳定 Connection ID 关闭当前筛选后可见连接
- Close visible 与 Close all 执行破坏性操作前必须再次确认
- 侧边栏按 Core、Inspect、System、App 四个区域重新分组
- 统一优化深色主题中的卡片、表格、输入框、按钮、滚动条与选中状态
- Settings 重构为 Mihomo Core、Network、Automation、Window 四个独立配置卡片
- Windows Runner 自动启动真实 PyQt6 程序并用固定非敏感演示数据生成界面截图
- 截图工作流自动将 PNG 写回 docs/screenshots/，README 可直接展示真实软件界面
- 基于 Controller WebSocket 的实时上传/下载速率
- Mihomo 标准输出日志查看
- Windows WinINet 系统代理开启与恢复
- 系统托盘：显示、启动、停止、退出
- 本地设置持久化
- Runtime Config、Profile、Settings、Core Command 单元测试
- Windows GitHub Actions CI

</details>

## 软件架构

```text
PyQt6 Desktop / MainWindow
          │
          ├── CoreLifecycle
          ├── NetworkController
          ├── ProfileController
          └── UpdateController
          │
SessionTaskScheduler · ControllerReadSession
          │
Mihomo API / Process · Local Storage · Windows API
```

导入的订阅或 YAML 文件不会被 Iterduca 直接修改。程序会从源配置生成独立的 `runtime/config.yaml`，仅覆盖 Iterduca 自己负责的 `mixed-port`、`external-controller`、`secret` 和路由模式等运行参数。

## 环境要求

- Windows 10 / 11
- 从源码运行时需要 Python 3.12+

Iterduca 仓库和应用安装包本身不内嵌 Mihomo 二进制文件。程序可在 **Settings** 中通过内置 Core Manager 按需从 MetaCubeX/mihomo 官方 Release 下载 Windows x64 Core，完成 SHA-256 校验后安装到 Iterduca 应用数据目录；也可以继续选择用户自己的外部 Mihomo 可执行文件。Iterduca 不会覆盖用户手动指定的外部 Core。

Mihomo 官方项目：https://github.com/MetaCubeX/mihomo

## Windows 发布包

正式版本可同时提供独立 EXE、Portable ZIP 和当前用户级 Setup 安装程序。安装程序默认安装到当前用户的本地 Programs 目录，因此安装本身无需管理员权限；只有启用 TUN 时才由 Iterduca 明确触发 UAC 提权。

维护者可查看 [发布流程](docs/RELEASING.md)。从 v1.7.0 起，创建已经验证的 `release/vX.Y.Z` 分支会自动创建对应 Git Tag 并发布 GitHub Release。

## 源码运行

```powershell
git clone https://github.com/ZJY-HSBL/Iterduca.git
cd Iterduca
python -m venv .venv
.\.venv\Scripts\Activate.ps1
python -m pip install -e ".[dev]"
python -m iterduca
```

也可以执行：

```powershell
.\scripts\run.ps1
```

## 首次使用

1. 打开 **Settings**，使用内置 Core Manager 安装最新且已校验的 Windows x64 Mihomo Core，或选择自己的外部 Mihomo 可执行文件。
2. 如默认端口与其他程序冲突，再修改 Mixed Port 和 Controller Port。
3. 打开 **Profiles**，导入 Mihomo / Clash 兼容 YAML，或添加订阅 URL。
4. 选中配置并点击 **Use selected**。
5. 回到 **Overview**，点击 **Start core**。
6. 根据实际需要开启 Windows System Proxy 或 TUN。

Controller 始终绑定在 `127.0.0.1`，每次生成 Runtime Config 都会重新生成随机 Secret。

## 项目结构

```text
Iterduca/
├── src/iterduca/
│   ├── core/          # Mihomo API、进程与运行时配置
│   ├── models/        # 应用数据模型
│   ├── services/      # Profile 与 Settings 服务
│   ├── system/        # Windows 系统集成
│   └── ui/            # PyQt6 主窗口、页面与主题
├── tests/
├── scripts/
└── .github/workflows/
```

## 测试

```powershell
python -m pytest
python -m ruff check src tests
```

## 后续开发方向

v1.0.0 确立了 Windows 优先的稳定基线：Profile/订阅管理、代理与 Provider 控制、Connections、Rules、TUN、运行时覆写、诊断、持久日志、异常恢复、Windows 打包与 Release 自动化均已整合到同一桌面客户端。

1.0 之后可继续扩展流量历史与分析、安装程序与代码签名、多语言界面以及更完整的 Core 生命周期工具，同时保持现有配置模型稳定。

## 安全设计

Iterduca 默认只允许本机访问 Mihomo Controller，并使用随机 Bearer Secret。导入的 Profile 作为源配置保留，不会被运行时逻辑覆盖。Iterduca 当前也不存在用于上传 Profile、订阅内容、流量或日志的云服务。

Profile 中可能包含代理服务器认证信息，请勿把个人配置提交到公开 Git 仓库。

## License

Iterduca 使用 MIT License。Mihomo 是独立项目，遵循其自身许可证。
