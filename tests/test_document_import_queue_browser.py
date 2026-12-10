"""Real browser review of the mixed queue, adapted from the PR #28 Word cases."""

import os

import pytest

from test_preview_browser import browser  # noqa: F401


pytestmark = pytest.mark.skipif(os.environ.get("MATHBANK_TEST_BROWSER") != "1",
                                reason="opt-in isolated browser verification")


def test_mixed_queue_keeps_results_separate_and_requires_manual_import(browser):
    browser.evaluate("selectWorkspace('import', '导入中心')")
    browser.evaluate(r"""(() => {
        const original = window.fetch;
        const tasks = new Map();
        window.queueTestCalls = [];
        window.queueTestReleaseFirst = false;
        const reply = value => new Response(JSON.stringify(value), {headers: {'Content-Type': 'application/json'}});
        window.fetch = async (url, options = {}) => {
            const path = typeof url === 'string' ? url : url.url;
            if (path === '/api/upload/docx-task' || path === '/api/upload/pdf-task') {
                const values = options.body;
                const id = values.get('client_request_id');
                const name = values.get('file').name;
                const pdf = name.endsWith('.pdf');
                const partial = name.startsWith('02-');
                queueTestCalls.push([name, values.get('page_range'), values.get('pdf_strategy')]);
                tasks.set(id, {task_id: id, document_type: pdf ? 'pdf' : 'docx', status: 'completed',
                    partial, can_resume: partial, source_available: true, page_images: [],
                    page_numbers: pdf ? [Number(values.get('page_range')) || 1] : [],
                    diagnostics: partial ? {pdf_partial_checkpoint: {version: 1, task_id: id,
                        resume_action: 'retry_failed_pages', preserve_edits: true, failed_pages: [2]}} : {},
                    test_name: name, data: [{import_item_id: 'fixture-' + id, content: name + ' 的已划分题目，电流为 $1.0$ mA。',
                        question_type: 'experiment', difficulty: 'normal', image_paths: []}]});
                if (name.startsWith('04-')) throw Error('模拟已接收文件但上传回执中断');
                return reply({status: 'success', task_id: id});
            }
            const status = /^\/api\/tasks\/(?:by-request\/)?([^/]+)\/status/.exec(path);
            if (status && tasks.has(status[1])) {
                if (path.includes('/by-request/')) queueTestCalls.push(['reconnect']);
                const task = tasks.get(status[1]);
                if (task.test_name.startsWith('01-') && !queueTestReleaseFirst) {
                    return reply({...task, status: 'processing'});
                }
                return reply(task);
            }
            if (path.endsWith('/retain')) return reply({status: 'success'});
            if (path === '/api/questions' && options.method === 'POST') {
                queueTestCalls.push(['write']);
                throw Error('拆题队列不能写题库');
            }
            if (path.startsWith('/api/ai/')) throw Error('本测试使用模拟模型');
            return original(url, options);
        };
        return true;
    })()""")
    browser.evaluate(r"""MathBankDocumentQueue.add([
        new File(['first'], '01-word.docx'),
        new File(['source'], '02-partial.pdf'),
        new File(['source'], '03-pdf.pdf'),
        new File(['last'], '04-lost.docx')
    ]).then(() => true)""")
    declared_step = "document.querySelector('.import-workspace-steps [aria-current=step] strong').textContent"
    browser.command("wait", "--fn", "document.querySelectorAll('#documentQueueList li').length === 4")
    assert browser.evaluate(declared_step) == "解析配置"
    assert browser.evaluate("queueTestCalls.length === 0")
    browser.command("fill", '#documentQueueList li:nth-child(3) input', "3")
    browser.command("select", '#documentQueueList li:nth-child(3) select', "native_preferred")
    browser.evaluate("MathBankDocumentQueue.start(); true")
    browser.command("wait", "--fn", "queueTestCalls.length === 1")
    assert browser.evaluate(declared_step) == "AI 拆解"
    browser.evaluate("document.getElementById('documentQueuePause').click(); queueTestReleaseFirst = true")
    browser.command("wait", "--fn", "!MathBankDocumentQueue.active()")
    assert browser.evaluate("""queueTestCalls.length === 1
        && document.querySelector('#documentQueueList li').textContent.includes('待核对')""")
    browser.evaluate("MathBankDocumentQueue.start().then(() => true)")
    assert browser.evaluate(r"""(() => {
        const rows = [...document.querySelectorAll('#documentQueueList li')].map(row => row.textContent);
        return rows[0].includes('待核对') && rows[1].includes('结果不完整')
            && rows[2].includes('待核对') && rows[3].includes('重连原任务')
            && JSON.stringify(queueTestCalls) === JSON.stringify([
                ['01-word.docx',null,null],['02-partial.pdf',null,'layout_aware'],
                ['03-pdf.pdf','3','native_preferred'],['04-lost.docx',null,null]]);
    })()""")

    assert browser.evaluate(declared_step) == "审查入库"
    browser.evaluate("document.querySelector('#documentQueueList li:nth-child(2) button').click()")
    browser.command("wait", "--fn", """!MathBankDocumentQueue.active()
        && document.querySelector('.card-content-textarea')?.value.includes('02-partial.pdf')""")
    assert browser.evaluate("""window.pdfPageNumbers[0] === 1
        && document.querySelector('#documentQueueList li:nth-child(2)').textContent.includes('1 页须核对')
        && (window.__pdfCloudOnly
            ? !document.querySelector('#documentImportRecoveryPanel:not([hidden])')
            : document.getElementById('documentImportRecoveryPanel').textContent.includes('继续未完成解析'))""")
    original = browser.evaluate("window.currentPdfTaskId")
    browser.command("fill", ".card-content-textarea", "人工核对了这份缺页卷的题干。")
    browser.evaluate("document.querySelector('#documentQueueList li:nth-child(3) button').click()")
    browser.command("wait", "--fn", """!MathBankDocumentQueue.active()
        && document.querySelector('.card-content-textarea')?.value.includes('03-pdf.pdf')""")
    assert browser.evaluate("window.pdfPageNumbers[0] === 3")
    browser.evaluate("document.querySelector('#documentQueueList li:nth-child(2) button').click()")
    browser.command("wait", "--fn", """!MathBankDocumentQueue.active()
        && document.querySelector('.card-content-textarea')?.value.includes('人工核对')""")
    assert browser.evaluate("window.currentPdfTaskId") == original

    browser.evaluate("document.querySelector('#documentQueueList li:nth-child(4) button').click()")
    browser.command("wait", "--fn", "!MathBankDocumentQueue.active() && !document.getElementById('documentQueueStart').disabled")
    browser.evaluate("MathBankDocumentQueue.start().then(() => true)")
    assert browser.evaluate("""queueTestCalls.length === 5 && queueTestCalls[4][0] === 'reconnect'
        && document.querySelector('#documentQueueList li:nth-child(4)').textContent.includes('1 道题待核对')""")
    browser.command("set", "viewport", "375", "812")
    assert browser.evaluate("document.documentElement.scrollWidth <= innerWidth + 1")

    browser.command("reload")
    browser.command("wait", "--fn", """document.querySelectorAll('#documentQueueList li').length === 2
                                      && typeof MathBankDocumentQueue?.start === 'function'""")
    assert browser.evaluate("""[...document.querySelectorAll('#documentQueueList li')]
        .every(row => row.textContent.includes('.docx') && row.textContent.includes('待核对'))""")

    # The project browser fixture is module-scoped. Remove only these two
    # synthetic Word records through the normal UI before the next case.
    for remaining in (1, 0):
        browser.evaluate("documentQueueList.firstElementChild.querySelector('button:last-child').click(); true")
        browser.command("wait", "--fn", f"!MathBankDocumentQueue.active() && documentQueueList.children.length === {remaining}")


