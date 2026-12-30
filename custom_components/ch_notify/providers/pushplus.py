"""PushPlus sending adapter. HTTP 200 alone is not proof of delivery."""

from __future__ import annotations

import asyncio

import aiohttp
from homeassistant.exceptions import HomeAssistantError

from ..const import PUSHPLUS_URL


class PushRejected(HomeAssistantError):
    """Only locally generated, credential-free reasons."""


class DeliveryUnknown(HomeAssistantError):
    """The request may have reached PushPlus."""


class PushPlusProvider:
    """Send messages using the PushPlus public API."""

    def __init__(
        self,
        session: aiohttp.ClientSession,
        tokens: list[str] | str,
        topic: str,
        template: str,
    ) -> None:
        self._session = session
        self._tokens = tokens if isinstance(tokens, list) else [tokens]
        self._topic = topic
        self._template = template

    async def async_send_message(self, message: str, title: str | None = None) -> None:
        if not message.strip():
            raise HomeAssistantError("通知内容不能为空")

        if not self._tokens:
            raise HomeAssistantError("请先配置 PushPlus 令牌")
        failures = []
        for token in self._tokens:
            body = {
                "token": token,
                "title": title or "Home Assistant",
                "content": message,
                "template": self._template,
                "channel": "wechat",
            }
            if self._topic:
                body["topic"] = self._topic
            try:
                async with asyncio.timeout(18):
                    async with self._session.post(
                        PUSHPLUS_URL,
                        json=body,
                        timeout=aiohttp.ClientTimeout(total=15),
                    ) as response:
                        if response.status >= 500 or response.status == 408:
                            raise DeliveryUnknown("PushPlus 发送结果未知")
                        if response.status != 200:
                            raise PushRejected(
                                f"PushPlus HTTP {response.status}，请检查账号权限和接口设置"
                            )
                        data = await response.json(content_type=None)
                if (
                    not isinstance(data, dict)
                    or not str(data.get("code", "")).isascii()
                    or not str(data.get("code", "")).isdigit()
                    or len(str(data.get("code", ""))) > 6
                ):
                    raise DeliveryUnknown("PushPlus 发送结果未知")
                if str(data.get("code")) != "200":
                    code = str(data.get("code", "未知"))[:16]
                    raise PushRejected(
                        f"PushPlus 业务错误 {code}，请核对 Token 和群组设置"
                    )
            except (
                aiohttp.ClientConnectorCertificateError,
                aiohttp.ClientConnectorSSLError,
            ):
                failures.append(PushRejected("PushPlus 连接证书异常"))
            except aiohttp.ClientConnectorError as exc:
                failures.append(exc)
            except (TimeoutError, aiohttp.ClientError, ValueError):
                failures.append(DeliveryUnknown("PushPlus 发送结果未知"))
            except HomeAssistantError as exc:
                failures.append(exc)
        if len(self._tokens) == 1 and failures:
            raise failures[0]
        if failures:
            total = len(self._tokens)
            unknown = sum(isinstance(e, DeliveryUnknown) for e in failures)
            error = DeliveryUnknown if unknown else HomeAssistantError
            raise error(
                f"PushPlus 共 {total} 个账号，成功 {total - len(failures)} 个，失败 {len(failures) - unknown} 个，结果未知 {unknown} 个"
            )
