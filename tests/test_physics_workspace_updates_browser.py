"""Browser regressions using the disposable app and synthetic PhysicsBank records."""
import json

import pytest

from test_preview_browser import browser, pytestmark  # noqa: F401


def test_home_theme_and_bank_navigation(browser):
    browser.evaluate("localStorage.removeItem('theme-color'); localStorage.removeItem('dark-mode'); true")
    for preference, expected in [(None, "ocean"), ("invalid", "ocean"), ("violet", "violet")]:
        if preference:
            browser.evaluate(f"localStorage.setItem('theme-color','{preference}'); true")
        browser.command("reload")
        browser.command("wait", "--fn", f"document.documentElement.classList.contains('theme-{expected}')")
        browser.evaluate("selectWorkspace('dashboard','工作台'); true")
        browser.command("wait", "--fn", "document.querySelectorAll('.dashboard-week-day').length===7")
        assert browser.evaluate("document.querySelector('#dashboardOpenBank').getBoundingClientRect().width > 0")
        browser.command("click", "#dashboardOpenBank")
        browser.command("wait", "--fn", "document.body.dataset.workspace==='bank' && appLocationName.textContent==='题库管理'")
    browser.evaluate("changeTheme('ocean'); true")


def test_detail_confirm_role_and_undo_preserve_physics_evidence(browser):
    qid = browser.evaluate("""(async()=>{
      selectWorkspace('bank','题库管理'); await loadKnowledgePointCatalog();
      const form=new FormData();
      for(const [key,value] of Object.entries({content:'实验：测量电压 −2.50 mV，验证动量守恒。',
        source:'碰撞实验', question_type:'experiment', difficulty:'normal',
        category_compulsory:'选择性必修第一册',category_chapter:'第一章 动量守恒定律',
        knowledge_points:JSON.stringify([{code:'phy:momentum-conservation',role:'main',
          status:'suggested', origin:'ai_classification', evidence:'−2.50 mV',evidence_source:'content'}])}))
        form.set(key,value);
      const res=await fetch('/api/questions',{method:'POST',body:form});
      const data=await res.json(); if(!res.ok)throw Error(JSON.stringify(data));
      await loadQuestions();return data.question.id;
    })()""")
    card = f'#questionsList [data-id="{qid}"]'
    browser.command("wait", "--fn", f"!!document.querySelector('{card}')")
    browser.command("click", card)
    browser.command("wait", "--fn", f"EditorState.questionId==={qid} && !questionDetailLoading")
    browser.command("click", "#editPointsFromPreview")
    box = "#mb-kp-picker-edit"
    browser.command("wait", "--fn", f"document.querySelector('{box}').open")
    browser.command("fill", box+" input[type=search]", "动量　守恒")
    before = browser.evaluate("KnowledgePointState.snapshot()")
    assert "phy:momentum-conservation" in browser.evaluate(
        f"[...document.querySelectorAll('{box} .mb-kp-option')].map(e=>e.dataset.code)")
    browser.command("click", box+" .mb-kp-remove")
    browser.command("click", box+" .mb-kp-undo")
    assert browser.evaluate("KnowledgePointState.snapshot()") == before
    browser.command("click", box+" .mb-kp-role:nth-child(2)")
    browser.command("click", box+" .mb-kp-disclosure")
    browser.command("click", box+" .mb-kp-label-details button")
    label = browser.evaluate("KnowledgePointState.snapshot()[0]")
    assert label["role"] == "auxiliary" and label["status"] == "confirmed"
    assert label["evidence"] == before[0]["evidence"] == "−2.50 mV"
    browser.command("click", box+" .mb-kp-done")
    browser.evaluate("saveQuestion().then(()=>true)")
    saved = browser.evaluate(f"fetch('/api/questions/{qid}').then(r=>r.json())")
    assert saved["knowledge_points"][0]["status"] == "confirmed"
    assert saved["knowledge_points"][0]["role"] == "auxiliary"
    assert saved["question_type"] == "experiment"
    for workspace, title, search, result in [
        ("bank", "题库管理", "#searchInput", card),
        ("paper", "智能组卷", "#paperFilterKeyword", f'[data-paper-question-id="{qid}"]'),
    ]:
        browser.evaluate(f"selectWorkspace('{workspace}','{title}'); true")
        browser.command("wait", search)
        browser.command("fill", search, "碰撞实验 MV")
        browser.command("wait", "--fn", f"!document.querySelector('{result}')")
        browser.command("fill", search, "碰撞实验 mV")
        browser.command("wait", result)
    assert browser.evaluate("matchesDraftSearch({content:'电压 −2.50 mV',source:'实验'},['实验','mV'])")
    assert not browser.evaluate("matchesDraftSearch({content:'电压 −2.50 MV'},['mV'])")


