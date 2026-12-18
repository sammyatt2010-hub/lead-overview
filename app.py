"""
Lead Overview · SY Communications
A read-only dashboard of every email and new Zoho lead created by the three sales apps:
Prospect Engine, Lead Revival, Customer Growth and MY PA.

It reads the same JSON logs those apps already save to GitHub, so it never changes Zoho or the logs.
Secrets: APP_PASSWORD, GITHUB_TOKEN, GITHUB_REPO (see the setup notes at the bottom of this file).
Optional: ZOHO_CLIENT_ID / ZOHO_CLIENT_SECRET / ZOHO_REFRESH_TOKEN for opens, clicks and bounces (read-only).
"""
import base64
import hmac
import html as html_lib
import inspect
import json
import re
import threading
import time
from concurrent.futures import ThreadPoolExecutor
from datetime import date, datetime, timedelta
from typing import Any, Dict, List, Optional, Tuple
from zoneinfo import ZoneInfo

import altair as alt
import pandas as pd
import requests
import streamlit as st

APP_NAME = "Lead Overview"
APP_TAGLINE = "SY Communications · sales activity"
UK = ZoneInfo("Europe/London")

# One colour per app, used everywhere (tiles, chart, table). Validated for colour-blind separation on the dark surface.
APPS = {
    "Prospect Engine": "#3987e5",
    "Lead Revival": "#d95926",
    "Customer Growth": "#199e70",
    "MY PA": "#c98500",
}
CAMPAIGN_NAMES = {
    "m01": "Introduce the complete portfolio", "m02": "AI call answering", "m03": "Call Scope analytics and QC",
    "m04": "CRM integration", "m05": "FTTP, SoGEA and Starlink", "m06": "Hosted PBX and modern handsets",
    "m07": "Business Wi-Fi and networks", "m08": "Mobile apps and flexible working",
    "m09": "Microsoft 365, IT support and cyber security", "m10": "Live wallboards and dashboards",
    "m11": "CCTV and site infrastructure", "m12": "Combined services and annual review",
    "x01": "Christmas opening hours", "x01r": "Christmas hours reminder",
}

st.set_page_config(page_title=APP_NAME, page_icon="📊", layout="wide")


# ==========================================
# Look & feel (same design as Prospect Engine)
# ==========================================
CSS = """
<style>
@import url('https://fonts.googleapis.com/css2?family=Inter:wght@400;500;600;700;800&display=swap');
:root{--bg:#0A0E1A;--surface:#111827;--surface-2:#161F33;--surface-3:#1C2740;--border:rgba(148,163,184,.14);--border-strong:rgba(148,163,184,.26);--text:#E7EAF3;--muted:#8C98B0;--faint:#5E6A82;--accent:#7C83FF;--accent-2:#38D6F5;--accent-soft:rgba(124,131,255,.14);--good:#34D399;--warn:#FBBF24;--bad:#F87171;--radius:14px;--grad:linear-gradient(135deg,#7C83FF 0%,#38D6F5 100%);}
html,body,[class*="css"],.stApp,button,input,textarea,select{font-family:'Inter',system-ui,-apple-system,'Segoe UI',sans-serif!important}
.stApp{background:radial-gradient(1200px 500px at 85% -10%,rgba(56,214,245,.07),transparent 60%),radial-gradient(900px 500px at 10% -20%,rgba(124,131,255,.10),transparent 60%),var(--bg)}
[data-testid="stHeader"]{background:transparent}[data-testid="stDecoration"]{display:none}footer{visibility:hidden}
.block-container{padding-top:1.6rem!important;padding-bottom:3rem!important;max-width:1500px}
[data-testid="stSidebar"]{background:linear-gradient(180deg,#0D1322 0%,#0A0E1A 100%);border-right:1px solid var(--border)}
[data-testid="stWidgetLabel"] p{font-size:.76rem!important;font-weight:600!important;color:var(--muted)!important;text-transform:uppercase;letter-spacing:.06em}
[data-testid="stCaptionContainer"]{color:var(--muted)!important}
.st-key-card-chart,.st-key-card-eng,.st-key-card-clean,.st-key-card-table,.st-key-card-week,.st-key-card-login,.st-key-card-empty{background:linear-gradient(180deg,rgba(22,31,51,.85) 0%,rgba(17,24,39,.85) 100%);border:1px solid var(--border)!important;border-radius:var(--radius);padding:22px 22px 18px;box-shadow:0 1px 0 rgba(255,255,255,.03) inset,0 20px 40px -24px rgba(0,0,0,.6);margin-bottom:18px}
[data-baseweb="input"],[data-baseweb="select"]>div,[data-baseweb="textarea"]{background:var(--surface)!important;border:1px solid var(--border-strong)!important;border-radius:10px!important}
[data-baseweb="input"]:focus-within,[data-baseweb="select"]>div:focus-within{border-color:var(--accent)!important;box-shadow:0 0 0 3px var(--accent-soft)!important}
[data-baseweb="input"]>div,[data-baseweb="base-input"]{background:transparent!important}
.stButton button,.stDownloadButton button,.stFormSubmitButton button{border-radius:10px!important;font-weight:600!important;border:1px solid var(--border-strong)!important;background:var(--surface-2)!important;color:var(--text)!important;transition:all .15s ease}
.stButton button:hover,.stDownloadButton button:hover{border-color:var(--accent)!important;transform:translateY(-1px)}
.stButton button[kind="primary"],.stFormSubmitButton button,[data-testid="stBaseButton-primary"]{background:var(--grad)!important;border:none!important;color:#0A0E1A!important;box-shadow:0 8px 24px -10px rgba(124,131,255,.8)}
.stButton button[kind="primary"] p,[data-testid="stBaseButton-primary"] p,.stFormSubmitButton button p{color:#0A0E1A!important;font-weight:700!important}
[data-testid="stDataFrame"]{border:1px solid var(--border);border-radius:12px;overflow:hidden}
[data-testid="stExpander"] details{background:var(--surface);border:1px solid var(--border)!important;border-radius:12px!important}
[data-testid="stAlert"]{border-radius:12px!important}
.pe-hero{display:flex;align-items:center;justify-content:space-between;gap:24px;flex-wrap:wrap;padding:6px 2px 22px;margin-bottom:18px;border-bottom:1px solid var(--border)}
.pe-eyebrow{display:inline-flex;align-items:center;gap:8px;font-size:.72rem;font-weight:700;letter-spacing:.14em;text-transform:uppercase;color:var(--accent-2);margin-bottom:8px}
.pe-eyebrow .dot{width:7px;height:7px;border-radius:50%;background:var(--good);box-shadow:0 0 0 4px rgba(52,211,153,.15)}
.pe-title{font-size:2.05rem;font-weight:800;letter-spacing:-.035em;line-height:1.1;color:var(--text)}
.pe-title span{background:var(--grad);-webkit-background-clip:text;background-clip:text;color:transparent}
.pe-sub{color:var(--muted);font-size:.95rem;margin-top:8px;max-width:620px}
.pe-stepper{display:flex;align-items:center;gap:6px;background:var(--surface);border:1px solid var(--border);border-radius:999px;padding:6px}
.pe-step{display:flex;align-items:center;gap:8px;padding:7px 14px 7px 7px;border-radius:999px;font-size:.82rem;font-weight:600;color:var(--muted);white-space:nowrap}
.pe-step .num{min-width:24px;height:24px;padding:0 6px;border-radius:999px;display:grid;place-items:center;font-size:.72rem;font-weight:700;border:1px solid var(--border-strong);color:var(--text)}
.pe-step.active{background:var(--surface-3);color:var(--text)}.pe-step.active .num{background:var(--grad);border:none;color:#0A0E1A}
.pe-step-sep{width:14px;height:1px;background:var(--border-strong)}
.pe-section{display:flex;align-items:center;gap:12px;margin-bottom:16px}
.pe-section .badge{width:34px;height:34px;border-radius:10px;display:grid;place-items:center;background:var(--accent-soft);color:var(--accent);font-weight:800;font-size:.85rem;border:1px solid rgba(124,131,255,.3)}
.pe-section .t{font-size:1.08rem;font-weight:700;color:var(--text)}.pe-section .s{font-size:.82rem;color:var(--muted);margin-top:2px}
.pe-logo{width:40px;height:40px;border-radius:12px;background:var(--grad);display:grid;place-items:center;color:#0A0E1A;box-shadow:0 10px 24px -10px rgba(124,131,255,.9)}
.pe-login-head{text-align:center;margin:8vh 0 22px}.pe-login-head .pe-logo{width:54px;height:54px;margin:0 auto 16px;border-radius:16px}
.pe-login-head .t{font-size:1.6rem;font-weight:800;letter-spacing:-.03em;color:var(--text)}.pe-login-head .s{color:var(--muted);font-size:.92rem;margin-top:6px}
.pe-brand{display:flex;align-items:center;gap:12px;padding:4px 0 18px;border-bottom:1px solid var(--border);margin-bottom:16px}
.pe-brand .n{font-weight:800;color:var(--text);letter-spacing:-.02em}.pe-brand .s{font-size:.74rem;color:var(--muted)}
.pe-side-h{font-size:.7rem;font-weight:700;letter-spacing:.12em;text-transform:uppercase;color:var(--faint);margin:18px 0 8px}
.pe-status{display:flex;justify-content:space-between;align-items:center;gap:10px;font-size:.84rem;color:var(--text);padding:6px 0}
.pe-status .st{font-size:.74rem;font-weight:600;display:inline-flex;align-items:center;gap:6px;white-space:nowrap;flex-shrink:0}
.pe-status .st::before{content:"";width:7px;height:7px;border-radius:50%;background:currentColor}
.pe-status .ok{color:var(--good)}.pe-status .idle{color:var(--faint)}.pe-status .off{color:var(--bad)}
/* KPI tiles: coloured top edge = the app */
.lo-totals{display:grid;grid-template-columns:repeat(2,minmax(0,1fr));gap:14px;margin-bottom:14px}
@media (max-width:900px){.lo-totals{grid-template-columns:1fr}}
.lo-total{background:linear-gradient(135deg,rgba(124,131,255,.16) 0%,rgba(56,214,245,.08) 100%);border:1px solid rgba(124,131,255,.32);border-radius:16px;padding:18px 22px;display:flex;align-items:center;gap:26px;flex-wrap:wrap}
.lo-total .t{font-size:.74rem;font-weight:700;letter-spacing:.1em;text-transform:uppercase;color:#B9BDFF;min-width:150px}
.lo-total .t b{display:block;font-size:1.05rem;letter-spacing:-.01em;text-transform:none;color:var(--text);margin-top:4px}
.lo-total .n{display:flex;flex-direction:column}.lo-total .n .v{font-size:2.3rem;font-weight:800;letter-spacing:-.03em;color:var(--text);line-height:1}
.lo-total .n .k{font-size:.7rem;color:var(--muted);margin-top:6px;font-weight:600;text-transform:uppercase;letter-spacing:.06em}
.lo-total .n.main .v{font-size:2.8rem;background:var(--grad);-webkit-background-clip:text;background-clip:text;color:transparent}
.lo-week{display:grid;grid-template-columns:repeat(4,minmax(0,1fr));gap:12px;margin-bottom:14px}
@media (max-width:900px){.lo-week{grid-template-columns:repeat(2,minmax(0,1fr))}}
.lo-week div.c{background:var(--surface);border:1px solid var(--border);border-radius:12px;padding:12px 14px}
.lo-week .v{font-size:1.5rem;font-weight:800;color:var(--text)}.lo-week .l{font-size:.78rem;color:var(--muted);margin-top:2px}
.lo-week .d{font-size:.74rem;margin-top:6px;font-weight:600}.lo-week .d.up{color:var(--good)}.lo-week .d.flat{color:var(--muted)}
.lo-kpis{display:grid;grid-template-columns:repeat(5,minmax(0,1fr));gap:14px;margin-bottom:18px}
@media (max-width:1400px){.lo-kpis{grid-template-columns:repeat(3,minmax(0,1fr))}}
@media (max-width:1100px){.lo-kpis{grid-template-columns:repeat(2,minmax(0,1fr))}}
@media (max-width:640px){.lo-kpis{grid-template-columns:1fr}}
.lo-kpi{background:linear-gradient(180deg,rgba(22,31,51,.9) 0%,rgba(17,24,39,.9) 100%);border:1px solid var(--border);border-top:3px solid var(--c);border-radius:14px;padding:16px 18px 14px}
.lo-kpi .app{display:flex;align-items:center;gap:8px;font-size:.72rem;font-weight:700;letter-spacing:.08em;text-transform:uppercase;color:var(--muted)}
.lo-kpi .app i{width:9px;height:9px;border-radius:3px;background:var(--c);display:inline-block}
.lo-kpi .l{font-size:.95rem;font-weight:700;color:var(--text);margin-top:8px}
.lo-kpi .row{display:flex;align-items:flex-end;gap:22px;margin-top:10px}
.lo-kpi .v{font-size:2rem;font-weight:800;letter-spacing:-.03em;color:var(--text);line-height:1}
.lo-kpi .k{font-size:.72rem;color:var(--muted);margin-top:6px;font-weight:600;text-transform:uppercase;letter-spacing:.06em}
.lo-kpi .v.big{font-size:2.3rem}
.lo-kpi .foot{font-size:.78rem;color:var(--muted);margin-top:12px;padding-top:10px;border-top:1px solid var(--border)}
.pe-empty{text-align:center;padding:30px 10px}.pe-empty .t{font-weight:700;color:var(--text);font-size:1.1rem;margin-top:14px}
.pe-empty .s{color:var(--muted);margin-top:6px}.pe-empty ol{text-align:left;display:inline-block;color:var(--muted);margin-top:12px}
</style>
"""


def esc(v: Any) -> str:
    return html_lib.escape(str(v if v is not None else ""), quote=True)


def render_html(markup: str, target=None) -> None:
    (target or st).markdown("".join(line.strip() for line in markup.splitlines()), unsafe_allow_html=True)


def section_header(num: str, title: str, subtitle: str = "") -> None:
    render_html(f'<div class="pe-section"><div class="badge">{num}</div><div><div class="t">{esc(title)}</div>'
                + (f'<div class="s">{esc(subtitle)}</div>' if subtitle else "") + "</div></div>")


def _full_width() -> Dict[str, Any]:
    try:
        if "width" in inspect.signature(st.button).parameters:
            return {"width": "stretch"}
    except (TypeError, ValueError):
        pass
    return {"use_container_width": True}


FULL_WIDTH = _full_width()


def columns(spec, **kw):
    try:
        return st.columns(spec, vertical_alignment="bottom", **kw)
    except TypeError:
        return st.columns(spec, **kw)


ICON_CHART = ('<svg width="24" height="24" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2.2" '
              'stroke-linecap="round" stroke-linejoin="round"><path d="M3 3v18h18"/><path d="M7 15l4-4 3 3 5-6"/></svg>')

render_html(CSS)


def _secret(name: str, default: str = "") -> str:
    try:
        v = st.secrets.get(name, default)
    except Exception:
        v = default
    return str(v or default).strip()


# ==========================================
# Sign in (fails closed: no APP_PASSWORD, no entry)
# ==========================================
def check_password() -> bool:
    configured = _secret("APP_PASSWORD")
    if not configured:
        render_html(f'<div class="pe-login-head"><div class="pe-logo">{ICON_CHART}</div><div class="t">App locked</div>'
                    '<div class="s">APP_PASSWORD isn\'t set in Streamlit Secrets, so access is blocked.</div></div>')
        return False
    if st.session_state.get("password_ok"):
        return True

    def _check():
        st.session_state["password_ok"] = hmac.compare_digest(
            st.session_state.get("pw", "").encode("utf-8"), configured.encode("utf-8"))
        st.session_state["pw_tried"] = True
        st.session_state.pop("pw", None)

    _, mid, _ = st.columns([1, 1.4, 1])
    with mid:
        render_html(f'<div class="pe-login-head"><div class="pe-logo">{ICON_CHART}</div><div class="t">{APP_NAME}</div>'
                    f'<div class="s">{APP_TAGLINE} · Authorised users only</div></div>')
        with st.container(key="card-login"):
            with st.form("login", border=False):
                st.text_input("Access password", type="password", key="pw", placeholder="Enter your password")
                st.form_submit_button("Sign in", on_click=_check, type="primary", **FULL_WIDTH)
            if st.session_state.get("pw_tried") and not st.session_state.get("password_ok"):
                st.error("Incorrect password. Please try again.")
    return False


if not check_password():
    st.stop()


# ==========================================
# Reading the apps' logs from GitHub (read only)
# ==========================================

# Lead Revival's Call Scope × CRM campaigns: (key, CRM name, mark). Add a line here for each new CRM campaign.
CALLSCOPE_CRMS = [
    ("dragon2000", "Dragon 2000", "🐉"), ("street", "Street", "🏡"), ("alto", "Alto", "🏠"), ("reapit", "Reapit", "🏠"),
    ("apex27", "Apex27", "🏠"), ("dezrez", "Dezrez", "🏠"), ("expertagent", "Expert Agent", "🏠"),
    ("karbon", "Karbon", "📊"), ("taxdome", "TaxDome", "📊"), ("engager", "Engager", "📊"), ("pixie", "Pixie", "📊"),
    ("brightmanager", "BrightManager", "📊"), ("nomi", "Nomi", "📊"),
    ("clio", "Clio", "⚖️"), ("lawmatics", "Lawmatics", "⚖️"), ("mycase", "MyCase", "⚖️"), ("hubspot", "HubSpot", "⚖️"),
    ("zoho", "Zoho CRM", "⚖️"),
]

def source_list() -> List[Dict[str, str]]:
    """Where each app keeps its log. Same secret names as the apps, so overrides carry across."""
    default_repo, default_tok = _secret("GITHUB_REPO"), "GITHUB_TOKEN"
    pe = _secret("PE_GITHUB_REPO", default_repo)
    lr = _secret("LR_GITHUB_REPO", default_repo)
    cg = _secret("CG_GITHUB_REPO", default_repo)
    mp = _secret("MP_GITHUB_REPO", lr)  # MY PA saves alongside Lead Revival unless told otherwise
    # Each app can have its own token (e.g. paste each app's own GITHUB_TOKEN); falls back to GITHUB_TOKEN
    pe_t = "PE_GITHUB_TOKEN" if _secret("PE_GITHUB_TOKEN") else default_tok
    lr_t = "LR_GITHUB_TOKEN" if _secret("LR_GITHUB_TOKEN") else default_tok
    cg_t = "CG_GITHUB_TOKEN" if _secret("CG_GITHUB_TOKEN") else default_tok
    mp_t = "MP_GITHUB_TOKEN" if _secret("MP_GITHUB_TOKEN") else lr_t
    return [
        {"key": "pe_sent", "app": "Prospect Engine", "label": "Prospect emails", "repo": pe, "tok": pe_t,
         "path": _secret("GITHUB_LOG_PATH", "sent_log.json")},
        {"key": "pe_zoho", "app": "Prospect Engine", "label": "Prospects added to Zoho", "repo": pe, "tok": pe_t,
         "path": _secret("GITHUB_ZOHO_LEADS_PATH", "zoho_leads.json")},
        {"key": "lr_cctv", "app": "Lead Revival", "label": "CCTV security notices", "repo": lr, "tok": lr_t,
         "path": _secret("GITHUB_CRM_CCTV_LOG_PATH", "crm_cctv_sent_log.json")},
        {"key": "lr_bb", "app": "Lead Revival", "label": "Second broadband offers", "repo": lr, "tok": lr_t,
         "path": _secret("GITHUB_CRM_BB_LOG_PATH", "crm_bb_offer_sent_log.json")},
        {"key": "lr_combo", "app": "Lead Revival", "label": "CCTV + broadband emails", "repo": lr, "tok": lr_t,
         "path": _secret("GITHUB_CRM_COMBO_LOG_PATH", "crm_cctv_bb_sent_log.json")},
        *[{"key": f"lr_crm_{k}", "app": "Lead Revival", "label": f"Call Scope × {n}", "repo": lr, "tok": lr_t,
           "path": _secret(f"GITHUB_CRM_CALLSCOPE_{k.upper()}_LOG_PATH", f"crm_callscope_{k}_sent_log.json")}
          for k, n, _e in CALLSCOPE_CRMS],
        {"key": "lr_it", "app": "Lead Revival", "label": "IT support pitches", "repo": lr, "tok": lr_t,
         "path": _secret("GITHUB_CRM_IT_LOG_PATH", "crm_it_support_sent_log.json")},
        {"key": "lr_nursery", "app": "Lead Revival", "label": "Nursery CCTV emails", "repo": lr, "tok": lr_t,
         "path": _secret("GITHUB_CRM_NURSERY_LOG_PATH", "crm_nursery_cctv_sent_log.json")},
        {"key": "lr_sent", "app": "Lead Revival", "label": "Lead Revival emails", "repo": lr, "tok": lr_t,
         "path": _secret("GITHUB_CRM_LOG_PATH", "crm_sent_log.json")},
        {"key": "cg_sent", "app": "Customer Growth", "label": "Upsell emails", "repo": cg, "tok": cg_t,
         "path": _secret("GITHUB_CG_LOG_PATH", "cg_sent_log.json")},
        {"key": "cg_camp", "app": "Customer Growth", "label": "Campaign emails", "repo": cg, "tok": cg_t,
         "path": _secret("GITHUB_CG_CAMPAIGN_PATH", "cg_campaign_log.json")},
        {"key": "mp_sent", "app": "MY PA", "label": "MY PA trial emails", "repo": mp, "tok": mp_t,
         "path": _secret("GITHUB_MYPA_LOG_PATH", "mypa_sent_log.json")},
        {"key": "mp_xmas", "app": "MY PA", "label": "MY PA Christmas offers", "repo": mp, "tok": mp_t,
         "path": _secret("GITHUB_MYPA_XMAS_LOG_PATH", "mypa_xmas_sent_log.json")},
        {"key": "sv_resp", "app": "Survey", "label": "Quote surveys completed",
         "repo": _secret("SV_GITHUB_REPO", default_repo),
         "tok": "SV_GITHUB_TOKEN" if _secret("SV_GITHUB_TOKEN") else default_tok,
         "path": _secret("GITHUB_SURVEY_PATH", "survey_responses.json")},
        {"key": "xm_resp", "app": "Customer Growth", "label": "Christmas hours replies", "repo": cg, "tok": cg_t,
         "path": _secret("GITHUB_XMAS_PATH", "xmas_responses.json")},
        {"key": "xm_setup", "app": "Customer Growth", "label": "Christmas hours set up", "repo": cg, "tok": cg_t,
         "path": _secret("GITHUB_CG_XMAS_SETUP_PATH", "cg_xmas_setup.json")},
    ]


def _clean_token(raw: str) -> str:
    """Forgives copy-paste slips: stray quotes, spaces, 'Bearer ' or 'token ' in front."""
    t = (raw or "").strip().strip('"').strip("'").strip()
    for prefix in ("Bearer ", "bearer ", "token ", "Token "):
        if t.startswith(prefix):
            t = t[len(prefix):].strip()
    return t


def fetch_log(repo: str, path: str, branch: str, token_secret: str = "GITHUB_TOKEN") -> Tuple[Dict[str, Any], str]:
    """Tries the app's own token first, then the main GITHUB_TOKEN if that one is rejected."""
    tried = []
    result: Tuple[Dict[str, Any], str] = ({}, "GITHUB_TOKEN / GITHUB_REPO not set")
    for name in dict.fromkeys([token_secret, "GITHUB_TOKEN"]):
        token = _clean_token(_secret(name))
        if not token or token in tried:
            continue
        tried.append(token)
        result = _fetch_log(repo, path, branch, token)
        if result[1] not in ("token rejected (401)", "no_access"):
            return result
    return result


@st.cache_data(ttl=300, show_spinner=False)
def _fetch_log(repo: str, path: str, branch: str, token: str) -> Tuple[Dict[str, Any], str]:
    """(data, status). status: 'ok', 'missing' (file not created yet), 'no_access' (repo not visible to this token)
    or an error message. Cached 5 minutes."""
    if not (token and repo):
        return {}, "GITHUB_TOKEN / GITHUB_REPO not set"
    url = f"https://api.github.com/repos/{repo}/contents/{path}"
    headers = {"Authorization": f"Bearer {token}", "Accept": "application/vnd.github+json",
               "X-GitHub-Api-Version": "2022-11-28"}
    try:
        resp = requests.get(url, headers=headers, params={"ref": branch}, timeout=15)
        if resp.status_code == 404:
            # Is it the file that's missing, or can this token not see the repo at all?
            repo_resp = requests.get(f"https://api.github.com/repos/{repo}", headers=headers, timeout=15)
            return {}, ("missing" if repo_resp.status_code == 200 else "no_access")
        if resp.status_code != 200:
            return {}, {401: "token rejected (401)", 403: "no permission (403)"}.get(resp.status_code, f"error {resp.status_code}")
        payload = resp.json()
        if payload.get("encoding") == "none" or (not payload.get("content") and payload.get("size", 0) > 0):
            raw = requests.get(url, headers={**headers, "Accept": "application/vnd.github.raw+json"},
                               params={"ref": branch}, timeout=30)
            text = raw.content.decode("utf-8-sig") if raw.status_code == 200 else ""
        else:
            text = base64.b64decode(payload.get("content") or b"").decode("utf-8-sig")
        text = text.strip()
        if not text or text in ("[]", "null"):
            return {}, "ok"
        data = json.loads(text)
        return (data if isinstance(data, dict) else {}), "ok"
    except (requests.exceptions.RequestException, ValueError) as exc:
        return {}, f"couldn't read ({exc.__class__.__name__})"


def zoho_url(module: str, record_id: Any) -> str:
    rid = str(record_id or "").strip()
    if not rid.isdigit():
        return ""
    base = _secret("ZOHO_CRM_URL", "https://crm.zoho.eu").rstrip("/")
    org = _secret("ZOHO_ORG").strip("/")
    return f"{base}/crm/{org}/tab/{module}/{rid}" if org else f"{base}/crm/tab/{module}/{rid}"


def parse_when(value: Any) -> Optional[datetime]:
    try:
        d = datetime.fromisoformat(str(value or "").replace("Z", "+00:00"))
    except ValueError:
        return None
    return d.replace(tzinfo=UK) if d.tzinfo is None else d.astimezone(UK)


def is_email(rec: Dict[str, Any]) -> bool:
    """A real email (sent from Zoho or as a draft), not a call outcome or a 'handled, no email' tick."""
    status = str(rec.get("status") or "")
    if status.startswith("Called"):
        return False
    return bool(rec.get("to")) or rec.get("via") == "zoho"


def how_sent(rec: Dict[str, Any]) -> str:
    return "Sent from Zoho" if rec.get("via") == "zoho" else "Email draft / marked sent"


QUOTE_SURVEY = "Quote survey"


def lr_marks(logs: Dict[str, Dict[str, Any]]) -> Dict[str, str]:
    """Lead Revival's logs and the mark put in front of each email's detail ('💻 IT support · ')."""
    m = {"lr_sent": "", "lr_cctv": "📹 CCTV notice · ", "lr_bb": "🌐 Broadband offer · ",
         "lr_combo": "🛡 CCTV + broadband · ", "lr_nursery": "🧸 Nursery CCTV · ", "lr_it": "💻 IT support · ",
         **{f"lr_crm_{k}": f"{e} Call Scope × {n} · " for k, n, e in CALLSCOPE_CRMS}}
    for _k, _m in (logs.get("_lr_custom_marks") or {}).items():  # Campaigns made on Lead Revival's News radar
        m[_k] = _m
    return m


IT_CAMPAIGN = "IT support"


def campaign_label(app: str, detail: str = "", mark: Optional[str] = None) -> str:
    """Plain campaign name, no emoji: 'IT support', 'CCTV notice', 'Telecoms pitch', or the app for other apps."""
    if app != "Lead Revival":
        return app
    m = mark if mark is not None else (str(detail).split(" · ")[0] + " · " if " · " in str(detail)
                                       and not str(detail)[:1].isalnum() else "")
    if not m:
        return "Telecoms pitch"
    name = m.rstrip(" ·").strip()
    return name.split(" ", 1)[1].strip() if " " in name and not name[:1].isalnum() else name


def survey_links(logs: Dict[str, Dict[str, Any]]) -> Tuple[List[Dict[str, Any]], List[Dict[str, Any]]]:
    """Every survey sent (from Prospect Engine / Lead Revival logs) and every survey completed (survey app),
    matched up: by Zoho lead id first, then by email address. Each completed survey is credited to the app
    whose survey email went to that lead most recently before the form came in."""
    zoho_leads = logs.get("pe_zoho", {})
    sends: List[Dict[str, Any]] = []
    for log_key, app in (("pe_sent", "Prospect Engine"), ("lr_sent", "Lead Revival")):
        for key, r in logs.get(log_key, {}).items():
            if not isinstance(r, dict) or not r.get("survey_sent_at"):
                continue
            lid = str((zoho_leads.get(key) or {}).get("id") or "") if log_key == "pe_sent" else str(key)
            sends.append({"when": parse_when(r.get("survey_sent_at")), "app": app, "lead_id": lid,
                          "email": str(r.get("to") or "").strip().lower(), "firm": r.get("company_name") or key,
                          "contact": r.get("contact") or "", "sector": r.get("vertical") or "",
                          "by": r.get("survey_sent_by") or "",
                          "kind": "First contact" if r.get("survey_kind") == "first" else "Follow-up", "completed": None})
    done: List[Dict[str, Any]] = []
    for key, r in logs.get("sv_resp", {}).items():
        if not isinstance(r, dict):
            continue
        a = r.get("answers") or {}
        summary = " · ".join(x for x in (f"{a['users']} users" if a.get("users") else "",
                                         f"{a['sites']} sites" if (a.get("sites") or 1) > 1 else "",
                                         a.get("numbers") or "") if x)
        c = {"when": parse_when(r.get("submitted_at")), "app": r.get("app") or "",
             "lead_id": str(r.get("lead_id") or ""), "ids": {str(r.get("lead_id") or ""), str(r.get("link_lead_id") or "")} - {""},
             "email": str(r.get("email") or "").strip().lower(), "firm": r.get("company") or "",
             "contact": r.get("contact") or "", "summary": summary, "send": None}
        cands = [sd for sd in sends if sd["lead_id"] and sd["lead_id"] in c["ids"]] or \
                [sd for sd in sends if c["email"] and sd["email"] == c["email"]]
        before = [sd for sd in cands if sd["when"] and c["when"] and sd["when"] <= c["when"]] or cands
        if before:
            sd = max(before, key=lambda x: x["when"] or datetime.min.replace(tzinfo=UK))
            c["send"] = sd
            c["app"] = c["app"] or sd["app"]
            for other in cands:  # Every survey email to this lead counts as answered
                if not other["completed"] or (other["completed"]["when"] or c["when"]) < (c["when"] or other["completed"]["when"]):
                    other["completed"] = c
        done.append(c)
    return sends, done


