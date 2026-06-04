"""AivisSpeech 自动语音插件

自动为 AstrBot 的文字回复生成语音消息，支持多声线随机切换。
基于 AivisSpeech API (VOICEVOX Engine 兼容)。
"""

from __future__ import annotations

import asyncio
import json
import random
import uuid
from pathlib import Path
from typing import Any

import httpx
from astrbot.api import AstrBotConfig, logger
from astrbot.api.event import AstrMessageEvent, filter
from astrbot.api.star import Context, Star, register
import astrbot.api.message_components as Comp
from astrbot.core.provider.entities import LLMResponse
from astrbot.core.utils.astrbot_path import get_astrbot_data_path

PLUGIN_NAME = "astrbot_plugin_aivisspeech"

# 默认声线配置
DEFAULT_SPEAKERS = [
    {"name": "まお", "speaker_id": 888753762, "style": "あまあま"},
    {"name": "コハク", "speaker_id": 1878365377, "style": "あまあま"},
    {"name": "凛音エル", "speaker_id": 1388823427, "style": "Happy"},
    {"name": "天深シノ", "speaker_id": 1063997411, "style": "ささやき"},
]


@register(
    PLUGIN_NAME,
    "Bemly",
    "自动为机器人回复生成语音消息，基于 AivisSpeech API，支持多声线随机切换",
    "1.0.2",
    "",
)
class AivisSpeechPlugin(Star):
    """AivisSpeech 自动语音插件主类"""

    def __init__(self, context: Context, config: AstrBotConfig):
        super().__init__(context)
        self.context = context
        self.config = config

        # 数据目录
        self.data_dir = Path(get_astrbot_data_path()) / "plugin_data" / PLUGIN_NAME
        self.data_dir.mkdir(parents=True, exist_ok=True)
        self.output_dir = self.data_dir / "audio_cache"
        self.output_dir.mkdir(parents=True, exist_ok=True)

        # 确保配置有默认值
        self._ensure_config_defaults()

        # 记录上一次使用的声线索引，避免连续重复
        self._last_speaker_idx = -1

        # 临时存储待发送的语音路径 (session_id -> audio_path)
        self._pending_tts: dict[str, str] = {}

        logger.info(f"[{PLUGIN_NAME}] 插件初始化完成")

    def _ensure_config_defaults(self) -> None:
        """确保配置项有默认值"""
        self.config.setdefault("api", {})
        api = self.config["api"]
        api.setdefault("base_url", "http://192.168.1.162:10101")
        api.setdefault("timeout", 15)

        self.config.setdefault("speakers", DEFAULT_SPEAKERS)
        self.config.setdefault("auto_tts", True)
        self.config.setdefault("private_chat", True)
        self.config.setdefault("group_chat", True)
        self.config.setdefault("max_text_length", 300)
        self.config.setdefault("random_speaker", True)
        self.config.setdefault("exclude_commands", ["/esj", "/tts", "/hapi"])
        self.config.setdefault("exclude_prefixes", ["/"])

    def _get_api_url(self) -> str:
        """获取 API 基础 URL"""
        return self.config.get("api", {}).get("base_url", "http://192.168.1.162:10101").rstrip("/")

    def _get_timeout(self) -> int:
        """获取请求超时时间"""
        return self.config.get("api", {}).get("timeout", 15)

    def _get_speakers(self) -> list[dict]:
        """获取声线列表"""
        speakers = self.config.get("speakers", DEFAULT_SPEAKERS)
        if not speakers:
            return DEFAULT_SPEAKERS
        return speakers

    def _pick_speaker(self) -> dict:
        """选择一个声线（随机或轮换）"""
        speakers = self._get_speakers()
        if not speakers:
            return DEFAULT_SPEAKERS[0]

        if self.config.get("random_speaker", True):
            if len(speakers) > 1:
                idx = random.choice([i for i in range(len(speakers)) if i != self._last_speaker_idx])
            else:
                idx = 0
        else:
            idx = (self._last_speaker_idx + 1) % len(speakers)

        self._last_speaker_idx = idx
        return speakers[idx]

    def _should_generate_tts(self, event: AstrMessageEvent, text: str) -> bool:
        """判断是否应该生成语音"""
        if not self.config.get("auto_tts", True):
            return False

        max_len = self.config.get("max_text_length", 300)
        if len(text) > max_len:
            return False

        if not text or not text.strip():
            return False

        # 检查用户消息是否为命令（而不是回复文本）
        user_msg = event.get_message_str()
        exclude_commands = self.config.get("exclude_commands", [])
        exclude_prefixes = self.config.get("exclude_prefixes", ["/"])
        for cmd in exclude_commands:
            if user_msg.startswith(cmd):
                return False
        for prefix in exclude_prefixes:
            if user_msg.startswith(prefix):
                return False

        # 检查聊天类型
        is_group = event.get_group_id() is not None
        if is_group and not self.config.get("group_chat", True):
            return False
        if not is_group and not self.config.get("private_chat", True):
            return False

        return True

    async def _generate_audio(self, text: str, speaker_id: int) -> str | None:
        """调用 AivisSpeech API 生成语音文件，返回文件路径"""
        api_url = self._get_api_url()
        timeout = self._get_timeout()

        try:
            async with httpx.AsyncClient(timeout=timeout) as client:
                query_resp = await client.post(
                    f"{api_url}/audio_query",
                    params={"text": text, "speaker": speaker_id},
                )
                if query_resp.status_code != 200:
                    logger.error(f"[{PLUGIN_NAME}] audio_query 失败: {query_resp.status_code}")
                    return None

                query_data = query_resp.json()

                synth_resp = await client.post(
                    f"{api_url}/synthesis",
                    params={"speaker": speaker_id},
                    json=query_data,
                )
                if synth_resp.status_code != 200:
                    logger.error(f"[{PLUGIN_NAME}] synthesis 失败: {synth_resp.status_code}")
                    return None

                output_file = self.output_dir / f"tts_{uuid.uuid4().hex[:8]}.wav"
                output_file.write_bytes(synth_resp.content)

                logger.info(f"[{PLUGIN_NAME}] 语音生成成功: {output_file.name} ({len(synth_resp.content)} bytes)")
                return str(output_file)

        except httpx.TimeoutException:
            logger.warning(f"[{PLUGIN_NAME}] AivisSpeech API 请求超时")
            return None
        except Exception as e:
            logger.error(f"[{PLUGIN_NAME}] 语音生成异常: {e}")
            return None

    def _extract_text_from_response(self, resp: LLMResponse) -> str | None:
        """从 LLMResponse 中提取纯文本"""
        if resp.result_chain is None:
            return None

        text_parts = []
        for comp in resp.result_chain.components:
            if isinstance(comp, Comp.Plain):
                text_parts.append(comp.text)

        return "".join(text_parts).strip() if text_parts else None

    @filter.on_llm_response(priority=50)
    async def on_llm_response(self, event: AstrMessageEvent, resp: LLMResponse) -> None:
        """在 LLM 响应后生成语音并存储路径"""
        try:
            # 提取回复文本
            text = self._extract_text_from_response(resp)
            if not text:
                return

            # 判断是否需要生成语音
            if not self._should_generate_tts(event, text):
                return

            # 选择声线
            speaker = self._pick_speaker()
            speaker_id = speaker.get("speaker_id", 888753762)
            speaker_name = speaker.get("name", "unknown")

            logger.info(f"[{PLUGIN_NAME}] 为回复生成语音 - 声线: {speaker_name}, 文本长度: {len(text)}")

            # 生成语音
            audio_path = await self._generate_audio(text, speaker_id)
            if not audio_path:
                return

            # 存储音频路径，等待消息发送后使用
            session_id = event.get_session_id()
            self._pending_tts[session_id] = audio_path
            logger.info(f"[{PLUGIN_NAME}] 语音已生成，等待发送: {session_id}")

        except Exception as e:
            logger.error(f"[{PLUGIN_NAME}] on_llm_response 处理异常: {e}")

    @filter.after_message_sent(priority=50)
    async def on_after_message_sent(self, event: AstrMessageEvent) -> None:
        """在消息发送后发送存储的语音"""
        try:
            session_id = event.get_session_id()

            # 检查是否有待发送的语音
            if session_id not in self._pending_tts:
                return

            audio_path = self._pending_tts.pop(session_id)

            # 发送语音消息
            chain = [Comp.Record(file=audio_path)]
            await event.send(chain)
            logger.info(f"[{PLUGIN_NAME}] 语音消息发送成功")

        except Exception as e:
            logger.error(f"[{PLUGIN_NAME}] after_message_sent 发送语音失败: {e}")

    @filter.command("aivis")
    async def cmd_tts(self, event: AstrMessageEvent):
        """手动测试语音生成: /aivis <文本>"""
        text = event.message_str.strip()
        if text.startswith("/aivis"):
            parts = text.split(maxsplit=1)
            text = parts[1] if len(parts) > 1 else ""

        if not text:
            yield event.plain_result(
                "🎤 AivisSpeech 语音测试\n"
                "用法: /aivis <要说的话>\n"
                f"当前声线数: {len(self._get_speakers())}\n"
                f"API 地址: {self._get_api_url()}"
            )
            return

        speaker = self._pick_speaker()
        speaker_id = speaker.get("speaker_id", 888753762)
        speaker_name = speaker.get("name", "unknown")

        yield event.plain_result(f"🎤 正在生成语音... 声线: {speaker_name}")

        audio_path = await self._generate_audio(text, speaker_id)
        if audio_path:
            chain = [Comp.Record(file=audio_path)]
            yield event.chain_result(chain)
        else:
            yield event.plain_result("❌ 语音生成失败，请检查 AivisSpeech 服务是否正常运行")

    @filter.command("aivis_status")
    async def cmd_status(self, event: AstrMessageEvent):
        """查看插件状态"""
        speakers = self._get_speakers()
        api_url = self._get_api_url()

        api_status = "❌ 未连接"
        try:
            async with httpx.AsyncClient(timeout=5) as client:
                resp = await client.get(f"{api_url}/speakers")
                if resp.status_code == 200:
                    api_status = "✅ 已连接"
        except Exception:
            api_status = "❌ 连接失败"

        status_text = (
            f"🎵 AivisSpeech 插件状态\n"
            f"━━━━━━━━━━━━━━━━━━\n"
            f"API 状态: {api_status}\n"
            f"API 地址: {api_url}\n"
            f"自动语音: {'✅ 开启' if self.config.get('auto_tts', True) else '❌ 关闭'}\n"
            f"私聊语音: {'✅' if self.config.get('private_chat', True) else '❌'}\n"
            f"群聊语音: {'✅' if self.config.get('group_chat', True) else '❌'}\n"
            f"声线数量: {len(speakers)}\n"
            f"最大文本: {self.config.get('max_text_length', 300)} 字\n"
            f"━━━━━━━━━━━━━━━━━━\n"
            f"声线列表:\n"
        )
        for i, s in enumerate(speakers):
            status_text += f"  {i+1}. {s.get('name', '?')} - {s.get('style', '?')}\n"

        yield event.plain_result(status_text.strip())

    @filter.command("aivis_on")
    async def cmd_enable(self, event: AstrMessageEvent):
        """开启自动语音"""
        self.config["auto_tts"] = True
        yield event.plain_result("✅ 自动语音已开启")

    @filter.command("aivis_off")
    async def cmd_disable(self, event: AstrMessageEvent):
        """关闭自动语音"""
        self.config["auto_tts"] = False
        yield event.plain_result("❌ 自动语音已关闭")