def test_narrow_import_picker_changes_only_the_current_card(browser):
    browser.command("set", "viewport", "375", "812")
    browser.evaluate("""(async()=>{
      await loadKnowledgePointCatalog(); selectWorkspace('import','导入中心');
      const items=[1,2].map(i=>({content:'合成碰撞题'+i+' −2.50 mV', question_type:'experiment',
        difficulty:'normal',category_compulsory:'选择性必修第一册', category_chapter:'第一章 动量守恒定律',
        category_knowledge:'动量守恒定律', answer_markdown:'',image_paths:[]}));
      replaceParsedQuestions(items); renderParsedQuestionsList(parsedQuestionsData);
      importPlaceholder.classList.add('hidden');parsedQuestionsWrapper.classList.remove('hidden');
      return true;
    })()""")
    browser.command("click", "#parsed-card-0 .mb-kp-card-heading button")
    box = "#mb-kp-picker-import"
    browser.command("fill", box+" input[type=search]", "#phy:momentum-conservation")
    browser.command("click", box+" .mb-kp-option")
    browser.command("click", box+" .mb-kp-review")
    browser.command("click", box+" .mb-kp-role:nth-child(2)")
    assert browser.evaluate("parsedQuestionsData[0].knowledge_points[0].role") == "auxiliary"
    assert browser.evaluate("(parsedQuestionsData[1].knowledge_points||[]).length") == 0
    state = browser.evaluate("""(()=>{const view=knowledgePointViews.get('import'), old=view.card;
      renderParsedQuestionsList(parsedQuestionsData);old.write([]);
      return [!!knowledgePointViews.get('import'),parsedQuestionsData[0].knowledge_points.length]})()""")
    assert state == [False, 1]


def test_ocean_default_and_saved_colors_survive_reload(browser):
    browser.command("set", "viewport", "1440", "900")
    browser.evaluate("localStorage.removeItem('theme-color'); localStorage.removeItem('dark-mode'); true")
    browser.command("reload")
    browser.command("wait", "--fn", "document.body.classList.contains('theme-ocean')")
    assert browser.evaluate("""(() => {
        const chosen = themeDropdownMenu.querySelectorAll('button[aria-pressed=true]');
        return document.documentElement.classList.contains('theme-ocean') &&
            currentThemeName.textContent === '深海蓝' && chosen.length === 1 &&
            chosen[0].contains(document.getElementById('check-ocean')) &&
            themeDropdownMenu.querySelectorAll('button[aria-pressed]').length === Object.keys(MathBankThemes).length &&
            getComputedStyle(currentThemeDot).backgroundColor === 'rgb(14, 165, 233)' &&
            getComputedStyle(dashboardWorkspaceSection).backgroundColor === 'rgb(244, 246, 248)' &&
            getComputedStyle(document.querySelector('.dashboard-header')).backgroundColor === 'rgb(20, 36, 57)' &&
            !!dashboardWeekBars.getClientRects().length && !!dashboardOpenBank.getClientRects().length &&
            localStorage.getItem('theme-color') === null;
    })()""")
    assert browser.evaluate("document.querySelector('meta[name=theme-color]').content") == "#f5f7fb"
    browser.command("click", "#themeDropdownBtn")
    browser.command("click", "#themeDropdownMenu button[onclick*='crimson']")
    assert browser.evaluate("themeDropdownMenu.hidden && document.activeElement === themeDropdownBtn")
    assert browser.evaluate("document.querySelector('meta[name=theme-color]').content") == "#eeece7"
    browser.evaluate("toggleDarkMode(); true")
    browser.command("reload")
    browser.command("wait", "--fn", "document.body.matches('.theme-crimson.dark')")
    assert browser.evaluate("currentThemeName.textContent === '朱砂红'")
    browser.evaluate("localStorage.setItem('theme-color','unknown'); true")
    browser.command("reload")
    browser.command("wait", "--fn", "document.body.matches('.theme-ocean.dark')")
    assert browser.evaluate("document.documentElement.matches('.theme-ocean.dark') && currentThemeName.textContent === '深海蓝'")
    browser.evaluate("toggleDarkMode(); changeTheme('ocean'); true")


