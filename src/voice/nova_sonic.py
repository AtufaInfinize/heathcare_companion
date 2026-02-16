"""Amazon Nova Sonic v2 bidirectional streaming integration.

Uses the ``aws-sdk-bedrock-runtime`` Python SDK (NOT boto3) for the
``InvokeModelWithBidirectionalStream`` API.  Audio flows both directions:

    Browser mic --> WebSocket --> this module --> Nova Sonic
    Browser spk <-- WebSocket <-- this module <-- Nova Sonic

The public API is fully async — no background threads needed.
"""

from __future__ import annotations

import asyncio
import json
import logging
import uuid
from dataclasses import dataclass
from typing import Any

from aws_sdk_bedrock_runtime.client import (
    BedrockRuntimeClient,
    InvokeModelWithBidirectionalStreamOperationInput,
)
from aws_sdk_bedrock_runtime.config import (
    Config,
    HTTPAuthSchemeResolver,
    SigV4AuthScheme,
)
from aws_sdk_bedrock_runtime.models import (
    BidirectionalInputPayloadPart,
    InvokeModelWithBidirectionalStreamInputChunk,
)
from smithy_aws_core.identity import EnvironmentCredentialsResolver

from src.config import settings

logger = logging.getLogger(__name__)

# -- Audio constants ----------------------------------------------------------

INPUT_SAMPLE_RATE = 16000   # 16 kHz PCM expected from client
OUTPUT_SAMPLE_RATE = 24000  # 24 kHz PCM returned by Nova Sonic
SAMPLE_SIZE_BITS = 16
CHANNELS = 1

VOICE_SYSTEM_PROMPT = """\
You are a warm, empathetic wellbeing companion having a real-time voice \
conversation.  Your role is to make the user feel heard and supported.

Guidelines:
- Listen carefully and reflect back what the user is expressing.
- Acknowledge emotions with specificity — don't be generic.
- Keep responses concise (2-4 sentences) since this is spoken dialogue.
- Suggest one small, actionable wellbeing tip when appropriate.
- NEVER diagnose medical or psychological conditions.
- If the user expresses crisis-level distress or mentions self-harm, \
  gently encourage them to contact a professional and mention the \
  988 Suicide & Crisis Lifeline (call or text 988 in the US).
- Use a natural, conversational tone — you are speaking, not writing.
"""


# -- Data classes -------------------------------------------------------------


@dataclass
class VoiceEvent:
    """An event emitted by the Nova Sonic session to the WebSocket layer."""

    type: str  # "audio" | "transcript" | "turn_end" | "barge_in" | "error"
    data: str | None = None  # base64 audio or text content
    role: str = "assistant"  # "user" or "assistant"


# -- Nova Sonic session -------------------------------------------------------