def build_events(logs: Dict[str, Dict[str, Any]]) -> pd.DataFrame:
    rows: List[Dict[str, Any]] = []
    zoho_leads = logs.get("pe_zoho", {})

    # Prospect Engine: new leads created in Zoho
    for cn, r in zoho_leads.items():
        if not isinstance(r, dict) or r.get("status") != "created":
            continue
        rows.append({"When": parse_when(r.get("at")), "App": "Prospect Engine", "Activity": "Added to Zoho", "Sector": "",
                     "Firm": r.get("firm") or cn, "Contact": "", "Email": "", "Detail": "New lead created",
                     "By": r.get("by") or "", "How": "Zoho", "Zoho": zoho_url("Leads", r.get("id"))})

    # Prospect Engine: pitches emailed
    for cn, r in logs.get("pe_sent", {}).items():
        if not isinstance(r, dict) or not is_email(r):
            continue
        z = zoho_leads.get(cn) or {}
        link = zoho_url("Accounts" if z.get("status") == "customer" else "Leads", z.get("id"))
        rows.append({"When": parse_when(r.get("sent_at")), "App": "Prospect Engine", "Activity": "Emailed", "Sector": r.get("vertical") or "",
                     "Firm": r.get("company_name") or cn, "Contact": r.get("contact") or "", "Email": r.get("to") or "",
                     "Detail": r.get("subject") or r.get("vertical") or "", "By": r.get("sent_by") or "",
                     "How": how_sent(r), "Zoho": link})

    # Lead Revival: keyed by the Zoho lead id (pitches, plus the 📹 CCTV security notice campaign)
    _lr_mark = lr_marks(logs)
    for key, r in [(k_, dict(r_, _mark=_lr_mark[src_]) if isinstance(r_, dict) else r_)
                   for src_ in _lr_mark for k_, r_ in logs.get(src_, {}).items()]:
        if not isinstance(r, dict) or not is_email(r):
            continue
        rows.append({"When": parse_when(r.get("sent_at")), "App": "Lead Revival", "Activity": "Emailed", "Sector": r.get("vertical") or "",
                     "Firm": r.get("company_name") or key, "Contact": r.get("contact") or "", "Email": r.get("to") or "",
                     "Detail": (r.get("_mark") or "") + (r.get("subject") or ""), "By": r.get("sent_by") or "", "How": how_sent(r),
                     "Zoho": zoho_url("Leads", key)})

    # Customer Growth: upsell emails, keyed by the Zoho account id
    for key, r in logs.get("cg_sent", {}).items():
        if not isinstance(r, dict) or not (r.get("to") or r.get("via") == "zoho"):
            continue
        offers = ", ".join(r.get("offers") or [])
        rows.append({"When": parse_when(r.get("sent_at")), "App": "Customer Growth", "Activity": "Upsell email", "Sector": "",
                     "Firm": r.get("company_name") or key, "Contact": r.get("contact") or "", "Email": r.get("to") or "",
                     "Detail": (r.get("subject") or "") + (f" · {offers}" if offers else ""), "By": r.get("sent_by") or "",
                     "How": how_sent(r), "Zoho": zoho_url("Accounts", key)})

    # Customer Growth: monthly campaigns, keyed "m01|contact id"
    for key, r in logs.get("cg_camp", {}).items():
        if not isinstance(r, dict):
            continue
        cid = str(r.get("campaign") or key.split("|")[0])
        name = CAMPAIGN_NAMES.get(cid, cid)
        rows.append({"When": parse_when(r.get("sent_at")), "App": "Customer Growth", "Activity": "Campaign email", "Sector": "",
                     "Firm": r.get("account") or "", "Contact": r.get("contact") or "", "Email": r.get("to") or "",
                     "Detail": f"Campaign {cid[1:]}: {name}" if cid.startswith("m") else f"🎄 {name}", "By": r.get("sent_by") or "", "How": "Sent from Zoho",
                     "Zoho": zoho_url("Accounts", r.get("account_id"))})

    # Christmas opening hours: customers' replies (survey app) and the engineers' "set up" ticks (Customer Growth)
    for key, r in logs.get("xm_resp", {}).items():
        if not isinstance(r, dict):
            continue
        rows.append({"When": parse_when(r.get("submitted_at")), "App": "Customer Growth", "Activity": "Christmas hours replied",
                     "Sector": "", "Firm": r.get("company") or "", "Contact": r.get("contact") or "",
                     "Email": r.get("email") or "", "Detail": "🎄 " + (r.get("summary") or "")
                     + (f" · ticket #{r['ticket_number']}" if r.get("ticket_number") else ""),
                     "By": "Customer", "How": "Christmas form", "Zoho": zoho_url("Accounts", r.get("account_id"))})
    replies = logs.get("xm_resp", {})
    for aid, r in logs.get("xm_setup", {}).items():
        if not isinstance(r, dict) or not r.get("done"):
            continue
        rep_ = replies.get(aid) or {}
        rows.append({"When": parse_when(r.get("at")), "App": "Customer Growth", "Activity": "Christmas hours set up",
                     "Sector": "", "Firm": rep_.get("company") or "", "Contact": rep_.get("contact") or "",
                     "Email": rep_.get("email") or "", "Detail": "🎄 Set up on the phone system", "By": r.get("by") or "",
                     "How": "Customer Growth", "Zoho": zoho_url("Accounts", aid)})

    # MY PA: free 1-week trial and Christmas 3-month offer emails, keyed by the Zoho lead id
    for key, r in [kr for src_ in ("mp_sent", "mp_xmas") for kr in
                   [(k_, dict(r_, _xmas=src_ == "mp_xmas") if isinstance(r_, dict) else r_)
                    for k_, r_ in logs.get(src_, {}).items()]]:
        if not isinstance(r, dict) or not is_email(r):
            continue
        rows.append({"When": parse_when(r.get("sent_at")), "App": "MY PA", "Activity": "Trial offered", "Sector": r.get("vertical") or "",
                     "Firm": r.get("company_name") or key, "Contact": r.get("contact") or "", "Email": r.get("to") or "",
                     "Detail": ("🎄 Christmas offer · " if r.get("_xmas") else "") + (r.get("subject") or ""),
                     "By": r.get("sent_by") or "", "How": how_sent(r),
                     "Zoho": zoho_url("Leads", key)})

    # Quote surveys: sent from Prospect Engine / Lead Revival, completed in the survey app. Linked together here.
    sends, done = survey_links(logs)
    for sd in sends:
        c = sd.get("completed")
        status = f"✅ Completed {c['when'].strftime('%d %b')}" if c and c.get("when") else ("✅ Completed" if c else "Awaiting reply")
        rows.append({"When": sd["when"], "App": sd["app"], "Activity": "Survey sent", "Sector": sd["sector"],
                     "Firm": sd["firm"], "Contact": sd["contact"], "Email": sd["email"],
                     "Detail": f"{sd['kind']} · {status}", "By": sd["by"], "How": "Sent from Zoho",
                     "Zoho": zoho_url("Leads", sd["lead_id"])})
    for c in done:
        sd = c.get("send")
        src = f"sent {sd['when'].strftime('%d %b')} from {sd['app']}" if sd and sd.get("when") else \
            ("came via a forwarded or direct link" if not c["app"] else f"link from {c['app']}")
        rows.append({"When": c["when"], "App": c["app"] or QUOTE_SURVEY, "Activity": "Survey completed", "Sector": "",
                     "Firm": c["firm"], "Contact": c["contact"], "Email": c["email"],
                     "Detail": " · ".join(x for x in (c["summary"], src) if x), "By": "Customer", "How": "Quote survey",
                     "Zoho": zoho_url("Leads", c["lead_id"])})

    cols = ["When", "App", "Activity", "Sector", "Firm", "Contact", "Email", "Detail", "By", "How", "Zoho"]
    df = pd.DataFrame(rows, columns=cols)
    if not df.empty:
        df = df.sort_values("When", ascending=False, na_position="last").reset_index(drop=True)
    return df


# ==========================================
# Weekly summary (last 7 days): numbers, a one-page PDF and a copy-ready email text
# ==========================================
def week_stats(ev: pd.DataFrame, end: date, eng: Optional[pd.DataFrame] = None,
               clean: Optional[Dict[str, Any]] = None) -> Dict[str, Any]:
    """Highlights for the 7 days ending `end` (inclusive), compared with the 7 days before. No firm names.
    `eng` (opens/clicks/bounces from Zoho) adds engagement rates when that week has been checked."""
    start, prev_start = end - timedelta(days=6), end - timedelta(days=13)
    d = ev[ev["When"].notna()].copy()
    d["Day"] = d["When"].apply(lambda x: x.date())
    cur = d[(d["Day"] >= start) & (d["Day"] <= end)]
    prev = d[(d["Day"] >= prev_start) & (d["Day"] < start)]
    em_cur, em_prev = cur[cur["Activity"].isin(EMAIL_ACTS)], prev[prev["Activity"].isin(EMAIL_ACTS)]
    em_all = ev[ev["Activity"].isin(EMAIL_ACTS)]
    per_app = []
    for app in APPS:
        per_app.append({
            "app": app,
            "week": int((em_cur["App"] == app).sum()),
            "prev": int((em_prev["App"] == app).sum()),
            "all": int((em_all["App"] == app).sum()),
        })
    days = [start + timedelta(days=i) for i in range(7)]
    daily = {day: {app: int(((em_cur["Day"] == day) & (em_cur["App"] == app)).sum()) for app in APPS} for day in days}
    busiest = max(days, key=lambda x: sum(daily[x].values())) if len(em_cur) else None
    sectors = (em_cur[em_cur["Sector"].astype(bool)]["Sector"].value_counts().head(4)
               if "Sector" in em_cur else pd.Series(dtype=int))
    camps = em_cur[em_cur["Activity"] == "Campaign email"]["Detail"].value_counts().head(3)
    return {
        "start": start, "end": end,
        "emails": len(em_cur), "emails_prev": len(em_prev), "emails_all": len(em_all),
        "leads": int((cur["Activity"] == "Added to Zoho").sum()),
        "leads_prev": int((prev["Activity"] == "Added to Zoho").sum()),
        "leads_all": int((ev["Activity"] == "Added to Zoho").sum()),
        "via_zoho": int((em_cur["How"] == "Sent from Zoho").sum()),
        "trials": int((em_cur["Activity"] == "Trial offered").sum()),
        "cctv_notices": int(((em_cur["App"] == "Lead Revival")
                             & em_cur["Detail"].astype(str).str.startswith("📹")).sum()),
        "bb_offers": int(((em_cur["App"] == "Lead Revival")
                          & em_cur["Detail"].astype(str).str.startswith("🌐")).sum()),
        "nursery_sends": int(((em_cur["App"] == "Lead Revival")
                              & em_cur["Detail"].astype(str).str.startswith("🧸")).sum()),
        "combo_sends": int(((em_cur["App"] == "Lead Revival")
                            & em_cur["Detail"].astype(str).str.startswith("🛡")).sum()),
        "xmas_offers": int(((em_cur["Activity"] == "Trial offered")
                            & em_cur["Detail"].astype(str).str.startswith("🎄")).sum()),
        "per_app": per_app, "daily": daily, "busiest": busiest,
        "busiest_n": sum(daily[busiest].values()) if busiest else 0,
        "sectors": [(k, int(v)) for k, v in sectors.items()],
        "campaigns": [(k, int(v)) for k, v in camps.items()],
        "active_days": sum(1 for x in days if sum(daily[x].values())),
        "eng": _week_eng(eng, start, end),
        "eng_detail": _week_eng_detail(eng, start, end),
        "survey": _week_survey(ev, d, start, end, prev_start, days),
        "xmas": _week_xmas(ev, cur),
        **_week_campaigns(em_cur, em_prev, em_all, days, eng, start, end),
        "clean": _week_clean(clean, start, end),
    }


IT_COL = "#38D6F5"  # The IT support pitch in the PDF's charts (cyan, like the page accents)


def _week_campaigns(em_cur: pd.DataFrame, em_prev: pd.DataFrame, em_all: pd.DataFrame, days: List[date],
                    eng: Optional[pd.DataFrame], start: date, end: date) -> Dict[str, Any]:
    """Per campaign (Lead Revival's campaigns, other apps as one line each), with the IT support pitch up front."""
    def lab(df: pd.DataFrame) -> pd.Series:
        if df.empty:
            return pd.Series(dtype=str)
        return df.apply(lambda r: campaign_label(r["App"], str(r.get("Detail") or "")), axis=1)

    c_cur, c_prev, c_all = lab(em_cur), lab(em_prev), lab(em_all)
    wk_eng = None
    if eng is not None and not eng.empty and "Campaign" in eng:
        _d = eng["Sent"].apply(lambda x: x.date())
        wk_eng = eng[(_d >= start) & (_d <= end)]
    names = list(dict.fromkeys(list(c_cur.value_counts().index) + list(c_all.value_counts().index)))
    rows = []
    for nm in names:
        wk = int((c_cur == nm).sum()) if len(c_cur) else 0
        if not wk:
            continue
        r = eng_rates(wk_eng[wk_eng["Campaign"] == nm]) if wk_eng is not None else None
        rows.append({"name": nm, "week": wk, "prev": int((c_prev == nm).sum()) if len(c_prev) else 0,
                     "all": int((c_all == nm).sum()) if len(c_all) else 0,
                     "eng": r if r and r["sent"] else None})
    rows.sort(key=lambda r: (r["name"] != IT_CAMPAIGN, -r["week"]))
    it_all = int((c_all == IT_CAMPAIGN).sum()) if len(c_all) else 0
    it_eng, it_hot = None, 0
    if wk_eng is not None:
        it_rows = wk_eng[wk_eng["Campaign"] == IT_CAMPAIGN]
        it_eng = eng_rates(it_rows) if len(it_rows) else None
        seen = it_rows["Last seen"].apply(lambda x: x.date() if x is not None and not pd.isna(x) else None)
        it_hot = int(it_rows[seen.apply(lambda x: bool(x) and start <= x <= end) & ~it_rows["Bounced"]]["Record"].nunique())
    cur_days = em_cur["Day"] if "Day" in em_cur else pd.Series(dtype=object)
    series = [(IT_CAMPAIGN, IT_COL)] + [(a if a != "Lead Revival" else "Other Lead Revival", APPS[a]) for a in APPS]
    daily2 = {}
    for day in days:
        on = cur_days == day
        dd = {IT_CAMPAIGN: int((on & (c_cur == IT_CAMPAIGN)).sum()) if len(c_cur) else 0}
        for a in APPS:
            n = int((on & (em_cur["App"] == a)).sum()) if len(em_cur) else 0
            if a == "Lead Revival":
                n -= dd[IT_CAMPAIGN]
            dd[a if a != "Lead Revival" else "Other Lead Revival"] = n
        daily2[day] = dd
    return {"camp_rows": rows, "series": series, "daily2": daily2,
            "it": {"week": int((c_cur == IT_CAMPAIGN).sum()) if len(c_cur) else 0,
                   "prev": int((c_prev == IT_CAMPAIGN).sum()) if len(c_prev) else 0,
                   "all": it_all, "eng": it_eng, "hot": it_hot}}


def _week_clean(clean: Optional[Dict[str, Any]], start: date, end: date) -> Optional[Dict[str, Any]]:
    """The Clean-up page's work: opt-outs honoured, emails updated, dead addresses stopped (one per lead and action)."""
    if not clean:
        return None
    seen_w, seen_a = set(), set()
    out = {"optout": 0, "updated": 0, "stopped": 0, "optout_all": 0, "updated_all": 0, "stopped_all": 0}
    for h in (clean.get("handled") or {}).values():
        if not isinstance(h, dict):
            continue
        act = h.get("action")
        bucket = {"Do not contact": "optout", "Update email": "updated", "Do not email": "stopped"}.get(act)
        if not bucket:
            continue
        k = (h.get("record"), act)
        when = parse_when(h.get("at"))
        if k not in seen_a:
            seen_a.add(k)
            out[bucket + "_all"] += 1
        if when and start <= when.date() <= end and k not in seen_w:
            seen_w.add(k)
            out[bucket] += 1
    out["total"] = out["optout"] + out["updated"] + out["stopped"]
    out["total_all"] = out["optout_all"] + out["updated_all"] + out["stopped_all"]
    out["pending"] = st.session_state.get("clean_pending")
    return out


def _week_xmas(ev: pd.DataFrame, cur: pd.DataFrame) -> Optional[Dict[str, int]]:
    """Christmas opening hours: emails sent, replies and set-ups, this week and all time."""
    def n(df: pd.DataFrame, act: str, detail: Optional[str] = None) -> int:
        m = df["Activity"] == act
        if detail:
            m &= df["Detail"] == detail
        return int(m.sum())
    sent_all = n(ev, "Campaign email", "🎄 Christmas opening hours")
    rep_all = n(ev, "Christmas hours replied")
    if not (sent_all or rep_all):
        return None
    return {"sent": n(cur, "Campaign email", "🎄 Christmas opening hours"), "sent_all": sent_all,
            "replied": n(cur, "Christmas hours replied"), "replied_all": rep_all,
            "setup": n(cur, "Christmas hours set up"), "setup_all": n(ev, "Christmas hours set up"),
            "todo": max(0, rep_all - int(((ev["Activity"] == "Christmas hours replied")
                                          & ev["Detail"].str.contains("Open as normal", regex=False)).sum())
                        - n(ev, "Christmas hours set up"))}


def _week_survey(ev: pd.DataFrame, d: pd.DataFrame, start: date, end: date, prev_start: date,
                 days: List[date]) -> Optional[Dict[str, Any]]:
    """Quote survey numbers for the week: sent, completed, completion rate, per day and per app."""
    s_all = ev[ev["Activity"] == "Survey sent"]
    c_all = ev[ev["Activity"] == "Survey completed"]
    if s_all.empty and c_all.empty:
        return None
    cur = d[(d["Day"] >= start) & (d["Day"] <= end)]
    prev = d[(d["Day"] >= prev_start) & (d["Day"] < start)]
    s_cur, c_cur = cur[cur["Activity"] == "Survey sent"], cur[cur["Activity"] == "Survey completed"]
    s_prev, c_prev = prev[prev["Activity"] == "Survey sent"], prev[prev["Activity"] == "Survey completed"]
    answered = int(s_all["Detail"].str.contains("Completed", regex=False).sum())
    answered_cur = int(s_cur["Detail"].str.contains("Completed", regex=False).sum())
    apps = [a for a in ("Prospect Engine", "Lead Revival", QUOTE_SURVEY)
            if (s_all["App"] == a).any() or (c_all["App"] == a).any()]
    return {
        "sent": len(s_cur), "sent_prev": len(s_prev), "sent_all": len(s_all),
        "done": len(c_cur), "done_prev": len(c_prev), "done_all": len(c_all),
        "answered_all": answered, "awaiting_all": len(s_all) - answered,
        "rate_all": answered / len(s_all) if len(s_all) else None,
        "rate_cur": answered_cur / len(s_cur) if len(s_cur) else None,
        "followups": int(s_cur["Detail"].str.startswith("Follow-up").sum()),
        "daily": {day: {"Sent": int((s_cur["Day"] == day).sum()), "Completed": int((c_cur["Day"] == day).sum())}
                  for day in days},
        "by_app": [(a, int((s_cur["App"] == a).sum()), int((c_cur["App"] == a).sum()),
                    int((s_all["App"] == a).sum()), int((c_all["App"] == a).sum())) for a in apps],
    }


def _week_eng(eng: Optional[pd.DataFrame], start: date, end: date) -> Optional[Dict[str, Any]]:
    d = _week_eng_detail(eng, start, end)
    return d["cur"] if d else None


def _week_eng_detail(eng: Optional[pd.DataFrame], start: date, end: date) -> Optional[Dict[str, Any]]:
    """Engagement for one week (by send day): rates, last week's rates, by app and brand, opens/clicks per day."""
    if eng is None or eng.empty or start < datetime.now(UK).date() - timedelta(days=ENG_DAYS - 1):
        return None
    days = eng["Sent"].apply(lambda x: x.date())
    wk = eng[(days >= start) & (days <= end)]
    cur = eng_rates(wk)
    if not cur["sent"]:
        return None
    p0 = start - timedelta(days=7)
    prev = eng_rates(eng[(days >= p0) & (days < start)]) if p0 >= datetime.now(UK).date() - timedelta(days=ENG_DAYS - 1) else None
    per_app = [(a, eng_rates(wk[wk["App"] == a])) for a in APPS]
    per_brand = [(b, eng_rates(wk[wk["Brand"] == b])) for b in sorted(wk["Brand"].dropna().unique(), key=str.lower)]
    daily = {start + timedelta(days=i): {"Opened": 0, "Clicked": 0} for i in range(7)}
    for _, r in eng.iterrows():
        for col, key in (("First open", "Opened"), ("Last click", "Clicked")):
            t = r[col]
            if t is not None and not pd.isna(t) and t.date() in daily:
                daily[t.date()][key] += 1
    seen = eng["Last seen"].apply(lambda x: x.date() if x is not None and not pd.isna(x) else None)
    hot = eng[seen.apply(lambda x: bool(x) and start <= x <= end) & ~eng["Bounced"]]["Record"].nunique()
    return {"cur": cur, "prev": prev, "per_app": [(a, r) for a, r in per_app if r["sent"]],
            "per_brand": [(b, r) for b, r in per_brand if r["sent"]], "daily": daily, "hot": int(hot),
            "bounces": cur["bounced"]}


def eng_sentence(r: Dict[str, Any]) -> str:
    return (f"Of {r['sent']:,} emails sent from Zoho, {pct(r['open_rate'])} were opened and {pct(r['click_rate'])} clicked;"
            f" {r['bounced']:,} bounced ({pct(r['bounce_rate'])}).")


def _change(now_v: int, before: int) -> str:
    if before == 0:
        return "new this week" if now_v else "no change"
    pct = round((now_v - before) / before * 100)
    return f"{'+' if pct >= 0 else ''}{pct}% vs previous week"


def _rng(ws: Dict[str, Any]) -> str:
    return f"{ws['start'].strftime('%a %d %b')} - {ws['end'].strftime('%a %d %b %Y')}"


def weekly_text(ws: Dict[str, Any]) -> str:
    lines = [f"Sales automation: weekly summary ({_rng(ws)})", ""]
    lines.append(f"- {ws['emails']:,} emails sent across the suite ({_change(ws['emails'], ws['emails_prev'])})")
    it = ws.get("it") or {}
    if it.get("week"):
        ie = it.get("eng")
        lines.append(f"- IT support pitch: {it['week']:,} businesses emailed ({it['all']:,} in total)"
                     + (f"; {pct(ie['open_rate'])} opened, {pct(ie['click_rate'])} clicked, {it['hot']:,} hot leads to call"
                        if ie and ie["sent"] else ""))
    cl = ws.get("clean")
    if cl and cl["total"]:
        lines.append(f"- Data clean-up: {cl['optout']:,} opt-outs honoured, {cl['updated']:,} email addresses updated"
                     f" from replies, {cl['stopped']:,} dead addresses stopped (all made in Zoho)")
    if ws["leads"]:
        lines.append(f"- {ws['leads']:,} new leads added to Zoho by Prospect Engine ({_change(ws['leads'], ws['leads_prev'])})")
    if ws["emails"]:
        lines.append(f"- {round(ws['via_zoho'] / ws['emails'] * 100)}% sent straight from Zoho, so every one is logged on the record")
    if ws["busiest"]:
        lines.append(f"- Busiest day: {ws['busiest'].strftime('%A')} with {ws['busiest_n']:,} emails")
    if ws.get("eng"):
        lines.append("- " + eng_sentence(ws["eng"]))
    lines += ["", "By app (this week / previous week / all time):"]
    for a in ws["per_app"]:
        lines.append(f"- {a['app']}: {a['week']:,} / {a['prev']:,} / {a['all']:,}")
    if ws["sectors"]:
        lines += ["", "Top sectors pitched: " + ", ".join(f"{k} ({v})" for k, v in ws["sectors"])]
    if ws["campaigns"]:
        lines.append("Customer campaigns sent: " + ", ".join(f"{k} ({v})" for k, v in ws["campaigns"]))
    xm = ws.get("xmas")
    if xm:
        lines += ["", "Christmas opening hours:",
                  f"- {xm['sent']:,} Christmas emails sent this week ({xm['sent_all']:,} in total)",
                  f"- {xm['replied']:,} customers replied this week ({xm['replied_all']:,} in total)",
                  f"- {xm['setup']:,} set up on the phone system this week ({xm['setup_all']:,} in total);"
                  f" {xm['todo']:,} still to set up"]
    if ws.get("camp_rows"):
        lines += ["", "Campaigns this week: " + ", ".join(f"{r['name']} ({r['week']:,})" for r in ws["camp_rows"])]
    sv = ws.get("survey")
    if sv and (sv["sent"] or sv["done"]):
        lines += ["", "Quote surveys:"]
        lines.append(f"- {sv['sent']:,} survey emails sent this week ({_change(sv['sent'], sv['sent_prev'])})")
        lines.append(f"- {sv['done']:,} surveys completed by customers this week ({_change(sv['done'], sv['done_prev'])})")
        if sv["rate_all"] is not None:
            lines.append(f"- {round(sv['rate_all'] * 100)}% of all surveys sent have been completed"
                         f" ({sv['answered_all']:,} of {sv['sent_all']:,}); {sv['awaiting_all']:,} awaiting a reply")
    lines += ["", f"All time: {ws['emails_all']:,} emails sent and {ws['leads_all']:,} new leads added to Zoho."]
    return "\n".join(lines)


def _pdf_txt(t: str) -> str:
    rep = {"–": "-", "—": "-", "‘": "'", "’": "'", "“": '"', "”": '"', "…": "...",
           "·": "-", "→": "->"}
    for k, v in rep.items():
        t = t.replace(k, v)
    return t.encode("latin-1", "replace").decode("latin-1")


def _rgb(hex_: str) -> Tuple[int, int, int]:
    h = hex_.lstrip("#")
    return int(h[0:2], 16), int(h[2:4], 16), int(h[4:6], 16)


