import sys; sys.path.insert(0,'.')
from server.routing import env, fastest
from server.alpaca_paper_ready import readiness
def test_env(): assert env()['7b'].endswith(':11435')
def test_policy(): assert 'antevil only' in fastest()['policy']
def test_paper(): r=readiness(); assert r['mode']=='paper_only' and not r['live_orders'] and r['approval_gated']
