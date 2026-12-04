import json
import os
import re
import shutil
import subprocess
from pathlib import Path
from PIL import Image, ImageDraw


def research(base, manifest, output):
    import imageio_ffmpeg
    files=[base/f['path'] for f in manifest if f['stage']=='source']
    app=next((p for p in files if p.name.endswith('app-store.json')),None)
    info=json.loads(app.read_text(encoding='utf-8-sig')) if app else {}
    idea=json.loads(next(p for p in files if p.name.endswith('idea.json')).read_text(encoding='utf-8'))
    info=(info.get('results') or [info])[0]
    name=info.get('trackName') or info.get('name') or idea['idea'][:100]
    query=str(name)+' gameplay walkthrough'
    log=output/'reference-search.txt'
    movies=[(p,p.name) for p in files if p.suffix.lower() in ('.mp4','.mov','.webm')]
    tool=shutil.which('yt-dlp')
    with log.open('w',encoding='utf-8') as stream:
        stream.write(query+'\n');stream.flush()
        if tool:
            try:
                subprocess.run([tool,'--ignore-config','--no-playlist','--no-write-playlist-metafiles','--socket-timeout','6','--retries','0','--max-filesize','60M','--match-filter','duration <= 1200','-f','bv[height<=720][protocol=https]/bv[height<=720]/bv/best','--write-info-json','-o',str(base/'youtube.%(ext)s'),'ytsearch2:'+query,'--max-downloads','1'],stdout=stream,stderr=subprocess.STDOUT,timeout=60)
            except subprocess.TimeoutExpired:stream.write('YouTube search timed out\n')
        else:stream.write('yt-dlp unavailable\n')
    metadata=base/'youtube.info.json'
    if metadata.exists():
        record=json.loads(metadata.read_text(encoding='utf-8'))
        media=next((p for p in base.glob('youtube.*') if p.suffix in ('.mp4','.mkv','.webm')),None)
        if media:movies.insert(0,(media,record['webpage_url']))
    sheets=[]
    for i,(movie,source) in enumerate(movies[:2]):
        folder=base/f'frames-{i}';folder.mkdir()
        # Save adjacent frames at each sampled instant so movement and contact are observable.
        subprocess.run([imageio_ffmpeg.get_ffmpeg_exe(),'-v','error','-i',str(movie),'-t','90','-vf',"fps=10,select='lt(mod(n,10),3)',scale=-2:240",'-fps_mode','vfr','-frames:v','270',str(folder/'%03d.jpg')],check=True,timeout=120)
        frames=sorted(folder.glob('*.jpg'))
        for offset in range(0,len(frames),30):
            page=frames[offset:offset+30]
            width=Image.open(page[0]).width
            sheet=Image.new('RGB',(width*6,264*((len(page)+5)//6)),'white');draw=ImageDraw.Draw(sheet)
            for k,p in enumerate(page):
                n=offset+k;x=k%6*width;y=k//6*264
                with Image.open(p) as frame:sheet.paste(frame,(x,y))
                draw.text((x+3,y+240),f'{n//3+n%3/10:.1f} s',fill='black')
            dest=output/f'frames-{i}-{offset//30}.jpg';sheet.save(dest);sheets.append(dest)
        with log.open('a',encoding='utf-8') as stream:stream.write(f'\nframes-{i} source: {source}\n')
    kb=Path(os.environ.get('AUTO_BP_KNOWLEDGE',str(Path(__file__).resolve().parents[1]/'imports')))
    words=set(re.findall(r'\w{4,}',str(name).lower()))
    hits=[]
    if kb.is_dir():
        for p in kb.rglob('*.md'):
            if p.stat().st_size>500000:continue
            for para in p.read_text(encoding='utf-8-sig',errors='replace').split('\n\n'):
                score=len(words & set(re.findall(r'\w{4,}',para.lower())))
                if score and (str(name).casefold() in para.casefold() or score>=3):hits.append((score,p.name,para[:2000]))
    with log.open('a',encoding='utf-8') as stream:
        stream.write('\nKnowledge matches:\n'+json.dumps(sorted(set(hits),reverse=True)[:8],ensure_ascii=False))
    return sheets,log

