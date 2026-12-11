"""Check editable UI configuration in the real frozen application, without network."""
import argparse
import json
import os
from pathlib import Path
import subprocess


def verify(app, output):
    app, output = app.resolve(), output.resolve()
    output.mkdir(parents=True, exist_ok=True)
    config = output/'ui.json'
    env = dict(os.environ, QT_QPA_PLATFORM='offscreen', MAGIDE_NO_ANIMATIONS='1')
    env.pop('MAGIDE_UI_CONFIG', None)
    report = {'status': 'failed', 'checks': []}
    def run(arguments, name):
        result = subprocess.run([str(app), *map(str,arguments)], env=env, timeout=90,
                                capture_output=True, creationflags=getattr(subprocess,'CREATE_NO_WINDOW',0))
        (output/(name+'.stdout.log')).write_bytes(result.stdout)
        (output/(name+'.stderr.log')).write_bytes(result.stderr)
        if result.returncode:
            raise AssertionError(f'{name} failed with exit code {result.returncode}')
    try:
        run(['--export-ui-config', config], 'export')
        defaults = json.loads(config.read_text(encoding='utf-8'))
        assert defaults['version']==1
        assert defaults['popup']['online_buttons']==[]
        assert len(defaults['values'])>1000
        assert 'workflow' in defaults['_ai_guide']
        assert defaults['editor_font']['highlight_weight'] == 900
        assert {'function','type','operator','variable','decorator'} <= defaults['themes']['dark'].keys()
        assert config.with_suffix('.qss').is_file()
        assert config.with_suffix('.blockly.css').is_file()
        report['checks'].append('frozen JSON/QSS/Blockly CSS defaults export')
        config.write_text(json.dumps({'appearance':{'theme':'light','font_size':11},
                                     'labels':{'Input':'Configured input'},'motion':{'enabled':False}}),encoding='utf-8')
        smoke = output/'custom-smoke.json'
        run(['--ui-config',config,'--ui-smoke','--smoke-report',smoke], 'custom')
        result=json.loads(smoke.read_text(encoding='utf-8'))
        assert result['status']=='ok',result
        assert result['ui']['theme']=='light',result
        assert result['ui']['font_size']==11,result
        assert result['ui']['input_title']=='Configured input',result
        assert not result['ui']['config_errors'],result
        assert len(result['ui']['feature_checks']) >= 5, result
        report['checks'].extend(result['ui']['feature_checks'])
        report['version']=result['version']
        report['checks'].append('custom palette, font and caption take effect in frozen UI')
        config.write_text('{ invalid config',encoding='utf-8')
        smoke = output/'fallback-smoke.json'
        run(['--ui-config',config,'--ui-smoke','--smoke-report',smoke], 'fallback')
        result=json.loads(smoke.read_text(encoding='utf-8'))
        assert result['status']=='ok',result
        assert result['ui']['theme']=='dark',result
        assert result['ui']['config_errors'],result
        assert config.read_text(encoding='utf-8')=='{ invalid config'
        report['checks'].append('invalid JSON falls back without overwriting user file')
        report['status']='ok'
    except BaseException as error:
        report['error']=str(error)
        raise
    finally:
        (output/'verification.json').write_text(json.dumps(report,ensure_ascii=False,indent=2),encoding='utf-8')
    print(json.dumps(report,ensure_ascii=True))


if __name__=='__main__':
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--app',required=True,type=Path)
    parser.add_argument('--output',required=True,type=Path)
    args=parser.parse_args()
    verify(args.app,args.output)
