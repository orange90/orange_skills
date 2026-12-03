"""Original ticket booth. Replace with subject-specific artwork for the next episode."""
from math import sin, pi
from PIL import Image, ImageDraw

INK="#2b3146"; GOLD="#dfaa6c"; PAPER="#ffe8c1"; MINT="#a4dac2"
def ease(v):
    v=max(0,min(1,v));return v*v*(3-2*v)

def draw(cue,clock,kit):
    p,t,now=clock["p"],clock["t"],clock["global_t"];shot=cue["shot"]
    digital=shot in ("ledger","gate")
    im=Image.new("RGB",(480,270),"#4b5e69" if digital else "#966967");d=ImageDraw.Draw(im)
    for x in range(-20,520,47):
        xx=x+round(6*sin(now*.19));d.rectangle((xx,16,xx+32,89),fill="#758f90" if digital else "#d6a97e")
        for k in (9,21):d.line((xx+k,16,xx+k,90),fill=INK,width=2)
    d.rectangle((0,89,479,230),fill="#455466" if digital else "#77555a")
    for x in range(0,480,16):d.polygon([(x,89),(x+8,102),(x+16,89)],fill=GOLD)
    d.rectangle((0,189,479,269),fill="#705550");d.rectangle((0,188,479,194),fill=GOLD)
    for y in (214,241):d.line((0,y,479,y),fill=INK)
    who=cue["speaker"];active=clock["speaking"]
    kit.host(im,"小橙",58,202,now,who=="小橙" and active,3)
    kit.host(im,"桔哥",423,202,now+.4,who=="桔哥" and active,3)
    kit.cat(im,70+int(198*ease(p)) if shot=="gate" else 78,225-abs(int(3*sin(t*5))),now,2)
    if shot in ("slips","stamp"):
        for i,onset in enumerate((.06,.46)):
            if p < onset and shot=="slips":
                continue
            u=ease((p-onset)/.27) if shot=="slips" else 1
            x=144+92*i;y=round(189-72*u)
            d.rectangle((x,y,x+67,y+48),fill=PAPER,outline=INK,width=2)
            d.text((x+10,y+6),"收款收据",font=kit.font(12),fill=INK)
            d.text((x+15,y+25),"017",font=kit.font(12),fill="#9b5143")
            if shot=="stamp":
                hit=(.35,.72)[i];h=round(18*max(0,1-abs(p-hit)/.07))
                d.rectangle((x+26,84+h,x+41,98+h),fill=INK)
                d.rectangle((x+20,96+h,x+47,102+h),fill=GOLD)
                if p>=hit:d.rectangle((x+34,y+26,x+62,y+39),outline="#a15043",width=2)
        d.rectangle((140,189,310,214),fill="#705550")
        d.rectangle((140,189,310,194),fill=GOLD)
        d.line((140,214,310,214),fill=INK)
    else:
        d.rectangle((134,104,346,180),fill=INK,outline=MINT,width=2)
        # Demonstrate the actual state change for duplicate keys.
        received=[17 for trigger in (.2,.62) if p>=trigger] if shot=="ledger" else [17,17]
        unique=list(dict.fromkeys(received));d.text((147,111),"请求",font=kit.font(12),fill=MINT)
        for i,k in enumerate(received):d.text((204+i*55,111),f"#{k}",font=kit.font(13),fill=PAPER)
        d.line((145,133,336,133),fill="#789193")
        d.text((147,145),f"已收款   {len(unique)} 笔",font=kit.font(15),fill=GOLD)
        if shot=="gate":
            lift=ease((p-.42)/.27)
            d.line((310,193,347-18*lift,193-32*lift),fill=MINT,width=5)
    return im