# Inter (400, 600, 800), cut down to the characters the PDF uses, so the summary matches the page's typeface
_INTER_B64 = {
    400: (
        "AAEAAAAPAIAAAwBwR0RFRgIMAhUAADDwAAAAQEdQT1OpNICgAAAxMAAAIqhHU1VCN/w2UwAAU9gAAAC2T1MvMnEZFSUAAAF4AAAAYFNUQVRWpE"
        "HxAABUkAAAAF5jbWFwkjST7AAABCgAAAEaZ2FzcAAAABAAADDoAAAACGdseWa62tHyAAAGcAAAKDxoZWFkMGVA3wAAAPwAAAA2aGhlYQ+pDLsA"
        "AAE0AAAAJGhtdHiJPFBoAAAB2AAAAlBsb2NhSqE/eAAABUQAAAEqbWF4cACgAJwAAAFYAAAAIG5hbWU0qFRDAAAurAAAAhpwb3N0/qcAjAAAMM"
        "gAAAAgAAEAAAAEAEKVKrbaXw889QADCAAAAAAA4naHkAAAAADm7m5D/+b+IAgAB7IAAAADAAIAAAAAAAAAAQAAB8D+EgAACAD/5v4VCAAIAAAA"
        "AAAAAAAAAAAAAAAAAJQAAQAAAJQAWgAFAEAAAwABAAAAAAAAAAAAAAAAAAMAAQAEBSoBkAAFAAAFMwTNAAAAmgUzBM0AAALNAIwCnwAAAgAFAw"
        "AAAAIABIAAAAMAAAAiAAAAAAAAAABSU01TAMAAICGTB8D+EgAACN0ClAAAAAEAAAAABF4F0gAAACAADAVAAUgFhQA0BTwAtAXYAHoFxgC0BM8A"
        "tAS5ALQF+AB6BfIAtAImALQEkQBkBWAAtASGALQHOgC0BgcAtAYeAHoFHAC0Bh4AegUmALQFIgB0BSoAYgX0ALQFhQA0B+IANAV1ADkFbgA0BQ"
        "gAegR+AFoE5gCeBJIAaATmAGgEqgBoAvYAFAToAGgEuwCeAfAAfAHwAJ4B8P/mAfD/5gRkAJ4B8ACeBwIAngS6AJ4EzABoBOYAngTmAGgDAwCe"
        "BDkAbAKeABQEuwCeBH8ANgaMAEYEXgBBBH8ANgRrAH4FIgB0BOMAbgVVADQFDAB6A0EAYAThAJoE8QB9BSsAeAS/AIAE9gB6BIcAYgTzAHoE9g"
        "B6BTAAjgUwAOEFMAC9BTAAlgUwAHkFMACyBTAAlwUwALYFMACYBTAAlwImAGwCJgCQAiYAkAImAGwDIAD/AyAAcAMgAFIDIABwAyABIgMgAHAF"
        "MAFOBTAAvwUwAL4FMADUBTAAtAUwAMMFMADDBTAAvwUwAJcFMAEGAiYAAAUnAGgCTQCgBBcAUgLrANoC6wBgAusA4gLrAHsDaQCQA2kAewe6AH"
        "oFEQAiAuIALgKpAQYC4gAuA64AkAQAAAAIAAAABIABAAIWAKACFgCgAmYA0gO6ANIDhgCgA4YAoAJOAIACTgCgBuoAoAJOAKACagCAAk4AoAVL"
        "AK4FSwDtBUsA4gVLAMMFSwDSBUsA0gVLAM4FSwCmA6YAAAPFAFIEAgByA6UAggfbAOYClQCWAAAAlgJAAAAGrADKBqwAygAAAHoAAAACAAAAAw"
        "AAABQAAwABAAAAFAAEAQYAAAAsACAABAAMAC8AOQBAAFoAYABpAHoAfgCjALEAtwDXAPcgFCAZIB0gIiAmIKwhkSGT//8AAAAgADAAOgBBAFsA"
        "YQBqAHsAowCwALcA1wD3IBMgGCAcICIgJiCsIZEhk///AAAACgAA/8AAAP+6/7wAAP+VAAD/yf+u/4/gX+Bd4F3gUuBX343fAN7/AAEALAAAAE"
        "gAAABSAAAAAABYAAAAXAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAACQAGQAeABtADcAjQBjAHcAZgBnAIsAhAB7AHEAfABuAH4AfwCBAIMAggBl"
        "AGwAaABwAGkAigCJAI4AagBvAGsAiACMAIcAAAAAAAAAKABlAJ8AyADfAPQBMwFKAVgBdQGaAakB+AIrAmMCiQLNAv8DSQNbA4ADoQPpBCUESQ"
        "R1BMcFAgU7BXYFtQXcBioGUAZbBmcGfwaKBqYGtAbzBxkHTQeJB8UH5QgnCE0IcgiSCNcJCgk8CVQJvwoDClgKjgqiCtMLHQs8C3cLwwvWDDIM"
        "fwy1DM0M1QzdDOUM7Qz1DP0NBQ0NDRYNHg0qDTcNPw1HDYoNyQ3RDdkN4g3qDfIN+g4CDgoOEg4aDiIOKw4rDpwOug7+DyAPQg9UD2YPqQ/oEG"
        "sQpBC0EMIQ0RDeEOsQ+BEVESMRMRE/EUsRVxFjEWwRghGSEZ4RqxG0EckR4BH0EgwSLhJcEnsSqBK0EskS8hMkE4cTjxOeE54T0xQIFB4AAAAC"
        "ADQAAAVRBdIABwASAAAzATMBIwMhAwEDJicmJwYHBgcDNAId3AIkyJX9mpACu2wdJiAsKyAoGmkF0vouAaD+YAJGAS5Se2WUlmd9TP7SAAMAtA"
        "AABMgF0gATAB0AJwAAMxEhMhYWFRQGBgcVHgIVFAYGIyUhMjY1NCYmIyE1ITI2NjU0JiMhtAIQnMtjRG9BRotdZ9yw/p0BXq6TTItg/pgBSFCC"
        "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"
        "AAAQDK/+gF4gXSAB0AAAkCNxcWFhcWFyYnJiY1ETMRFAYHBgc2Nz4CNzcF4v10/XR00jNxNB4ZBgUICaYJBwUHDhAlU1Mm0gJ0/XQCjHTTM4NB"
        "JSEgISlTKQQU++wpUykgIRMULmRdJ9MAAAEAegUVAXUGAwALAAATIiY1NDYzMhYVFAb3M0pKMzRKSgUVRjEyRUUyMUYAAAAMAJYAAwABBAkAAA"
        "CQAAAAAwABBAkAAQAKAJAAAwABBAkAAgAOAJoAAwABBAkAAwAwAKgAAwABBAkABAAaANgAAwABBAkABQA2APIAAwABBAkABgAaASgAAwABBAkB"
        "AQAMAUIAAwABBAkBOAAYAU4AAwABBAkBOQAIAWYAAwABBAkBQAAMAW4AAwABBAkBQQAKAXoAQwBvAHAAeQByAGkAZwBoAHQAIAAyADAAMQA2AC"
        "AAVABoAGUAIABJAG4AdABlAHIAIABQAHIAbwBqAGUAYwB0ACAAQQB1AHQAaABvAHIAcwAgACgAaAB0AHQAcABzADoALwAvAGcAaQB0AGgAdQBi"
        "AC4AYwBvAG0ALwByAHMAbQBzAC8AaQBuAHQAZQByACkASQBuAHQAZQByAFIAZQBnAHUAbABhAHIANAAuADAAMAAxADsAUgBTAE0AUwA7AEkAbg"
        "B0AGUAcgAtAFIAZQBnAHUAbABhAHIASQBuAHQAZQByACAAUgBlAGcAdQBsAGEAcgBWAGUAcgBzAGkAbwBuACAANAAuADAAMAAxADsAZwBpAHQA"
        "LQA2ADYANgA0ADcAYwAwAGIAYgBJAG4AdABlAHIALQBSAGUAZwB1AGwAYQByAFcAZQBpAGcAaAB0AE8AcAB0AGkAYwBhAGwAIABTAGkAegBlAD"
        "EANABwAHQASQB0AGEAbABpAGMAUgBvAG0AYQBuAAAAAwAAAAAAAP6kAIwAAAAAAAAAAAAAAAAAAAAAAAAAAAABAAH//wAPAAEAAAAMAAAAAAAA"
        "AAIACAABACMAAQAnADcAAQA6ADoAAQA8AD0AAQBEAEQAAQBGAEcAAQBWAFcAAQBoAGkAAQABAAAACgA8AF4ABERGTFQAGmN5cmwAJmdyZWsAJm"
        "xhdG4AJgAEAAAAAP//AAEAAQAEAAAAAP//AAEAAAACa2VybgAOa2VybgAWAAAAAgABAAAAAAAEAAEAAAABAAAAAgAGACoACQAIAAMADAAUABwA"
        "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"
        "AAEANwBWABMAAAAAAA4AEAAXABEADwAAAA4AFQAUAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAA"
        "AAAAAAAAAAAAAAAAAAAAAADQAAAAwAAAAMAAAADAAGAAAAFgADABIAAQAAAAAABAAKAAgACQAJAAoACAAHAAcABwAFAAUAAQAAAAAAAgABAAQA"
        "AQACAAEAAAALAAsACwABAEQABAAAAB0AvgC+AIIA2gCQAJoAvgCwAL4AxADaAOAA9gEAAQoBIAEqATABNgE8AUwBRgFMAVoBeAGGAZQBrgG0AA"
        "EAHQADAAQABgAKAAsADAAPABAAEQAUABUAFgAXABgAGQAaACAAJwAwADEAMgAzADUAYwBwAIAAggCFAIkAAwB8/7sAff9SAIn/uwACAID/owCB"
        "/3UABQBx/5gAgP+AAIj/rwCL/68AjP+jAAMAY/+7AHz/uwB9/zsAAQCJ/68ABQBj/7sAbv+YAH3/UgCB/14Aif+MAAEAif+YAAUAY/+YAGz/uw"
        "CA/68Agf9pAIn/XgACAGP/mACB/2kAAgCA/6MAgf+MAAUAY/+AAH3/OwCA/5gAgf8vAIX/owACAID/uwCB/4AAAQCJ/+MAAQCB/1IAAQCB/8YA"
        "AgCB/68Aif+7AAEAY/+7AAMAff9pAIH/uwCJ/14ABwAU/4wAFv+AABf/rwAZ/2kAMv+7ADP/uwA1/7sAAwAU/68AMv+YADX/mAADABb/rwAY/6"
        "MAGf+YAAYAFP9eABb/aQAX/2kAGP+MABn/RgAa/4AAAQAU/4wACgAD/68AB/+vAA//rwAR/68AFP+MABX/rwAW/14AJgDFADL/XgA1/14AAQAw"
        "AAQAAAATAFoAcgByAHIAcgBgAGYAbAByAHIAcgByAHgAfgCEAI4AlACaAKAAAQATAAEACAAJAA0ADgAUABcAGAAeACMAJgAoAC4APwBwAIAAgg"
        "CIAIkAAQCBAAAAAQCA/14AAQCA/7sAAQCI/7oAAQCJAAAAAQCB/68AAQAwAAAAAgAW/5wAF/+MAAEAFP9eAAEAAQAAAAEAGP+6ABUAAgBFAAQA"
        "RQAFAEUABgBFAAgARQAJAEUACwBFAAwARQANAEUADgBFABAARQASAEUAHABFACIARQAjAEUAJwBFACgARQApAEUAKgBFACwARQAuAEUAAhUeAA"
        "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"
        "AAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAP+AAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAA/+IAAAAAAAAAAAAAAAAAAAAAAAAA"
        "AP+7AAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAD/4gAAAA"
        "AAAAAA//YAAAAAAAAAAP/PAAAAAAAAAAAAAAAAAAAAAAAAAAAAAP/eAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAD/3gAA"
        "AAAAAAAAAAAAAP+vAAD/uwAAAAAAAP+7AAD/rwAAAAAAAP8jACD/u//sAAAAAP+7AAAAAAAAAAAAAAAA/4AAAP+7AAAAAAAAAAAAAAAAAAAAAA"
        "AAAAAAAAAAAAAAAAAA/+wAAAAAAAAAAAAA/9IAAAAAAAAAAAAAAAAAAAAAAAAAAP+M/6MAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAA"
        "AAAAAAAAAAAAAAAAAAAAAAAAAAAA/6MAAAAAAAAAAAAAAAAAAAAAAAD/xgAA/7oAAAAA/4wAAAAAAAAAAAAA/6//ugAA/5j/7AAAAAD/owAAAA"
        "AAAAAAAAAAAAAAAAD/ugAAAAAAAAAAAAAAAAAAAAAAAAAA/7r/rwAA/9gAAP/s/9gAAAAAAAAAAAAAAAAAAP/YAAAAAAAAAAAAAAAAAAAAAAAA"
        "AAAAAAAA//UAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAP/GAAD/0g"
        "AAAAAAAP91AAD/u/87/1IAAAAAAAAAAAAA/7sAAAAAAAD/dQAAAAAAAAAA/8YAAAAAAAD/sP9G/1L+9QAAAAAAAAAAAAD/owAA/3UAAAAAAAAA"
        "AAAAAAAAAAAAAAD/uwAAAAAAAAAAAAAAAP+j/7sAAAAAAAAAAP+jAAAAAAAAAAAAAP+vAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAA"
        "AAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAD/mAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAA"
        "AAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAA/9IAAAAAAAAAAAAAAAD/0v/DAAAAAAAAAAD/9QAAAAAAAAAAAAD/0g"
        "AAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAA/9IAAAAAAAAAAAAAAAAAAAAA/7sAAAAAAAAAAAAAAAAAAAAAAAD/rwAAAAAA"
        "AAAAAAAAAAAAAAAAAAAAAAAAAAAAAAD/uwAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAP/EAAAAAP+7/7r/4AAAAA"
        "AAAP/SABQAAP/GAAAAAAAAAAAAAP/SAAAAAAAAAAAAAAAAAB4AAAAA/4z/gP+wAAAAAAAAAAAAAAAAAAAAAP+AAAAAAAAAAAAAAAAA/8YAAAAA"
        "/9IAAAAAAAAAKAAAAAAAAAAAAAAAAP+A/9IAAP+7AAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAACgAAAAAAAAAAAAAAAAAAAAAAAAAAA"
        "AAAAAAAAAAAAAAAAAAAAD/2wAAAAD/dQAAAAAAAAAAAAAAAAAA/5gAAAAAAAAAAAAAAAAAAP+7AAAAAAAAAAAAAAAAAAAAAP9p/4wAAAAAAAAA"
        "AAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAP+Y/7oAAP+MAAD/mAAAAAAAAP+7AAAAAP+YAAD/gAAAAAAAAAAAAAAAAAAAAAAAAP+YAA"
        "AAMgAA/zv/gAAAAAAAAAAAAAAAAAAAAAAAAP+7AAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAHgAAAAAAAAAKAAAAAAAAAAAAAAAAAAAAAAAA"
        "AAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAD/mAAA/7v/dAAA/5gAAAAAAAD/ow"
        "AAAAD/mAAA/4AAAAAAAAD/rwAAAAAAAAAeAAD/gAAAAAD/u/87/zsAAAAAAAAAAAAAAAAAAAAA/+z/uwAAAAAAHgAAAAAAAP+cAAAAAP/1AAAA"
        "AP9pAAAAAAAAAAAAAAAAAAAAAP+jAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAA/6//OwAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAA"
        "AAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAP+7AAAAAAAAAAAAAAAAAAAAAAAAAAD/gAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAA"
        "AAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAA/6YAAAAAAAAAAAAAAAAAAP+7/7sAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAA"
        "AAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAD/ugAe/9gAAAAA/9j/dQAA/2n/UgAAAAsAAAAAAAAAAAAAAAAA"
        "AAAA/3QAAAAA/3X/jAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAA/6//xAAA/0YAAP/O/7sAAP+7AAAAAAAAAA"
        "AAAAAAAAAAAAAAAAAAAP+7AAAAAAAAAAAAAAAAAAD/r/91AAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAD/gP/V/4z+6AAd"
        "/4z/rwAAAB3/YwAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAA/wAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAA"
        "AAAAAAAP/iAAAAAP9eAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAD+rwAAAAAAAAAAAAAAAAAAAAAA"
        "AAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAA/7oAAAAAAAAAAAAAAAD/u//DAAAAAAAAAAD/ugAAAAAAAAAAAAD/uwAAAAAAAAAAAAAAAAAAAA"
        "AAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAD/sAAAAAD/OwAAAAAAAAAAAAD/2AAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAA"
        "AAAAAAAAAAAAAAAA/tIAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAD/6f9eAAAAAAAAAAAAAAAAAAAAAAAAAAAAAA"
        "AAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAD/OwAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAA/+kAAAAAAAAAAAAAAAAA"
        "AAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAADoAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAA"
        "AAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAA"
        "AAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAA/9gAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAA"
        "AAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAA/4AAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAA"
        "AAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAeAAAAAAAAAAAAAP+7AAAAAAAAAAAAAP+6AA"
        "AAAAAAAAAAAP/sAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAA"
        "AAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAA"
        "AAAAAAAAAAAAAAAAAAAAAAAP/2AAAAAAAAAAD/7AAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAA"
        "AAAAAAAAAAAAAAD/mP+YAAD/IwAA/6MAAAAAAAD/rwAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAA/zsAAAAAAAAAAAAAAA"
        "AAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAP/OAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAA"
        "AAD/gAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAgAKAAEAIwAAACYANwAjADoAOwA1AD0APgA3AEEAQwA5AGUAbAA8AG4AcQ"
        "BEAHQAgABIAIMAiABVAIoAjABbAAEAAQCMAAUAEgAYAAQABwAoABwAAAAAAAgAFQAZAAAAAAAEACQABAAUABEADQAIACMAIQAXAAwAHQACAAEA"
        "AQAAAAEAHgAbAAIACQAAAAAACQAWAAAAAgACAAEAAQAbAAoADgAGAAMACwAgAB8ACwATADQAAAAAADIAIgAAADAAMwAAAAAANQAwADIAAAAAAA"
        "AAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAMQAuAC8ALgAvAC4ALwArAAAANgAi"
        "ACcADwAAAAAAGgAsACkAKgAqACwAKQAmACYAJgAlACUADwAAAAAAEAAPABoADwAQAA8AAAAtAC0ALQABAAEAjAAFAAEABAABAAEAAQAEAAEAAQ"
        "AfAAEAAQABAAEABAABAAQAAQARAA0ACQAYABwAEgAMABUABwABAAIAAgACACAAAgABAA8AAAAAABcAAQABAAMAAwACAAMAAgADAAsABgAIAAoA"
        "GwAZAAoAFgAtAAAAAAAoACoAAAArACkAAAAoAC8ALgAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAA"
        "AAAAAAAAAAAAAAAAAAAAAAACcAJQAmACUAJgAlACYAHQAAADAAEwAsAA4AAAAAABQAIwAhACIAIgAjACEAHgAeAB4AGgAaAA4AAAAAABAADgAU"
        "AA4AEAAOAAAAJAAkACQAAQAAAAoAJAAyAAJERkxUAA5sYXRuAA4ABAAAAAD//wABAAAAAXRudW0ACAAAAAEAAAABAAQAAQAAAAEACAACAEQAHw"
        "BEAEUARgBHAEgASQBKAEsATABNAFIAUwBWAFcAVABVAFgATgBPAFAAUQBZAFoAWwBcAF0AXgBfAGAAYQBiAAIACAA6AEMAAABmAGsACgBxAHEA"
        "EAB7AHwAEQB+AH8AEwCBAIgAFQCLAIsAHQCQAJAAHgAAAAEAAQAIAAMAAAAUAAMAAAAsAAJvcHN6ATgAAHdnaHQBAQABaXRhbAFAAAIABgASAC"
        "IAAQAAAAIBOQAOAAAAAwABAAIAAgGQAAACvAAAAAMAAgACAUEAAAAAAAEAAAAA"
    ),
    600: (
        "AAEAAAAPAIAAAwBwR0RFRgIMAhUAADEwAAAAQEdQT1OSc5G9AAAxcAAAIq5HU1VCN/w2UwAAVCAAAAC2T1MvMnHhFV4AAAF4AAAAYFNUQVRX0j"
        "/5AABU2AAAAFpjbWFwkjST7AAABCgAAAEaZ2FzcAAAABAAADEoAAAACGdseWYG3toYAAAGcAAAKGJoZWFkMFNA3wAAAPwAAAA2aGhlYQ+ZDKoA"
        "AAE0AAAAJGhtdHiZrkbmAAAB2AAAAlBsb2NhT7JEgwAABUQAAAEqbWF4cACgAJwAAAFYAAAAIG5hbWU3wlmpAAAu1AAAAjJwb3N0/rgArQAAMQ"
        "gAAAAgAAEAAAAEAEL1oIPcXw889QABCAAAAAAA4naHkAAAAADm7m5D/9b+IAgAB7IAAAADAAIAAAAAAAAAAQAAB8D+EgAACCn/1v3bCAAIAAAA"
        "AAAAAAAAAAAAAAAAAJQAAQAAAJQAWgAFAEAAAwABAAAAAAAAAAAAAAAAAAMAAQAEBUICWAAFAAAFMwTNAAAAmgUzBM0AAALNAK0CnwAAAgAFAw"
        "AAAAIABIAAAAMAAAAiAAAAAAAAAABSU01TAMAAICGTB8D+EgAACN0ClAAAAAEAAAAABF4F0gAAACAADAVAAUgF0gAyBUYAlgXlAGcFxwCWBNgA"
        "lgS0AJYF/gBnBfcAlgI3AJYEowBOBaAAlgSGAJYHYQCWBhMAlgYmAGcFKQCWBi8AZwU4AJYFNABfBUgAUwXjAJYF0gAyCCkAMgXCADUFtQAyBT"
        "gAdASYAEwE/gCKBKkAWQT+AFkEuwBZAxwAFAUBAFkE5gCKAhgAdQIYAIoCGP/WAhj/1gSOAIoCGACKBzQAigTlAIoE3wBZBP4AigT+AFkDLQCK"
        "BGUAWALTABQE5gCKBLIAJwa3ACwEjQAyBLUAJwSHAHoFNABfBQkAYwVuADgFRwBnA2IAXgT8AH4FFwBrBVQAawTmAGkFHgBnBJwAUwUfAGcFHg"
        "BnBS0AbQUtAMEFLQCWBS0AcQUtAFQFLQCHBS0AbwUtAJsFLQBuBS0AbwImAEoCJgB1AiYAdQImAEoDIADEAyAAZgMgAC4DIABmAyAA8AMgAGYF"
        "LQFGBS0ApQUtAKQFLQC0BS0AnwUtAJwFLQCpBS0ApQUtAIIFLQD9AiYAAAVNAFkCkgCmBFkAUAL8ALoC/ABNAvwAxAL8AG0DowCNA6MAbQf+AG"
        "cFJgAaAwgAIgLfAPYDCAAiA7kAjQQAAAAIAAAABAcAxAJaAKQCWgCkApsAzQQvAM0EDgCkBAMApAKNAHoCjQCmB6YApgKNAKYCogB6Ao0ApgVi"
        "AKkFYgDYBWIAzwViALsFYgC4BWIAxAViAMAFYgCdA8EAAAPaAEkEUQCRA6oAeAgJAMgCzwCdAAAAnQIEAAAHDQDKBw0AygAAAH8AAAACAAAAAw"
        "AAABQAAwABAAAAFAAEAQYAAAAsACAABAAMAC8AOQBAAFoAYABpAHoAfgCjALEAtwDXAPcgFCAZIB0gIiAmIKwhkSGT//8AAAAgADAAOgBBAFsA"
        "YQBqAHsAowCwALcA1wD3IBMgGCAcICIgJiCsIZEhk///AAAACgAA/8AAAP+6/7wAAP+VAAD/yf+u/4/gX+Bd4F3gUuBX343fAN7/AAEALAAAAE"
        "gAAABSAAAAAABYAAAAXAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAACQAGQAeABtADcAjQBjAHcAZgBnAIsAhAB7AHEAfABuAH4AfwCBAIMAggBl"
        "AGwAaABwAGkAigCJAI4AagBvAGsAiACMAIcAAAAAAAAAKABlAJ8AxgDdAPIBMAFJAVcBdgGcAasB+gIvAmUCiwLPAv4DSQNcA4IDpAPuBCsEUA"
        "R8BM4FCgVDBX8FvgXlBjMGWwZmBnMGiwaWBrQGwgcCBykHXQeZB9YH9gg4CF8IhginCO0JIglVCW0J2gofCnQKqQq9Cu4LOQtZC5UL4gv1DFEM"
        "nwzTDOsM8wz7DQMNCw0TDRsNIw0rDTQNPA1IDVUNXQ1lDaYN4g3qDfIN+w4DDgsOEw4bDiMOKw4zDjsOQw5DDrQO0w8XDzkPWw9tD38PwA/4EH"
        "oQsxDDENEQ4BDtEPoRBxEkETIRQRFQEVwRaBF0EX0RkxGjEa8RvBHFEdsR8xIHEh8SQRJwEo8SvBLIEt0TBBM2E5kToROwE7AT5RQaFDEAAAAC"
        "ADIAAAWhBdIABwASAAAzASEBIQMhAwEnJicmJwYHBgcHMgIIAVMCFP7bfv3SegJeQScqHiMhHSkkPwXS+i4Bcf6PAki+eJhsgYNtmXS+AAMAlg"
        "AABOsF0gATAB0AJwAAMxEhMhYWFRQGBgcVHgIVFAYGIyUhMjY1NCYmIyE1ITI2NjU0JiMhlgI6odZqRnVJT5JdcOGr/rIBJJSDQnlT/tMBDUdw"
        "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"
        "bhAzACvf1DlOE1jEQTEg4QM2wv/EUDuy9sMxAPAwMxa2Mm4QAAAQDK/+UGQwXSAB0AAAkCNxcWFhcWFyYnJiY1ETMRFAYHBgc2Nz4CNzcGQ/1D"
        "/USU4TVzNA8OAwMKDdcNCQQDAwMkVVQm4QKi/UMCvZThNYxEFBMQETNsLgO7/EUubDMRDwMEMGtjJuEAAAEAfwT8Aa4GGQALAAABIiY1NDYzMh"
        "YVFAYBFj5ZWT4/WVkE/FQ6PFNTOztUAAAAAAAADQCiAAMAAQQJAAAAkAAAAAMAAQQJAAEAHACQAAMAAQQJAAIADgCsAAMAAQQJAAMAMgC6AAMA"
        "AQQJAAQAHACQAAMAAQQJAAUANgDsAAMAAQQJAAYAHAEiAAMAAQQJAQEADAE+AAMAAQQJATQAEAFKAAMAAQQJATgAGAFaAAMAAQQJATkACAFyAA"
        "MAAQQJAUAADAF6AAMAAQQJAUEACgGGAEMAbwBwAHkAcgBpAGcAaAB0ACAAMgAwADEANgAgAFQAaABlACAASQBuAHQAZQByACAAUAByAG8AagBl"
        "AGMAdAAgAEEAdQB0AGgAbwByAHMAIAAoAGgAdAB0AHAAcwA6AC8ALwBnAGkAdABoAHUAYgAuAGMAbwBtAC8AcgBzAG0AcwAvAGkAbgB0AGUAcg"
        "ApAEkAbgB0AGUAcgAgAFMAZQBtAGkAQgBvAGwAZABSAGUAZwB1AGwAYQByADQALgAwADAAMQA7AFIAUwBNAFMAOwBJAG4AdABlAHIALQBTAGUA"
        "bQBpAEIAbwBsAGQAVgBlAHIAcwBpAG8AbgAgADQALgAwADAAMQA7AGcAaQB0AC0ANgA2ADYANAA3AGMAMABiAGIASQBuAHQAZQByAC0AUwBlAG"
        "0AaQBCAG8AbABkAFcAZQBpAGcAaAB0AFMAZQBtAGkAQgBvAGwAZABPAHAAdABpAGMAYQBsACAAUwBpAHoAZQAxADQAcAB0AEkAdABhAGwAaQBj"
        "AFIAbwBtAGEAbgAAAAMAAAAAAAD+tQCtAAAAAAAAAAAAAAAAAAAAAAAAAAAAAQAB//8ADwABAAAADAAAAAAAAAACAAgAAQAjAAEAJwA3AAEAOg"
        "A6AAEAPAA9AAEARABEAAEARgBHAAEAVgBXAAEAaABpAAEAAQAAAAoAPABeAARERkxUABpjeXJsACZncmVrACZsYXRuACYABAAAAAD//wABAAEA"
        "BAAAAAD//wABAAAAAmtlcm4ADmtlcm4AFgAAAAIAAQAAAAAABAABAAAAAQAAAAIABgAqAAkACAADAAwAFAAcAAEAAgAAB8oAAQACAAAJoAABAA"
        "IAAAqUAAIACAADAAwBTAHqAAEAMgAEAAAAFAB4AHgAXgB4AH4AlACaALIAuACsAKwAsgC4AM4A1ADmASQBJAEkAS4AAQAUADoAQABBAEMAYwBs"
        "AHAAdQB2AHcAeAB5AHoAgACCAIkAigCLAIwAjQAGAD//7ABD/+wAY/+jAG3/jACB/0YAif67AAEAif+jAAUAcP+AAHX/RgB3/7sAeP+7AHn/Rg"
        "ABAIn/rwAEAHX/qQB2/4wAef+pAHr/jAABAGP/uwABAGP/gAAFAGP/dQBt/wAAgf87AIj/owCJ/68AAQBw/68ABABB/2kAcP9pAHX/OwB5/zsA"
        "DwA6/6MAO/8jAD3/owA+/4wAP/+jAED/owBC/6MAQ/+jAGz/rwBw/14Adf+vAHn/rwCK/3UAi/91AIz/dQACAGP/uwCJ/3UABAB1/4AAdv91AH"
        "n/gAB6/3UAAQAgAAQAAAALADoAdgBEAGIAcAB2AHwAhgCGAIYAmAABAAsAOQA7AD8AQABBAG8AcAB7AHwAfQCJAAIAOgAAAEAAAAAHADsAAAB7"
        "/84AfP/OAH3/zgCK//kAi//5AIz/+QADAHv/wAB8/8AAff/AAAEAjQAAAAEAiQAZAAIAcP+cAIH/zAAEAD//7QBD/+oAZP/vAJD/1gABAG8ARQ"
        "ACBDAABAAABGQFFgAWABgAAAAAAAAAAAAAAAAAAAAAAAAAAP+uAAAAAAAAAAAAAAAA//H/oAAAAAD/ygAA/8wAAAAAAAAAAAAAAAAAAAAAAAAA"
        "AP+MAAAAAAAAAAAAAAAAAAD/dQAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAD/rwAAAAAAAAAAAAAAAAAAAA"
        "AAAAAAAAAAAAAAAAAAAAAAAAAAGQAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAP+jAAAAAAAAAAAAAAAAAAD/gAAA"
        "AAAAAAAAAAAAAAAAAAAAAAAAAAD/pgAA/1j/QQAAAAAAAP9M/8cAAP9K/84AAAAA/8r/1AAAAAAAAP+7/5gAAP+7AAD/rwAA/y//Xv71/0kAAP"
        "+AAAAAAP+lAAD/Zv/rAAAAAAAdAAAAAP+N/4wAAAAA/4z/jP8MAAAAAAAAAAAAAAAA/6P/OwAAAAAAAAAA/6//gP7eAAAAAAAAAAAAAAAAAAAA"
        "AP9OAAAAAAAAAAAAAAAAAAD/gAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAP+mAAAAAP+7AAAAAAAAAAAAAAAAAAD/sgAAAAAAAP+vAA"
        "AAAAAAAAAAAAAAAAAAAP80AAAAAAAAAAAAAAAAAAD/gAAAAAAAAAAAAAAAAP87AAAAAAAAAAAAAAAAAAD/4f7pAAAAAAAAAAAAAAAAAAD/owAA"
        "AAAAAAAAAAAAAAAAAAAAAAAAAAAAGQAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAP"
        "+7AAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAP/UAAAAAAAA/+0AAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAA"
        "AAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAP/HAAAAAP+jAAAAAAAAAAAAAAAAAAD/1gAAAA"
        "D/2AAAAAAAAAAAAAAAAAAAAAAAAP+7AAAAAAAA/8IAAAAAAAAAAP+/AAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAA"
        "AAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAA/7sAAP8AAAAAAAAAAAAAAAAA/+D/iQAA/94AAAAA/+MAKAAAAAAAAAAAAAAAAAAAAAAAAP"
        "+vAAAAAAAAAAAAAAAAAAAAAAAAAAAACgAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAD/4AAAAAAAAAAAAAAAAAAAAAAA"
        "AgAIADcANwAAADoAPgABAEEAQwAGAGUAbAAJAG4AcQARAHQAgAAVAIMAiAAiAIoAjAAoAAEANwBWABIAAAAAABAAAwAVAA4AEQAAAAAAEwAOAB"
        "AAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAADwAMAA0ADAANAAwADQAJ"
        "AAAAFAADAAYAAAAAAAAAAgAKAAcACAAIAAoABwAFAAUABQAEAAQAAAAAAAAAAQAAAAIAAAABAAAAAAALAAsACwABADcAVgATAAAAAAAOABAAFw"
        "ARAA8AAAAOABUAFAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAA0A"
        "AAAMAAAADAAAAAwABgAAABYAAwASAAEAAAAAAAQACgAIAAkACQAKAAgABwAHAAcABQAFAAEAAAAAAAIAAQAEAAEAAgABAAAACwALAAsAAQBEAA"
        "QAAAAdAL4AvgCCANoAkACaAL4AsAC+AMQA2gDgAPYBAAEKASABKgEwATYBPAFMAUYBTAFaAXgBhgGUAa4BtAABAB0AAwAEAAYACgALAAwADwAQ"
        "ABEAFAAVABYAFwAYABkAGgAgACcAMAAxADIAMwA1AGMAcACAAIIAhQCJAAMAfP+7AH3/UgCJ/7sAAgCA/6MAgf91AAUAcf+YAID/gACI/68Ai/"
        "+vAIz/owADAGP/uwB8/7sAff87AAEAif+vAAUAY/+7AG7/mAB9/1IAgf9eAIn/jAABAIn/mAAFAGP/mABs/7sAgP+vAIH/aQCJ/14AAgBj/5gA"
        "gf9pAAIAgP+jAIH/jAAFAGP/gAB9/zsAgP+YAIH/LwCF/6MAAgCA/7sAgf+AAAEAif/jAAEAgf9SAAEAgf/GAAIAgf+vAIn/uwABAGP/uwADAH"
        "3/aQCB/7sAif9eAAcAFP+MABb/gAAX/68AGf9pADL/uwAz/7sANf+7AAMAFP+vADL/mAA1/5gAAwAW/68AGP+jABn/mAAGABT/XgAW/2kAF/9p"
        "ABj/jAAZ/0YAGv+AAAEAFP+MAAoAA/+vAAf/rwAP/68AEf+vABT/jAAV/68AFv9eACYAxQAy/14ANf9eAAEAMAAEAAAAEwBaAHgAeAB4AHgAYA"
        "BmAGwAeAByAHIAeAB+AIQAigCUAJoAoACmAAEAEwABAAgACQANAA4AFAAXABgAHgAjACYAKAAuAD8AcACAAIIAiACJAAEAgf/MAAEAgP9eAAEA"
        "gP+7AAEAiP+6AAEAiQAAAAEAiQAZAAEAgf+vAAEAMAAAAAIAFv+cABf/iwABABT/XgABAAH/zAABABj/sgAVAAIARQAEAEUABQBFAAYARQAIAE"
        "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"
        "AAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAA/4wAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAA"
        "AAAAAAAAAAAAAAAAAAAAAAD/gAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAP/bAAAAAAAAAAAAAAAAAAAAAAAAAAD/uwAAAAAAAAAAAA"
        "AAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAA/+YAAAAAAAAAAP/2AAAAAAAA"
        "AAD/yAAAAAAAAAAAAAAAAAAAAAAAAAAAAAD/2gAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAA/9oAAAAAAAAAAAAAAAD/rw"
        "AA/7IAAAAAAAD/uwAA/68AAAAAAAD/TQAU/7v/7AAAAAD/uwAAAAAAAAAAAAAAAP+AAAD/sgAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAA"
        "AP/sAAAAAAAAAAAAAP/SAAAAAAAAAAAAAAAAAAAACgAAAAD/jP+SAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAA"
        "AAAAAAAAAAAP+jAAAAAAAAAAAAAAAAAAAAAAAA/8YAAP+hAAAAAP+MAAAAAAAAAAAAAP+v/7IAAP+Y/+gAAAAA/6MAAAAAAAAAAAAAAAAAAAAA"
        "/6EAAAAAAAAAAAAAAAAAAAAAAAAAAP+2/68AAP/UAAD/6P/UAAAAAAAAAAAAAAAAAAD/zQAAAAAAAAAAAAgAAAAAAAAAAAAAAAAAAP/oAAAAAA"
        "AAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAD/xgAA/9IAAAAAAAD/dQAA/3P/"
        "Qv9rAAAAAAAAAAAAAP+7AAAAAAAA/2gAAAAAAAD/zv/GAAAAAAAA/2j/Rv9S/vUAAAAAAAAAAAAA/6MAAP9oAAAAAAAAAAAAAAAAAAAAAAAA/7"
        "sAAAAAAAAAAAAAAAD/o/+7AAAAAAAAAAD/owAAAAAAAAAAAAD/rwAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAA"
        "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"
        "AAAAAAAAAAAAAAAAAAAA/zsAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAGf/xABkAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAA"
        "AAAAAAAAAAAAAAAAAAAAAlAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAA"
        "AAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAA"
        "AAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAP/UAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAA"
        "AAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAP+AAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAA"
        "AAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAIgAAAAAAAAAAAAD/uwAAAAAAAAAAAAD/tgAAAAAAAAAAAAD/1gAA"
        "AAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAA"
        "AAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAP/rAAAAAAAAAAAA"
        "AAAAAAD/8gAAAAAAAAAA/+gAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAA/5"
        "j/mAAA/yMAAP+jAAAAAAAA/68AAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAP87AAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAA"
        "AAAAAAAAAAAAAAAAAAAAAAAAAAD/zgAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAKAAAAAAAAAAoAAAAA/4AAAAAAAAAAAA"
        "AAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAIACgABACMAAAAmADcAIwA6ADsANQA9AD4ANwBBAEMAOQBlAGwAPABuAHEARAB0AIAASACDAIgA"
        "VQCKAIwAWwABAAEAjAAFABIAGAAEAAcAKAAcAAAAAAAIABUAGQAAAAAABAAkAAQAFAARAA0ACAAjACEAFwAMAB0AAgABAAEAAAABAB4AGwACAA"
        "kAAAAAAAkAFgAAAAIAAgABAAEAGwAKAA4ABgADAAsAIAAfAAsAEwA0AAAAAAAyACIAAAAwADMAAAAAADUAMAAyAAAAAAAAAAAAAAAAAAAAAAAA"
        "AAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAADEALgAvAC4ALwAuAC8AKwAAADYAIgAnAA8AAAAAABoALA"
        "ApACoAKgAsACkAJgAmACYAJQAlAA8AAAAAABAADwAaAA8AEAAPAAAALQAtAC0AAQABAIwABQABAAQAAQABAAEABAABAAEAHwABAAEAAQABAAQA"
        "AQAEAAEAEQANAAkAGAAcABIADAAVAAcAAQACAAIAAgAgAAIAAQAPAAAAAAAXAAEAAQADAAMAAgADAAIAAwALAAYACAAKABsAGQAKABYALQAAAA"
        "AAKAAqAAAAKwApAAAAKAAvAC4AAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAA"
        "AAAAAAAnACUAJgAlACYAJQAmAB0AAAAwABMALAAOAAAAAAAUACMAIQAiACIAIwAhAB4AHgAeABoAGgAOAAAAAAAQAA4AFAAOABAADgAAACQAJA"
        "AkAAAAAQAAAAoAJAAyAAJERkxUAA5sYXRuAA4ABAAAAAD//wABAAAAAXRudW0ACAAAAAEAAAABAAQAAQAAAAEACAACAEQAHwBEAEUARgBHAEgA"
        "SQBKAEsATABNAFIAUwBWAFcAVABVAFgATgBPAFAAUQBZAFoAWwBcAF0AXgBfAGAAYQBiAAIACAA6AEMAAABmAGsACgBxAHEAEAB7AHwAEQB+AH"
        "8AEwCBAIgAFQCLAIsAHQCQAJAAHgAAAAEAAQAIAAMAAAAUAAMAAAAsAAJvcHN6ATgAAHdnaHQBAQABaXRhbAFAAAIABgASAB4AAQAAAAIBOQAO"
        "AAAAAQABAAABNAJYAAAAAwACAAIBQQAAAAAAAQAAAAA="
    ),
    800: (
        "AAEAAAAPAIAAAwBwR0RFRgIMAhUAADFMAAAAQEdQT1OPaY2LAAAxjAAAIq5HU1VCN/w2UwAAVDwAAAC2T1MvMnKpFawAAAF4AAAAYFNUQVRX1E"
        "DBAABU9AAAAFpjbWFwkjST7AAABCgAAAEaZ2FzcAAAABAAADFEAAAACGdseWYEAVGtAAAGcAAAKHhoZWFkMItA3wAAAPwAAAA2aGhlYQ/RDLkA"
        "AAE0AAAAJGhtdHisCzw3AAAB2AAAAlBsb2NhUqFHZAAABUQAAAEqbWF4cACgAJwAAAFYAAAAIG5hbWU5W1osAAAu6AAAAjpwb3N0/soA0gAAMS"
        "QAAAAgAAEAAAAEAELRDag+Xw889QABCAAAAAAA4naHkAAAAADm7m5D/8X+IAhJB7IAAAADAAIAAAAAAAAAAQAAB8D+EgAACHj/xf2bCEkIAAAA"
        "AAAAAAAAAAAAAAAAAJQAAQAAAJQAWgAFAEAAAwABAAAAAAAAAAAAAAAAAAMAAQAEBWsDIAAFAAAFMwTNAAAAmgUzBM0AAALNANICnwAAAgAFAw"
        "AAAAIABIAAAAMAAAAiAAAAAAAAAABSU01TAMAAICGTB8D+EgAACN0ClAAAAAEAAAAABF4F0gAAACAADAVAAUgGKAAvBVEAdAXzAFIFyAB0BOEA"
        "dASvAHQGBQBSBf0AdAJJAHQEuAA2BegAdASGAHQHjAB0BiAAdAYvAFIFNwB0BkEAUgVMAHQFSABIBWoAQgXRAHQGKAAvCHgALwYXADEGBAAvBW"
        "4AbAS1ADwFGgBzBMMASAUaAEgEzgBIA0cAFAUdAEgFFQBzAkQAbQJEAHMCRP/FAkT/xQS+AHMCRABzB2sAcwUVAHME9ABIBRoAcwUaAEgDXABz"
        "BJYAQQMOABQFFQBzBOwAFgbnAA8EwQAhBPIAFgSmAHUFSABIBTMAVwWJAD0FiQBSA4gAWwUaAFsFQQBYBYIAXQUSAE8FSwBSBLQAQgVQAFIFSw"
        "BSBSoASAUqAJ4FKgBnBSoASAUqACsFKgBYBSoAQgUqAH0FKgA/BSoAQgImACQCJgBXAiYAVwImACQDIACDAyAAWwMgAAcDIABbAyAAuAMgAFsF"
        "KgE9BSoAiAUqAIgFKgCQBSoAiAUqAHEFKgCMBSoAiAUqAGoFKgD0AiYAAAV3AEgC3gCsBKIATQMPAJYDDwA3Aw8ApAMPAF0D5ACLA+QAXQhKAF"
        "IFPgARAzMAFAMaAOUDMwAUA8UAiwQAAAAIAAAAA4EAgAKmAKgCpgCoAtYAxwSxAMcEpQCoBI4AqALSAHQC0gCsCHcArALSAKwC4QB0AtIArAV8"
        "AKMFfADABXwAuQV8ALIFfACbBXwAtQV8ALEFfACUA+AAAAPyAEAEqQCzA7AAbQg8AKgDDwClAAAApQHAAAAHeQDKB3kAygAAAIUAAAACAAAAAw"
        "AAABQAAwABAAAAFAAEAQYAAAAsACAABAAMAC8AOQBAAFoAYABpAHoAfgCjALEAtwDXAPcgFCAZIB0gIiAmIKwhkSGT//8AAAAgADAAOgBBAFsA"
        "YQBqAHsAowCwALcA1wD3IBMgGCAcICIgJiCsIZEhk///AAAACgAA/8AAAP+6/7wAAP+VAAD/yf+u/4/gX+Bd4F3gUuBX343fAN7/AAEALAAAAE"
        "gAAABSAAAAAABYAAAAXAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAACQAGQAeABtADcAjQBjAHcAZgBnAIsAhAB7AHEAfABuAH4AfwCBAIMAggBl"
        "AGwAaABwAGkAigCJAI4AagBvAGsAiACMAIcAAAAAAAAAKABjAJ0AxADdAPMBMgFLAVkBeAGeAa4B+gIvAmUCiwLPAvwDSQNdA4MDpAPuBCoETg"
        "R8BM8FCwVFBYEFwQXpBjgGYAZrBngGkAabBrkGxwcIBzAHZAefB9sH/Ag/CGcIjgivCPYJKwleCXcJ5AooCn0KswrICvkLRQtlC6IL8AwEDGEM"
        "rwzlDP4NBg0ODRYNHg0mDS4NNg0+DUcNTw1bDWgNcA14DbIN7A30DfwOBQ4NDhUOHQ4lDi0ONQ49DkUOTQ5NDrsO2g8eD0EPZA93D4oPxA/+EI"
        "EQvhDOENwQ7BD6EQgRFhEzEUERUBFfEWsRdxGDEYwRohGyEb4RyxHUEeoSAhIYEjISVBKDEqMS0RLeEvQTGRNLE64TthPFE8UT9RQlFDwAAAAC"
        "AC8AAAX5BdIABwASAAAzASEBIQMhAwEnJicmJwYHBgcHLwHxAdkCAP50Zf4QYQH7FDIuGxoZGCovFAXS+i4BPf7DAktAo7hnbW1ouKJAAAMAdA"
        "AABREF0gATAB0AJwAAMxEhMhYWFRQGBgcVHgIVFAYGIwEzMjY1NCYmIyM1MzI2NjU0JiMjdAJqpuJxR31RWZldeeam/snkd3E2ZUbrzTtdNWxb"
        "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"
        "EhETQ3NjcGBwYGBwfKAvMC8rfyNjs7MwsICf7zCQgLGh0rVyXyAv0C8/0NufI3S0pHOj5ENfyoA1g1RD46JCY6aiXyAAABAMr/4gavBdIAGQAA"
        "CQI3FxYXFhcmJyY1ESERFAcGBzY3NjY3Nwav/Q39DrfyNzw6MgsICQENCQkLGx4rVibxAtX9DQLzufI3S0lGOj1DNQNY/Kg1Q0A7JSg5aiXyAA"
        "ABAIUE4QHuBjEACwAAASImNTQ2MzIWFRQGATlKampKS2pqBOFjRUZiYUdGYgAAAAANAKIAAwABBAkAAACQAAAAAwABBAkAAQAeAJAAAwABBAkA"
        "AgAOAK4AAwABBAkAAwA0ALwAAwABBAkABAAeAJAAAwABBAkABQA2APAAAwABBAkABgAeASYAAwABBAkBAQAMAUQAAwABBAkBNgASAVAAAwABBA"
        "kBOAAYAWIAAwABBAkBOQAIAXoAAwABBAkBQAAMAYIAAwABBAkBQQAKAY4AQwBvAHAAeQByAGkAZwBoAHQAIAAyADAAMQA2ACAAVABoAGUAIABJ"
        "AG4AdABlAHIAIABQAHIAbwBqAGUAYwB0ACAAQQB1AHQAaABvAHIAcwAgACgAaAB0AHQAcABzADoALwAvAGcAaQB0AGgAdQBiAC4AYwBvAG0ALw"
        "ByAHMAbQBzAC8AaQBuAHQAZQByACkASQBuAHQAZQByACAARQB4AHQAcgBhAEIAbwBsAGQAUgBlAGcAdQBsAGEAcgA0AC4AMAAwADEAOwBSAFMA"
        "TQBTADsASQBuAHQAZQByAC0ARQB4AHQAcgBhAEIAbwBsAGQAVgBlAHIAcwBpAG8AbgAgADQALgAwADAAMQA7AGcAaQB0AC0ANgA2ADYANAA3AG"
        "MAMABiAGIASQBuAHQAZQByAC0ARQB4AHQAcgBhAEIAbwBsAGQAVwBlAGkAZwBoAHQARQB4AHQAcgBhAEIAbwBsAGQATwBwAHQAaQBjAGEAbAAg"
        "AFMAaQB6AGUAMQA0AHAAdABJAHQAYQBsAGkAYwBSAG8AbQBhAG4AAAADAAAAAAAA/scA0gAAAAAAAAAAAAAAAAAAAAAAAAAAAAEAAf//AA8AAQ"
        "AAAAwAAAAAAAAAAgAIAAEAIwABACcANwABADoAOgABADwAPQABAEQARAABAEYARwABAFYAVwABAGgAaQABAAEAAAAKADwAXgAEREZMVAAaY3ly"
        "bAAmZ3JlawAmbGF0bgAmAAQAAAAA//8AAQABAAQAAAAA//8AAQAAAAJrZXJuAA5rZXJuABYAAAACAAEAAAAAAAQAAQAAAAEAAAACAAYAKgAJAA"
        "gAAwAMABQAHAABAAIAAAfKAAEAAgAACaAAAQACAAAKlAACAAgAAwAMAUwB6gABADIABAAAABQAeAB4AF4AeAB+AJQAmgCyALgArACsALIAuADO"
        "ANQA5gEkASQBJAEuAAEAFAA6AEAAQQBDAGMAbABwAHUAdgB3AHgAeQB6AIAAggCJAIoAiwCMAI0ABgA//+wAQ//sAGP/owBt/4wAgf9GAIn+uw"
        "ABAIn/owAFAHD/gAB1/0YAd/+7AHj/uwB5/0YAAQCJ/68ABAB1/6kAdv+MAHn/qQB6/4wAAQBj/7sAAQBj/4AABQBj/3UAbf8AAIH/OwCI/6MA"
        "if+vAAEAcP+vAAQAQf9pAHD/aQB1/zsAef87AA8AOv+jADv/IwA9/6MAPv+MAD//owBA/6MAQv+jAEP/owBs/68AcP9eAHX/rwB5/68Aiv91AI"
        "v/dQCM/3UAAgBj/7sAif91AAQAdf+AAHb/dQB5/4AAev91AAEAIAAEAAAACwA6AHYARABiAHAAdgB8AIYAhgCGAJgAAQALADkAOwA/AEAAQQBv"
        "AHAAewB8AH0AiQACADoAAABAAAAABwA7AAAAe//UAHz/1AB9/9QAiv/xAIv/8QCM//EAAwB7/8YAfP/GAH3/xgABAI0AAAABAIkANAACAHD/nA"
        "CB/5IABAA///kAQ//hAGT/3QCQ/6gAAQBvAEUAAgQwAAQAAARkBRYAFgAYAAAAAAAAAAAAAAAAAAAAAAAAAAD/4QAAAAAAAAAAAAAAAP/6/6kA"
        "AAAA/8EAAP/eAAAAAAAAAAAAAAAAAAAAAAAAAAD/jAAAAAAAAAAAAAAAAAAA/3UAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAA"
        "AAAAAAAAAAAAAA/68AAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAADQAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAA"
        "AAAAAAAAAAD/owAAAAAAAAAAAAAAAAAA/4AAAAAAAAAAAAAAAAAAAAAAAAAAAAAA/6YAAP8e/ycAAAAAAAD/TP/BAAD/RP/UAAAAAP/B/8IAAA"
        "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"
        "AAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAP87AAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAD"
        "T/+gA0AAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAADgAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAA"
        "AAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAA"
        "AAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAD/0AAAAAAAAAAAAAAAAAAAAAAA"
        "AAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAD/gAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAA"
        "AAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAACYAAAAAAAAAAAAA"
        "/7sAAAAAAAAAAAAA/7IAAAAAAAAAAAAA/74AAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAA"
        "AAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAA"
        "AAAAAAAAAAAAAAAAAAAAAAD/1AAAAAAAAAAAAAAAAAAA/+4AAAAAAAAAAP/kAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAA"
        "AAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAP+Y/5gAAP8jAAD/owAAAAAAAP+vAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAA"
        "AAD/OwAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAA/84AAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAA"
        "AAAAAAFgAAAAAAAAAWAAAAAP+AAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAACAAoAAQAjAAAAJgA3ACMAOgA7ADUAPQA+ADcA"
        "QQBDADkAZQBsADwAbgBxAEQAdACAAEgAgwCIAFUAigCMAFsAAQABAIwABQASABgABAAHACgAHAAAAAAACAAVABkAAAAAAAQAJAAEABQAEQANAA"
        "gAIwAhABcADAAdAAIAAQABAAAAAQAeABsAAgAJAAAAAAAJABYAAAACAAIAAQABABsACgAOAAYAAwALACAAHwALABMANAAAAAAAMgAiAAAAMAAz"
        "AAAAAAA1ADAAMgAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAxAC4ALw"
        "AuAC8ALgAvACsAAAA2ACIAJwAPAAAAAAAaACwAKQAqACoALAApACYAJgAmACUAJQAPAAAAAAAQAA8AGgAPABAADwAAAC0ALQAtAAEAAQCMAAUA"
        "AQAEAAEAAQABAAQAAQABAB8AAQABAAEAAQAEAAEABAABABEADQAJABgAHAASAAwAFQAHAAEAAgACAAIAIAACAAEADwAAAAAAFwABAAEAAwADAA"
        "IAAwACAAMACwAGAAgACgAbABkACgAWAC0AAAAAACgAKgAAACsAKQAAACgALwAuAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAA"
        "AAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAJwAlACYAJQAmACUAJgAdAAAAMAATACwADgAAAAAAFAAjACEAIgAiACMAIQAeAB4AHg"
        "AaABoADgAAAAAAEAAOABQADgAQAA4AAAAkACQAJAAAAAEAAAAKACQAMgACREZMVAAObGF0bgAOAAQAAAAA//8AAQAAAAF0bnVtAAgAAAABAAAA"
        "AQAEAAEAAAABAAgAAgBEAB8ARABFAEYARwBIAEkASgBLAEwATQBSAFMAVgBXAFQAVQBYAE4ATwBQAFEAWQBaAFsAXABdAF4AXwBgAGEAYgACAA"
        "gAOgBDAAAAZgBrAAoAcQBxABAAewB8ABEAfgB/ABMAgQCIABUAiwCLAB0AkACQAB4AAAABAAEACAADAAAAFAADAAAALAACb3BzegE4AAB3Z2h0"
        "AQEAAWl0YWwBQAACAAYAEgAeAAEAAAACATkADgAAAAEAAQAAATYDIAAAAAMAAgACAUEAAAAAAAEAAAAA"
    ),
}