@pytest.mark.parametrize("theme", ["ocean", "obsidian", "violet", "emerald", "amber"])
def test_classic_home_restores_navy_header_stats_and_paper_columns(browser, theme):
    browser.command("set", "viewport", "1440", "900")
    browser.command("click", "#appNavDashboard")
    browser.command("click", "#themeDropdownBtn")
    browser.command("click", f"#themeDropdownMenu button[onclick*='{theme}']")
    browser.command("reload")
    browser.command("wait", "--fn", f"""document.body.matches('.theme-{theme}[data-workspace="dashboard"]')
        && document.querySelectorAll('.dashboard-week-day').length === 7""")
    try:
        for width in (1440, 375):
            browser.command("set", "viewport", str(width), "900")
            browser.settle()
            layout = browser.evaluate("""(() => {
                const el = name => document.querySelector('.dashboard-' + name);
                const rect = name => el(name).getBoundingClientRect();
                const header = rect('header'), stats = rect('stat-grid');
                const tasks = rect('task-panel'), tools = rect('quick-panel'), activity = rect('activity-panel');
                return {
                    icon: getComputedStyle(el('quick-actions').querySelector('i')).color,
                    accent: 'rgb(' + getComputedStyle(document.body).getPropertyValue('--brand-500-rgb').trim() + ')',
                    navy: getComputedStyle(el('header')).backgroundColor,
                    white: getComputedStyle(el('stat-grid')).backgroundColor,
                    joined: Math.abs(header.bottom - stats.top) < 1 && header.width === stats.width,
                    columns: getComputedStyle(el('stat-grid')).gridTemplateColumns.split(' ').length,
                    stacked: tools.top >= tasks.bottom,
                    alongside: tasks.right <= tools.left && tools.top === tasks.top,
                    activityBelow: activity.top >= tools.bottom && activity.left === tools.left,
                    fits: el('shell').scrollWidth <= el('shell').clientWidth
                };
            })()""")
            assert layout["icon"] == layout["accent"], theme
            assert layout["navy"] == "rgb(20, 36, 57)" and layout["white"] == "rgb(255, 255, 255)"
            assert layout["joined"] and layout["activityBelow"] and layout["fits"], layout
            assert layout["columns"] == (4 if width == 1440 else 2)
            assert layout["alongside" if width == 1440 else "stacked"], layout
        browser.command("click", "#dashboardOpenBank")
        browser.command("wait", "--fn", "document.body.dataset.workspace === 'bank'")
        assert browser.evaluate("getComputedStyle(bankWorkspaceSection).backgroundColor") == "rgb(245, 247, 251)"
        assert browser.evaluate("appLocationName.textContent === '题库管理'")
    finally:
        browser.command("set", "viewport", "1440", "900")
        browser.evaluate("changeTheme('crimson'); selectWorkspace('dashboard', '工作台'); true")


@pytest.mark.parametrize("width", [1440, 375])
def test_classic_navigation_and_surfaces_follow_the_theme_across_workspaces(browser, width):
    browser.command("set", "viewport", str(width), "900")
    browser.evaluate("changeTheme('ocean', false); true")
    surfaces = {
        "Dashboard": (".dashboard-stat-grid", "rgb(255, 255, 255)"),
        "Bank": ("#sidebarSection", "rgb(255, 255, 255)"),
        "Import": ("#importWorkspaceContent", "rgb(245, 247, 251)"),
        "Paper": ("#paperWorkspaceSection", "rgb(245, 247, 251)"),
        "Records": ("#savedPapersListContainer", "rgb(248, 249, 252)"),
        "Qa": (".qa-search-box", "rgb(255, 255, 255)"),
    }
    try:
        if browser.evaluate("window.__qaEnabled === false"):
            surfaces.pop("Qa")
        for name, (selector, color) in surfaces.items():
            browser.command("click", "#appNav" + name)
            browser.command("mouse", "move", "0", "0")
            browser.command("wait", "--fn", f"document.body.dataset.workspace === '{name.lower()}'")
            state = browser.evaluate("""(async () => {
                const current = document.querySelector('.app-nav-item[aria-current="page"]');
                await Promise.all(current.getAnimations().map(a => a.finished));
                const bg = el => getComputedStyle(el).backgroundColor;
                return {
                    sidebar: bg(appNavigation), header: bg(document.querySelector('.app-topbar')),
                    selected: bg(current), panel: bg(document.querySelector(%s))
                };
            })()""" % json.dumps(selector))
            for surface in ("sidebar", "header"):
                assert state[surface].startswith(("rgb(255, 255, 255)", "rgba(255, 255, 255,")), (name, state)
            assert state["selected"] == "rgba(224, 242, 254, 0.78)", (name, state)
            assert state["panel"] == color, (name, state)
            if name == "Import":
                assert browser.evaluate("""getComputedStyle(document.querySelector(
                    '.import-workspace-steps li[aria-current="step"] > span')).backgroundColor""") == "rgb(14, 165, 233)"
        if "Qa" in surfaces:
            assert browser.evaluate("""getComputedStyle(document.querySelector(
                '.qa-categories button[aria-pressed="true"]')).backgroundColor""") == "rgba(14, 165, 233, 0.12)"
    finally:
        browser.command("set", "viewport", "1440", "900")
        browser.command("click", "#appNavDashboard")


