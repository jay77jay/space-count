# 端到端測試：用 ?demo=1（假資料、不連 Firebase）
# 執行：python tests/e2e_test.py        （需要 pip install playwright、python -m playwright install chromium）
import http.server, functools, threading, sys, os, traceback
from playwright.sync_api import sync_playwright

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
TODAY = '2026-12-16T10:00:00+08:00'

def serve():
    class Quiet(http.server.SimpleHTTPRequestHandler):
        def log_message(self, *a): pass
    h = functools.partial(Quiet, directory=ROOT)
    s = http.server.ThreadingHTTPServer(('127.0.0.1', 0), h)
    threading.Thread(target=s.serve_forever, daemon=True).start()
    return s

def open_demo(browser, port, query='demo=1', width=1000):
    page = browser.new_page(viewport={'width': width, 'height': 900})
    page.errors = []
    page.on('pageerror', lambda e: page.errors.append(str(e)))
    page.clock.set_fixed_time(TODAY)
    # T12：SheetJS 改讀 tests/vendor 的本機檔，連不到 CDN 的環境也能測
    page.route('**/xlsx.full.min.js', lambda r: r.fulfill(path=os.path.join(ROOT, 'tests', 'vendor', 'xlsx.full.min.js'), content_type='application/javascript'))
    page.goto(f'http://127.0.0.1:{port}/index.html?{query}')
    page.wait_for_selector('#app .card')
    return page

def go(page, v):
    page.click(f'nav [data-act="go"][data-v="{v}"]')

def start_count(page):
    page.click('[data-act="start"]')
    page.wait_for_selector('#sheet:not([hidden]) [data-x="1"]', timeout=3000)
    page.click('#sheet [data-x="1"]')
    page.wait_for_selector('[data-act="vendor"]')

def start_and_open_vendor(page):
    start_count(page)
    page.locator('[data-act="vendor"]').first.click()
    page.wait_for_selector('[data-act="done"]')

# ---------- Bug 1 ----------
def test_bug1_blank_cells_ask_before_zero(page):
    start_and_open_vendor(page)
    page.locator('[data-act="inc"][data-d="1"]').first.click()
    page.wait_for_timeout(200)
    page.click('[data-act="done"]')
    page.wait_for_selector('#sheet:not([hidden])', timeout=3000)
    assert '棧板（包材）' in page.inner_text('#sheet'), page.inner_text('#sheet')
    page.click('#sheet [data-x="0"]')
    page.wait_for_timeout(300)
    assert page.locator('[data-act="done"]').count() == 1, '按取消後應該還在這家'
    page.click('[data-act="done"]')
    page.click('#sheet [data-x="1"]')
    page.wait_for_selector('[data-act="vendor"]')

def test_bug1_all_filled_no_confirm(page):
    start_and_open_vendor(page)
    for b in page.locator('[data-act="inc"][data-d="1"]').all():
        b.click(); page.wait_for_timeout(100)
    page.click('[data-act="done"]')
    page.wait_for_selector('[data-act="vendor"]', timeout=3000)
    assert page.locator('#sheet:not([hidden])').count() == 0

# ---------- Bug 2 ----------
def set_date(page, sel, v):
    page.eval_on_selector(sel, "(el, v) => { el.value = v; el.dispatchEvent(new Event('change', {bubbles: true})); }", v)
    page.wait_for_timeout(150)

def test_bug2_inv_date_bad_year(page):
    go(page, 'month'); page.wait_for_selector('#invDate')
    set_date(page, '#invDate', '0002-12-20')
    assert '年份' in page.inner_text('#invDateErr')
    assert '12/14–12/18' in page.inner_text('#app'), '週次不應該被怪日期改掉'
    set_date(page, '#invDate', '2026-12-18')
    assert page.inner_text('#invDateErr').strip() == ''

def test_bug2_inv_date_other_month_warns(page):
    go(page, 'month'); page.wait_for_selector('#invDate')
    set_date(page, '#invDate', '2026-11-28')
    t = page.inner_text('#app')
    assert '算進 11 月' in t and '不是上面選的 12 月' in t, t[:500]

