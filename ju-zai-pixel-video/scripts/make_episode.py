"""Render a scene module and a voiced timeline to a local release directory."""
import argparse
import importlib.util
import json
import os
from pathlib import Path
import subprocess
import tempfile
import wave
from PIL import Image

import frames as kit
from sound import CAST,FPS,RATE,SAMPLES,mix,decode
from check_episode import verify


def timecode(frame):
    ms=round(frame*1000/FPS)
    return f"{ms//3600000:02}:{ms//60000%60:02}:{ms//1000%60:02},{ms%1000:03}"


def ff(*args):
    subprocess.run(["ffmpeg","-nostdin","-hide_banner","-loglevel","error","-y",*map(str,args)],check=True)


def module_from(file):
    spec=importlib.util.spec_from_file_location("episode_scene",file)
    mod=importlib.util.module_from_spec(spec);spec.loader.exec_module(mod)
    return mod


def prepare(spec,folder,tmp,cache,offline=False):
    groups=[];caps=[(0,FPS,"","")];shots=[];frame=FPS
    with wave.open(str(tmp/"mix.wav"),"wb") as wav:
        wav.setparams((2,2,RATE,0,"NONE","not compressed"));wav.writeframes(bytes(FPS*SAMPLES*4))
        for chapter in spec["chapters"]:
            start=frame
            if not chapter["cues"]:raise ValueError("空章节："+chapter["name"])
            music=decode(folder/chapter["music_file"],stereo=True) if "music_file" in chapter else None
            for cue in chapter["cues"]:
                if "clip" not in cue and (cue.get("speaker") not in CAST or not cue.get("text","").strip()):
                    raise ValueError("每句须指定小橙或桔哥及正文，试听镜头可用 clip")
                audio,n,words,lead,duration=mix(cue,chapter,music,(frame-start)*SAMPLES,cache,folder,offline=offline)
                wav.writeframes(audio.tobytes())
                caps.extend((frame+a,frame+b,who,s) for a,b,who,s in kit.captions(cue,n,words,lead,duration))
                shots.append((frame,n,start,cue,lead,duration))
                frame+=n
            groups.append((start,frame,chapter["name"]))
    return groups,caps,shots,frame


def write_text_tracks(tmp,caps,groups):
    ffcat=["ffconcat version 1.0"];srt=[];index=0
    for i,(a,b,who,text) in enumerate(caps):
        png=f"s{i:05d}.png"
        kit.subtitle(who,text).save(tmp/png)
        ffcat.extend([f"file '{png}'","option framerate 24",f"duration {(b-a)/FPS:.9f}"])
        if text:
            index+=1;srt.append(f"{index}\n{timecode(a)} --> {timecode(b)}\n{who}：{text}\n")
    ffcat+= [f"file '{png}'","option framerate 24"]
    (tmp/"caps.txt").write_text("\n".join(ffcat)+"\n")
    (tmp/"subtitles.srt").write_text("\n".join(srt)+"\n")
    meta=[";FFMETADATA1"]
    for start,end,title in [(0,FPS,"封面"),*groups]:
        esc="".join("\\"+c if c in "\\;#=" else c for c in title.replace("\n"," "))
        meta.extend(["[CHAPTER]","TIMEBASE=1/24",f"START={start}",f"END={end}","title="+esc])
    (tmp/"chapters.txt").write_text("\n".join(meta)+"\n")


def encode(tmp,spec,scenes,shots,total):
    static=scenes.cover(spec,kit) if hasattr(scenes,"cover") else kit.cover(spec)
    def pixels(image):
        if image.size!=(480,270):raise ValueError("scene.py 须返回 480×270 的画面")
        return image.convert("RGB").tobytes()
    cover=pixels(static)
    cmd=["ffmpeg","-nostdin","-v","error","-y","-f","rawvideo","-pix_fmt","rgb24","-video_size","480x270","-framerate","24","-i","-",
         "-f","concat","-safe","0","-i",str(tmp/"caps.txt"),"-filter_complex",
         "[0:v]scale=1920:1080:flags=neighbor,setsar=1[scene];[1:v]fps=24,format=rgba[cap];[scene][cap]overlay=0:928,format=yuv420p",
         "-frames:v",str(total),"-an","-c:v","libx264","-preset","veryfast","-crf","18","-threads","4",str(tmp/"picture.mp4")]
    proc=subprocess.Popen(cmd,stdin=subprocess.PIPE)
    try:
        for _ in range(FPS):proc.stdin.write(cover)
        for start,n,chapter_start,cue,lead,duration in shots:
            for j in range(n):
                t=j/FPS
                clock={"t":t,"global_t":(start+j)/FPS,"chapter_t":(start+j-chapter_start)/FPS,
                       "p":j/max(1,n-1),"speaking":lead<=t<lead+duration and "speaker" in cue}
                proc.stdin.write(pixels(scenes.draw(cue,clock,kit)))
        proc.stdin.close()
        if proc.wait():raise RuntimeError("画面编码失败")
    finally:
        if proc.poll() is None:
            proc.kill();proc.wait()
        if not proc.stdin.closed:proc.stdin.close()


def render(file,out,cache,offline=False):
    file=file.resolve();out=out.resolve()
    if out.exists():raise FileExistsError(f"{out} 已存在，请给新版本取另一个目录名")
    spec=json.loads(file.read_text())
    if not spec.get("chapters"):raise ValueError("需要至少一章")
    out.parent.mkdir(parents=True,exist_ok=True)
    mod=module_from(file.parent/spec.get("visuals","scene.py"))
    with tempfile.TemporaryDirectory(dir=out.parent,prefix=".pixel-render-") as d:
        tmp=Path(d)
        groups,caps,shots,total=prepare(spec,file.parent,tmp,cache or tmp/"voices",offline=offline)
        write_text_tracks(tmp,caps,groups);encode(tmp,spec,mod,shots,total)
        release=tmp/"release";release.mkdir()
        ff("-i",tmp/"picture.mp4","-i",tmp/"mix.wav","-f","ffmetadata","-i",tmp/"chapters.txt",
           "-map","0:v:0","-map","1:a:0","-map_chapters","2","-c:v","copy","-c:a","aac","-b:a","192k","-movflags","+faststart",release/"film.mp4")
        (tmp/"subtitles.srt").replace(release/"subtitles.srt")
        result=verify(release/"film.mp4",release/"subtitles.srt")
        if out.exists():raise FileExistsError(out)
        os.rename(release,out)
        print(out, json.dumps(result,ensure_ascii=False))


if __name__=="__main__":
    p=argparse.ArgumentParser()
    p.add_argument("episode",type=Path);p.add_argument("--out",required=True,type=Path)
    p.add_argument("--voice-cache",type=Path,help="保存已合成台词，修改镜头后可直接重用")
    p.add_argument("--offline",action="store_true",help="仅使用本地音频和缓存，缺少台词时立即指出")
    a=p.parse_args();render(a.episode,a.out,a.voice_cache,offline=a.offline)
