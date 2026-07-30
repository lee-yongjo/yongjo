"""Local image and music generation. Heavy models are loaded lazily and cached."""
import asyncio
import time
from functools import lru_cache

from .. import config

MISSING_DEPS = (
    "generative extras are not installed; run: pip install -r requirements-generative.txt"
)


@lru_cache(maxsize=1)
def _image_pipeline():
    import torch
    from diffusers import AutoPipelineForText2Image

    cuda = torch.cuda.is_available()
    pipeline = AutoPipelineForText2Image.from_pretrained(
        config.IMAGE_MODEL,
        torch_dtype=torch.float16 if cuda else torch.float32,
    )
    return pipeline.to("cuda" if cuda else "cpu")


@lru_cache(maxsize=1)
def _music_model():
    from audiocraft.models import MusicGen

    return MusicGen.get_pretrained(config.MUSIC_MODEL)


def _render_image(prompt: str, steps: int) -> str:
    pipeline = _image_pipeline()
    image = pipeline(prompt=prompt, num_inference_steps=steps, guidance_scale=0.0).images[0]
    path = config.OUTPUT_DIR / f"image-{int(time.time())}.png"
    image.save(path)
    return str(path)


def _render_music(prompt: str, seconds: int) -> str:
    import torchaudio

    model = _music_model()
    model.set_generation_params(duration=seconds)
    wav = model.generate([prompt])[0].cpu()
    path = config.OUTPUT_DIR / f"music-{int(time.time())}.wav"
    torchaudio.save(str(path), wav, model.sample_rate)
    return str(path)


async def generate_image(prompt: str, steps: int = 4) -> str:
    try:
        path = await asyncio.to_thread(_render_image, prompt, max(1, min(int(steps), 50)))
    except ImportError:
        return f"error: {MISSING_DEPS}"
    return f"image saved to {path}"


async def generate_music(prompt: str, seconds: int = 8) -> str:
    try:
        path = await asyncio.to_thread(_render_music, prompt, max(1, min(int(seconds), 30)))
    except ImportError:
        return f"error: {MISSING_DEPS}"
    return f"audio saved to {path}"
