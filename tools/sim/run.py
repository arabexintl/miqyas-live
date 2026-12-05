import json, asyncio, time, re, sys
from playwright.async_api import async_playwright
import os, pathlib
HERE=pathlib.Path(__file__).resolve().parent
ROOT=str(HERE.parent.parent)
OUT=os.environ.get('SIM_OUT', str(HERE/'out')); os.makedirs(OUT, exist_ok=True)
BANK=os.environ.get('MIQYAS_BANK')  # optional local copy of questions.json; otherwise fetched from jsDelivr
store={}
pages=[]
def norm(p): return [k for k in (p or '').split('/') if k]
def resolve(v):
    if isinstance(v,dict):
        if v.get('.sv')=='timestamp': return int(time.time()*1000)
        return {k:resolve(x) for k,x in v.items() if x is not None}
    return v
def setp(path,v):
    global store
    ks=norm(path); v=resolve(v)
    if not ks: store=v or {}; return
    c=store
    for k in ks[:-1]:
        if not isinstance(c.get(k),dict): c[k]={}
        c=c[k]
    if v is None: c.pop(ks[-1],None)
    else: c[ks[-1]]=v
def getp(path):
    c=store
    for k in norm(path):
        if not isinstance(c,dict): return None
        c=c.get(k)
    return c
errors=[]
async def broadcast():
    t=json.dumps(store)
    for p in pages:
        try: await p.evaluate(f"window.__dbChanged && window.__dbChanged({t})")
        except Exception as e: pass
async def binding(source, op, path=None, val=None):
    if op=='get': return getp(path)
    if op=='hello': await broadcast(); return None
    if op=='set': setp(path,val)
    if op=='update':
        for k,v in val.items(): setp(path+'/'+k,v)
    await broadcast()
    return None
html=open(ROOT+'/index.html').read().replace('https://www.gstatic.com/firebasejs/13.4.0/firebase-database.js','/mock.js').replace('https://www.gstatic.com/firebasejs/13.4.0/firebase-auth.js','/mockauth.js')
html=re.sub(r'import \{ initializeApp \}[^\n]*\n','',html).replace('const app = initializeApp(firebaseConfig);','const app=null;')
async def handler(route):
    u=route.request.url
    if u.startswith('http://miqyas.test/'):
        path=u.split('http://miqyas.test')[1].split('?')[0].split('#')[0]
        if path=='/' : return await route.fulfill(body=html, content_type='text/html')
        if path=='/mockauth.js': return await route.fulfill(path=str(HERE/'mockauth.js'), content_type='text/javascript')
        if path.endswith('.png'): return await route.fulfill(path=ROOT+path)
        if path=='/mock.js': return await route.fulfill(path=str(HERE/'mock.js'), content_type='text/javascript')
        if path.startswith('/bank-'): return await route.fulfill(path=ROOT+path, content_type='application/octet-stream')
    if 'jsdelivr' in u:
        if BANK: return await route.fulfill(path=BANK, content_type='application/json', headers={'access-control-allow-origin':'*'})
        return await route.continue_()
    if 'qrcode' in u: return await route.fulfill(body='window.QRCode=function(el,o){el.style.cssText="width:170px;height:170px;background:repeating-conic-gradient(#0F3D3E 0 25%,#fff 0 50%) 0 0/20px 20px"}', content_type='text/javascript')
    return await route.abort()
async def newpage(br, name):
    ctx=await br.new_context(viewport={'width':1280,'height':800} if name=='host' else {'width':390,'height':800})
    await ctx.expose_binding('__db', binding)
    await ctx.route('**/*', handler)
    p=await ctx.new_page()
    p.on('pageerror', lambda e: errors.append(f'{name}: {e}'))
    p.on('console', lambda m: m.type=='error' and errors.append(f'{name} console: {m.text}'))
    pages.append(p); return p
