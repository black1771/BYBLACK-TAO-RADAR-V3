#!/usr/bin/env python3
"""Record a real browser walkthrough of the running BYBLACK TAO RADAR V3 app.

Requires the local API server on 127.0.0.1:8000 and Playwright's Firefox browser.
Produces a silent WebM recording and, when ffmpeg is installed, an MP4 copy.
"""
from pathlib import Path
import shutil
import subprocess
import sys
from playwright.sync_api import sync_playwright

BASE = "http://127.0.0.1:8000"
OUT = Path("demo_video")
WEBM = OUT / "byblack-tao-radar-demo.webm"
MP4 = OUT / "byblack-tao-radar-demo.mp4"

SECTIONS = [
    ("/dashboard", "EN", "Dashboard overview", 28_000),
    ("/smart-selection", "EN", "Explainable Smart Selection", 38_000),
    ("/dashboard", "EN", "Miner and subnet monitoring", 28_000),
    ("/smart-selection", "TR", "Turkish interface", 18_000),
    ("/docs", "EN", "FastAPI documentation", 20_000),
]

def main():
    OUT.mkdir(parents=True, exist_ok=True)
    try:
        import urllib.request
        with urllib.request.urlopen(BASE + "/dashboard", timeout=5) as response:
            if response.status != 200:
                raise RuntimeError(f"Dashboard returned HTTP {response.status}")
    except Exception as exc:
        raise SystemExit(
            f"API server is not reachable at {BASE}. Start it with: "
            f"uvicorn api:app --host 127.0.0.1 --port 8000\nDetails: {exc}"
        )

    with sync_playwright() as p:
        browser = p.firefox.launch(headless=True)
        context = browser.new_context(
            viewport={"width": 1440, "height": 810},
            record_video_dir=str(OUT),
            record_video_size={"width": 1920, "height": 1080},
        )
        page = context.new_page()
        page.set_default_timeout(30_000)

        page.goto(BASE + "/dashboard", wait_until="networkidle")
        page.evaluate("""() => {
          localStorage.setItem('byblack-language', 'en');
        }""")
        page.reload(wait_until="networkidle")
        page.wait_for_timeout(1500)

        # Opening title card is an overlay; all subsequent footage is the real app.
        page.evaluate("""() => {
          const card = document.createElement('div');
          card.id = 'byblack-demo-title';
          card.innerHTML = '<div style="font-size:18px;letter-spacing:4px;opacity:.8">BITTENSOR DEVELOPER TOOLS</div><div style="font-size:48px;font-weight:750;margin-top:22px">BYBLACK TAO RADAR V3</div><div style="font-size:23px;margin-top:18px">Subnet & Miner Observability</div><div style="font-size:16px;margin-top:34px;opacity:.75">Open-source · MIT License · English / Türkçe</div>';
          Object.assign(card.style, {
            position:'fixed', inset:'0', zIndex:'2147483647', display:'flex',
            flexDirection:'column', justifyContent:'center', alignItems:'center',
            textAlign:'center', color:'#fff',
            background:'linear-gradient(135deg,#101827,#173b52)',
            fontFamily:'Arial,sans-serif'
          });
          document.body.appendChild(card);
        }""")
        page.wait_for_timeout(5000)
        page.evaluate("""() => document.getElementById('byblack-demo-title')?.remove()""")

        for path, lang, title, duration in SECTIONS:
            page.goto(BASE + path, wait_until="networkidle")
            if path != "/docs":
                page.evaluate("(lang) => localStorage.setItem('byblack-language', lang.toLowerCase())", lang)
                page.reload(wait_until="networkidle")
            page.wait_for_timeout(1800)
            page.evaluate("""(title) => {
              const old = document.getElementById('byblack-demo-caption');
              if (old) old.remove();
              const cap = document.createElement('div');
              cap.id = 'byblack-demo-caption';
              cap.textContent = title;
              Object.assign(cap.style, {
                position:'fixed', left:'24px', bottom:'20px', zIndex:'2147483647',
                padding:'12px 18px', borderRadius:'10px',
                background:'rgba(10,18,28,.88)', color:'#fff',
                font:'600 18px Arial,sans-serif', boxShadow:'0 4px 18px #0005'
              });
              document.body.appendChild(cap);
            }""", title)
            page.wait_for_timeout(duration)
            page.evaluate("""() => {
              document.getElementById('byblack-demo-caption')?.remove();
              window.scrollTo({top: Math.min(520, document.body.scrollHeight), behavior:'instant'});
            }""")
            page.wait_for_timeout(2500)
            page.evaluate("() => window.scrollTo({top:0, behavior:'instant'})")
            page.wait_for_timeout(1200)

        video = page.video
        context.close()
        browser.close()
        if video is None:
            raise SystemExit("Playwright did not create a video.")
        generated = Path(video.path())
        if generated.resolve() != WEBM.resolve():
            shutil.copy2(generated, WEBM)
        print(f"WEBM: {WEBM.resolve()}")

    ffmpeg = shutil.which("ffmpeg")
    if ffmpeg:
        subprocess.run([
            ffmpeg, "-y", "-i", str(WEBM), "-c:v", "libx264",
            "-preset", "medium", "-crf", "21", "-pix_fmt", "yuv420p",
            "-movflags", "+faststart", str(MP4)
        ], check=True)
        print(f"MP4:  {MP4.resolve()}")
    else:
        print("ffmpeg not found; WebM is ready. Install ffmpeg to create MP4.")
    print("Recording complete. Review the video before publishing it.")

if __name__ == "__main__":
    main()
