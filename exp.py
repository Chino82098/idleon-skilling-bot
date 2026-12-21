import sys, time, subprocess, tempfile, threading
from pathlib import Path
from PIL import Image, ImageFilter, ImageChops
sys.path.insert(0,'.')
from idleon_bot import xpread as X, winocr, capture, winkeys
def pil(f):
    b,g,r,a=Image.frombytes("RGBA",(f.width,f.height),f.data).split(); return Image.merge("RGB",(r,g,b))
def fr(im):
    r,g,b=im.convert("RGB").split(); a=Image.new("L",im.size,255); return X.Frame(*im.size,Image.merge("RGBA",(b,g,r,a)).tobytes())
def exp_ocr():
    for name in ("full","split"):
        f=fr(Image.open(f"tests/fixtures/{name}.png")); p=X.locate(f)
        for kind,box,tint in (("lvl",X.LEVEL_BOX,60),("xp",X.XP_TEXT_BOX,12)):
            c=p.crop(f,box)
            if kind=="xp": c=X._drop_highlight(c)
            mask=Image.new("L",(c.width,c.height),255)
            for y in range(c.height):
                for x in range(c.width):
                    if X._is_text(c.rgb(x,y),tint): mask.putpixel((x,y),0)
            gray=pil(c).convert("L").point(lambda v:255-v)
            for src,base in (("mask",mask),("gray",gray)):
                for capw in (20,30,40,60,90):
                    # cap height is about 0.0105 of the picture height
                    s=capw/(0.0105*p.h)
                    for blur in (0,1,2):
                        im=base.resize((max(1,round(c.width*s)),max(1,round(c.height*s))),Image.LANCZOS if blur else Image.BICUBIC)
                        if blur: im=im.filter(ImageFilter.GaussianBlur(capw*0.05*blur))
                        out=Image.new("L",(im.width+60,im.height+60),255 if src=="mask" else 170); out.paste(im,(30,30))
                        print("OCR",name,kind,src,capw,blur,repr(winocr.recognize(fr(out))))
def center(hwnd,flags):
    old=(capture.PW_CLIENTONLY,capture.PW_RENDERFULLCONTENT)
    capture.PW_CLIENTONLY,capture.PW_RENDERFULLCONTENT=flags,0
    f=capture.grab(hwnd); capture.PW_CLIENTONLY,capture.PW_RENDERFULLCONTENT=old
    return f and (f.width,f.height,f.rgb(f.width//2,f.height//2))
def exp_cap():
    import tkinter
    capture.enable_dpi_awareness()
    page=Path(tempfile.mkdtemp())/"p.html"
    page.write_text("<title>fake game 8f3a1c</title><body style='margin:0;background:#f00'><canvas id=c width=600 height=400></canvas><script>let n=0;const g=c.getContext('2d');function d(){n=(n+1)%256;g.fillStyle='rgb(255,0,'+n+')';g.fillRect(0,0,600,400);requestAnimationFrame(d)}d()</script>")
    edge=r"C:\Program Files (x86)\Microsoft\Edge\Application\msedge.exe"
    pr=subprocess.Popen([edge,"--app="+page.as_uri(),"--user-data-dir="+tempfile.mkdtemp(),"--no-first-run","--window-size=600,400","--window-position=100,100"])
    h=None
    for _ in range(30):
        time.sleep(.5); h=winkeys.find_window("fake game 8f3a1c","msedge.exe")
        if h: break
    print("CAP edge hwnd",h); time.sleep(3)
    for fl in (1,2,3): print("CAP edge uncovered",fl,h and center(h,fl))
    t=tkinter.Tk(); t.title("cover 8f3a1c"); t.configure(bg="#00f"); t.geometry("900x700+20+20"); t.attributes("-topmost",True)
    end=time.time()+3
    while time.time()<end: t.update(); time.sleep(.02)
    for i in range(4):
        for fl in (1,2,3): print("CAP edge covered",i,fl,h and center(h,fl))
        t.update(); time.sleep(1)
    th=winkeys.find_window("cover 8f3a1c","python.exe")
    for fl in (0,1,2,3): print("CAP tk after pump",fl,center(th,fl))
    pr.kill()
for fn in (exp_cap,exp_ocr):
    try: fn()
    except Exception as e:
        import traceback; traceback.print_exc()