def test_bug2_start_count_bad_year(page):
    page.wait_for_selector('#startDate')
    set_date(page, '#startDate', '0020-12-16')
    page.click('[data-act="start"]')
    page.wait_for_timeout(300)
    assert '年份' in page.inner_text('#toast')
    assert page.locator('[data-act="vendor"]').count() == 0

# ---------- Bug 3 ----------
def test_bug3_future_weeks_not_errors(page):
    go(page, 'month'); page.wait_for_selector('#invDate'); page.wait_for_timeout(300)
    t = page.inner_text('#app')
    assert '12/18 那週沒有上傳' not in t
    assert '還沒到' in t
    assert '12/11 那週沒有上傳' in t, '已經過了的週還是要當錯誤'
    assert '目前 1／5 週' in t, '月平均要寫出目前幾週'
    assert '⏳' in t and '12 月還沒結束' in t
    assert page.locator('[data-act="m-lock"][disabled]').count() == 1, '還沒到的週仍然擋鎖定'

# ---------- 優化 ----------
def num_text(page):
    return page.locator('[data-act="type"]').first.inner_text()

def test_o7_minus_after_half_only_removes_half(page):
    start_and_open_vendor(page)
    page.locator('[data-act="inc"][data-d="1"]').first.click(); page.wait_for_timeout(150)
    page.locator('[data-act="inc"][data-d="0.5"]').first.click(); page.wait_for_timeout(150)
    assert num_text(page) == '1.5', num_text(page)
    page.locator('[data-act="inc"][data-d="-1"]').first.click(); page.wait_for_timeout(150)
    assert num_text(page) == '1', num_text(page)
    page.locator('[data-act="inc"][data-d="-1"]').first.click(); page.wait_for_timeout(150)
    assert num_text(page) == '0', num_text(page)

def test_o8_unlock_explains_first(page):
    go(page, 'history'); page.wait_for_timeout(300)
    page.locator('[data-act="open"]').first.click()
    go(page, 'confirm'); page.wait_for_selector('[data-act="unlock"]')
    page.click('[data-act="unlock"]')
    page.wait_for_selector('#sheet:not([hidden])')
    assert '重新核對' in page.inner_text('#sheet')
    page.click('#sheet [data-x="0"]'); page.wait_for_timeout(200)
    assert page.locator('[data-act="unlock"]').count() == 1, '取消後應該還是鎖定'

def test_staff_view_no_errors(page):
    page.wait_for_timeout(500)
    assert '確認' not in [b.inner_text().strip() for b in page.locator('nav button').all()]
test_staff_view_no_errors.query = 'demo=1&as=staff'

# ---------- 第二輪 N1：設定存檔檢查 ----------
def settings_unit(page):
    return page.evaluate("S.settings.types.pallet_goods.unit")

def save_settings(page):
    page.click('[data-act="save-settings"]'); page.wait_for_timeout(400)

def test_n1_blank_unit_blocked(page):
    go(page, 'settings'); page.wait_for_selector('[data-set="types.pallet_goods.unit"]')
    page.fill('[data-set="types.pallet_goods.unit"]', '')
    save_settings(page)
    assert settings_unit(page) == 1, settings_unit(page)
    assert page.locator('[data-set="types.pallet_goods.unit"].bad').count() == 1, '要標出是哪一格'
    assert '單位是空白' in page.inner_text('#setErr')

def test_n1_blank_name_and_zero_unit_blocked(page):
    go(page, 'settings'); page.wait_for_selector('[data-set="types.pallet_goods.name"]')
    page.fill('[data-set="types.pallet_goods.name"]', '')
    page.fill('[data-set="types.rack_l.unit"]', '0')
    save_settings(page)
    assert page.evaluate("S.settings.types.pallet_goods.name") == '棧板（商品）'
    assert page.evaluate("S.settings.types.rack_l.unit") == 1
    assert page.locator('.bad').count() == 2

def test_n1_unit_change_asks_first(page):
    go(page, 'settings'); page.wait_for_selector('[data-set="types.pallet_goods.unit"]')
    page.fill('[data-set="types.pallet_goods.unit"]', '0.5')
    save_settings(page)
    assert '1 → 0.5' in page.inner_text('#sheet')
    page.click('#sheet [data-x="0"]'); page.wait_for_timeout(300)
    assert settings_unit(page) == 1
    save_settings(page); page.click('#sheet [data-x="1"]'); page.wait_for_timeout(400)
    assert settings_unit(page) == 0.5

