"""Portable smoke: actual offline Blockly page → preview → reference → saved tests."""
from PySide6.QtCore import QTimer
from ..generation_ui import GenerationDialog


def start(window,finish):
    editor=window.new_problem_editor();editor.draft.set_reference('python','print(0)');editor.mark_modified()
    dialog=GenerationDialog(editor.draft.payload['generator_settings'],window.preferences,editor);editor.generation_dialog=dialog
    dialog.requested.connect(editor.begin_job);dialog.settings_saved.connect(editor.remember_settings);dialog.cancel_requested.connect(editor.cancel_requested)
    dialog.show();dialog.modes.setCurrentIndex(2);blocks=dialog.blockly_workbench;state={'step':0,'load_ms':None}
    timer=QTimer(dialog);timer.setInterval(50)
    def poll():
        try:
            if state['step']==0 and blocks.host and blocks.host.loaded:
                state['load_ms']=blocks.host.load_ms;blocks.count.setText('3');state['step']=1;dialog.request_preview()
            elif state['step']==1 and blocks.preview_data and not editor.busy:
                if len(blocks.preview_data)!=3:raise AssertionError('Expected three real Input previews')
                state['step']=2;dialog.request_create()
            elif state['step']==2 and len(editor.draft.tests)==3 and not editor.busy:
                if not all(editor.draft.ready(t)for t in editor.draft.tests):raise AssertionError('Reference answers were not persisted')
                for test in editor.draft.tests:
                    n,*values=map(int,test['input'].split())
                    if len(values)!=n or set(values)!=set(range(n)):raise AssertionError('Invalid permutation Input')
                timer.stop();finish(True,{'blockly':'13.5.0','canvas_load_ms':state['load_ms'],'tests':3,'program_hash':blocks.result.program_hash,'python':window.tools['python']})
            elif not editor.busy and state['step']in(1,2)and dialog.message.text()and any(word in dialog.message.text().lower()for word in('không','lỗi','error')):
                raise AssertionError(dialog.message.text())
        except Exception as error:timer.stop();finish(False,{'error':str(error)})
    timer.timeout.connect(poll);timer.start()