async def main():
    async with async_playwright() as pw:
        br=await pw.chromium.launch(executable_path=os.environ.get('CHROME') or None, args=['--no-sandbox'])
        h0=await newpage(br,'home'); await h0.goto('http://miqyas.test/'); await h0.wait_for_timeout(800); await h0.screenshot(path=OUT+'/0home.png'); pages.remove(h0)
        host=await newpage(br,'host')
        await host.goto('http://miqyas.test/')
        uid=await host.evaluate("sessionStorage.getItem('muid')")
        setp('games/111111',{'meta':{'title':'old','total':5,'time':10,'host':uid,'created':1},'state':{'phase':'final','i':4}})
        setp('games/222222',{'meta':{'title':'old-other','total':5,'time':10,'host':'someoneelse','created':1},'state':{'phase':'final','i':4}})
        await host.evaluate("localStorage.setItem('miqyas_hosted', JSON.stringify([{pin:'111111',at:1},{pin:'222222',at:1}]))")
        await host.goto('http://miqyas.test/#host')
        await host.wait_for_timeout(1500)
        print('cleanup: own old game gone =', getp('games/111111') is None, '| other host game kept =', getp('games/222222') is not None)
        await host.wait_for_function("document.getElementById('sAvail').textContent.includes('match')", timeout=15000)
        print('avail:', await host.text_content('#sAvail'))
        # choose 5 questions, 10s
        await host.click('#sCount >> text="5"'); await host.click('#sTime >> text="10 s"')
        await host.click('#sLevels >> text=Hard'); await host.wait_for_timeout(500)
        print('avail2:', await host.text_content('#sAvail'))
        await host.screenshot(path=OUT+'/1setup.png')
        await host.click('#sCreate')
        await host.wait_for_selector('#vLobby:not(.hidden)')
        pin=(await host.text_content('#lPin')).replace(' ','')
        print('pin', pin)
        players=[]
        for n in ['Fatima','Yusuf','أحمد']:
            p=await newpage(br,n)
            await p.goto(f'http://miqyas.test/?pin={pin}')
            await p.fill('#jName', n); await p.click('#jBtn')
            await p.wait_for_selector('#vPlayer:not(.hidden)')
            players.append(p)
        # duplicate name check
        d=await newpage(br,'dup'); await d.goto(f'http://miqyas.test/?pin={pin}'); await d.fill('#jName','fatima'); await d.click('#jBtn'); await d.wait_for_timeout(500)
        print('dup err:', await d.text_content('#jErr')); pages.remove(d)
        await host.wait_for_timeout(500)
        print('lobby count', await host.text_content('#lCount'))
        await host.screenshot(path=OUT+'/2lobby.png')
        await players[0].screenshot(path=OUT+'/3plobby.png')
        await host.click('#lStart')
        for qi in range(5):
            await host.wait_for_selector('#vHQ:not(.hidden)')
            await players[0].wait_for_selector('.popts button', timeout=5000)
            if qi==0:
                await host.screenshot(path=OUT+'/4hq.png'); await players[0].screenshot(path=OUT+'/5pq.png')
            # p0 answers each correctly? we don't know answer; read from host's H
            a=await host.evaluate("JSON.parse(localStorage.miqyas_host).qs[%d].a"%qi)
            await players[0].click(f'.popts button.o{a}')
            await players[1].click(f'.popts button.o{(a+1)%4}')
            if qi%2==0: await players[2].click(f'.popts button.o{a}')
            # wait for reveal (all answered or timer)
            await host.wait_for_selector('#hBoard:not(.hidden)', timeout=15000)
            await players[0].wait_for_timeout(600)
            if qi==0:
                await host.screenshot(path=OUT+'/6reveal.png'); await players[0].screenshot(path=OUT+'/7pgood.png'); await players[1].screenshot(path=OUT+'/8pbad.png')
            print('Q',qi+1,'answers',await host.text_content('#hAns'), '| p0:', (await players[0].text_content('#pBody'))[:60])
            await host.click('#hBoard')
            await host.wait_for_selector('#vHB:not(.hidden)')
            if qi<4:
                if qi==0: await host.screenshot(path=OUT+'/9board.png')
                await host.click('#bNext')
        await host.wait_for_timeout(500)
        await host.screenshot(path=OUT+'/10final.png'); await players[2].screenshot(path=OUT+'/11pfinal.png')
        print('final p0:', await players[0].text_content('#pBody'))
        print('scores:', {v['name']:v['score'] for v in getp(f'games/{pin}/players').values()})
        async with host.expect_download() as dl: await host.click('#bCsv')
        f=await (await dl.value).path(); print(open(f,encoding='utf-8-sig').read()[:400])
        print('ERRORS', errors)
        await br.close()
if __name__ == '__main__':
    asyncio.run(main())
