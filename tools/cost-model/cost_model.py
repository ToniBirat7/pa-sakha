"""Unit economics model for pa-sakha: LLM, voice and infra cost per user per month.

Prices in $/MTok (input, cache write 5m, cache read, output), checked 2026-09-25.
See docs/research/04-llm-and-agent-stack.md section 7 for assumptions and sources.
Re-run monthly with fresh prices: python3 tools/cost-model/cost_model.py
"""

P = {  # input, cache_write_5m, cache_read, output  ($/MTok)
 'haiku45':   (1.00, 1.25, 0.10, 5.0),
 'sonnet5':   (2.00, 2.50, 0.20, 10.0),
 'opus55':    (4.00, 5.00, 0.20, 20.0),
 'gem38flash_list':  (1.50, 1.50, 0.15, 7.50),
 'gem38flash_promo': (0.75, 0.75, 0.075, 3.75),
 'gpt6luna':  (0.10, 0.125, 0.01, 0.50),
 'dsv41flash': (0.15, 0.15, 0.003, 0.60),  # off-peak routed price; first-party peak is 2x (docs/research/10 section 3)
}
STATIC=10000; FIRST_DYN=4000; STEP_DYN=1500
def turn_cost(m, calls, out, prefix_warm):
    i,w,r,o=P[m]
    c=0; ctx_cached=0
    # static prefix: warm (read) or cold (write)
    c += STATIC*(r if prefix_warm else w)
    # first call dynamic part written to cache for later loop steps
    c += FIRST_DYN*(w if calls>1 else i)
    c += out*o
    ctx=FIRST_DYN+out
    for k in range(1,calls):
        c += STATIC*r + ctx*r + STEP_DYN*w + out*o
        ctx += STEP_DYN+out
    return c/1e6
profiles = {
 'light':  dict(turns=120,  tps=2, voice=20,  searches=5,   conns=2),
 'medium': dict(turns=450,  tps=3, voice=90,  searches=30,  conns=4),
 'heavy':  dict(turns=1500, tps=4, voice=400, searches=120, conns=8),
}
def llm(prof, fast, strong, share=0.2):
    warm = 1-1/prof['tps']
    fc = warm*turn_cost(fast,1,300,True)+(1-warm)*turn_cost(fast,1,300,False)
    sc = warm*turn_cost(strong,4,600,True)+(1-warm)*turn_cost(strong,4,600,False)
    # router/classifier call per turn on tiny model (~2k in, 20 out on gpt-6-luna-class)
    router = (2000*0.10+20*0.5)/1e6
    return prof['turns']*((1-share)*fc + share*sc + router), fc, sc
def background(prof, bin_, bout):
    tpd=prof['turns']/30
    nightly = 30*((20000+tpd*1200)*bin_ + (2500+tpd*80)*bout)/1e6
    brief = 30*(15000*bin_*2 + 1000*bout*2)/1e6   # morning brief, not batch (x2 price)
    return nightly, brief
for name,prof in profiles.items():
    print('\n==',name,prof)
    for fast,strong in [('haiku45','sonnet5'),('gem38flash_list','sonnet5'),('gpt6luna','sonnet5'),('dsv41flash','sonnet5'),('gpt6luna','opus55')]:
        tot,fc,sc=llm(prof,fast,strong)
        print(f'  {fast}+{strong}: ${tot:.2f}  (fast turn ${fc:.4f}, strong turn ${sc:.4f})')
    for lbl,(bi,bo) in {'sonnet5 batch':(1.0,5.0),'gpt6luna batch':(0.05,0.25),'gem flash batch list':(0.75,3.75)}.items():
        n,b=background(prof,bi,bo); print(f'  bg {lbl}: nightly ${n:.2f} brief ${b:.2f}')

