"""Start the frozen evaluation snapshot with isolated state and provider connectivity."""

import argparse
import os
import socket
import subprocess

from replay_paths import REPLAY, REPO


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('mode', choices=('private', 'public', 'offline-local', 'offline-cloud'))
    args = parser.parse_args()
    mode = args.mode
    ui = {'private':5541, 'public':5542, 'offline-local':5543, 'offline-cloud':5544}[mode]
    public = mode in {'public', 'offline-cloud'}
    unavailable = mode in {'offline-local', 'offline-cloud'}
    key = ''
    if mode == 'public':
        key = os.environ.get('GROQ_API_KEY', '')
        if not key or key == 'your_groq_api_key_here':
            raise SystemExit('An owner-authorized free-tier key was unavailable. Do not substitute a provider.')
    if unavailable:
        with socket.socket() as probe:
            if probe.connect_ex(('127.0.0.1',11591)) == 0:
                raise SystemExit('Expected unused outage probe port is in use.')
    env={**os.environ,'EZCARE_UI_PORT':str(ui),'EZCARE_API_PORT':str(ui+3430),
         'DATABASE_PATH':f'data/clinical-{mode}.sqlite3', 'KNOWLEDGE_DATA_PATH':str(REPO/'data/assets'),
         'EZCARE_FICTIONAL_DEMO':'0', 'EZCARE_LOCAL_DEVELOPMENT':'0','LIVE_DISCOVERY':'false',
         'CHAT_PROVIDER':'groq' if public else 'ollama', 'CHAT_MODEL':'openai/gpt-oss-20b' if public else 'medgemma2:e4b',
         'GROQ_API_KEY':key, 'OLLAMA_MEDICAL_MODEL':'' if public else 'medgemma2:e4b', 'OLLAMA_MEDICAL_TIMEOUT':'25',
         'OLLAMA_BASE_URL':f'http://127.0.0.1:{11591 if unavailable else 11434}', 'OLLAMA_KEEP_ALIVE_SECONDS':'90',
         'EZCARE_GATEWAY_POLICY':''}
    stage=REPLAY/('runtime' if mode=='private' else 'runtime-provider-controls')
    if not (stage/'start.ps1').is_file() or (stage/'.env').exists():
        raise SystemExit('Prepare a snapshot without a stage-local .env before launching.')
    command=['powershell.exe','-NoProfile','-ExecutionPolicy','Bypass','-File',str(stage/'start.ps1'),'-NoBrowser']
    raise SystemExit(subprocess.call(command,env=env,cwd=stage))


if __name__=='__main__':
    main()
