"""Run from the project root with python -m tests.web_smoke on Windows.

Use the dev task's command when available, with a synthetic source, a throwaway Edge profile
and no calls to real voice engines, account limits or update services.
"""
from http.cookies import SimpleCookie
import json
import os
from pathlib import Path
import subprocess
import tempfile
import threading
from unittest.mock import patch

import narrate as n


def reply(sid, index, year):
    return dict(sid=sid, n=index, count=2, title='Test ' + sid, project='Demo', app='codex',
                when=f'{year}-01-01T00:00:00Z', md='Answer\n- Same\n- Same' if index == 1 else 'Answer',
                prompts=[(0, 'Question ' * 500)],
                prev=index > 0, next=index == 0)


class Fixture(n.Handler):

    def do_GET(self):
        if self.path in n.STATIC_FILES:
            return super().do_GET()
        if self.path in ('/', '/stamp'):
            rows = [reply('A', 1, 2024), reply('B', 0, 2023), reply('A', 0, 2022)]
            rows[1]['md'] = '---\nOlá 42!\n———\n...'
            cookies = SimpleCookie(self.headers.get('Cookie', ''))
            stage = int(cookies['stage'].value) if 'stage' in cookies else 0
            if stage:
                rows = [reply('A', 2, 2099), *rows, reply('C', 0, 2021)]
                rows[0]['md'] = '---\n…\n✨'
                rows[1]['count'] = 3  # Force replacement of the partially played card.
                rows[1]['next'] = True
                rows[-1]['md'] = '\n'.join(f'Part {k}' for k in range(8))  # longer than a few blocks
            if stage >= 2:
                rows[1]['md'] += '\nNew paragraph'
                if 'insert' in cookies:
                    rows[1]['md'] = 'Earlier paragraph\n' + rows[1]['md']
                rows[2]['when'] = '2100-01-01T00:00:00Z'  # thread B answered again: its card moves up
                if 'append' in cookies:
                    step = int(cookies['append'].value)
                    rows[-1]['md'] += '\n---\n' + '\n'.join(['Added once', 'Added twice', 'Added late'][:step])
                if 'rewrite' in cookies:
                    rows[-1]['md'] = 'Rewritten earlier line\nNew ending'
                rows.sort(key=lambda r: r['when'], reverse=True)
            hours = n.thread_hours(self.headers.get("Cookie", ""))
            if hours == 1:
                rows = rows[:1]
            if 'started' not in cookies:
                rows = []
                if 'sampledoc' in cookies:
                    rows = [dict(reply('sample', 0, 2025), app='md', count=1, next=False, prompts=[])]
            if self.path == '/stamp':
                return self._send(200, 'application/json', json.dumps({'stamps': n.reply_stamps(rows)}).encode())
            page = n.render(rows, hours)
            # Virtual time can skip animation frames in headless Edge. Drive the
            # header visibility event explicitly and keep the real dwell timer.
            page = page.replace('<head>', '''<head><script>
                const NativeObserver = window.IntersectionObserver;
                window.IntersectionObserver = class extends NativeObserver {
                    constructor(callback, options) {
                        super(callback, options);
                        if (options?.threshold === .5) {
                            const headers = new Set();
                            this.observe = node => headers.add(node);
                            this.disconnect = () => headers.clear();
                            this.unobserve = node => headers.delete(node);
                            window.showHeader = target => {
                                if (!headers.has(target)) throw Error('Header not observed');
                                callback([{target, intersectionRatio: 1}]);
                            };
                        }
                    }
                };
            </script>''')
            checks = Path('tests/web_smoke.js').read_text(encoding='utf-8')
            page = page.replace('</body>', '<script>' + checks + '</script></body>')
            return self._send(200, 'text/html; charset=utf-8', page.encode())
        if self.path == '/activity':
            return self._send(200, 'application/json', b'{"A":"working","B":"waiting"}')
        self._send(200, 'application/json', b'{"stamps":{},"ready":true,"keys":[],"pending":[]}')

    def do_POST(self):
        if self.path == '/docs':
            request = self.read_json()
            if request.get('add') == 'example.md':
                return self._send(200, 'application/json', b'{"ok":true,"sid":"sample"}')
        self._send(200, 'application/json', b'{}')


def run():
    tasks = Path('.vscode/tasks.json')
    task = next((t for t in json.loads(tasks.read_text())['tasks']
                 if t['label'] == 'Threadscast dev'), None) if tasks.exists() else None
    edge = Path(os.environ['ProgramFiles(x86)']) / 'Microsoft/Edge/Application/msedge.exe'
    # Capture the server created by the task so the test can stop it in finally.
    server = n.ThreadingHTTPServer(('127.0.0.1', 8875), Fixture)
    with patch.object(n, 'ThreadingHTTPServer', return_value=server):
        thread = (threading.Thread(target=exec, args=(task['args'][1], {}), daemon=True)
                  if task else threading.Thread(target=server.serve_forever, daemon=True))
        thread.start()
        try:
            with tempfile.TemporaryDirectory(ignore_cleanup_errors=True) as profile:
                result = subprocess.run([str(edge), '--headless', '--disable-gpu', '--no-first-run',
                    '--disable-background-networking', '--user-data-dir=' + profile, '--dump-dom',
                    '--virtual-time-budget=6000', 'http://127.0.0.1:8875/'],
                    capture_output=True, timeout=55, creationflags=subprocess.CREATE_NO_WINDOW)
                page = result.stdout.decode('utf-8', errors='replace')
                if '<title>PASS</title>' not in page:
                    raise AssertionError(page.partition('<title>')[2][:240] or result.stderr[-400:])
                print('PASS navigation, prompts, playback, refresh, history and colors')
        finally:
            server.shutdown()
            server.server_close()
            thread.join()


if __name__ == '__main__':
    run()
