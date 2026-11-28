# 模型一键切换 · astrbot_plugin_model_switcher

在**两套（或多套）模型线路**之间一键切换。切换时会把聊天主模型、备用模型、以及表情包插件的情绪判断/视觉识别模型**一起改掉**，并热重载相关插件，**无需重启 AstrBot**。

两种用法：面板里**点按钮**，或者发**一条指令**。

## 为什么需要它

用中转站省钱、用官方模型图稳定的时候，手动切换很麻烦：面板里要改聊天主模型，表情包插件里还得单独改两个字段，改完还可能忘了重载。

这个插件把这件事压成一次点击 / 一条指令。

## 安装

把 `astrbot_plugin_model_switcher` 整个文件夹放进 AstrBot 的 `data/plugins/` 目录，然后在面板里启用。

## 面板页面

插件启用后，在面板的「插件」页里点开它的页面（标签名 **模型切换**），可以直接看到：

```
当前状态
  聊天主模型   my-relay/deepseek-chat
  匹配线路     relay
  备用模型     backup-relay/deepseek-chat
  表情包·情绪 / 视觉

可用线路
  relay      中转站   [切换]
  official   官方     使用中
```

点「切换」就是一次完整切换，无需记指令。页面走 AstrBot 的插件页面桥接，自动带鉴权，不需要额外配置。

## 指令

| 指令 | 作用 | 权限 |
|---|---|---|
| `/模型 状态` | 查看当前线路、备用模型、表情包用的模型 | 所有人 |
| `/模型 来回切` | 在当前线路和另一条线路之间一键切换 | 管理员 |
| `/模型 切换 <线路>` | 切到指定线路，例如 `/模型 切换 relay` | 管理员 |

日常点页面按钮，或者在 QQ 里发 `/模型 来回切`。

## 一次切换改了什么

```
· 聊天主模型    → 目标线路
· 备用模型      → 目标线路的 fallback
· 表情包·情绪   → 目标线路
· 表情包·视觉   → 目标线路
· 运行时切换 + 热重载 meme_manager
```

切换结果会持久化，重启后仍然是你选的那条线路。

## 配置

**第一次使用前必须配置线路**，否则内置的只是占位示例（`my-relay` / `official` 这些 provider id 在你机器上并不存在，切换会提示「未加载」）。

在面板的插件配置里改，或者直接编辑 `data/config/astrbot_plugin_model_switcher_config.json`。

```json
{
    "profiles": {
        "relay": {
            "name": "中转站",
            "chat": "my-relay/deepseek-chat",
            "fallback": ["backup-relay/deepseek-chat"],
            "meme": "my-relay/deepseek-chat"
        },
        "official": {
            "name": "官方",
            "chat": "official/deepseek-chat",
            "fallback": ["backup-relay/deepseek-chat"],
            "meme": "official/deepseek-chat"
        }
    },
    "meme_plugin": "meme_manager",
    "sync_meme": true
}
```

### profiles

线路定义，键是线路别名（`/模型 切换` 时用它）。

**`profiles` 留空时**，插件会退回内置的两条占位线路（`relay` / `official`），仅供看代码时理解结构，实际不可用。

每条线路的字段：

| 字段 | 说明 |
|---|---|
| `name` | 显示名称，出现在 `/模型 状态` 里 |
| `chat` | **provider id**（形如 `源名/模型名`），不是模型名 |
| `fallback` | 备用 provider id 列表，可留空 |
| `meme` | 表情包插件用的 provider id，留空则跟随 `chat` |

想加第三条线路，直接往 `profiles` 里加就行，不用改代码。

### 其他字段

| 字段 | 说明 |
|---|---|
| `meme_plugin` | 需要跟随切换的表情包插件目录名，默认 `meme_manager` |
| `sync_meme` | 是否同步表情包插件的模型，默认 `true`。关掉后只切聊天模型 |

## 前提条件

- 目标 provider 必须**已在 AstrBot 里添加并启用**，否则切换会失败并提示「未加载」
- `chat` 里填的是 **provider id**（形如 `源名/模型名`），不是模型名。可以在 AstrBot 面板的「服务提供商」里看到

## 兼容性

- AstrBot `>=4.16,<5`
- 已在 AstrBot 4.29.x 上实测通过

## 许可

MIT
