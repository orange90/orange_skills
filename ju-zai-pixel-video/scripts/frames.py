"""Series sprites and two independent type scales for cover and subtitles."""
from functools import lru_cache
from pathlib import Path
import os, math, re
from PIL import Image,ImageDraw,ImageFont

ASSETS = Path(__file__).resolve().parents[1]/"assets"
HOSTS = Image.open(ASSETS/"hosts.png").convert("RGBA")
CAT = Image.open(ASSETS/"cat.png").convert("RGBA")
FPS = 24


@lru_cache(maxsize=64)
def font(size):
    candidates = [os.environ.get("PIXEL_CJK_FONT"),"/System/Library/Fonts/STHeiti Medium.ttc",
                  "/usr/share/fonts/opentype/noto/NotoSansCJK-Regular.ttc",
                  "/usr/share/fonts/truetype/wqy/wqy-zenhei.ttc","C:/Windows/Fonts/msyh.ttc"]
    for path in candidates:
        if path and Path(path).is_file():
            return ImageFont.truetype(path,size)
    raise RuntimeError("用 PIXEL_CJK_FONT 指定可显示中文的字体文件")


def typography(draw, text, width, size, minimum=8):
    for n in range(size,minimum-1,-1):
        face=font(n)
        if draw.textlength(text,font=face)<=width:
            return face
    raise ValueError("文字太长，请在句意停顿处拆行："+text)


def host(canvas, who, x, foot, t, speaking=False, scale=3, walking=False):
    blink = int((t%3.1)<.12)
    mouth = int(speaking and int(t*8)%3!=0)
    step = 1+int(t*6)%2 if walking else 0
    col, row = blink*2+mouth, (0 if who=="小橙" else 3)+step
    spr=HOSTS.crop((40*col,34*row,40*(col+1),34*(row+1))).resize((40*scale,34*scale),Image.Resampling.NEAREST)
    canvas.paste(spr,(int(x-20*scale),round(foot-31*scale+1.2*math.sin(t*4))),spr)


def cat(canvas,x,foot,t,scale=2):
    j=int((t%4)<.12)
    s=CAT.crop((16*j,0,16*(j+1),16)).resize((16*scale,16*scale),Image.Resampling.NEAREST)
    canvas.paste(s,(int(x-8*scale),int(foot-14*scale)),s)


def cover(spec):
    im=Image.new("RGB",(480,270),"#28283e")
    d=ImageDraw.Draw(im)
    d.rectangle((16,20,463,193),fill="#343a50",outline="#8ac8b6",width=2)
    d.text((30,32),"桔了个仔",font=font(11),fill="#9ed4bf")
    lines=spec["title"].split("\n")
    if not 1<=len(lines)<=2 or not spec["subtitle"].strip():
        raise ValueError("封面须有标题（至多两行）和副标题")
    for i,line in enumerate(lines):
        f=typography(d,line,415,24)
        d.text((31,72+36*i),line,font=f,fill="#ffe4a2")
    d.text((31,155),spec["subtitle"],font=typography(d,spec["subtitle"],412,13),fill="#f5eade")
    d.rectangle((0,234,479,269),fill="#5b4950")
    host(im,"小橙",85,247,1,scale=2);host(im,"桔哥",395,247,1,scale=2);cat(im,240,246,1)
    return im


def subtitle(speaker,text):
    im=Image.new("RGBA",(1920,152))
    if text:
        d=ImageDraw.Draw(im)
        d.rectangle((0,0,1919,151),fill="#1d2031")
        accent={"小橙":"#ffacc4","桔哥":"#9ae3cf"}.get(speaker,"#eac58f")
        d.rectangle((68,42,74,104),fill=accent)
        d.text((92,76),speaker,font=typography(d,speaker,162,37),fill=accent,anchor="lm")
        face=typography(d,text,1540,53,34)
        d.text((1050,76),text,font=face,fill="#fff9eb",anchor="mm")
    return im


def norm(text):
    return "".join(c.lower() for c in text if c.isalnum())


def pieces(text):
    terms=re.findall(r"[A-Za-z0-9]+(?:[./'’-][A-Za-z0-9]+)*|.",text)
    groups=[];part=""
    for tok in terms:
        if part and len(part)+len(tok)>29 and tok not in "，。！？、：；”」":
            groups.append(part.strip());part=""
        part+=tok
        if len(part)>9 and tok in "，。！？；":
            groups.append(part.strip());part=""
    if part.strip():groups.append(part.strip())
    return groups


def captions(cue,frames,words,lead,duration):
    label=cue.get("speaker","试听")
    if "clip" in cue:
        return [(0,frames,label,cue.get("caption",""))]
    if "subs" in cue:
        starts=[(round((lead+v["at"])*FPS),v["text"]) for v in cue["subs"]]
        if not starts or cue["subs"][0]["at"]!=0 or "".join(s for _,s in starts).replace(" ","")!=cue["text"].replace(" ",""):
            raise ValueError("subs 须从 0 秒开始，文字合并后对应整句台词")
        starts[0]=(0,starts[0][1])
    else:
        groups=pieces(cue["text"])
        if len(groups)==1:starts=[(0,groups[0])]
        else:
            import bisect
            if not words:
                raise ValueError("较长的本地配音请提供 subs 的逐句起点")
            offsets=[];times=[];k=0
            for sec,word in words:
                offsets.append(k);times.append(sec);k+=len(norm(word))
            pos=0;starts=[]
            for part in groups:
                mark=max(0,bisect.bisect_right(offsets,round(pos*k/max(1,len(norm(cue["text"])))))-1)
                onset=round((lead+min(duration,times[mark]))*FPS)
                starts.append((0 if not starts else max(starts[-1][0]+1,onset),part))
                pos+=len(norm(part))
    if not starts or any(a<0 or a>=frames or (i and a<=starts[i-1][0]) for i,(a,_) in enumerate(starts)):
        raise ValueError("字幕时间须递增且在此段音频范围内")
    return [(start,starts[i+1][0] if i+1<len(starts) else frames,label,s) for i,(start,s) in enumerate(starts)]
