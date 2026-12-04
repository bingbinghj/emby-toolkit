"""实际 worker 启动、宿主退出与进程组终止，不访问用户曲库。"""
import json
import os
from pathlib import Path
import signal
import subprocess
import sys
import time

import pytest

WORKER = Path(__file__).parents[1]/'worker.py'


def exited(pid):
    status = Path(f'/proc/{pid}/stat')
    return not status.exists() or status.read_text().split()[2] == 'Z'


def test_worker_json_protocol(tmp_path):
    request = {'action':'cache', 'body':{}, 'config':{}, 'cache_dir':str(tmp_path/'cache')}
    result = subprocess.run([sys.executable, '-B', str(WORKER)], input=json.dumps(request), text=True, capture_output=True, timeout=15)
    assert result.returncode == 0, result.stderr
    assert json.loads(result.stdout) == {'success':True, 'data':{'items':[], 'request_cache_count':0}}


def test_empty_recognition_list_still_reports_musicbrainz_request_cache(tmp_path):
    from worker import dispatch
    from etk_music.cache import Cache
    request = {'action':'cache', 'body':{}, 'config':{}, 'cache_dir':str(tmp_path/'cache')}
    assert dispatch(request) == {'items':[], 'request_cache_count':0}
    Cache(region='musicbrainz:http:v2').set('album', {'value':{'id':'album'}})
    Cache(region='musicbrainz:http:v2').set('expired', {'value':{}}, ttl=-1)
    Cache(region='covers').set('cover', {'data':'保留封面'})
    assert dispatch(request) == {'items':[], 'request_cache_count':1}
    assert dispatch({**request, 'body':{'clear':True}}) == {'items':[], 'request_cache_count':0}
    assert Cache(region='covers').get('cover') == {'data':'保留封面'}


@pytest.mark.parametrize('source', ['netease', 'gd_netease'])
@pytest.mark.parametrize('enabled', [True, False])
def test_streaming_and_gd_details_use_the_same_simplified_setting(tmp_path, monkeypatch, source, enabled):
    import worker
    from etk_music import streaming_metadata, gd_metadata
    module = gd_metadata if source.startswith('gd_') else streaming_metadata
    raw = {'media_source':source,'media_id':'song','title':'歲月','artists':['樂團'],
           'composers':['作曲藝人'],'performers':{'電吉他':['演奏藝人']},'comment':'備註'}
    monkeypatch.setattr(module, 'detail', lambda *_:raw)
    result = worker.dispatch({'action':'detail','config':{'music_metadata_to_simplified':enabled},
                              'cache_dir':str(tmp_path/'cache'),'body':{'source':source,'id':'song'}})
    assert result['title'] == ('岁月' if enabled else '歲月')
    assert result['performers'] == ({'电吉他':['演奏艺人']} if enabled else raw['performers'])
    assert result['comment'] == ('备注' if enabled else '備註')
    assert result['media_id'] == 'song' and result['media_source'] == source
    assert raw['title'] == '歲月'


@pytest.mark.skipif(not sys.platform.startswith('linux'), reason='Linux 宿主退出通知')
def test_worker_exits_when_host_dies(tmp_path):
    script = '''import os,subprocess,sys,time
process=subprocess.Popen([sys.executable,'-B',sys.argv[1]],stdin=subprocess.PIPE,start_new_session=True,env={**os.environ,'ETK_MUSIC_HOST_PID':str(os.getpid())})
print(process.pid,flush=True)
time.sleep(60)
'''
    host = subprocess.Popen([sys.executable,'-B','-c',script,str(WORKER)], stdout=subprocess.PIPE, text=True)
    pid = int(host.stdout.readline())
    try:
        # 等待 worker 读入请求；父进程持有 stdin，正常情况下它会一直等待。
        time.sleep(0.25)
        host.kill(); host.wait(timeout=5)
        deadline = time.monotonic()+5
        while not exited(pid) and time.monotonic()<deadline:
            time.sleep(0.02)
        assert exited(pid)
    finally:
        if host.poll() is None: host.kill(); host.wait()
        if not exited(pid): os.killpg(pid,signal.SIGKILL)

@pytest.mark.skipif(not sys.platform.startswith('linux'), reason='Linux 音乐进程组')
def test_terminating_worker_also_stops_fingerprint_process(tmp_path):
    import wave
    root, seed, binaries = tmp_path/'library', tmp_path/'seed', tmp_path/'bin'
    for directory in (root, seed, binaries): directory.mkdir()
    with wave.open(str(root/'01.wav'), 'wb') as audio:
        audio.setnchannels(2); audio.setsampwidth(2); audio.setframerate(44100); audio.writeframes(bytes(176400))
    ready = tmp_path/'fingerprint.pid'
    fpcalc = binaries/'fpcalc'
    fpcalc.write_text(f'#!{sys.executable}\nimport os,time\nfrom pathlib import Path\nPath({str(ready)!r}).write_text(str(os.getpid()))\ntime.sleep(60)\n')
    fpcalc.chmod(0o755)
    process = subprocess.Popen([sys.executable,'-B',str(WORKER)], stdin=subprocess.PIPE, stdout=subprocess.PIPE, stderr=subprocess.PIPE, text=True, start_new_session=True, env={**os.environ,'PATH':str(binaries)+os.pathsep+os.environ['PATH']})
    child = None
    try:
        process.stdin.write(json.dumps({'action':'preview','body':{'paths':['01.wav']},'cache_dir':str(tmp_path/'cache'),'config':{'music_library_path':str(root),'music_seed_path':str(seed)}})); process.stdin.close()
        deadline = time.monotonic()+10
        while not ready.exists() and process.poll() is None and time.monotonic()<deadline:
            time.sleep(0.02)
        assert ready.exists(), 'worker 未启动音频指纹进程'
        child = int(ready.read_text())
        process.terminate(); process.wait(timeout=5)
        deadline = time.monotonic()+3
        while not exited(child) and time.monotonic()<deadline: time.sleep(0.02)
        assert exited(child)
    finally:
        try: os.killpg(process.pid,signal.SIGKILL)
        except ProcessLookupError: pass
        process.wait(timeout=5)


def test_per_operation_cue_override_does_not_change_default(tmp_path, monkeypatch):
    import worker
    from etk_music import operations
    from etk_music.audio import music_cue_enabled
    def preview(config, body):
        assert music_cue_enabled() is body['music_cue_enable']
        return {'ok': True}
    monkeypatch.setattr(operations, 'preview', preview)
    for enabled in (False, True):
        result = worker.dispatch({'action':'preview','config':{'music_cue_enable':True},
            'body':{'music_cue_enable':enabled},'cache_dir':str(tmp_path/'cache')})
        assert result == {'ok':True}
        assert music_cue_enabled() is True
