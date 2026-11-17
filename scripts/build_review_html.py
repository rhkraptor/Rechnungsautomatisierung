"""Build the standalone tester HTML with hash-authorized embedded CSS and scripts."""
import base64
import hashlib
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]


def build():
    folder = ROOT / 'review-tool'
    css = (folder/'styles.css').read_text(encoding='utf-8')
    scripts = [(folder/name).read_text(encoding='utf-8') for name in ('review-core.js', 'annotation-core.js', 'app.js')]
    if any('</script' in script.lower() for script in scripts) or '</style' in css.lower():
        raise ValueError('Unexpected closing tag in embedded asset')
    def token(value):
        return "'sha256-" + base64.b64encode(hashlib.sha256(value.encode()).digest()).decode() + "'"
    policy = "default-src 'none'; script-src " + ' '.join(map(token, scripts)) + '; style-src ' + token(css) + "; frame-src blob:; object-src blob:; img-src blob: data:; connect-src 'none'; base-uri 'none'; form-action 'none'"
    template = (folder/'template.html').read_text(encoding='utf-8')
    html = template.replace('__CSP__', policy).replace('<!--INLINE_STYLE-->', '<style>' + css + '</style>').replace('<!--INLINE_SCRIPTS-->', '\n'.join('<script>' + script + '</script>' for script in scripts))
    (folder/'index.html').write_text(html, encoding='utf-8', newline='\n')
    return html


if __name__ == '__main__':
    build()
    print('Standalone review-tool/index.html built; no companion files required at runtime.')
