import base64
import os
import shutil
import tempfile
from pathlib import Path
from typing import Any

from dotenv import load_dotenv
from elevenlabs.client import ElevenLabs
from fastapi import BackgroundTasks, FastAPI, File, Form, HTTPException, UploadFile
from fastapi.responses import FileResponse
from fastapi.staticfiles import StaticFiles
from mistralai import Mistral, File as MistralFile

load_dotenv()

app = FastAPI(title="Audio Translator")

BASE_DIR = Path(__file__).resolve().parent
STATIC_DIR = BASE_DIR / "static"
MAX_FILE_SIZE_BYTES = 25 * 1024 * 1024
ALLOWED_EXTENSIONS = {".mp3", ".wav", ".m4a"}
SUPPORTED_LANGUAGES = {
    "Spanish",
    "French",
    "German",
    "Portuguese",
    "Italian",
    "Japanese",
    "Korean",
    "Chinese (Mandarin)",
    "Arabic",
    "Hindi",
}

STT_MODEL = os.getenv("MISTRAL_STT_MODEL", "voxtral-mini-latest")
TRANSLATION_MODEL = os.getenv("MISTRAL_TRANSLATION_MODEL", "mistral-large-latest")
TTS_MODEL = os.getenv("ELEVENLABS_TTS_MODEL", "eleven_multilingual_v2")
TTS_VOICE = os.getenv("ELEVENLABS_TTS_VOICE", "21m00Tcm4TlvDq8ikWAM")  # Rachel voice ID
TTS_RESPONSE_FORMAT = os.getenv("ELEVENLABS_TTS_FORMAT", "mp3_44100_128")


app.mount("/static", StaticFiles(directory=str(STATIC_DIR)), name="static")


@app.get("/", response_class=FileResponse)
def index() -> FileResponse:
    return FileResponse(STATIC_DIR / "index.html")


@app.get("/health")
def health() -> dict[str, str]:
    return {"status": "ok"}


@app.post("/translate-audio")
async def translate_audio(
    background_tasks: BackgroundTasks,
    audio_file: UploadFile = File(...),
    target_language: str = Form(...),
) -> FileResponse:
    if target_language not in SUPPORTED_LANGUAGES:
        raise HTTPException(status_code=400, detail="Unsupported target language.")

    filename = audio_file.filename or ""
    suffix = Path(filename).suffix.lower()
    if suffix not in ALLOWED_EXTENSIONS:
        raise HTTPException(status_code=400, detail="Unsupported format. Use mp3, wav, or m4a.")

    raw_audio = await audio_file.read()
    if not raw_audio:
        raise HTTPException(status_code=400, detail="Uploaded file is empty.")
    if len(raw_audio) > MAX_FILE_SIZE_BYTES:
        raise HTTPException(status_code=413, detail="File too large. Maximum size is 25MB.")

    temp_dir = Path(tempfile.mkdtemp(prefix="audio_translate_"))
    input_path = temp_dir / f"input{suffix}"
    output_path = temp_dir / "translated.mp3"

    try:
        input_path.write_bytes(raw_audio)
        translated_audio = run_translation_pipeline(input_path, target_language)
        print("after translation pipeline")
        output_path.write_bytes(translated_audio)
    except HTTPException:
        cleanup_temp_dir(temp_dir)
        raise
    except Exception as exc:
        cleanup_temp_dir(temp_dir)
        raise HTTPException(status_code=500, detail=f"Translation failed: {exc}") from exc
    finally:
        await audio_file.close()

    base_name = Path(filename).stem or "audio"
    download_name = f"{base_name}_{target_language.lower().replace(' ', '_')}.mp3"

    background_tasks.add_task(cleanup_temp_dir, temp_dir)
    return FileResponse(
        path=output_path,
        media_type="audio/mpeg",
        filename=download_name,
        background=background_tasks,
    )


def run_translation_pipeline(audio_path: Path, target_language: str) -> bytes:
    client = get_client()
    transcript = transcribe_audio(client, audio_path)
    if not transcript.strip():
        raise HTTPException(status_code=422, detail="Could not transcribe audio content.")

    translated_text = translate_transcript(client, transcript, target_language)
    if not translated_text.strip():
        raise HTTPException(status_code=422, detail="Could not translate transcript.")

    audio_bytes = synthesize_audio(client, translated_text)
    if not audio_bytes:
        raise HTTPException(status_code=502, detail="TTS did not return audio data.")
    return audio_bytes