def test_cancel_queue_uses_existing_receipt_and_never_starts_next_file(browser):
    browser.evaluate("selectWorkspace('import', '导入中心')")
    browser.evaluate("""(() => {
        const original = window.fetch;
        const reply = value => Response.json(value);
        window.queueCalls = [];
        window.fetch = async (url, options = {}) => {
            if (url === '/api/upload/docx-task' || url === '/api/upload/pdf-task') {
                queueCalls.push(options.body.get('file').name);
                return reply({status:'success', task_id:'synthetic'});
            }
            if (url === '/api/tasks/synthetic/status') {
                return reply({task_id:'synthetic', status:queueCalls.includes('cancel') ? 'cancelled' : 'processing'});
            }
            if (url === '/api/tasks/synthetic/cancel' && options.method === 'POST') {
                queueCalls.push('cancel');
                return reply({status:'success', cancelled:true});
            }
            if (String(url).startsWith('/api/ai/')) throw Error('禁止模型请求');
            return original(url, options);
        };
        return true;
    })()""")
    browser.evaluate("""MathBankDocumentQueue.add([new File(['x'], '01.docx'),
        new File(['y'], '02.pdf')]).then(() => true)""")
    browser.evaluate("MathBankDocumentQueue.start(); true")
    browser.command("wait", "--fn", "queueCalls.length === 1 && !documentQueueCancel.disabled")
    browser.evaluate("documentQueueCancel.click(); true")
    browser.command("wait", "--fn", "!MathBankDocumentQueue.active()")
    assert browser.evaluate("queueCalls") == ["01.docx", "cancel"]
    assert browser.evaluate("""documentQueueList.children[0].textContent.includes('已取消')
        && documentQueueList.children[1].textContent.includes('等待处理')""")
