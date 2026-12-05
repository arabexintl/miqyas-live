# Custom-quiz scenario: build a quiz in the editor (typed + pasted rows), import a CSV,
# export JSON, then play the quiz "as written" with 2 players.  Uses the mock Firebase from run.py.
import asyncio, json, os, sys, pathlib
sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent))
import run as R
from playwright.async_api import async_playwright

OUT = R.OUT
fails = []
def check(name, ok, extra=''):
    print(('  ok   ' if ok else '  FAIL ') + name + (f'  [{extra}]' if extra and not ok else ''))
    if not ok: fails.append(name)

PASTE = "Question\tCorrect\tWrong\tWrong\tWrong\tExplanation\n" \
        "How many surahs are in the Qur'an?\t114\t113\t112\t120\tThe Qur'an has 114 surahs.\n" \
        "ما معنى «مقياس»؟\tMeasure\tWindow\tMarket\n" \
        "The Arabic word for 'court' is محكمة\tTrue\tFalse\n"
CSV = '﻿Question,Correct,Wrong,Wrong\n"Capital of Oman, in Arabic?",مسقط,الدوحة,الرياض\nSecond?,Yes,No\n'

async def main():
    async with async_playwright() as pw:
        br = await pw.chromium.launch(executable_path=os.environ.get('CHROME') or None, args=['--no-sandbox'])
        host = await R.newpage(br, 'host')
        await host.goto('http://miqyas.test/#host'); await host.wait_for_timeout(800)
        await host.click('#sSource >> text="My quizzes"')
        check('empty state shown', 'first quiz' in await host.text_content('#sAvail'))
        check('create disabled with no quiz', await host.is_disabled('#sCreate'))

        await host.click('text="+ New quiz"'); await host.wait_for_selector('#vEdit:not(.hidden)')
        await host.click('#eSave')
        check('save blocked without title', 'title' in (await host.text_content('#eErr')))
        await host.fill('#eTitle', 'Seerah quiz — Week 3')
        c = host.locator('.qcard').nth(0)
        await c.locator('textarea').fill('Where was the Prophet ﷺ born?')
        await c.locator('.optrow input.input').nth(0).fill('Madinah')
        await c.locator('.optrow input.input').nth(1).fill('Makkah')
        await host.click('#eSave')
        check('save blocked without correct answer', 'mark the correct answer' in await host.text_content('#eErr'), await host.text_content('#eErr'))
        await c.locator('input[type=radio]').nth(1).check()
        await host.fill('#ePaste', PASTE); await host.click('#ePasteBtn')
        check('pasted rows added (header skipped, blanks replaced)', await host.locator('.qcard').count() == 4, str(await host.locator('.qcard').count()))
        await host.screenshot(path=OUT + '/c1editor.png', full_page=True)
        await host.click('#eSave'); await host.wait_for_selector('#vSetup:not(.hidden)')
        check('saved + selected', '4 questions in this quiz' in await host.text_content('#sAvail'), await host.text_content('#sAvail'))
        saved = await host.evaluate("JSON.parse(localStorage.miqyas_quizzes)")
        q = saved[0]['qs']
        check('typed question kept 2 answers, correct = Makkah', q[0]['o'] == ['Madinah', 'Makkah'] and q[0]['a'] == 1, str(q[0]))
        check('pasted Arabic row has 3 answers', len(q[2]['o']) == 3 and q[2]['a'] == 0)
        check('explanation kept', q[1]['e'] == "The Qur'an has 114 surahs.")

        # edit then cancel keeps data
        await host.click('.qitem >> text="Edit"'); await host.wait_for_selector('#vEdit:not(.hidden)')
        check('editor reloads 4 questions', await host.locator('.qcard').count() == 4)
        await host.click('#eCancel'); await host.wait_for_selector('#vSetup:not(.hidden)')

        # import CSV (quoted comma, BOM)
        p = R.OUT + '/oman.csv'; open(p, 'w', encoding='utf-8').write(CSV)
        await host.set_input_files('#sImport', p); await host.wait_for_timeout(400)
        check('CSV import created + selected quiz', '2 questions in this quiz' in await host.text_content('#sAvail'), (await host.text_content('#sAvail')) + ' / ' + await host.text_content('#sErr'))
        imp = (await host.evaluate("JSON.parse(localStorage.miqyas_quizzes)"))[0]
        check('quoted comma kept in question', imp['qs'][0]['q'] == 'Capital of Oman, in Arabic?' and imp['title'] == 'oman', str(imp))

        # bad import shows an error
        bad = R.OUT + '/bad.json'; open(bad, 'w').write('{"hello":1}')
        await host.set_input_files('#sImport', bad); await host.wait_for_timeout(300)
        check('bad JSON rejected', "isn't a Miqyas Live quiz" in await host.text_content('#sErr'))

        # export the seerah quiz and re-import it
        await host.click('.qitem:has-text("Seerah")')
        async with host.expect_download() as dl: await host.click('.qitem:has-text("Seerah") >> text="Export"')
        data = json.load(open(await (await dl.value).path(), encoding='utf-8'))
        check('export is a quiz file', data.get('format') == 'miqyas-live-quiz' and len(data['qs']) == 4)

        # play it as written
        await host.click('.qitem:has-text("Seerah")')
        await host.click('#sOrder >> text="As written"'); await host.click('#sCount >> text="All (max 50)"'); await host.click('#sTime >> text="10 s"')
        await host.screenshot(path=OUT + '/c2setup.png')
        await host.click('#sCreate'); await host.wait_for_selector('#vLobby:not(.hidden)')
        pin = (await host.text_content('#lPin')).replace(' ', '')
        ps = []
        for n in ['Aisha', 'Omar']:
            pg = await R.newpage(br, n); await pg.goto(f'http://miqyas.test/?pin={pin}')
            await pg.fill('#jName', n); await pg.click('#jBtn'); await pg.wait_for_selector('#vPlayer:not(.hidden)'); ps.append(pg)
        await host.wait_for_timeout(300); await host.click('#lStart')
        for i, src in enumerate(q):
            await host.wait_for_selector('#vHQ:not(.hidden)')
            await ps[0].wait_for_selector('.popts button', timeout=5000)
            check(f'Q{i+1} in written order', (await host.text_content('#hQ')) == src['q'])
            n_opts = await ps[0].locator('.popts button').count()
            check(f'Q{i+1} player sees {len(src["o"])} answers', n_opts == len(src['o']), str(n_opts))
            if i == 0: await host.screenshot(path=OUT + '/c3hq.png'); await ps[0].screenshot(path=OUT + '/c4pq.png')
            a = await host.evaluate(f"JSON.parse(localStorage.miqyas_host).qs[{i}].a")
            check(f'Q{i+1} correct option text preserved after shuffle', (await host.evaluate(f"(h=>h.qs[{i}].o[h.qs[{i}].a])(JSON.parse(localStorage.miqyas_host))")) == src['o'][src['a']])
            await ps[0].click(f'.popts button.o{a}')
            await ps[1].click(f'.popts button.o{(a+1) % n_opts}')
            await host.wait_for_selector('#hBoard:not(.hidden)', timeout=15000)
            if i == 1: await host.screenshot(path=OUT + '/c5reveal.png')
            await host.click('#hBoard'); await host.wait_for_selector('#vHB:not(.hidden)')
            if i < len(q) - 1: await host.click('#bNext')
        await host.wait_for_timeout(400)
        await host.screenshot(path=OUT + '/c6final.png')
        sc = {v['name']: v['score'] for v in R.getp(f'games/{pin}/players').values()}
        check('Aisha wins, Omar 0', sc['Aisha'] > 4000 and sc['Omar'] == 0, str(sc))
        check('no page errors', not [e for e in R.errors if 'ERR_FAILED' not in e], str(R.errors))
        await br.close()
    print(f"\n{'ALL PASSED' if not fails else str(len(fails)) + ' FAILED'}")
    sys.exit(1 if fails else 0)

asyncio.run(main())
