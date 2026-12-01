"""Measured local author UI/runtime timings and reproducible documentation captures."""
import json
import os
from pathlib import Path
import platform
import random
import subprocess
import sys
import time
from test_m36 import UiTests,Builder,Context,compile_workspace,ROOT,APP,wait_for
from PySide6.QtTest import QTest

def tree_memory():
    script='[pscustomobject]@{parent_bytes=(Get-Process -Id '+str(os.getpid())+').WorkingSet64;qt_processes=@(Get-Process -Name QtWebEngineProcess -ErrorAction SilentlyContinue).Count} | ConvertTo-Json -Compress'
    value=json.loads(subprocess.check_output(['powershell','-NoProfile','-Command',script],creationflags=subprocess.CREATE_NO_WINDOW))
    return dict(parent_mib=round(value['parent_bytes']/2**20,1),qt_global_process_count=value['qt_processes'])

def main():
    result=dict(platform=platform.platform(),python=platform.python_version(),cpu=os.environ.get('PROCESSOR_IDENTIFIER'),headless=True,cycles=[])
    screenshots=ROOT/'docs/screenshots';screenshots.mkdir(exist_ok=True)
    captures_only='--capture-only'in sys.argv
    for cycle in range(1 if captures_only else 3):
        t=UiTests();t.setUp()
        try:
            result['cycles'].append(dict(canvas_ms=t.blocks.host.load_ms,open={}if captures_only else tree_memory()))
            if cycle==0:
                t.dialog.resize(1450,900);QTest.qWait(700)
                wait_for(lambda:t.js('innerWidth')==t.blocks.host.view.width())
                t.dialog.grab().save(str(screenshots/'m36-blockly-canvas.png'))
                t.blocks.settings_button.click();QTest.qWait(350);t.dialog.grab().save(str(screenshots/'m36-blockly-settings.png'))
                t.blocks.close_inspector.click();QTest.qWait(250)
                t.blocks.preview_button.click();wait_for(lambda:not t.editor.busy and bool(t.blocks.preview_data),seconds=25)
                t.blocks.input_select.setCurrentIndex(2);QTest.qWait(600)
                t.dialog.grab().save(str(screenshots/'m36-blockly-input.png'))
                t.blocks.tabs.setCurrentIndex(1);QTest.qWait(250);t.dialog.grab().save(str(screenshots/'m36-blockly-variables.png'))
                t.dialog.resize(900,650);t.blocks.toggle_preview.click();QTest.qWait(800);t.dialog.grab().save(str(screenshots/'m36-blockly-small.png'))
                if captures_only:continue
                b=Builder();state=b.workspace([b.node('write',dict(EXPR='1'))for _ in range(1000)])
                start=time.perf_counter();compile_workspace(state);result['compile_1001_ms']=round((time.perf_counter()-start)*1000,1)
                start=time.perf_counter();t.blocks.set_workspace(state);wait_for(lambda:t.js('window.magide.workspace.getAllBlocks(false).length')==1001,seconds=50)
                result['canvas_load_1001_ms']=round((time.perf_counter()-start)*1000,1)
                t.blocks.host.flush(lambda:None);QTest.qWait(300)
        finally:t.tearDown()
        if not captures_only:QTest.qWait(1000);result['cycles'][-1]['closed']=tree_memory()
    if captures_only:print('Updated canvas/settings/Input/variables/small-screen screenshots.');return
    for label,operation in [('array_100000',lambda:Context(2027).array(100000,0,1000000)),('dense_graph_447_99681',lambda:Context(2027).graph(447,99681))]:
        start=time.perf_counter();data=operation();result[label+'_ms']=round((time.perf_counter()-start)*1000,1);assert len(data)>0
    rng=random.Random(2027);start=time.perf_counter();[rng.randrange(1000001)for _ in range(100000)];result['stdlib_random_array_100000_ms']=round((time.perf_counter()-start)*1000,1)
    path=ROOT/'build/blockly-benchmark.json';path.write_text(json.dumps(result,indent=2),encoding='utf-8');print(json.dumps(result,indent=2))

if __name__=='__main__':main()
