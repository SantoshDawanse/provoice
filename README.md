# Audio Translator Web App

Simple FastAPI + vanilla JS app that:
1. Transcribes uploaded audio with Mistral STT (`client.audio.transcriptions.create()`).
2. Translates transcript with `mistral-large-latest` (`client.chat.complete()`).
3. Synthesizes translated speech with ElevenLabs TTS.

## Requirements

- Python 3.10+
- Mistral API key
- ElevenLabs API key

## Setup

1. Create and activate a virtual environment.
2. Install dependencies:

```bash
pip install -r requirements.txt
```

3. Create a `.env` file in the project root:

```env
MISTRAL_API_KEY=your_mistral_api_key_here
ELEVENLABS_API_KEY=your_elevenlabs_api_key_here
```

Optional model overrides:

```env
MISTRAL_STT_MODEL=voxtral-mini-latest
MISTRAL_TRANSLATION_MODEL=mistral-large-latest
ELEVENLABS_TTS_MODEL=eleven_multilingual_v2
ELEVENLABS_TTS_VOICE=21m00Tcm4TlvDq8ikWAM
ELEVENLABS_TTS_FORMAT=mp3_44100_128
```

## Run

```bash
uvicorn main:app --reload
```

Open: [http://127.0.0.1:8000](http://127.0.0.1:8000)

## Endpoints

- `GET /` Frontend UI
- `GET /health` Health check
- `POST /translate-audio` Upload + translate audio

## Notes

- Supported formats: `mp3`, `wav`, `m4a`
- Max upload size: `25MB`
- Temp files are deleted after each request (including failures)
