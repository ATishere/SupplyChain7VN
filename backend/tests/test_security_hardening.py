"""Header bảo mật và cấu hình proxy (OWASP A05/A07). Không đụng DB."""
from flask import Flask, request

import app as app_module


def test_api_responses_carry_security_headers(client):
    r = client.get('/api/health')
    assert r.headers['X-Content-Type-Options'] == 'nosniff'
    assert r.headers['X-Frame-Options'] == 'DENY'
    assert r.headers['Referrer-Policy'] == 'no-referrer'
    assert 'max-age=' in r.headers['Strict-Transport-Security']
    assert r.headers['Cache-Control'] == 'no-store'


def test_proxy_trusts_only_the_configured_hop():
    flask_app = Flask('proxy-check')

    @flask_app.route('/ip')
    def ip():
        return request.remote_addr

    app_module.configure_proxy(flask_app, 1)
    client = flask_app.test_client()
    # Proxy ghi IP thật vào cuối chuỗi; client tự thêm IP giả ở đầu không được tin.
    r = client.get('/ip', headers={'X-Forwarded-For': '6.6.6.6, 203.0.113.9'}, environ_base={'REMOTE_ADDR': '10.0.0.1'})
    assert r.get_data(as_text=True) == '203.0.113.9'


def test_no_proxy_trust_by_default():
    flask_app = Flask('direct-check')

    @flask_app.route('/ip')
    def ip():
        return request.remote_addr

    app_module.configure_proxy(flask_app, 0)
    r = flask_app.test_client().get('/ip', headers={'X-Forwarded-For': '6.6.6.6'}, environ_base={'REMOTE_ADDR': '10.0.0.1'})
    assert r.get_data(as_text=True) == '10.0.0.1'