P['qwen37plus']=(0.32,0.32,0.064,1.28)
print('\n\n### FINAL TABLE')
scen = {
 'Premium (Haiku 4.5 fast + Sonnet 5 agent, 20% agent turns, Sonnet batch nightly, Aura-2 voice)': ('haiku45','sonnet5',0.20,(1.0,5.0),0.0159),
 'Balanced (GPT-6 Luna fast + Sonnet 5 agent, 15% agent turns, Luna/Flash batch nightly, cheap cascaded voice)': ('gpt6luna','sonnet5',0.15,(0.375,1.875),0.0090),
 'Frugal (DeepSeek V4.1 Flash fast + Qwen3.7-Plus agent, 10%, Luna batch nightly, cheap voice)': ('dsv41flash','qwen37plus',0.10,(0.05,0.25),0.0090),
}
for sname,(f,s,share,(bi,bo),vmin) in scen.items():
    print('\n'+sname)
    for name,prof in profiles.items():
        l,_,_=llm(prof,f,s,share)
        n,b=background(prof,bi,bo)
        v=prof['voice']*vmin
        emb=(prof['turns']*1000+30*prof['conns']*20000)*0.02/1e6
        srch=prof['searches']*0.005   # ~$5/1k via a search API; $10/1k on Claude server tool
        tools=(prof['turns']*(share*3+(1-share)*0.5))*0.0003
        obs=prof['turns']*8*2/1e6 + 0.02
        infra=0.15 if name=='light' else (0.30 if name=='medium' else 0.80)  # app servers, Postgres/pgvector, object storage, queues
        tot=l+n+b+v+emb+srch+tools+obs+infra
        print(f'  {name}: LLM {l:.2f} | bg {n+b:.2f} | voice {v:.2f} | emb {emb:.2f} | search {srch:.2f} | tools {tools:.2f} | obs {obs:.2f} | infra {infra:.2f} | TOTAL ${tot:.2f}')


# ---- Staging stack in AWS ap-south-1 (infra/tofu defaults), USD per month ----
# Prices read from AWS's own price files on 2026-10-11 (publicationDate in brackets):
# https://pricing.us-east-1.amazonaws.com/offers/v1.0/aws/<Service>/current/ap-south-1/index.json
# for AmazonECS [2026-09-11], AWSELB [2026-09-11], AmazonEC2 [2026-10-09] (NAT gateway),
# AmazonVPC [2026-09-17] (public IPv4), AmazonRDS [2026-10-06], awskms [2026-09-11] and
# AWSSecretsManager [2026-09-11]. Left out: CloudWatch (logs, Container Insights, alarms),
# S3, data transfer out, the load balancer's LCUs beyond the first and the NAT gateway's bytes.
HOURS = 730
AWS = {
    'fargate_vcpu_h': 0.042560, 'fargate_gb_h': 0.004655,
    'alb_h': 0.0239, 'lcu_h': 0.008, 'nat_h': 0.056, 'nat_gb': 0.056, 'ipv4_h': 0.005,
    'rds_t4g_small_h': 0.042, 'rds_t4g_micro_h': 0.021, 'rds_gp3_gb_mo': 0.131,
    'kms_key_mo': 1.0, 'secret_mo': 0.40,
}
def staging(api_tasks=1, api_vcpu=0.5, api_gb=1.0, db='rds_t4g_small_h', db_gb=20, extra_secrets=8):
    a = AWS
    fargate = HOURS*(api_tasks*(api_vcpu*a['fargate_vcpu_h']+api_gb*a['fargate_gb_h'])
                     + (0.25*a['fargate_vcpu_h']+0.5*a['fargate_gb_h']))  # api tasks + one web task
    alb = HOURS*(a['alb_h'] + a['lcu_h']) + HOURS*2*a['ipv4_h']  # one LCU, two addresses
    nat = HOURS*(a['nat_h'] + a['ipv4_h'])
    rds = HOURS*a[db] + db_gb*a['rds_gp3_gb_mo']
    keys = 2*a['kms_key_mo'] + (2+extra_secrets)*a['secret_mo']
    return {'fargate': fargate, 'load balancer': alb, 'nat gateway': nat, 'database': rds, 'keys and secrets': keys}
print('\n\n### STAGING STACK, ap-south-1, fixed part per month')
for label, kw in {'defaults (db.t4g.small)': {}, 'cheapest (db.t4g.micro)': {'db': 'rds_t4g_micro_h'}}.items():
    parts = staging(**kw)
    print(f'  {label}: ' + ' | '.join(f'{k} {v:.2f}' for k, v in parts.items()) + f' | TOTAL ${sum(parts.values()):.2f}')