# ---------- 第二輪 N4 ----------
def finish_first_vendor(page):
    start_and_open_vendor(page)
    for b in page.locator('[data-act="inc"][data-d="1"]').all():
        b.click(); page.wait_for_timeout(80)
    page.click('[data-act="done"]'); page.wait_for_selector('[data-act="vendor"]')

def test_n4_unconfirmed_button_not_called_confirmed(page):
    finish_first_vendor(page)
    go(page, 'confirm'); page.wait_for_selector('[data-act="confirm-v"]')
    card = page.locator('.card', has=page.locator('[data-act="confirm-v"]')).first
    assert '已確認' not in card.inner_text(), card.inner_text()[:200]
    assert '確認這家' in card.inner_text()

# ---------- 第二輪 N3 ----------
def test_n3_start_asks_first_and_cancel_creates_nothing(page):
    page.wait_for_selector('[data-act="start"]')
    page.click('[data-act="start"]')
    page.wait_for_selector('#sheet:not([hidden])')
    t = page.inner_text('#sheet')
    assert '汐止倉' in t and '2026/12/16' in t and '家' in t, t
    page.click('#sheet [data-x="0"]'); page.wait_for_timeout(400)
    assert page.locator('[data-act="vendor"]').count() == 0
    assert not page.evaluate("!!active()")

def test_n3_delete_when_nobody_counted(page):
    start_count(page)
    page.click('[data-act="del-count"]')
    page.click('#sheet [data-x="1"]'); page.wait_for_timeout(500)
    assert not page.evaluate("!!active()")
    assert page.locator('[data-act="start"]').count() == 1

def test_n3_counted_cannot_delete_but_can_redate(page):
    start_and_open_vendor(page)
    page.locator('[data-act="inc"][data-d="1"]').first.click(); page.wait_for_timeout(200)
    page.click('[data-act="go"][data-v="home"]'); page.wait_for_selector('[data-act="vendor"]')
    assert page.locator('[data-act="del-count"]').count() == 0
    page.click('[data-act="redate"]')
    page.wait_for_selector('#sheet:not([hidden]) input[type="date"]')
    page.fill('#sheet input[type="date"]', '2026-12-15')
    page.click('#sheet [data-x="ok"]'); page.wait_for_timeout(300)
    assert '12/16 → 12/15' in page.inner_text('#sheet'), page.inner_text('#sheet')
    page.click('#sheet [data-x="1"]'); page.wait_for_timeout(500)
    assert '2026-12-15 盤點' in page.inner_text('#app')

# ---------- 第二輪 N2：手機返回鍵 ----------
def test_n2_back_from_vendor_goes_to_list(page):
    url = page.url
    start_and_open_vendor(page)
    page.go_back(); page.wait_for_timeout(400)
    assert page.url == url, page.url
    assert page.locator('[data-act="vendor"]').count() > 0, '應該回到廠商列表'

def test_n2_back_closes_sheet_first(page):
    start_and_open_vendor(page)
    page.click('[data-act="type"]'); page.wait_for_selector('#sheet:not([hidden])')
    page.go_back(); page.wait_for_timeout(400)
    assert page.locator('#sheet:not([hidden])').count() == 0, '返回鍵先關掉鍵盤面板'
    assert page.locator('[data-act="done"]').count() == 1, '還在這家'

def test_n2_back_from_other_tab_goes_home(page):
    go(page, 'month'); page.wait_for_selector('#invDate')
    page.go_back(); page.wait_for_timeout(400)
    assert page.locator('[data-act="start"]').count() == 1

def test_n2_back_at_home_really_leaves(page):
    start_and_open_vendor(page)
    page.go_back(); page.wait_for_timeout(400)
    page.go_back(); page.wait_for_timeout(800)
    assert 'index.html' not in page.url, '首頁再按返回要能離開：' + page.url

# ---------- 第二輪 N5–N8 防呆 ----------
def type_cell(page, n, val):
    page.locator('[data-act="type"]').nth(n).click(); page.wait_for_selector('#sheet:not([hidden]) #shIn')
    page.fill('#shIn', val); page.click('#sheet [data-x="ok"]'); page.wait_for_timeout(300)

