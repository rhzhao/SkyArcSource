"""Capture only an active SkyArc Nora photo trial, never a scoreable flight."""
import re, time, subprocess, signal
from common import require, put, now, sha
from phone import display_id

def record(dev, folder, wait, arm, period):
    raw=wait(r'^Nora startup_ms=')
    require(f'Duo219 arm={arm} ' in raw and 'Duo aircraft=Arc07' in raw and
            'Nora-01 ' in raw and f'period={period}' in raw and 'rt_render=true' in raw,
            'not the requested Arc07 trial')
    screen=display_id(dev)
    log=folder/'launch.log'
    video=folder/'flight.mp4'
    def interrupted(s):
        return any(x in s for x in ('Duo done','interrupted=true','panicked at','save error','terminated due to','Duo photo error','Duo219 stale','GP219 error','disconnected'))
    s=log.read_text(errors='replace')
    require(not interrupted(s) and 'Nora-02 ' not in s, 'late capture')
    events=[]
    origin=time.monotonic()
    seen=set()
    def event(name):events.append([name,round(time.monotonic()-origin,6)])
    def observe(text):
        for i in range(1,6):
            mark=f'Nora-{i:02} '
            if mark in text and i not in seen:
                event(mark.strip());seen.add(i)
    observe(s)
    ok=False
    with (folder/'capture.log').open('xb')as f:
        event('start')
        rec=subprocess.Popen(['xcrun','devicectl','device','capture','screenrecording','--device',dev,
            '--display-unique-id',screen,'--no-wake-display','--duration','55','--timeout','75',
            '--destination',str(video),'--codec','h264'],stdout=f,stderr=subprocess.STDOUT)
        try:
            while rec.poll() is None:
                s=log.read_text(errors='replace')
                observe(s)
                if interrupted(s) or time.monotonic()-origin>54:
                    ok='Duo done rows=690 interrupted=false' in s
                    event('stop' if ok else 'abort')
                    break
                time.sleep(.025)
        finally:
            if rec.poll() is None:
                try:rec.send_signal(signal.SIGINT)
                except ProcessLookupError:pass
            try:rec.wait(timeout=18)
            except subprocess.TimeoutExpired:
                rec.terminate()
                try:rec.wait(timeout=5)
                except subprocess.TimeoutExpired:rec.kill();rec.wait()
            event('closed')
            put(folder/'events.json',dict(at=now(),cues=events,rc=rec.returncode,observed_done=ok,
                video=sha(video) if video.is_file() else None,scored=False,source='integrated-display H264, console cues approximate only'))
    require(ok and seen==set(range(1,6)) and video.is_file() and video.stat().st_size>50000,'incomplete flight capture')
