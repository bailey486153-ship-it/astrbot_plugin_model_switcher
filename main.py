"""模型一键切换插件。

在多套模型线路（官方 / 中转站）之间切换，同时同步表情包等附属插件的模型，
并热重载相关插件，无需重启 AstrBot。
"""

from __future__ import annotations

import copy
import json
from pathlib import Path
from typing import Any

from astrbot.api import logger
from astrbot.api.event import AstrMessageEvent, filter
from astrbot.api.star import Context, Star
from astrbot.core.config.astrbot_config import AstrBotConfig
from astrbot.core.star.star_tools import StarTools
from astrbot.core.utils.astrbot_path import get_astrbot_config_path

# 插件目录名，Web API 路由必须以它为前缀
PLUGIN_NAME = Path(__file__).resolve().parent.name

# 内置线路示例：插件首次运行时若配置里没有 profiles，就用这两条。
# 这里的 provider id 只是占位示例，请按自己的实际情况在插件配置里覆盖。
BUILTIN_PROFILES: dict[str, dict[str, Any]] = {
    "relay": {
        "name": "中转站",
        "chat": "my-relay/deepseek-chat",
        "fallback": ["backup-relay/deepseek-chat"],
        "meme": "my-relay/deepseek-chat",
    },
    "official": {
        "name": "官方",
        "chat": "official/deepseek-chat",
        "fallback": ["backup-relay/deepseek-chat"],
        "meme": "official/deepseek-chat",
    },
}