def test_n5_big_number_asks(page):
    start_and_open_vendor(page)
    type_cell(page, 0, '999')
    assert '999' in page.inner_text('#sheet') and '確定' in page.inner_text('#sheet')
    page.click('#sheet [data-x="0"]'); page.wait_for_timeout(300)
    assert page.locator('[data-act="type"]').first.inner_text() == '未點'

def big_vendor_ready(page):
    start_and_open_vendor(page)
    type_cell(page, 0, '999'); page.click('#sheet [data-x="1"]'); page.wait_for_timeout(300)
    page.click('[data-act="done"]'); page.wait_for_timeout(300)
    if page.locator('#sheet:not([hidden]) [data-x="1"]').count(): page.click('#sheet [data-x="1"]')
    page.wait_for_selector('[data-act="vendor"]')
    go(page, 'confirm'); page.wait_for_selector('[data-act="confirm-v"]')

def test_n5_confirm_page_flags_big_change(page):
    big_vendor_ready(page)
    card = page.locator('.card', has=page.locator('[data-act="confirm-v"]')).first
    assert '比上次' in card.inner_text(), card.inner_text()[:300]
    card.locator('[data-act="confirm-v"]').click(); page.wait_for_selector('#sheet:not([hidden])')
    assert '1002' in page.inner_text('#sheet') or '999' in page.inner_text('#sheet'), page.inner_text('#sheet')
    page.click('#sheet [data-x="0"]'); page.wait_for_timeout(300)
    assert page.evaluate("Object.values(active().vendors).filter(v => v.status === 'confirmed').length") == 0

def test_n6_n7_force_and_lock_summary(page):
    big_vendor_ready(page)
    page.locator('[data-act="confirm-v"]').first.click(); page.click('#sheet [data-x="1"]'); page.wait_for_timeout(300)
    page.locator('[data-act="confirm-v"]').first.click(); page.wait_for_selector('#sheet:not([hidden])')
    assert '上次' in page.inner_text('#sheet'), '強制確認要寫出上次單位：' + page.inner_text('#sheet')
    page.click('#sheet [data-x="1"]'); page.wait_for_timeout(300)
    while page.locator('[data-act="confirm-v"]').count():
        page.locator('[data-act="confirm-v"]').first.click(); page.click('#sheet [data-x="1"]'); page.wait_for_timeout(300)
    page.click('[data-act="lock"]'); page.wait_for_selector('#sheet:not([hidden])')
    t = page.inner_text('#sheet')
    assert '強制確認' in t and '差很多' in t, t

def test_n8_blank_confirm_main_button_is_go_back(page):
    start_and_open_vendor(page)
    page.locator('[data-act="inc"][data-d="1"]').first.click(); page.wait_for_timeout(200)
    page.click('[data-act="done"]'); page.wait_for_selector('#sheet:not([hidden])')
    main = page.locator('#sheet button:not(.ghost)')
    assert main.count() == 1 and main.inner_text() == '回去點', main.all_inner_texts()

# ---------- 第二輪 N9–N19 體驗 ----------
def keypad(page, val):
    page.locator('[data-act="type"]').first.click(); page.wait_for_selector('#sheet:not([hidden]) #shIn')
    page.fill('#shIn', val); page.click('#sheet [data-x="ok"]'); page.wait_for_timeout(300)

def test_n9_fullwidth_and_comma(page):
    start_and_open_vendor(page)
    keypad(page, '１')
    assert page.locator('[data-act="type"]').first.inner_text() == '1'
    keypad(page, '1,5')
    assert page.locator('[data-act="type"]').first.inner_text() == '1.5'

def test_n10_keypad_error_inline(page):
    start_and_open_vendor(page)
    keypad(page, '1.3')
    assert '0.5 的倍數' in page.inner_text('#shErr')

def test_n11_minus_on_blank_sets_zero(page):
    start_and_open_vendor(page)
    page.locator('[data-act="inc"][data-d="-1"]').first.click(); page.wait_for_timeout(300)
    assert page.locator('[data-act="type"]').first.inner_text() == '0'

