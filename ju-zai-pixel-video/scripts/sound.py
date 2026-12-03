"""Audio at 24 kHz so one video frame is exactly 1,000 samples."""
import asyncio
import hashlib
import json
import math
from pathlib import Path
import subprocess
import tempfile

import numpy as np

RATE = 24000
FPS = 24
SAMPLES = RATE // FPS
CAST = {
    "小橙": ("zh-CN-XiaoyiNeural", "+3%", "+16Hz"),
    "桔哥": ("zh-CN-YunxiaNeural", "+5%", "+13Hz"),
}
ASSETS = Path(__file__).resolve().parents[1] / "assets"


def decode(path, stereo=False):
    count = 2 if stereo else 1
    data = subprocess.check_output(["ffmpeg", "-nostdin", "-v", "error", "-i", str(path),
                                    "-vn", "-ac", str(count), "-ar", str(RATE), "-f", "f32le", "-"])
    wave = np.frombuffer(data, dtype="<f4")
    if wave.size == 0:
        raise ValueError(f"空音轨 {path}")
    return wave.reshape(-1, count) if stereo else wave


async def synthesize(text, profile):
    import edge_tts
    voice, speed, pitch = profile
    stream = edge_tts.Communicate(text, voice, rate=speed, pitch=pitch, boundary="WordBoundary")
    buf, words = bytearray(), []
    async for item in stream.stream():
        if item["type"] == "audio":
            buf.extend(item["data"])
        elif item["type"] == "WordBoundary":
            words.append([item["offset"]/1e7, item["text"]])
    if not buf:
        raise RuntimeError("语音服务返回空音轨")
    return bytes(buf), words


def spoken(cue, folder, cache, offline=False):
    if "audio" in cue:
        return decode(folder / cue["audio"]), []
    who, text = cue["speaker"], cue["text"]
    profile = CAST[who]
    spoken_text = cue.get("say", text.replace("桔仔", "菊崽").replace("桔哥", "菊哥"))
    key = hashlib.sha256(json.dumps([spoken_text, *profile], ensure_ascii=False).encode()).hexdigest()
    for where in (cache, ASSETS / "example" / "voices"):
        mp3, timing = where / (key+".mp3"), where / (key+".json")
        if mp3.is_file() and timing.is_file():
            return decode(mp3), json.loads(timing.read_text())
    if offline:
        raise FileNotFoundError(f"离线模式缺少{who}的台词音频「{text}」；请在 cue 中提供 audio，或指定已有的语音缓存。")
    for attempt in range(3):
        try:
            blob, words = asyncio.run(asyncio.wait_for(synthesize(spoken_text, profile), timeout=65))
            break
        except (ImportError, KeyboardInterrupt):
            raise
        except Exception as exc:
            if attempt == 2:
                raise RuntimeError(f"{who} 合成失败；可提供本句的 audio 文件重试") from exc
    cache.mkdir(parents=True, exist_ok=True)
    with tempfile.TemporaryDirectory(dir=cache) as tmp:
        audio = Path(tmp) / (key+".mp3")
        marks = Path(tmp) / (key+".json")
        audio.write_bytes(blob)
        result = decode(audio)
        marks.write_text(json.dumps(words, ensure_ascii=False))
        audio.replace(cache / audio.name)
        marks.replace(cache / marks.name)
    return result, words


def bed(style, start, n):
    if style == "quiet":
        return np.zeros((n, 2), dtype=np.float32)
    tempo = {"chamber":92, "chip":105, "synth":116}[style]
    beat = 60/tempo
    t = (np.arange(n) + start) / RATE
    ticks = t/beat
    width = 3 if style=="chamber" else 4
    roots = np.array([50, 55, 47, 52, 55, 50, 45, 50])
    root = roots[(ticks // width).astype(int) % len(roots)]

    def tone(midi, elapsed, length, sharpness):
        freq = 440 * 2 ** ((midi-69)/12)
        phase = 2*math.pi*freq*elapsed
        if style=="chamber":
            timbre = np.sin(phase) + .28*np.sin(phase*2) + .15*np.sin(phase*3)
        elif style=="chip":
            timbre = np.sin(phase) + .29*np.sin(phase*3) + .14*np.sin(phase*5)
        else:
            timbre = np.sin(phase + 1.6*np.exp(-elapsed*7)*np.sin(2*phase))
        env = np.minimum(1, elapsed/.014)*np.clip((length-elapsed)/.035,0,1)*np.exp(-sharpness*elapsed)
        return timbre*env
    interval = 1 if style=="chamber" else .5
    k = (ticks / interval).astype(int)
    melody = np.array([0,7,12,4,7,2,5,7])
    upper = tone(root+12+melody[k%8], (ticks%interval)*beat, interval*beat, 4.8)
    bass = tone(root-12,(ticks%width)*beat,width*beat,2.8)
    answer = tone(root+7, (ticks%1)*beat, beat, 5.4)
    return np.column_stack((.053*upper+.038*bass+.013*answer, .036*upper+.038*bass+.028*answer)).astype("float32")


def effect(name):
    lengths = {"click":.085, "paper":.25, "bell":.48}
    t = np.arange(round(lengths[name]*RATE))/RATE
    if name=="paper":
        a = np.diff(np.random.default_rng(18).normal(size=len(t)+1))*np.sin(np.pi*t/lengths[name])**2
    else:
        f = 720 if name=="bell" else 280
        a = (np.sin(2*np.pi*f*t)+.4*np.sin(2*np.pi*f*2.59*t))*np.exp(-t*(9 if name=="bell" else 80))
    return .11*a/(np.max(abs(a))+.0001)


def mix(cue, chapter, music, chapter_start, cache, folder, offline=False):
    insert = "clip" in cue
    if insert:
        original = decode(folder/cue["clip"], stereo=True)
        words = []
    else:
        original,words = spoken(cue,folder,cache,offline=offline)
    pre = round(cue.get("lead", .08)*RATE)
    tail = round(cue.get("tail", .22)*RATE)
    if min(pre,tail)<0:
        raise ValueError("lead 和 tail 应为非负秒数")
    frames = math.ceil((pre+len(original)+tail)/SAMPLES)
    n = frames*SAMPLES
    if music is not None:
        backing = .13*music[(np.arange(n)+chapter_start)%len(music)]
    else:
        backing = bed(chapter["music"],chapter_start,n)
    if insert:
        backing[:] = 0
    else:
        # Ease the bed under a turn without making the bass pump per syllable.
        env = np.ones(n);env[pre:pre+len(original)]=.53
        width=min(n, max(1,round(.08*RATE)))
        filt=np.convolve(np.pad(env,(width//2,(width-1)//2),mode="edge"),np.ones(width)/width,mode="valid")
        backing*=filt[:,None]
    sig = original if insert else .94*original[:,None]
    backing[pre:pre+len(sig)] += sig
    for fx in cue.get("fx",[]):
        pos = round(n*fx["p"])
        if not 0<=pos<n:
            raise ValueError("动效位置 p 使用 0 至 1（不含 1）")
        sound = effect(fx["kind"]) if "kind" in fx else decode(folder/fx["file"])
        count = min(len(sound),n-pos)
        backing[pos:pos+count]+=sound[:count,None]
    return (np.clip(backing,-.97,.97)*32767).astype("<i2"),frames,words,pre/RATE,len(original)/RATE