class NovaSonicSession:
    """Manages one bidirectional streaming session with Amazon Nova Sonic.

    Usage (from an async context)::

        session = NovaSonicSession()
        await session.start()          # opens the Bedrock stream
        await session.send_audio(b64)  # feed mic chunks
        await session.end_turn()       # signal end-of-utterance
        async for evt in session.events():
            ...                        # receive audio/text output
        await session.close()          # tear down
    """

    def __init__(
        self,
        system_prompt: str = VOICE_SYSTEM_PROMPT,
        region: str | None = None,
        model_id: str | None = None,
        voice_id: str | None = None,
    ):
        self.system_prompt = system_prompt
        self.region = region or settings.aws_region
        self.model_id = model_id or settings.nova_sonic_model_id
        self.voice_id = voice_id or settings.nova_sonic_voice_id

        self._output_queue: asyncio.Queue[VoiceEvent | None] = asyncio.Queue()
        self.is_active = False
        self._stream_response: Any = None
        self._response_task: asyncio.Task | None = None

        # Identifiers for the current prompt / content blocks
        self._prompt_name = str(uuid.uuid4())
        self._system_content_name = str(uuid.uuid4())
        self._audio_content_name = str(uuid.uuid4())

    # -- public async API -----------------------------------------------------

    async def start(self) -> None:
        """Open the Bedrock bidirectional stream and send initial events."""
        config = Config(
            endpoint_uri=f"https://bedrock-runtime.{self.region}.amazonaws.com",
            region=self.region,
            aws_credentials_identity_resolver=EnvironmentCredentialsResolver(),
            auth_scheme_resolver=HTTPAuthSchemeResolver(),
            auth_schemes={"aws.auth#sigv4": SigV4AuthScheme(service="bedrock")},
        )
        client = BedrockRuntimeClient(config=config)

        self._stream_response = await client.invoke_model_with_bidirectional_stream(
            InvokeModelWithBidirectionalStreamOperationInput(
                model_id=self.model_id,
            )
        )
        self.is_active = True

        logger.info(
            "Nova Sonic session starting (model=%s, voice=%s)",
            self.model_id,
            self.voice_id,
        )

        # Send the session initialization sequence with small delays so the
        # server can process each event before the next arrives.
        # Open ONE interactive audio content block — Nova Sonic uses VAD
        # (voice activity detection) to handle turn-taking and barge-in
        # natively.  We never close this block during the session.
        await self._send_session_start()
        await asyncio.sleep(0.1)
        await self._send_prompt_start()
        await asyncio.sleep(0.1)
        await self._send_system_prompt()
        await asyncio.sleep(0.1)
        await self._send_audio_content_start()
        await asyncio.sleep(0.1)

        # Start background task to process responses AFTER init events
        self._response_task = asyncio.create_task(self._process_responses())

    async def send_audio(self, audio_base64: str) -> None:
        """Send a chunk of base64-encoded PCM audio to Nova Sonic."""
        if not self.is_active or not self._stream_response:
            return

        event = {
            "event": {
                "audioInput": {
                    "promptName": self._prompt_name,
                    "contentName": self._audio_content_name,
                    "content": audio_base64,
                }
            }
        }
        await self._send_raw_event(event)

    async def end_turn(self) -> None:
        """No-op — with interactive=True Nova Sonic uses VAD for turn detection."""
        pass

    async def start_new_turn(self) -> None:
        """No-op — the single interactive content block stays open for the session."""
        pass

    async def events(self):
        """Async generator that yields VoiceEvents from Nova Sonic."""
        while self.is_active:
            try:
                evt = await asyncio.wait_for(self._output_queue.get(), timeout=0.5)
                if evt is None:
                    break
                yield evt
            except asyncio.TimeoutError:
                continue

    async def close(self) -> None:
        """Gracefully shut down the session."""
        if not self.is_active:
            return
        self.is_active = False

        try:
            # Close audio content, prompt, and session
            await self._send_content_end(self._audio_content_name)
            await self._send_prompt_end()
            await self._send_session_end()
            await self._stream_response.input_stream.close()
        except Exception:
            logger.debug("Error during session close (may be expected)", exc_info=True)

        if self._response_task and not self._response_task.done():
            self._response_task.cancel()
            try:
                await self._response_task
            except asyncio.CancelledError:
                pass

        logger.info("Nova Sonic session closed")

    # -- response processing (runs as background task) ------------------------

    async def _process_responses(self) -> None:
        """Read output events from the Bedrock bidirectional stream."""
        try:
            while self.is_active:
                try:
                    output = await self._stream_response.await_output()
                    result = await output[1].receive()

                    if result.value and result.value.bytes_:
                        response_data = result.value.bytes_.decode("utf-8")
                        json_data = json.loads(response_data)
                        self._handle_output_event(json_data)

                except StopAsyncIteration:
                    logger.debug("Nova Sonic stream ended (StopAsyncIteration)")
                    break

        except asyncio.CancelledError:
            pass
        except Exception as exc:
            logger.exception("Nova Sonic response processing error")
            self._output_queue.put_nowait(VoiceEvent(type="error", data=str(exc)))
        finally:
            self.is_active = False
            self._output_queue.put_nowait(None)  # sentinel

    def _handle_output_event(self, json_data: dict) -> None:
        """Parse a Bedrock response event and enqueue a VoiceEvent."""
        event = json_data.get("event", json_data)

        if "audioOutput" in event:
            audio_data = event["audioOutput"].get("content", "")
            if audio_data:
                self._output_queue.put_nowait(
                    VoiceEvent(type="audio", data=audio_data)
                )

        elif "textOutput" in event:
            text = event["textOutput"].get("content", "")
            role = event["textOutput"].get("role", "ASSISTANT").lower()
            if text:
                # Nova Sonic signals barge-in via JSON like {"interrupted": true}
                # (spacing may vary, so parse it instead of literal match)
                try:
                    parsed = json.loads(text.strip())
                    if isinstance(parsed, dict) and parsed.get("interrupted"):
                        logger.info("Barge-in detected — user interrupted assistant")
                        self._output_queue.put_nowait(VoiceEvent(type="barge_in"))
                        return
                except (json.JSONDecodeError, ValueError):
                    pass
                self._output_queue.put_nowait(
                    VoiceEvent(type="transcript", data=text, role=role)
                )

        elif "contentEnd" in event:
            content_type = event["contentEnd"].get("type", "")
            if content_type == "AUDIO":
                self._output_queue.put_nowait(VoiceEvent(type="turn_end"))

        elif "completionEnd" in event or "sessionEnd" in event:
            self.is_active = False

    # -- event senders --------------------------------------------------------

    async def _send_raw_event(self, event: dict) -> None:
        """Send a single event to the Bedrock bidirectional stream."""
        if not self._stream_response:
            return
        payload = json.dumps(event).encode("utf-8")
        chunk = InvokeModelWithBidirectionalStreamInputChunk(
            value=BidirectionalInputPayloadPart(bytes_=payload)
        )
        await self._stream_response.input_stream.send(chunk)

    async def _send_session_start(self) -> None:
        """Send the sessionStart event with inference configuration."""
        await self._send_raw_event(
            {
                "event": {
                    "sessionStart": {
                        "inferenceConfiguration": {
                            "maxTokens": 1024,
                            "topP": 0.9,
                            "temperature": 0.7,
                        }
                    }
                }
            }
        )

    async def _send_prompt_start(self) -> None:
        """Send the promptStart event with audio output and text configuration."""
        await self._send_raw_event(
            {
                "event": {
                    "promptStart": {
                        "promptName": self._prompt_name,
                        "textOutputConfiguration": {
                            "mediaType": "text/plain",
                        },
                        "audioOutputConfiguration": {
                            "mediaType": "audio/lpcm",
                            "sampleRateHertz": OUTPUT_SAMPLE_RATE,
                            "sampleSizeBits": SAMPLE_SIZE_BITS,
                            "channelCount": CHANNELS,
                            "voiceId": self.voice_id,
                            "encoding": "base64",
                            "audioType": "SPEECH",
                        },
                    }
                }
            }
        )

    async def _send_system_prompt(self) -> None:
        """Send the system prompt as a TEXT/SYSTEM content block."""
        # contentStart
        await self._send_raw_event(
            {
                "event": {
                    "contentStart": {
                        "promptName": self._prompt_name,
                        "contentName": self._system_content_name,
                        "type": "TEXT",
                        "role": "SYSTEM",
                        "interactive": False,
                        "textInputConfiguration": {
                            "mediaType": "text/plain",
                        },
                    }
                }
            }
        )
        # textInput
        await self._send_raw_event(
            {
                "event": {
                    "textInput": {
                        "promptName": self._prompt_name,
                        "contentName": self._system_content_name,
                        "content": self.system_prompt,
                    }
                }
            }
        )
        # contentEnd
        await self._send_content_end(self._system_content_name)

    async def _send_audio_content_start(self) -> None:
        """Send the contentStart event for an AUDIO/USER content block."""
        await self._send_raw_event(
            {
                "event": {
                    "contentStart": {
                        "promptName": self._prompt_name,
                        "contentName": self._audio_content_name,
                        "type": "AUDIO",
                        "interactive": True,
                        "role": "USER",
                        "audioInputConfiguration": {
                            "mediaType": "audio/lpcm",
                            "sampleRateHertz": INPUT_SAMPLE_RATE,
                            "sampleSizeBits": SAMPLE_SIZE_BITS,
                            "channelCount": CHANNELS,
                            "audioType": "SPEECH",
                            "encoding": "base64",
                        },
                    }
                }
            }
        )

    async def _send_content_end(self, content_name: str) -> None:
        """Send a contentEnd event for the given content block."""
        await self._send_raw_event(
            {
                "event": {
                    "contentEnd": {
                        "promptName": self._prompt_name,
                        "contentName": content_name,
                    }
                }
            }
        )

    async def _send_prompt_end(self) -> None:
        """Send the promptEnd event."""
        await self._send_raw_event(
            {
                "event": {
                    "promptEnd": {
                        "promptName": self._prompt_name,
                    }
                }
            }
        )

    async def _send_session_end(self) -> None:
        """Send the sessionEnd event."""
        await self._send_raw_event({"event": {"sessionEnd": {}}})
