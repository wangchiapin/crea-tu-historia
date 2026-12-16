# 登入／訂閱／雲端／房間測試。用假的 Firebase（不連網、不碰真資料；資料庫規則不在這裡測）。
# 執行：python3 tests/test_login.py
import json, os, subprocess, sys, time
from playwright.sync_api import sync_playwright

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
PORT = 8791
URL = f'http://localhost:{PORT}/index.html'

APP_JS = "export const initializeApp = (cfg, name) => ({ name: name || '[DEFAULT]', projectId: cfg.projectId });"
AUTH_JS = """
const K = (a) => 'mock_auth_' + a.name;
const mk = (a) => ({ app: a, get currentUser() { return JSON.parse(localStorage.getItem(K(a)) || 'null'); }, authStateReady: async () => {} });
export const getAuth = mk;
export class GoogleAuthProvider {}
export const signInWithPopup = async (au) => localStorage.setItem(K(au.app), localStorage.getItem('mock_popup_user'));
export const signInAnonymously = async (au) => localStorage.setItem(K(au.app), JSON.stringify({ uid: 'anon1', isAnonymous: true }));
export const signOut = async (au) => localStorage.removeItem(K(au.app));
"""
FS_JS = """
const db_ = () => JSON.parse(localStorage.getItem('mock_db') || '{}');
const save = (d) => localStorage.setItem('mock_db', JSON.stringify(d));
export const getFirestore = (app) => app.projectId;
export const doc = (db, ...p) => db + '/' + p.join('/');
const wrap = (v) => v && v.__ts ? { toMillis: () => v.__ts } : v;
const snap = (v) => ({ exists: () => !!v, data: () => v && Object.fromEntries(Object.entries(v).map(([k, x]) => [k, wrap(x)])) });
export const getDoc = async (r) => snap(db_()[r]);
export const setDoc = async (r, v) => { const d = db_(); d[r] = v; save(d); };
export const updateDoc = async (r, v) => { const d = db_(); d[r] = Object.assign({}, d[r], v); save(d); };
export const deleteDoc = async (r) => { const d = db_(); delete d[r]; save(d); };
export const serverTimestamp = () => ({ __ts: Date.now() });
export const Timestamp = { fromMillis: (ms) => ({ __ts: ms }) };
export const onSnapshot = (r, cb) => { cb(snap(db_()[r])); const h = () => cb(snap(db_()[r])); window.addEventListener('storage', h); return () => window.removeEventListener('storage', h); };
"""
C, O = 'subscription-48d3c', 'memorma-24dab'
ADMIN = {'uid': 'ben', 'email': 'a2224907@gmail.com', 'emailVerified': True, 'isAnonymous': False}
SUB = {'uid': 'sub1', 'email': 'sub@example.com', 'emailVerified': True, 'isAnonymous': False}
FREE = {'uid': 'free1', 'email': 'free@example.com', 'emailVerified': True, 'isAnonymous': False}
PNG = bytes.fromhex('89504e470d0a1a0a0000000d4948445200000001000000010806000000' '1f15c4890000000d49444154789c6360000002000154a24f5d0000000049454e44ae426082')
PLAN = {f'{C}/site_plans/sub1': {'plan': 'month', 'expiresAt': {'__ts': int(time.time() * 1000) + 86400000}}}
fails = []

def check(name, ok):
    print(('PASS ' if ok else 'FAIL ') + name)
    if not ok: fails.append(name)

def route(r):
    u = r.request.url
    for key, body in (('firebase-app.js', APP_JS), ('firebase-auth.js', AUTH_JS), ('firebase-firestore.js', FS_JS)):
        if u.endswith(key): return r.fulfill(body=body, content_type='text/javascript', headers={'access-control-allow-origin': '*'})
    if u.startswith(f'http://localhost:{PORT}/'): return r.continue_()
    return r.abort()

def device(browser, init, width=1280):
    ctx = browser.new_context(viewport={'width': width, 'height': 800})
    ctx.route('**/*', route)
    pg = ctx.new_page()
    errs = []
    pg.on('pageerror', lambda e: errs.append(str(e)))
    pg.goto(URL)
    pg.evaluate('(o) => { for (const [k, v] of Object.entries(o)) localStorage.setItem(k, typeof v === "string" ? v : JSON.stringify(v)); }', init)
    pg.goto(URL)
    return ctx, pg, errs

def teacher(pg):
    pg.wait_for_selector('[data-a="draw"]'); pg.wait_for_timeout(900)