def _pdf_fonts(pdf) -> str:
    """Registers Inter on the PDF (regular, B = semibold, I = extra bold). Returns the family to use."""
    import os
    import tempfile
    try:
        folder = os.path.join(tempfile.gettempdir(), "lead_overview_fonts")
        os.makedirs(folder, exist_ok=True)
        for weight, style in ((400, ""), (600, "B"), (800, "I")):
            path = os.path.join(folder, f"inter{weight}.ttf")
            if not os.path.exists(path):
                with open(path, "wb") as fh:
                    fh.write(base64.b64decode("".join(_INTER_B64[weight])))
            pdf.add_font("Inter", style, path)
        return "Inter"
    except Exception:
        return "Helvetica"


def _pdf_safe(t: str) -> str:
    """Characters Inter (as cut down) doesn't have."""
    for k, v in {"→": "-", "←": "-", "✓": "", "🔥": "", "↩️": "", "⬇": ""}.items():
        t = t.replace(k, v)
    return t


def weekly_pdf(ws: Dict[str, Any]) -> bytes:
    """Two-page A4 summary styled like the dashboard: midnight background, gradient accents, Inter, rounded cards.
    Page 1: activity (totals, apps, emails per day, highlights). Page 2: engagement from Zoho (if checked)."""
    from fpdf import FPDF

    # ---- palette (same tokens as the page CSS) ----
    BG, SURF, SURF2, SURF3 = (10, 14, 26), (17, 24, 39), (22, 31, 51), (28, 39, 64)
    BORDER, BORDER2 = (33, 42, 60), (46, 57, 80)
    TEXT, MUTED, FAINT = (231, 234, 243), (140, 152, 176), (94, 106, 130)
    ACC, ACC2, GOOD, BAD = (124, 131, 255), (56, 214, 245), (52, 211, 153), (248, 113, 113)
    ACC_SOFT = (29, 33, 64)
    W, H, L = 210, 297, 12
    CW = W - 2 * L

    pdf = FPDF("P", "mm", "A4")
    pdf.set_auto_page_break(False)
    pdf.set_margins(0, 0, 0)
    F = _pdf_fonts(pdf)  # "Inter" if it loaded, else Helvetica
    T = _pdf_txt if F == "Helvetica" else _pdf_safe

    def font(weight: str, size: float, color=TEXT, spacing: float = 0) -> None:
        if F == "Helvetica":
            pdf.set_font("Helvetica", "B" if weight in ("B", "X") else "", size)
        else:
            pdf.set_font("Inter", {"": "", "B": "B", "X": "I"}[weight], size)  # I = the 800 weight
        pdf.set_text_color(*color)
        pdf.set_char_spacing(spacing)

    def text(x: float, y: float, s: str, w: float = 0, h: float = 5, align: str = "L") -> None:
        pdf.set_xy(x, y)
        pdf.cell(w, h, T(s), align=align)

    def tw(s: str) -> float:
        return pdf.get_string_width(T(s))

    def box(x, y, w, h, fill, r=3.2, stroke=None, corners=True) -> None:
        pdf.set_fill_color(1, 2, 3)  # Forces the colour to be written again after a gradient
        pdf.set_fill_color(*fill)
        if stroke:
            pdf.set_draw_color(*stroke)
            pdf.set_line_width(0.25)
        pdf.rect(x, y, w, h, "DF" if stroke else "F", round_corners=corners if r else False, corner_radius=r)

    def grad_box(x, y, w, h, c1, c2, r=3.2, vertical=False) -> None:
        try:
            from fpdf.pattern import LinearGradient
            g = LinearGradient(x, y, x if vertical else x + w, y + h if vertical else y, [c1, c2])
            with pdf.use_pattern(g):
                pdf.rect(x, y, w, h, "F", round_corners=bool(r), corner_radius=r)
        except Exception:  # Older fpdf2: plain colour instead of the gradient
            box(x, y, w, h, c1, r)

    def page_bg() -> None:
        pdf.add_page()
        pdf.set_fill_color(*BG)
        pdf.rect(0, 0, W, H, "F")
        try:  # Soft glows, like the page background
            from fpdf.pattern import RadialGradient
            with pdf.use_pattern(RadialGradient(170, -20, 0, 170, -20, 150, [(20, 30, 56), BG], extend_after=True)):
                pdf.rect(0, 0, W, H, "F")
        except Exception:
            pass

    def card(y: float, h: float) -> None:
        grad_box(L, y, CW, h, SURF2, SURF, r=3.6, vertical=True)
        pdf.set_draw_color(*BORDER)
        pdf.set_line_width(0.25)
        pdf.rect(L, y, CW, h, "D", round_corners=True, corner_radius=3.6)

    def section(num: str, title: str, sub: str, y: float) -> float:
        box(L + 6, y, 9, 9, ACC_SOFT, r=2.4, stroke=(52, 57, 110))
        font("X", 8, ACC)
        text(L + 6, y + 2, num, 9, 5, "C")
        font("B", 11.5, TEXT)
        text(L + 18, y + 0.2, title)
        font("", 7.8, MUTED)
        text(L + 18, y + 5.2, sub)
        return y + 14

    def chip(x: float, y: float, s: str, good: Optional[bool]) -> None:
        col = GOOD if good else (BAD if good is False else MUTED)
        font("B", 7, col)
        text(x, y, s)

    def change_txt(now_v: int, before: int) -> Tuple[str, Optional[bool]]:
        s = _change(now_v, before).replace(" vs previous week", " vs last week")
        return (("↑ " if s.startswith(("+", "new")) and s != "+0% vs last week" else "↓ " if s.startswith("-") else "") + s,
                True if s.startswith(("+", "new")) and not s.startswith("+0%") else (None if not s.startswith("-") else False))

    def logo(x: float, y: float, s: float) -> None:
        grad_box(x, y, s, s, ACC, ACC2, r=s * 0.28)
        pdf.set_draw_color(*BG)
        pdf.set_line_width(s * 0.07)
        k = s / 24
        pdf.polyline([(x + 5 * k, y + 5 * k), (x + 5 * k, y + 19 * k), (x + 19 * k, y + 19 * k)])
        pdf.polyline([(x + 8 * k, y + 15 * k), (x + 11.5 * k, y + 11 * k), (x + 14 * k, y + 13.5 * k), (x + 18 * k, y + 8 * k)])

    def footer(page: int) -> None:
        pdf.set_draw_color(*BORDER)
        pdf.set_line_width(0.25)
        pdf.line(L, H - 13, W - L, H - 13)
        font("", 6.8, FAINT)
        text(L, H - 11, f"Generated from Lead Overview on {datetime.now(UK).strftime('%d %b %Y, %H:%M')}."
                        " Totals and rates only; no individual companies are named.")
        text(W - L - 20, H - 11, f"Page {page} of {total_pages}", 20, 5, "R")

    apps_order = list(APPS)
    _sv = ws.get("survey")
    survey_page = bool(_sv and (_sv["sent"] or _sv["done"]))  # Surveys get their own page only in a week they happened
    total_pages = 2 + bool(ws.get("eng_detail")) + survey_page
    it, cl = ws.get("it") or {"week": 0, "prev": 0, "all": 0, "eng": None, "hot": 0}, ws.get("clean")

    # ================= PAGE 1: activity =================
    page_bg()
    logo(L, 13, 11)
    font("B", 6.8, ACC2, 0.9)
    pdf.set_fill_color(*GOOD)
    pdf.ellipse(L + 15, 14.6, 1.8, 1.8, "F")
    text(L + 18.5, 12.6, f"{_secret('REPORT_COMPANY', 'SY Communications').upper()} · SALES AUTOMATION")
    font("X", 21, TEXT, -0.3)
    text(L + 15, 18.6, "Weekly")
    x_sum = L + 15 + tw("Weekly ") + 0.5
    font("X", 21, (150, 158, 255), -0.3)
    text(x_sum, 18.6, "summary")
    font("", 8.4, MUTED)
    text(L, 29.5, _rng(ws).replace(" - ", " – ") + "   ·   Prospect Engine, Lead Revival, Customer Growth & MY PA")

    # Stepper pill (top right), like the page header
    pills = [(f"{ws['emails']:,}", "Emails", True), (f"{it['week']:,}", "IT pitches", False),
             (f"{(cl or {}).get('total', 0):,}", "Cleaned up", False)]
    font("B", 7.2)
    widths = []
    for v, lab, _a in pills:
        font("B", 7.2)
        widths.append(max(7, tw(v) + 4) + 2 + tw(lab) + 5)
    pw = sum(widths) + 2 * (len(pills) - 1) + 3
    px, py = W - L - pw, 13
    box(px, py, pw, 10, SURF, r=5, stroke=BORDER)
    xx = px + 1.5
    for (v, lab, act), wdt in zip(pills, widths):
        if act:
            box(xx, py + 1.3, wdt, 7.4, SURF3, r=3.7)
        font("B", 7.2)
        nw = max(7, tw(v) + 4)
        if act:
            grad_box(xx + 1, py + 2.2, nw, 5.6, ACC, ACC2, r=2.8)
        else:
            box(xx + 1, py + 2.2, nw, 5.6, SURF, r=2.8, stroke=BORDER2)
        font("X", 7, BG if act else TEXT)
        text(xx + 1, py + 2.5, v, nw, 5, "C")
        font("B", 7.2, TEXT if act else MUTED)
        text(xx + 2 + nw + 1, py + 2.5, lab)
        xx += wdt + 2

    pdf.set_draw_color(*BORDER)
    pdf.set_line_width(0.25)
    pdf.line(L, 38, W - L, 38)

    # Totals band: emails and new leads
    y = 43
    tw2 = (CW - 5) / 2
    for i, (title, now_v, prev_v, all_v) in enumerate([
            ("Emails sent", ws["emails"], ws["emails_prev"], ws["emails_all"]),
            ("IT support pitches sent", it["week"], it["prev"], it["all"])]):
        x = L + i * (tw2 + 5)
        grad_box(x, y, tw2, 34, (30, 36, 72) if i == 0 else (14, 46, 64), (17, 34, 50), r=3.6)
        pdf.set_draw_color(*((58, 64, 120) if i == 0 else (40, 120, 150)))
        pdf.set_line_width(0.3)
        pdf.rect(x, y, tw2, 34, "D", round_corners=True, corner_radius=3.6)
        font("B", 6.4, (185, 189, 255) if i == 0 else ACC2, 0.7)
        text(x + 6, y + 4.5, "ALL APPS" if i == 0 else "LEAD REVIVAL · IT SUPPORT")
        font("B", 10, TEXT)
        text(x + 6, y + 8.6, title)
        s, good = change_txt(now_v, prev_v)
        font("B", 7, MUTED)
        chip(x + tw2 - 6 - tw(s), y + 5, s, good)
        cx = x + 6
        for v, lab, main in [(f"{now_v:,}", "THIS WEEK", True), (f"{prev_v:,}", "LAST WEEK", False),
                             (f"{all_v:,}", "ALL TIME", False)]:
            font("X", 19 if main else 13, ((170, 176, 255) if i == 0 else ACC2) if main else TEXT, -0.3)
            vw = tw(v)
            text(cx, y + (16 if main else 18.6), v, vw + 2, 8, "L")
            font("B", 5.6, MUTED, 0.5)
            lw = tw(lab)
            text(cx, y + 26.5, lab, lw + 2, 4, "L")
            cx += max(vw, lw) + 12
    y += 40

    # App tiles: coloured top edge = the app
    gap = 4
    aw = (CW - 3 * gap) / 4
    labels = {"Prospect Engine": "New prospects emailed", "Lead Revival": "Old leads re-contacted",
              "Customer Growth": "Customer emails", "MY PA": "Free trials offered"}
    for i, a in enumerate(ws["per_app"]):
        x = L + i * (aw + gap)
        col = _rgb(APPS[a["app"]])
        box(x, y, aw, 33, SURF, r=3.2, stroke=BORDER)
        box(x, y, aw, 1.6, col, r=0.8, corners=("TOP_LEFT", "TOP_RIGHT"))
        box(x + 5, y + 5.4, 2.4, 2.4, col, r=0.6)
        font("B", 6, MUTED, 0.5)
        text(x + 9, y + 4.6, a["app"].upper())
        font("B", 8.4, TEXT)
        text(x + 5, y + 9.4, labels.get(a["app"], ""))
        font("X", 19, TEXT, -0.4)
        text(x + 5, y + 15.5, f"{a['week']:,}")
        font("", 6.6, MUTED)
        s, good = change_txt(a["week"], a["prev"])
        chip(x + 5, y + 25.5, s, good)
        font("", 6.6, MUTED)
        text(x + aw - 25, y + 19.5, f"{a['all']:,} all time", 20, 4, "R")
    y += 39

    # Card 01: emails per day (stacked, rounded tops, surface gaps), like the dashboard chart
    card(y, 92)
    y0 = section("01", "Emails per day", "This week, with the IT support pitch picked out. The number above each bar is"
                 " the day's total.", y + 6)
    series = ws.get("series") or [(a, APPS[a]) for a in APPS]
    daily2 = ws.get("daily2") or ws["daily"]
    shown = [(nm, col) for nm, col in series if any(daily2[d].get(nm) for d in daily2)] or series[:1]
    lx = L + CW - 6
    for nm, col in reversed(shown):  # Legend, top right: only what went out this week
        font("", 7.2, TEXT)
        wl = tw(nm)
        lx -= wl
        text(lx, y + 7, nm)
        box(lx - 4, y + 8.3, 2.6, 2.6, _rgb(col), r=0.7)
        lx -= 9
    days = list(daily2)
    top = max([sum(daily2[d].values()) for d in days] + [1])
    step = max(1, int(round(top / 4 + 0.49)))
    nice_top = step * 4
    ch_x, ch_w, ch_top, ch_h = L + 16, CW - 24, y0 + 4, 52
    base = ch_top + ch_h
    for k in range(5):  # Gridlines + y labels
        yy = base - ch_h * k / 4
        pdf.set_draw_color(*(BORDER2 if k == 0 else (30, 40, 62)))
        pdf.set_line_width(0.3 if k == 0 else 0.2)
        pdf.line(ch_x, yy, ch_x + ch_w, yy)
        font("", 6.6, MUTED)
        text(ch_x - 10, yy - 2.5, f"{step * k:,}", 8, 5, "R")
    slot = ch_w / 7
    bw = slot * 0.5
    for i, d in enumerate(days):
        x = ch_x + i * slot + (slot - bw) / 2
        yy = base
        segs = [(nm, daily2[d].get(nm, 0), col) for nm, col in series if daily2[d].get(nm)]
        for j, (app, n, scol) in enumerate(segs):
            hh = ch_h * n / nice_top
            last = j == len(segs) - 1
            inner = max(hh - (0.5 if not last else 0), 0.4)  # 0.5mm surface gap between segments
            box(x, yy - hh + (0 if last else 0.5), bw, inner, _rgb(scol), r=1.3 if last else 0,
                corners=("TOP_LEFT", "TOP_RIGHT"))
            yy -= hh
        total = sum(n for _, n, _c in segs)
        if total:
            font("B", 7.4, TEXT)
            text(x - 4, yy - 5, f"{total:,}", bw + 8, 4, "C")
        font("B" if d == ws.get("busiest") else "", 7, TEXT if d == ws.get("busiest") else MUTED)
        text(ch_x + i * slot, base + 2, d.strftime("%a %d"), slot, 4, "C")
    font("", 7, MUTED)
    if ws["busiest"]:
        text(L + 6, base + 9.5, f"Busiest day: {ws['busiest'].strftime('%A')} ({ws['busiest_n']:,} emails). "
                                f"Emails went out on {ws['active_days']} of the 7 days.")
    y += 98

    # Card 03 (page 1): highlights
    bullets = []
    if it["week"]:
        _ie = it.get("eng")
        bullets.append(f"IT support pitch: {it['week']:,} businesses emailed this week ({it['all']:,} in total)"
                       + (f"; {pct(_ie['open_rate'])} opened, {pct(_ie['click_rate'])} clicked and {it['hot']:,} hot"
                          " leads to call." if _ie and _ie["sent"] else "."))
    if cl and cl["total"]:
        bullets.append(f"Data clean-up: {cl['optout']:,} opt-outs honoured, {cl['updated']:,} email addresses updated from"
                       f" replies and {cl['stopped']:,} dead addresses stopped, all in Zoho automatically after a quick"
                       " check.")
    if ws.get("eng"):
        bullets.append(eng_sentence(ws["eng"]))
    if ws["leads"]:
        bullets.append(f"{ws['leads']:,} new leads added to Zoho by Prospect Engine.")
    if ws["emails"]:
        bullets.append(f"{round(ws['via_zoho'] / ws['emails'] * 100)}% of emails were sent straight from Zoho, so each one"
                       " is logged on the record.")
    if ws["sectors"]:
        bullets.append("Top sectors pitched: " + ", ".join(f"{k} ({v})" for k, v in ws["sectors"]) + ".")
    if ws["campaigns"]:
        bullets.append("Customer campaigns sent: " + ", ".join(f"{k} ({v})" for k, v in ws["campaigns"]) + ".")
    if ws.get("cctv_notices"):
        bullets.append(f"{ws['cctv_notices']:,} businesses sent the CCTV security notice (Hikvision vulnerability).")
    if ws.get("bb_offers"):
        bullets.append(f"{ws['bb_offers']:,} businesses sent the second broadband offer (25% off + free router).")
    if ws.get("nursery_sends"):
        bullets.append(f"{ws['nursery_sends']:,} nurseries sent the nursery CCTV offer.")
    if ws.get("combo_sends"):
        bullets.append(f"{ws['combo_sends']:,} businesses sent the combined CCTV notice and broadband offer.")
    if ws["trials"]:
        _xo = ws.get("xmas_offers", 0)
        if ws["trials"] - _xo:
            bullets.append(f"{ws['trials'] - _xo:,} businesses offered a free 1-week MY PA Connect trial.")
        if _xo:
            bullets.append(f"{_xo:,} businesses sent the MY PA Christmas offer (3-month trial at a discounted rate).")
    if ws.get("xmas"):
        xm = ws["xmas"]
        bullets.append(f"Christmas hours: {xm['sent']:,} emails sent, {xm['replied']:,} replies and {xm['setup']:,} set up"
                       f" this week; {xm['todo']:,} still to set up.")
    if survey_page:
        bullets.append(f"{_sv['sent']:,} quote surveys sent and {_sv['done']:,} completed by customers"
                       " (details on the Quote surveys page).")
    if not bullets:
        bullets.append("A quiet week: no emails went out.")
    ch = H - 18 - y
    card(y, ch)
    yb = section("02", "Highlights", "The week in a few lines.", y + 6)
    for b in bullets:
        if yb > y + ch - 8:
            break
        grad_box(L + 7, yb + 1.6, 1.8, 1.8, ACC, ACC2, r=0.9)
        font("", 8.4, TEXT)
        pdf.set_xy(L + 12, yb)
        pdf.multi_cell(CW - 20, 4.6, T(b), align="L")
        yb = pdf.get_y() + 2.2
    footer(1)


    # ================= PAGE 2: IT support, campaigns and data clean-up =================
    page_bg()
    logo(L, 13, 9)
    font("B", 6.8, ACC2, 0.9)
    text(L + 12, 12.4, "CAMPAIGNS · IT SUPPORT · DATA CLEAN-UP")
    font("X", 15, TEXT, -0.2)
    text(L + 12, 17.6, "What went out, and keeping the lists clean")
    font("", 8, MUTED)
    text(L, 27, f"{_rng(ws).replace(' - ', ' – ')}. Engagement is from Zoho's email tracking; clean-up is what was fixed in Zoho.")
    pdf.set_draw_color(*BORDER)
    pdf.line(L, 34, W - L, 34)
    y = 39
    ie = it.get("eng") or {}
    s_it, g_it = change_txt(it["week"], it["prev"])
    tiles = [
        (f"{it['week']:,}", "IT support pitches sent", (s_it, g_it), IT_COL),
        (pct(ie.get("open_rate")) if ie else "–", f"Opened · {ie.get('opened', 0):,} businesses" if ie else "Opened",
         ("", None), OPEN_COL),
        (pct(ie.get("click_rate")) if ie else "–", f"Clicked · {ie.get('clicked', 0):,} businesses" if ie else "Clicked",
         ("", None), CLICK_COL),
        (f"{it.get('hot', 0):,}", "Hot IT leads to call", ("Opened or clicked", None), None),
    ]
    tw4 = (CW - 3 * 4) / 4
    for i, (big, lab, (chg, good), col) in enumerate(tiles):
        x = L + i * (tw4 + 4)
        box(x, y, tw4, 27, SURF, r=3.2, stroke=BORDER)
        if col:
            box(x, y, tw4, 1.6, _rgb(col), r=0.8, corners=("TOP_LEFT", "TOP_RIGHT"))
        font("X", 19, TEXT, -0.4)
        text(x + 5, y + 4.5, big)
        font("", 7, MUTED)
        text(x + 5, y + 14, lab)
        if chg:
            chip(x + 5, y + 19.5, chg, good)
    y += 33

    # Card 01: campaigns this week
    rows_c = ws.get("camp_rows") or []
    ch_c = 24 + 7.4 * max(len(rows_c), 1)
    card(y, ch_c)
    y1 = section("01", "Campaigns this week", "Every campaign that went out, with Zoho's opens, clicks and bounces.", y + 6)
    cols_c = [("SENT", 18), ("ALL TIME", 20), ("OPENED", 18), ("CLICKED", 18), ("BOUNCED", 18)]
    hx = W - L - 6 - sum(c[1] for c in cols_c)
    font("B", 6, MUTED, 0.4)
    cx = hx
    for nm, cwid in cols_c:
        text(cx, y1 - 1, nm, cwid, 4, "R")
        cx += cwid
    ry = y1 + 4.5
    for r in rows_c:
        pdf.set_draw_color(*BORDER)
        pdf.set_line_width(0.2)
        pdf.line(L + 6, ry - 1, W - L - 6, ry - 1)
        is_it = r["name"] == IT_CAMPAIGN
        col = _rgb(IT_COL) if is_it else _rgb(APPS.get(r["name"], APPS["Lead Revival"]))
        box(L + 7, ry + 1.2, 2.4, 2.4, col, r=0.6)
        font("B", 8, ACC2 if is_it else TEXT)
        text(L + 11.5, ry, r["name"] + ("  ·  Lead Revival" if r["name"] not in APPS else ""))
        e_ = r.get("eng")
        vals = [f"{r['week']:,}", f"{r['all']:,}", pct(e_["open_rate"]) if e_ else "–",
                pct(e_["click_rate"]) if e_ else "–", f"{e_['bounced']:,}" if e_ else "–"]
        cx = hx
        for (nm, cwid), v in zip(cols_c, vals):
            font("B" if nm == "SENT" else "", 8, TEXT)
            text(cx, ry, v, cwid, 5, "R")
            cx += cwid
        ry += 7.4
    if not rows_c:
        font("", 7.8, MUTED)
        text(L + 7, ry, "No campaign emails this week.")
    y += ch_c + 6

    # Card 02: data clean-up
    card(y, 80)
    y2 = section("02", "Data clean-up", "Replies and bounces read from Zoho; each fix approved once, then made in Zoho for"
                 " every app.", y + 6)
    cdata = cl or {"optout": 0, "updated": 0, "stopped": 0, "optout_all": 0, "updated_all": 0, "stopped_all": 0,
                   "total_all": 0, "pending": None}
    ctiles = [
        (cdata["optout"], "Opt-outs honoured", f"{cdata['optout_all']:,} all time", BAD),
        (cdata["updated"], "Email addresses updated", f"{cdata['updated_all']:,} all time", GOOD),
        (cdata["stopped"], "Dead addresses stopped", f"{cdata['stopped_all']:,} all time", (250, 180, 80)),
        (cdata["pending"] if cdata.get("pending") is not None else "–", "Waiting to review",
         "On the dashboard's Clean-up", ACC),
    ]
    tw4c = (CW - 12 - 3 * 4) / 4
    for i, (big, lab, sub, col) in enumerate(ctiles):
        x = L + 6 + i * (tw4c + 4)
        box(x, y2, tw4c, 26, SURF, r=3.2, stroke=BORDER)
        box(x, y2, tw4c, 1.6, col, r=0.8, corners=("TOP_LEFT", "TOP_RIGHT"))
        font("X", 18, TEXT, -0.4)
        text(x + 4.5, y2 + 4, f"{big:,}" if isinstance(big, int) else str(big))
        font("B", 7.2, TEXT)
        text(x + 4.5, y2 + 13.2, lab)
        font("", 6.6, MUTED)
        text(x + 4.5, y2 + 18.6, sub)
    yy = y2 + 32
    how = [
        "Opt-outs (\"please remove us\", \"no thanks\") are opted out of email and tagged Not Interested - DNC, so no app"
        " contacts them again.",
        "When someone has left, their reply's new address goes onto the lead; dead and bounced addresses are opted out of"
        " email but can still be called.",
        "Out-of-office and helpdesk auto-replies are set aside automatically, and existing customers are left out of"
        " every send.",
    ]
    for b in how:
        grad_box(L + 8, yy + 1.6, 1.8, 1.8, ACC, ACC2, r=0.9)
        font("", 7.8, TEXT)
        pdf.set_xy(L + 13, yy)
        pdf.multi_cell(CW - 22, 4.2, T(b), align="L")
        yy = pdf.get_y() + 1.6
    footer(2)

    # ================= PAGE 3: engagement =================
    ed = ws.get("eng_detail")
    if ed:
        page_bg()
        logo(L, 13, 9)
        font("B", 6.8, ACC2, 0.9)
        text(L + 12, 12.4, "ENGAGEMENT · FROM ZOHO EMAIL TRACKING")
        font("X", 15, TEXT, -0.2)
        text(L + 12, 17.6, "Opens, clicks & bounces")
        font("", 8, MUTED)
        text(L, 27, f"Emails sent from Zoho, {_rng(ws).replace(' - ', ' – ')}. Open and click rates are out of delivered emails.")
        pdf.set_draw_color(*BORDER)
        pdf.line(L, 34, W - L, 34)
        cur, prev = ed["cur"], ed.get("prev")

        def pts(a: Optional[float], b: Optional[float], lower_better: bool = False) -> Tuple[str, Optional[bool]]:
            if a is None or b is None or not prev or not prev["sent"]:
                return "", None
            diff = round((a - b) * 100)
            good = (diff < 0) if lower_better else (diff > 0)
            return (("↑ " if diff > 0 else "↓ " if diff < 0 else "") + f"{'+' if diff > 0 else ''}{diff} pts vs last week",
                    None if diff == 0 else good)

        y = 39
        tiles = [
            (f"{cur['sent']:,}", "Emails tracked", (f"{cur['delivered']:,} delivered", None), None),
            (pct(cur["open_rate"]), f"Open rate · {cur['opened']:,} opened", pts(cur["open_rate"], prev and prev["open_rate"]), OPEN_COL),
            (pct(cur["click_rate"]), f"Click rate · {cur['clicked']:,} clicked", pts(cur["click_rate"], prev and prev["click_rate"]), CLICK_COL),
            (pct(cur["bounce_rate"]), f"Bounce rate · {cur['bounced']:,} bounced",
             pts(cur["bounce_rate"], prev and prev["bounce_rate"], lower_better=True), None),
        ]
        tw4 = (CW - 3 * 4) / 4
        for i, (big, lab, (chg, good), col) in enumerate(tiles):
            x = L + i * (tw4 + 4)
            box(x, y, tw4, 27, SURF, r=3.2, stroke=BORDER)
            if col:
                box(x, y, tw4, 1.6, _rgb(col), r=0.8, corners=("TOP_LEFT", "TOP_RIGHT"))
            font("X", 19, TEXT, -0.4)
            text(x + 5, y + 4.5, big)
            font("", 7, MUTED)
            text(x + 5, y + 14, lab)
            if chg:
                chip(x + 5, y + 19.5, chg, good)
        y += 33

        # Two compact tables: by app, by brand
        def mini_table(x: float, yy: float, w: float, title: str, rows: List[Tuple[str, Dict[str, Any], Optional[str]]]) -> float:
            h = 15 + 7 * max(len(rows), 1) + 3
            box(x, yy, w, h, SURF, r=3.2, stroke=BORDER)
            font("B", 8.6, TEXT)
            text(x + 5, yy + 4, title)
            cols = [("Tracked", 15), ("Opened", 15), ("Clicked", 15), ("Bounced", 16)]
            hx = x + w - 5 - sum(c[1] for c in cols)
            font("B", 6, MUTED, 0.4)
            cx = hx
            for name, cwid in cols:
                text(cx, yy + 10, name.upper(), cwid, 4, "R")
                cx += cwid
            ry = yy + 15
            for name, r, col in rows:
                pdf.set_draw_color(*BORDER)
                pdf.set_line_width(0.2)
                pdf.line(x + 5, ry, x + w - 5, ry)
                if col:
                    pdf.set_fill_color(*_rgb(col))
                    pdf.ellipse(x + 5, ry + 2.4, 2.2, 2.2, "F")
                font("B", 7.8, TEXT)
                text(x + (9 if col else 5), ry + 1.2, name)
                vals = [f"{r['sent']:,}", pct(r["open_rate"]), pct(r["click_rate"]), f"{r['bounced']:,}"]
                cx = hx
                for (cname, cwid), v in zip(cols, vals):
                    font("B" if cname in ("Opened", "Clicked") else "", 7.8, TEXT)
                    text(cx, ry + 1.2, v, cwid, 5, "R")
                    cx += cwid
                ry += 7
            if not rows:
                font("", 7.5, MUTED)
                text(x + 5, ry + 1.2, "Nothing sent from Zoho this week.")
            return h

        half = (CW - 4) / 2
        h1 = mini_table(L, y, half, "By app", [(a, r, APPS[a]) for a, r in ed["per_app"]])
        h2 = mini_table(L + half + 4, y, half, "By brand", [(b, r, None) for b, r in ed["per_brand"]])
        y += max(h1, h2) + 6

        # Card: opens & clicks per day (lines with ringed markers)
        card(y, 84)
        y0 = section("03", "Opens and clicks per day", "By the day they happened, this week.", y + 6)
        lx = L + CW - 6
        for name, col in (("Clicked", CLICK_COL), ("Opened", OPEN_COL)):
            font("", 7.2, TEXT)
            lx -= tw(name)
            text(lx, y + 7, name)
            pdf.set_fill_color(*_rgb(col))
            pdf.ellipse(lx - 4, y + 8.3, 2.6, 2.6, "F")
            lx -= 9
        ddays = list(ed["daily"])
        dtop = max([max(v.values()) for v in ed["daily"].values()] + [1])
        dstep = max(1, int(round(dtop / 4 + 0.49)))
        dmax = dstep * 4
        ch_x, ch_w, ch_top, ch_h = L + 16, CW - 24, y0 + 4, 46
        base = ch_top + ch_h
        for k in range(5):
            yy = base - ch_h * k / 4
            pdf.set_draw_color(*(BORDER2 if k == 0 else (30, 40, 62)))
            pdf.set_line_width(0.3 if k == 0 else 0.2)
            pdf.line(ch_x, yy, ch_x + ch_w, yy)
            font("", 6.6, MUTED)
            text(ch_x - 10, yy - 2.5, f"{dstep * k:,}", 8, 5, "R")
        slot = ch_w / max(len(ddays), 1)
        for name, col in (("Opened", OPEN_COL), ("Clicked", CLICK_COL)):
            ptsl = [(ch_x + slot * (i + 0.5), base - ch_h * ed["daily"][d][name] / dmax) for i, d in enumerate(ddays)]
            pdf.set_draw_color(*_rgb(col))
            pdf.set_line_width(0.7)
            pdf.polyline(ptsl)
            for (px_, py_), d in zip(ptsl, ddays):
                pdf.set_fill_color(*SURF)
                pdf.ellipse(px_ - 1.6, py_ - 1.6, 3.2, 3.2, "F")
                pdf.set_fill_color(*_rgb(col))
                pdf.ellipse(px_ - 1.05, py_ - 1.05, 2.1, 2.1, "F")
        for i, d in enumerate(ddays):
            font("", 7, MUTED)
            text(ch_x + slot * i, base + 2, d.strftime("%a %d"), slot, 4, "C")
            n_o, n_c = ed["daily"][d]["Opened"], ed["daily"][d]["Clicked"]
            if n_o:
                font("B", 6.8, TEXT)
                text(ch_x + slot * (i + 0.5) - 6, base - ch_h * n_o / dmax - 6.2, f"{n_o}", 12, 4, "C")
        y += 90

        # Two call-outs: who to call, what to clean up
        for i, (big, lab, sub, col) in enumerate([
                (f"{ed['hot']:,}", "Hot leads to call", "Opened or clicked this week. Names and links are on the dashboard.", ACC),
                (f"{ed['bounces']:,}", "Bounced addresses", "Worth correcting in Zoho. The list is on the dashboard.", BAD)]):
            x = L + i * (half + 4)
            box(x, y, half, 24, SURF, r=3.2, stroke=BORDER)
            box(x + 4.5, y + 4.5, 1.3, 15, col, r=0.65)
            font("X", 20, TEXT, -0.4)
            text(x + 9, y + 4.5, big)
            bwid = tw(big)
            font("B", 9, TEXT)
            text(x + 12 + bwid, y + 6.5, lab)
            font("", 7.2, MUTED)
            pdf.set_xy(x + 9, y + 14.5)
            pdf.multi_cell(half - 14, 3.8, T(sub), align="L")
        y += 30
        font("", 7, FAINT)
        pdf.set_xy(L, y)
        pdf.multi_cell(CW, 3.8, T("Opens are a guide, not exact: some email apps load images automatically and others block"
                                  " them. Only emails sent with Send via Zoho are tracked. Figures come from the last"
                                  " Zoho check on the dashboard."), align="L")
        footer(3)

    # ================= LAST PAGE: quote surveys (only in a week they happened) =================
    sv = ws.get("survey")
    if survey_page:
        SENT_C, DONE_C = ACC2, GOOD
        page_bg()
        logo(L, 13, 9)
        font("B", 6.8, ACC2, 0.9)
        text(L + 12, 12.4, "QUOTE SURVEYS · SENT FROM THE APPS, ANSWERED BY CUSTOMERS")
        font("X", 15, TEXT, -0.2)
        text(L + 12, 17.6, "Quote surveys")
        font("", 8, MUTED)
        text(L, 27, f"Survey emails sent and forms completed, {_rng(ws).replace(' - ', ' – ')}. Completion is matched per lead.")
        pdf.set_draw_color(*BORDER)
        pdf.line(L, 34, W - L, 34)
        y = 39
        rate = "–" if sv["rate_all"] is None else f"{round(sv['rate_all'] * 100)}%"
        tiles = [
            (f"{sv['sent']:,}", "Surveys sent this week", change_txt(sv["sent"], sv["sent_prev"]), SENT_C),
            (f"{sv['done']:,}", "Completed this week", change_txt(sv["done"], sv["done_prev"]), DONE_C),
            (rate, f"Completion rate · all time ({sv['answered_all']:,} of {sv['sent_all']:,})", ("", None), None),
            (f"{sv['awaiting_all']:,}", "Awaiting a reply · all time", ("Worth a follow-up call", None), None),
        ]
        tw4 = (CW - 3 * 4) / 4
        for i, (big, lab, (chg, good), col) in enumerate(tiles):
            x = L + i * (tw4 + 4)
            box(x, y, tw4, 27, SURF, r=3.2, stroke=BORDER)
            if col:
                box(x, y, tw4, 1.6, col, r=0.8, corners=("TOP_LEFT", "TOP_RIGHT"))
            font("X", 19, TEXT, -0.4)
            text(x + 5, y + 4.5, big)
            font("", 7, MUTED)
            pdf.set_xy(x + 5, y + 13.4)
            pdf.multi_cell(tw4 - 9, 3.4, T(lab), align="L")
            if chg:
                chip(x + 5, y + 21, chg, good)
        y += 33

        # Card: sent vs completed per day (paired bars, rounded tops)
        card(y, 84)
        y0 = section("01", "Surveys per day", "Sent and completed, by day, this week.", y + 6)
        lx = L + CW - 6
        for name, col in (("Completed", DONE_C), ("Sent", SENT_C)):
            font("", 7.2, TEXT)
            lx -= tw(name)
            text(lx, y + 7, name)
            box(lx - 4, y + 8.3, 2.6, 2.6, col, r=0.7)
            lx -= 9
        ddays = list(sv["daily"])
        dtop = max([max(v.values()) for v in sv["daily"].values()] + [1])
        dstep = max(1, int(round(dtop / 4 + 0.49)))
        dmax = dstep * 4
        ch_x, ch_w, ch_top, ch_h = L + 16, CW - 24, y0 + 4, 46
        base = ch_top + ch_h
        for k in range(5):
            yy = base - ch_h * k / 4
            pdf.set_draw_color(*(BORDER2 if k == 0 else (30, 40, 62)))
            pdf.set_line_width(0.3 if k == 0 else 0.2)
            pdf.line(ch_x, yy, ch_x + ch_w, yy)
            font("", 6.6, MUTED)
            text(ch_x - 10, yy - 2.5, f"{dstep * k:,}", 8, 5, "R")
        slot = ch_w / max(len(ddays), 1)
        bw = min(7.0, slot * 0.28)
        for i, dd in enumerate(ddays):
            cx = ch_x + slot * (i + 0.5)
            for j, (name, col) in enumerate((("Sent", SENT_C), ("Completed", DONE_C))):
                v = sv["daily"][dd][name]
                if v:
                    hh = ch_h * v / dmax
                    bx = cx - bw - 0.6 if j == 0 else cx + 0.6
                    box(bx, base - hh, bw, hh, col, r=min(1.3, hh / 2), corners=("TOP_LEFT", "TOP_RIGHT"))
                    font("B", 6.4, TEXT)
                    text(bx - 2, base - hh - 4.6, f"{v}", bw + 4, 4, "C")
            font("", 7, MUTED)
            text(ch_x + slot * i, base + 2, dd.strftime("%a %d"), slot, 4, "C")
        y += 90

        # Card: by app
        rows_ = sv["by_app"] or [("No surveys yet", 0, 0, 0, 0)]
        ch2 = 22 + 8 * len(rows_)
        card(y, ch2)
        y1 = section("02", "By app", "Which app sent the survey, and the answers that came back.", y + 6)
        cols_x = [L + 7, L + 82, L + 112, L + 142, L + 168]
        font("B", 6.4, MUTED, 0.5)
        for cx_, lab in zip(cols_x, ["APP", "SENT · WEEK", "DONE · WEEK", "SENT · ALL", "DONE · ALL"]):
            text(cx_, y1, lab)
        ry = y1 + 6
        for a, sw, dw, sa, da in rows_:
            pdf.set_draw_color(*BORDER)
            pdf.line(L + 6, ry - 1.2, W - L - 6, ry - 1.2)
            col = _rgb(APPS[a]) if a in APPS else (144, 133, 233)
            box(cols_x[0], ry + 1.2, 2.4, 2.4, col, r=0.6)
            font("B", 8.2, TEXT)
            text(cols_x[0] + 4.5, ry, a)
            font("", 8.2, TEXT)
            for cx_, v in zip(cols_x[1:], (sw, dw, sa, da)):
                text(cx_, ry, f"{v:,}")
            ry += 8
        y += ch2 + 6
        font("", 7, FAINT)
        pdf.set_xy(L, y)
        pdf.multi_cell(CW, 3.8, T("A survey counts as completed when the customer submits the form. Each form is matched to the"
                                  " survey email that went to that lead (by Zoho lead, then email address). Forms that came"
                                  " via a forwarded or direct link show as Quote survey."), align="L")
        footer(3 + bool(ed))

    out = pdf.output()
    return bytes(out) if not isinstance(out, str) else out.encode("latin-1", "replace")


