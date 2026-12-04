from fastapi import FastAPI, Query
from fastapi.responses import Response
from gtts import gTTS
import io

app = FastAPI()

@app.get("/speak")
def speak(text: str = Query(...), lang: str = Query("ar"), voice: str = Query("")):
    mp3_buffer = io.BytesIO()
    tts = gTTS(text=text, lang=lang)
    tts.write_to_fp(mp3_buffer)
    mp3_buffer.seek(0)
    return Response(content=mp3_buffer.read(), media_type="audio/mpeg")