class ModelSwitcherPlugin(Star):
    def __init__(self, context: Context, config: AstrBotConfig | None = None):
        super().__init__(context, config)
        self.context = context
        self.config = config
        self._register_web_apis()

    # ------------------------------------------------------------ WebUI API

    def _register_web_apis(self) -> None:
        """注册面板页面用的接口。

        前端通过桥接 SDK 调用 apiGet("status")，实际请求的是
        /api/v1/plugins/extensions/<插件目录名>/status，
        所以注册路径必须以插件目录名为前缀。
        """
        try:
            self.context.register_web_api(
                f"{PLUGIN_NAME}/status",
                self._api_status,
                ["GET"],
                "获取当前模型线路与可用线路",
            )
            self.context.register_web_api(
                f"{PLUGIN_NAME}/switch",
                self._api_switch,
                ["POST"],
                "切换到指定模型线路",
            )
        except Exception as exc:
            logger.warning(f"[model_switcher] 注册 Web API 失败：{exc}")

    @staticmethod
    def _jsonify(payload: Any):
        from astrbot.dashboard.asgi_runtime import jsonify

        return jsonify(payload)

    def _status_payload(self) -> dict[str, Any]:
        chat, fallback = self._current_chat()
        alias = self._detect_alias()
        meme = self._current_meme()
        profiles = [
            {
                "alias": name,
                "name": prof.get("name", name),
                "chat": prof.get("chat", ""),
                "fallback": list(prof.get("fallback") or []),
                "meme": prof.get("meme", ""),
            }
            for name, prof in self._profiles.items()
        ]
        return {
            "current": {
                "chat": chat,
                "fallback": fallback,
                "alias": alias,
                "meme": meme,
            },
            "profiles": profiles,
        }

    async def _api_status(self):
        try:
            return self._jsonify({"status": "ok", "data": self._status_payload()})
        except Exception as exc:
            logger.warning(f"[model_switcher] status 失败：{exc}")
            return self._jsonify({"status": "error", "message": str(exc)})

    async def _api_switch(self):
        try:
            from quart import request

            body = await request.get_json(silent=True) or {}
        except Exception:
            body = {}
        alias = str(body.get("alias") or "").strip().lower()
        if not alias:
            return self._jsonify({"status": "error", "message": "缺少 alias 参数"})
        if alias not in self._profiles:
            names = "、".join(self._profiles.keys())
            return self._jsonify(
                {"status": "error", "message": f"没有线路 {alias}，可选：{names}"}
            )
        ok, notes = await self._apply(alias)
        if not ok:
            return self._jsonify({"status": "error", "message": "；".join(notes)})
        payload = self._status_payload()
        payload["notes"] = notes
        return self._jsonify({"status": "ok", "data": payload})

    # ------------------------------------------------------------------ 工具

    def _cfg(self, key: str, default: Any = None) -> Any:
        if not self.config:
            return default
        try:
            value = self.config.get(key, default)
        except Exception:
            return default
        return default if value is None else value

    @property
    def _profiles(self) -> dict[str, dict[str, Any]]:
        raw = self._cfg("profiles", {}) or {}
        if not isinstance(raw, dict) or not raw:
            return copy.deepcopy(BUILTIN_PROFILES)
        merged: dict[str, dict[str, Any]] = {}
        for alias, item in raw.items():
            if not isinstance(item, dict):
                continue
            base = copy.deepcopy(BUILTIN_PROFILES.get(alias, {}))
            base.update({k: v for k, v in item.items() if v not in (None, "")})
            if base.get("chat"):
                merged[str(alias)] = base
        return merged or copy.deepcopy(BUILTIN_PROFILES)

    def _core_config(self) -> AstrBotConfig | None:
        """拿到全局 cmd_config（可直接 save_config）。"""
        mgr = getattr(self.context, "astrbot_config_mgr", None)
        if mgr is not None:
            for getter in ("get_conf", "get_config"):
                fn = getattr(mgr, getter, None)
                if not callable(fn):
                    continue
                for arg in (None, ""):
                    try:
                        conf = fn(arg)
                    except Exception:
                        continue
                    if isinstance(conf, AstrBotConfig):
                        return conf
        conf = getattr(self.context, "_config", None)
        return conf if isinstance(conf, AstrBotConfig) else None

    def _data_dir(self) -> Path:
        try:
            return Path(StarTools.get_data_dir("astrbot_plugin_model_switcher"))
        except Exception:
            return Path(__file__).resolve().parent

    def _meme_config_path(self) -> Path | None:
        plugin_dir = str(self._cfg("meme_plugin", "meme_manager") or "meme_manager").strip()
        if not plugin_dir:
            return None
        try:
            config_root = Path(get_astrbot_config_path())
        except Exception:
            config_root = Path(__file__).resolve().parents[3] / "data" / "config"
        target = config_root / f"{plugin_dir}_config.json"
        return target if target.exists() else None

    # ------------------------------------------------------------- 状态读取

    def _current_chat(self) -> tuple[str, list[str]]:
        conf = self._core_config()
        if not conf:
            return "", []
        model = (
            conf.get("agent_runner", {})
            .get("config", {})
            .get("model", {})
        )
        return str(model.get("provider_id") or ""), list(model.get("fallback_provider_ids") or [])

    def _current_meme(self) -> dict[str, str]:
        path = self._meme_config_path()
        if not path:
            return {}
        try:
            data = json.loads(path.read_text(encoding="utf-8-sig"))
        except Exception:
            return {}
        out: dict[str, str] = {}
        emotion = (
            data.get("generation", {}).get("emotion", {}).get("llm", {}).get("provider_id")
        )
        vision = data.get("auto_collect", {}).get("vision_provider_id")
        if emotion:
            out["emotion"] = str(emotion)
        if vision:
            out["vision"] = str(vision)
        return out

    def _detect_alias(self) -> str | None:
        chat, _ = self._current_chat()
        if not chat:
            return None
        for alias, prof in self._profiles.items():
            if prof.get("chat") == chat:
                return alias
        return None

    # ------------------------------------------------------------- 切换动作

    async def _apply(self, alias: str) -> tuple[bool, list[str]]:
        profiles = self._profiles
        prof = profiles.get(alias)
        if not prof:
            return False, []

        notes: list[str] = []
        chat_id = str(prof["chat"])
        fallback = [str(x) for x in (prof.get("fallback") or [])]
        meme_id = str(prof.get("meme") or chat_id)

        # 1) 校验目标 provider 是否已加载
        pm = getattr(self.context, "provider_manager", None)
        if pm is not None and chat_id not in getattr(pm, "inst_map", {}):
            return False, [f"目标模型 {chat_id} 未加载（请先在面板里启用该提供商）"]

        # 2) 改核心配置
        conf = self._core_config()
        if not conf:
            return False, ["拿不到全局配置，无法切换"]

        model_cfg = conf.setdefault("agent_runner", {}).setdefault(
            "config", {}
        ).setdefault("model", {})
        model_cfg["provider_id"] = chat_id
        model_cfg["fallback_provider_ids"] = fallback
        try:
            conf.save_config()
        except Exception as exc:
            return False, [f"配置保存失败：{exc}"]
        notes.append(f"聊天主模型 → {chat_id}")
        if fallback:
            notes.append(f"备用模型 → {', '.join(fallback)}")

        # 3) 同步表情包插件
        if self._cfg("sync_meme", True):
            meme_path = self._meme_config_path()
            if meme_path:
                try:
                    data = json.loads(meme_path.read_text(encoding="utf-8-sig"))
                    data.setdefault("generation", {}).setdefault(
                        "emotion", {}
                    ).setdefault("llm", {})["provider_id"] = meme_id
                    data.setdefault("auto_collect", {})["vision_provider_id"] = meme_id
                    meme_path.write_text(
                        json.dumps(data, ensure_ascii=False, indent=2), encoding="utf-8"
                    )
                    notes.append(f"表情包模型 → {meme_id}")
                except Exception as exc:
                    notes.append(f"表情包配置写入失败：{exc}")
            else:
                notes.append("未找到表情包插件配置，已跳过")

        # 4) 运行时切换（持久化到 sp，重启后仍生效）
        try:
            from astrbot.core.provider.entities import ProviderType

            await pm.set_provider(chat_id, ProviderType.CHAT_COMPLETION)  # type: ignore[union-attr]
            notes.append("运行时已切换")
        except Exception as exc:
            notes.append(f"运行时切换失败（配置已保存）：{exc}")

        # 5) 热重载表情包插件，让它读取新配置
        if self._cfg("sync_meme", True):
            star_mgr = getattr(self.context, "_star_manager", None)
            plugin_name = str(self._cfg("meme_plugin", "meme_manager") or "")
            if star_mgr is not None and plugin_name:
                try:
                    await star_mgr.reload(plugin_name)
                    notes.append(f"{plugin_name} 已热重载")
                except Exception as exc:
                    notes.append(f"{plugin_name} 重载失败：{exc}")

        # 6) 记录当前线路
        try:
            state_file = self._data_dir() / "current_profile.json"
            state_file.write_text(
                json.dumps({"alias": alias, "chat": chat_id}, ensure_ascii=False, indent=2),
                encoding="utf-8",
            )
        except Exception:
            pass

        logger.info(f"[model_switcher] switched to {alias}: {chat_id}")
        return True, notes

    # ------------------------------------------------------------- 指令

    @filter.command_group("模型")
    def model_group(self) -> None:
        """模型线路切换。"""
        pass

    @model_group.command("状态")
    async def model_status(self, event: AstrMessageEvent):
        """查看当前模型线路。"""
        chat, fallback = self._current_chat()
        alias = self._detect_alias()
        meme = self._current_meme()

        lines = ["【当前模型线路】"]
        lines.append(f"聊天主模型：{chat or '（未设置）'}")
        if alias:
            prof = self._profiles[alias]
            lines.append(f"匹配线路：{alias}（{prof.get('name', alias)}）")
        else:
            lines.append("匹配线路：（自定义，不属于任何预设）")
        if fallback:
            lines.append(f"备用模型：{', '.join(fallback)}")
        if meme:
            lines.append(f"表情包·情绪：{meme.get('emotion', '—')}")
            lines.append(f"表情包·视觉：{meme.get('vision', '—')}")

        lines.append("")
        lines.append("可用线路：")
        for name, prof in self._profiles.items():
            mark = " ←当前" if name == alias else ""
            lines.append(f"  {name}：{prof.get('name', name)}{mark}")

        yield event.plain_result("\n".join(lines))

    @model_group.command("切换")
    @filter.permission_type(filter.PermissionType.ADMIN)
    async def model_switch(self, event: AstrMessageEvent, alias: str = ""):
        """切换到指定线路。用法：/模型 切换 fg"""
        alias = (alias or "").strip().lower()
        profiles = self._profiles
        if not alias:
            names = "、".join(profiles.keys())
            yield event.plain_result(f"请指定线路，可选：{names}\n例如：/模型 切换 fg")
            return
        if alias not in profiles:
            names = "、".join(profiles.keys())
            yield event.plain_result(f"没有线路 {alias}，可选：{names}")
            return

        ok, notes = await self._apply(alias)
        if not ok:
            yield event.plain_result("切换失败：" + "；".join(notes))
            return
        yield event.plain_result(
            f"已切换到「{profiles[alias].get('name', alias)}」\n" + "\n".join(f"· {n}" for n in notes)
        )

    @model_group.command("来回切")
    @filter.permission_type(filter.PermissionType.ADMIN)
    async def model_toggle(self, event: AstrMessageEvent, other: str = ""):
        """在当前线路和另一条线路之间来回切。用法：/模型 来回切 official"""
        names = list(self._profiles.keys())
        if len(names) < 2:
            yield event.plain_result("至少需要两条线路才能来回切换。")
            return

        target = (other or "").strip().lower()
        if not target:
            # 未指定时，切到「不是当前」的第一条线路
            current = self._detect_alias()
            target = next((n for n in names if n != current), names[1])
        if target not in self._profiles:
            yield event.plain_result(f"没有线路 {target}，可选：{'、'.join(names)}")
            return

        ok, notes = await self._apply(target)
        if not ok:
            yield event.plain_result("切换失败：" + "；".join(notes))
            return
        yield event.plain_result(
            f"已切换到「{self._profiles[target].get('name', target)}」\n"
            + "\n".join(f"· {n}" for n in notes)
        )