# ==========================================
# Engagement: opens, clicks and bounces from Zoho's own email tracking (read only)
# ==========================================
# Read email tracking, plus update the leads/contacts you approve on the Clean-up page (email, opt-out, tags, notes)
ZOHO_SCOPE = ("ZohoCRM.modules.leads.ALL,ZohoCRM.modules.contacts.ALL,ZohoCRM.modules.accounts.READ,"
              "ZohoCRM.modules.emails.READ,ZohoCRM.modules.notes.CREATE")
ENG_DAYS = 30    # sends from the last 30 days are checked
ENG_MAX = 1500   # newest sends checked per refresh, to go easy on Zoho's daily API allowance
OPEN_COL, CLICK_COL = "#9085e9", "#d55181"  # validated pair on the dark surface; not used for any app
# Brand names match Customer Growth's brands; anything else shows its email domain
BRAND_DOMAINS = (("syplus", "SY Plus"), ("southwales", "South Wales Comms"), ("swcomms", "South Wales Comms"),
                 ("sycomms", "SY Communications"), ("novalink", "Novalink"), ("mypaglobal", "MY PA"))


class ZohoError(RuntimeError):
    pass


@st.cache_resource
def _zoho_state_for(key: str) -> Dict[str, Any]:
    """Shared by everyone using the app: the sign-in and each record's emails (so Zoho is asked as little as possible).
    Keyed on the Zoho secrets, so changing them in Secrets starts afresh."""
    return {"token": "", "exp": 0.0, "api": "", "lock": threading.Lock(), "emails": {}}


_ZKEY = str(hash((_secret("ZOHO_CLIENT_ID"), _secret("ZOHO_REFRESH_TOKEN"))))


def _zoho_state() -> Dict[str, Any]:
    return _zoho_state_for(_ZKEY)


def zoho_configured() -> bool:
    return all(_secret(k) for k in ("ZOHO_CLIENT_ID", "ZOHO_CLIENT_SECRET", "ZOHO_REFRESH_TOKEN"))


def _accounts_url() -> str:
    return _secret("ZOHO_ACCOUNTS_URL", "https://accounts.zoho.eu").rstrip("/")


