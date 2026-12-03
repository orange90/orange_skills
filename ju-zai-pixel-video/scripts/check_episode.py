"""Check decoded frames, not only container metadata."""
import argparse
import json
import re
import subprocess
from pathlib import Path
import numpy as np


def picture(path,when):
    b=subprocess.check_output(["ffmpeg","-nostdin","-v","error","-ss",f"{when:.5f}","-i",str(path),
        "-map","0:v:0","-frames:v","1","-vf","scale=240:135","-pix_fmt","rgb24","-f","rawvideo","-"])
    return np.frombuffer(b,np.uint8).reshape(135,240,3).astype("float32")


def verify(video,srt):
    q=json.loads(subprocess.check_output(["ffprobe","-v","error","-show_streams","-show_chapters","-of","json",str(video)]))
    v=next(s for s in q["streams"] if s["codec_type"]=="video")
    a=next(s for s in q["streams"] if s["codec_type"]=="audio")
    def require(ok,msg):
        if not ok:raise ValueError(msg)
    require((v["width"],v["height"],v["avg_frame_rate"],a["channels"])==(1920,1080,"24/1",2),"输出规格与系列不符")
    total=float(v["duration"]);chap=q["chapters"]
    require(abs(total-float(a["duration"]))<.09,"音画长度不一致")
    require(len(chap)>=2 and float(chap[0]["start_time"])==0 and float(chap[0]["end_time"])==1,"封面须恰好一秒")
    require(all(abs(float(x["end_time"])-float(y["start_time"]))<.002 for x,y in zip(chap,chap[1:])) and abs(float(chap[-1]["end_time"])-total)<.05,"章节边界有误")
    initial=picture(video,0)
    drift=np.abs(initial-picture(video,23/24)).mean()
    cut=np.abs(initial-picture(video,1.0)).mean()
    require(drift<1.3 and cut>2,f"封面静止或切点异常 ({drift:.2f}, {cut:.2f})")
    def seconds(s):
        h,m,z=s.split(":")
        return int(h)*3600+int(m)*60+float(z.replace(",","."))
    blocks=srt.read_text(encoding="utf-8-sig").strip().split("\n\n")
    last=1.
    for i,block in enumerate(blocks,1):
        lines=block.splitlines()
        require(len(lines)>=3 and lines[0]==str(i),"SRT 缺少序号或字幕")
        match=re.fullmatch(r"(\d\d:\d\d:\d\d,\d{3}) --> (\d\d:\d\d:\d\d,\d{3})",lines[1])
        require(match,"SRT 时间格式错误")
        start,end=map(seconds,match.groups())
        require(last-.002<=start<end<=total+.05,"SRT 越界或重叠");last=end
    subprocess.run(["ffmpeg","-nostdin","-v","error","-xerror","-i",str(video),"-map","0:v:0","-map","0:a:0","-f","null","-"],check=True)
    return {"seconds":round(total,3),"chapters":len(chap),"subtitles":len(blocks),"cover_drift":round(float(drift),3)}


if __name__=="__main__":
    p=argparse.ArgumentParser();p.add_argument("mp4",type=Path);p.add_argument("srt",type=Path)
    a=p.parse_args();print(json.dumps(verify(a.mp4,a.srt),ensure_ascii=False))