def test_n12_number_box_fixed_width(page):
    start_and_open_vendor(page)
    w1 = page.locator('[data-act="type"]').first.bounding_box()['width']
    keypad(page, '2.5')
    w2 = page.locator('[data-act="type"]').first.bounding_box()['width']
    assert w1 == w2, (w1, w2)

def test_n13_staff_month_no_checkbox(page):
    go(page, 'month'); page.wait_for_selector('#invDate'); page.wait_for_timeout(300)
    assert page.locator('[data-skip]').count() == 0
    t = page.inner_text('#app')
    assert '請取消勾選' not in t and '通知管理員' in t
test_n13_staff_month_no_checkbox.query = 'demo=1&as=staff'

def test_n14_preview_monthend_vendor_gray_when_not_month_end(page):
    go(page, 'month'); page.wait_for_selector('[data-act="inv-demo"]')
    page.click('[data-act="inv-demo"]'); page.wait_for_timeout(500)
    assert '不用（這家用月底庫存）' in page.inner_text('#app')

def test_n15_bad_file_error_stays(page):
    go(page, 'month'); page.wait_for_selector('#invFile')
    page.set_input_files('#invFile', files=[{'name': 'x.txt', 'mimeType': 'text/plain', 'buffer': b'hello'}])
    page.click('[data-act="inv-read"]'); page.wait_for_timeout(4000)
    assert page.inner_text('#invErr').strip() != '', '錯誤要留在上傳區'

def test_n16_imported_count_says_paper(page):
    page.evaluate("window.demoUpdate('WXZ_2026-11-03', {imported: true})"); page.wait_for_timeout(200)
    page.click('[data-act="open"]'); page.wait_for_timeout(300)
    t = page.inner_text('#app')
    assert '還沒有人開始點' not in t and '紙本匯入' in t

def test_n17_fill_every_vendor_has_process_line(page):
    finish_first_vendor(page)
    go(page, 'fill'); page.wait_for_timeout(500)
    assert '未對應工序' in page.inner_text('#app')

def test_n18_hide_button_is_icon_with_tip(page):
    go(page, 'settings'); page.wait_for_selector('[data-act="v-hide"]')
    b = page.locator('[data-act="v-hide"][data-on="1"]').first
    assert '已不在' not in b.inner_text()
    assert b.get_attribute('data-tip') == '移到「已不在」的列表'

def test_n19_demo_banner(page):
    assert page.locator('#demoBar').count() == 1

# ---------- 第三輪 ----------
def redate_to(page, d):
    page.click('[data-act="redate"]'); page.wait_for_selector('#sheet:not([hidden]) input[type="date"]')
    page.fill('#sheet input[type="date"]', d); page.click('#sheet [data-x="ok"]'); page.wait_for_timeout(300)

def test_t3_redate_next_year_blocked(page):
    start_count(page)
    redate_to(page, '2027-12-16')
    assert '還沒到' in page.inner_text('#shErr')

def test_t3_old_inventory_date_asks(page):
    go(page, 'month'); page.wait_for_selector('#invDate')
    set_date(page, '#invDate', '2026-10-02')
    page.click('[data-act="inv-demo"]'); page.wait_for_timeout(400)
    page.click('[data-act="inv-save"]'); page.wait_for_selector('#sheet:not([hidden])')
    assert '2026/10/02' in page.inner_text('#sheet')
    page.click('#sheet [data-x="0"]'); page.wait_for_timeout(300)
    assert page.locator('[data-act="inv-save"]').count() == 1, '取消後還在預覽'

def test_t3_start_future_blocked(page):
    page.wait_for_selector('#startDate')
    set_date(page, '#startDate', '2027-12-16')
    page.click('[data-act="start"]'); page.wait_for_timeout(300)
    assert '還沒到' in page.inner_text('#toast')

def test_t4_redate_before_last_locked_blocked(page):
    start_count(page)
    redate_to(page, '2026-11-01')
    t = page.inner_text('#shErr') if page.locator('#sheet:not([hidden])').count() else page.inner_text('#toast')
    assert '2026-11-03' in t, t
    assert page.evaluate("active().startDate") == '2026-12-16'