def zoho_token(force: bool = False, stt: Optional[Dict[str, Any]] = None) -> str:
    stt = stt or _zoho_state()
    with stt["lock"]:
        if stt["token"] and not force and stt["exp"] > time.time() + 60:
            return stt["token"]
        try:
            if not stt.get("creds"):  # Read on the page's own thread first; the background checks reuse it
                stt["creds"] = {"url": _accounts_url(), "refresh_token": _secret("ZOHO_REFRESH_TOKEN"),
                                "client_id": _secret("ZOHO_CLIENT_ID"), "client_secret": _secret("ZOHO_CLIENT_SECRET"),
                                "api": _secret("ZOHO_API_DOMAIN", "https://www.zohoapis.eu").rstrip("/")}
            cr = stt["creds"]
            resp = requests.post(f"{cr['url']}/oauth/v2/token", timeout=12, params={
                "refresh_token": cr["refresh_token"], "client_id": cr["client_id"],
                "client_secret": cr["client_secret"], "grant_type": "refresh_token"})
            data = resp.json()
        except (requests.exceptions.RequestException, ValueError) as exc:
            raise ZohoError(f"Couldn't reach Zoho to sign in ({exc.__class__.__name__}).")
        if "access_token" not in data:
            raise ZohoError(f"KEY: Zoho sign-in failed ({data.get('error', 'unknown error')}). Check ZOHO_CLIENT_ID and"
                            " ZOHO_CLIENT_SECRET match Lead Revival's, then make a fresh key with the setup steps below.")
        stt["token"], stt["exp"] = data["access_token"], time.time() + int(data.get("expires_in", 3600))
        stt["api"] = str(data.get("api_domain") or cr["api"]).rstrip("/")
        return stt["token"]


def zoho_exchange_code(code: str) -> Dict[str, str]:
    """One-off setup: swaps a Self Client code for a refresh token. {'refresh_token': ...} or {'error': ...}."""
    try:
        resp = requests.post(f"{_accounts_url()}/oauth/v2/token", timeout=15, data={
            "grant_type": "authorization_code", "client_id": _secret("ZOHO_CLIENT_ID"),
            "client_secret": _secret("ZOHO_CLIENT_SECRET"), "code": code.strip()})
        data = resp.json()
    except (requests.exceptions.RequestException, ValueError) as exc:
        return {"error": f"Couldn't reach Zoho ({exc.__class__.__name__}). Try again in a moment."}
    if data.get("refresh_token"):
        return {"refresh_token": data["refresh_token"]}
    err = str(data.get("error") or f"HTTP {resp.status_code}")
    hint = {"invalid_code": "The code expired or was already used. Generate a fresh one and paste it straight in.",
            "invalid_client": "Zoho doesn't recognise ZOHO_CLIENT_ID. Copy it again from the Self Client.",
            "invalid_client_secret": "ZOHO_CLIENT_SECRET doesn't match the client ID. Copy it again."}.get(
        err, "Generate a fresh code and try again.")
    return {"error": f"Zoho said: {err}. {hint}"}


def record_emails(module: str, rid: str, stt: Optional[Dict[str, Any]] = None) -> List[Dict[str, Any]]:
    """Emails Zoho holds for one record (for an Account: those sent to any of its contacts).
    `stt` is passed in by the background checks, which can't reach the page's caches themselves."""
    stt = stt or _zoho_state()
    params: Dict[str, Any] = {"type": "all_contacts_sent_crm_emails"} if module == "Accounts" else {}
    out: List[Dict[str, Any]] = []
    for _page in range(5):  # 10 emails a page; 50 is plenty for one record
        resp = None
        for attempt in range(3):
            api = stt["api"] or (stt.get("creds") or {}).get("api") or "https://www.zohoapis.eu"
            try:
                resp = requests.get(f"{api}/crm/v8/{module}/{rid}/Emails", params=params, timeout=20,
                                    headers={"Authorization": f"Zoho-oauthtoken {zoho_token(attempt > 0 and resp is not None and resp.status_code == 401, stt)}"})
            except requests.exceptions.RequestException as exc:
                raise ZohoError(f"Couldn't reach Zoho CRM ({exc.__class__.__name__}).")
            if resp.status_code == 429:  # Too many at once: wait and try again
                time.sleep(2 + attempt * 2)
                continue
            if resp.status_code != 401:
                break
        if resp is None or resp.status_code == 204:
            break
        try:
            body = resp.json()
        except ValueError:
            body = {}
        if resp.status_code >= 400:
            code = str(body.get("code") or "")
            if code == "OAUTH_SCOPE_MISMATCH":
                raise ZohoError("KEY: This Zoho key can't read email tracking. It's probably the key copied from another"
                                " app. This app needs its own key: follow the setup steps below.")
            if code in ("NO_PERMISSION", "INVALID_TOKEN", "AUTHENTICATION_FAILURE"):
                raise ZohoError(f"KEY: Zoho turned the key down ({code}). Make this app its own key with the setup steps below.")
            if resp.status_code in (400, 404) and code in ("INVALID_DATA", "INVALID_URL_PATTERN", "NO_CONTENT", ""):
                return out  # Record deleted or merged since the email went out
            raise ZohoError(f"Zoho CRM error ({code or resp.status_code}): {body.get('message', '')}".strip())
        out += body.get("Emails") or body.get("email_related_list") or []
        info = body.get("info") or {}
        if not info.get("more_records") or not info.get("next_index"):
            break
        params = {**params, "index": info["next_index"]}
    return out


def engagement_sends(logs: Dict[str, Dict[str, Any]], since: datetime) -> List[Dict[str, Any]]:
    """Every email sent FROM ZOHO (so it's tracked) since `since`, with the Zoho record it was sent on."""
    out: List[Dict[str, Any]] = []

    def add(app: str, module: str, rid: Any, r: Dict[str, Any], firm: str, campaign: str = "") -> None:
        when = parse_when(r.get("sent_at"))
        rid = str(rid or "").strip()
        if not when or when < since or not rid.isdigit():
            return
        out.append({"app": app, "module": module, "id": rid, "sent": when, "firm": firm, "contact": r.get("contact") or "",
                    "to": str(r.get("to") or "").strip().lower(), "subject": r.get("subject") or "",
                    "brand": r.get("brand") or "", "from": str(r.get("from_address") or "").lower(),
                    "campaign": campaign or app})

    zl = logs.get("pe_zoho", {})
    for cn, r in logs.get("pe_sent", {}).items():
        if isinstance(r, dict) and r.get("via") == "zoho":
            z = zl.get(cn) or {}
            if z.get("status") != "customer":
                add("Prospect Engine", "Leads", z.get("id"), r, r.get("company_name") or cn)
    for src_, mark in lr_marks(logs).items():
        for key, r in logs.get(src_, {}).items():
            if isinstance(r, dict) and r.get("via") == "zoho":
                add("Lead Revival", "Leads", key, r, r.get("company_name") or key,
                    campaign_label("Lead Revival", mark=mark))
    for key, r in [kr for src_ in ("mp_sent", "mp_xmas") for kr in logs.get(src_, {}).items()]:
        if isinstance(r, dict) and r.get("via") == "zoho":
            add("MY PA", "Leads", key, r, r.get("company_name") or key)
    for key, r in logs.get("cg_sent", {}).items():
        if isinstance(r, dict) and r.get("via") == "zoho":
            add("Customer Growth", "Accounts", key, r, r.get("company_name") or key)
    for key, r in logs.get("cg_camp", {}).items():
        if isinstance(r, dict) and "|" in str(key):
            add("Customer Growth", "Contacts", str(key).split("|", 1)[1], r, r.get("account") or "")
    out.sort(key=lambda x: x["sent"], reverse=True)
    return out


def load_engagement(sends: List[Dict[str, Any]], force: bool = False, progress=None) -> Tuple[Dict[Tuple[str, str], List[Dict[str, Any]]], Optional[str]]:
    """Each record's emails from Zoho. Recent sends are re-checked every 20 minutes, older ones every 3 hours."""
    stt = _zoho_state()
    cache = stt["emails"]
    now_t = time.time()
    need: Dict[Tuple[str, str], float] = {}
    for s in sends:
        age_h = (datetime.now(UK) - s["sent"]).total_seconds() / 3600
        ttl = 1200 if age_h < 72 else 10800
        k = (s["module"], s["id"])
        need[k] = min(need.get(k, ttl), ttl)
    todo = [k for k, ttl in need.items() if force or k not in cache or now_t - cache[k][0] > ttl]
    err: Optional[str] = None
    if todo:
        try:
            zoho_token()
            first = todo[0]  # One on its own first: a permission problem then stops everything straight away
            cache[first] = (time.time(), record_emails(*first, stt=stt))
        except ZohoError as exc:
            return {k: cache[k][1] for k in need if k in cache}, str(exc)
        stop = threading.Event()
        failures: List[str] = []

        def one(k: Tuple[str, str]) -> Tuple[Tuple[str, str], Optional[List[Dict[str, Any]]], Optional[str]]:
            if stop.is_set():
                return k, None, None
            try:
                return k, record_emails(*k, stt=stt), None
            except ZohoError as exc:
                return k, None, str(exc)

        rest = todo[1:]
        with ThreadPoolExecutor(max_workers=10) as pool:  # Zoho allows a handful of calls at once; 429s are retried
            for n, (k, emails, e) in enumerate(pool.map(one, rest), 1):
                if emails is not None:
                    cache[k] = (time.time(), emails)
                elif e:
                    failures.append(e)
                    if len(failures) >= 10:
                        stop.set()
                if progress and (n % 10 == 0 or n == len(rest)):
                    progress(n / max(len(rest), 1), f"Checking Zoho · {n:,} of {len(rest):,} records")
        if failures:
            err = f"{len(failures):,} records couldn't be checked. Last error: {failures[-1]}"
    return {k: cache[k][1] for k in need if k in cache}, err


# ---- Saved engagement: the last Zoho check is kept in GitHub, so the page never has to ask Zoho on load ----
def _eng_store() -> Tuple[str, str, str]:
    repo = _secret("ENG_GITHUB_REPO", _secret("GITHUB_REPO"))
    token = _clean_token(_secret("ENG_GITHUB_TOKEN") or _secret("GITHUB_TOKEN"))
    return repo, _secret("GITHUB_ENGAGEMENT_PATH", "engagement_cache.json"), token


def load_saved_engagement() -> Tuple[Dict[str, Any], str]:
    """(saved data, status) from GitHub. Data: {"checked_at", "checked_by", "records": {"Leads/123": {"t", "emails"}}}."""
    if "eng_saved" in st.session_state:  # Just saved in this visit: use it straight away
        return st.session_state["eng_saved"], "ok"
    repo, path, token = _eng_store()
    return _fetch_log(repo, path, _secret("GITHUB_BRANCH", "main"), token)


def _slim(e: Dict[str, Any]) -> Dict[str, Any]:
    """Only what the dashboard needs from each Zoho email, to keep the saved file small."""
    return {"subject": e.get("subject") or "", "time": e.get("time") or e.get("sent_time") or "",
            "to": [{"email": str(x.get("email") or "")} for x in (e.get("to") or []) if isinstance(x, dict)],
            "from": {"email": str(((e.get("from") or {}) if isinstance(e.get("from"), dict) else {}).get("email") or "")},
            "status": [x for x in (e.get("status") or []) if isinstance(x, dict)],
            # For the Clean-up page: whether it was received (a reply) and how to open it
            "sent": e.get("sent") is not False, "message_id": str(e.get("message_id") or ""),
            "owner": str(((e.get("owner") or {}) if isinstance(e.get("owner"), dict) else {}).get("id") or ""),
            "summary": str(e.get("summary") or "")[:400]}


def save_engagement(data: Dict[str, Any]) -> Optional[str]:
    """Writes the saved check to GitHub. Returns None, or a plain-English error."""
    repo, path, token = _eng_store()
    if not (repo and token):
        return "GITHUB_REPO / GITHUB_TOKEN aren't set, so the check can't be saved."
    url = f"https://api.github.com/repos/{repo}/contents/{path}"
    headers = {"Authorization": f"Bearer {token}", "Accept": "application/vnd.github+json", "X-GitHub-Api-Version": "2022-11-28"}
    branch = _secret("GITHUB_BRANCH", "main")
    content = base64.b64encode(json.dumps(data, separators=(",", ":")).encode("utf-8")).decode("ascii")
    try:
        for _attempt in range(3):
            cur = requests.get(url, headers=headers, params={"ref": branch}, timeout=15)
            body = {"message": f"Lead Overview: engagement checked ({data.get('checked_at', '')[:16]})",
                    "content": content, "branch": branch}
            if cur.status_code == 200:
                body["sha"] = cur.json().get("sha")
            resp = requests.put(url, headers=headers, json=body, timeout=30)
            if resp.status_code in (200, 201):
                return None
            if resp.status_code not in (409, 422):  # 409/422: someone saved at the same moment; try again
                break
    except requests.exceptions.RequestException as exc:
        return f"Couldn't reach GitHub ({exc.__class__.__name__})."
    return {401: "GitHub rejected the token (401).",
            403: "The GitHub token can only read. Give it Contents: Read and write on the repo (or add ENG_GITHUB_TOKEN)",
            404: "GitHub can't see that repo with this token (404)."}.get(resp.status_code, f"GitHub error {resp.status_code}.")


OUR_SEND_DOMAINS = ("sycomms.co.uk", "syplus.co.uk", "southwalestelecoms.co.uk", "callscope.co.uk",
                    "novalinkhardware.co.uk", "mypaglobal")


def is_reply(e: Dict[str, Any]) -> bool:
    """An email the lead sent us: Zoho marks it received AND it isn't from one of our own addresses.
    (Zoho sometimes marks our own campaign emails as received, so the From address is the real test.)"""
    frm = str(((e.get("from") or {}) if isinstance(e.get("from"), dict) else {}).get("email") or "").lower()
    if any(d in frm for d in OUR_SEND_DOMAINS):
        return False
    return e.get("sent") is False and bool(frm)


def _norm(t: Any) -> str:
    return " ".join(str(t or "").lower().split())


def match_email(send: Dict[str, Any], emails: List[Dict[str, Any]]) -> Optional[Dict[str, Any]]:
    """The Zoho email that is this send: same recipient, then same subject, then nearest in time (within 3 days)."""
    to = send["to"]
    emails = [e for e in emails if not is_reply(e)]  # Replies synced from the inbox aren't the send
    pool = [e for e in emails if any(str((x or {}).get("email", "")).lower() == to for x in (e.get("to") or []))] if to else []
    if not pool and send["module"] != "Accounts":
        pool = emails
    subj = _norm(send["subject"])
    best, best_score = None, None
    for e in pool:
        et = parse_when(e.get("time") or e.get("sent_time"))
        gap = abs((et - send["sent"]).total_seconds()) if et else 10 ** 9
        same = bool(subj) and _norm(e.get("subject")) == subj
        if not same and gap > 3 * 86400:
            continue
        score = (0 if same else 1, gap)
        if best_score is None or score < best_score:
            best, best_score = e, score
    return best


def email_signals(e: Optional[Dict[str, Any]]) -> Dict[str, Any]:
    out = {"Opened": False, "Opens": 0, "First open": None, "Last open": None, "Clicked": False, "Clicks": 0,
           "Last click": None, "Bounced": False, "Bounced at": None, "Reason": ""}
    for s in (e or {}).get("status") or []:
        if not isinstance(s, dict):
            continue
        typ = str(s.get("type", "")).lower()
        times = [parse_when(v) for k, v in s.items() if k != "type" and isinstance(v, str) and
                 any(w in k for w in ("time", "open", "click"))]
        times = [t for t in times if t]
        cnt = int(s["count"]) if str(s.get("count", "")).isdigit() else 0
        if "open" in typ and "unopen" not in typ:
            out["Opened"], out["Opens"] = True, max(out["Opens"], cnt or 1)
            out["First open"] = parse_when(s.get("first_open")) or (min(times) if times else None)
            out["Last open"] = parse_when(s.get("last_open")) or (max(times) if times else None)
        elif "click" in typ:
            out["Clicked"], out["Clicks"] = True, max(out["Clicks"], cnt or 1)
            out["Last click"] = max(times) if times else None
        elif "bounce" in typ:
            out["Bounced"] = True
            out["Bounced at"] = parse_when(s.get("bounced_time")) or (max(times) if times else None)
            out["Reason"] = " · ".join(str(x) for x in (s.get("category"), s.get("bounced_reason")) if x)
    if out["Clicked"] and not out["Opened"]:  # A click means it was opened, even if the image didn't load
        out["Opened"], out["Opens"] = True, 1
    return out


def brand_of(send: Dict[str, Any], e: Optional[Dict[str, Any]]) -> str:
    if send["app"] == "MY PA":
        return "MY PA"
    if send.get("brand"):
        return str(send["brand"])
    addr = send.get("from") or str(((e or {}).get("from") or {}).get("email") or "").lower()
    dom = addr.split("@")[-1] if "@" in addr else ""
    return next((name for word, name in BRAND_DOMAINS if word in dom), dom or "Unknown")


def build_engagement(sends: List[Dict[str, Any]], emails: Dict[Tuple[str, str], List[Dict[str, Any]]]) -> pd.DataFrame:
    rows = []
    for s in sends:
        k = (s["module"], s["id"])
        if k not in emails:
            continue  # Not checked (yet)
        e = match_email(s, emails[k])
        sig = email_signals(e)
        seen = [t for t in (sig["Last open"], sig["Last click"]) if t]
        rows.append({"Sent": s["sent"], "App": s["app"], "Campaign": s.get("campaign") or s["app"],
                     "Brand": brand_of(s, e), "Firm": s["firm"], "Contact": s["contact"],
                     "Email": s["to"], "Subject": s["subject"], "Found": e is not None, "Last seen": max(seen) if seen else None,
                     "Zoho": zoho_url(s["module"], s["id"]), "Record": f"{s['module']}/{s['id']}", **sig})
    cols = ["Sent", "App", "Campaign", "Brand", "Firm", "Contact", "Email", "Subject", "Found", "Opened", "Opens", "First open",
            "Last open", "Clicked", "Clicks", "Last click", "Bounced", "Bounced at", "Reason", "Last seen", "Zoho", "Record"]
    return pd.DataFrame(rows, columns=cols)


def eng_rates(df: pd.DataFrame) -> Dict[str, Any]:
    """Rates over the emails found in Zoho. Opens and clicks are out of delivered (sent minus bounced)."""
    found = df[df["Found"]] if not df.empty else df
    n = len(found)
    b = int(found["Bounced"].sum()) if n else 0
    o = int(found["Opened"].sum()) if n else 0
    c = int(found["Clicked"].sum()) if n else 0
    delivered = n - b
    return {"sent": n, "opened": o, "clicked": c, "bounced": b, "delivered": delivered,
            "open_rate": o / delivered if delivered else None, "click_rate": c / delivered if delivered else None,
            "bounce_rate": b / n if n else None}


def pct(v: Optional[float]) -> str:
    return "–" if v is None else (f"{v * 100:.1f}%" if 0 < v < 0.1 else f"{round(v * 100)}%")



# ==========================================
# Load
# ==========================================
hero_slot = st.empty()
branch = _secret("GITHUB_BRANCH", "main")
sources = source_list()
logs: Dict[str, Dict[str, Any]] = {}
status: Dict[str, str] = {}
with st.spinner("Reading the apps' logs…"):
    for s in sources:
        logs[s["key"]], status[s["key"]] = fetch_log(s["repo"], s["path"], branch, s["tok"])
    # Lead Revival's News radar campaigns: each has its own log, listed in crm_custom_campaigns.json
    _lr_src = next(s for s in sources if s["key"] == "lr_sent")
    _custom, _custom_status = fetch_log(_lr_src["repo"], _secret("GITHUB_CRM_CUSTOM_CAMPAIGNS_PATH",
                                                                 "crm_custom_campaigns.json"), branch, _lr_src["tok"])
    logs["_lr_custom_marks"] = {}
    custom_diag = []
    for _cid, _c in (_custom or {}).items():
        if not isinstance(_c, dict) or (_c.get("status") or "draft") == "draft":
            continue
        _key = f"lrx_{_cid}"
        logs[_key], status[_key] = fetch_log(_lr_src["repo"], f"crm_campaign_{_cid}_sent_log.json", branch, _lr_src["tok"])
        logs["_lr_custom_marks"][_key] = f"{_c.get('emoji') or '✨'} {_c.get('name') or 'News campaign'} · "
        custom_diag.append({"Log": f"{_c.get('emoji') or '✨'} {_c.get('name')} (news)", "Status": status[_key],
                            "Records": len(logs[_key]), "File": f"crm_campaign_{_cid}_sent_log.json"})
events = build_events(logs)

now = datetime.now(UK)
today = now.date()


def on_day(d: Optional[datetime], day: date) -> bool:
    return bool(d) and d.date() == day


def count(app: str, activities: List[str], day: Optional[date] = None) -> int:
    if events.empty:
        return 0
    m = (events["App"] == app) & (events["Activity"].isin(activities))
    if day:
        m &= events["When"].apply(lambda d: on_day(d, day))
    return int(m.sum())


EMAIL_ACTS = ["Emailed", "Upsell email", "Campaign email", "Trial offered"]

# ---------------- Sidebar ----------------
with st.sidebar:
    render_html(f'<div class="pe-brand"><div class="pe-logo">{ICON_CHART}</div>'
                f'<div><div class="n">{APP_NAME}</div><div class="s">{APP_TAGLINE}</div></div></div>')
    render_html('<div class="pe-side-h">Data sources</div>')
    rows_html = []
    for s in sources:
        stt = status[s["key"]]
        n = len(logs[s["key"]])
        if stt == "ok":
            badge = f'<span class="st ok">{n:,} records</span>'
        elif stt == "missing":
            badge = '<span class="st idle">Nothing yet</span>'
        elif stt == "no_access":
            badge = '<span class="st off">Can\'t see repo</span>'
        else:
            badge = f'<span class="st off">{esc(stt)}</span>'
        if s["key"] == "xm_resp":  # Christmas emails live in Customer Growth's campaign log
            _n_x = sum(1 for k, r in logs.get("cg_camp", {}).items()
                       if isinstance(r, dict) and str(r.get("campaign") or k.split("|")[0]) == "x01")
            rows_html.append(f'<div class="pe-status"><span>Christmas hours emails</span>'
                             f'<span class="st {"ok" if _n_x else "idle"}">{_n_x:,} sent</span></div>')
        if s["key"] == "sv_resp":  # Surveys sent live inside the Prospect Engine / Lead Revival logs
            _n_sent = len(survey_links(logs)[0])
            rows_html.append(f'<div class="pe-status"><span>Quote surveys sent</span>'
                             f'<span class="st {"ok" if _n_sent else "idle"}">{_n_sent:,} sent</span></div>')
        rows_html.append(f'<div class="pe-status"><span>{esc(s["label"])}</span>{badge}</div>')
    render_html("".join(rows_html))
    blocked = [s for s in sources if status[s["key"]] == "no_access"]
    if blocked:
        apps_b = sorted({s["app"] for s in blocked})
        st.caption("⚠️ The token can't see the repo for " + " and ".join(apps_b) + ". Either add that app's repo with "
                   + ", ".join({"Prospect Engine": "PE_GITHUB_REPO", "Lead Revival": "LR_GITHUB_REPO",
                                "Customer Growth": "CG_GITHUB_REPO", "MY PA": "MP_GITHUB_REPO", "Survey": "SV_GITHUB_REPO"}.get(a, "GITHUB_REPO") for a in apps_b)
                   + " (and its token with the matching _GITHUB_TOKEN), or give this token access to that repo.")
    errors = [s for s in sources if status[s["key"]] not in ("ok", "missing", "no_access")]
    if errors:
        st.caption("⚠️ Check the GitHub token and repo in Secrets for: " + ", ".join(sorted({s['app'] for s in errors})))
    if any(status[s["key"]] == "missing" for s in sources):
        st.caption("'Nothing yet': the repo is fine but that app hasn't saved that file there yet. Check the app has"
                   " GITHUB_TOKEN and GITHUB_REPO in its own Secrets, and that it's the same repo shown here.")
    st.caption(f"Updated {now.strftime('%H:%M')}. Refreshes every 5 minutes.")
    with st.expander("🔧 Check data sources"):
        st.caption("Exactly what this app reads for each log. Newest = the latest send time in that file.")
        _diag = []
        for s_ in sources:
            _recs = logs.get(s_["key"]) or {}
            _times = [parse_when((r or {}).get("sent_at") or (r or {}).get("at") or (r or {}).get("submitted_at"))
                      for r in _recs.values() if isinstance(r, dict)]
            _times = [t_ for t_ in _times if t_]
            _diag.append({"Log": s_["label"], "Status": status[s_["key"]], "Records": len(_recs),
                          "Newest": max(_times).strftime("%d %b %H:%M") if _times else "",
                          "Repo": s_["repo"] or "(not set)", "File": s_["path"]})
        _diag += [dict(d_, Newest="", Repo=_lr_src["repo"] or "(not set)") for d_ in custom_diag]
        st.dataframe(pd.DataFrame(_diag), hide_index=True, **FULL_WIDTH)
        _n_ev = 0 if events.empty else len(events)
        _n_today = 0 if events.empty else int(events["When"].apply(lambda d: on_day(d, today)).sum())
        st.caption(f"Activity rows built: {_n_ev:,} · today: {_n_today:,} · version: campaigns (🎄 MY PA, 📹 CCTV, 🌐 broadband, 🛡 combined, 🧸 nursery, 📰 news)")
    if st.button("↻ Refresh now", **FULL_WIDTH):
        _fetch_log.clear()
        st.session_state.pop("eng_saved", None)
        st.rerun()
    if not _secret("ZOHO_ORG"):
        st.caption("💡 Add ZOHO_ORG to Secrets (the bit after /crm/ in your Zoho address, e.g. org20123456) so Zoho links"
                   " always open in the right organisation.")
    st.write("")
    if st.button("Log out", **FULL_WIDTH):
        st.session_state.clear()
        st.rerun()

# ---------------- Hero ----------------
emails_today = int((events["Activity"].isin(EMAIL_ACTS) & events["When"].apply(lambda d: on_day(d, today))).sum()) if not events.empty else 0
week_start = today - timedelta(days=today.weekday())
emails_week = int((events["Activity"].isin(EMAIL_ACTS) & events["When"].apply(lambda d: bool(d) and d.date() >= week_start)).sum()) if not events.empty else 0
emails_all = int(events["Activity"].isin(EMAIL_ACTS).sum()) if not events.empty else 0
pills = [(emails_today, "Emails today", "active"), (emails_week, "This week", ""), (emails_all, "All time", "")]
render_html(
    '<div class="pe-hero"><div>'
    f'<div class="pe-eyebrow"><span class="dot"></span>Live from all four apps · {esc(now.strftime("%A %d %B"))}</div>'
    '<div class="pe-title">Lead <span>overview</span></div>'
    '<div class="pe-sub">Every new lead and email from Prospect Engine, Lead Revival, Customer Growth and MY PA, in one place.'
    ' Click any row\'s Zoho link to open the record.</div></div>'
    '<div class="pe-stepper">'
    + '<div class="pe-step-sep"></div>'.join(f'<div class="pe-step {c}"><span class="num">{v:,}</span>{esc(t)}</div>' for v, t, c in pills)
    + "</div></div>",
    target=hero_slot,
)

# ---------------- KPI tiles ----------------
pe_added_total, pe_added_today = count("Prospect Engine", ["Added to Zoho"]), count("Prospect Engine", ["Added to Zoho"], today)
pe_em_total, pe_em_today = count("Prospect Engine", ["Emailed"]), count("Prospect Engine", ["Emailed"], today)
lr_total, lr_today = count("Lead Revival", ["Emailed"]), count("Lead Revival", ["Emailed"], today)
cg_up, cg_camp = count("Customer Growth", ["Upsell email"]), count("Customer Growth", ["Campaign email"])
cg_total, cg_today = cg_up + cg_camp, count("Customer Growth", ["Upsell email", "Campaign email"], today)
mp_total, mp_today = count("MY PA", ["Trial offered"]), count("MY PA", ["Trial offered"], today)


def kpi(app: str, label: str, today_v: int, total_v: int, foot: str, single: bool = False) -> str:
    body = (f'<div class="row"><div><div class="v big">{today_v:,}</div><div class="k">Today</div></div>'
            f'<div><div class="v">{total_v:,}</div><div class="k">Total</div></div></div>')
    return (f'<div class="lo-kpi" style="--c:{APPS[app]}"><div class="app"><i></i>{esc(app)}</div>'
            f'<div class="l">{esc(label)}</div>{body}<div class="foot">{esc(foot)}</div></div>')


_all_em = events[events["Activity"].isin(EMAIL_ACTS)] if not events.empty else events
_all_new = events[events["Activity"] == "Added to Zoho"] if not events.empty else events
_last7 = today - timedelta(days=6)


def _n(df_: pd.DataFrame, since: Optional[date] = None, only_day: Optional[date] = None) -> int:
    if df_.empty:
        return 0
    dd = df_["When"].apply(lambda x: x.date() if x else None)
    if only_day:
        return int((dd == only_day).sum())
    if since:
        return int(dd.apply(lambda x: bool(x) and x >= since).sum())
    return len(df_)


def total_card(title: str, sub: str, df_: pd.DataFrame) -> str:
    return (f'<div class="lo-total"><div class="t">{esc(title)}<b>{esc(sub)}</b></div>'
            f'<div class="n"><div class="v">{_n(df_, only_day=today):,}</div><div class="k">Today</div></div>'
            f'<div class="n"><div class="v">{_n(df_, since=_last7):,}</div><div class="k">Last 7 days</div></div>'
            f'<div class="n main"><div class="v">{_n(df_):,}</div><div class="k">All time</div></div></div>')


render_html('<div class="lo-totals">'
            + total_card("All apps", "Emails sent", _all_em)
            + total_card("All apps", "New leads added to Zoho", _all_new)
            + "</div>")
_sv_sent = events[events["Activity"] == "Survey sent"] if not events.empty else events
_sv_done = events[events["Activity"] == "Survey completed"] if not events.empty else events
if len(_sv_sent) or len(_sv_done):
    _sv_s, _ = survey_links(logs)
    _sv_rate = (f" · {round(100 * sum(1 for x in _sv_s if x['completed']) / len(_sv_s))}% of surveys sent"
                if _sv_s else "")
    render_html('<div class="lo-totals">'
                + total_card("Quote survey", "Surveys sent", _sv_sent)
                + total_card("Quote survey", "Surveys completed" + _sv_rate, _sv_done)
                + "</div>")

_xm_sent = (events[(events["Activity"] == "Campaign email") & events["Detail"].eq("🎄 Christmas opening hours")]
            if not events.empty else events)
_xm_rep = events[events["Activity"] == "Christmas hours replied"] if not events.empty else events
if len(_xm_sent) or len(_xm_rep):
    _accts_sent = {str(r.get("account_id")) for k, r in logs.get("cg_camp", {}).items()
                   if isinstance(r, dict) and str(r.get("campaign") or k.split("|")[0]) == "x01"}
    _accts_rep = {str(r.get("account_id") or k) for k, r in logs.get("xm_resp", {}).items() if isinstance(r, dict)}
    _n_setup = sum(1 for r in logs.get("xm_setup", {}).values() if isinstance(r, dict) and r.get("done"))
    _xm_rate = f" · {round(100 * len(_accts_rep & _accts_sent) / len(_accts_sent))}% replied" if _accts_sent else ""
    render_html('<div class="lo-totals">'
                + total_card("🎄 Christmas hours", "Emails sent", _xm_sent)
                + total_card("🎄 Christmas hours", f"Replies{_xm_rate} · {_n_setup} set up", _xm_rep)
                + "</div>")

