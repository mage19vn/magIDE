"""Verify bundled star ratings, MGC loading and the floating-point reader."""
import traceback
from PySide6.QtCore import QTimer


def start(window,finish):
    timer=QTimer(window);timer.setInterval(40)
    state={'stage':0,'done':False}
    def done(ok,data):
        if state['done']:return
        state['done']=True;timer.stop();finish(ok,data)
    def poll():
        try:
            if state['stage']==0:
                assert window.contests.open(window.contests.binary_search_path())
                state['stage']=1
            elif state['stage']==1 and window.contests.task is None:
                contest=window.contests.contest
                assert contest is not None,window.statusBar().currentMessage()
                assert len(contest.problems)==25
                assert [p.info.get('difficulty_stars') for p in contest.problems]==[1]*6+[2]*12+[3]*7
                combo=window.contest_reader.star_filter
                combo.setCurrentIndex(combo.findData(3))
                assert sum(not window.contest_reader.cards.item(i).isHidden() for i in range(25))==7
                combo.setCurrentIndex(0)
                assert window.contests.select_problem(10)
                state['stage']=2
            elif state['stage']==2 and window.core.pending_problem is None:
                assert window.problem['id']=='MAG_BS11'
                assert window.problem['checker']['type']=='float'
                assert window.problem['difficulty_stars']==2
                assert '2 sao' in window.problem_widget.difficulty_label.text()
                done(True,dict(mag_bs=dict(problems=25,stars={'1':6,'2':12,'3':7},float_checker=True,reader=True)))
        except Exception:
            done(False,dict(error=traceback.format_exc()))
    timer.timeout.connect(poll);timer.start();poll()