def test_t1_month_start_previous_month_no_warning(page):
    go(page, 'month'); page.wait_for_selector('#invDate')
    set_date(page, '#mMonth', '2026-11')
    set_date(page, '#invDate', '2026-12-02')
    t = page.inner_text('#app')
    assert '不是上面選的' not in t
    assert '月底庫存算進 11 月' in t

def lock_nov(page):
    page.evaluate("S.monthly = [...(S.monthly || []).filter(m => m.id !== mId('2026-11')), {id: mId('2026-11'), month: '2026-11', status: 'locked', lockedByName: '測試', lockedAt: Date.now()}]; render()")

def test_t2_locked_month_preview_says_no_effect(page):
    go(page, 'month'); page.wait_for_selector('#invDate')
    set_date(page, '#mMonth', '2026-11'); lock_nov(page)
    assert '取消勾選就不算那週' not in page.inner_text('#app')
    set_date(page, '#invDate', '2026-12-02')
    page.click('[data-act="inv-demo"]'); page.wait_for_timeout(400)
    t = page.inner_text('#app')
    assert '11 月已鎖定' in t and '不會改變 11 月' in t, t[:800]

def test_t5_qr_has_warehouse(page):
    start_count(page)
    page.click('[data-act="qr"]'); page.wait_for_selector('#sheet:not([hidden])')
    assert 'wh=WXZ' in page.inner_text('#sheet')

def test_t5_url_warehouse_wins(page):
    assert page.eval_on_selector('#whSel', 'el => el.value') == 'WNJ'
test_t5_url_warehouse_wins.query = 'demo=1&wh=WNJ'

def test_t5_vendor_title_has_warehouse(page):
    start_and_open_vendor(page)
    assert '汐止倉' in page.locator('.card .title').first.inner_text()

def test_t6_clear_after_misstap_can_still_delete(page):
    start_and_open_vendor(page)
    page.locator('[data-act="inc"][data-d="1"]').first.click(); page.wait_for_timeout(200)
    page.locator('[data-act="type"]').first.click(); page.wait_for_selector('#sheet:not([hidden]) [data-x="blank"]')
    page.click('#sheet [data-x="blank"]'); page.wait_for_timeout(300)
    page.click('[data-act="go"][data-v="home"]'); page.wait_for_selector('[data-act="vendor"]')
    assert page.locator('[data-act="del-count"]').count() == 1
    assert '未點' in page.locator('[data-act="vendor"]').first.inner_text()

def test_t7_leave_settings_unsaved_asks(page):
    go(page, 'settings'); page.wait_for_selector('[data-set]')
    page.locator('input[data-set][type="number"]').first.fill('7')
    page.wait_for_timeout(100)
    page.click('nav [data-act="go"][data-v="home"]'); page.wait_for_selector('#sheet:not([hidden])')
    assert '還沒儲存' in page.inner_text('#sheet')
    page.click('#sheet [data-x="0"]'); page.wait_for_timeout(300)
    assert page.locator('[data-act="save-settings"]').count() == 1, '取消就留在設定'
    page.click('nav [data-act="go"][data-v="home"]'); page.wait_for_selector('#sheet:not([hidden])')
    page.click('#sheet [data-x="1"]'); page.wait_for_timeout(300)
    assert page.locator('[data-act="save-settings"]').count() == 0

def test_t8_uncounted_vendor_no_red_percent(page):
    start_count(page)
    go(page, 'confirm'); page.wait_for_timeout(400)
    t = page.inner_text('#app')
    assert '比上次少 100%' not in t
    assert '還沒點' in t

def test_t9_mac_shown_once(page):
    finish_first_vendor(page)
    cid = page.evaluate("vList(active())[0].cid")
    page.evaluate(f"window.demoUpdate(active().id, {{'vendors.{cid}.status': 'confirmed', 'vendors.{cid}.modifiedAfterConfirm': true}})"); page.wait_for_timeout(200)
    go(page, 'confirm'); page.wait_for_timeout(400)
    card = page.locator('.card', has=page.locator('[data-act="mac-accept"]')).first
    assert card.inner_text().count('確認後被修改') == 1, card.inner_text()