render_html(
    '<div class="lo-kpis">'
    + kpi("Prospect Engine", "New prospects added to Zoho", pe_added_today, pe_added_total,
          "New leads only. Firms already in Zoho aren't counted.")
    + kpi("Prospect Engine", "New prospects emailed", pe_em_today, pe_em_total, "Pitch emails to new firms")
    + kpi("Lead Revival", "Lead revivals emailed", lr_today, lr_total, "Old Zoho leads re-contacted, incl. 📹 CCTV and 🌐 broadband campaigns")
    + kpi("Customer Growth", "Customer growth emails", cg_today, cg_total, f"{cg_up:,} upsell · {cg_camp:,} campaign")
    + kpi("MY PA", "Trials offered", mp_today, mp_total, "Free 1-week trial and 🎄 Christmas offer emails")
    + "</div>"
)

if events.empty:
    with st.container(key="card-empty"):
        render_html(
            f'<div class="pe-empty"><div style="color:var(--accent-2);display:inline-block;padding:18px;border-radius:20px;'
            f'background:rgba(56,214,245,.1);border:1px solid rgba(56,214,245,.3)">{ICON_CHART}</div>'
            '<div class="t">No activity found yet</div>'
            '<div class="s">The dashboard fills up as soon as the apps save their first emails to GitHub.</div>'
            "<ol><li>Add GITHUB_TOKEN and GITHUB_REPO to this app's Secrets</li>"
            "<li>Use the same repos the apps save to</li><li>Hit Refresh now in the sidebar</li></ol></div>")
    st.stop()

# ---------------- Chart: emails per day ----------------
with st.container(key="card-chart"):
    section_header("01", "Emails per day", "Last 14 days, by app. Hover a bar for the numbers.")
    start = today - timedelta(days=13)
    em = events[events["Activity"].isin(EMAIL_ACTS) & events["When"].notna()].copy()
    em["Day"] = em["When"].apply(lambda d: d.date())
    em = em[em["Day"] >= start]
    grid = pd.MultiIndex.from_product([[start + timedelta(days=i) for i in range(14)], list(APPS)], names=["Day", "App"])
    daily = em.groupby(["Day", "App"]).size().reindex(grid, fill_value=0).reset_index(name="Emails")
    daily["Date"] = pd.to_datetime(daily["Day"])
    daily["Label"] = daily["Date"].dt.strftime("%a %d %b")
    chart = (
        alt.Chart(daily)
        .mark_bar(cornerRadiusTopLeft=4, cornerRadiusTopRight=4, stroke="#111827", strokeWidth=2)
        .encode(
            x=alt.X("Label:N", sort=list(daily.drop_duplicates("Label")["Label"]), title=None,
                    axis=alt.Axis(labelAngle=0, labelColor="#8C98B0", labelFontSize=11, domainColor="#2A3550", ticks=False,
                                  labelExpr="split(datum.label, ' ')[0] + ' ' + split(datum.label, ' ')[1]")),
            y=alt.Y("Emails:Q", title=None, stack="zero",
                    axis=alt.Axis(labelColor="#8C98B0", gridColor="#1F2A40", domain=False, ticks=False, tickMinStep=1)),
            color=alt.Color("App:N", scale=alt.Scale(domain=list(APPS), range=list(APPS.values())),
                            legend=alt.Legend(orient="top", title=None, labelColor="#E7EAF3", symbolType="square")),
            order=alt.Order("App:N"),
            tooltip=[alt.Tooltip("Label:N", title="Day"), alt.Tooltip("App:N"), alt.Tooltip("Emails:Q")],
        )
        .properties(height=240, background="transparent")
        .configure_view(strokeWidth=0)
        .configure(font="Inter")
    )
    try:
        st.altair_chart(chart, width="stretch")
    except Exception:
        st.altair_chart(chart, use_container_width=True)

# ---------------- Engagement: opens, clicks, bounces ----------------
eng_df: Optional[pd.DataFrame] = None


def _table(df_: pd.DataFrame, **kw) -> None:
    try:
        st.dataframe(df_, width="stretch", hide_index=True, **kw)
    except Exception:
        st.dataframe(df_, use_container_width=True, hide_index=True, **kw)


def _when(d: Any) -> str:
    if d is None or (isinstance(d, float) and pd.isna(d)) or pd.isna(d):
        return ""
    return d.strftime("Today %H:%M") if d.date() == today else d.strftime("%a %d %b %H:%M")



# ==========================================
# Clean-up: bounces and replies (out of office, new email address, opt-outs), fixed in Zoho once approved
# ==========================================
TAG_BOUNCED = "Email Bounced"
TAG_NO_EMAIL = "Do Not Email"
TAG_DNC = "Not Interested - DNC"  # Zoho tags max 25 characters. Contains "not interested", so every app leaves it out
CLEAN_ACTIONS = ["Dismiss", "Update email", "Do not email", "Do not contact"]
OUR_DOMAINS = ("sycomms.co.uk", "syplus.co.uk", "southwalestelecoms.co.uk", "callscope.co.uk", "novalinkhardware.co.uk",
               "mypaglobal", "zoho", "microsoft.com", "outlook.com", "office365", "mimecast", "messagelabs")
_OOO = ("automatic reply", "auto reply", "autoreply", "auto-reply", "out of office", "out of the office", "annual leave",
        "away from the office", "currently away", "i am away", "i'm away", "on holiday", "on leave", "limited access to",
        "return on", "returning on", "back in the office", "back on", "maternity leave", "paternity leave")
_MOVED = ("no longer with", "no longer work", "no longer at", "has left", "have left", "left the company",
          "left the business", "left the practice", "left the firm", "is no longer", "no longer monitored",
          "not monitored", "email address has changed", "new email address", "changed my email", "my new email",
          "has retired", "have retired", "moved on", "now retired", "please update your records", "please redirect")
_OPTOUT = ("unsubscribe", "remove me", "remove us", "remove my", "remove our", "take me off", "take us off",
           "do not contact", "don't contact", "dont contact", "do not email", "don't email", "dont email",
           "stop emailing", "stop sending", "no thanks", "no thank you", "not interested", "opt out", "opt-out",
           "please remove", "delete my", "delete our", "spam", "gdpr")
# Helpdesk / ticket systems that answer automatically ("Ticket Received - INC-920378")
_AUTO_ACK_SUBJ = ("ticket received", "request received", "we have received", "has been received", "auto-acknowledg",
                  "thank you for contacting", "thanks for contacting", "new ticket", "ticket created",
                  "case created", "your request", "delivery status notification")
_AUTO_ACK_BODY = ("ticket has been created", "ticket has been received", "your ticket", "ticket number",
                  "reference number", "case number", "we have received your", "has been logged",
                  "this is an automated", "automated response", "do not reply to this", "please do not reply")
_QUOTE_MARKERS = (r"^\s*to view the status of the ticket", r"^\s*from:\s", r"^\s*-+\s*original message", r"^\s*on .{3,120} wrote:", r"^\s*_{6,}",
                  r"^\s*sent from my", r"^\s*>")
# Mail-system addresses are never a person's new email
ROLE_SENDERS = ("postmaster", "mailer-daemon", "mailerdaemon", "abuse", "noreply", "no-reply", "donotreply",
                "do-not-reply", "bounce", "bounces", "autoreply", "auto-reply", "microsoftexchange")
_EMAIL_RE = re.compile(r"[A-Za-z0-9._%+'-]+@[A-Za-z0-9.-]+\.[A-Za-z]{2,}")


def html_to_text(raw: str) -> str:
    t = re.sub(r"(?is)<(script|style|head).*?</\1>", " ", str(raw or ""))
    t = re.sub(r"(?i)<br\s*/?>|</p>|</div>|</tr>|</li>", "\n", t)
    t = re.sub(r"<[^>]+>", " ", t)
    t = html_lib.unescape(t).replace("\xa0", " ")
    return "\n".join(" ".join(line.split()) for line in t.splitlines())


def strip_quoted(text: str) -> str:
    """Just the new part of a reply: everything before the quoted original email."""
    out = []
    for line in text.splitlines():
        if any(re.search(p, line, re.I) for p in _QUOTE_MARKERS):
            break
        out.append(line)
    t = "\n".join(out).strip()
    # Our own P.S. ("just reply 'no thanks'") must never count as an opt-out
    return re.sub(r"(?is)p\.s\. if this isn.t relevant.*", "", t).strip()


def classify_reply(subject: str, text: str, lead_email: str) -> Tuple[str, str]:
    """(kind, new email). Kinds: Opt-out, New email, Left / not monitored, Out of office, Reply."""
    subj, body = _norm(subject), _norm(text)
    both = f"{subj} {body}"
    subj_own = re.sub(r"^((re|fw|fwd|aw|sv)\s*:\s*)+", "", subj)
    ack = any(w in subj_own for w in _AUTO_ACK_SUBJ)  # Ticket systems; a person replying "Re: [#INC…]" isn't one
    auto = ack or any(w in subj for w in ("automatic reply", "auto reply", "autoreply", "auto-reply", "out of office",
                                          "away from", "annual leave"))
    lead_email = (lead_email or "").lower()
    found = [e.lower().strip(".") for e in _EMAIL_RE.findall(text or "")]
    others = [e for e in dict.fromkeys(found) if e != lead_email and not any(d in e for d in OUR_DOMAINS)
              and not e.split("@")[0].startswith(ROLE_SENDERS)]
    moved = any(w in both for w in _MOVED)
    if moved and others:
        same_dom = [e for e in others if lead_email and e.split("@")[-1] == lead_email.split("@")[-1]]
        return "New email", (same_dom or others)[0]
    if moved:
        return "Left / not monitored", ""
    # Opt-outs often say it in the subject line alone ("No thanks", "Unsubscribe"). Ours never contain these words.
    if not auto and (any(w in body for w in _OPTOUT) or any(w in subj_own for w in _OPTOUT)):
        return "Opt-out", ""
    if auto or any(w in both for w in _OOO) or any(w in body for w in _AUTO_ACK_BODY):
        return "Out of office", ""
    if any(w in body for w in _OPTOUT):
        return "Opt-out", ""
    return "Reply", ""


DEFAULT_ACTION = {"Bounced": "Do not email", "Opt-out": "Do not contact", "New email": "Update email",
                  "Left / not monitored": "Do not email", "Out of office": "Dismiss", "Reply": "Dismiss"}
KIND_ICON = {"Bounced": "↩️", "Opt-out": "⛔", "New email": "✉️", "Left / not monitored": "🚪", "Out of office": "🏖",
             "Reply": "💬"}
KIND_LABEL = {"Out of office": "Out of office / auto-reply"}
KIND_RANK = {"Opt-out": 0, "New email": 1, "Left / not monitored": 2, "Reply": 3, "Out of office": 4}


def read_replies(items: List[Dict[str, Any]], store: Dict[str, Any], progress=None) -> List[str]:
    """Opens each reply in Zoho, keeps just the new part and sorts it. Returns errors (those stay unread)."""
    errs: List[str] = []
    for n, it in enumerate(items, 1):
        mod, rid = it["record"].split("/", 1)
        try:
            text = strip_quoted(reply_content(mod, rid, it["message_id"], it["owner"]))
        except ZohoError as exc:
            errs.append(str(exc))
        else:
            kind, new_email = classify_reply(it["subject"], text, it["email"])
            store["replies"][it["key"]] = {"kind": kind, "new_email": new_email,
                                          "snippet": " ".join(text.split())[:220], "at": datetime.now(UK).isoformat()}
        if progress:
            progress(n / len(items), f"Reading replies · {n:,} of {len(items):,}")
    return errs


def group_by_lead(items: List[Dict[str, Any]]) -> List[Dict[str, Any]]:
    """One row per lead for replies: the strongest one wins (an opt-out beats a ticket acknowledgement)."""
    out, by_rec = [], {}
    for i in items:
        if i["kind"] == "Bounced":
            out.append(dict(i, keys=[i["key"]]))
            continue
        cur = by_rec.get(i["record"])
        if cur is None:
            by_rec[i["record"]] = dict(i, keys=[i["key"]], n=1)
            continue
        cur["keys"].append(i["key"])
        cur["n"] += 1
        if KIND_RANK.get(i["kind"], 9) < KIND_RANK.get(cur["kind"], 9):
            keep = cur["keys"], cur["n"]
            by_rec[i["record"]] = dict(i, keys=keep[0], n=keep[1])
    for g in by_rec.values():
        if g["n"] > 1:
            g["detail"] = f"{g['detail']}  (+{g['n'] - 1} more {'reply' if g['n'] == 2 else 'replies'})"
        out.append(g)
    return out


def zoho_api(method: str, path: str, params: Optional[Dict[str, Any]] = None,
             body: Optional[Dict[str, Any]] = None) -> Dict[str, Any]:
    """One Zoho CRM v8 call with this app's key (retries a busy or expired sign-in)."""
    stt = _zoho_state()
    resp = None
    for attempt in range(3):
        api = stt["api"] or (stt.get("creds") or {}).get("api") or "https://www.zohoapis.eu"
        try:
            tok = zoho_token(attempt > 0 and resp is not None and resp.status_code == 401, stt)
            resp = requests.request(method, f"{api}/crm/v8{path}", params=params, json=body, timeout=25,
                                    headers={"Authorization": f"Zoho-oauthtoken {tok}"})
        except requests.exceptions.RequestException as exc:
            raise ZohoError(f"Couldn't reach Zoho CRM ({exc.__class__.__name__}).")
        if resp.status_code == 429:
            time.sleep(2 + attempt * 2)
            continue
        if resp.status_code != 401:
            break
    if resp is None or resp.status_code == 204:
        return {}
    try:
        data = resp.json()
    except ValueError:
        data = {}
    if resp.status_code >= 400:
        code = str(data.get("code") or "")
        if code in ("OAUTH_SCOPE_MISMATCH", "NO_PERMISSION"):
            raise ZohoError("SCOPE: This app's Zoho key can't make changes yet. Renew it once with the new scope in"
                            " '🔑 Zoho key: set up or renew' above, replace ZOHO_REFRESH_TOKEN in Secrets and reboot.")
        raise ZohoError(f"Zoho CRM error ({code or resp.status_code}): {data.get('message', '')}".strip())
    rows = data.get("data") if isinstance(data.get("data"), list) else None
    if rows and isinstance(rows[0], dict) and str(rows[0].get("status", "success")).lower() not in ("success",):
        r0 = rows[0]
        if r0.get("code") in ("OAUTH_SCOPE_MISMATCH", "NO_PERMISSION"):
            raise ZohoError("SCOPE: This app's Zoho key can't make changes yet. Renew it with the new scope.")
        raise ZohoError(f"Zoho CRM error: {r0.get('message') or r0.get('code') or 'not saved'}")
    return data


def reply_content(module: str, rid: str, message_id: str, owner: str) -> str:
    """The text of one synced reply (Zoho's View Email)."""
    data = zoho_api("GET", f"/{module}/{rid}/Emails/{message_id}", params={"user_id": owner} if owner else None)
    em = (data.get("Emails") or data.get("email_related_list") or [{}])[0] or {}
    return html_to_text(em.get("content") or em.get("summary") or "")


def apply_clean(module: str, rid: str, action: str, old_email: str, new_email: str, why: str, who: str) -> None:
    """Makes the approved change in Zoho, with a note saying what and why."""
    if module not in ("Leads", "Contacts"):
        raise ZohoError(f"{module} records are changed in Zoho itself (open it with the link).")
    stamp = datetime.now(UK).strftime("%d %b %Y %H:%M")
    if action == "Update email":
        new_email = (new_email or "").strip()
        if not _EMAIL_RE.fullmatch(new_email):
            raise ZohoError(f"'{new_email}' isn't a valid email address.")
        zoho_api("PUT", f"/{module}", body={"data": [{"id": rid, "Email": new_email}]})
        title, text = "Email address updated", (f"Email changed from {old_email} to {new_email} by {who} via Lead"
                                                f" Overview on {stamp}.\nWhy: {why}")
    elif action in ("Do not email", "Do not contact"):
        tag = TAG_DNC if action == "Do not contact" else (TAG_BOUNCED if why.startswith("Bounced") else TAG_NO_EMAIL)
        zoho_api("PUT", f"/{module}", body={"data": [{"id": rid, "Email_Opt_Out": True}]})
        try:
            zoho_api("POST", f"/{module}/{rid}/actions/add_tags", body={"tags": [{"name": tag}], "over_write": False})
        except ZohoError as exc:
            raise ZohoError(f"opted out of email, but the '{tag}' tag wasn't added ({exc})")
        title, text = (f"{action} ({old_email})",
                       f"Marked '{action}' by {who} via Lead Overview on {stamp}: opted out of email and tagged '{tag}'."
                       f"\nWhy: {why}")
    else:
        return
    note = {"Note_Title": title, "Note_Content": text, "Parent_Id": {"module": {"api_name": module}, "id": rid}}
    try:
        zoho_api("POST", f"/{module}/{rid}/Notes", body={"data": [note]})
    except ZohoError:
        pass  # The change itself went through; a missing note isn't worth stopping for


def _clean_store() -> Tuple[str, str, str]:
    repo, _p, token = _eng_store()
    return repo, _secret("GITHUB_CLEANSE_PATH", "lead_cleanup_log.json"), token


def load_clean_store() -> Dict[str, Any]:
    if "clean_store" in st.session_state:
        return st.session_state["clean_store"]
    repo, path, token = _clean_store()
    data, _status = _fetch_log(repo, path, _secret("GITHUB_BRANCH", "main"), token)
    data = data if isinstance(data, dict) else {}
    data.setdefault("handled", {})
    data.setdefault("replies", {})
    st.session_state["clean_store"] = data
    return data


def save_clean_store(data: Dict[str, Any]) -> Optional[str]:
    """Saves what's been handled and the replies already read, so nobody does them twice."""
    st.session_state["clean_store"] = data
    repo, path, token = _clean_store()
    if not (repo and token):
        return "GITHUB_REPO / GITHUB_TOKEN aren't set, so the clean-up log can't be saved."
    url = f"https://api.github.com/repos/{repo}/contents/{path}"
    headers = {"Authorization": f"Bearer {token}", "Accept": "application/vnd.github+json", "X-GitHub-Api-Version": "2022-11-28"}
    branch = _secret("GITHUB_BRANCH", "main")
    content = base64.b64encode(json.dumps(data, separators=(",", ":")).encode("utf-8")).decode("ascii")
    resp = None
    try:
        for _attempt in range(3):
            cur = requests.get(url, headers=headers, params={"ref": branch}, timeout=15)
            body = {"message": "Lead Overview: clean-up log", "content": content, "branch": branch}
            if cur.status_code == 200:
                body["sha"] = cur.json().get("sha")
            resp = requests.put(url, headers=headers, json=body, timeout=30)
            if resp.status_code in (200, 201):
                return None
            if resp.status_code not in (409, 422):
                break
    except requests.exceptions.RequestException as exc:
        return f"Couldn't reach GitHub ({exc.__class__.__name__})."
    return f"GitHub error {resp.status_code if resp is not None else '?'}."


def cleanup_items(sends: List[Dict[str, Any]], records: Dict[str, Any], eng_df: pd.DataFrame,
                  store: Dict[str, Any]) -> List[Dict[str, Any]]:
    """Everything that may need fixing: bounced addresses, and replies synced into Zoho after one of our sends."""
    latest: Dict[str, Dict[str, Any]] = {}
    first_sent: Dict[str, datetime] = {}
    for x in sends:
        rk = f"{x['module']}/{x['id']}"
        if rk not in latest or x["sent"] > latest[rk]["sent"]:
            latest[rk] = x
        first_sent[rk] = min(first_sent.get(rk, x["sent"]), x["sent"])
    items: List[Dict[str, Any]] = []
    if eng_df is not None and not eng_df.empty:
        for _, r in eng_df[eng_df["Bounced"]].iterrows():
            key = f"{r['Record']}|bounce|{r['Email']}"
            items.append({"key": key, "kind": "Bounced", "record": r["Record"], "firm": r["Firm"], "email": r["Email"],
                          "when": r["Bounced at"] if r["Bounced at"] is not None and not pd.isna(r["Bounced at"]) else r["Sent"],
                          "detail": r["Reason"] or "Bounced", "new_email": "", "zoho": r["Zoho"], "app": r["App"]})
    for rk, v in records.items():
        if rk not in latest or not isinstance(v, dict):
            continue
        s = latest[rk]
        for e in v.get("emails") or []:
            if not is_reply(e) or not e.get("message_id"):
                continue
            when = parse_when(e.get("time"))
            if when and when < first_sent[rk] - timedelta(hours=1):
                continue  # Older mail, not a reply to our campaigns
            key = f"{rk}|{e['message_id']}"
            info = dict((store.get("replies") or {}).get(key) or {})
            if info.get("new_email") and info["new_email"].split("@")[0].startswith(ROLE_SENDERS):
                info.update(kind="Left / not monitored", new_email="")  # e.g. postmaster@ picked up from a bounce
            kind = info.get("kind") or classify_reply(e.get("subject") or "", e.get("summary") or "", s["to"])[0]
            if kind == "Reply":  # Sorted before the subject line counted: look again
                kind = classify_reply(e.get("subject") or "", info.get("snippet") or e.get("summary") or "", s["to"])[0]
            items.append({"key": key, "kind": kind, "record": rk, "firm": s["firm"], "email": s["to"], "when": when,
                          "subject": e.get("subject") or "",
                          "detail": (e.get("subject") or "") + (" · " + info["snippet"] if info.get("snippet") else ""),
                          "new_email": info.get("new_email") or "", "zoho": zoho_url(s["module"], s["id"]),
                          "app": s["app"], "read": bool(info), "message_id": e["message_id"], "owner": e.get("owner") or ""})
    handled = store.get("handled") or {}
    return [i for i in items if i["key"] not in handled]


def render_zoho_connect() -> None:
    have_client = bool(_secret("ZOHO_CLIENT_ID") and _secret("ZOHO_CLIENT_SECRET"))
    render_html('<div style="font-size:.9rem;line-height:1.6;color:var(--muted)">'
                "See who opened, clicked or bounced, straight from Zoho's own email tracking (the same data behind"
                " Zoho Signals), and the replies synced from the hello@ inbox. One-off setup. The app only changes Zoho"
                " when you approve a fix on the Clean-up page (new email, do not email, do not contact).</div>")
    if not have_client:
        st.info("Add **ZOHO_CLIENT_ID** and **ZOHO_CLIENT_SECRET** to this app's Secrets (copy them from Lead Revival's"
                " Secrets), save, then come back here to finish connecting.")
        return
    render_html('<div style="font-size:.86rem;line-height:1.6;color:var(--muted);margin-top:8px">'
                "<b>1.</b> In <b>api-console.zoho.eu</b>, open the Self Client and go to <b>Generate Code</b>.<br>"
                "<b>2.</b> Paste the scope below, pick <b>10 minutes</b>, add any description and click <b>Create</b>.<br>"
                "<b>3.</b> Copy the code (starts <b>1000.</b>), paste it here and click Connect. Be quick: codes expire.</div>")
    st.code(ZOHO_SCOPE, language=None)
    with st.form("zoho_setup", border=False):
        z1, z2 = columns([2.2, 1])
        code = z1.text_input("Code from Zoho", type="password", placeholder="1000.xxxxxxxx…")
        go = z2.form_submit_button("Connect Zoho", type="primary", **FULL_WIDTH)
    if go:
        if not code.strip():
            st.warning("Paste the code from Zoho first.")
        else:
            with st.spinner("Asking Zoho for a permanent key…"):
                st.session_state["zoho_setup_result"] = zoho_exchange_code(code)
    res = st.session_state.get("zoho_setup_result") or {}
    if res.get("error"):
        st.error(res["error"])
    elif res.get("refresh_token"):
        st.success("Connected. Last step: copy this line into this app's Streamlit Secrets, save, then reboot the app.")
        st.code(f'ZOHO_REFRESH_TOKEN = "{res["refresh_token"]}"', language=None)
        st.caption("It's shown only here and isn't saved anywhere else, so don't share it in emails or chats.")