def get_client() -> Mistral:
    api_key = os.getenv("MISTRAL_API_KEY")
    if not api_key:
        raise HTTPException(status_code=500, detail="MISTRAL_API_KEY is not set.")
    return Mistral(api_key=api_key)


def transcribe_audio(client: Mistral, audio_path: Path) -> str:
    with audio_path.open("rb") as audio_stream:
        transcriptions_api = client.audio.transcriptions
        try:
            response = transcriptions_api.complete(model=STT_MODEL, file=MistralFile(content=audio_stream, file_name=audio_stream.name))
        except AttributeError:
            response = transcriptions_api.complete(model=STT_MODEL, file=MistralFile(content=audio_stream, file_name=audio_stream.name))
    text = extract_text(response)
    if not text:
        raise HTTPException(status_code=502, detail="STT response did not include transcript text.")
    return text


def translate_transcript(client: Mistral, transcript: str, target_language: str) -> str:
    system_prompt = (
        f"You are a professional translator. Translate the given text to {target_language}. "
        "Preserve the speaker's tone, emotion, formality level, and speaking style exactly. "
        "Do not add explanations. Return only the translated text."
    )
    response = client.chat.complete(
        model=TRANSLATION_MODEL,
        messages=[
            {"role": "system", "content": system_prompt},
            {"role": "user", "content": transcript},
        ],
    )
    text = extract_text(response)
    if not text:
        raise HTTPException(status_code=502, detail="Translation response was empty.")
    return text

def synthesize_audio(client: Mistral, translated_text: str) -> bytes:
    api_key = os.getenv("ELEVENLABS_API_KEY")
    if not api_key:
        raise HTTPException(status_code=500, detail="ELEVENLABS_API_KEY is not set.")
    
    tts_client = ElevenLabs(api_key=api_key)
    try:
        audio_stream = tts_client.text_to_speech.convert(
            text=translated_text,
            voice_id=TTS_VOICE,
            model_id=TTS_MODEL,
            output_format=TTS_RESPONSE_FORMAT,
        )
        return b"".join(audio_stream)
    except Exception as exc:
        raise HTTPException(status_code=502, detail=f"TTS synthesis failed: {exc}") from exc


def extract_text(response: Any) -> str:
    if response is None:
        return ""

    if hasattr(response, "text") and isinstance(response.text, str):
        return response.text.strip()

    if hasattr(response, "choices"):
        choices = getattr(response, "choices") or []
        if choices:
            message = getattr(choices[0], "message", None)
            if message is not None:
                content = getattr(message, "content", "")
                return normalize_text_content(content)

    if hasattr(response, "model_dump"):
        return extract_text(response.model_dump())

    if isinstance(response, dict):
        if isinstance(response.get("text"), str):
            return response["text"].strip()
        if "choices" in response and response["choices"]:
            content = response["choices"][0].get("message", {}).get("content", "")
            return normalize_text_content(content)

    return ""


def normalize_text_content(content: Any) -> str:
    if isinstance(content, str):
        return content.strip()
    if isinstance(content, list):
        chunks: list[str] = []
        for item in content:
            if isinstance(item, str):
                chunks.append(item)
            elif isinstance(item, dict):
                text = item.get("text")
                if isinstance(text, str):
                    chunks.append(text)
            else:
                text = getattr(item, "text", None)
                if isinstance(text, str):
                    chunks.append(text)
        return "".join(chunks).strip()
    return ""


def extract_audio_bytes(response: Any) -> bytes:
    if response is None:
        return b""
    if isinstance(response, (bytes, bytearray)):
        return bytes(response)
    for attr in ("audio", "data", "content", "bytes"):
        value = getattr(response, attr, None)
        if value:
            decoded = decode_audio_value(value)
            if decoded:
                return decoded
    if hasattr(response, "read"):
        try:
            return response.read()
        except Exception:
            pass
    if hasattr(response, "model_dump"):
        return extract_audio_bytes(response.model_dump())
    if isinstance(response, dict):
        for key in ("audio", "data", "content", "bytes"):
            value = response.get(key)
            if value:
                return decode_audio_value(value)
    return b""


def decode_audio_value(value: Any) -> bytes:
    if isinstance(value, (bytes, bytearray)):
        return bytes(value)
    if isinstance(value, str):
        cleaned = value.split(",", 1)[-1]
        try:
            return base64.b64decode(cleaned, validate=False)
        except Exception:
            return b""
    return b""


def cleanup_temp_dir(path: Path) -> None:
    shutil.rmtree(path, ignore_errors=True)