def test_t10_cell_meta_two_lines(page):
    start_and_open_vendor(page)
    page.locator('[data-act="inc"][data-d="1"]').first.click(); page.wait_for_timeout(200)
    meta = page.locator('.cell .lbl').first.inner_text()
    assert '・' not in meta.split('\n')[1] if '\n' in meta else True
    assert page.locator('.cell .who').first.inner_text().endswith('點')

def test_t11_preview_has_back_to_date(page):
    go(page, 'month'); page.wait_for_selector('[data-act="inv-demo"]')
    page.click('[data-act="inv-demo"]'); page.wait_for_timeout(400)
    assert '日期選錯' in page.inner_text('#app')

# ---------- 跨月週、應上傳日、提醒 ----------
def test_w1_dec_has_five_weeks_with_due_days(page):
    go(page, 'month'); page.wait_for_selector('#invDate'); page.wait_for_timeout(300)
    t = page.inner_text('#app')
    assert '12/28–1/1' in t and '12/24（四）要上傳' in t and '12/31（四）要上傳' in t, t[:900]
    set_date(page, '#mMonth', '2027-01')
    assert '12/28–1/1' not in page.inner_text('#app')

def test_w2_upload_on_1231_counts_dec_and_month_end(page):
    page.clock.set_fixed_time('2026-12-31T10:00:00+08:00'); page.reload(); page.wait_for_selector('#app .card')
    page.wait_for_timeout(400)
    assert '今天要上傳' in page.inner_text('#upCard') and '12 月月底庫存' in page.inner_text('#upCard')
    page.click('#upCard [data-act="go"]'); page.wait_for_selector('#invDate')
    assert page.is_checked('#invME'), '12/31 要自動勾月底庫存'
    assert '不是上面選的' not in page.inner_text('#app')
    page.click('[data-act="inv-demo"]'); page.wait_for_timeout(300)
    page.click('[data-act="inv-save"]'); page.wait_for_timeout(600)
    ids = page.evaluate("S.inv.filter(d => d.invDate === '2026-12-31').map(d => d.id).sort()")
    assert ids == ['WXZ_ME_2026-12', 'WXZ_W_2027-01-01'], ids
    assert page.evaluate("S.month") == '2026-12'
    assert '今天要上傳' not in page.inner_text('#app')

def test_w3_manual_untick_is_kept(page):
    page.clock.set_fixed_time('2026-12-31T10:00:00+08:00'); page.reload(); page.wait_for_selector('#app .card')
    go(page, 'month'); page.wait_for_selector('#invDate'); page.wait_for_timeout(300)
    page.uncheck('#invME'); page.wait_for_timeout(200)
    assert not page.is_checked('#invME')

def test_w4_extra_off_day_moves_due(page):
    go(page, 'settings'); page.wait_for_selector('[data-set="offDays"]')
    page.fill('[data-set="offDays"]', '12/24'); page.click('[data-act="save-settings"]'); page.wait_for_timeout(300)
    assert '放假日看不懂' in page.inner_text('#setErr')
    page.fill('[data-set="offDays"]', '2026-12-24'); page.click('[data-act="save-settings"]'); page.wait_for_timeout(400)
    go(page, 'month'); page.wait_for_selector('#invDate')
    assert '12/23（三）要上傳' in page.inner_text('#app')

TESTS = [v for k, v in list(globals().items()) if k.startswith('test_')]

if __name__ == '__main__':
    only = sys.argv[1] if len(sys.argv) > 1 else ''
    srv = serve(); port = srv.server_address[1]; fails = 0
    with sync_playwright() as p:
        browser = p.chromium.launch(channel=os.environ.get('PW_CHANNEL', 'chrome'))   # 用電腦上的 Chrome，不用另外下載
        for t in TESTS:
            if only not in t.__name__: continue
            q = getattr(t, 'query', 'demo=1'); page = open_demo(browser, port, q, getattr(t, 'width', 1000))
            try:
                t(page)
                assert not page.errors, '主控台錯誤：' + ' | '.join(page.errors)
                print('PASS', t.__name__)
            except Exception as e:
                fails += 1; print('FAIL', t.__name__, '→', (str(e) or type(e).__name__).splitlines()[0][:300])
            page.close()
        browser.close()
    print(f'{len(TESTS)} tests, {fails} failed' if not only else f'{fails} failed')
    sys.exit(1 if fails else 0)