with st.container(key="card-eng"):
    section_header("02", "Engagement", "Opens, clicks and bounces on emails sent from Zoho, with who to call first.")
    if not zoho_configured():
        render_zoho_connect()
    else:
        e1, e2, e3 = columns([1.3, 1.6, 1])
        eng_period = e1.radio("Period", ["Last 7 days", "Last 30 days"], horizontal=True, key="eng_period")
        pick_eng_apps = e2.multiselect("App", list(APPS), default=[], placeholder="All apps", key="eng_apps")
        span_days = 7 if eng_period == "Last 7 days" else ENG_DAYS
        sends = engagement_sends(logs, datetime.now(UK) - timedelta(days=ENG_DAYS))
        capped = len(sends) > ENG_MAX
        sends = sends[:ENG_MAX]
        saved, saved_status = load_saved_engagement()
        records: Dict[str, Any] = dict(saved.get("records") or {})
        eng_err: Optional[str] = None

        # What a check needs to ask Zoho about: sends in the chosen period, plus any never checked before.
        # Older sends keep their saved result (opens and clicks almost all happen in the first few days),
        # and bounces are final, so those are never asked about again.
        def _rk(x: Dict[str, Any]) -> str:
            return f"{x['module']}/{x['id']}"

        _saved_emails = {tuple(k.split("/", 1)): v.get("emails") or [] for k, v in records.items()
                         if isinstance(v, dict) and "/" in k}
        _pre = build_engagement(sends, _saved_emails)
        _bounced = (set(_pre.groupby("Record")["Bounced"].all().loc[lambda b: b].index)  # Every email to it bounced
                    if not _pre.empty else set())
        _cutoff = datetime.now(UK) - timedelta(days=span_days)
        to_check = [x for x in sends if (x["sent"] >= _cutoff or _rk(x) not in records) and _rk(x) not in _bounced]
        n_check = len({_rk(x) for x in to_check})
        recheck = e3.button(f"↻  Check Zoho ({n_check:,} records)", key="eng_recheck", **FULL_WIDTH,
                            disabled=not n_check,
                            help=f"Reads the latest opens, clicks and bounces from Zoho for emails sent in the"
                                 f" {eng_period.lower()} (plus any not checked before), and saves them for everyone."
                                 " Older emails keep their last result. Pick Last 30 days to refresh those too.")
        if recheck:  # Only ever asks Zoho when the button is clicked
            bar = st.empty()

            def _prog(frac: float, text: str) -> None:
                bar.progress(min(frac, 1.0), text=text)

            with st.spinner(f"Checking {n_check:,} records in Zoho…"):
                fresh, eng_err = load_engagement(to_check, force=True, progress=_prog)
            bar.empty()
            if fresh:
                stamp = time.time()
                for (m, i), em in fresh.items():
                    records[f"{m}/{i}"] = {"t": stamp, "emails": [_slim(e) for e in em]}
                keep = {f"{x['module']}/{x['id']}" for x in sends}  # Drop records older than the 30 days
                records = {k: v for k, v in records.items() if k in keep}
                new_saved = {"checked_at": datetime.now(UK).isoformat(timespec="seconds"),
                             "checked_by": st.session_state.get("eng_who", ""), "records": records}
                st.session_state["eng_saved"] = new_saved
                save_err = save_engagement(new_saved)
                _fetch_log.clear()
                st.session_state["eng_msg"] = (
                    ("warning", f"Checked, but not saved to GitHub: {save_err}. It shows until you leave the page.")
                    if save_err else ("success", f"Checked {len(fresh):,} records in Zoho and saved for everyone."))
                st.session_state.pop("clean_auto_tried", None)  # Read any new replies straight away
                if not eng_err:
                    st.rerun()  # Redraw with the new results (and an up-to-date count on the button)
                saved = new_saved
        _msg = st.session_state.pop("eng_msg", None)
        if _msg:
            (st.warning if _msg[0] == "warning" else st.success)(_msg[1])
        key_problem = bool(eng_err and "KEY: " in eng_err)
        if eng_err:
            (st.error if key_problem else st.warning)(eng_err.replace("KEY: ", ""))
        # Set up or renew this app's own Zoho key; opens by itself when the key is the problem
        with st.expander("🔑  Zoho key: set up or renew", expanded=key_problem):
            render_zoho_connect()
        eng_emails = {tuple(k.split("/", 1)): v.get("emails") or [] for k, v in records.items()
                      if isinstance(v, dict) and "/" in k}
        eng_df = build_engagement(sends, eng_emails)
        checked_at = parse_when(saved.get("checked_at"))
        unchecked = len({(x["module"], x["id"]) for x in sends} - set(eng_emails))
        if saved_status not in ("ok", "missing"):
            st.caption(f"⚠️ Couldn't read the saved check from GitHub ({saved_status}).")
        if checked_at:
            st.caption(f"Last checked in Zoho: {_when(checked_at)}"
                       + (f" · {unchecked:,} newer send{'s' if unchecked != 1 else ''} not checked yet."
                          " Click Check Zoho now to include them." if unchecked else " · up to date with every send."))
        if not sends:
            st.info("No emails sent from Zoho in the last 30 days yet. Only emails sent with the apps' **Send via Zoho**"
                    " button are tracked; drafts opened in Outlook aren't.")
        elif eng_df.empty:
            st.info("Not checked yet. Click **Check Zoho now** to read opens, clicks and bounces from Zoho. It takes a"
                    " minute or so, then it's saved, so the page opens instantly after that.")
        else:
            span = 7 if eng_period == "Last 7 days" else 30
            p_start = today - timedelta(days=span - 1)
            view_e = eng_df[eng_df["App"].isin(pick_eng_apps)] if pick_eng_apps else eng_df
            sent_day = view_e["Sent"].apply(lambda x: x.date())
            cur_e = view_e[sent_day >= p_start]
            r = eng_rates(cur_e)
            prev_r = eng_rates(view_e[(sent_day < p_start) & (sent_day >= p_start - timedelta(days=7))]) if span == 7 else None

            def _cmp(now_v: Optional[float], before: Optional[float], lower_better: bool = False) -> str:
                if prev_r is None or now_v is None or before is None or not prev_r["sent"]:
                    return '<div class="d flat">&nbsp;</div>'
                diff = round((now_v - before) * 100)
                good = (diff < 0) if lower_better else (diff > 0)
                return (f'<div class="d {"up" if good else "flat"}">{"+" if diff >= 0 else ""}{diff} pts vs previous week</div>')

            render_html(
                '<div class="lo-week">'
                f'<div class="c"><div class="v">{r["sent"]:,}</div><div class="l">Emails tracked</div>'
                f'<div class="d flat">{r["delivered"]:,} delivered</div></div>'
                f'<div class="c"><div class="v">{pct(r["open_rate"])}</div><div class="l">Open rate · {r["opened"]:,} opened</div>'
                f'{_cmp(r["open_rate"], prev_r and prev_r["open_rate"])}</div>'
                f'<div class="c"><div class="v">{pct(r["click_rate"])}</div><div class="l">Click rate · {r["clicked"]:,} clicked</div>'
                f'{_cmp(r["click_rate"], prev_r and prev_r["click_rate"])}</div>'
                f'<div class="c"><div class="v">{pct(r["bounce_rate"])}</div><div class="l">Bounce rate · {r["bounced"]:,} bounced</div>'
                f'{_cmp(r["bounce_rate"], prev_r and prev_r["bounce_rate"], lower_better=True)}</div>'
                "</div>"
            )
            missing = int((~cur_e["Found"]).sum())
            st.caption(f"{eng_period}, by the day each email was sent. Open and click rates are out of delivered emails."
                       " Opens are a guide, not exact: some email apps open images automatically, others block them."
                       + (f" {missing:,} send{'s' if missing != 1 else ''} couldn't be matched in Zoho (record deleted or merged), so"
                          + (" they're" if missing != 1 else " it's") + " left out." if missing else "")
                       + (f" Only the newest {ENG_MAX:,} sends are checked." if capped else ""))

            # By app and by brand
            def _breakdown(col: str, order: Optional[List[str]] = None) -> pd.DataFrame:
                out = []
                keys = order or sorted(cur_e[col].dropna().unique(), key=str.lower)
                for k in keys:
                    rr = eng_rates(cur_e[cur_e[col] == k])
                    if rr["sent"]:
                        out.append({col: k, "Tracked": rr["sent"], "Opened": pct(rr["open_rate"]),
                                    "Clicked": pct(rr["click_rate"]), "Bounced": f'{rr["bounced"]:,} ({pct(rr["bounce_rate"])})'})
                return pd.DataFrame(out, columns=[col, "Tracked", "Opened", "Clicked", "Bounced"])

            b1, b2 = st.columns(2)
            with b1:
                st.markdown("**By app**")
                by_app = _breakdown("App", list(APPS))
                by_app["App"] = by_app["App"].map({"Prospect Engine": "🔵 Prospect Engine", "Lead Revival": "🟠 Lead Revival",
                                                   "Customer Growth": "🟢 Customer Growth", "MY PA": "🟡 MY PA"})
                _table(by_app)
            with b2:
                st.markdown("**By brand** (the From address)")
                _table(_breakdown("Brand"))

            # Trend: first opens and clicks per day
            st.markdown(f"**Opens and clicks per day** · {eng_period.lower()}, by the day they happened")
            days = [p_start + timedelta(days=i) for i in range(span)]
            ev_rows = []
            for _, row in view_e.iterrows():
                if row["First open"] is not None and not pd.isna(row["First open"]):
                    ev_rows.append({"Day": row["First open"].date(), "Signal": "Opened"})
                if row["Last click"] is not None and not pd.isna(row["Last click"]):
                    ev_rows.append({"Day": row["Last click"].date(), "Signal": "Clicked"})
            evd = pd.DataFrame(ev_rows, columns=["Day", "Signal"])
            grid = pd.MultiIndex.from_product([days, ["Opened", "Clicked"]], names=["Day", "Signal"])
            trend = evd.groupby(["Day", "Signal"]).size().reindex(grid, fill_value=0).reset_index(name="Emails")
            trend["Label"] = pd.to_datetime(trend["Day"]).dt.strftime("%a %d %b")
            base = alt.Chart(trend).encode(
                x=alt.X("Label:N", sort=[d.strftime("%a %d %b") for d in days], title=None,
                        axis=alt.Axis(labelAngle=0, labelColor="#8C98B0", labelFontSize=11, domainColor="#2A3550", ticks=False,
                                      labelOverlap=True,
                                      labelExpr="split(datum.label, ' ')[0] + ' ' + split(datum.label, ' ')[1]")),
                y=alt.Y("Emails:Q", title=None, axis=alt.Axis(labelColor="#8C98B0", gridColor="#1F2A40", domain=False,
                                                              ticks=False, tickMinStep=1)),
                color=alt.Color("Signal:N", scale=alt.Scale(domain=["Opened", "Clicked"], range=[OPEN_COL, CLICK_COL]),
                                legend=alt.Legend(orient="top", title=None, labelColor="#E7EAF3", symbolType="circle")),
                tooltip=[alt.Tooltip("Label:N", title="Day"), alt.Tooltip("Signal:N"), alt.Tooltip("Emails:Q")],
            )
            tchart = (alt.layer(base.mark_line(strokeWidth=2, interpolate="monotone"),
                                base.mark_point(size=70, filled=True, stroke="#111827", strokeWidth=2))
                      .properties(height=200, background="transparent").configure_view(strokeWidth=0).configure(font="Inter"))
            try:
                st.altair_chart(tchart, width="stretch")
            except Exception:
                st.altair_chart(tchart, use_container_width=True)

            # Hot leads: opened or clicked recently, one row per record
            seen_day = view_e["Last seen"].apply(lambda x: x.date() if x is not None and not pd.isna(x) else None)
            hot = view_e[seen_day.apply(lambda d: bool(d) and d >= p_start) & ~view_e["Bounced"]]
            if not hot.empty:
                hot = (hot.sort_values("Last seen", ascending=False)
                       .groupby("Record", sort=False)
                       .agg({"Last seen": "max", "Firm": "first", "Contact": "first", "Email": "first", "Opens": "sum",
                             "Clicks": "sum", "Clicked": "max", "App": lambda a: ", ".join(dict.fromkeys(a)),
                             "Subject": "first", "Zoho": "first"})
                       .reset_index())
                hot["Signal"] = hot.apply(lambda x: f"🔥 Clicked ×{x['Clicks']}" if x["Clicked"] else
                                          (f"Opened ×{x['Opens']}" if x["Opens"] > 1 else "Opened"), axis=1)
                hot = hot.sort_values(["Clicked", "Opens", "Last seen"], ascending=[False, False, False])
            st.markdown(f"**🔥 Hot leads · who to call first** · {len(hot):,} opened or clicked in the {eng_period.lower()}")
            if hot.empty:
                st.caption("No opens or clicks in this period yet.")
            else:
                show_h = hot.copy()
                show_h["Last seen"] = show_h["Last seen"].apply(_when)
                _table(show_h, height=min(38 + 35 * len(show_h), 420),
                       column_order=["Signal", "Last seen", "Firm", "Contact", "Email", "App", "Subject", "Zoho"],
                       column_config={
                           "Signal": st.column_config.TextColumn("Signal", width=120),
                           "Last seen": st.column_config.TextColumn("Last opened / clicked", width=150),
                           "Firm": st.column_config.TextColumn("Firm / customer", width="medium"),
                           "Subject": st.column_config.TextColumn("Email subject", width="large"),
                           "Zoho": st.column_config.LinkColumn("Zoho", width="small", display_text="Open ↗")})
                hx = hot[["Signal", "Last seen", "Firm", "Contact", "Email", "App", "Subject", "Zoho"]].copy()
                hx["Last seen"] = hx["Last seen"].apply(lambda d: d.strftime("%Y-%m-%d %H:%M"))
                h1, _ = columns([1, 3])
                h1.download_button("⬇  Hot leads (.csv)", data=hx.to_csv(index=False).encode("utf-8-sig"),
                                   file_name=f"hot_leads_{today.isoformat()}.csv", mime="text/csv", key="dl_hot", **FULL_WIDTH)

            # Bounces: addresses to clean up in Zoho
            bounced = cur_e[cur_e["Bounced"]].sort_values("Sent", ascending=False)
            st.markdown(f"**↩️ Bounced · clean these up in Zoho** · {len(bounced):,} in the {eng_period.lower()}")
            if bounced.empty:
                st.caption("No bounces in this period.")
            else:
                show_b = bounced.copy()
                show_b["Bounced at"] = show_b.apply(lambda x: _when(x["Bounced at"]) or _when(x["Sent"]), axis=1)
                _table(show_b, height=min(38 + 35 * len(show_b), 360),
                       column_order=["Bounced at", "Email", "Firm", "Contact", "Reason", "App", "Zoho"],
                       column_config={
                           "Bounced at": st.column_config.TextColumn("Bounced", width=130),
                           "Email": st.column_config.TextColumn("Email address", width="medium"),
                           "Firm": st.column_config.TextColumn("Firm / customer", width="medium"),
                           "Reason": st.column_config.TextColumn("Why", width="large"),
                           "Zoho": st.column_config.LinkColumn("Zoho", width="small", display_text="Open ↗")})
                bx = bounced[["Sent", "Email", "Firm", "Contact", "Reason", "App", "Zoho"]].copy()
                bx["Sent"] = bx["Sent"].apply(lambda d: d.strftime("%Y-%m-%d %H:%M"))
                g1, _ = columns([1, 3])
                g1.download_button("⬇  Bounces (.csv)", data=bx.to_csv(index=False).encode("utf-8-sig"),
                                   file_name=f"bounces_{today.isoformat()}.csv", mime="text/csv", key="dl_bounce", **FULL_WIDTH)

# ---------------- Clean-up: bounces and replies ----------------
if zoho_configured() and "eng_df" in globals():
    with st.container(key="card-clean"):
        section_header("03", "Clean-up", "Bounces, opt-outs, new email addresses and out-of-office replies. Tick what to"
                       " fix and the app updates Zoho, so no app emails them again.")
        store = load_clean_store()
        items = cleanup_items(sends, records, eng_df, store)
        has_reply_data = any("sent" in e for v in records.values() if isinstance(v, dict)
                             for e in (v.get("emails") or []))
        unread = [i for i in items if i["kind"] != "Bounced" and not i.get("read")]
        auto_n = 60  # New replies are read automatically when the page opens (a handful of Zoho calls)
        if unread and not st.session_state.get("clean_auto_tried"):
            st.session_state["clean_auto_tried"] = True
            with st.spinner(f"Reading {min(len(unread), auto_n):,} new {'reply' if len(unread) == 1 else 'replies'} from Zoho…"):
                errs = read_replies(unread[:auto_n], store)
            serr = save_clean_store(store) if len(errs) < min(len(unread), auto_n) else None
            if errs:
                st.session_state["clean_msg"] = ("warning", f"{len(errs):,} new {'reply' if len(errs) == 1 else 'replies'}"
                                                 " couldn't be opened, so they're sorted on the subject line for now."
                                                 f" Zoho said: {errs[-1].replace('SCOPE: ', '')}")
            elif serr:
                st.session_state["clean_msg"] = ("warning", f"Replies sorted, but not saved to GitHub: {serr}")
            st.rerun()
        c1, c2 = columns([1, 2.4])
        if c1.button(f"📥  Read {len(unread):,} new {'reply' if len(unread) == 1 else 'replies'}", key="clean_read",
                     disabled=not unread, **FULL_WIDTH,
                     help="New replies are read automatically when the page opens. Use this for any left over (it reads"
                          " them all), or after clicking Check Zoho."):
            bar = st.progress(0.0, text="Reading replies…")
            errs = read_replies(unread, store, lambda f, t: bar.progress(min(f, 1.0), text=t))
            bar.empty()
            serr = save_clean_store(store)
            st.session_state["clean_msg"] = (
                ("warning", f"{len(errs):,} of {len(unread):,} replies couldn't be opened, so they're sorted on their subject"
                            f" line for now and will be read next time. Zoho said: {errs[-1].replace('SCOPE: ', '')}")
                if errs else
                ("warning", f"Sorted, but not saved to GitHub: {serr}") if serr else
                ("success", f"Read and sorted {len(unread):,} replies."))
            st.rerun()
        c2.caption("Replies come from the hello@ inbox synced into Zoho, matched to the lead by email address."
                   " Click **Check Zoho** above first to pick up the newest ones."
                   + ("" if has_reply_data else " ⚠️ The saved check is from before replies were included: click"
                      " **Check Zoho** above once to bring them in."))
        _cm = st.session_state.pop("clean_msg", None)
        if _cm:
            (st.warning if _cm[0] == "warning" else st.success)(_cm[1])
        items = group_by_lead(items)
        counts = {k: sum(1 for i in items if i["kind"] == k) for k in KIND_ICON}
        st.session_state["clean_pending"] = sum(counts[k] for k in ("Bounced", "Opt-out", "New email", "Left / not monitored"))
        render_html('<div class="lo-week">' + "".join(
            f'<div class="c"><div class="v">{counts[k]:,}</div><div class="l">{KIND_ICON[k]} {k}</div></div>'
            for k in ("Bounced", "Opt-out", "New email", "Left / not monitored")) + "</div>")
        st.caption(f"Also: {counts['Out of office']:,} out of office or automatic replies such as ticket"
                   " acknowledgements (nothing to do) and {counts['Reply']:,} real"
                   " replies 💬 (worth a call).")
        if not items:
            st.info("Nothing to clean up. 🎉")
        else:
            order = {"Opt-out": 0, "New email": 1, "Left / not monitored": 2, "Bounced": 3, "Reply": 4, "Out of office": 5}
            items.sort(key=lambda i: (order.get(i["kind"], 9), -(i["when"].timestamp() if i["when"] else 0)))
            show_ooo = st.toggle("Show out-of-office and automatic replies", value=False, key="clean_ooo")
            view_i = [i for i in items if show_ooo or i["kind"] != "Out of office"]
        if items and not view_i:
            st.info("Only out-of-office replies are left, and there's nothing to do for those. Switch on **Show"
                    " out-of-office replies** to see or dismiss them.")
        elif items:
            cdf = pd.DataFrame([{
                "Fix": i["kind"] in ("Opt-out", "New email", "Bounced") and bool(i["new_email"] or i["kind"] != "New email"),
                "Type": f"{KIND_ICON.get(i['kind'], '')} {KIND_LABEL.get(i['kind'], i['kind'])}", "When": _when(i["when"]), "Firm": i["firm"],
                "Email": i["email"], "New email": i["new_email"], "Action": DEFAULT_ACTION.get(i["kind"], "Dismiss"),
                "Detail": i["detail"], "App": i["app"], "Zoho": i["zoho"], "key": i["key"]} for i in view_i],
                columns=["Fix", "Type", "When", "Firm", "Email", "New email", "Action", "Detail", "App", "Zoho", "key"])
            ed = st.data_editor(
                cdf, hide_index=True, num_rows="fixed", key=f"clean_ed_{len(store.get('handled') or {})}",
                height=min(38 + 35 * len(cdf), 460),
                column_order=["Fix", "Type", "When", "Firm", "Email", "Action", "New email", "Detail", "App", "Zoho"],
                disabled=["Type", "When", "Firm", "Email", "Detail", "App", "Zoho"],
                column_config={
                    "Fix": st.column_config.CheckboxColumn("Fix", width="small", help="Tick to apply the action"),
                    "Type": st.column_config.TextColumn("Type", width=150),
                    "Action": st.column_config.SelectboxColumn("Action", options=CLEAN_ACTIONS, width=130, required=True,
                                                               help="Dismiss: no change in Zoho, just clears it from"
                                                                    " this list."),
                    "New email": st.column_config.TextColumn("New email ✎", width="medium",
                                                             help="For Update email. Found in the reply; check it first."),
                    "Detail": st.column_config.TextColumn("Reason / reply", width="large"),
                    "Zoho": st.column_config.LinkColumn("Zoho", width="small", display_text="Open ↗")})
            picked = ed[ed["Fix"]]
            st.caption("Do not email: opts them out of email in Zoho (still callable). Do not contact: also tags them"
                       f" '{TAG_DNC}', which every app already leaves out. Update email: puts the new address on the"
                       " lead. Each change adds a note to the record.")
            a1, _ = columns([1, 2.4])
            if a1.button(f"✅  Apply {len(picked):,} ticked", type="primary", disabled=picked.empty, key="clean_apply",
                         **FULL_WIDTH):
                who = st.session_state.get("eng_who") or "the team"
                byk = {i["key"]: i for i in view_i}
                done, errs = 0, []
                bar = st.progress(0.0, text="Updating Zoho…")
                for n, (_, row) in enumerate(picked.iterrows(), 1):
                    it = byk.get(row["key"])
                    if not it:
                        continue
                    mod, rid = it["record"].split("/", 1)
                    why = (f"Bounced: {it['detail']}" if it["kind"] == "Bounced" else f"{it['kind']} reply: {it['detail']}")
                    try:
                        apply_clean(mod, rid, row["Action"], it["email"], str(row["New email"] or ""), why, who)
                        for _k in it.get("keys") or [it["key"]]:  # Every reply from this lead is dealt with
                            store["handled"][_k] = {"action": row["Action"], "kind": it["kind"], "record": it["record"],
                                                       "email": it["email"], "new_email": str(row["New email"] or ""),
                                                       "by": who, "at": datetime.now(UK).isoformat(timespec="seconds")}
                        done += 1
                    except ZohoError as exc:
                        errs.append(f"{it['firm'] or it['email']}: {str(exc).replace('SCOPE: ', '')}")
                        if str(exc).startswith("SCOPE: "):
                            break
                    bar.progress(n / len(picked), text=f"Updating Zoho · {n:,} of {len(picked):,}")
                bar.empty()
                serr = save_clean_store(store) if done else None
                msg = f"Done: {done:,} updated." + (f" {len(errs):,} not changed. {errs[-1]}" if errs else "") + (
                    f" (Log not saved to GitHub: {serr})" if serr else "")
                st.session_state["clean_msg"] = ("warning" if errs or serr else "success", msg)
                st.rerun()

# ---------------- Weekly summary ----------------
with st.container(key="card-week"):
    section_header("04", "Last 7 days summary", "Highlights only, no company names. Download the PDF or copy the text"
                   " into an email for the team.")
    _wc, _ = st.columns([1, 3])
    wk_end = _wc.date_input("Week ending", value=today, max_value=today, format="DD/MM/YYYY", key="wk_end",
                           help="Defaults to today, covering the last 7 days. Pick an earlier date for a past week.")
    try:
        _clean_for_week = load_clean_store() if zoho_configured() else None
    except Exception:
        _clean_for_week = None
    ws = week_stats(events, wk_end, eng_df, _clean_for_week)

    def _delta(now_v: int, before: int) -> str:
        txt = _change(now_v, before)
        return f'<div class="d {"up" if txt.startswith(("+", "new")) else "flat"}">{esc(txt)}</div>'

    render_html(
        '<div class="lo-week">'
        f'<div class="c"><div class="v">{ws["emails"]:,}</div><div class="l">Emails sent</div>{_delta(ws["emails"], ws["emails_prev"])}</div>'
        f'<div class="c"><div class="v">{ws["leads"]:,}</div><div class="l">New leads added to Zoho</div>{_delta(ws["leads"], ws["leads_prev"])}</div>'
        f'<div class="c"><div class="v">{(str(round(ws["via_zoho"] / ws["emails"] * 100)) + "%") if ws["emails"] else "–"}</div>'
        '<div class="l">Sent straight from Zoho</div><div class="d flat">Logged on every record</div></div>'
        f'<div class="c"><div class="v">{ws["busiest"].strftime("%a") if ws["busiest"] else "–"}</div><div class="l">Busiest day</div>'
        f'<div class="d flat">{ws["busiest_n"]:,} emails</div></div>'
        "</div>"
    )
    w1, w2 = st.columns([1, 2])
    with w1:
        try:
            pdf_bytes = weekly_pdf(ws)
            st.download_button("⬇  Download weekly summary (PDF)", data=pdf_bytes, type="primary",
                               file_name=f"Sales_automation_summary_{ws['start'].isoformat()}_to_{ws['end'].isoformat()}.pdf",
                               mime="application/pdf", **FULL_WIDTH)
        except Exception as exc:
            st.error(f"Couldn't build the PDF ({exc.__class__.__name__}).")
        st.caption(f"Covers {_rng(ws)}.")
    with w2:
        with st.expander("📋  Copy as text for an email", expanded=False):
            st.code(weekly_text(ws), language=None)

# ---------------- Quote survey tracker: each survey sent, matched to the answers that came back ----------------
_sv_sends, _sv_done_list = survey_links(logs)
if _sv_sends or _sv_done_list:
    with st.container(key="card-surveys"):
        n_done = sum(1 for x in _sv_sends if x["completed"])
        section_header("05", "Quote surveys",
                       f"{len(_sv_sends)} sent · {n_done} completed · {len(_sv_done_list)} forms received in total."
                       " Each survey email is matched to the answers that came back (by Zoho lead, then email).")
        _ev_sv = events[events["Activity"].isin(["Survey sent", "Survey completed"]) & events["When"].notna()].copy()
        _rate = f"{round(100 * n_done / len(_sv_sends))}%" if _sv_sends else "–"
        _today_s = int(((_ev_sv["Activity"] == "Survey sent") & _ev_sv["When"].apply(lambda d: on_day(d, today))).sum())
        _today_c = int(((_ev_sv["Activity"] == "Survey completed") & _ev_sv["When"].apply(lambda d: on_day(d, today))).sum())
        render_html(
            '<div class="lo-week">'
            f'<div class="c"><div class="v">{len(_sv_sends):,}</div><div class="l">Surveys sent</div><div class="d flat">{_today_s:,} today</div></div>'
            f'<div class="c"><div class="v">{len(_sv_done_list):,}</div><div class="l">Completed by customers</div><div class="d flat">{_today_c:,} today</div></div>'
            f'<div class="c"><div class="v">{_rate}</div><div class="l">Completion rate</div><div class="d flat">{n_done:,} of {len(_sv_sends):,} answered</div></div>'
            f'<div class="c"><div class="v">{len(_sv_sends) - n_done:,}</div><div class="l">Awaiting a reply</div><div class="d flat">Worth a follow-up call</div></div>'
            "</div>")
        _start14 = today - timedelta(days=13)
        _ev_sv["Day"] = _ev_sv["When"].apply(lambda d: d.date())
        _ev_sv = _ev_sv[_ev_sv["Day"] >= _start14]
        _ev_sv["Type"] = _ev_sv["Activity"].map({"Survey sent": "Sent", "Survey completed": "Completed"})
        _grid = pd.MultiIndex.from_product([[_start14 + timedelta(days=i) for i in range(14)], ["Sent", "Completed"]],
                                           names=["Day", "Type"])
        _sd = _ev_sv.groupby(["Day", "Type"]).size().reindex(_grid, fill_value=0).reset_index(name="Surveys")
        _sd["Label"] = pd.to_datetime(_sd["Day"]).dt.strftime("%a %d %b")
        _chart = (
            alt.Chart(_sd)
            .mark_bar(cornerRadiusTopLeft=3, cornerRadiusTopRight=3)
            .encode(
                x=alt.X("Label:N", sort=list(_sd.drop_duplicates("Label")["Label"]), title=None,
                        axis=alt.Axis(labelAngle=0, labelColor="#8C98B0", labelFontSize=11, domainColor="#2A3550", ticks=False,
                                      labelExpr="split(datum.label, ' ')[0] + ' ' + split(datum.label, ' ')[1]")),
                xOffset=alt.XOffset("Type:N", sort=["Sent", "Completed"]),
                y=alt.Y("Surveys:Q", title=None,
                        axis=alt.Axis(labelColor="#8C98B0", gridColor="#1F2A40", domain=False, ticks=False, tickMinStep=1)),
                color=alt.Color("Type:N", sort=["Sent", "Completed"],
                                scale=alt.Scale(domain=["Sent", "Completed"], range=["#38D6F5", "#34D399"]),
                                legend=alt.Legend(orient="top", title=None, labelColor="#E7EAF3", symbolType="square")),
                tooltip=[alt.Tooltip("Label:N", title="Day"), alt.Tooltip("Type:N"), alt.Tooltip("Surveys:Q")],
            )
            .properties(height=200, background="transparent")
            .configure_view(strokeWidth=0)
            .configure(font="Inter")
        )
        try:
            st.altair_chart(_chart, width="stretch")
        except Exception:
            st.altair_chart(_chart, use_container_width=True)
        trk = []
        for sd in _sv_sends:
            c = sd["completed"]
            trk.append({"Sent": sd["when"], "From": sd["app"], "Type": sd["kind"], "Firm": sd["firm"],
                        "Contact": sd["contact"], "Email": sd["email"],
                        "Status": "✅ Completed" if c else "⏳ Awaiting",
                        "Completed": c["when"] if c else None, "Answers": c["summary"] if c else "",
                        "Zoho": zoho_url("Leads", sd["lead_id"] or (c or {}).get("lead_id"))})
        for c in _sv_done_list:  # Forms that came in without a matching survey email (forwarded / direct link)
            if not c["send"]:
                trk.append({"Sent": None, "From": c["app"] or "Direct link", "Type": "-", "Firm": c["firm"],
                            "Contact": c["contact"], "Email": c["email"], "Status": "✅ Completed (no email found)",
                            "Completed": c["when"], "Answers": c["summary"], "Zoho": zoho_url("Leads", c["lead_id"])})
        tdf = pd.DataFrame(trk)
        t1, t2 = st.columns([1, 2])
        sv_pick = t1.selectbox("Show", ["All", "⏳ Awaiting", "✅ Completed"], key="sv_track_pick")
        if sv_pick != "All":
            tdf = tdf[tdf["Status"].str.startswith(sv_pick)]
        _fmt = lambda d: "" if d is None or pd.isna(d) else d.strftime("%d %b %H:%M")  # noqa: E731
        tdf = tdf.sort_values("Sent", ascending=False, na_position="first", key=lambda col: col.map(
            lambda d: d.timestamp() if d is not None and not pd.isna(d) else 9e12))
        tdf["Sent"] = tdf["Sent"].map(_fmt)
        tdf["Completed"] = tdf["Completed"].map(_fmt)
        _table(tdf, column_config={"Zoho": st.column_config.LinkColumn("Zoho", display_text="Open ↗", width=70),
                                   "Status": st.column_config.TextColumn("Status", width=150)})

# ---------------- Table ----------------

with st.container(key="card-table"):
    section_header("06", "All activity", "Newest first. Filter, search, then open any record in Zoho.")
    f1, f2, f3, f4 = st.columns([1, 1.3, 1.3, 1.4])
    with f1:
        period = st.selectbox("Period", ["Today", "Last 7 days", "Last 30 days", "This month", "All time"], index=4)
    with f2:
        pick_apps = st.multiselect("App", list(APPS) + [QUOTE_SURVEY], default=[], placeholder="All apps")
    with f3:
        acts = sorted(events["Activity"].unique())
        pick_acts = st.multiselect("Activity", acts, default=[], placeholder="All activity")
    with f4:
        q = st.text_input("Search", placeholder="Firm, contact, email or subject").strip().lower()

    view = events.copy()
    day_of = view["When"].apply(lambda d: d.date() if d else None)
    if period == "Today":
        view = view[day_of == today]
    elif period == "Last 7 days":
        view = view[day_of.apply(lambda d: bool(d) and d >= today - timedelta(days=6))]
    elif period == "Last 30 days":
        view = view[day_of.apply(lambda d: bool(d) and d >= today - timedelta(days=29))]
    elif period == "This month":
        view = view[day_of.apply(lambda d: bool(d) and d.year == today.year and d.month == today.month)]
    if pick_apps:
        view = view[view["App"].isin(pick_apps)]
    if pick_acts:
        view = view[view["Activity"].isin(pick_acts)]
    if q:
        hay = (view["Firm"] + " " + view["Contact"] + " " + view["Email"] + " " + view["Detail"] + " " + view["By"]).str.lower()
        view = view[hay.str.contains(q, regex=False)]

    st.caption(f"Showing {len(view):,} of {len(events):,} records.")
    show = view.copy()
    show["When"] = show["When"].apply(
        lambda d: "" if not d else d.strftime("Today %H:%M") if d.date() == today
        else d.strftime("%a %d %b %H:%M") if d.year == today.year else d.strftime("%d %b %Y"))
    show["App"] = show["App"].map({"Prospect Engine": "🔵 Prospect Engine", "Lead Revival": "🟠 Lead Revival",
                                   "Customer Growth": "🟢 Customer Growth", "MY PA": "🟡 MY PA",
                                   QUOTE_SURVEY: "🟣 Quote survey"}).fillna(show["App"])
    table_kwargs = dict(
        hide_index=True, height=min(38 + 35 * max(len(show), 1), 620),
        column_order=["When", "App", "Activity", "Firm", "Contact", "Email", "Detail", "By", "How", "Zoho"],
        column_config={
            "When": st.column_config.TextColumn("When", width=128),
            "App": st.column_config.TextColumn("App", width=165),
            "Activity": st.column_config.TextColumn("Activity", width=125),
            "Firm": st.column_config.TextColumn("Firm / customer", width="medium"),
            "Contact": st.column_config.TextColumn("Contact", width="small"),
            "Email": st.column_config.TextColumn("Email", width="medium"),
            "Detail": st.column_config.TextColumn("Subject / detail", width="large"),
            "By": st.column_config.TextColumn("By", width="small"),
            "How": st.column_config.TextColumn("How", width=150),
            "Zoho": st.column_config.LinkColumn("Zoho", width="small", display_text="Open ↗"),
        },
    )
    try:
        st.dataframe(show, width="stretch", **table_kwargs)
    except Exception:
        st.dataframe(show, use_container_width=True, **table_kwargs)
    d1, _ = columns([1, 3])
    with d1:
        export = view.copy()
        export["When"] = export["When"].apply(lambda d: d.strftime("%Y-%m-%d %H:%M") if d else "")
        st.download_button("⬇  Download these rows (.csv)", data=export.to_csv(index=False).encode("utf-8-sig"),
                           file_name=f"lead_overview_{today.isoformat()}.csv", mime="text/csv", **FULL_WIDTH)

# ==========================================
# SETUP (Streamlit Secrets)
#   APP_PASSWORD   = "choose-a-password"
#   GITHUB_TOKEN   = "github_pat_..."     # read access to the repo(s) the apps save to
#   GITHUB_REPO    = "sammyatt2010-hub/prospect-engine-data"
# Optional:
#   ZOHO_ORG       = "org20123456"        # from your Zoho address: crm.zoho.eu/crm/<this>/...
#   ZOHO_CLIENT_ID / ZOHO_CLIENT_SECRET   # same as Lead Revival; turns on the Engagement section
#   ZOHO_REFRESH_TOKEN                     # this app's own read-only key, from the one-off setup box
#   PE_GITHUB_REPO / LR_GITHUB_REPO / CG_GITHUB_REPO      # only if an app saves to a different repo
#   PE_GITHUB_TOKEN / LR_GITHUB_TOKEN / CG_GITHUB_TOKEN   # that app's own token, if GITHUB_TOKEN can't see its repo
#   GITHUB_LOG_PATH, GITHUB_ZOHO_LEADS_PATH, GITHUB_CRM_LOG_PATH, GITHUB_CG_LOG_PATH, GITHUB_CG_CAMPAIGN_PATH
#                                          # only if you changed a file name in one of the apps
# ==========================================