db = lambda pg: pg.evaluate('JSON.parse(localStorage.getItem("mock_db") || "{}")')
top = lambda pg: pg.inner_text('.ttop')
def upload(pg, n):
    pg.set_input_files('#uFile', [{'name': f'p{i}.png', 'mimeType': 'image/png', 'buffer': PNG} for i in range(n)]); pg.wait_for_timeout(2500)

srv = subprocess.Popen([sys.executable, '-m', 'http.server', str(PORT), '-d', ROOT], stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
time.sleep(1)
try:
    with sync_playwright() as p:
        b = p.chromium.launch()

        # 1 免費老師
        ctx, pg, errs = device(b, {'mock_popup_user': FREE, 'mock_db': {}})
        teacher(pg)
        check('未登入：有登入鈕', pg.is_visible('[data-a="ologin"]'))
        def gated(name, sel, title='免費登入就能用'):
            pg.click(sel); pg.wait_for_timeout(250)
            check('未登入：' + name, pg.is_visible('#gate') and title in pg.inner_text('#gate') and '看訂閱方案' in pg.inner_text('#gate'))
            if pg.query_selector('#gate'): pg.click('[data-a="gateclose"]')
        gated('白板鎖', '.ctl .stu [data-a="wb"]')
        check('未登入：白板沒打開', not pg.is_visible('.wb'))
        gated('開始計時鎖', '[data-a="tmstart"]')
        check('未登入：沒有開始計時', pg.query_selector('#timerBox') is None)
        pg.select_option('#timerSel', 'u'); pg.wait_for_timeout(250)
        check('未登入：計時選單鎖', pg.is_visible('#gate') and pg.input_value('#timerSel') == 'd120')
        pg.click('[data-a="gateclose"]')
        gated('自動計時鎖', '[data-a="tmauto"]')
        gated('自訂／說故事鎖', '[data-a="gopen"]')
        check('未登入：輸入框沒出現', pg.query_selector('#gIn') is None)
        gated('學生欄鎖', '#stuIn')
        gated('新增學生鎖', '[data-a="stuadd"]')
        gated('常錯語法鎖', '.ctl .stu [data-a="tab"][data-v="err"]')
        gated('開房＝訂閱提醒', '[data-a="openroom"]', '這是訂閱功能')
        ids = pg.evaluate('Array.from({length: 400}, () => chooseNext().im.id)')
        check('未登入：只抽到 15 張', set(ids) == set(pg.evaluate('FREE_IMGS')) and len(set(ids)) == 15)
        pg.evaluate("S.customs.push({id:'c1',tc:'舊語法',sc:'旧语法',on:true}); S.stus.push({id:'s1',n:'舊生'}); S.autoTimer = true; saveS(); render()")
        check('未登入：舊資料看不到、不會被抽', '舊生' not in pg.inner_text('#app') and pg.evaluate("!pool().some(p => p.id === 'c1')"))
        pg.click('[data-a="draw"]'); pg.wait_for_timeout(1800)
        check('未登入：抽選正常、不會自動計時', pg.query_selector('.gtitle') is not None and pg.query_selector('#timerBox') is None)
        pg.click('.ctl .stu [data-a="tab"][data-v="set"]')
        check('未登入：設定頁有上傳鈕', pg.is_visible('[data-a="upgate"]'))
        gated('上傳＝訂閱提醒', '[data-a="upgate"]', '這是訂閱功能')
        pg.click('#cTitle'); pg.wait_for_timeout(250)
        check('未登入：自訂語法點欄位鎖', pg.is_visible('#gate')); pg.click('[data-a="gateclose"]')
        pg.evaluate('document.querySelectorAll("details.bk").forEach(d => d.open = true)')
        check('未登入：85 張灰階、不勾、不能點', pg.evaluate('''() => { const L = [...document.querySelectorAll('.imgs label.locked')]; return L.length === 85 && L.every(l => l.querySelector('input').disabled && !l.querySelector('input').checked && getComputedStyle(l.querySelector('img')).filter.includes('grayscale')); }'''))
        check('未登入：數字只算能用的', '5/48' in pg.inner_text('#app') and '48/48' not in pg.inner_text('#app'))
        pg.click('.imgs label:has([data-v="lake"]) img', force=True); pg.wait_for_timeout(250)
        check('未登入：點灰的沒反應', pg.query_selector('#gate') is None)
        pg.locator('[data-a="imgnone"]').first.click(); pg.wait_for_timeout(250)
        check('未登入：全不選不動到鎖著的', pg.evaluate("S.imgsOff.length === 5 && !S.imgsOff.includes('lake')"))
        pg.locator('[data-a="imgall"]').first.click(); pg.wait_for_timeout(250)
        check('未登入：全選只選能用的', pg.evaluate("S.imgsOff.length === 0") and '5/48' in pg.inner_text('#app'))
        check('未登入：鎖著的圖沒被改動', pg.evaluate("!S.imgsOff.includes('lake')"))
        pg.click('.imgs label:has([data-v="park"]) span'); pg.wait_for_timeout(250)
        check('未登入：15 張內可勾', pg.query_selector('#gate') is None and pg.evaluate("S.imgsOff.includes('park')"))
        pg.evaluate("S.imgsOff = []; S.autoTimer = false; saveS(); tab = 'sentence'; render()")
        pg.click('[data-a="openroom"]'); pg.click('[data-a="gatelogin"]'); pg.wait_for_timeout(2000)
        check('免費登入：舊資料回來', '舊生' in pg.inner_text('#app') and pg.evaluate("pool().some(p => p.id === 'c1')"))
        check('免費登入：100 張', pg.evaluate('enabledImgs().length') == 100)
        pg.click('[data-a="gopen"]'); check('免費登入：自訂可用', pg.is_visible('#gIn')); pg.click('[data-a="gopen"]')
        pg.click('[data-a="tmstart"]'); pg.wait_for_timeout(300); check('免費登入：計時可用', pg.is_visible('#timerBox'))
        pg.click('.ctl .stu [data-a="wb"]'); pg.wait_for_timeout(400); check('免費登入：白板可用', pg.is_visible('.wb'))
        pg.click('.wbh button'); pg.wait_for_timeout(300)
        pg.click('[data-a="openroom"]'); pg.wait_for_timeout(400)
        check('免費登入：開房＝訂閱提醒、沒有登入鈕', pg.is_visible('#gate') and pg.query_selector('[data-a="gatelogin"]') is None)
        pg.click('[data-a="gateclose"]')
        check('免費：顯示免費版和訂閱方案', '（免費版）' in pg.inner_text('.acct') and '看訂閱方案' in pg.inner_text('.acct'))
        d = db(pg)
        check('免費：開不了房間', not any('sentence_rooms' in k for k in d))
        check('免費：留下會員資料、不上傳雲端', f'{C}/site_members/free1' in d and not any('sentence_teachers' in k for k in d))
        pg.click('[data-a="tab"][data-v="set"]')
        check('免費：上傳鈕看得到但不能傳', pg.query_selector('#uFile') is None and pg.is_visible('[data-a="upgate"]'))
        check('免費：看不到第 3 冊', '第3冊' not in pg.inner_text('#app') and pg.evaluate('!window.GRAMMAR_MORE'))
        check('免費：沒有錯誤', not errs); ctx.close()

        # 2 訂閱老師（在中心登入過＝預設 app 已有登入）
        ctx, pg, errs = device(b, {'mock_auth_[DEFAULT]': SUB, 'mock_db': PLAN})
        teacher(pg)
        check('訂閱：不用再登入', '（訂閱版）' in pg.inner_text('.acct'))
        check('訂閱：設定存到自己的位置', f'{C}/sentence_teachers/sub1/data/settings' in db(pg))
        check('訂閱：看不到第 3 冊', pg.evaluate('!window.GRAMMAR_MORE'))
        pg.click('[data-a="tab"][data-v="set"]'); upload(pg, 22)
        d = db(pg)
        imgs = [k for k in d if '/sub1/data/img_u_' in k]
        check('訂閱：圖片最多 20 張', len(imgs) == 20 and len(d[f'{C}/sentence_teachers/sub1/data/imgidx']['ids']) == 20)
        pg.click('[data-a="tab"][data-v="sentence"]'); pg.click('[data-a="openroom"]'); pg.wait_for_selector('#roomCode')
        code = pg.inner_text('#roomCode')
        check('訂閱：開房在中心專案', db(pg)[f'{C}/sentence_rooms/{code}']['hostUid'] == 'sub1')
        pg.click('[data-a="draw"]'); pg.wait_for_timeout(1800)
        st = ctx.new_page(); st.goto(f'{URL}?room={code}'); st.wait_for_selector('.gtitle', timeout=5000)
        check('學生：進房看得到語法點', st.inner_text('.gtitle') != '')
        check('學生：匿名身分不蓋掉老師登入', st.evaluate('JSON.parse(localStorage.getItem("mock_auth_[DEFAULT]")).uid') == 'sub1')
        check('訂閱：沒有錯誤', not errs); ctx.close()

        # 3 Ben：舊雲端資料搬過來，這台原有的圖片不能不見
        old = {f'{O}/sentence_owner_data/settings': {'ts': 5000, 'data': json.dumps({'stus': [{'id': 's1', 'n': '舊學生'}]})},
               f'{O}/sentence_owner_data/imgidx': {'ids': ['u_old1']},
               f'{O}/sentence_owner_data/img_u_old1': {'id': 'u_old1', 'src': 'data:image/jpeg;base64,AAAA', 'name': {'tc': '舊圖', 'sc': '旧图'}, 'words': [], 't': 1}}
        ctx, pg, errs = device(b, {'mock_auth_[DEFAULT]': ADMIN, 'mock_auth_sentencedraw': ADMIN, 'mock_db': old, 'sd_cloud': '1', 'sd_imgsynced': ['u_old1'], 'sd_settings_v1': {'ts': 10, 'rangeInit': True, 'rangeBooks': [1, 2, 3, 4, 5, 6]}})
        teacher(pg)
        d = db(pg); base = f'{C}/sentence_teachers/ben/data/'
        check('Ben：完整版、第 3 冊載入', '（管理員）' in pg.inner_text('.acct') and pg.evaluate('!!window.GRAMMAR_MORE'))
        check('Ben：舊設定搬過來', '舊學生' in d.get(base + 'settings', {}).get('data', ''))
        check('Ben：舊圖片搬過來', base + 'img_u_old1' in d)
        check('Ben：舊雲端資料原封不動', all(k in d for k in old))
        check('Ben：畫面有舊學生', '舊學生' in pg.inner_text('#app'))
        check('Ben：沒有錯誤', not errs); ctx.close()

        # 4 Ben 在沒同步過的裝置先登入：不能先佔位
        ctx, pg, errs = device(b, {'mock_auth_[DEFAULT]': ADMIN, 'mock_db': {}})
        teacher(pg)
        check('Ben 空白裝置：不寫雲端', not any('sentence_teachers' in k for k in db(pg)))
        ctx.close()

        # 5 同一台裝置換帳號：不把前一個人的資料傳上去
        ctx, pg, errs = device(b, {'mock_auth_[DEFAULT]': SUB, 'mock_db': PLAN, 'sd_uid': 'someoneElse', 'sd_settings_v1': {'stus': [{'id': 's9', 'n': '別人的學生'}]}})
        teacher(pg)
        check('換帳號：不做雲端同步', not any('sentence_teachers' in k for k in db(pg)))
        ctx.close()

        # 6 打開就是老師頁；學生點連結直接進房間
        ctx, pg, errs = device(b, {})
        pg.goto(URL + '?local=1'); teacher(pg)
        check('首頁：打開就是老師頁', pg.query_selector('[data-a="student"]') is None and '輸入房號' not in top(pg))
        pg.click('[data-a="openroom"]'); pg.wait_for_selector('#roomCode'); code = pg.inner_text('#roomCode')
        pg.click('[data-a="draw"]'); pg.wait_for_timeout(1800)
        st = ctx.new_page(); st.goto(URL + '?local=1&room=' + code)
        st.wait_for_selector('.gtitle', timeout=5000)
        check('學生連結：進得了房間', st.inner_text('.gtitle') != '')
        st.click('[data-a="leave"]')
        check('離開：回到輸入房號畫面', st.is_visible('#joinIn'))
        st.click('[data-a="teacher"]'); st.wait_for_selector('[data-a="draw"]')
        check('返回：回到老師頁', st.is_visible('[data-a="draw"]') and not errs)
        ctx.close()

        # 7 單機測試模式照舊
        ctx, pg, errs = device(b, {})
        pg.goto(URL + '?local=1'); teacher(pg)
        pg.click('[data-a="draw"]'); pg.wait_for_timeout(1500)
        check('單機：抽選正常', pg.query_selector('.gtitle') is not None and not errs)
        ctx.close()
        b.close()
finally:
    srv.terminate()
print('失敗', len(fails), '項' if fails else '項，全部通過')
sys.exit(1 if fails else 0)