def test_bank_card_colors_follow_the_light_theme(browser):
    browser.command("set", "viewport", "1440", "900")
    ids = browser.evaluate("""(async () => {
        const ids = [];
        for (const content of ['电压表读数为 $2.50$ mV。', '比较两个物体的动量。']) {
            const body = new FormData();
            body.set('content', content);
            body.set('question_type', 'experiment');
            body.set('difficulty', 'normal');
            const r = await fetch('/api/questions', {method:'POST', body});
            if (!r.ok) throw Error(await r.text());
            ids.push((await r.json()).question.id);
        }
        selectWorkspace('bank', '题库管理');
        loadQuestions();
        return ids;
    })()""")
    selected, other = [f'#questionsList [data-id="{qid}"]' for qid in ids]
    browser.command("wait", selected)
    browser.command("click", selected)
    browser.command("mouse", "move", "0", "0")
    browser.command("wait", selected + ".active")
    try:
        for theme in ("ocean", "violet", "emerald", "amber", "obsidian", "crimson"):
            state = browser.evaluate("""(async () => {
                changeTheme(%s, false);
                const active = document.querySelector(%s);
                const idle = document.querySelector(%s);
                await Promise.all([active, idle].flatMap(el => el.getAnimations().map(a => a.finished)));
                const color = (step, alpha) =>
                    'rgba(' + getComputedStyle(active).getPropertyValue('--brand-' + step + '-rgb').trim() + ', ' + alpha + ')';
                return {
                    canvas: getComputedStyle(bankWorkspaceSection).backgroundColor,
                    home: getComputedStyle(dashboardWorkspaceSection).backgroundColor,
                    paper: getComputedStyle(paperWorkspaceSection).backgroundColor,
                    nav: getComputedStyle(appNavigation).backgroundColor,
                    detail: getComputedStyle(previewSection).backgroundColor,
                    idle: getComputedStyle(idle).backgroundColor,
                    active: getComputedStyle(active).backgroundColor,
                    border: getComputedStyle(active).borderTopColor,
                    tint: color(50, 0.94), edge: color(500, 0.3)
                };
            })()""" % (json.dumps(theme), json.dumps(selected), json.dumps(other)))
            assert state["home"] == ("rgb(238, 236, 231)" if theme == "crimson" else "rgb(244, 246, 248)"), theme
            if theme == "crimson":
                assert state["paper"] == "rgb(238, 236, 231)"
                assert state["nav"] == "rgb(247, 246, 242)"
                assert state["canvas"] == "rgb(238, 236, 231)"
                assert state["idle"] == "rgb(251, 250, 247)"
                assert state["active"] == "rgb(245, 243, 237)"
            else:
                assert state["paper"] == "rgb(245, 247, 251)", theme
                assert state["nav"] == "rgb(255, 255, 255)", theme
                assert state["canvas"] == "rgb(245, 247, 251)", theme
                assert state["detail"] == "rgb(255, 255, 255)", theme
                assert state["idle"] == "rgba(255, 255, 255, 0.9)", theme
                assert state["active"] == state["tint"], theme
                assert state["border"] == state["edge"], theme
    finally:
        browser.evaluate("changeTheme('ocean', false); true")
