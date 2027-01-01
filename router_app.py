import time
import threading
import subprocess
import platform
import requests
import webview
import urllib3
import os
import sys
import tempfile
from pathlib import Path
import socket
import types
import struct
import functools
import inspect
import traceback
from datetime import datetime, timedelta, timezone
import copy
import http.client
import ipaddress
import json
import hashlib
import re
import select
import ssl
from collections import deque
from urllib.parse import urlsplit
from backup_manager import TktBackupManager
from artifact_metadata import local_display, _timezone_label
from tkt_signing import (
    get_default_signing_identity, export_public_identity, import_public_identity,
    add_trusted_publisher, revoke_trusted_publisher, list_trusted_identities,
)
from artifact_shell_handler import register_tkt_property_handler

APP_VERSION = "1.1-dev.3"
SHELL_HANDLER_STATUS = register_tkt_property_handler()
SPEED_TEST_ENDPOINT = "https://speed.cloudflare.com"
DEFAULT_ROUTER_IP = "192.168.0.1"
GITHUB_REPOSITORY = "TheKingTermux/ira-zte-live-signal-charts"
GITHUB_RELEASES_API = f"https://api.github.com/repos/{GITHUB_REPOSITORY}/releases?per_page=30"

urllib3.disable_warnings(urllib3.exceptions.InsecureRequestWarning)

HTML_CONTENT = """
<!DOCTYPE html>
<html lang="id">
<head>
    <meta charset="UTF-8">
    <title>IRA ZTE MC8501 5G LIVE SIGNAL CHARTS</title>
    /* LOCAL_TAILWIND_CSS */
    <style>
        /* Router Details reuses the existing signal-criteria accordion animation. */
        /* Settings uses a bounded flex column; each tab owns its own scroll viewport. */
        #settingsBox { height:92vh; max-height:92vh; min-height:0; display:flex; flex-direction:column; }
                #settingsModal { overscroll-behavior: contain; }
        /* Closed settings must never intercept clicks/focus under the dashboard. */
        #settingsModal.pointer-events-none,
        #settingsModal.pointer-events-none * {
            pointer-events: none !important;
        }
        #settingsModal.pointer-events-none {
            visibility: hidden;
        }
        #settingsModal:not(.pointer-events-none) {
            visibility: visible;
        }
        #settingsBox { overscroll-behavior: contain; }
        #settingsContent, #settingsContent > .tab-pane { overscroll-behavior: contain; -webkit-overflow-scrolling: touch; touch-action: pan-y; }
#settingsContent { flex:1 1 0% !important; min-height:0; height:auto !important; max-height:none; overflow:hidden; position:relative; }
        #settingsContent > .tab-pane { position:absolute; inset:0; width:100%; height:100%; max-height:100%; min-height:0; overflow-x:hidden; overflow-y:auto !important; overscroll-behavior:contain; -webkit-overflow-scrolling:touch; scrollbar-gutter:stable; }
        #tab-monitoring { min-height:0; overflow-y:auto !important; overscroll-behavior:contain; }
        #app-body { height:100dvh; min-height:0; overflow:hidden; display:flex; flex-direction:column; }
        #dashboard-main.dashboard-scrollable { flex:1 1 0%; min-height:0; max-height:100%; overflow-x:hidden; overflow-y:auto !important; overscroll-behavior-y:contain; -webkit-overflow-scrolling:touch; scrollbar-gutter:stable; }
</style>
    <!-- Chart.js is embedded from the bundled local runtime asset. -->
    <script>/* LOCAL_CHART_RUNTIME */</script>
    <style>
        /* Subtle dropdown interaction; native option menus remain OS-rendered. */
        select { transform-origin: top center; transition: border-color 180ms ease, box-shadow 180ms ease, transform 180ms ease, background-color 180ms ease; }
        select:focus { transform: translateY(-1px); box-shadow: 0 0 0 2px rgb(34 211 238 / 12%); }
        select option { background: #020617; color: #e2e8f0; }
        .bell-arrival { animation: bell-arrival 700ms cubic-bezier(.2,.8,.2,1); }
        @keyframes bell-arrival {
            0% { transform: rotate(0) scale(1); filter: drop-shadow(0 0 0 rgb(248 113 113 / 0)); }
            18% { transform: rotate(-18deg) scale(1.12); }
            36% { transform: rotate(16deg) scale(1.16); filter: drop-shadow(0 0 8px rgb(248 113 113 / 75%)); }
            54% { transform: rotate(-10deg) scale(1.08); }
            72% { transform: rotate(7deg) scale(1.03); }
            100% { transform: rotate(0) scale(1); filter: drop-shadow(0 0 0 rgb(248 113 113 / 0)); }
        }
        @media (prefers-reduced-motion: reduce) { select { transition: none; } .bell-arrival { animation: none !important; } }

        .modal-transition {
            transition: opacity 0.25s ease-in-out, transform 0.25s ease-in-out;
        }
        .router-session-countdown-track {
            height: 4px; width: 100%; overflow: hidden; border-radius: 999px;
            background: rgb(148 163 184 / 0.2);
        }
        .router-session-countdown-bar {
            width: 100%; height: 100%; border-radius: inherit;
            background: linear-gradient(90deg, #f59e0b, #ef4444);
            transform-origin: left center;
        }
        .router-session-countdown-bar.is-counting {
            animation: routerSessionCountdown 10s linear forwards;
        }
        @keyframes routerSessionCountdown { from { transform: scaleX(1); } to { transform: scaleX(0); } }
        @media (prefers-reduced-motion: reduce) {
            .router-session-countdown-bar.is-counting { animation-duration: 10s; }
        }
        .accordion-content {
            transition: max-height 0.3s ease-in-out, opacity 0.3s ease-in-out;
            max-height: 0;
            opacity: 0;
            overflow: hidden;
        }
        .accordion-content.open {
            max-height: 300px;
            opacity: 1;
        }
        .router-details-content.open { max-height: 1400px; }
        #settingsBox {
            height: 92vh;
            max-height: 92vh;
            min-height: 0;
            transition: transform 0.25s ease-in-out;
        }
        #settingsContent {
            flex: 1 1 0%;
            min-height: 0;
            height: auto;
            max-height: none;
            overflow: hidden;
            position: relative;
        }
        .tab-pane {
            transition: opacity 0.24s cubic-bezier(0.22, 1, 0.36, 1), transform 0.24s cubic-bezier(0.22, 1, 0.36, 1);
            will-change: opacity, transform;
            scrollbar-gutter: stable;
        }
        @media (max-height: 600px) {
            #settingsContent { max-height: calc(92vh - 165px); }
        }
        @media (prefers-reduced-motion: reduce) {
            #settingsBox, #settingsContent, .tab-pane { transition-duration: 0.01ms; }
        }
        /* Mode terang: kartu tetap gelap (hampir solid) agar semua nilai terbaca;
           elemen yang langsung berada di atas latar terang diberi warna gelap. */
        .theme-light #app-title { color: #0e7490; }
        .theme-light #app-subtitle { color: #475569; }
        .theme-light .card-bg { background-color: rgb(15 23 42 / 0.96); }
        .theme-light #status-conn { background-color: #0f172a !important; border-color: #1e293b !important; }
        /* ===== Transisi tema gelap <-> terang ===== */
        body.theme-light { background-color: #f1f5f9; color: #0f172a; }
        ::view-transition-old(root), ::view-transition-new(root) { animation: none; mix-blend-mode: normal; }
        ::view-transition-old(root) { z-index: 1; }
        ::view-transition-new(root) { z-index: 2; }
        html.theme-vt *, html.theme-vt *::before, html.theme-vt *::after { transition: none !important; }
        html.theme-animating, html.theme-animating *, html.theme-animating *::before, html.theme-animating *::after {
            transition: background-color 0.7s cubic-bezier(0.4, 0, 0.2, 1), color 0.7s cubic-bezier(0.4, 0, 0.2, 1),
                        border-color 0.7s cubic-bezier(0.4, 0, 0.2, 1), fill 0.7s ease, stroke 0.7s ease, box-shadow 0.7s ease !important;
        }
        /* ===== Splash screen ===== */
        #splash {
            position: fixed; inset: 0; z-index: 200; display: flex; flex-direction: column;
            align-items: center; justify-content: center; gap: 16px; overflow: hidden; color: #e2e8f0;
            background: radial-gradient(circle at 50% 42%, #0b2a55 0%, #06122b 45%, #020617 100%);
            transition: opacity 0.55s ease, transform 0.55s ease, visibility 0.55s;
        }
        #splash.splash-hide { opacity: 0; transform: scale(1.04); visibility: hidden; pointer-events: none; }
        #splash .splash-grid {
            position: absolute; inset: 0; opacity: 0.9;
            background-image: linear-gradient(rgba(56,189,248,0.07) 1px, transparent 1px), linear-gradient(90deg, rgba(56,189,248,0.07) 1px, transparent 1px);
            background-size: 38px 38px;
            -webkit-mask-image: radial-gradient(circle at 50% 45%, #000 0%, transparent 72%);
            mask-image: radial-gradient(circle at 50% 45%, #000 0%, transparent 72%);
            animation: splashGrid 14s linear infinite;
        }
        #splash .splash-title {
            position: relative; font-size: 44px; line-height: 1; font-weight: 900; letter-spacing: 0.18em; padding-left: 0.18em;
            background: linear-gradient(180deg, #ffffff 10%, #7dd3fc 60%, #22d3ee 100%);
            -webkit-background-clip: text; background-clip: text; color: transparent;
            filter: drop-shadow(0 0 18px rgba(34,211,238,0.45));
            animation: splashTitle 0.9s cubic-bezier(0.2, 0.8, 0.2, 1) both;
        }
        #splash .splash-sub {
            position: relative; margin-top: -6px; font-size: 13px; font-weight: 700; letter-spacing: 0.42em; padding-left: 0.42em;
            text-transform: uppercase; color: #93c5fd; animation: splashRise 0.8s 0.35s cubic-bezier(0.2, 0.8, 0.2, 1) both;
        }
        #splash .splash-logo-wrap {
            position: relative; width: 168px; height: 168px; margin-top: 10px; opacity: 0;
            animation: splashLogo 0.85s 1s cubic-bezier(0.2, 0.9, 0.25, 1.15) forwards;
        }
        #splash .splash-logo {
            position: relative; width: 100%; height: 100%; border-radius: 26px; display: block;
            box-shadow: 0 0 36px rgba(34,211,238,0.5), 0 0 90px rgba(37,99,235,0.4);
            animation: splashFloat 3.4s ease-in-out 1.9s infinite;
        }
        #splash .splash-ring {
            position: absolute; inset: -12px; border-radius: 34px; border: 2px solid rgba(34,211,238,0.6); opacity: 0;
            animation: splashRing 2.4s ease-out 1.5s infinite;
        }
        #splash .splash-ring + .splash-ring { animation-delay: 2.7s; }
        #splash .splash-bars { position: relative; display: flex; gap: 5px; align-items: flex-end; height: 22px; opacity: 0; animation: splashRise 0.6s 1.3s both; }
        #splash .splash-bars span {
            width: 5px; border-radius: 2px; background: linear-gradient(#22d3ee, #2563eb);
            transform-origin: bottom; animation: splashBar 1s ease-in-out infinite;
        }
        #splash .splash-progress { position: relative; width: 210px; height: 3px; border-radius: 999px; background: rgba(148,163,184,0.22); overflow: hidden; opacity: 0; animation: splashRise 0.5s 1.2s both; }
        #splash .splash-progress i {
            display: block; height: 100%; width: 0; border-radius: 999px; background: linear-gradient(90deg, #22d3ee, #3b82f6);
            animation: splashFill var(--splash-hold, 3s) linear 1s forwards;
        }
        #splash .splash-loading { position: relative; font-size: 10px; letter-spacing: 0.3em; padding-left: 0.3em; color: #64748b; opacity: 0; animation: splashRise 0.6s 1.3s both; }
        #splash.splash-static .splash-title, #splash.splash-static .splash-sub, #splash.splash-static .splash-logo-wrap,
        #splash.splash-static .splash-bars, #splash.splash-static .splash-progress, #splash.splash-static .splash-loading {
            animation: none; opacity: 1; transform: none;
        }
        #splash.splash-static .splash-grid, #splash.splash-static .splash-logo, #splash.splash-static .splash-ring,
        #splash.splash-static .splash-bars span { animation: none; }
        #splash.splash-static .splash-ring { display: none; }
        #splash.splash-static .splash-progress i { animation: none; width: 100%; }
        @keyframes splashTitle { from { opacity: 0; letter-spacing: 0.55em; transform: translateY(-10px); } to { opacity: 1; letter-spacing: 0.18em; transform: none; } }
        @keyframes splashRise { from { opacity: 0; transform: translateY(12px); } to { opacity: 1; transform: none; } }
        @keyframes splashLogo { from { opacity: 0; transform: scale(0.6) rotate(-6deg); } to { opacity: 1; transform: scale(1) rotate(0); } }
        @keyframes splashFloat { 0%, 100% { transform: translateY(0); } 50% { transform: translateY(-6px); } }
        @keyframes splashRing { 0% { opacity: 0.7; transform: scale(0.96); } 100% { opacity: 0; transform: scale(1.45); } }
        @keyframes splashBar { 0%, 100% { transform: scaleY(0.35); } 50% { transform: scaleY(1); } }
        @keyframes splashFill { from { width: 0; } to { width: 100%; } }
        @keyframes splashGrid { from { background-position: 0 0; } to { background-position: 38px 38px; } }
        :root { --app-scroll-track: #0f172a; --app-scroll-thumb: #475569; }
        body.theme-light { --app-scroll-track: #f1f5f9; --app-scroll-thumb: #94a3b8; }
        * { scrollbar-width: thin; scrollbar-color: var(--app-scroll-thumb) var(--app-scroll-track); }
        *::-webkit-scrollbar { width: 8px; height: 8px; }
        *::-webkit-scrollbar-track { background: var(--app-scroll-track); border-radius: 999px; }
        *::-webkit-scrollbar-thumb { background: var(--app-scroll-thumb); border: 2px solid var(--app-scroll-track); border-radius: 999px; }
        #dashboard-main.dashboard-scrollable { flex: 1 1 0%; min-height: 0; overflow-x: hidden; overflow-y: auto; justify-content: flex-start; overscroll-behavior: contain; padding-right: 4px; scrollbar-gutter: stable; }
        #dashboard-main.dashboard-scrollable > * { flex-shrink: 0; }
        /* Data Router Tambahan uses the same simple accordion pattern as Kriteria Sinyal 5G. */
        #router-additional-data .overflow-x-auto { overscroll-behavior-x: contain; touch-action: pan-x pan-y; }
        #router-additional-content.open { max-height: 1400px; }
        /* Wadah grafik: lebar mengikuti kartu (tidak melebar keluar saat jendela dikecilkan). */
        .chart-container { position: relative; flex: 1 1 0%; width: 0; min-width: 0; max-width: 100%; overflow: hidden; }
        .chart-container.chart-full { flex: none; width: 100%; }
        .chart-container canvas { display: block; width: 100% !important; max-width: 100% !important; }
            .signal-history-chart-wrap { position: relative; height: 118px; min-width: 0; overflow: hidden; }
        .wifi-status-pill{display:inline-flex;align-items:center;gap:4px;padding:3px 8px;border-radius:999px;border:1px solid;font-size:9px;font-weight:800;letter-spacing:.04em;white-space:nowrap}.wifi-status-on{color:#6ee7b7;background:rgba(16,185,129,.12);border-color:rgba(16,185,129,.45);animation:wifiStatusGlow 2s ease-in-out infinite}.wifi-status-off{color:#fca5a5;background:rgba(239,68,68,.12);border-color:rgba(239,68,68,.45)}.wifi-status-unknown{color:#94a3b8;background:rgba(100,116,139,.12);border-color:rgba(100,116,139,.35)}@keyframes wifiStatusGlow{0%,100%{box-shadow:0 0 0 0 rgba(16,185,129,0)}50%{box-shadow:0 0 0 3px rgba(16,185,129,.12)}}
        .signal-history-chart-wrap canvas { position: relative; z-index: 1; width: 100% !important; height: 100% !important; }
</style>

<style id="pr-d-ux-styles">
/* All dashboard section titles remain visible, whether expanded or collapsed. */
#dashboard-main [data-ux-accordion-widget]>.ux-accordion-header,
#dashboard-main #router-additional-data>button,
#dashboard-main [data-ux-accordion-widget="signalCriteria"]>button{
 display:flex!important;max-height:54px!important;min-height:36px!important;opacity:1!important;
 pointer-events:auto!important;transform:none!important;padding:10px 12px!important;
 visibility:visible!important;overflow:visible!important;
}
#dashboard-main [data-ux-accordion-widget]>.ux-accordion-header{border-bottom:1px solid rgba(51,65,85,.45)}
#dashboard-main [data-ux-accordion-widget].ux-is-expanded{
 background:rgba(15,23,42,.72)!important;border:1px solid rgba(51,65,85,.55)!important;
 border-radius:14px!important;padding:0!important;
}
#dashboard-main [data-ux-accordion-widget]>.ux-accordion-header:focus-visible,
#dashboard-main #router-additional-data>button:focus-visible,
#dashboard-main [data-ux-accordion-widget="signalCriteria"]>button:focus-visible{
 outline:2px solid #22d3ee;outline-offset:-2px;
}

#router-additional-content.ux-dashboard-expanded,#accordion-content.ux-dashboard-expanded{max-height:5000px!important;opacity:1!important;overflow:hidden;transition:max-height 420ms cubic-bezier(.2,.75,.25,1),opacity 300ms ease}
#router-additional-content.ux-dashboard-collapsed,#accordion-content.ux-dashboard-collapsed{max-height:0!important;opacity:0!important;overflow:hidden;transition:max-height 360ms cubic-bezier(.2,.75,.25,1),opacity 260ms ease}
#router-additional-data,#accordion-content{transition:width 360ms cubic-bezier(.2,.75,.25,1),max-height 420ms cubic-bezier(.2,.75,.25,1)}
/* Unified, ultra-smooth dashboard accordion shells */
#dashboard-main [data-ux-accordion-widget]{position:relative;overflow:hidden;transition:background-color 720ms cubic-bezier(.16,1,.3,1),border-color 720ms cubic-bezier(.16,1,.3,1),box-shadow 720ms cubic-bezier(.16,1,.3,1),border-radius 720ms cubic-bezier(.16,1,.3,1),padding 720ms cubic-bezier(.16,1,.3,1)}
#dashboard-main [data-ux-accordion-widget]>.ux-accordion-header{width:100%;display:flex;align-items:center;justify-content:space-between;gap:1rem;padding:0;max-height:0;opacity:0;overflow:hidden;pointer-events:none;transform:translateY(-5px);border:0;background:transparent;color:#67e8f9;font-size:11px;font-weight:800;letter-spacing:.045em;text-align:left;transition:max-height 760ms cubic-bezier(.16,1,.3,1),opacity 680ms cubic-bezier(.16,1,.3,1),transform 760ms cubic-bezier(.16,1,.3,1),padding 760ms cubic-bezier(.16,1,.3,1)}
#dashboard-main [data-ux-accordion-widget].ux-is-collapsed>.ux-accordion-header{max-height:54px;opacity:1;pointer-events:auto;transform:translateY(0);padding:10px 12px}
#dashboard-main .ux-accordion-arrow{display:inline-block;color:#94a3b8;transition:transform 760ms cubic-bezier(.16,1,.3,1),color 680ms ease}
#dashboard-main [data-ux-accordion-content]{max-height:6000px;opacity:1;overflow:hidden;transform:translateY(0);transition:max-height 900ms cubic-bezier(.16,1,.3,1),opacity 700ms cubic-bezier(.16,1,.3,1),transform 900ms cubic-bezier(.16,1,.3,1)}
#dashboard-main [data-ux-accordion-content].ux-dashboard-collapsed{max-height:0!important;opacity:0;transform:translateY(-7px);pointer-events:none}
#dashboard-main [data-ux-accordion-widget].ux-is-collapsed{background:rgba(15,23,42,.94)!important;border:1px solid rgba(51,65,85,.78)!important;border-radius:14px!important;box-shadow:0 8px 22px rgba(0,0,0,.12)!important;padding:0!important}
#dashboard-main [data-ux-accordion-widget].ux-is-expanded{background:transparent!important;border-color:transparent!important;box-shadow:none!important;border-radius:0!important;padding:0!important}
#dashboard-main #router-additional-data.ux-is-expanded>button,#dashboard-main [data-ux-accordion-widget="signalCriteria"].ux-is-expanded>button{max-height:0!important;opacity:0!important;padding-top:0!important;padding-bottom:0!important;pointer-events:none;overflow:hidden;transition:max-height 760ms cubic-bezier(.16,1,.3,1),opacity 680ms ease,padding 760ms cubic-bezier(.16,1,.3,1)}
#dashboard-main #router-additional-data.ux-is-expanded{background:transparent!important;border-color:transparent!important;box-shadow:none!important}
#dashboard-main [data-ux-accordion-widget="signalCriteria"].ux-is-expanded{background:transparent!important;border-color:transparent!important;box-shadow:none!important}
#dashboard-main [data-ux-accordion-widget="signalCriteria"] #accordion-content{max-height:6000px!important;transition:max-height 900ms cubic-bezier(.16,1,.3,1),opacity 700ms ease}
#dashboard-main [data-ux-accordion-widget="signalCriteria"] #accordion-content.ux-dashboard-collapsed{max-height:0!important}
@media(prefers-reduced-motion:reduce){#dashboard-main [data-ux-accordion-widget],#dashboard-main [data-ux-accordion-widget] *{transition-duration:.01ms!important;animation-duration:.01ms!important}}
#dashboard-main.ux-compact{gap:.35rem!important}
#dashboard-main.ux-compact .card-bg{padding:.3rem .55rem!important;border-radius:.55rem!important}
#dashboard-main.ux-compact .chart-container{height:2.1rem!important}
#dashboard-main.ux-compact .space-y-4>*+*{margin-top:.45rem!important}
#dashboard-main [data-ux-hidden="1"]:not(.ux-widget-leave){display:none!important}
.ux-toolbar-btn{background:#0f172a;border:1px solid #334155;border-radius:.65rem;padding:.45rem .6rem;color:#cbd5e1;font-size:11px;white-space:nowrap;transition:background 160ms,border-color 160ms,color 160ms,transform 160ms}
.ux-toolbar-btn:hover{border-color:#06b6d4;color:#67e8f9}
#pr-d-dashboard-panel,#pr-d-notification-panel{position:fixed;inset:0;z-index:10000;background:rgba(2,6,23,.82);display:flex;align-items:center;justify-content:center;padding:1rem;opacity:0;transition:opacity 220ms cubic-bezier(.2,.75,.25,1)}
#pr-d-dashboard-panel[hidden],#pr-d-notification-panel[hidden]{display:none}
#pr-d-dashboard-panel.ux-open,#pr-d-notification-panel.ux-open{opacity:1}
.ux-dialog{width:min(620px,96vw);max-height:86vh;overflow:auto;background:#0f172a;border:1px solid #334155;border-radius:1rem;padding:1rem;box-shadow:0 24px 80px #0009;opacity:0;transform:translateY(12px) scale(.985);transition:opacity 240ms cubic-bezier(.2,.75,.25,1),transform 240ms cubic-bezier(.2,.75,.25,1)}
.ux-open .ux-dialog{opacity:1;transform:translateY(0) scale(1)}
.ux-widget-row,.ux-notice-row{display:flex;align-items:center;gap:.65rem;padding:.65rem;border:1px solid #263449;border-radius:.65rem;margin:.4rem 0;background:#0b1220;transition:background 180ms ease,border-color 180ms ease,transform 180ms ease}
.ux-widget-row label{flex:1;font-size:12px;color:#e2e8f0}
.ux-widget-row input[type=checkbox]{appearance:none;-webkit-appearance:none;width:18px;height:18px;flex:0 0 18px;border:1px solid #64748b;border-radius:5px;background:#020617;display:grid;place-content:center;cursor:pointer;transition:background 180ms ease,border-color 180ms ease,box-shadow 180ms ease,transform 180ms ease}
.ux-widget-row input[type=checkbox]::before{content:"";width:9px;height:5px;border-left:2px solid white;border-bottom:2px solid white;transform:rotate(-45deg) scale(0);transition:transform 160ms cubic-bezier(.2,.75,.25,1)}
.ux-widget-row input[type=checkbox]:checked{background:#0891b2;border-color:#22d3ee;box-shadow:0 0 0 3px rgba(34,211,238,.12);transform:scale(1.06)}
.ux-widget-row input[type=checkbox]:checked::before{transform:rotate(-45deg) scale(1)}
.ux-widget-row:has(input:checked){border-color:rgba(34,211,238,.55);background:rgba(8,145,178,.12)}
.ux-action{background:#1e293b;border:1px solid #475569;border-radius:.5rem;padding:.35rem .55rem;font-size:11px;color:#e2e8f0;transition:background 160ms,border-color 160ms,transform 160ms}
.ux-toolbar-btn:active,.ux-action:active{transform:scale(.96)}
.ux-action:disabled{opacity:.35}
#dashboard-main .ux-widget-enter{animation:prDUxFadeIn 260ms cubic-bezier(.2,.75,.25,1) both}
#dashboard-main .ux-widget-leave{animation:prDUxFadeOut 180ms cubic-bezier(.2,.75,.25,1) both;pointer-events:none}
#app-body{transition:padding 260ms cubic-bezier(.2,.75,.25,1)}
#dashboard-main{transition:gap 260ms cubic-bezier(.2,.75,.25,1),padding 260ms cubic-bezier(.2,.75,.25,1)}
#dashboard-main .chart-container{transition:height 260ms cubic-bezier(.2,.75,.25,1),width 260ms cubic-bezier(.2,.75,.25,1)}
#dashboard-main .card-bg{transition:opacity 220ms,transform 220ms,padding 260ms,border-radius 260ms,box-shadow 220ms}
#dashboard-main.ux-compact{transition:gap 260ms,padding 260ms}
#dashboard-main.ux-compact .card-bg{transition:all 260ms cubic-bezier(.2,.75,.25,1)}
.ux-notice-row{animation:prDUxFadeIn 220ms ease both}
body#app-body.ux-fullscreen{padding:0!important}
body.ux-fullscreen #dashboard-main{scrollbar-gutter:auto}
#pr-d-notification-list{overflow:auto;max-height:58vh}
#pr-d-notification-panel select{background:#020617;border:1px solid #334155;border-radius:.5rem;padding:.4rem;color:#e2e8f0;font-size:12px}
@keyframes prDUxFadeIn{from{opacity:0;transform:translateY(7px)}to{opacity:1;transform:translateY(0)}}
@keyframes prDUxFadeOut{from{opacity:1;transform:translateY(0)}to{opacity:0;transform:translateY(5px)}}
@media(prefers-reduced-motion:reduce){#pr-d-dashboard-panel,#pr-d-notification-panel,.ux-dialog,.ux-notice-row,.ux-widget-row,.ux-toolbar-btn,.ux-action,#dashboard-main .card-bg{animation:none!important;transition:none!important}}

/* PR D final accordion contract: headers and borders remain stable in every state. */
#dashboard-main [data-ux-accordion-widget]{
 border:1px solid rgba(51,65,85,.78)!important;border-radius:14px!important;
 transition:background-color 720ms cubic-bezier(.16,1,.3,1),border-color 720ms cubic-bezier(.16,1,.3,1),box-shadow 720ms cubic-bezier(.16,1,.3,1)!important;
}
#dashboard-main [data-ux-accordion-widget].ux-is-expanded{
 background:transparent!important;border-color:rgba(51,65,85,.78)!important;
 box-shadow:none!important;border-radius:14px!important;
}
#dashboard-main [data-ux-accordion-widget].ux-is-collapsed{
 background:rgba(15,23,42,.94)!important;border-color:rgba(51,65,85,.78)!important;
 box-shadow:0 8px 22px rgba(0,0,0,.12)!important;border-radius:14px!important;
}
#dashboard-main [data-ux-accordion-widget]>.ux-accordion-header,
#dashboard-main [data-ux-accordion-widget]>button[data-ux-accordion-toggle],
#dashboard-main #router-additional-data>button,
#dashboard-main [data-ux-accordion-widget="signalCriteria"]>button{
 display:flex!important;visibility:visible!important;opacity:1!important;
 pointer-events:auto!important;max-height:54px!important;min-height:38px!important;
 height:auto!important;padding:10px 12px!important;transform:none!important;
 overflow:visible!important;cursor:pointer;position:relative;z-index:2;
}
#dashboard-main [data-ux-accordion-widget]>.ux-accordion-header{
 width:100%;align-items:center;justify-content:space-between;gap:1rem;
 background:transparent;color:#67e8f9;border:0;font-size:11px;font-weight:800;
 letter-spacing:.045em;text-align:left;
}
#dashboard-main [data-ux-accordion-widget] #router-additional-content,
#dashboard-main [data-ux-accordion-widget] #accordion-content,
#dashboard-main [data-ux-accordion-content]{
 display:block!important;overflow:hidden;max-height:6000px;opacity:1;
 transition:max-height 900ms cubic-bezier(.16,1,.3,1),opacity 700ms ease,transform 900ms ease;
}
#dashboard-main [data-ux-accordion-widget] #router-additional-content.ux-dashboard-collapsed,
#dashboard-main [data-ux-accordion-widget] #accordion-content.ux-dashboard-collapsed,
#dashboard-main [data-ux-accordion-content].ux-dashboard-collapsed{
 max-height:0!important;opacity:0!important;transform:translateY(-7px);pointer-events:none;
}
#dashboard-main [data-ux-accordion-widget].ux-is-expanded>button{max-height:54px!important;opacity:1!important;padding:10px 12px!important;pointer-events:auto!important;visibility:visible!important}
/* Stable accordion header: preserve title and border in both states. */
#dashboard-main [data-ux-accordion-widget="routerAdditional"],
#dashboard-main [data-ux-accordion-widget="signalCriteria"]{
 position:relative;overflow:hidden;
 border:1px solid rgba(51,65,85,.78)!important;border-radius:14px!important;
 box-shadow:0 8px 22px rgba(0,0,0,.12)!important;
 transition:background-color 720ms cubic-bezier(.16,1,.3,1);
}
#dashboard-main [data-ux-accordion-widget="routerAdditional"].ux-is-expanded,
#dashboard-main [data-ux-accordion-widget="signalCriteria"].ux-is-expanded{background:transparent!important}
#dashboard-main [data-ux-accordion-widget="routerAdditional"].ux-is-collapsed,
#dashboard-main [data-ux-accordion-widget="signalCriteria"].ux-is-collapsed{background:rgba(15,23,42,.94)!important}
#dashboard-main [data-ux-accordion-widget="routerAdditional"]>button,
#dashboard-main [data-ux-accordion-widget="signalCriteria"]>button{
 display:flex!important;visibility:visible!important;opacity:1!important;pointer-events:auto!important;
 max-height:54px!important;min-height:38px!important;height:auto!important;
 padding:10px 12px!important;transform:none!important;overflow:visible!important;
 cursor:pointer;position:relative;z-index:2;
 transition:background-color 720ms cubic-bezier(.16,1,.3,1),color 250ms ease!important;
}
#dashboard-main [data-ux-accordion-widget="routerAdditional"].ux-is-expanded>button,
#dashboard-main [data-ux-accordion-widget="signalCriteria"].ux-is-expanded>button{
 max-height:54px!important;opacity:1!important;padding:10px 12px!important;
 pointer-events:auto!important;visibility:visible!important;
}
#dashboard-main [data-ux-accordion-widget="routerAdditional"] #router-additional-content,
#dashboard-main [data-ux-accordion-widget="signalCriteria"] #accordion-content{
 display:block!important;overflow:hidden;max-height:6000px;opacity:1;
 transition:max-height 900ms cubic-bezier(.16,1,.3,1),opacity 700ms cubic-bezier(.16,1,.3,1),transform 900ms cubic-bezier(.16,1,.3,1);
}
#dashboard-main [data-ux-accordion-widget="routerAdditional"] #router-additional-content.ux-dashboard-collapsed,
#dashboard-main [data-ux-accordion-widget="signalCriteria"] #accordion-content.ux-dashboard-collapsed{
 max-height:0!important;opacity:0!important;transform:translateY(-7px);pointer-events:none;
}
#dashboard-main [data-ux-accordion-widget="routerAdditional"] #router-additional-content.ux-dashboard-expanded,
#dashboard-main [data-ux-accordion-widget="signalCriteria"] #accordion-content.ux-dashboard-expanded{opacity:1!important;transform:translateY(0)}
#dashboard-main [data-ux-accordion-widget="routerAdditional"]>button:focus-visible,
#dashboard-main [data-ux-accordion-widget="signalCriteria"]>button:focus-visible{outline:2px solid #22d3ee;outline-offset:-2px}
@media(prefers-reduced-motion:reduce){
 #dashboard-main [data-ux-accordion-widget="routerAdditional"],
 #dashboard-main [data-ux-accordion-widget="routerAdditional"] *,
 #dashboard-main [data-ux-accordion-widget="signalCriteria"],
 #dashboard-main [data-ux-accordion-widget="signalCriteria"] *{transition-duration:.01ms!important}
}
/* PR D final accordion contract: headers and borders remain stable in every state. */
#dashboard-main [data-ux-accordion-widget]{
 border:1px solid rgba(51,65,85,.78)!important;border-radius:14px!important;
 transition:background-color 720ms cubic-bezier(.16,1,.3,1),border-color 720ms cubic-bezier(.16,1,.3,1),box-shadow 720ms cubic-bezier(.16,1,.3,1)!important;
}
#dashboard-main [data-ux-accordion-widget].ux-is-expanded{
 background:transparent!important;border-color:rgba(51,65,85,.78)!important;
 box-shadow:none!important;border-radius:14px!important;
}
#dashboard-main [data-ux-accordion-widget].ux-is-collapsed{
 background:rgba(15,23,42,.94)!important;border-color:rgba(51,65,85,.78)!important;
 box-shadow:0 8px 22px rgba(0,0,0,.12)!important;border-radius:14px!important;
}
#dashboard-main [data-ux-accordion-widget]>.ux-accordion-header,
#dashboard-main [data-ux-accordion-widget]>button[data-ux-accordion-toggle],
#dashboard-main #router-additional-data>button,
#dashboard-main [data-ux-accordion-widget="signalCriteria"]>button{
 display:flex!important;visibility:visible!important;opacity:1!important;
 pointer-events:auto!important;max-height:54px!important;min-height:38px!important;
 height:auto!important;padding:10px 12px!important;transform:none!important;
 overflow:visible!important;cursor:pointer;position:relative;z-index:2;
}
#dashboard-main [data-ux-accordion-widget]>.ux-accordion-header{
 width:100%;align-items:center;justify-content:space-between;gap:1rem;
 background:transparent;color:#67e8f9;border:0;font-size:11px;font-weight:800;
 letter-spacing:.045em;text-align:left;
}
#dashboard-main [data-ux-accordion-widget] #router-additional-content,
#dashboard-main [data-ux-accordion-widget] #accordion-content,
#dashboard-main [data-ux-accordion-content]{
 display:block!important;overflow:hidden;max-height:6000px;opacity:1;
 transition:max-height 900ms cubic-bezier(.16,1,.3,1),opacity 700ms ease,transform 900ms ease;
}
#dashboard-main [data-ux-accordion-widget] #router-additional-content.ux-dashboard-collapsed,
#dashboard-main [data-ux-accordion-widget] #accordion-content.ux-dashboard-collapsed,
#dashboard-main [data-ux-accordion-content].ux-dashboard-collapsed{
 max-height:0!important;opacity:0!important;transform:translateY(-7px);pointer-events:none;
}
#dashboard-main [data-ux-accordion-widget].ux-is-expanded>button{max-height:54px!important;opacity:1!important;padding:10px 12px!important;pointer-events:auto!important;visibility:visible!important}
</style>
</head>
<body id="app-body" class="bg-slate-950 text-slate-100 h-screen overflow-hidden p-4 flex flex-col justify-start select-none relative">
    <div class="hidden bg-slate-100 text-slate-900" aria-hidden="true"></div>
    <div id="splash" role="status" aria-live="polite" aria-label="Memuat IRA ZTE Live Signal Charts">
        <div class="splash-grid"></div>
        <div class="splash-title">IRA ZTE</div>
        <div class="splash-sub">Live Signal Charts</div>
        <div class="splash-logo-wrap">
            <span class="splash-ring"></span><span class="splash-ring"></span>
            <img class="splash-logo" alt="Logo IRA ZTE" src="data:image/png;base64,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">
        </div>
        <div class="splash-bars" aria-hidden="true">
            <span style="height:8px;animation-delay:0s"></span><span style="height:12px;animation-delay:0.12s"></span>
            <span style="height:16px;animation-delay:0.24s"></span><span style="height:20px;animation-delay:0.36s"></span>
            <span style="height:14px;animation-delay:0.48s"></span>
        </div>
        <div class="splash-progress" aria-hidden="true"><i></i></div>
        <div class="splash-loading">MEMUAT DASHBOARD</div>
    </div>
    
    <!-- Header -->
    <header class="flex justify-between items-center pb-2 border-b border-slate-800 gap-2 shrink-0 relative">
        <div>
            <h1 id="app-title" class="text-lg font-black tracking-wider text-cyan-400 flex items-center gap-2">
                <span class="relative flex h-2.5 w-2.5">
                  <span class="animate-ping absolute inline-flex h-full w-full rounded-full bg-cyan-400 opacity-75"></span>
                  <span class="relative inline-flex rounded-full h-2.5 w-2.5 bg-cyan-500"></span>
                </span>
                IRA ZTE MC8501 5G LIVE SIGNAL CHARTS
            </h1>
            <p id="app-subtitle" class="text-[10px] text-slate-400">Real-time Telemetry & Smart Network Diagnostic Dashboard</p>
        </div>
        <div class="flex items-center gap-2">
            <!-- Settings Button -->
            <button id="settings-gear-button" onclick="animateButton(this); openSettingsModal()" class="bg-slate-900 border border-slate-800 hover:border-cyan-500 p-2 rounded-xl text-cyan-400 flex items-center justify-center shadow-inner active:scale-95 transition-transform" title="Pengaturan & Ping Tool">
                ⚙️
            </button>
            <!-- Bell History Button -->
            <button onclick="animateButton(this); toggleHistoryModal()" class="relative bg-slate-900 border border-slate-800 hover:border-cyan-500 p-2 rounded-xl text-cyan-400 flex items-center justify-center shadow-inner active:scale-95 transition-transform" title="Riwayat Koneksi Jaringan">
                🔔
                <span id="bell-badge" class="absolute -top-1 -right-1 bg-red-500 text-white text-[9px] font-bold px-1.5 py-0.2 rounded-full hidden animate-pulse">0</span>
            </button>
            <div id="status-conn" class="text-[11px] font-medium bg-slate-900 border border-slate-800 px-3 py-1 rounded-xl text-slate-400 shadow-inner">
                Menghubungkan...
            </div>
        </div>
    </header>

    <!-- Floating Animated Notification Banner -->
    <div class="w-full flex justify-center shrink-0 my-1">
        <div id="floating-alert" class="hidden bg-orange-600/90 border border-orange-400 text-white px-4 py-1 rounded-xl shadow-2xl animate-bounce flex items-center gap-2 text-xs font-bold backdrop-blur-md z-40">
            <span id="floating-alert-text">⚠️ KONEKSI TOWER TERPUTUS!</span>
        </div>
    </div>

    <!-- Main Dashboard Grid -->
    <main id="dashboard-main" class="dashboard-scrollable space-y-2 flex-grow flex flex-col min-h-0">
        
        <!-- 4 Compact Horizontal Cards -->
        <div class="grid grid-cols-1 gap-2">
            
            <!-- RSRP Row Card -->
            <div class="card-bg bg-slate-900/80 border border-slate-800/80 px-3.5 py-1.5 rounded-xl shadow-md flex items-center justify-between gap-4">
                <div class="w-48 shrink-0 flex flex-col justify-center">
                    <div class="flex items-center justify-between">
                        <span class="text-[11px] font-semibold text-cyan-400 uppercase tracking-wider">5G RSRP</span>
                        <div id="status-rsrp" class="flex items-center gap-1 px-2 py-0.5 rounded-full bg-slate-800 border border-slate-700 text-[10px] font-semibold text-slate-300">
                            <span class="h-1.5 w-1.5 rounded-full bg-slate-500" id="dot-rsrp"></span>
                            <span id="text-rsrp">Memuat</span>
                        </div>
                    </div>
                    <span class="text-[9px] text-slate-400 -mt-0.5">Daya Terima Sinyal</span>
                    <div id="val-rsrp" class="text-base font-bold text-slate-100 leading-tight">- dBm</div>
                </div>
                <div class="chart-container h-12">
                    <canvas id="chartRsrp"></canvas>
                </div>
            </div>

            <!-- RSSI Row Card -->
            <div class="card-bg bg-slate-900/80 border border-slate-800/80 px-3.5 py-1.5 rounded-xl shadow-md flex items-center justify-between gap-4">
                <div class="w-48 shrink-0 flex flex-col justify-center">
                    <div class="flex items-center justify-between">
                        <span class="text-[11px] font-semibold text-cyan-400 uppercase tracking-wider">5G RSSI</span>
                        <div id="status-rssi" class="flex items-center gap-1 px-2 py-0.5 rounded-full bg-slate-800 border border-slate-700 text-[10px] font-semibold text-slate-300">
                            <span class="h-1.5 w-1.5 rounded-full bg-slate-500" id="dot-rssi"></span>
                            <span id="text-rssi">Memuat</span>
                        </div>
                    </div>
                    <span class="text-[9px] text-slate-400 -mt-0.5">Kekuatan Total & Derau</span>
                    <div id="val-rssi" class="text-base font-bold text-slate-100 leading-tight">- dBm</div>
                </div>
                <div class="chart-container h-12">
                    <canvas id="chartRssi"></canvas>
                </div>
            </div>

            <!-- RSRQ Row Card -->
            <div class="card-bg bg-slate-900/80 border border-slate-800/80 px-3.5 py-1.5 rounded-xl shadow-md flex items-center justify-between gap-4">
                <div class="w-48 shrink-0 flex flex-col justify-center">
                    <div class="flex items-center justify-between">
                        <span class="text-[11px] font-semibold text-cyan-400 uppercase tracking-wider">5G RSRQ</span>
                        <div id="status-rsrq" class="flex items-center gap-1 px-2 py-0.5 rounded-full bg-slate-800 border border-slate-700 text-[10px] font-semibold text-slate-300">
                            <span class="h-1.5 w-1.5 rounded-full bg-slate-500" id="dot-rsrq"></span>
                            <span id="text-rsrq">Memuat</span>
                        </div>
                    </div>
                    <span class="text-[9px] text-slate-400 -mt-0.5">Kualitas Sinyal</span>
                    <div id="val-rsrq" class="text-base font-bold text-slate-100 leading-tight">- dB</div>
                </div>
                <div class="chart-container h-12">
                    <canvas id="chartRsrq"></canvas>
                </div>
            </div>

            <!-- SINR / SNR Row Card -->
            <div class="card-bg bg-slate-900/80 border border-slate-800/80 px-3.5 py-1.5 rounded-xl shadow-md flex items-center justify-between gap-4">
                <div class="w-48 shrink-0 flex flex-col justify-center">
                    <div class="flex items-center justify-between">
                        <span class="text-[11px] font-semibold text-cyan-400 uppercase tracking-wider">5G SINR / SNR</span>
                        <div id="status-sinr" class="flex items-center gap-1 px-2 py-0.5 rounded-full bg-slate-800 border border-slate-700 text-[10px] font-semibold text-slate-300">
                            <span class="h-1.5 w-1.5 rounded-full bg-slate-500" id="dot-sinr"></span>
                            <span id="text-sinr">Memuat</span>
                        </div>
                    </div>
                    <span class="text-[9px] text-slate-400 -mt-0.5">Kebersihan Sinyal</span>
                    <div id="val-sinr" class="text-base font-bold text-slate-100 leading-tight">- dB</div>
                </div>
                <div class="chart-container h-12">
                    <canvas id="chartSinr"></canvas>
                </div>
            </div>

        </div>

            <!-- Internet Ping Card -->
            <div class="card-bg bg-slate-900/80 border border-slate-800/80 px-3.5 py-1.5 rounded-xl shadow-md flex items-center justify-between gap-4">
                <div class="w-48 shrink-0 flex flex-col justify-center">
                    <div class="flex items-center justify-between">
                        <span class="text-[11px] font-semibold text-cyan-400 uppercase tracking-wider">INTERNET PING</span>
                        <div id="status-ping" class="flex items-center gap-1 px-2 py-0.5 rounded-full bg-slate-800 border border-slate-700 text-[10px] font-semibold text-slate-300">
                            <span class="h-1.5 w-1.5 rounded-full bg-slate-500" id="dot-ping"></span>
                            <span id="text-ping">Menunggu</span>
                        </div>
                    </div>
                    <span id="ping-chart-title" class="text-[9px] text-slate-400 -mt-0.5">📈 Ping Latency</span>
                    <div id="val-ping" class="text-base font-bold text-slate-100 leading-tight">— ms</div>
                </div>
                <div class="chart-container h-12">
                    <canvas id="chartPing"></canvas>
                </div>
            </div>

        <!-- Tower Information Panel (Tanpa Animasi) -->
        <div class="card-bg bg-slate-900/90 border border-slate-800/80 p-2.5 rounded-xl shadow-md">
            <h2 class="text-xs font-bold text-cyan-400 mb-1.5 flex items-center gap-1.5">
                🗼 TOWER & NETWORK INFORMATION
            </h2>
            <div class="grid grid-cols-2 sm:grid-cols-4 lg:grid-cols-8 gap-2">
                
                <div class="sub-card bg-slate-950/60 p-2 rounded-lg border border-slate-800/60">
                    <div class="text-[9px] uppercase font-semibold text-slate-400">Router WAN Status</div>
                    <div id="tower-status-val" class="text-[11px] font-bold text-slate-400 mt-0.5 truncate" title="Diambil langsung dari current_wan_status">Menunggu data router…</div>
                </div>

                <div class="sub-card bg-slate-950/60 p-2 rounded-lg border border-slate-800/60">
                    <div class="text-[9px] uppercase font-semibold text-slate-400">Internet Status</div>
                    <div id="internet-status-val" class="text-[11px] font-bold text-emerald-400 mt-0.5 truncate">Normal</div>
                </div>

                <div class="sub-card bg-slate-950/60 p-2 rounded-lg border border-slate-800/60">
                    <div class="text-[9px] uppercase font-semibold text-slate-400">Cell PCI 5G</div>
                    <div id="info-pci" class="text-[11px] font-bold text-slate-100 mt-0.5">-</div>
                </div>

                <div class="sub-card bg-slate-950/60 p-2 rounded-lg border border-slate-800/60">
                    <div class="text-[9px] uppercase font-semibold text-slate-400">NR-ARFCN 5G</div>
                    <div id="info-arfcn" class="text-[11px] font-bold text-slate-100 mt-0.5">-</div>
                    <div id="info-arfcn-freq" class="text-[9px] text-slate-400 leading-tight">-</div>
                </div>

                <div class="sub-card bg-slate-950/60 p-2 rounded-lg border border-slate-800/60">
                    <div class="text-[9px] uppercase font-semibold text-slate-400">Cell ID 5G</div>
                    <div id="info-cellid" class="text-[11px] font-bold text-cyan-300 mt-0.5 truncate">-</div>
                </div>

                <div class="sub-card bg-slate-950/60 p-2 rounded-lg border border-slate-800/60">
                    <div class="text-[9px] uppercase font-semibold text-slate-400">Network Type</div>
                    <div id="info-nettype" class="text-[11px] font-bold text-emerald-400 mt-0.5">-</div>
                </div>

                <div class="sub-card bg-slate-950/60 p-2 rounded-lg border border-slate-800/60">
                    <div class="text-[9px] uppercase font-semibold text-slate-400">Signal Bar</div>
                    <div id="info-signalbar" class="text-[11px] font-bold text-slate-100 mt-0.5">- / 3</div>
                </div>

                <div class="sub-card bg-slate-950/60 p-2 rounded-lg border border-slate-800/60">
                    <div class="text-[9px] uppercase font-semibold text-slate-400">Active Band</div>
                    <div id="info-band" class="text-[11px] font-bold text-cyan-400 mt-0.5">-</div>
                </div>

            </div>
        </div>

        

        <div id="router-additional-data" class="card-bg bg-slate-900/90 border border-slate-800/80 rounded-xl shadow-md overflow-hidden">
            <button id="router-additional-toggle" type="button" aria-controls="router-additional-content" aria-expanded="false" onclick="toggleRouterAdditional()" class="w-full p-2.5 flex justify-between items-center text-xs font-bold text-cyan-400 bg-slate-900/50 hover:bg-slate-800/50 transition-colors">
                <span class="flex items-center gap-1.5">📋 DATA ROUTER TAMBAHAN</span>
                <span id="router-additional-arrow" class="text-slate-400 transition-transform duration-300">▼</span>
            </button>
            <div id="router-additional-content" class="accordion-content router-details-content px-3 pb-3">
                <p id="router-additional-notice" class="text-[10px] text-slate-400 border-t border-slate-800 pt-2 mb-2">Data yang sudah tampil di panel Tower tetap diperbarui tanpa login. Data terlindungi seperti WAN terperinci, nama Wi-Fi, perangkat terhubung, dan penggunaan data memerlukan login router. Pengembang tidak menerima atau mengumpulkan password Anda; password digunakan aplikasi secara lokal untuk autentikasi langsung ke router milik Anda dan tidak dikirim ke server pengembang.</p>
                <div id="router-additional-login" class="hidden mb-2 rounded-lg border border-amber-900/70 bg-amber-950/20 p-2 text-[10px] text-amber-200">
                    Data publik tetap berjalan. Untuk membuka nilai WAN, Wi-Fi, perangkat, dan pemakaian data yang terlindungi, tekan tombol gerigi di bagian atas untuk membuka Pengaturan dan login ke router.
                </div>
                <div class="overflow-x-auto">
                <div class="min-w-[600px] grid grid-cols-3 gap-2 items-start">
                    <section id="extra-group-ip" class="min-w-0 space-y-2">
                        <div class="h-10 rounded-lg border-t-2 border-cyan-500 bg-cyan-950/30 px-1 py-2 text-center text-[10px] font-bold text-cyan-200 flex items-center justify-center">IP &amp; Kecepatan</div>
                        <div class="space-y-2">
                            <div class="sub-card h-24 bg-slate-950/70 p-2 rounded-xl border border-cyan-900/50 text-center flex flex-col justify-center"><div class="text-[9px] uppercase font-semibold text-slate-400">IP WAN</div><div id="extra-wan-ip" class="text-sm font-bold text-slate-100 mt-1 break-all">Menunggu…</div><div id="extra-wan-ip-detail" class="text-[9px] text-slate-500 mt-1">Alamat koneksi ke jaringan operator</div></div>
                            <div class="sub-card h-24 bg-slate-950/70 p-2 rounded-xl border border-cyan-900/50 text-center flex flex-col justify-center"><div class="text-[9px] uppercase font-semibold text-slate-400">DNS</div><div id="extra-wan-dns" class="text-sm font-bold text-slate-100 mt-1 break-all">Menunggu…</div><div id="extra-wan-dns-detail" class="text-[9px] text-slate-500 mt-1">DNS utama dan cadangan</div></div>
                            <div class="sub-card h-24 bg-slate-950/70 p-2 rounded-xl border border-cyan-900/50 text-center flex flex-col justify-center"><div class="text-[9px] uppercase font-semibold text-slate-400">Kecepatan Saat Ini</div><div id="extra-realtime-speed" class="mt-1 flex flex-wrap items-center justify-center gap-x-3 gap-y-1 text-sm font-bold"><span class="text-sky-300">↓ <span id="extra-realtime-download">—</span></span><span class="text-violet-300">↑ <span id="extra-realtime-upload">—</span></span></div><div id="extra-realtime-speed-detail" class="text-[9px] text-slate-500 mt-1">Mbps · Download biru / Upload ungu</div></div>
                        </div>
                    </section>
                    <section id="extra-group-wifi" class="min-w-0 space-y-2">
                        <div class="h-10 rounded-lg border-t-2 border-violet-500 bg-violet-950/30 px-1 py-2 text-center text-[10px] font-bold text-violet-200 flex items-center justify-center">Nama Wi-Fi</div>
                        <div class="space-y-2">
                            <div class="sub-card min-h-24 bg-slate-950/70 p-3 rounded-xl border border-violet-900/50 text-center flex flex-col justify-center"><div class="text-[9px] uppercase font-semibold text-slate-400">Wi-Fi 2.4 GHz</div><div class="flex items-center justify-center gap-2 mt-1"><div id="extra-wifi-24" class="text-sm font-bold text-violet-200 break-all">Menunggu…</div><span id="extra-wifi-24-status" class="wifi-status-pill wifi-status-unknown">—</span></div><div id="extra-wifi-24-detail" class="text-[10px] text-slate-400 mt-2 leading-relaxed whitespace-pre-line">Auth: —
Channel: — · Max. Association: —</div></div>
                            <div class="sub-card min-h-24 bg-slate-950/70 p-3 rounded-xl border border-violet-900/50 text-center flex flex-col justify-center"><div class="text-[9px] uppercase font-semibold text-slate-400">Wi-Fi 5 GHz</div><div class="flex items-center justify-center gap-2 mt-1"><div id="extra-wifi-5" class="text-sm font-bold text-violet-200 break-all">Menunggu…</div><span id="extra-wifi-5-status" class="wifi-status-pill wifi-status-unknown">—</span></div><div id="extra-wifi-5-detail" class="text-[10px] text-slate-400 mt-2 leading-relaxed whitespace-pre-line">Auth: —
Channel: — · Max. Association: —</div></div>
                            <div class="sub-card min-h-24 bg-slate-950/70 p-3 rounded-xl border border-emerald-900/50 text-center flex flex-col justify-center"><div class="text-[9px] uppercase font-semibold text-slate-400">Perangkat Terhubung</div><div id="extra-wifi-users" class="text-sm font-bold text-emerald-300 mt-1">—</div><div id="extra-wifi-users-detail" class="text-[10px] text-slate-400 mt-2 leading-relaxed">Wi-Fi: — · LAN: — · Offline: —</div></div>
                        </div>
                    </section>
                    <section id="extra-group-usage" class="min-w-0 space-y-2">
                        <div class="h-10 rounded-lg border-t-2 border-amber-500 bg-amber-950/30 px-1 py-2 text-center text-[10px] font-bold text-amber-200 flex items-center justify-center">Pemakaian Data</div>
                        <div class="space-y-2">
                            <div class="sub-card h-24 bg-slate-950/70 p-2 rounded-xl border border-indigo-900/50 text-center flex flex-col justify-center"><div class="text-[9px] uppercase font-semibold text-slate-400">Total Data Terpakai</div><div id="extra-total-usage" class="text-sm font-bold text-indigo-300 mt-1">—</div><div id="extra-total-detail" class="text-[9px] text-slate-500 mt-1">↓ Download · ↑ Upload</div></div>
                            <div class="sub-card h-24 bg-slate-950/70 p-2 rounded-xl border border-sky-900/50 text-center flex flex-col justify-center"><div class="text-[9px] uppercase font-semibold text-slate-400">Pemakaian Hari Ini</div><div id="extra-day-usage" class="text-sm font-bold text-sky-300 mt-1">—</div><div id="extra-day-detail" class="text-[9px] text-slate-500 mt-1">↓ — · ↑ —</div></div>
                            <div class="sub-card h-24 bg-slate-950/70 p-2 rounded-xl border border-amber-900/50 text-center flex flex-col justify-center"><div class="text-[9px] uppercase font-semibold text-slate-400">Pemakaian Bulan Ini</div><div id="extra-month-usage" class="text-sm font-bold text-amber-300 mt-1">—</div><div id="extra-month-detail" class="text-[9px] text-slate-500 mt-1">↓ — · ↑ —</div></div>
                        </div>
                    </section>
                </div>
                </div>
            </div>
        </div>

        <!-- Signal Rating Criteria Accordion (Dropdown Initially Hidden) -->
        <div class="card-bg bg-slate-900/90 border border-slate-800/80 rounded-xl shadow-md overflow-hidden">
            <button onclick="toggleAccordion()" class="w-full p-2.5 flex justify-between items-center text-xs font-bold text-cyan-400 bg-slate-900/50 hover:bg-slate-800/50 transition-colors">
                <span class="flex items-center gap-1.5">📊 Kriteria Penilaian Kualitas Sinyal 5G</span>
                <span id="accordion-arrow" class="text-slate-400 transition-transform duration-300">▼</span>
            </button>
            <div id="accordion-content" class="accordion-content px-3 pb-2">
                <div class="overflow-x-auto border-t border-slate-800/60 pt-2">
                    <table class="w-full text-left text-[10px] text-slate-300 border-collapse">
                        <thead>
                            <tr class="border-b border-slate-800 text-slate-400 uppercase">
                                <th class="py-1 px-2">Parameter</th>
                                <th class="py-1 px-2 text-purple-400">🟣 Mantap</th>
                                <th class="py-1 px-2 text-emerald-500">🟢 Bagus</th>
                                <th class="py-1 px-2 text-amber-400">🟡 Cukup</th>
                                <th class="py-1 px-2 text-red-400">🔴 Buruk</th>
                            </tr>
                        </thead>
                        <tbody class="divide-y divide-slate-800/50">
                            <tr>
                                <td class="py-1 px-2 font-semibold text-cyan-300">RSRP (Daya Sinyal)</td>
                                <td class="py-1 px-2">&ge; -80 dBm</td>
                                <td class="py-1 px-2">-81 s/d -95 dBm</td>
                                <td class="py-1 px-2">-96 s/d -110 dBm</td>
                                <td class="py-1 px-2">&lt; -110 dBm</td>
                            </tr>
                            <tr>
                                <td class="py-1 px-2 font-semibold text-cyan-300">RSSI (Kekuatan Total)</td>
                                <td class="py-1 px-2">&ge; -70 dBm</td>
                                <td class="py-1 px-2">-71 s/d -85 dBm</td>
                                <td class="py-1 px-2">-86 s/d -100 dBm</td>
                                <td class="py-1 px-2">&lt; -100 dBm</td>
                            </tr>
                            <tr>
                                <td class="py-1 px-2 font-semibold text-cyan-300">RSRQ (Kualitas Sinyal)</td>
                                <td class="py-1 px-2">&ge; -10 dB</td>
                                <td class="py-1 px-2">-11 s/d -15 dB</td>
                                <td class="py-1 px-2">-16 s/d -20 dB</td>
                                <td class="py-1 px-2">&lt; -20 dB</td>
                            </tr>
                            <tr>
                                <td class="py-1 px-2 font-semibold text-cyan-300">SINR / SNR (Kebersihan Sinyal)</td>
                                <td class="py-1 px-2">&ge; 20 dB</td>
                                <td class="py-1 px-2">10 s/d 19 dB</td>
                                <td class="py-1 px-2">0 s/d 9 dB</td>
                                <td class="py-1 px-2">&lt; 0 dB</td>
                            </tr>
                        </tbody>
                    </table>
                </div>
            </div>
        </div>

    </main>

    <!-- Settings & Ping Tool Modal (Animated Open/Close + Clean Tab Transitions) -->
    <div id="settingsModal" class="fixed inset-0 z-50 flex items-center justify-center bg-slate-950/80 backdrop-blur-sm opacity-0 pointer-events-none modal-transition" aria-hidden="true" inert>
        <div id="settingsBox" class="bg-slate-900 border border-slate-800 p-5 rounded-2xl max-w-2xl w-full mx-4 max-h-[92vh] overflow-hidden flex flex-col shadow-2xl text-slate-100 transform scale-95">
            <div class="flex justify-between items-center pb-2 border-b border-slate-800">
                <div><h3 class="text-sm font-bold text-cyan-400 flex items-center gap-2">⚙️ Pengaturan & Network Tools</h3><p class="text-[9px] text-slate-500 mt-0.5">Zona waktu: otomatis mengikuti perangkat · WIB sebagai referensi</p></div>
                <button onclick="closeSettingsModal()" class="text-slate-400 hover:text-white text-xs font-bold px-2 py-1 rounded-lg bg-slate-800">✕</button>
            </div>
            
            <!-- Modal Tabs Header -->
            <div class="flex border-b border-slate-800 text-xs shrink-0">
                <button onclick="switchTab('tab-general')" id="btn-tab-general" class="flex-1 py-2 font-semibold text-cyan-400 border-b-2 border-cyan-400 bg-cyan-500/10 transition-all duration-300">Pengaturan Umum</button>
                <button onclick="switchTab('tab-advanced')" id="btn-tab-advanced" class="flex-1 min-w-max px-3 py-2 font-semibold text-slate-400 border-b-2 border-transparent hover:text-slate-200 transition-all duration-300">Pengaturan Lanjutan</button>
                <button onclick="switchTab('tab-monitoring')" id="btn-tab-monitoring" class="flex-1 min-w-max px-3 py-2 font-semibold text-slate-400 border-b-2 border-transparent hover:text-slate-200 transition-all duration-300">Monitoring</button>
                <button onclick="switchTab('tab-ping')" id="btn-tab-ping" class="flex-1 py-2 font-semibold text-slate-400 border-b-2 border-transparent hover:text-slate-200 transition-all duration-300">Ping Tool</button>
                <button onclick="switchTab('tab-speed')" id="btn-tab-speed" class="flex-1 py-2 font-semibold text-slate-400 border-b-2 border-transparent hover:text-slate-200 transition-all duration-300">Speed Test</button>
                <button onclick="switchTab('tab-about')" id="btn-tab-about" class="flex-1 py-2 font-semibold text-slate-400 border-b-2 border-transparent hover:text-slate-200 transition-all duration-300">About</button>
                <button onclick="switchTab('tab-backup')" id="btn-tab-backup" class="flex-1 min-w-max px-3 py-2 font-semibold text-slate-400 border-b-2 border-transparent hover:text-slate-200 transition-all duration-300">Backup &amp; Restore</button>
            </div>

            <!-- Tab Contents Container -->
            <div id="settingsContent" class="relative min-h-0 overflow-hidden pr-1">
                <!-- Tab 1: General Settings -->
                <div id="tab-general" class="tab-pane absolute inset-0 w-full overflow-y-auto overscroll-contain space-y-3 pt-1 pr-1 opacity-100 scale-100 translate-y-0 pointer-events-auto">
                    <div>
                        <label class="text-[11px] font-semibold text-slate-300 block mb-1">Tema Tampilan</label>
                        <select id="setting-theme" onchange="changeTheme(this.value)" class="w-full bg-slate-950 border border-slate-800 text-xs text-slate-200 p-2 rounded-xl focus:outline-none focus:border-cyan-500 transition-all">
                            <option value="dark" selected>Gelap (Default)</option>
                            <option value="light">Terang</option>
                            <option value="system">Ikuti sistem</option>
                        </select>
                    </div>
                    <div class="rounded-xl border border-slate-800 bg-slate-950/50 p-3 space-y-2">
                        <div class="text-[11px] font-semibold text-slate-300">Pop-up Gangguan Jaringan</div>
                        <label class="flex items-center gap-2 text-[11px] text-slate-300">
                            <input id="suppress-tower-popup" type="checkbox" onchange="savePopupPreferences()" class="accent-cyan-500">
                            Sembunyikan pop-up saat tower bermasalah
                        </label>
                        <label class="flex items-center gap-2 text-[11px] text-slate-300">
                            <input id="suppress-internet-popup" type="checkbox" onchange="savePopupPreferences()" class="accent-cyan-500">
                            Sembunyikan pop-up saat internet bermasalah
                        </label>
                        <button onclick="animateButton(this); resetPopupPreferences()" class="w-full bg-slate-800 hover:bg-slate-700 text-slate-200 text-[11px] font-semibold px-3 py-2 rounded-lg transition-all">Reset Notifikasi Gangguan</button>
                        <p class="text-[10px] text-slate-500">Pop-up gangguan tampil secara default. Banner, suara, dan riwayat tetap aktif walau pop-up disembunyikan. Reset menampilkan kembali pop-up gangguan tower dan internet.</p>
                    </div>
                    <div>
                        <label class="text-[11px] font-semibold text-slate-300 block mb-1">Frekuensi Update Data (Refresh Rate)</label>
                        <select id="setting-freq" onchange="changeFrequency(this.value)" class="w-full bg-slate-950 border border-slate-800 text-xs text-slate-200 p-2 rounded-xl focus:outline-none focus:border-cyan-500 transition-all">
                            <option value="1000" selected>Cepat / Default (1 Detik)</option>
                            <option value="2000">Normal (2 Detik)</option>
                            <option value="4000">Lambat (4 Detik)</option>
                        </select>
                    </div>
                    <div>
                        <label class="text-[11px] font-semibold text-slate-300 block mb-1">Frekuensi Grafik Ping Dashboard</label>
                        <select id="setting-ping-freq" onchange="changePingFrequency(this.value)" class="w-full bg-slate-950 border border-slate-800 text-xs text-slate-200 p-2 rounded-xl focus:outline-none focus:border-cyan-500 transition-all">
                            <option value="auto">Mengikuti update interval (×2)</option>
                            <option value="custom">Custom</option>
                        </select>
                        <input id="setting-ping-freq-custom" type="number" min="1" max="3600" step="1" placeholder="Interval custom (detik)" oninput="changePingFrequency('custom')" class="hidden mt-2 w-full bg-slate-950 border border-slate-800 text-xs text-slate-200 p-2 rounded-xl focus:outline-none focus:border-cyan-500 transition-all">
                        <p class="text-[10px] text-slate-500 mt-1">Default mengikuti 2× interval refresh data. Custom: 1–3600 detik.</p>
                    </div>
                    <div id="startup-setting" class="hidden rounded-xl border border-slate-800 bg-slate-950/50 p-3">
                        <label class="flex items-center gap-2 text-[11px] text-slate-300 cursor-pointer select-none">
                            <input id="setting-startup" type="checkbox" onchange="changeStartup(this.checked)" class="accent-cyan-500">
                            Jalankan aplikasi saat Windows dimulai
                        </label>
                        <p id="startup-status" class="text-[10px] text-slate-500 mt-1">Hanya tersedia untuk aplikasi hasil instalasi.</p>
                    </div>
                </div>

                <!-- Tab: Pengaturan Lanjutan -->
                <div id="tab-advanced" class="tab-pane absolute inset-0 w-full overflow-y-auto overscroll-contain space-y-3 pt-1 pr-1 opacity-0 scale-[0.985] translate-y-1 pointer-events-none hidden">
                    <p class="text-[10px] text-slate-400">Pengaturan teknis router dan ekspor diagnostik.</p>
                    <button onclick="exportDiagnosticLogs()" class="w-full bg-cyan-700 hover:bg-cyan-600 text-white text-xs font-bold px-3 py-2 rounded-xl">📄 Ekspor Log Debug</button>
                    <p id="export-status" class="text-[10px] text-slate-400 min-h-[14px] break-all"></p>
                    
                    <div id="router-ip-setting" class="rounded-xl border border-slate-800 bg-slate-950/50 p-3 space-y-2">
                        <div>
                            <label for="router-ip-input" class="text-[11px] font-semibold text-slate-300 block">Alamat IP Router</label>
                            <p class="text-[10px] text-slate-500">Cukup alamat IP-nya saja (contoh 192.168.0.1). Jalur <span class="font-mono">/ubus</span> tetap otomatis.</p>
                        </div>
                        <div class="flex gap-2">
                            <input id="router-ip-input" type="text" inputmode="decimal" autocomplete="off" spellcheck="false" placeholder="192.168.0.1" onkeydown="if (event.key === 'Enter') saveRouterIpSetting()" class="w-full bg-slate-950 border border-slate-800 text-xs text-slate-200 p-2 rounded-xl focus:outline-none focus:border-cyan-500 transition-all font-mono">
                            <button onclick="animateButton(this); saveRouterIpSetting()" class="bg-cyan-600 hover:bg-cyan-500 text-white px-3 py-2 rounded-xl text-xs font-semibold transition-all active:scale-95">Simpan</button>
                        </div>
                        <div class="flex gap-2">
                            <button onclick="animateButton(this); testRouterIpSetting()" class="bg-slate-800 hover:bg-slate-700 border border-slate-700 text-slate-200 px-3 py-2 rounded-xl text-xs font-semibold transition-all active:scale-95">Uji koneksi</button>
                            <button onclick="animateButton(this); resetRouterIpDefault()" class="bg-slate-800 hover:bg-slate-700 border border-slate-700 text-slate-200 px-3 py-2 rounded-xl text-xs font-semibold transition-all active:scale-95">Default (192.168.0.1)</button>
                        </div>
                        <p id="router-ip-status" class="text-[10px] text-slate-500"></p>
                    </div>

                    <div id="router-auth-setting" class="rounded-xl border border-amber-900/70 bg-amber-950/15 p-3 space-y-2">
                        <div>
                            <div class="text-[11px] font-semibold text-amber-300">Login Router (untuk endpoint lanjutan)</div>
                            <p class="text-[10px] text-slate-500">Data publik tetap dipantau tanpa login. Login hanya diperlukan bila Anda memilih membuka data terlindungi seperti penggunaan harian/bulanan, rincian WAN, Wi-Fi, atau perangkat terhubung. Password hanya diproses untuk autentikasi langsung ke router pada jaringan lokal Anda; password tidak dikirim ke pengembang, GitHub, server aplikasi, atau layanan pihak ketiga. Jika opsi Ingat Password & Auto Login aktif, password disimpan terenkripsi menggunakan Windows DPAPI dan terikat ke akun Windows ini, lalu digunakan untuk login otomatis saat aplikasi dibuka. Password tidak dikirim melalui telemetri maupun disertakan dalam log atau ekspor diagnostik. Gunakan hanya pada jaringan lokal tepercaya karena API router berkomunikasi melalui HTTP.</p>
                        </div>
                        <div class="text-[10px] text-slate-400">Username: <code class="text-cyan-300">admin</code> (otomatis, sesuai request login router)</div>
                        <div>
                            <input id="router-login-password" type="password" autocomplete="current-password" placeholder="Password router" onkeydown="if (event.key === 'Enter') loginRouterFromUi()" class="w-full bg-slate-950 border border-slate-800 text-xs text-slate-200 p-2 rounded-xl focus:outline-none focus:border-cyan-500">
                        </div>
                        <div class="space-y-1.5">
                            <label class="flex items-center gap-2 text-[11px] text-slate-300 cursor-pointer select-none"><input id="router-remember-password" type="checkbox" onchange="saveRouterCredentialOptions()" class="accent-cyan-500"> Ingat Password (terenkripsi)</label>
                            <label class="flex items-center gap-2 text-[11px] text-slate-300 cursor-pointer select-none"><input id="router-auto-login" type="checkbox" disabled onchange="saveRouterCredentialOptions()" class="accent-cyan-500"> Auto Login saat aplikasi dibuka</label>
                        </div>
                        <div class="flex gap-2 items-center">
                            <button id="router-login-button" onclick="animateButton(this); loginRouterFromUi()" class="bg-amber-700 hover:bg-amber-600 text-white px-3 py-2 rounded-xl text-xs font-semibold">Login & Muat Data</button>
                            <span id="router-login-status" class="text-[10px] text-slate-400"></span>
                        </div>
                    </div>

                    <div class="rounded-xl border border-slate-800 bg-slate-950/50 p-3 space-y-2">
                        <div class="text-[11px] font-semibold text-slate-200">Diagnostik Penyimpanan</div>
                        <p class="text-[10px] text-slate-500">Periksa lokasi, ukuran file, dan validitas struktur konfigurasi. Isi file sensitif tidak ditampilkan.</p>
                        <button onclick="checkStorageDiagnostics()" class="w-full bg-slate-800 hover:bg-slate-700 border border-slate-700 text-slate-200 text-[11px] font-semibold px-3 py-2 rounded-lg">Periksa Penyimpanan</button>
                        <pre id="storage-diagnostics-status" class="text-[9px] text-slate-400 whitespace-pre-wrap break-all max-h-36 overflow-y-auto">Belum diperiksa.</pre>
                    </div>
                    <div class="rounded-xl border border-rose-900/60 bg-rose-950/10 p-3 space-y-2">
                        <div class="text-[11px] font-semibold text-rose-300">Reset Semua Pengaturan</div>
                        <p class="text-[10px] text-slate-400">Kembalikan preferensi aplikasi, konfigurasi router, opsi login, dan preferensi grafik ke nilai bawaan. Riwayat sinyal, quality score, penggunaan data, perangkat, log, serta backup .tkt tidak akan dihapus.</p>
                        <button onclick="resetAllApplicationSettings()" class="w-full bg-rose-700 hover:bg-rose-600 text-white text-[11px] font-bold px-3 py-2 rounded-lg">Reset Semua Pengaturan</button>
                        <p id="reset-settings-status" class="text-[10px] text-slate-400 min-h-[14px]"></p>
                    </div>
                    
                </div>
                <!-- Tab: Monitoring -->
                <div id="tab-monitoring" class="tab-pane absolute inset-0 w-full overflow-y-auto overscroll-contain space-y-3 pt-1 pr-1 opacity-0 scale-[0.985] translate-y-1 pointer-events-none hidden">
                    <section id="router-insights" class="card-bg bg-slate-900/90 border border-slate-800/80 rounded-xl shadow-md overflow-hidden">
            <div class="p-3 space-y-3">
                <h3 class="text-xs font-bold text-emerald-300">🧭 ROUTER INSIGHTS</h3>
                <section id="data-usage-history" class="rounded-xl border border-violet-900/50 bg-slate-950/50 p-3 space-y-3">
                    <div class="flex flex-wrap items-center justify-between gap-2"><h4 class="text-[11px] font-bold text-violet-300">📊 DATA USAGE HISTORY</h4><button class="history-pointer-toggle rounded border border-slate-700 px-2 py-1 text-[9px] font-semibold text-slate-300" type="button" onclick="toggleHistoryPointerDetails('usage')" data-pointer-group="usage" aria-pressed="false">Detail pointer: OFF</button><button id="usage-history-animation-toggle" type="button" onclick="toggleUsageHistoryAnimation()" class="rounded border border-violet-800 px-2 py-1 text-[9px] font-semibold text-violet-300">Pause animasi</button><span id="usage-history-status" class="text-[9px] text-slate-500">Data lokal · data_usage.json</span></div>
                    <div class="grid grid-cols-1 gap-3">
 <div class="rounded-xl border border-cyan-900/50 bg-slate-900/80 p-3 space-y-2"><div class="text-[10px] font-bold text-cyan-300">Kecepatan Saat Ini · Mbps</div><div class="grid grid-cols-1 sm:grid-cols-2 gap-3"><div class="min-w-0"><div class="text-[9px] font-semibold text-sky-300 mb-1">↓ Download</div><div class="signal-history-chart-wrap"><canvas id="usage-chart-speed-download" aria-label="Grafik kecepatan download"></canvas></div></div><div class="min-w-0"><div class="text-[9px] font-semibold text-violet-300 mb-1">↑ Upload</div><div class="signal-history-chart-wrap"><canvas id="usage-chart-speed-upload" aria-label="Grafik kecepatan upload"></canvas></div></div></div></div>
 <div class="rounded-xl border border-sky-900/50 bg-slate-900/80 p-3 space-y-2"><div class="text-[10px] font-bold text-sky-300">Pemakaian Hari Ini</div><div class="grid grid-cols-1 sm:grid-cols-2 gap-3"><div class="min-w-0"><div class="text-[9px] font-semibold text-sky-300 mb-1">↓ Download</div><div class="signal-history-chart-wrap"><canvas id="usage-chart-daily-download" aria-label="Grafik pemakaian harian download"></canvas></div></div><div class="min-w-0"><div class="text-[9px] font-semibold text-violet-300 mb-1">↑ Upload</div><div class="signal-history-chart-wrap"><canvas id="usage-chart-daily-upload" aria-label="Grafik pemakaian harian upload"></canvas></div></div></div></div>
 <div class="rounded-xl border border-emerald-900/50 bg-slate-900/80 p-3 space-y-2"><div class="text-[10px] font-bold text-emerald-300">Pemakaian Bulan Ini</div><div class="grid grid-cols-1 sm:grid-cols-2 gap-3"><div class="min-w-0"><div class="text-[9px] font-semibold text-sky-300 mb-1">↓ Download</div><div class="signal-history-chart-wrap"><canvas id="usage-chart-monthly-download" aria-label="Grafik pemakaian bulanan download"></canvas></div></div><div class="min-w-0"><div class="text-[9px] font-semibold text-violet-300 mb-1">↑ Upload</div><div class="signal-history-chart-wrap"><canvas id="usage-chart-monthly-upload" aria-label="Grafik pemakaian bulanan upload"></canvas></div></div></div></div>
 <div class="rounded-xl border border-amber-900/50 bg-slate-900/80 p-3 space-y-2"><div class="text-[10px] font-bold text-amber-300">Total Pemakaian</div><div class="grid grid-cols-1 sm:grid-cols-2 gap-3"><div class="min-w-0"><div class="text-[9px] font-semibold text-sky-300 mb-1">↓ Download</div><div class="signal-history-chart-wrap"><canvas id="usage-chart-total-download" aria-label="Grafik total download"></canvas></div></div><div class="min-w-0"><div class="text-[9px] font-semibold text-violet-300 mb-1">↑ Upload</div><div class="signal-history-chart-wrap"><canvas id="usage-chart-total-upload" aria-label="Grafik total upload"></canvas></div></div></div></div>
 </div>
 <div class="flex flex-wrap gap-x-4 gap-y-1 text-[9px] text-slate-400"><span class="text-sky-300">↓ Download</span><span class="text-violet-300">↑ Upload</span><span>Animasi mengikuti Signal History</span></div>
                </section>
                <div class="grid grid-cols-2 gap-2">
                    <div class="sub-card rounded-xl border border-cyan-900/50 bg-slate-950/70 p-3 text-center"><div class="text-[9px] uppercase text-slate-400">WAN Connection Uptime</div><div id="insight-wan-uptime" class="text-sm font-bold text-cyan-300 mt-1">—</div><div class="text-[9px] text-slate-500">Durasi koneksi WAN aktif</div></div>
                    <div class="sub-card rounded-xl border border-emerald-900/50 bg-slate-950/70 p-3 text-center"><div class="text-[9px] uppercase text-slate-400">Network Quality Score</div><div id="insight-quality-score" class="text-sm font-bold text-emerald-300 mt-1">—</div><div id="insight-quality-detail" class="text-[9px] text-slate-500">Estimasi aplikasi dari telemetry yang tersedia; bukan metrik resmi operator.</div></div>
                    
                </div>
                <section class="rounded-xl border border-cyan-900/50 bg-slate-950/50 p-3 space-y-2">
                    <h4 class="text-[11px] font-bold text-cyan-300">WAN Diagnostics</h4>
                    <div class="grid grid-cols-2 sm:grid-cols-3 gap-2 text-[10px]">
                        <div><div class="text-slate-500">Status WAN</div><div id="insight-wan-diagnostic-status" class="font-semibold text-slate-200">Menunggu telemetry…</div></div>
                        <div><div class="text-slate-500">Tower / Internet</div><div id="insight-wan-diagnostic-path" class="font-semibold text-slate-200">—</div></div>
                        <div><div class="text-slate-500">Sesi router</div><div id="insight-wan-diagnostic-session" class="font-semibold text-slate-200">—</div></div>
                        <div><div class="text-slate-500">IP WAN</div><div id="insight-wan-diagnostic-ip" class="font-semibold text-slate-200 break-all">—</div></div>
                        <div><div class="text-slate-500">DNS utama / cadangan</div><div id="insight-wan-diagnostic-dns" class="font-semibold text-slate-200 break-all">—</div></div>
                        <div><div class="text-slate-500">Interface</div><div id="insight-wan-diagnostic-interface" class="font-semibold text-slate-200 break-all">—</div></div>
                    </div>
                    <div class="border-t border-slate-800 pt-2 text-[10px] space-y-1">
                        <div class="text-slate-500">Diagnosis berdasarkan telemetry terakhir</div>
                        <div id="insight-wan-diagnostic-reason" class="text-slate-300">Menunggu data router…</div>
                        <div id="insight-wan-diagnostic-observed" class="text-slate-500">Belum ada observasi.</div>
                        <div class="text-slate-500">Outage terakhir</div>
                        <div id="insight-wan-diagnostic-outage" class="text-slate-300">Belum ada event tercatat.</div>
                    </div>
                </section>
                <div class="rounded-xl border border-slate-800 bg-slate-950/50 p-3 space-y-2"><div class="flex flex-wrap items-center justify-between gap-2"><h4 class="text-[11px] font-bold text-emerald-300">Quality Score History</h4><button class="history-pointer-toggle rounded border border-slate-700 px-2 py-1 text-[9px] font-semibold text-slate-300" type="button" onclick="toggleHistoryPointerDetails('quality')" data-pointer-group="quality" aria-pressed="false">Detail pointer: ON</button><button id="quality-score-animation-toggle" type="button" onclick="toggleQualityScoreAnimation()" class="rounded border border-emerald-800 px-2 py-1 text-[9px] font-semibold text-emerald-300">Pause animasi</button><select id="quality-score-history-period" onchange="renderNetworkQualityHistory()" class="bg-slate-900 border border-slate-700 rounded px-2 py-1 text-[10px]"><option value="3600000" selected>1 jam</option><option value="86400000">24 jam</option><option value="604800000">7 hari</option><option value="all">Semua</option></select></div><div class="signal-history-chart-wrap"><canvas id="insight-quality-history-chart" aria-label="Grafik historis Quality Score"></canvas></div><div id="quality-score-history-status" class="text-[9px] text-slate-400">Menunggu metrik sinyal…</div><p class="text-[9px] text-slate-500">Grafik mengikuti periode pilihan; seluruh data tetap tersimpan di history.json.</p></div>
                <section class="rounded-xl border border-slate-800 bg-slate-950/50 p-3 space-y-2"><h4 class="text-[11px] font-bold text-cyan-300">Auto Reconnect &amp; WAN Outage</h4><div id="insight-reconnect-history" class="text-[10px] text-slate-300">Belum ada gangguan tercatat.</div></section>

                <section class="rounded-xl border border-cyan-900/50 bg-slate-950/50 p-3 space-y-2"><div class="flex flex-wrap justify-between items-center gap-2"><h4 class="text-[11px] font-bold text-cyan-300">Signal History &amp; Smart Signal Alert</h4><select id="signal-history-period" onchange="renderSignalHistory()" class="bg-slate-900 border border-slate-700 rounded px-2 py-1 text-[10px]"><option value="3600000" selected>1 jam</option><option value="86400000">24 jam</option><option value="604800000">7 hari</option><option value="all">Semua</option></select></div><div class="grid grid-cols-2 sm:grid-cols-4 gap-2 text-center"><div class="bg-slate-900 rounded p-2"><div class="text-[9px] text-slate-500">RSRP</div><div id="signal-history-rsrp" class="text-xs font-bold">—</div><div id="signal-history-rsrp-stats" class="mt-1 grid grid-cols-3 gap-1 text-[8px] text-slate-400"><div><span class="block text-slate-500">Min</span><span id="signal-history-rsrp-min">—</span></div><div><span class="block text-slate-500">Max</span><span id="signal-history-rsrp-max">—</span></div><div><span class="block text-slate-500">Average</span><span id="signal-history-rsrp-avg">—</span></div></div></div><div class="bg-slate-900 rounded p-2"><div class="text-[9px] text-slate-500">RSSI</div><div id="signal-history-rssi" class="text-xs font-bold">—</div><div id="signal-history-rssi-stats" class="mt-1 grid grid-cols-3 gap-1 text-[8px] text-slate-400"><div><span class="block text-slate-500">Min</span><span id="signal-history-rssi-min">—</span></div><div><span class="block text-slate-500">Max</span><span id="signal-history-rssi-max">—</span></div><div><span class="block text-slate-500">Average</span><span id="signal-history-rssi-avg">—</span></div></div></div><div class="bg-slate-900 rounded p-2"><div class="text-[9px] text-slate-500">RSRQ</div><div id="signal-history-rsrq" class="text-xs font-bold">—</div><div id="signal-history-rsrq-stats" class="mt-1 grid grid-cols-3 gap-1 text-[8px] text-slate-400"><div><span class="block text-slate-500">Min</span><span id="signal-history-rsrq-min">—</span></div><div><span class="block text-slate-500">Max</span><span id="signal-history-rsrq-max">—</span></div><div><span class="block text-slate-500">Average</span><span id="signal-history-rsrq-avg">—</span></div></div></div><div class="bg-slate-900 rounded p-2"><div class="text-[9px] text-slate-500">SNR</div><div id="signal-history-snr" class="text-xs font-bold">—</div><div id="signal-history-snr-stats" class="mt-1 grid grid-cols-3 gap-1 text-[8px] text-slate-400"><div><span class="block text-slate-500">Min</span><span id="signal-history-snr-min">—</span></div><div><span class="block text-slate-500">Max</span><span id="signal-history-snr-max">—</span></div><div><span class="block text-slate-500">Average</span><span id="signal-history-snr-avg">—</span></div></div></div></div><div id="signal-history-visuals" class="signal-history-visuals space-y-2">
                    <div class="flex items-center justify-between gap-2"><span class="text-[9px] text-slate-400">Grafik historis · animasi setiap 3 detik</span><button class="history-pointer-toggle rounded border border-slate-700 px-2 py-1 text-[9px] font-semibold text-slate-300" type="button" onclick="toggleHistoryPointerDetails('signal')" data-pointer-group="signal" aria-pressed="false">Detail pointer: ON</button><button id="signal-history-animation-toggle" type="button" onclick="toggleSignalHistoryAnimation()" class="rounded border border-cyan-800 px-2 py-1 text-[9px] font-semibold text-cyan-300">Pause animasi</button></div>
                    <div class="grid grid-cols-1 sm:grid-cols-2 gap-2">
                        <div class="rounded-lg bg-slate-900/80 p-2"><div class="mb-1 text-[9px] font-bold text-cyan-300">RSRP · dBm</div><div class="signal-history-chart-wrap"><canvas id="signal-history-chart-rsrp" aria-label="Grafik historis RSRP"></canvas></div></div>
                        <div class="rounded-lg bg-slate-900/80 p-2"><div class="mb-1 text-[9px] font-bold text-blue-300">RSSI · dBm</div><div class="signal-history-chart-wrap"><canvas id="signal-history-chart-rssi" aria-label="Grafik historis RSSI"></canvas></div></div>
                        <div class="rounded-lg bg-slate-900/80 p-2"><div class="mb-1 text-[9px] font-bold text-orange-300">RSRQ · dB</div><div class="signal-history-chart-wrap"><canvas id="signal-history-chart-rsrq" aria-label="Grafik historis RSRQ"></canvas></div></div>
                        <div class="rounded-lg bg-slate-900/80 p-2"><div class="mb-1 text-[9px] font-bold text-emerald-300">SNR · dB</div><div class="signal-history-chart-wrap"><canvas id="signal-history-chart-snr" aria-label="Grafik historis SNR"></canvas></div></div>
                    </div>
                </div>
                <div id="signal-history-list" class="text-[10px] text-slate-300 max-h-32 overflow-y-auto whitespace-pre-line">Menunggu sampel sinyal…</div><div class="border-t border-slate-800 pt-2 space-y-2"><label class="flex items-center gap-2 text-[10px] text-slate-300"><input id="smart-signal-enabled" type="checkbox" checked onchange="saveSmartSignalSettings()"> Aktifkan Smart Signal Alert</label><div class="grid grid-cols-3 gap-2"><label class="text-[9px] text-slate-400">RSRP minimum<input id="smart-rsrp-threshold" type="number" value="-110" onchange="saveSmartSignalSettings()" class="mt-1 w-full bg-slate-900 border border-slate-700 rounded p-1 text-[10px]"></label><label class="text-[9px] text-slate-400">RSRQ minimum<input id="smart-rsrq-threshold" type="number" value="-18" onchange="saveSmartSignalSettings()" class="mt-1 w-full bg-slate-900 border border-slate-700 rounded p-1 text-[10px]"></label><label class="text-[9px] text-slate-400">SNR minimum<input id="smart-snr-threshold" type="number" value="3" onchange="saveSmartSignalSettings()" class="mt-1 w-full bg-slate-900 border border-slate-700 rounded p-1 text-[10px]"></label></div><p id="smart-signal-status" class="text-[9px] text-slate-500">Alert setelah 3 sampel buruk; cooldown 10 menit.</p></div></section>
                
                <section class="rounded-xl border border-slate-800 bg-slate-950/50 p-3 space-y-2"><div class="flex justify-between items-center"><h4 class="text-[11px] font-bold text-violet-300">Perangkat Wi-Fi &amp; LAN</h4><span id="insight-device-count" class="text-[10px] text-slate-500">Menunggu data login…</span></div><div id="insight-device-list" class="max-h-56 overflow-y-auto whitespace-pre-line break-words space-y-2 text-[10px] text-slate-300">Login router diperlukan untuk membaca detail perangkat.</div></section>
                <section class="rounded-xl border border-slate-800 bg-slate-950/50 p-3 space-y-2"><div class="flex justify-between items-center"><h4 class="text-[11px] font-bold text-amber-300">Restart &amp; Service Events</h4><span id="insight-log-status" class="text-[9px] text-slate-500">Menunggu log</span></div><p id="insight-log-note" class="text-[10px] text-slate-400">Key log dibaca setelah autentikasi router berhasil.</p><div id="insight-log-events" class="max-h-48 overflow-y-auto whitespace-pre-line break-words space-y-2 text-[10px] text-slate-300">Belum ada kejadian.</div></section>

                <p class="text-[9px] text-slate-500">Restart perangkat hanya ditandai jika ada bukti eksplisit; inisialisasi ulang Wi-Fi tidak dianggap reboot. Skor kualitas merupakan estimasi dari metrik sinyal, bukan pengukuran ISP.</p>
            </div>
        </section>
                </div>
                <!-- Tab 4: Ping Tool -->
                <div id="tab-ping" class="tab-pane absolute inset-0 w-full overflow-y-auto overscroll-contain space-y-3 pt-1 pr-1 opacity-0 scale-[0.985] translate-y-1 pointer-events-none hidden">
                    <div>
                        <label class="text-[11px] font-semibold text-slate-300 block mb-1">Target Host / IP</label>
                        <div class="flex gap-2">
                            <input type="text" id="ping-host" value="1.1.1.1" class="w-full bg-slate-950 border border-slate-800 text-xs text-slate-200 p-2 rounded-xl focus:outline-none focus:border-cyan-500 transition-all">
                            <button onclick="animateButton(this); runPing(this)" id="btn-ping" class="bg-cyan-600 hover:bg-cyan-500 text-white px-4 py-2 rounded-xl text-xs font-semibold shrink-0 transition-all active:scale-95">Ping</button>
                        </div>
                    </div>
                    <div>
                        <label class="text-[11px] font-semibold text-slate-300 block mb-1">Hasil Ping</label>
                        <pre id="ping-output" class="w-full bg-slate-950 border border-slate-800 text-[10px] text-emerald-400 p-2.5 rounded-xl h-64 min-h-64 max-h-[48vh] overflow-y-auto font-mono whitespace-pre-wrap break-words">Menunggu perintah...</pre>
                    </div>
                </div>

                <!-- Tab 3: Animated Speed Test -->
                <div id="tab-speed" class="tab-pane absolute inset-0 w-full overflow-y-auto overscroll-contain space-y-3 pt-1 pr-1 opacity-0 scale-[0.985] translate-y-1 pointer-events-none hidden">
                    <div class="flex flex-wrap items-center justify-between gap-2">
                        <div>
                            <div class="text-sm font-bold text-cyan-300">⚡ Internet Speed Test</div>
                            <p class="text-[10px] text-slate-400">Tes memakai server Ookla terdekat (cadangan: Cloudflare): latensi → download → upload, ±12 dtk per tahap dengan 16 koneksi paralel. Hasil tiap tahap langsung tampil begitu selesai.</p>
                        </div>
                        <button onclick="animateButton(this); runSpeedTest()" id="btn-speed-test" class="bg-cyan-600 hover:bg-cyan-500 disabled:opacity-50 disabled:cursor-not-allowed text-white px-4 py-2 rounded-xl text-xs font-semibold transition-all active:scale-95">▶ Mulai Speed Test</button>
                    </div>

                    <div class="rounded-xl border border-slate-800 bg-slate-950/50 p-3 mt-3"><div class="text-[11px] font-bold text-cyan-300 mb-2">Connection Benchmark · 5 hasil terakhir</div><div id="speed-benchmark-history" class="text-[10px] text-slate-300">Belum ada hasil benchmark tersimpan.</div></div>
                    <div class="grid grid-cols-2 md:grid-cols-4 gap-2">
                        <div class="bg-slate-950 border border-slate-800 rounded-xl p-3">
                            <div class="text-[10px] text-slate-400">DOWNLOAD</div>
                            <div class="text-xl font-black text-cyan-300"><span id="speed-download">—</span><span class="text-xs font-semibold ml-1">Mbps</span></div>
                            <div id="speed-download-status" class="text-[9px] text-slate-500">Menunggu tes</div>
                        </div>
                        <div class="bg-slate-950 border border-slate-800 rounded-xl p-3">
                            <div class="text-[10px] text-slate-400">UPLOAD</div>
                            <div class="text-xl font-black text-violet-300"><span id="speed-upload">—</span><span class="text-xs font-semibold ml-1">Mbps</span></div>
                            <div id="speed-upload-status" class="text-[9px] text-slate-500">Menunggu tes</div>
                        </div>
                        <div class="bg-slate-950 border border-slate-800 rounded-xl p-3">
                            <div class="text-[10px] text-slate-400">LATENCY</div>
                            <div class="text-xl font-black text-emerald-300"><span id="speed-latency">—</span><span class="text-xs font-semibold ml-1">ms</span></div>
                            <div id="speed-latency-status" class="text-[9px] text-slate-500">Rata-rata latency</div>
                        </div>
                        <div class="bg-slate-950 border border-slate-800 rounded-xl p-3">
                            <div class="text-[10px] text-slate-400">STATUS</div>
                            <div id="speed-state" class="text-sm font-bold text-slate-300">Siap</div>
                            <div id="speed-elapsed" class="text-[9px] text-slate-500">Belum berjalan</div>
                        </div>
                    </div>

                    <div class="bg-slate-950/80 border border-slate-800 rounded-xl p-3">
                        <div class="flex items-center justify-between mb-2">
                            <span class="text-[11px] font-semibold text-slate-300">Progres Pengujian</span>
                            <span id="speed-progress-label" class="text-[10px] text-cyan-300">0%</span>
                        </div>
                        <div class="h-2 rounded-full bg-slate-800 overflow-hidden">
                            <div id="speed-progress" class="h-full w-0 rounded-full bg-gradient-to-r from-cyan-500 via-blue-500 to-violet-500 transition-all duration-500"></div>
                        </div>
                        <p id="speed-message" class="text-[10px] text-slate-400 mt-2">Tekan tombol untuk memulai pengujian. Tes menggunakan server Cloudflare.</p>
                    </div>

                    <div class="grid grid-cols-1 md:grid-cols-2 gap-3">
                        <div class="bg-slate-950/70 border border-slate-800 rounded-xl p-3">
                            <div class="text-[11px] font-bold text-slate-300 mb-2">Statistik Download (Mbps)</div>
                            <div class="grid grid-cols-3 gap-2 text-center">
                                <div><div class="text-[9px] text-slate-500">MIN</div><div id="speed-dl-min" class="text-sm font-bold text-cyan-300">—</div></div>
                                <div><div class="text-[9px] text-slate-500">RATA-RATA</div><div id="speed-dl-avg" class="text-sm font-bold text-cyan-300">—</div></div>
                                <div><div class="text-[9px] text-slate-500">MAKS</div><div id="speed-dl-max" class="text-sm font-bold text-cyan-300">—</div></div>
                            </div>
                        </div>
                        <div class="bg-slate-950/70 border border-slate-800 rounded-xl p-3">
                            <div class="text-[11px] font-bold text-slate-300 mb-2">Statistik Upload (Mbps)</div>
                            <div class="grid grid-cols-3 gap-2 text-center">
                                <div><div class="text-[9px] text-slate-500">MIN</div><div id="speed-ul-min" class="text-sm font-bold text-violet-300">—</div></div>
                                <div><div class="text-[9px] text-slate-500">RATA-RATA</div><div id="speed-ul-avg" class="text-sm font-bold text-violet-300">—</div></div>
                                <div><div class="text-[9px] text-slate-500">MAKS</div><div id="speed-ul-max" class="text-sm font-bold text-violet-300">—</div></div>
                            </div>
                        </div>
                    </div>

                    <div class="bg-slate-950/70 border border-slate-800 rounded-xl p-3">
                        <div class="text-[11px] font-bold text-slate-300 mb-2">Statistik Latensi (ms)</div>
                        <div class="grid grid-cols-3 gap-2 text-center">
                            <div><div class="text-[9px] text-slate-500">MIN</div><div id="speed-lat-min" class="text-sm font-bold text-emerald-300">—</div></div>
                            <div><div class="text-[9px] text-slate-500">RATA-RATA</div><div id="speed-lat-avg" class="text-sm font-bold text-emerald-300">—</div></div>
                            <div><div class="text-[9px] text-slate-500">MAKS</div><div id="speed-lat-max" class="text-sm font-bold text-emerald-300">—</div></div>
                        </div>
                    </div>

                    <div class="bg-slate-950/70 border border-slate-800 rounded-xl p-3">
                        <div class="text-[11px] font-bold text-slate-300 mb-2">Grafik Real-time (Mbps / ms)</div>
                        <div class="h-44"><canvas id="speedChart"></canvas></div>
                    </div>
                </div>

                <!-- Tab: Backup & Restore -->
                <div id="tab-backup" class="tab-pane absolute inset-0 w-full overflow-y-auto overscroll-contain space-y-3 pt-1 pr-1 opacity-0 scale-[0.985] translate-y-1 pointer-events-none hidden">
                    <section class="rounded-xl border border-cyan-900/60 bg-slate-950/50 p-3 space-y-3">
                        <div><h4 class="text-[11px] font-bold text-cyan-300">Universal Backup &amp; Restore (.tkt)</h4><p class="text-[10px] text-slate-400 mt-1">Format ZIP portabel dengan manifest, schema version, dan SHA-256. Backup dibuat dari data aktif; password router dan session token tidak pernah disertakan.</p></div>
                        <div class="flex items-center gap-2">
                            <button onclick="selectAllBackupCategories()" class="text-[9px] px-2 py-1 rounded bg-cyan-950/70 text-cyan-200 border border-cyan-900">Full Backup · Pilih Semua</button>
                            <button onclick="clearBackupCategories()" class="text-[9px] px-2 py-1 rounded bg-slate-900 text-slate-400 border border-slate-800">Kosongkan</button>
                        </div>
                        <div class="grid grid-cols-2 gap-2 text-[10px] text-slate-300">
                            <label class="flex items-center gap-2"><input data-backup-category type="checkbox" value="configuration" checked class="accent-cyan-500"> Konfigurasi</label>
                            <label class="flex items-center gap-2"><input data-backup-category type="checkbox" value="preferences" checked class="accent-cyan-500"> Preferensi</label>
                            <label class="flex items-center gap-2"><input data-backup-category type="checkbox" value="monitoring" checked class="accent-cyan-500"> Signal &amp; Quality History</label>
                            <label class="flex items-center gap-2"><input data-backup-category type="checkbox" value="devices" checked class="accent-cyan-500"> Connected Devices</label>
                            <label class="flex items-center gap-2"><input data-backup-category type="checkbox" value="events" checked class="accent-cyan-500"> Restart &amp; Service Events</label>
                            <label class="flex items-center gap-2"><input data-backup-category type="checkbox" value="data_usage" checked class="accent-cyan-500"> Data Usage</label>
                            <label class="flex items-center gap-2"><input data-backup-category type="checkbox" value="wan_diagnostics" checked class="accent-cyan-500"> WAN Diagnostics &amp; Recovery History</label>
                        </div>
                        <div class="rounded-lg border border-slate-800 bg-slate-900/70 p-2 space-y-2">
                            <label class="flex items-center gap-2 text-[10px] text-slate-300"><input id="backup-encrypted" type="checkbox" class="accent-cyan-500"> Encrypted Backup (AES-256-GCM)</label>
                            <input id="backup-password" type="password" autocomplete="new-password" placeholder="Password backup (minimal 10 karakter)" class="w-full bg-slate-950 border border-slate-700 text-xs text-slate-200 p-2 rounded-lg">
                            <p class="text-[9px] text-slate-500">Password hanya digunakan di memori untuk enkripsi/dekripsi. Tidak disimpan ke arsip, konfigurasi, maupun log.</p>
                        </div>
                        <div class="grid grid-cols-2 gap-2">
                            <button onclick="exportTktBackup()" class="bg-cyan-700 hover:bg-cyan-600 text-white text-[11px] font-semibold px-3 py-2 rounded-lg">⬇ Export Backup</button>
                            <button onclick="previewTktBackup()" class="bg-slate-800 hover:bg-slate-700 text-slate-200 text-[11px] font-semibold px-3 py-2 rounded-lg">📂 Import &amp; Preview</button>
                        </div>
                        <pre id="backup-preview" class="hidden whitespace-pre-wrap break-words rounded-lg border border-emerald-900/60 bg-emerald-950/20 p-2 text-[10px] text-emerald-200"></pre>
                        <div class="grid grid-cols-2 gap-2">
                            <select id="backup-restore-mode" class="bg-slate-950 border border-slate-700 text-xs text-slate-200 p-2 rounded-lg"><option value="merge">Merge — gabungkan &amp; deduplikasi</option><option value="replace">Replace — ganti kategori terpilih</option></select>
                            <button id="backup-restore-button" disabled onclick="restoreTktBackup()" class="disabled:opacity-40 bg-emerald-700 hover:bg-emerald-600 text-white text-[11px] font-semibold px-3 py-2 rounded-lg">Pulihkan Backup</button>
                        </div>
                        <p id="backup-operation-status" class="text-[10px] text-slate-400 min-h-[18px] break-words">Belum ada operasi backup.</p>
                    </section>
                    <section class="rounded-xl border border-emerald-900/50 bg-slate-950/50 p-3 space-y-2">
                        <div><h4 class="text-[11px] font-bold text-emerald-300">Signing Identity · Ed25519</h4><p class="text-[10px] text-slate-400 mt-1">Setiap pengguna memiliki identitas sendiri. Private key disimpan di secure storage perangkat dan tidak pernah diekspor. Bagikan hanya public identity.</p></div>
                        <pre id="backup-identity-status" class="whitespace-pre-wrap break-all rounded-lg border border-slate-800 bg-slate-900/70 p-2 text-[9px] text-slate-300">Memuat identitas…</pre>
                        <div class="grid grid-cols-2 gap-2">
                            <button onclick="exportTktPublicIdentity()" class="bg-emerald-800 hover:bg-emerald-700 text-white text-[10px] font-semibold px-3 py-2 rounded-lg">Ekspor Public Identity</button>
                            <button onclick="importTktPublicIdentity()" class="bg-slate-800 hover:bg-slate-700 text-slate-200 text-[10px] font-semibold px-3 py-2 rounded-lg">Import &amp; Trust Identity</button>
                        </div>
                        <button onclick="revokeTktPublicIdentity()" class="w-full bg-rose-950/60 hover:bg-rose-900 text-rose-200 text-[10px] font-semibold px-3 py-2 rounded-lg">Cabut Trust Identity</button>
                        <p class="text-[9px] text-slate-500">Trust hanya diberikan setelah fingerprint 64 karakter diverifikasi melalui jalur terpisah. Identitas publisher resmi yang dipin tidak dapat dicabut.</p>
                    </section>
                    <section class="rounded-xl border border-violet-900/50 bg-slate-950/50 p-3 space-y-2">
                        <h4 class="text-[11px] font-bold text-violet-300">Automatic Backup · Retention 7</h4>
                        <p class="text-[10px] text-slate-400">Windows Task Scheduler menjalankan backup setiap hari pukul 00.00 WIB dan saat user login; backup berikutnya dibuat 24 jam setelah backup otomatis terakhir. Jika perangkat mati atau jadwal terlewat, tugas catch-up berjalan saat login berikutnya atau aplikasi dibuka. Waktu eksekusi tetap mengikuti kebijakan Windows.</p>
                        <p id="backup-auto-status" class="text-[10px] text-slate-300 break-words">Memeriksa status…</p>
                        <p id="backup-auto-location" class="text-[9px] text-slate-500 break-all"></p>
                        <div class="grid grid-cols-2 gap-2">
                            <button onclick="openTktBackupFolder()" class="bg-slate-800 hover:bg-slate-700 text-slate-200 text-[10px] font-semibold px-3 py-2 rounded-lg">Buka Folder Backup</button>
                            <button onclick="deleteTktAutomaticBackups()" class="bg-rose-950/60 hover:bg-rose-900 text-rose-200 text-[10px] font-semibold px-3 py-2 rounded-lg">Hapus Backup Otomatis</button>
                        </div>
                    </section>
                </div>

                <!-- Tab 4: About & Update Details -->
                <div id="tab-about" class="tab-pane absolute inset-0 w-full overflow-y-auto overscroll-contain space-y-3 pt-1 pr-1 opacity-0 scale-[0.985] translate-y-1 pointer-events-none hidden">
                    <div class="rounded-xl border border-cyan-900/70 bg-cyan-950/20 p-4">
                        <div class="text-lg font-black tracking-wide text-cyan-300">IRA ZTE MC8501 5G LIVE SIGNAL CHARTS</div>
                        <div class="text-[11px] text-slate-400 mt-1">Versi aplikasi: <span id="about-app-version" class="text-slate-200 font-semibold">__APP_VERSION__</span></div>
                        <p class="text-[11px] text-slate-300 mt-3 leading-relaxed">Aplikasi monitoring independen untuk ZTE MC8501 5G. Pantau RSRP, RSSI, RSRQ, SINR, ping, status tower/WAN, Data Router Tambahan, Speed Test, Signal History, Smart Signal Alert, perangkat Wi-Fi/LAN, dan Restart &amp; Service Events. Preferensi aplikasi, kanal pembaruan Stable/Beta, serta pemeriksaan update tersedia melalui Settings.</p><p class="text-[10px] text-slate-500 mt-2">Data monitoring tersimpan lokal di config.json, history.json, device.json, keylog.json, dan data_usage.json. Tidak berafiliasi dengan IRA Internet Rakyat, ZTE Corporation, maupun PT. Telemedia Komunikasi Pratama.</p>
                    </div>
                    <div class="rounded-xl border border-slate-800 bg-slate-950/50 p-3 space-y-2">
                        <div class="text-[11px] font-bold text-cyan-300">Sumber & Teknologi</div>
                        <div class="text-[10px] text-slate-300 leading-relaxed">• Kode sumber dan rilis aplikasi: GitHub <b>TheKingTermux/ira-zte-live-signal-charts</b><br>• Data sinyal: endpoint lokal router ZTE MC8501 (<code>zte_nwinfo_api / nwinfo_get_netinfo</code>)<br>• Grafik: Chart.js<br>• Tampilan: Tailwind CSS<br>• Aplikasi desktop: Python + pywebview<br>• Tes download/upload: endpoint publik Cloudflare Speed Test</div>
                        <div class="flex flex-wrap gap-2 pt-1">
                            <button onclick="openExternalUrl('https://github.com/TheKingTermux/ira-zte-live-signal-charts')" class="bg-slate-800 hover:bg-slate-700 text-slate-200 text-[10px] font-semibold px-3 py-2 rounded-lg">↗ Repositori GitHub</button>
                            <button onclick="openExternalUrl('https://github.com/TheKingTermux/ira-zte-live-signal-charts/releases')" class="bg-slate-800 hover:bg-slate-700 text-slate-200 text-[10px] font-semibold px-3 py-2 rounded-lg">↗ Semua Release</button>
                        </div>
                    </div>
                    <div class="rounded-xl border border-slate-800 bg-slate-950/50 p-3 space-y-3">
                        <div class="text-[11px] font-bold text-cyan-300">Pembaruan Aplikasi</div>
                        <p class="text-[10px] text-slate-400">Pilih kanal Stable untuk rilis reguler atau Beta untuk versi pre-release. Jika pemeriksaan otomatis aktif, aplikasi hanya memeriksa update saat dibuka lalu menampilkan pop-up pilihan (Download, Lewati versi ini, atau, khusus versi beta, Jangan tampilkan lagi). Aplikasi tidak pernah mengunduh update sendiri.</p>
                        <div>
                            <label class="text-[10px] text-slate-400 block mb-1">Saluran rilis</label>
                            <select id="setting-update-channel" onchange="saveUpdatePreferences(); runUpdateCheck(false)" class="w-full bg-slate-950 border border-slate-800 text-xs text-slate-200 p-2 rounded-xl focus:outline-none focus:border-cyan-500">
                                <option value="stable">Stable — rilis resmi</option>
                                <option value="beta">Beta — pre-release</option>
                            </select>
                        </div>
                        <label class="flex items-center gap-2 text-[11px] text-slate-300">
                            <input id="setting-auto-update-check" type="checkbox" onchange="saveUpdatePreferences()" class="accent-cyan-500">
                            Periksa update otomatis saat aplikasi dibuka (tanpa unduh otomatis)
                        </label>
                        <div class="flex flex-col sm:flex-row gap-2">
                            <button id="btn-check-update" onclick="runUpdateCheck(true)" class="flex-1 bg-slate-800 hover:bg-slate-700 text-slate-200 text-[10px] font-semibold px-3 py-2 rounded-lg">🔎 Periksa Update</button>
                            <button onclick="resetUpdatePreferences()" class="flex-1 bg-slate-800 hover:bg-slate-700 text-slate-200 text-[10px] font-semibold px-3 py-2 rounded-lg">↺ Reset update yang disembunyikan</button>
                        </div>
                        <p id="update-status" class="text-[10px] text-slate-400">Belum memeriksa update.</p>
                        <div class="border-t border-slate-800 pt-3">
                            <div class="text-[11px] font-bold text-cyan-300 mb-1">Informasi Release</div>
                            <p id="about-update-details" class="text-[10px] text-slate-400">Belum ada informasi release.</p>
                            <div id="release-notes" class="hidden mt-2"></div>

                        <div class="border-t border-slate-800 pt-3 mt-3">
                            <div class="flex items-center justify-between gap-2"><div><div class="text-[11px] font-bold text-cyan-300">📚 Changelog Center</div><p class="text-[9px] text-slate-500">Semua build Beta/Stable, fitur baru, perubahan, dan perbaikan.</p></div><button onclick="loadReleaseHistory()" class="shrink-0 bg-slate-800 text-slate-200 text-[10px] font-semibold px-3 py-2 rounded-lg">Muat Riwayat</button></div>
                            <div id="release-history" class="mt-2 space-y-2"><p class="text-[10px] text-slate-500">Tekan “Muat Riwayat” untuk melihat release dan build CI.</p></div>
                        </div>
                        </div>
                    </div>
                </div>
            </div>

            <div class="pt-3 flex justify-end border-t border-slate-800 mt-3 shrink-0 bg-slate-900">
                <button onclick="animateButton(this); closeSettingsModal()" class="w-full bg-cyan-600 hover:bg-cyan-500 text-white text-xs font-semibold py-2.5 rounded-xl shadow-lg transition-all active:scale-95">Tutup</button>
            </div>
        </div>
    </div>

    <!-- Pengaturan awal: alamat IP router (muncul sekali, pertama kali aplikasi dibuka) -->
    <div id="routerSetupModal" class="fixed inset-0 z-[80] flex items-center justify-center bg-slate-950/85 backdrop-blur-sm opacity-0 pointer-events-none modal-transition">
        <div id="routerSetupBox" class="bg-slate-900 border border-cyan-500/40 p-5 rounded-2xl max-w-md w-full mx-4 max-h-[94vh] overflow-y-auto shadow-2xl shadow-cyan-500/10 text-slate-100 transform scale-95 transition-transform duration-200">
            <div class="flex items-start gap-3 pb-3 border-b border-slate-800 mb-3">
                <div class="text-3xl leading-none">🌐</div>
                <div class="min-w-0 flex-1">
                    <h3 class="text-sm font-bold text-cyan-300">Alamat IP Router</h3>
                    <p class="text-[11px] text-slate-400">Pengaturan awal</p>
                </div>
            </div>
            <p class="text-xs text-slate-300">Masukkan alamat IP router ZTE Anda. Cukup IP-nya saja, jalur <span class="font-mono text-cyan-300">/ubus</span> sudah tetap.</p>
            <p class="text-[11px] text-slate-400 mt-1">Bisa dirubah di pengaturan.</p>
            <input id="router-setup-input" type="text" inputmode="decimal" autocomplete="off" spellcheck="false" placeholder="192.168.0.1" value="192.168.0.1" onkeydown="if (event.key === 'Enter') saveRouterSetup()" class="w-full bg-slate-950 border border-slate-800 text-xs text-slate-200 p-2 rounded-xl focus:outline-none focus:border-cyan-500 transition-all font-mono mt-3">
            <p id="router-setup-status" class="text-[10px] text-slate-500 mt-2 min-h-[14px]"></p>
            <div class="flex flex-wrap gap-2 mt-3">
                <button onclick="animateButton(this); testRouterSetup()" class="bg-slate-800 hover:bg-slate-700 border border-slate-700 text-slate-200 px-3 py-2 rounded-xl text-xs font-semibold transition-all active:scale-95">Uji koneksi</button>
                <button onclick="animateButton(this); saveRouterSetup()" class="bg-cyan-600 hover:bg-cyan-500 text-white px-3 py-2 rounded-xl text-xs font-semibold transition-all active:scale-95 flex-1">Simpan &amp; mulai</button>
            </div>
            <button onclick="useDefaultRouterIp()" class="mt-3 w-full text-[11px] text-slate-400 hover:text-cyan-300 underline underline-offset-2">Pakai default (192.168.0.1)</button>
        </div>
    </div>

    <!-- Update Modal: pilih Download / Lewati versi ini / Jangan tampilkan lagi -->
    <div id="updateModal" class="fixed inset-0 z-[60] flex items-center justify-center bg-slate-950/80 backdrop-blur-sm opacity-0 pointer-events-none modal-transition">
        <div id="updateBox" class="bg-slate-900 border border-cyan-500/40 p-5 rounded-2xl max-w-md w-full mx-4 max-h-[94vh] overflow-y-auto shadow-2xl shadow-cyan-500/10 text-slate-100 transform scale-95 transition-transform duration-200">
            <div class="flex items-start gap-3 pb-3 border-b border-slate-800 mb-3">
                <div id="um-icon" class="text-3xl leading-none">⬆️</div>
                <div class="min-w-0 flex-1">
                    <h3 id="um-title" class="text-sm font-bold text-cyan-300">Pembaruan Aplikasi</h3>
                    <p id="um-subtitle" class="text-[11px] text-slate-400"></p>
                </div>
            </div>

            <div id="um-checking" class="hidden text-center py-6 space-y-3">
                <div class="mx-auto h-8 w-8 rounded-full border-2 border-slate-700 border-t-cyan-400 animate-spin"></div>
                <p class="text-xs text-slate-300">Memeriksa update di GitHub…</p>
            </div>

            <div id="um-available" class="hidden space-y-3">
                <div class="grid grid-cols-2 gap-2 text-[11px]">
                    <div class="rounded-lg bg-slate-950/60 border border-slate-800 p-2"><div class="text-[9px] uppercase font-semibold text-slate-500">Versi terpasang</div><div id="um-current" class="font-bold text-slate-200 break-all">-</div></div>
                    <div class="rounded-lg bg-slate-950/60 border border-emerald-500/30 p-2"><div class="text-[9px] uppercase font-semibold text-slate-500">Versi update</div><div id="um-latest" class="font-bold text-emerald-300 break-all">-</div></div>
                    <div class="rounded-lg bg-slate-950/60 border border-slate-800 p-2"><div class="text-[9px] uppercase font-semibold text-slate-500">Ukuran update</div><div id="um-size" class="font-bold text-slate-200">-</div></div>
                    <div class="rounded-lg bg-slate-950/60 border border-slate-800 p-2"><div class="text-[9px] uppercase font-semibold text-slate-500">Kanal</div><div id="um-channel" class="font-bold text-slate-200">-</div></div>
                </div>
                <div id="um-notes" class="hidden max-h-[26vh] overflow-y-auto pr-1"></div>
                <div class="space-y-2">
                    <button id="um-btn-download" onclick="startUpdateDownload()" class="w-full bg-cyan-600 hover:bg-cyan-500 text-white text-xs font-bold px-4 py-2.5 rounded-xl transition-all active:scale-95">⬇ Download &amp; Pasang</button>
                    <div class="grid grid-cols-2 gap-2">
                        <button id="um-btn-skip" onclick="skipUpdateVersion()" class="bg-slate-800 hover:bg-slate-700 text-slate-200 text-[11px] font-semibold px-3 py-2 rounded-xl transition-all active:scale-95">⏭ Lewati versi ini</button>
                        <button id="um-btn-hide" onclick="hideUpdateSeries()" class="bg-slate-800 hover:bg-slate-700 text-slate-200 text-[11px] font-semibold px-3 py-2 rounded-xl transition-all active:scale-95">🚫 Jangan tampilkan lagi (beta)</button>
                    </div>
                    <p id="um-hide-hint" class="text-[10px] text-slate-500 text-center leading-snug"></p>
                    <button onclick="closeUpdateModal()" class="w-full text-[11px] text-slate-400 hover:text-slate-200 py-1">Nanti saja</button>
                </div>
            </div>

            <div id="um-downloading" class="hidden space-y-3">
                <div class="flex justify-between gap-2 text-[11px]"><span id="um-dl-status" class="text-slate-300">Menyiapkan unduhan…</span><span id="um-dl-percent" class="font-bold text-cyan-300">0%</span></div>
                <div class="h-2.5 overflow-hidden rounded-full bg-slate-800"><div id="um-dl-bar" class="h-full w-0 rounded-full bg-gradient-to-r from-cyan-500 to-emerald-400 transition-[width] duration-200"></div></div>
                <div class="grid grid-cols-2 gap-2 text-[11px]">
                    <div class="rounded-lg bg-slate-950/60 border border-slate-800 p-2"><div class="text-[9px] uppercase font-semibold text-slate-500">Versi update</div><div id="um-dl-version" class="font-bold text-emerald-300 break-all">-</div></div>
                    <div class="rounded-lg bg-slate-950/60 border border-slate-800 p-2"><div class="text-[9px] uppercase font-semibold text-slate-500">Ukuran</div><div id="um-dl-size" class="font-bold text-slate-200">-</div></div>
                    <div class="rounded-lg bg-slate-950/60 border border-slate-800 p-2"><div class="text-[9px] uppercase font-semibold text-slate-500">Kecepatan</div><div id="um-dl-speed" class="font-bold text-slate-200">-</div></div>
                    <div class="rounded-lg bg-slate-950/60 border border-slate-800 p-2"><div class="text-[9px] uppercase font-semibold text-slate-500">Perkiraan selesai</div><div id="um-dl-eta" class="font-bold text-slate-200">-</div></div>
                </div>
                <p id="um-dl-note" class="text-[10px] text-slate-500 text-center leading-snug">Jangan tutup aplikasi selama unduhan berlangsung.</p>
                <button id="um-dl-close" onclick="closeUpdateModal()" class="hidden w-full bg-slate-800 hover:bg-slate-700 text-slate-200 text-xs font-semibold px-3 py-2 rounded-xl">Tutup</button>
            </div>

            <div id="um-none" class="hidden text-center py-3 space-y-3">
                <p id="um-none-text" class="text-xs text-slate-300 leading-relaxed">Tidak ada update. Aplikasi sudah menggunakan versi terbaru.</p>
                <button onclick="closeUpdateModal()" class="w-full bg-slate-800 hover:bg-slate-700 text-slate-200 text-xs font-semibold px-3 py-2 rounded-xl">Tutup</button>
            </div>

            <div id="um-error" class="hidden text-center py-3 space-y-3">
                <p id="um-error-text" class="text-xs text-orange-300 leading-relaxed break-words">Terjadi kesalahan.</p>
                <div class="grid grid-cols-2 gap-2">
                    <button id="um-btn-retry" onclick="retryUpdateAction()" class="bg-cyan-700 hover:bg-cyan-600 text-white text-xs font-semibold px-3 py-2 rounded-xl">Coba lagi</button>
                    <button onclick="closeUpdateModal()" class="bg-slate-800 hover:bg-slate-700 text-slate-200 text-xs font-semibold px-3 py-2 rounded-xl">Tutup</button>
                </div>
            </div>
        </div>
    </div>

    <!-- TKT Backup Warning Modal: styled consistently with the tower-disconnect alert. -->
    <div id="tktConfirmModal" class="fixed inset-0 z-[80] flex items-center justify-center bg-slate-950/70 backdrop-blur-sm opacity-0 pointer-events-none modal-transition" aria-hidden="true">
        <div id="tktConfirmBox" role="alertdialog" aria-modal="true" aria-labelledby="tkt-confirm-title" aria-describedby="tkt-confirm-message" class="bg-slate-900 border-2 border-amber-500/80 p-6 rounded-2xl max-w-md w-full mx-4 max-h-[94vh] overflow-y-auto shadow-2xl shadow-amber-500/20 text-slate-100 transform scale-95 transition-transform duration-250">
            <div id="tkt-confirm-icon" class="w-12 h-12 bg-amber-500/10 text-amber-400 rounded-xl flex items-center justify-center mx-auto mb-3 text-2xl font-bold">⚠️</div>
            <h3 id="tkt-confirm-title" class="text-lg font-bold text-amber-400 text-center mb-2">PERINGATAN BACKUP</h3>
            <div id="tkt-confirm-message" class="text-xs text-slate-300 text-center leading-relaxed whitespace-pre-line mb-5"></div>
            <div class="grid grid-cols-2 gap-2">
                <button id="tkt-confirm-cancel" type="button" class="bg-slate-800 hover:bg-slate-700 text-slate-300 font-semibold py-2.5 px-4 rounded-xl text-xs transition-all active:scale-95">Batalkan</button>
                <button id="tkt-confirm-accept" type="button" class="bg-amber-600 hover:bg-amber-500 text-white font-semibold py-2.5 px-4 rounded-xl text-xs shadow-lg transition-all active:scale-95">Lanjutkan</button>
            </div>
        </div>
    </div>

    <!-- Disconnected Alert Popup Modal (Animated with Recheck Button) -->
    <div id="disconnectModal" class="fixed inset-0 z-50 flex items-center justify-center bg-slate-950/70 backdrop-blur-sm opacity-0 pointer-events-none modal-transition">
        <div id="disconnectBox" class="bg-slate-900 border-2 border-orange-500/80 p-6 rounded-2xl max-w-md w-full mx-4 max-h-[94vh] overflow-y-auto shadow-2xl shadow-orange-500/20 text-slate-100 transform scale-95 transition-transform duration-250">
            <div class="w-12 h-12 bg-orange-500/10 text-orange-500 rounded-xl flex items-center justify-center mx-auto mb-3 text-2xl font-bold animate-bounce">⚠️</div>
            <h3 id="modal-title-disc" class="text-lg font-bold text-orange-400 text-center mb-1">KONEKSI TOWER TERPUTUS!</h3>
            <p id="modal-desc-disc" class="text-xs text-slate-300 text-center mb-1">Sinyal bar terdeteksi 0 atau terputus dari jaringan utama.</p>
            <p id="disc-elapsed" class="text-[10px] text-slate-500 text-center mb-2"></p>
            <div id="disc-details" class="max-h-[34vh] overflow-y-auto pr-1 mb-3 text-left"></div>
            <label class="flex items-center justify-center gap-2 text-[11px] text-slate-300 mb-3 cursor-pointer select-none">
                <input id="disc-suppress-checkbox" type="checkbox" onchange="onIssuePopupSuppressChange(this.checked)" class="accent-cyan-500">
                Jangan tampilkan pop-up ini lagi
            </label>
            <div class="space-y-2">
                <button onclick="animateButton(this); manualReconnectCheck()" id="btn-recheck" class="w-full bg-cyan-600 hover:bg-cyan-500 text-white font-semibold py-2.5 px-4 rounded-xl text-xs shadow-lg transition-all active:scale-95">🔄 Uji Ulang Koneksi Internet</button>
                <button onclick="animateButton(this); closeDisconnectModal()" class="w-full bg-slate-800 hover:bg-slate-700 text-slate-300 font-semibold py-2 px-4 rounded-xl text-xs transition-all active:scale-95">Tutup Peringatan</button>
            </div>
        </div>
    </div>

    <!-- Router Session Re-authentication Alert Modal -->
    <div id="routerSessionModal" class="fixed inset-0 z-[60] flex items-center justify-center bg-slate-950/70 backdrop-blur-sm opacity-0 pointer-events-none modal-transition">
        <div id="routerSessionBox" class="bg-slate-900 border-2 border-amber-500/80 p-6 rounded-2xl max-w-md w-full mx-4 shadow-2xl shadow-amber-500/20 text-slate-100 transform scale-95 transition-transform duration-250">
            <div id="router-session-icon" class="w-12 h-12 bg-amber-500/10 text-amber-400 rounded-xl flex items-center justify-center mx-auto mb-3 text-2xl font-bold">🔐</div>
            <h3 id="router-session-title" class="text-lg font-bold text-amber-400 text-center mb-2">MEMPERBARUI SESI ROUTER...</h3>
            <p id="router-session-desc" class="text-xs text-slate-300 text-center mb-4">Aplikasi sedang memperbarui autentikasi router. Mohon tunggu sebentar.</p>
            <div id="router-session-countdown" class="hidden mb-4">
                <div class="flex items-center justify-between gap-2 mb-2">
                    <span class="text-[10px] text-slate-400">Modal akan tertutup otomatis dalam 10 detik</span>
                    <span class="text-[10px] font-semibold text-amber-300">10s</span>
                </div>
                <div class="router-session-countdown-track"><div id="router-session-countdown-bar" class="router-session-countdown-bar"></div></div>
            </div>
            <div id="router-session-actions" class="space-y-2">
                <button id="router-session-login-button" onclick="openRouterLoginPanel()" class="hidden w-full bg-amber-600 hover:bg-amber-500 text-white font-semibold py-2.5 px-4 rounded-xl text-xs shadow-lg transition-all active:scale-95">🔑 Login Ulang</button>
                <button onclick="closeRouterSessionModal()" class="w-full bg-slate-800 hover:bg-slate-700 text-slate-300 font-semibold py-2 px-4 rounded-xl text-xs transition-all active:scale-95">Tutup</button>
            </div>
        </div>
    </div>

    <!-- Reconnected Alert Popup Modal (Animated) -->
    <div id="reconnectModal" class="fixed inset-0 z-50 flex items-center justify-center bg-slate-950/70 backdrop-blur-sm opacity-0 pointer-events-none modal-transition">
        <div id="reconnectBox" class="bg-slate-900 border-2 border-emerald-500/80 p-6 rounded-2xl max-w-md w-full mx-4 shadow-2xl shadow-emerald-500/20 text-slate-100 transform scale-95 transition-transform duration-250">
            <div class="w-12 h-12 bg-emerald-500/10 text-emerald-500 rounded-xl flex items-center justify-center mx-auto mb-3 text-2xl font-bold animate-bounce">✅</div>
            <h3 class="text-lg font-bold text-emerald-400 text-center mb-1">KONEKSI KEMBALI NORMAL!</h3>
            <p class="text-xs text-slate-300 text-center mb-4">Tower dan akses internet berhasil tersambung kembali dengan lancar dan stabil.</p>
            <button onclick="animateButton(this); closeReconnectModal()" class="w-full bg-emerald-600 hover:bg-emerald-500 text-white font-semibold py-2.5 px-4 rounded-xl text-xs shadow-lg transition-all active:scale-95">Tutup Peringatan</button>
        </div>
    </div>

    <!-- History Log Modal (Animated) -->
    <div id="historyModal" class="fixed inset-0 z-50 flex items-center justify-center bg-slate-950/70 backdrop-blur-sm opacity-0 pointer-events-none modal-transition">
        <div id="historyBox" class="bg-slate-900 border border-slate-800 p-5 rounded-2xl max-w-lg w-full mx-4 shadow-2xl max-h-[80vh] flex flex-col text-slate-100 transform scale-95 transition-transform duration-250">
            <div class="flex justify-between items-center mb-3 pb-2 border-b border-slate-800">
                <h3 class="text-sm font-bold text-cyan-400 flex items-center gap-2">🔔 Riwayat Jaringan & Pemutusan</h3>
                <button onclick="animateButton(this); toggleHistoryModal()" class="text-slate-400 hover:text-white text-xs font-bold px-2 py-1 rounded-lg bg-slate-800">✕</button>
            </div>
            <div id="history-list" class="overflow-y-auto space-y-2 flex-grow pr-1 text-xs">
                <div class="text-center text-slate-500 py-6">Belum ada riwayat tercatat dalam sesi ini.</div>
            </div>
            <div class="mt-3 pt-2 border-t border-slate-800 flex justify-end">
                <button onclick="animateButton(this); clearHistory()" class="text-[11px] bg-slate-800 hover:bg-slate-700 text-slate-300 px-3 py-1.5 rounded-lg transition-all active:scale-95">Bersihkan Riwayat</button>
            </div>
        </div>
    </div>

    <script>
        // Date formatting follows the operating system timezone; WIB is appended by shared formatters.
        window.__iraStartupEvents = window.__iraStartupEvents || [];
        window.__iraReportStartup = function(kind, detail) {
            const item = { kind: String(kind || 'event').slice(0, 80), detail: String(detail || '').slice(0, 1200) };
            const api = window.pywebview && window.pywebview.api;
            if (api && typeof api.log_startup_event === 'function') {
                try { const result = api.log_startup_event(item.kind, item.detail); if (result && result.catch) result.catch(() => {}); }
                catch (_) { window.__iraStartupEvents.push(item); }
            } else window.__iraStartupEvents.push(item);
            try { console.error('[IRA startup]', item.kind, item.detail); } catch (_) {}
        };
        window.__iraFlushStartupEvents = function() {
            const api = window.pywebview && window.pywebview.api;
            if (!api || typeof api.log_startup_event !== 'function') return;
            const pending = window.__iraStartupEvents.splice(0);
            pending.forEach(item => {
                try { const result = api.log_startup_event(item.kind, item.detail); if (result && result.catch) result.catch(() => {}); }
                catch (_) { window.__iraStartupEvents.push(item); }
            });
        };
        window.addEventListener('pywebviewready', window.__iraFlushStartupEvents);

        // Tailwind is compiled to static CSS during the build and embedded before WebView starts.
        // Register diagnostics before third-party scripts so initialization errors are not missed.
        window.__iraFrontendRuntimeErrors = [];
        window.addEventListener('error', function(event) {
            const detail = (event && event.message || 'Unknown error') + ' | ' +
                (event && event.filename || '') + ':' + (event && event.lineno || 0) + ':' + (event && event.colno || 0);
            window.__iraFrontendRuntimeErrors.push(detail);
            if (window.__iraFrontendRuntimeErrors.length > 30) window.__iraFrontendRuntimeErrors.shift();
        });
        window.addEventListener('load', function() {
            setTimeout(function() {
                try {
                    const probe = document.querySelector('.flex');
                    const flexReady = !!probe && window.getComputedStyle(probe).display === 'flex';
                    const status = window.__iraFrontendRuntimeStatus || {};
                    status.tailwindStylesReady = flexReady;
                    window.__iraFrontendRuntimeStatus = status;
                    if (!flexReady && typeof window.__iraLoadTailwindCssFallback === 'function') {
                        window.__iraLoadTailwindCssFallback('Utility .flex belum aktif dari CSS lokal.');
                    }
                    status.chartGlobalAvailable = typeof window.Chart === 'function';
                    if (!status.chartGlobalAvailable && typeof window.__iraLoadChartFallback === 'function') {
                        window.__iraLoadChartFallback('Chart.js lokal tidak menghasilkan window.Chart.');
                    } else if (status.chartGlobalAvailable) {
                        // Retry charts created too early while the Chart.js runtime was unavailable.
                        try {
                            if (typeof ensureSignalHistoryCharts === 'function') {
                                ensureSignalHistoryCharts();
                                renderSignalHistory();
                            }
                            if (typeof renderNetworkQualityHistory === 'function') renderNetworkQualityHistory();
                        } catch (error) {
                            if (window.__iraReportStartup) window.__iraReportStartup(
                                'history_chart_runtime_retry_error', error?.stack || error?.message || error
                            );
                        }
                    }
                } catch (error) {
                    if (window.__iraReportStartup) window.__iraReportStartup('frontend_runtime_check_error', error?.stack || error?.message || error);
                }
            }, 1200);
        });

        window.addEventListener('error', function(event) {
            window.__iraReportStartup('javascript_error',
                (event && event.message || 'Unknown error') + ' | ' +
                (event && event.filename || '') + ':' + (event && event.lineno || 0) + ':' + (event && event.colno || 0));
        });
        window.addEventListener('unhandledrejection', function(event) {
            const reason = event && event.reason;
            window.__iraReportStartup('unhandled_rejection', reason && (reason.stack || reason.message) || reason || 'Unknown rejection');
        });
        document.addEventListener('DOMContentLoaded', function() {
            setTimeout(function() {
                const splash = document.getElementById('splash');
                if (!splash || window.__iraSplashFinished) return;
                window.__iraReportStartup('splash_timeout', 'Splash masih aktif 10 detik setelah DOMContentLoaded.');
                if (document.getElementById('ira-startup-failure')) return;
                const panel = document.createElement('div');
                panel.id = 'ira-startup-failure';
                panel.style.cssText = 'margin:18px auto 0;max-width:520px;padding:14px;border:1px solid #b45309;border-radius:12px;background:#1c1917;color:#fef3c7;font:12px/1.5 system-ui,sans-serif;text-align:left;';
                const heading = document.createElement('strong'); heading.textContent = 'Dashboard belum berhasil diinisialisasi';
                const message = document.createElement('p');
                message.style.cssText = 'margin:6px 0 10px;color:#fde68a;';
                message.textContent = 'Proses startup belum selesai. Kirim file %LOCALAPPDATA%/IRA ZTE Live Signal Charts/logs/startup.log agar penyebabnya bisa ditelusuri.';
                const retry = document.createElement('button'); retry.type = 'button'; retry.textContent = 'Muat ulang aplikasi';
                retry.style.cssText = 'padding:7px 12px;border-radius:8px;background:#b45309;color:white;font-weight:700;';
                retry.addEventListener('click', function() { window.location.reload(); });
                panel.appendChild(heading); panel.appendChild(message); panel.appendChild(retry); splash.appendChild(panel);
            }, 10000);
        });
    </script>
    <script>
        // Akses penyimpanan yang aman: localStorage bisa melempar SecurityError
        // di WebView (halaman dari string HTML). Tanpa ini satu error saja
        // menghentikan inisialisasi dan status terus "Menghubungkan...".
        const safeStorage = (function() {
            const mem = {};
            let ok = false;
            try {
                window.localStorage.setItem('__probe__', '1');
                window.localStorage.removeItem('__probe__');
                ok = true;
            } catch (e) { ok = false; }
            return {
                getItem: function(k) {
                    if (ok) { try { return window.localStorage.getItem(k); } catch (e) {} }
                    return Object.prototype.hasOwnProperty.call(mem, k) ? mem[k] : null;
                },
                setItem: function(k, v) {
                    mem[k] = String(v);
                    if (ok) { try { window.localStorage.setItem(k, String(v)); } catch (e) {} }
                    persistSetting(k, String(v));
                },
                removeItem: function(k) {
                    delete mem[k];
                    if (ok) { try { window.localStorage.removeItem(k); } catch (e) {} }
                    persistSetting(k, null);
                },
                // Memulihkan nilai dari backend ke penyimpanan lokal TANPA menuliskannya kembali ke backend.
                restore: function(k, v) {
                    mem[k] = String(v);
                    if (ok) { try { window.localStorage.setItem(k, String(v)); } catch (e) {} }
                },
                clearPreferences: function() {
                    const keys = [
                        'auto_update_check', 'router_freq', 'router_ping_freq', 'router_theme',
                        'suppress_internet_popup', 'suppress_tower_popup', 'update_channel',
                        'update_hidden_series', 'update_skipped_tag', 'signal_history_paused',
                        'quality_history_paused', 'usage_history_paused', 'history_pointer_details_hidden',
                        'signal_history_paused_phase', 'quality_history_paused_phase', 'usage_history_paused_phase',
                        'history_pointer_defaults_v2', 'history_pointer_details_by_section'
                    ];
                    keys.forEach(key => {
                        delete mem[key];
                        if (ok) { try { window.localStorage.removeItem(key); } catch (e) {} }
                    });
                }
            };
        })();

        // ===== Pengaturan yang bertahan antar-sesi =====
        // WebView (mode privat) tidak menyimpan localStorage setelah aplikasi ditutup, sehingga kanal pembaruan, tema,
        // dll. kembali ke bawaan. Setiap perubahan ditulis juga ke backend (berkas konfigurasi pengguna) dan dipulihkan
        // saat aplikasi mulai (hydratePersistedSettings). Perubahan sebelum pemulihan selesai diabaikan agar nilai
        // bawaan tidak menimpa pengaturan tersimpan.
        const PERSISTED_SETTING_KEYS = ['auto_update_check', 'router_freq', 'router_ping_freq', 'router_theme', 'suppress_internet_popup', 'suppress_tower_popup', 'update_channel', 'update_hidden_series', 'update_skipped_tag', 'signal_history_paused', 'quality_history_paused', 'history_pointer_details_hidden', 'usage_history_paused', 'signal_history_paused_phase', 'quality_history_paused_phase', 'usage_history_paused_phase'];
        let persistBackendReady = false;

        function persistSetting(key, value) {
            if (!persistBackendReady || PERSISTED_SETTING_KEYS.indexOf(key) < 0) return;
            const api = window.pywebview && window.pywebview.api;
            if (!api) return;
            try {
                const call = value === null
                    ? (typeof api.remove_ui_setting === 'function' ? api.remove_ui_setting(key) : null)
                    : (typeof api.set_ui_setting === 'function' ? api.set_ui_setting(key, value) : null);
                if (call && call.catch) call.catch(error => console.error('Gagal menyimpan pengaturan ' + key + ':', error));
            } catch (error) {
                console.error('Gagal menyimpan pengaturan ' + key + ':', error);
            }
        }

        async function hydratePersistedSettings() {
            try {
                const api = window.pywebview && window.pywebview.api;
                if (api && typeof api.get_ui_settings === 'function') {
                    const stored = await api.get_ui_settings();
                    if (stored && typeof stored === 'object') {
                        Object.keys(stored).forEach(key => {
                            if (PERSISTED_SETTING_KEYS.indexOf(key) >= 0) safeStorage.restore(key, stored[key]);
                        });
                    }
                }
            } catch (error) {
                console.error('Gagal memulihkan pengaturan tersimpan:', error);
            }
            persistBackendReady = true;
        }

        // ===== Splash screen: judul -> logo IRA -> jeda 3 detik -> dashboard dimuat =====
        // Diletakkan di awal skrip agar tetap berjalan walau kode lain gagal; timer-nya tidak
        // bergantung pada kode lain sehingga splash tidak mungkin menutupi dashboard selamanya.
        const SPLASH_LOGO_AT_MS = 1000;   // logo muncul setelah judul
        const SPLASH_HOLD_MS = 3000;      // jeda setelah logo muncul, baru dashboard dimuat
        const SPLASH_FADE_MS = 550;
        let splashFinished = false;
        const splashWaiters = [];
        window.__iraSplashFinished = false;

        function runSplashCallback(callback) {
            try {
                const result = callback();
                if (result && typeof result.catch === 'function') result.catch(error => {
                    console.error('Callback startup setelah splash gagal:', error);
                    if (window.__iraReportStartup) window.__iraReportStartup('splash_callback_error', error?.stack || error?.message || error);
                });
            } catch (error) {
                console.error('Callback startup setelah splash gagal:', error);
                if (window.__iraReportStartup) window.__iraReportStartup('splash_callback_error', error?.stack || error?.message || error);
            }
        }
        function whenSplashDone(callback) {
            if (splashFinished) { runSplashCallback(callback); return; }
            splashWaiters.push(callback);
        }

        function finishSplash() {
            if (splashFinished) return;
            splashFinished = true;
            try { window.sessionStorage.setItem('ira_splash_seen', '1'); } catch (error) { /* diabaikan */ }
            const splash = document.getElementById('splash');
            if (splash) {
                splash.classList.add('splash-hide');
                setTimeout(() => { if (splash.parentNode) splash.parentNode.removeChild(splash); }, SPLASH_FADE_MS + 150);
            }
            window.__iraSplashFinished = true;
            if (window.__iraReportStartup) window.__iraReportStartup('splash_finished', 'Splash timer selesai.');
            splashWaiters.splice(0).forEach(runSplashCallback);
        }

        function startSplash() {
            const splash = document.getElementById('splash');
            if (!splash) { finishSplash(); return; }
            let seen = false;
            try { seen = window.sessionStorage.getItem('ira_splash_seen') === '1'; } catch (error) { /* diabaikan */ }
            // Halaman dimuat ulang dalam sesi yang sama (mis. Android memulihkan aplikasi): lewati splash.
            if (seen) { splash.style.transition = 'none'; finishSplash(); return; }
            const reduceMotion = !!(window.matchMedia && window.matchMedia('(prefers-reduced-motion: reduce)').matches);
            if (reduceMotion) splash.classList.add('splash-static');
            splash.style.setProperty('--splash-hold', (SPLASH_HOLD_MS / 1000) + 's');
            setTimeout(finishSplash, reduceMotion ? 1500 : SPLASH_LOGO_AT_MS + SPLASH_HOLD_MS);
        }

        startSplash();

        if (window.Chart && typeof window.Chart === 'function') {
            window.Chart.defaults.color = '#64748b';
            window.Chart.defaults.font.family = 'ui-sans-serif, system-ui, sans-serif';
        } else {
            console.error('Chart.js lokal tidak tersedia; mencoba CDN fallback.');
            if (typeof window.__iraLoadChartFallback === 'function') {
                window.__iraLoadChartFallback('Chart.js belum tersedia saat inisialisasi aplikasi.');
            } else if (window.__iraReportStartup) {
                window.__iraReportStartup('chart_runtime_missing', 'Fallback Chart.js tidak terinisialisasi.');
            }
        }

        const CHART_ANIMATE = true;
        // ===== Grafik: jumlah titik adaptif (30 / 15), sumbu ping mulai dari 0, pembaruan halus =====
        // Layar sempit (HP, atau jendela desktop yang dikecilkan) memakai 15 titik agar titik tidak berdesakan
        // dan tidak keluar dari bingkai grafik; layar lebar kembali ke 30 titik.
        const MAX_POINTS_WIDE = 30;
        const MAX_POINTS_NARROW = 15;
        const NARROW_BELOW_PX = 1240;   // lebar di bawah ini -> 15 titik
        const WIDE_FROM_PX = 1300;      // mulai lebar ini -> kembali 30 titik (celah 1240-1300 mencegah berkedip saat resize)

        function computeMaxDataPoints(current) {
            const width = window.innerWidth || (document.documentElement && document.documentElement.clientWidth) || 0;
            if (width > 0 && width < NARROW_BELOW_PX) return MAX_POINTS_NARROW;
            if (width === 0 || width >= WIDE_FROM_PX) return MAX_POINTS_WIDE;
            return current === MAX_POINTS_WIDE ? MAX_POINTS_WIDE : MAX_POINTS_NARROW;   // zona celah: pertahankan
        }

        function chartRefreshMode() {
            // Tanpa animasi bila dimatikan oleh platform atau jendela sedang tersembunyi/diminimalkan.
            return (!CHART_ANIMATE || document.hidden) ? 'none' : undefined;
        }

        function refreshChart(chart) { chart.update(chartRefreshMode()); }

        function trimChartPoints(chart) {
            const labels = chart.data.labels;
            const data = chart.data.datasets[0].data;
            let trimmed = false;
            while (labels.length > maxDataPoints) { labels.shift(); data.shift(); trimmed = true; }
            return trimmed;
        }

        // Ping tidak mungkin negatif: batas bawah SELALU 0, dan label sumbu memakai kelipatan "bulat"
        // (mis. 0, 5, 10, 15) agar teratur. Nilai null (timeout) diabaikan.
        function applyPingYAxis(chart) {
            const values = chart.data.datasets[0].data.map(Number).filter(value => Number.isFinite(value) && value >= 0);
            const maxValue = values.length ? Math.max(...values) : 0;
            const target = Math.max(maxValue * 1.15, 4);
            const steps = [1, 2, 5, 10, 20, 25, 50, 100, 200, 250, 500, 1000, 2000, 5000];
            const step = steps.find(candidate => target / candidate <= 4) || steps[steps.length - 1];
            const y = chart.options.scales.y;
            y.beginAtZero = true;
            y.min = 0;
            y.max = Math.max(step * 2, Math.ceil(target / step) * step);
            // Keep the ping graph readable and consistent: exactly three Y-axis labels.
            y.ticks.count = 3;
            y.ticks.maxTicksLimit = 3;
            y.ticks.autoSkip = false;
            delete y.ticks.stepSize;
        }

        function applyMaxDataPoints() {
            const next = computeMaxDataPoints(maxDataPoints);
            if (next === maxDataPoints) return;
            maxDataPoints = next;
            onMaxDataPointsChanged();
        }

        let chartResizeTimer = null;
        window.addEventListener('resize', () => {
            clearTimeout(chartResizeTimer);
            chartResizeTimer = setTimeout(applyMaxDataPoints, 150);
        });

        let maxDataPoints = computeMaxDataPoints(MAX_POINTS_WIDE);

        function onMaxDataPointsChanged() {
            [chartRsrp, chartRssi, chartRsrq, chartSinr, chartPing].forEach(chart => {
                if (trimChartPoints(chart)) refreshChart(chart);
            });
        }
        let connectionHistory = [];
        // Connection state is debounced so a single timeout does not cause alert/recovery flapping.
        function readLocalHistory(key){try{const v=JSON.parse(safeStorage.getItem(key)||'[]');return Array.isArray(v)?v:[];}catch(_){return[];}}
        function writeLocalHistory(key,v){try{safeStorage.setItem(key,JSON.stringify(v));}catch(e){console.warn('Gagal menyimpan histori lokal:',e);}}
        function formatDurationMs(ms){const n=Math.max(0,Math.floor(Number(ms)/1000)),d=Math.floor(n/86400),h=Math.floor(n%86400/3600),m=Math.floor(n%3600/60),s=n%60;const parts=[];if(d)parts.push(d+' hari');if(h)parts.push(h+' jam');if(m)parts.push(m+' mnt');if(s||!parts.length)parts.push(s+' dtk');return parts.join(' ');}
        const QUALITY_SCORE_HISTORY_LIMIT=10080,QUALITY_SCORE_SNAPSHOT_INTERVAL=60000,QUALITY_SCORE_DISPLAY_INTERVAL=300000,QUALITY_SCORE_SUDDEN_DELTA=10;
        // Keep the previous local cache available while history.json is being read or recovered.
        let persistedQualityScoreHistory=readLocalHistory('ira_network_quality_history_v1').map(({displayed,...item})=>({...item,reason:item.reason||'legacy'}));
        // Quality history follows the same load-before-write lifecycle as Data Usage History,
        // but its durable source remains history.json (quality_score_history).
        let pendingQualityScoreHistory=[];
        let qualityScoreHistoryChart=null;
        let qualityHistoryRenderDiagnosticSent=false;
        function renderNetworkQualityHistory(){
            const canvas=document.getElementById('insight-quality-history-chart');
            const status=document.getElementById('quality-score-history-status');
            if(!canvas){
                if(status)status.textContent='Canvas Quality Score History tidak ditemukan.';
                if(window.__iraReportStartup)window.__iraReportStartup('quality_history_canvas_missing','Elemen #insight-quality-history-chart tidak ditemukan.');
                return;
            }
            if(typeof Chart!=='function'){
                if(status)status.textContent='Menunggu runtime Chart.js untuk menampilkan histori…';
                return;
            }
            if(!qualityScoreHistoryChart){
                try{
                    qualityScoreHistoryChart=createSignalHistoryChart('insight-quality-history-chart','#34d399','Quality Score','', 'quality');
                    if(qualityScoreHistoryChart){
                        qualityScoreHistoryChart.options.scales.y.min=0;
                        qualityScoreHistoryChart.options.scales.y.max=100;
                        qualityScoreHistoryChart.options.plugins.tooltip.callbacks.label=context=>'Quality Score: '+context.parsed.y+'/100';
                        qualityScoreHistoryChart.options.plugins.tooltip.callbacks.title=context=>{
                            const sample=qualityScoreHistoryChart.$qualityVisible?.[context[0]?.dataIndex];
                            return sample?new Date(sample.timestamp).toLocaleString('id-ID'):'';
                        };
                    }
                }catch(error){
                    if(status)status.textContent='Gagal membuat grafik Quality Score: '+(error?.message||error);
                    if(window.__iraReportStartup)window.__iraReportStartup('quality_history_chart_create_error',error?.stack||error?.message||error);
                    return;
                }
            }
            if(!qualityScoreHistoryChart){
                if(status)status.textContent='Grafik Quality Score belum berhasil diinisialisasi.';
                return;
            }
            const period=document.getElementById('quality-score-history-period')?.value||'all';
            const cutoff=period==='all'?0:Date.now()-Number(period);
            // Normalize + keep every valid record (old and new), sorted ascending.
            const normalized=persistedQualityScoreHistory.map(item=>{
                let ts=Number(item?.timestamp);
                const score=Number(item?.score);
                if(ts>0&&ts<1e12)ts*=1000;
                if(!Number.isFinite(ts)||ts<=0||!Number.isFinite(score))return null;
                return {score:Math.max(0,Math.min(100,Math.round(score))),timestamp:ts};
            }).filter(Boolean).sort((a,b)=>a.timestamp-b.timestamp);
            // Deduplicate by timestamp (prefer later definition already sorted).
            const dedup=new Map();
            normalized.forEach(item=>dedup.set(item.timestamp,item));
            const all=[...dedup.values()].sort((a,b)=>a.timestamp-b.timestamp);
            persistedQualityScoreHistory=all.slice(-QUALITY_SCORE_HISTORY_LIMIT);
            const source=persistedQualityScoreHistory.filter(item=>item.timestamp>=cutoff);
            const visible=source;
            qualityScoreHistoryChart.$qualityVisible=visible;
            qualityScoreHistoryChart.$historySamples=visible;
            const spanMs=visible.length>=2?(visible[visible.length-1].timestamp-visible[0].timestamp):0;
            const multiDay=spanMs>=36e5*20; // ~20 hours → show date on labels
            qualityScoreHistoryChart.data.labels=visible.map(item=>{
                const d=new Date(item.timestamp);
                return multiDay
                    ? d.toLocaleString('id-ID',{day:'2-digit',month:'2-digit',hour:'2-digit',minute:'2-digit'})
                    : d.toLocaleTimeString('id-ID',{hour:'2-digit',minute:'2-digit'});
            });
            const dataset=qualityScoreHistoryChart.data.datasets[0];
            dataset.data=visible.map(item=>Number(item.score));
            dataset.pointRadius=3;
            dataset.pointHoverRadius=5;
            dataset.pointBackgroundColor='#34d399';
            try{
                qualityScoreHistoryChart.update(visible.length>80?'none':undefined);
            }catch(error){
                if(status)status.textContent='Gagal memperbarui grafik Quality Score: '+(error?.message||error);
                if(window.__iraReportStartup)window.__iraReportStartup('quality_history_chart_update_error',error?.stack||error?.message||error);
                return;
            }
            // Do not report the pre-load placeholder render as the final history state.
            // Emit the first diagnostic only after the durable file/cache merge is complete.
            if(historyFileLoaded&&!qualityHistoryRenderDiagnosticSent){
                qualityHistoryRenderDiagnosticSent=true;
                if(window.__iraReportStartup)window.__iraReportStartup('quality_history_rendered',
                    'source=history.json+cache; records='+persistedQualityScoreHistory.length+
                    '; visible='+visible.length+'; canvas=true; chart=true; period='+period+
                    '; file_loaded=true; last_timestamp='+
                    (persistedQualityScoreHistory[persistedQualityScoreHistory.length-1]?.timestamp||'none'));
            }
            const latest=persistedQualityScoreHistory[persistedQualityScoreHistory.length-1];
            if(status){
                if(!persistedQualityScoreHistory.length){
                    status.textContent='Belum ada histori kualitas jaringan.';
                }else{
                    status.textContent='Terbaru: '+latest.score+'/100 · '+new Date(latest.timestamp).toLocaleString('id-ID')
                        +' · '+visible.length+' titik ditampilkan / '+persistedQualityScoreHistory.length+' total tersimpan';
                }
            }
        }
        function appendQualityScoreHistory(sample){
            const timestamp=Number(sample?.timestamp),score=Number(sample?.score);
            if(!Number.isFinite(timestamp)||timestamp<=0||!Number.isFinite(score))return false;
            const normalized={timestamp:Math.round(timestamp),score:Math.max(0,Math.min(100,Math.round(score)))};
            const existing=persistedQualityScoreHistory.findIndex(item=>Number(item.timestamp)===normalized.timestamp);
            if(existing>=0)persistedQualityScoreHistory[existing]=normalized;
            else persistedQualityScoreHistory.push(normalized);
            persistedQualityScoreHistory.sort((a,b)=>a.timestamp-b.timestamp);
            if(persistedQualityScoreHistory.length>QUALITY_SCORE_HISTORY_LIMIT)
                persistedQualityScoreHistory=persistedQualityScoreHistory.slice(-QUALITY_SCORE_HISTORY_LIMIT);
            return true;
        }
        function saveQualityScoreHistory(){
            // history.json is the durable source; localStorage is retained only as a
            // compatibility/recovery cache for installations with older app versions.
            try{safeStorage.setItem('ira_network_quality_history_v1',JSON.stringify(persistedQualityScoreHistory));}
            catch(error){console.warn('Quality score compatibility cache:',error);}
            // Persist each new quality sample immediately; writes are serialized by the file queue.
            persistHistoryFile(true);
        }
        function recordNetworkQualityHistory(score){
            const target=document.getElementById('quality-score-history-status');
            if(score===null||!Number.isFinite(score)){
                if(target&&!persistedQualityScoreHistory.length)target.textContent='Metrik sinyal belum cukup untuk membuat sampel.';
                else renderNetworkQualityHistory();
                return;
            }
            const now=Date.now(),lastSnapshot=persistedQualityScoreHistory[persistedQualityScoreHistory.length-1];
            const snapshotDue=!lastSnapshot||now-Number(lastSnapshot.timestamp||0)>=QUALITY_SCORE_SNAPSHOT_INTERVAL;
            if(snapshotDue){
                const sample={score:Math.max(0,Math.min(100,Math.round(score))),timestamp:now};
                // Update memory + compatibility cache immediately, even if history.json
                // cannot be read yet. This keeps the 1-minute sampler and chart alive.
                // The queued copy is merged into history.json after a successful read.
                if(appendQualityScoreHistory(sample)){
                    if(!historyFileLoaded){
                        pendingQualityScoreHistory.push(sample);
                        if(pendingQualityScoreHistory.length>QUALITY_SCORE_HISTORY_LIMIT)
                            pendingQualityScoreHistory=pendingQualityScoreHistory.slice(-QUALITY_SCORE_HISTORY_LIMIT);
                    }
                    saveQualityScoreHistory();
                    if(window.__iraReportStartup)window.__iraReportStartup('quality_history_sampled',
                        'score='+sample.score+'; timestamp='+sample.timestamp+
                        '; history_file_loaded='+historyFileLoaded+
                        '; records='+persistedQualityScoreHistory.length);
                }
            }
            renderNetworkQualityHistory();
        }
        let wanOutageStartedAt=0,wanOutageReason='',wanRecoveryLoginBusy=false,wanRecoveryLoginTimer=0,wanDiagnosticSequence=0,lastWanDiagnosticStatusSignature='';
        let latestWanDiagnosticRaw={};
        try{wanOutageStartedAt=Number(safeStorage.getItem('ira_wan_outage_started_at_v1'))||0;wanOutageReason=safeStorage.getItem('ira_wan_outage_reason_v1')||'';}catch(_){}
        function wanDiagnosticSnapshot(extra={}){return Object.assign({},latestWanDiagnosticRaw,{tower_connected:wasConnected===true,wan_connected:wasWanConnected===null?null:wasWanConnected,internet_ok:wasInternetOk===true,connection:document.getElementById('status-conn')?.innerText||'unknown',tower:document.getElementById('tower-status-val')?.innerText||'unknown',internet:document.getElementById('internet-status-val')?.innerText||'unknown',network_type:document.getElementById('info-nettype')?.innerText||'unknown',signalbar:document.getElementById('info-signalbar')?.innerText||'unknown',rsrp:document.getElementById('val-rsrp')?.innerText||'unknown',rsrq:document.getElementById('val-rsrq')?.innerText||'unknown',sinr:document.getElementById('val-sinr')?.innerText||'unknown',pci:document.getElementById('info-pci')?.innerText||'unknown',band:document.getElementById('info-band')?.innerText||'unknown'},extra);}
        function recordWanDiagnosticEvent(event,details={}){const payload=Object.assign({event,timestamp:Date.now(),sequence:++wanDiagnosticSequence,platform:/Android/i.test(navigator.userAgent)?'android':'desktop',app_version:typeof APP_VERSION_JS!=='undefined'?APP_VERSION_JS:'unknown',snapshot:wanDiagnosticSnapshot()},details);try{const raw=JSON.stringify(payload);if(window.pywebview?.api?.append_wan_diagnostic_event){Promise.resolve(window.pywebview.api.append_wan_diagnostic_event(raw)).then(r=>{if(!r?.success)console.error('WAN diagnostics write failed:',r?.error||'unconfirmed');});}else if(window.AndroidBridge?.appendWanDiagnosticEvent){const ok=window.AndroidBridge.appendWanDiagnosticEvent(raw);if(!ok)console.error('WAN diagnostics Android write failed.');}else console.error('WAN diagnostics native storage bridge unavailable.');}catch(error){console.error('WAN diagnostics persistence error:',error?.message||error);}}
        window.onWanRecoveryAutoLoginResult=(id,result)=>{const callbacks=window.__wanRecoveryLoginCallbacks||{};const finish=callbacks[id];if(finish){delete callbacks[id];finish(result);}};
        function autoLoginAfterWanRecovery(){if(wanRecoveryLoginBusy)return;if(routerSessionExpiryAt>Date.now()){recordWanDiagnosticEvent('auto_login_skipped',{trigger:'wan_recovery',result:'session_already_valid',session_state:'valid'});return;}wanRecoveryLoginBusy=true;recordWanDiagnosticEvent('auto_login_triggered',{trigger:'wan_recovery',result:'started',session_state:'expired_or_unknown'});const finish=(result)=>{wanRecoveryLoginBusy=false;const ok=!!result?.success;recordWanDiagnosticEvent(ok?'auto_login_succeeded':(result?.skipped?'auto_login_skipped':'auto_login_failed'),{trigger:'wan_recovery',result:ok?'success':(result?.skipped?'skipped':'failed'),failure:ok?null:String(result?.error||'Authentication failed').slice(0,400),session_state:ok?'valid':'invalid'});if(ok){const timeout=normalizeRouterSessionTimeout(result.timeout);startRouterSessionKeeper(timeout);routerSessionFailureNotified=false;logRouterSessionDebugEvent('auto_login_success',timeout,'auto');playAlertSound('auth_auto_success');}else if(!result?.skipped){logRouterSessionDebugEvent('auto_login_failed',0,'auto');}};try{if(window.pywebview?.api?.auto_login_router){Promise.resolve(window.pywebview.api.auto_login_router()).then(finish,error=>finish({success:false,error:error?.message||String(error)}));}else if(window.AndroidBridge?.autoLoginRouterForRecoveryAsync){const id=Date.now();window.__wanRecoveryLoginCallbacks=window.__wanRecoveryLoginCallbacks||{};window.__wanRecoveryLoginCallbacks[id]=finish;window.AndroidBridge.autoLoginRouterForRecoveryAsync(id);}else finish({success:false,error:'Auto-login bridge unavailable'});}catch(error){finish({success:false,error:error?.message||String(error)});}}
        function recordWanOutageStart(reason){if(wanOutageStartedAt)return;wanOutageStartedAt=Date.now();wanOutageReason=reason||'WAN tidak tersedia';try{safeStorage.setItem('ira_wan_outage_started_at_v1',String(wanOutageStartedAt));safeStorage.setItem('ira_wan_outage_reason_v1',wanOutageReason);}catch(_){}recordWanDiagnosticEvent('outage_started',{reason:wanOutageReason,started_at:wanOutageStartedAt,status:'down'});renderAutoReconnectHistory();}
        function recordWanReconnect(){if(!wanOutageStartedAt)return;const endedAt=Date.now(),startedAt=wanOutageStartedAt,duration=endedAt-startedAt,events=readLocalHistory('ira_auto_reconnect_history_v1');events.unshift({started_at:startedAt,ended_at:endedAt,duration_ms:duration,reason:wanOutageReason||'WAN terputus'});writeLocalHistory('ira_auto_reconnect_history_v1',events.slice(0,100));recordWanDiagnosticEvent('recovery_confirmed',{reason:wanOutageReason||'WAN terputus',started_at:startedAt,ended_at:endedAt,duration_ms:duration,status:'recovered'});wanOutageStartedAt=0;wanOutageReason='';try{safeStorage.removeItem('ira_wan_outage_started_at_v1');safeStorage.removeItem('ira_wan_outage_reason_v1');}catch(_){}renderAutoReconnectHistory();if(wanRecoveryLoginTimer)clearTimeout(wanRecoveryLoginTimer);wanRecoveryLoginTimer=setTimeout(()=>{wanRecoveryLoginTimer=0;if(wasConnected===true&&wasInternetOk===true&&wasWanConnected!==false)autoLoginAfterWanRecovery();else recordWanDiagnosticEvent('auto_login_skipped',{trigger:'wan_recovery',result:'connection_not_stable',status:'recheck_failed'});},12000);}
        function renderAutoReconnectHistory(){const target=document.getElementById('insight-reconnect-history');if(!target)return;const lines=readLocalHistory('ira_auto_reconnect_history_v1').slice(0,6).map(v=>new Date(v.ended_at).toLocaleString('id-ID')+' · Pulih setelah '+formatDurationMs(v.duration_ms)+' · '+(v.reason||'WAN outage'));if(wanOutageStartedAt)lines.unshift('WAN TERPUTUS · '+(wanOutageReason||'Gangguan koneksi')+' · berlangsung '+formatDurationMs(Date.now()-wanOutageStartedAt));target.textContent=lines.join('\\n')||'Belum ada gangguan WAN yang tercatat.';}
        function saveSpeedBenchmark(status){const r=status?.results||{},num=v=>v===undefined||v===null||!Number.isFinite(Number(v))?null:Number(v),item={timestamp:Date.now(),server:status?.servers?.download||status?.servers?.latency||'',download:num(r.download?.avg),upload:num(r.upload?.avg),latency:num(r.latency?.avg),jitter:num(r.latency?.jitter)};if(![item.download,item.upload,item.latency].some(v=>v!==null))return;const h=readLocalHistory('ira_speed_benchmark_history_v1');h.unshift(item);writeLocalHistory('ira_speed_benchmark_history_v1',h.slice(0,50));renderSpeedBenchmarkHistory();}
        function renderSpeedBenchmarkHistory() {
            const target = document.getElementById('speed-benchmark-history');
            if (!target) return;
            const history = readLocalHistory('ira_speed_benchmark_history_v1');
            const lines = history.slice(0, 5).map((item, index) => {
                const values = [
                    item.download === null ? 'DL —' : 'DL ' + Number(item.download).toFixed(2) + ' Mbps',
                    item.upload === null ? 'UL —' : 'UL ' + Number(item.upload).toFixed(2) + ' Mbps',
                    item.latency === null ? 'Ping —' : 'Ping ' + Number(item.latency).toFixed(1) + ' ms',
                    item.jitter === null ? '' : 'Jitter ' + Number(item.jitter).toFixed(1) + ' ms'
                ].filter(Boolean).join(' · ');
                return (index === 0 ? 'Terbaru · ' : '') + new Date(item.timestamp).toLocaleString('id-ID') + '\\n' + values + (item.server ? '\\n' + item.server : '');
            });
            if (history.length > 1) {
                const current = history[0], previous = history[1];
                const delta = (a, b, digits, unit) => a === null || b === null ? null : ((a - b) > 0 ? '+' : '') + (a - b).toFixed(digits) + unit;
                const changes = [
                    delta(current.download, previous.download, 2, ' Mbps DL'),
                    delta(current.upload, previous.upload, 2, ' Mbps UL'),
                    delta(current.latency, previous.latency, 1, ' ms Ping')
                ].filter(Boolean);
                if (changes.length) lines.splice(1, 0, 'Perubahan vs tes sebelumnya: ' + changes.join(' · '));
            }
            target.textContent = lines.join('\\n\\n') || 'Belum ada hasil benchmark tersimpan.';
        }


        let wasConnected = null;
        let wasInternetOk = null;
        let towerFailCount = 0;
        let towerSuccessCount = 0;
        let internetFailCount = 0;
        let internetSuccessCount = 0;
        let towerIssueNotified = false;
        let internetIssueNotified = false;
        let wasWanConnected = null;
        let wanFailCount = 0;
        let wanSuccessCount = 0;
        let noticeTimer = null;
        let unreadCount = 0;
        let currentIntervalTime = 1000;
        let pollTimer = null;

        // Declare Ping Monitor state before the desktop bridge can access it.
        // initializeDesktopBridge() may run before execution reaches the chart section.
        let pingMonitorTimer = null;
        let pingMonitorBusy = false;
        let pingMonitorInterval = Number.parseInt(safeStorage.getItem('router_ping_freq') || '2000', 10);
        if (!Number.isFinite(pingMonitorInterval) || pingMonitorInterval < 1000 || pingMonitorInterval > 3600000) pingMonitorInterval = 2000;

        window.addEventListener('DOMContentLoaded', () => {
            loadSettings();
            try { bindBackdropDismiss(); } catch (error) { console.error('Gagal memasang penutup dialog:', error); }
            requestAnimationFrame(() => resizeSettingsContent('tab-general', false));
        });

        let pywebviewInitialized = false;
        let pywebviewInitializing = false;

        function startupWithTimeout(promise, label, timeoutMs = 10000) {
            let timer = null;
            return Promise.race([
                Promise.resolve(promise),
                new Promise((_, reject) => { timer = setTimeout(() => reject(new Error('Timeout ' + label + ' setelah ' + timeoutMs + ' ms')), timeoutMs); })
            ]).finally(() => { if (timer) clearTimeout(timer); });
        }

        // ===== Alamat router (cukup IP; jalur /ubus tetap) =====
        const ROUTER_DEFAULT_IP = '192.168.0.1';
        let routerConfig = { ip: ROUTER_DEFAULT_IP, configured: true };
        let routerSetupResolver = null;

        function normalizeRouterIpInput(value) {
            let text = String(value === null || value === undefined ? '' : value).trim();
            text = text.replace(new RegExp('^[a-zA-Z][a-zA-Z0-9+.-]*://'), '');   // buang http:// atau https://
            text = text.split('/')[0].trim();                                      // buang path: /ubus sudah tetap
            if (!text) return { error: 'Alamat IP tidak boleh kosong.' };
            if (text.indexOf(':') >= 0) return { error: 'Cukup alamat IP saja, tanpa port (jalur /ubus sudah tetap).' };
            const parts = text.split('.');
            const valid = parts.length === 4 && parts.every(part => new RegExp('^(0|[1-9][0-9]{0,2})$').test(part) && Number(part) <= 255);
            if (!valid) return { error: 'Format IP tidak valid. Contoh: 192.168.0.1' };
            const ip = parts.map(Number).join('.');
            const first = Number(parts[0]);
            if (ip === '0.0.0.0' || ip === '255.255.255.255' || (first >= 224 && first <= 239)) {
                return { error: 'Alamat IP ini tidak bisa dipakai sebagai alamat router.' };
            }
            return { ip: ip };
        }

        function setRouterStatus(id, message, kind) {
            const el = document.getElementById(id);
            if (!el) return;
            el.innerText = message || '';
            el.className = 'text-[10px] ' + (kind === 'ok' ? 'text-emerald-400' : (kind === 'error' ? 'text-red-400' : 'text-slate-500'));
        }

        async function loadRouterConfig() {
            try {
                const config = await platformGetRouterConfig();
                if (config && config.ip) routerConfig = { ip: config.ip, configured: !!config.configured };
            } catch (error) {
                console.error('Gagal membaca konfigurasi router:', error);
                routerConfig = { ip: ROUTER_DEFAULT_IP, configured: true };   // jangan memblokir aplikasi
            }
            const input = document.getElementById('router-ip-input');
            if (input) input.value = routerConfig.ip;
            return routerConfig;
        }

        async function testRouterIp(inputId, statusId) {
            const normalized = normalizeRouterIpInput(document.getElementById(inputId).value);
            if (normalized.error) { setRouterStatus(statusId, normalized.error, 'error'); return false; }
            setRouterStatus(statusId, 'Menguji koneksi ke ' + normalized.ip + '…', 'info');
            try {
                const result = await platformTestRouter(normalized.ip);
                if (result && result.success) {
                    setRouterStatus(statusId, '✅ ' + (result.message || 'Router terhubung.'), 'ok');
                    return true;
                }
                setRouterStatus(statusId, '⚠️ ' + ((result && result.error) || 'Router tidak merespons.'), 'error');
            } catch (error) {
                setRouterStatus(statusId, '⚠️ Gagal menguji koneksi: ' + (error && error.message ? error.message : error), 'error');
            }
            return false;
        }

        async function saveRouterIpFrom(inputId, statusId) {
            const normalized = normalizeRouterIpInput(document.getElementById(inputId).value);
            if (normalized.error) { setRouterStatus(statusId, normalized.error, 'error'); return false; }
            try {
                const result = await platformSetRouterIp(normalized.ip);
                if (!result || !result.success) {
                    setRouterStatus(statusId, (result && result.error) || 'Gagal menyimpan alamat router.', 'error');
                    return false;
                }
                routerConfig = { ip: result.ip, configured: true };
                const settingsInput = document.getElementById('router-ip-input');
                if (settingsInput) settingsInput.value = result.ip;
                setRouterStatus(statusId, '✅ Tersimpan: ' + result.ip, 'ok');
                return true;
            } catch (error) {
                setRouterStatus(statusId, 'Gagal menyimpan: ' + (error && error.message ? error.message : error), 'error');
                return false;
            }
        }

        async function saveRouterCredentialOptions() {
            const remember = !!document.getElementById('router-remember-password')?.checked;
            const autoLogin = remember && !!document.getElementById('router-auto-login')?.checked;
            const password = document.getElementById('router-login-password')?.value || '';
            updateRouterCredentialControls();
            try {
                if (remember && !password && !routerCredentialStored) {
                    setRouterStatus('router-login-status', 'Masukkan password router terlebih dahulu; password dapat disimpan meskipun login sebelumnya gagal.', 'info');
                    return;
                }
                const result = remember && password
                    ? await window.pywebview.api.set_router_credentials(password, true, autoLogin)
                    : await window.pywebview.api.set_router_credential_options(remember, autoLogin);
                if (!result?.success) {
                    playAlertSound('auth_credentials_error');
                    setRouterStatus('router-login-status', result?.error || 'Gagal menyimpan opsi login.', 'error');
                } else {
                    routerCredentialStored = remember;
                    playAlertSound('auth_credentials_saved');
                    setRouterStatus('router-login-status', remember
                        ? (autoLogin ? 'Password tersimpan terenkripsi; Auto Login aktif.' : 'Password tersimpan terenkripsi; Auto Login nonaktif.')
                        : 'Password tersimpan dihapus; Remember Password dan Auto Login nonaktif.', 'ok');
                }
            } catch (error) { setRouterStatus('router-login-status', 'Gagal menyimpan opsi login: ' + (error?.message || error), 'error'); }
        }
        function logRouterSessionDebugEvent(event, timeoutSeconds = 0, trigger = '') {
            try {
                if (window.pywebview?.api?.log_router_session_event) {
                    window.pywebview.api.log_router_session_event(event, timeoutSeconds, trigger);
                } else if (window.AndroidBridge?.logRouterSessionEvent) {
                    window.AndroidBridge.logRouterSessionEvent(event, timeoutSeconds, trigger);
                }
            } catch (error) { console.warn('Gagal mencatat siklus sesi router ke debug log:', error); }
        }

        let routerSessionFailureNotified = false;
        let routerSessionModalAutoCloseTimer = null;
        function stopRouterSessionModalAutoClose() {
            if (routerSessionModalAutoCloseTimer) clearTimeout(routerSessionModalAutoCloseTimer);
            routerSessionModalAutoCloseTimer = null;
            const countdown = document.getElementById('router-session-countdown');
            const bar = document.getElementById('router-session-countdown-bar');
            if (countdown) countdown.classList.add('hidden');
            if (bar) bar.classList.remove('is-counting');
        }
        function startRouterSessionModalAutoClose() {
            stopRouterSessionModalAutoClose();
            const countdown = document.getElementById('router-session-countdown');
            const bar = document.getElementById('router-session-countdown-bar');
            if (countdown) countdown.classList.remove('hidden');
            if (bar) {
                bar.classList.remove('is-counting');
                void bar.offsetWidth;
                bar.classList.add('is-counting');
            }
            routerSessionModalAutoCloseTimer = setTimeout(() => {
                routerSessionModalAutoCloseTimer = null;
                closeRouterSessionModal();
            }, 10000);
        }
        function showRouterSessionModal(state, detail = '') {
            const title = document.getElementById('router-session-title');
            const desc = document.getElementById('router-session-desc');
            const icon = document.getElementById('router-session-icon');
            const loginButton = document.getElementById('router-session-login-button');
            const box = document.getElementById('routerSessionBox');
            if (!title || !desc || !icon || !loginButton || !box) return;
            if (state === 'refreshing') {
                playAlertSound('auth_refreshing');
                stopRouterSessionModalAutoClose();
                title.textContent = 'MEMPERBARUI SESI ROUTER...';
                desc.textContent = 'Aplikasi sedang memperbarui autentikasi router secara otomatis. Mohon tunggu sebentar.';
                icon.textContent = '🔐';
                loginButton.classList.add('hidden');
                box.classList.remove('border-red-500/80');
                box.classList.add('border-amber-500/80');
            } else {
                playAlertSound('auth_session_expired');
                title.textContent = 'SESI ROUTER KEDALUWARSA!';
                desc.textContent = 'Autentikasi ulang otomatis gagal. ' + (detail || 'Silakan login kembali untuk memuat data router.');
                icon.textContent = '⚠️';
                loginButton.classList.remove('hidden');
                box.classList.remove('border-amber-500/80');
                box.classList.add('border-red-500/80');
            }
            openModal('routerSessionModal', 'routerSessionBox');
            if (state !== 'refreshing') startRouterSessionModalAutoClose();
        }
        function closeRouterSessionModal() {
            routerSessionModalDismissed = true;
            stopRouterSessionModalAutoClose();
            closeModal('routerSessionModal', 'routerSessionBox');
        }
        function openRouterLoginPanel() {
            closeRouterSessionModal();
            const panel = document.getElementById('router-additional-data');
            if (panel) panel.open = true;
            setTimeout(() => {
                panel?.scrollIntoView({ behavior: 'smooth', block: 'center' });
                document.getElementById('router-login-password')?.focus();
            }, 120);
        }
        function notifyRouterSessionExpired(detail) {
            if (routerSessionFailureNotified) return;
            routerSessionFailureNotified = true;
            const time = new Date().toLocaleTimeString('id-ID', { hour: '2-digit', minute: '2-digit', second: '2-digit' });
            logRouterSessionDebugEvent('session_expired');
            addHistoryLog('Sesi Router Kedaluwarsa', time, detail || 'Autentikasi ulang otomatis gagal. Login kembali diperlukan.');
            if (!routerSessionModalDismissed) showRouterSessionModal('expired', detail);
        }

        function normalizeRouterSessionTimeout(value) {
            const seconds = Number(value);
            return Number.isFinite(seconds) && seconds >= 60 && seconds <= 86400 ? Math.floor(seconds) : 300;
        }
        let routerSessionKeeperTimer = null, routerSessionExpiryAt = 0, routerSessionRefreshBusy = false, routerRefreshSeq = 0;
        let routerSessionScheduleGeneration = 0;
        let routerSessionModalDismissed = false;
        const pendingRouterRefresh = new Map();
        window.onRouterSessionRefreshResult = (id, result) => { const resolve = pendingRouterRefresh.get(id); if (resolve) resolve(result); };
        function routerAppIsActive() { return document.visibilityState === 'visible' && document.hasFocus(); }
        function stopRouterSessionKeeper() {
            routerSessionScheduleGeneration++;
            if (routerSessionKeeperTimer) clearTimeout(routerSessionKeeperTimer);
            routerSessionKeeperTimer = null;
        }
        function scheduleRouterSessionRefresh() {
            stopRouterSessionKeeper();
            if (!routerAppIsActive() || !routerSessionExpiryAt) return;
            const generation = routerSessionScheduleGeneration;
            const delay = Math.max(1000, routerSessionExpiryAt - Date.now() - 30000);
            routerSessionKeeperTimer = setTimeout(() => {
                if (generation !== routerSessionScheduleGeneration) return;
                routerSessionKeeperTimer = null;
                refreshRouterSessionWhileActive();
            }, delay);
        }
        function startRouterSessionKeeper(timeoutSeconds) {
            routerSessionFailureNotified = false; routerSessionModalDismissed = false;
            routerSessionExpiryAt = Date.now() + normalizeRouterSessionTimeout(timeoutSeconds) * 1000;
            scheduleRouterSessionRefresh();
        }
        function requestRouterSessionRefresh(timeoutMs = 12000) {
            return new Promise(resolve => {
                let settled = false, requestId = null;
                const finish = result => {
                    if (settled) return;
                    settled = true; clearTimeout(timeout);
                    if (requestId !== null) pendingRouterRefresh.delete(requestId);
                    resolve(result && typeof result === 'object' ? result : { success: false, error: 'Respons autentikasi router tidak valid.' });
                };
                const timeout = setTimeout(() => finish({ success: false, error: 'Router tidak merespons dalam 12 detik. Autentikasi ulang dinyatakan gagal.' }), timeoutMs);
                try {
                    if (window.pywebview?.api?.refresh_router_session) {
                        Promise.resolve(window.pywebview.api.refresh_router_session()).then(finish, error => finish({ success: false, error: error?.message || String(error) }));
                    } else if (window.AndroidBridge?.refreshRouterSessionAsync) {
                        requestId = ++routerRefreshSeq; pendingRouterRefresh.set(requestId, finish);
                        window.AndroidBridge.refreshRouterSessionAsync(requestId);
                    } else finish({ success: false, error: 'Bridge sesi router tidak tersedia.' });
                } catch (error) { finish({ success: false, error: error?.message || String(error) }); }
            });
        }
        async function refreshRouterSessionWhileActive() {
            stopRouterSessionKeeper();
            if (!routerAppIsActive() || routerSessionRefreshBusy || !routerSessionExpiryAt || routerSessionFailureNotified) return;
            // A queued/stale timeout or focus event must never renew a session early.
            if (Date.now() < routerSessionExpiryAt - 30000) {
                scheduleRouterSessionRefresh();
                return;
            }
            routerSessionRefreshBusy = true;
            routerSessionModalDismissed = false;
            // This is a silent background renewal, not an interactive login flow.
            // Keep progress in history and reserve the modal for an actual authentication failure.
            logRouterSessionDebugEvent('refresh_started', 0, 'active');
            try {
                const result = await requestRouterSessionRefresh(12000);
                if (result?.success) {
                    const refreshedTimeout = normalizeRouterSessionTimeout(result.timeout);
                    routerSessionExpiryAt = Date.now() + refreshedTimeout * 1000;
                    routerSessionFailureNotified = false;
                    logRouterSessionDebugEvent('refresh_success', refreshedTimeout, 'active');
                    const refreshTime = new Date().toLocaleTimeString('id-ID', { hour: '2-digit', minute: '2-digit', second: '2-digit' });
                    addHistoryLog('Sesi Router Diperbarui', refreshTime,
                        'Masa aktif sesi diperpanjang menjadi ' + refreshedTimeout + ' detik.', 'info');
                    playAlertSound('auth_refresh_success');
                    routerSessionModalDismissed = true;
                    scheduleRouterSessionRefresh();
                } else {
                    routerSessionExpiryAt = 0;
                    const detail = result?.error || 'Autentikasi ulang ditolak oleh router.';
                    logRouterSessionDebugEvent('refresh_failed'); console.warn('Sesi router perlu login ulang:', detail);
                    notifyRouterSessionExpired(detail);
                }
            } catch (error) {
                routerSessionExpiryAt = 0;
                const detail = 'Gagal menghubungi router saat memperbarui sesi: ' + (error?.message || error);
                logRouterSessionDebugEvent('refresh_failed'); console.warn(detail); notifyRouterSessionExpired(detail);
            } finally {
                routerSessionRefreshBusy = false;
            }
        }
        document.addEventListener('visibilitychange', () => {
            if (routerAppIsActive()) { if (routerSessionExpiryAt && routerSessionExpiryAt <= Date.now()) refreshRouterSessionWhileActive(); else scheduleRouterSessionRefresh(); }
            else stopRouterSessionKeeper();
        });
        window.addEventListener('focus', () => { if (routerSessionExpiryAt && routerSessionExpiryAt <= Date.now()) refreshRouterSessionWhileActive(); else scheduleRouterSessionRefresh(); });
        window.addEventListener('blur', stopRouterSessionKeeper);
        window.addEventListener('beforeunload', () => {
            stopRouterSessionKeeper();
            try { window.pywebview?.api?.clear_router_refresh_password(); } catch (_) {}
            try { window.AndroidBridge?.clearRouterRefreshPassword?.(); } catch (_) {}
        });

        let routerCredentialStored = false;
        function updateRouterCredentialControls() {
            const rememberBox = document.getElementById('router-remember-password');
            const autoBox = document.getElementById('router-auto-login');
            if (autoBox) { autoBox.disabled = !rememberBox?.checked; if (!rememberBox?.checked) autoBox.checked = false; }
        }
        async function loadRouterCredentialOptions() {
            try {
                const options = await window.pywebview.api.get_router_credential_options();
                routerCredentialStored = !!options.remember_password;
                const rememberBox = document.getElementById('router-remember-password');
                const autoBox = document.getElementById('router-auto-login');
                if (rememberBox) rememberBox.checked = routerCredentialStored;
                if (autoBox) autoBox.checked = routerCredentialStored && !!options.auto_login;
                updateRouterCredentialControls();
            } catch (error) { console.warn('Gagal memuat opsi login router:', error); }
        }
        async function loginRouterFromUi() {
            const passwordInput = document.getElementById('router-login-password');
            const password = passwordInput?.value || '';
            const status = document.getElementById('router-login-status');
            if (!password) {
                if (status) { status.textContent = 'Isi password router.'; status.className = 'text-[10px] text-amber-400'; }
                return;
            }
            const button = document.getElementById('router-login-button');
            if (button) { button.disabled = true; button.textContent = 'Sedang login…'; }
            if (status) { status.textContent = 'Meminta session router…'; status.className = 'text-[10px] text-slate-400'; }
            try {
                if (!window.pywebview?.api?.login_router) throw new Error('Bridge aplikasi belum siap. Coba lagi beberapa detik.');
                const result = await window.pywebview.api.login_router(password);
                if (result?.success) {
                    routerSessionFailureNotified = false;
                    logRouterSessionDebugEvent('login_success', normalizeRouterSessionTimeout(result.timeout), 'manual');
                    playAlertSound('auth_manual_success');
                    closeRouterSessionModal();
                    startRouterSessionKeeper(normalizeRouterSessionTimeout(result.timeout));
                    const remember = !!document.getElementById('router-remember-password')?.checked;
                    const saveAndAutoLogin = remember && !!document.getElementById('router-auto-login')?.checked;
                    const saved = await window.pywebview.api.set_router_credentials(password, remember, saveAndAutoLogin);
                    routerCredentialStored = !!(remember && saved?.success);
                    if (passwordInput) passwordInput.value = '';
                    if (status) { status.textContent = `Login berhasil; session aktif ${normalizeRouterSessionTimeout(result.timeout)} detik.` + (saved?.success ? (remember ? ' Password tersimpan terenkripsi.' : ' Password tidak disimpan.') : ' ' + (saved?.error || 'Password gagal disimpan.')); status.className = 'text-[10px] ' + (saved?.success ? 'text-emerald-400' : 'text-amber-400'); }
                    if (typeof fetchTelemetry === 'function') await fetchTelemetry();
                } else if (status) {
                    playAlertSound('auth_manual_failed');
                    status.textContent = (result?.error || 'Login gagal.') + (result?.lock_left ? ` (lock ${result.lock_left}s)` : '');
                    status.className = 'text-[10px] text-red-400';
                }
            } catch (error) {
                playAlertSound('auth_manual_failed');
                if (status) { status.textContent = `Gagal login: ${error?.message || error}`; status.className = 'text-[10px] text-red-400'; }
            } finally {
                if (button) { button.disabled = false; button.textContent = 'Login & Muat Data'; }
            }
        }

        async function saveRouterIpSetting() {
            if (await saveRouterIpFrom('router-ip-input', 'router-ip-status')) {
                if (typeof fetchTelemetry === 'function') fetchTelemetry();   // langsung pakai alamat baru
            }
        }

        function testRouterIpSetting() { return testRouterIp('router-ip-input', 'router-ip-status'); }

        function resetRouterIpDefault() {
            document.getElementById('router-ip-input').value = ROUTER_DEFAULT_IP;
            return saveRouterIpSetting();
        }

        async function checkStorageDiagnostics() {
            const output = document.getElementById('storage-diagnostics-status');
            if (output) output.textContent = 'Memeriksa file…';
            try {
                let result;
                if (window.pywebview?.api?.get_storage_diagnostics) result = await window.pywebview.api.get_storage_diagnostics();
                else if (window.AndroidBridge?.getStorageDiagnostics) result = JSON.parse(window.AndroidBridge.getStorageDiagnostics());
                else throw new Error('Diagnostik penyimpanan tidak tersedia pada versi aplikasi ini.');
                if (!result?.success || !Array.isArray(result.files)) throw new Error(result?.error || 'Hasil pemeriksaan tidak valid.');
                const validation = result.configuration;
                const validationText = validation
                    ? 'Validasi konfigurasi: ' + (validation.valid ? 'VALID' : 'PERLU PERBAIKAN') +
                        ((validation.issues || []).length ? '\\n' + validation.issues.join('\\n') : '')
                    : 'Validasi konfigurasi tidak tersedia.';
                const fileText = result.files.map(file =>
                    (file.exists ? '✓ ' : '– ') + file.name + ' · ' +
                    (file.exists ? Number(file.size_bytes || 0).toLocaleString('id-ID') + ' byte' : 'belum dibuat') +
                    '\\n' + file.path
                ).join('\\n\\n') || 'Tidak ada file yang diperiksa.';
                if (output) output.textContent = validationText + '\\n\\n' + fileText;
            } catch (error) {
                if (output) output.textContent = 'Pemeriksaan gagal: ' + (error?.message || String(error));
            }
        }
        let settingsResetConfirmResolver = null;
        function resolveSettingsResetConfirm(accepted) {
            const modal = document.getElementById('settingsResetConfirmModal');
            const box = document.getElementById('settingsResetConfirmBox');
            if (modal) { modal.classList.add('opacity-0', 'pointer-events-none'); modal.setAttribute('aria-hidden', 'true'); }
            if (box) box.classList.add('scale-95');
            if (settingsResetConfirmResolver) {
                const resolve = settingsResetConfirmResolver;
                settingsResetConfirmResolver = null;
                resolve(!!accepted);
            }
        }
        function showSettingsResetConfirm() {
            if (typeof showTktConfirmModal === 'function') return showTktConfirmModal({
                title: 'RESET SEMUA PENGATURAN?',
                message: 'Preferensi aplikasi, alamat router, opsi login, dan preferensi grafik dikembalikan ke nilai bawaan. Riwayat serta backup .tkt tetap aman.',
                icon: '⚙️', tone: 'danger', acceptLabel: 'Reset Pengaturan', cancelLabel: 'Batalkan'
            });
            const modal = document.getElementById('settingsResetConfirmModal');
            const box = document.getElementById('settingsResetConfirmBox');
            if (!modal || !box) return Promise.resolve(false);
            modal.classList.remove('opacity-0', 'pointer-events-none');
            modal.setAttribute('aria-hidden', 'false');
            box.classList.remove('scale-95');
            return new Promise(resolve => { settingsResetConfirmResolver = resolve; });
        }
        async function resetAllApplicationSettings() {
            if (!await showSettingsResetConfirm()) return;
            const status = document.getElementById('reset-settings-status');
            if (status) status.textContent = 'Mereset pengaturan…';
            try {
                let result;
                if (window.pywebview?.api?.reset_all_settings) result = await window.pywebview.api.reset_all_settings();
                else if (window.AndroidBridge?.resetAllSettings) result = JSON.parse(window.AndroidBridge.resetAllSettings());
                else throw new Error('Reset pengaturan tidak tersedia pada versi aplikasi ini.');
                if (!result?.success) throw new Error(result?.error || 'Reset gagal.');
                safeStorage.clearPreferences();
                try { window.sessionStorage.removeItem('ira_splash_seen'); } catch (_) {}
                const password = document.getElementById('router-login-password');
                if (password) password.value = '';
                if (status) status.textContent = result.warning
                    ? 'Pengaturan direset, tetapi ada peringatan: ' + result.warning
                    : 'Pengaturan berhasil direset. Aplikasi akan dimuat ulang…';
                if (window.pywebview?.api?.reload_application) setTimeout(() => window.pywebview.api.reload_application(), 450);
                else setTimeout(() => window.location.reload(), 450);
            } catch (error) {
                if (status) status.textContent = 'Reset gagal: ' + (error?.message || String(error));
            }
        }

        function setRouterSetupVisible(visible) {
            const modal = document.getElementById('routerSetupModal');
            const box = document.getElementById('routerSetupBox');
            if (visible) {
                modal.classList.remove('opacity-0', 'pointer-events-none');
                box.classList.remove('scale-95');
                box.classList.add('scale-100');
            } else {
                modal.classList.add('opacity-0', 'pointer-events-none');
                box.classList.add('scale-95');
                box.classList.remove('scale-100');
            }
        }

        function testRouterSetup() { return testRouterIp('router-setup-input', 'router-setup-status'); }

        async function saveRouterSetup() {
            if (!(await saveRouterIpFrom('router-setup-input', 'router-setup-status'))) return;
            setRouterSetupVisible(false);
            if (routerSetupResolver) {
                const resolve = routerSetupResolver;
                routerSetupResolver = null;
                resolve();
            }
        }

        function useDefaultRouterIp() {
            document.getElementById('router-setup-input').value = ROUTER_DEFAULT_IP;
            return saveRouterSetup();
        }

        // Pertama kali aplikasi dibuka: tanyakan alamat router (dengan keterangan "bisa dirubah di pengaturan").
        // Promise baru selesai setelah pengguna menyimpan, sehingga pembacaan data menunggu alamat yang benar.
        async function ensureRouterConfigured() {
            await loadRouterConfig();
            if (routerConfig.configured) return;
            document.getElementById('router-setup-input').value = routerConfig.ip;
            setRouterStatus('router-setup-status', 'Default: ' + ROUTER_DEFAULT_IP, 'info');
            setRouterSetupVisible(true);
            return new Promise(resolve => { routerSetupResolver = resolve; });
        }

        async function platformGetRouterConfig() { return await window.pywebview.api.get_router_config(); }
        async function platformSetRouterIp(ip) { return await window.pywebview.api.set_router_config(ip); }
        async function platformTestRouter(ip) { return await window.pywebview.api.test_router_connection(ip); }

        async function initializeDesktopBridge() {
            if (pywebviewInitialized || pywebviewInitializing || !window.pywebview || !window.pywebview.api) return;
            pywebviewInitializing = true;
            if (window.__iraReportStartup) window.__iraReportStartup('bridge_detected', 'pywebview.api tersedia.');
            try {
                await startupWithTimeout(hydratePersistedSettings(), 'pemulihan pengaturan', 10000);
                loadChartPreferences();
                try { loadSettings(); } catch (error) {
                    console.error('Gagal menerapkan pengaturan tersimpan:', error);
                    if (window.__iraReportStartup) window.__iraReportStartup('load_settings_error', error?.stack || error?.message || error);
                }
                try {
                    const pingFreqSelect = document.getElementById('setting-ping-freq');
                    const savedPingFreq = safeStorage.getItem('router_ping_freq');
                    if (savedPingFreq === null || savedPingFreq === 'auto') {
                        pingFreqSelect.value = 'auto'; updatePingMonitorFrequency(false);
                    } else {
                        const savedInterval = Number.parseInt(savedPingFreq, 10);
                        if (Number.isFinite(savedInterval) && savedInterval >= 1000 && savedInterval <= 3600000) {
                            pingFreqSelect.value = 'custom'; pingMonitorInterval = savedInterval;
                            const customInput = document.getElementById('setting-ping-freq-custom');
                            customInput.classList.remove('hidden'); customInput.value = String(Math.round(savedInterval / 1000));
                            const pingTitle = document.getElementById('ping-chart-title');
                            if (pingTitle) pingTitle.textContent = '📈 Ping Latency — setiap ' + (pingMonitorInterval / 1000) + ' detik';
                        } else {
                            pingFreqSelect.value = 'auto'; safeStorage.setItem('router_ping_freq', 'auto'); updatePingMonitorFrequency(false);
                        }
                    }
                } catch (error) {
                    console.error('Gagal memuat pengaturan ping:', error);
                    if (window.__iraReportStartup) window.__iraReportStartup('ping_settings_error', error?.stack || error?.message || error);
                }
                try { await startupWithTimeout(loadRouterCredentialOptions(), 'opsi autentikasi router', 10000); }
                catch (error) { console.error('Gagal memuat opsi autentikasi router:', error); }
                try { loadStartupSetting(); } catch (error) { console.warn('Gagal memuat status startup Windows:', error); }
                pywebviewInitialized = true;
                await loadPersistentHistoryFile(); loadDataUsageFile();
                await loadMonitoringFiles();
                if (window.__iraReportStartup) window.__iraReportStartup('bridge_initialized', 'Inisialisasi bridge selesai.');
                const queued = Array.isArray(window.__iraStartupEvents) ? window.__iraStartupEvents.splice(0) : [];
                queued.forEach(item => {
                    try { const pending = window.pywebview.api.log_startup_event(item.kind, item.detail); if (pending && pending.catch) pending.catch(() => {}); } catch (_) {}
                });
                whenSplashDone(async () => {
                    try { await startupWithTimeout(ensureRouterConfigured(), 'konfigurasi alamat router', 15000); }
                    catch (error) {
                        console.error('Konfigurasi router saat startup gagal:', error);
                        if (window.__iraReportStartup) window.__iraReportStartup('router_config_startup_error', error?.stack || error?.message || error);
                    }
                    try {
                        const options = await startupWithTimeout(window.pywebview.api.get_router_credential_options(), 'pemeriksaan auto-login', 10000);
                        if (options?.auto_login) {
                            const result = await startupWithTimeout(window.pywebview.api.auto_login_router(), 'auto-login router', 15000);
                            if (result?.success) { playAlertSound('auth_auto_success'); routerSessionFailureNotified = false; logRouterSessionDebugEvent('auto_login_success', normalizeRouterSessionTimeout(result.timeout), 'auto'); closeRouterSessionModal(); startRouterSessionKeeper(normalizeRouterSessionTimeout(result.timeout)); setRouterStatus('router-login-status', 'Auto Login berhasil. Data terlindungi sedang dimuat.', 'ok'); }
                            else if (result?.error) { playAlertSound('auth_auto_failed'); setRouterStatus('router-login-status', result.error, 'error'); }
                        }
                    } catch (error) {
                        console.error('Auto Login router gagal:', error);
                        if (window.__iraReportStartup) window.__iraReportStartup('auto_login_startup_error', error?.stack || error?.message || error);
                    }
                    startPolling(); startPingMonitor();
                    if (window.__iraReportStartup) window.__iraReportStartup('dashboard_started', 'Polling telemetry dan ping monitor dimulai.');
                });
            } catch (error) {
                pywebviewInitialized = false;
                console.error('Inisialisasi bridge desktop gagal:', error);
                if (window.__iraReportStartup) window.__iraReportStartup('bridge_init_error', error?.stack || error?.message || error);
            } finally { pywebviewInitializing = false; }
        }

        // The ready event can fire before this listener is attached in some WebView
        // startup paths. Check the bridge as well, so desktop polling cannot remain
        // forever on the initial "Menghubungkan..." state.
        window.addEventListener('pywebviewready', () => initializeDesktopBridge().catch(error => { if (window.__iraReportStartup) window.__iraReportStartup('bridge_ready_error', error?.stack || error?.message || error); }));
        document.addEventListener('DOMContentLoaded', () => {
            initializeDesktopBridge();
            let bridgeChecks = 0;
            const checkBridge = () => {
                if (pywebviewInitialized || bridgeChecks++ >= 120) return;
                initializeDesktopBridge();
                if (!pywebviewInitialized) setTimeout(checkBridge, 250);
            };
            checkBridge();
        });

        // Loop polling: tiap siklus membaca currentIntervalTime TERBARU.
        // try/finally memastikan loop tidak pernah berhenti walau ada error.
        let pollGeneration = 0;

        function startPolling() {
            pollGeneration++;
            const myGen = pollGeneration;
            if (pollTimer) { clearTimeout(pollTimer); pollTimer = null; }

            const tick = async () => {
                if (myGen !== pollGeneration) return;
                const started = Date.now();
                try {
                    await fetchTelemetry();
                } catch (e) {
                    console.error('Polling error:', e);
                } finally {
                    if (myGen === pollGeneration) {
                        const wait = Math.max(0, currentIntervalTime - (Date.now() - started));
                        pollTimer = setTimeout(tick, wait);
                    }
                }
            };
            tick();
        }

        // Web Audio API Disconnect Chime (3 nada menurun, bernuansa lonceng)
        let sharedAudioCtx = null;

        function getAudioCtx() {
            if (!sharedAudioCtx) {
                const Ctx = window.AudioContext || window.webkitAudioContext;
                if (Ctx) sharedAudioCtx = new Ctx();
            }
            return sharedAudioCtx;
        }

        // Browser/webview kadang memblokir audio sebelum ada interaksi pertama
        ['pointerdown', 'keydown'].forEach(evt => {
            window.addEventListener(evt, () => {
                const ctx = getAudioCtx();
                if (ctx && ctx.state === 'suspended') ctx.resume();
            }, { once: true });
        });

        async function playAlertSound(type = 'tower_issue') {
            // Motif, ritme, dan warna suara unik untuk setiap perubahan status.
            const patterns = {
                tower_issue:     { notes:[392,330,262], wave:'sawtooth', duration:0.30, gap:0.15, volume:0.12 },
                tower_normal:    { notes:[523,659,784], wave:'sine', duration:0.16, gap:0.07, volume:0.20 },
                internet_issue:  { notes:[740,440,740,440], wave:'square', duration:0.17, gap:0.17, volume:0.075 },
                internet_normal: { notes:[392,494,659,784], wave:'triangle', duration:0.13, gap:0.045, volume:0.17 },
                auth_refreshing: { notes:[659,784], wave:'sine', duration:0.11, gap:0.08, volume:0.09 },
                auth_refresh_success: { notes:[523,659,880], wave:'triangle', duration:0.13, gap:0.055, volume:0.15 },
                auth_session_expired: { notes:[587,392,262], wave:'square', duration:0.22, gap:0.12, volume:0.09 },
                auth_manual_success: { notes:[440,554,659,880], wave:'sine', duration:0.12, gap:0.045, volume:0.14 },
                auth_manual_failed: { notes:[330,247], wave:'sawtooth', duration:0.24, gap:0.16, volume:0.08 },
                auth_auto_success: { notes:[784,988,1175], wave:'triangle', duration:0.09, gap:0.045, volume:0.13 },
                auth_auto_failed: { notes:[440,330,220], wave:'square', duration:0.18, gap:0.14, volume:0.075 },
                auth_credentials_saved: { notes:[880,1175], wave:'sine', duration:0.10, gap:0.05, volume:0.11 },
                auth_credentials_error: { notes:[294,220], wave:'sawtooth', duration:0.20, gap:0.13, volume:0.07 }
            };
            const pattern = patterns[type] || patterns.tower_issue;
            try {
                const ctx = getAudioCtx();
                if (!ctx) return;
                if (ctx.state !== 'running') await ctx.resume();
                if (ctx.state !== 'running') return;
                const start = ctx.currentTime + 0.04;
                pattern.notes.forEach((frequency, index) => {
                    const at = start + index * (pattern.duration + pattern.gap);
                    const oscillator = ctx.createOscillator();
                    const envelope = ctx.createGain();
                    oscillator.type = pattern.wave;
                    oscillator.frequency.setValueAtTime(frequency, at);
                    envelope.gain.setValueAtTime(0.0001, at);
                    envelope.gain.exponentialRampToValueAtTime(pattern.volume, at + 0.012);
                    envelope.gain.setValueAtTime(pattern.volume, at + pattern.duration * 0.55);
                    envelope.gain.exponentialRampToValueAtTime(0.0001, at + pattern.duration);
                    oscillator.connect(envelope);
                    envelope.connect(ctx.destination);
                    oscillator.start(at);
                    oscillator.stop(at + pattern.duration + 0.025);
                });
            } catch (error) {
                console.log('Audio alert suppressed:', error);
            }
        }

        // Smooth settings tabs with content-driven modal height.
        let activeSettingsTab = 'tab-general';
        let settingsTabTimers = new Map();

        function resizeSettingsContent(tabId = activeSettingsTab, animate = true) {
            const content = document.getElementById('settingsContent');
            const pane = document.getElementById(tabId);
            if (!content || !pane) return;
            // Avoid measuring absolute panes during transitions: transient heights caused intermittent scroll lock.
            content.style.flex = '1 1 0%';
            content.style.minHeight = '0';
            content.style.height = 'auto';
            content.style.overflow = 'hidden';
            pane.style.position = 'absolute';
            pane.style.inset = '0';
            pane.style.height = '100%';
            pane.style.maxHeight = '100%';
            pane.style.minHeight = '0';
            pane.style.overflowX = 'hidden';
            pane.style.overflowY = 'auto';
            pane.style.overscrollBehavior = 'contain';
            pane.style.webkitOverflowScrolling = 'touch';
        }

        function switchTab(tabId) {
            const allTabs = ['tab-general', 'tab-advanced', 'tab-monitoring', 'tab-ping', 'tab-speed', 'tab-about', 'tab-backup'];
            if (!allTabs.includes(tabId) || tabId === activeSettingsTab) return;

            if(tabId==='tab-monitoring')requestAnimationFrame(()=>renderUsageHistoryCharts());
            if(tabId==='tab-backup')loadBackupStatus();
            const previousTab = activeSettingsTab;
            activeSettingsTab = tabId;
            const previousPane = document.getElementById(previousTab);
            const nextPane = document.getElementById(tabId);

            for (const [id, timer] of settingsTabTimers) {
                clearTimeout(timer);
                settingsTabTimers.delete(id);
            }

            allTabs.forEach(id => {
                const pane = document.getElementById(id);
                if (id !== previousTab && id !== tabId) pane.classList.add('hidden');
            });

            nextPane.classList.remove('hidden');
            nextPane.classList.add('opacity-0', 'scale-[0.985]', 'translate-y-1', 'pointer-events-none');
            nextPane.classList.remove('opacity-100', 'scale-100', 'translate-y-0', 'pointer-events-auto');

            // Resize the wrapper to this tab's own content; its height animates instead of jumping.
            resizeSettingsContent(tabId, true);

            previousPane.classList.remove('opacity-100', 'scale-100', 'translate-y-0', 'pointer-events-auto');
            previousPane.classList.add('opacity-0', 'scale-[0.985]', 'translate-y-1', 'pointer-events-none');

            void nextPane.offsetWidth;
            requestAnimationFrame(() => {
                if (activeSettingsTab !== tabId) return;
                nextPane.classList.remove('opacity-0', 'scale-[0.985]', 'translate-y-1', 'pointer-events-none');
                nextPane.classList.add('opacity-100', 'scale-100', 'translate-y-0', 'pointer-events-auto');
                requestAnimationFrame(() => resizeSettingsContent(tabId, true));
            });

            const timer = setTimeout(() => {
                if (activeSettingsTab !== previousTab) previousPane.classList.add('hidden');
                settingsTabTimers.delete(previousTab);
            }, 250);
            settingsTabTimers.set(previousTab, timer);

            ['general', 'advanced', 'monitoring', 'ping', 'speed', 'about', 'backup'].forEach(name => {
                const btn = document.getElementById('btn-tab-' + name);
                const selected = 'tab-' + name === tabId;
                if (!btn) return;
                btn.className = selected
                    ? 'flex-1 py-2 font-semibold text-cyan-400 border-b-2 border-cyan-400 bg-cyan-500/10 transition-all duration-300'
                    : 'flex-1 py-2 font-semibold text-slate-400 border-b-2 border-transparent hover:text-slate-200 transition-all duration-300';
                btn.setAttribute('aria-selected', selected ? 'true' : 'false');
            });
        }

        window.addEventListener('resize', () => resizeSettingsContent(activeSettingsTab, false));

        // Manual Reconnect Check Button Handler
        async function manualReconnectCheck() {
            let btn = document.getElementById('btn-recheck');
            btn.disabled = true;
            btn.innerText = "⏳ Sedang Menguji...";
            
            await fetchTelemetry();
            
            setTimeout(() => {
                btn.disabled = false;
                btn.innerText = "🔄 Uji Ulang Koneksi Internet";
            }, 800);
        }

        function toggleAccordion() {
            let content = document.getElementById('accordion-content');
            let arrow = document.getElementById('accordion-arrow');
            if (content.classList.contains('open')) {
                content.classList.remove('open');
                arrow.style.transform = 'rotate(0deg)';
            } else {
                content.classList.add('open');
                arrow.style.transform = 'rotate(180deg)';
            }
        }


        function toggleRouterAdditional() {
            const content = document.getElementById('router-additional-content');
            const arrow = document.getElementById('router-additional-arrow');
            const toggle = document.getElementById('router-additional-toggle');
            if (!content || !arrow || !toggle) return;
            const opening = !content.classList.contains('open');
            content.classList.toggle('open', opening);
            toggle.setAttribute('aria-expanded', String(opening));
            arrow.style.transform = opening ? 'rotate(180deg)' : 'rotate(0deg)';
        }



        async function runPing(btn) {
            const input = document.getElementById('ping-host');
            const host = input.value.trim();
            const outputEl = document.getElementById('ping-output');

            // Client-side validation is for usability; Python validates again securely.
            const hostnamePattern = /^(?=.{1,253}$)(?:[A-Za-z0-9](?:[A-Za-z0-9-]{0,61}[A-Za-z0-9])?)(?:\\.(?:[A-Za-z0-9](?:[A-Za-z0-9-]{0,61}[A-Za-z0-9])?))*$/;
            const isIPv4 = /^(?:(?:25[0-5]|2[0-4]\\d|1\\d\\d|[1-9]?\\d)\\.){3}(?:25[0-5]|2[0-4]\\d|1\\d\\d|[1-9]?\\d)$/.test(host);
            const isIPv6Like = /^[0-9a-fA-F:]+$/.test(host) && host.includes(':');
            if (!host || host.length > 253 || host.startsWith('-') || !(isIPv4 || isIPv6Like || hostnamePattern.test(host))) {
                outputEl.innerText = 'Host/IP tidak valid. Masukkan alamat IP atau nama host yang valid (maksimal 253 karakter).';
                return;
            }
            if (!window.pywebview || !window.pywebview.api) {
                outputEl.innerText = 'API aplikasi belum siap.';
                return;
            }

            btn.disabled = true;
            btn.innerText = 'Pinging...';
            outputEl.classList.add('animate-pulse');
            outputEl.innerText = `Mengirim paket ping ke ${host}...\\n`;

            try {
                const api = window.pywebview.api;
                const started = await api.start_ping(host);
                if (!started || !started.success) throw new Error(started?.error || 'Tidak dapat memulai ping.');
                let offset = 0, raw = '';
                // Poll bridge singkat; setiap baris stdout langsung ditambahkan ke layar.
                while (true) {
                    const status = await api.get_ping_status(started.job_id, offset);
                    if (!status || !status.success) throw new Error(status?.error || 'Status ping tidak tersedia.');
                    if (status.output) {
                        raw += status.output;
                        outputEl.innerText = raw;
                        outputEl.scrollTop = outputEl.scrollHeight;
                    }
                    offset = status.next_offset || offset;
                    if (status.done) {
                        outputEl.classList.remove('animate-pulse');
                        if (status.error) throw new Error(status.error);
                        const times=[...raw.matchAll(/time[=<]\\s*(\\d+(?:[.,]\\d+)?)\\s*ms/gi)].map(m=>Number(m[1].replace(',','.'))),sorted=times.slice().sort((a,b)=>a-b);
                        const sent=4,received=times.length,loss=Math.max(0,100-Math.round(received/sent*100));
                        const avg=received?times.reduce((a,b)=>a+b,0)/received:null;
                        const jitter=received>1?times.slice(1).reduce((sum,value,index)=>sum+Math.abs(value-times[index]),0)/(received-1):(received?0:null);
                        const p95=received?sorted[Math.min(sorted.length-1,Math.ceil(sorted.length*.95)-1)]:null;
                        const min=received?Math.min(...times):null,max=received?Math.max(...times):null;
                        const fmt=value=>value===null?'—':value.toFixed(1)+' ms';
                        const summary='\\n\\nAnalisis 4 paket: diterima '+received+'/'+sent+' · packet loss '+loss+'% · min '+fmt(min)+' · avg '+fmt(avg)+' · max '+fmt(max)+' · jitter '+fmt(jitter)+' · p95 '+fmt(p95);
                        const key='ira_ping_host_stats_v1',hist=readLocalHistory(key);
                        hist.unshift({host,timestamp:Date.now(),sent,received,loss,avg,jitter,p95});
                        writeLocalHistory(key,hist.slice(0,100));
                        outputEl.innerText = raw + summary;
                        break;
                    }
                    await new Promise(resolve => setTimeout(resolve, 100));
                }
            } catch (e) {
                outputEl.classList.remove('animate-pulse');
                outputEl.innerText += (outputEl.innerText ? '\\n' : '') + `Gagal menjalankan ping: ${e}`;
            }
            btn.disabled = false;
            btn.innerText = 'Ping';
        }

        let speedChartInstance = null;
        let speedTestRunning = false;

        function setSpeedProgress(percent, message) {
            const value = Math.max(0, Math.min(100, percent));
            document.getElementById('speed-progress').style.width = value + '%';
            document.getElementById('speed-progress-label').innerText = Math.round(value) + '%';
            if (message) document.getElementById('speed-message').innerText = message;
        }

        function animateNumber(id, target, decimals = 2, duration = 900) {
            const el = document.getElementById(id);
            const end = Number(target);
            if (!Number.isFinite(end)) { el.innerText = '—'; return; }
            const start = Number.parseFloat(el.innerText.replace(/[^0-9.-]/g, '')) || 0;
            const began = performance.now();
            function frame(now) {
                const t = Math.min(1, (now - began) / duration);
                const eased = 1 - Math.pow(1 - t, 3);
                el.innerText = (start + (end - start) * eased).toFixed(decimals);
                if (t < 1) requestAnimationFrame(frame);
            }
            requestAnimationFrame(frame);
        }

        const sleep = ms => new Promise(resolve => setTimeout(resolve, ms));

        function initSpeedChart() {
            if (speedChartInstance) speedChartInstance.destroy();
            speedChartInstance = new Chart(document.getElementById('speedChart').getContext('2d'), {
                type: 'line',
                data: { labels: [], datasets: [
                    { label: 'Download (Mbps)', data: [], borderColor: '#22d3ee', backgroundColor: 'rgba(34,211,238,0.10)', fill: true, tension: 0.25, pointRadius: 0, pointHoverRadius: 4, borderWidth: 2, spanGaps: false, yAxisID: 'ySpeed' },
                    { label: 'Upload (Mbps)', data: [], borderColor: '#a78bfa', backgroundColor: 'rgba(167,139,250,0.08)', fill: true, tension: 0.25, pointRadius: 0, pointHoverRadius: 4, borderWidth: 2, spanGaps: false, yAxisID: 'ySpeed' },
                    { label: 'Latency (ms)', data: [], borderColor: '#34d399', backgroundColor: 'rgba(52,211,153,0.06)', fill: false, tension: 0.25, pointRadius: 0, pointHoverRadius: 4, borderWidth: 2, spanGaps: false, yAxisID: 'yLatency' }
                ]},
                options: {
                    responsive: true, maintainAspectRatio: false,
                    animation: { duration: 180, easing: 'easeOutQuad' },
                    interaction: { intersect: false, mode: 'index' },
                    plugins: { legend: { labels: { color: '#cbd5e1', boxWidth: 10, font: { size: 10 } } } },
                    scales: {
                        x: { ticks: { color: '#94a3b8', font: { size: 9 }, maxTicksLimit: 10 }, grid: { color: 'rgba(148,163,184,0.08)' }, title: { display: true, text: 'Waktu (detik)', color: '#94a3b8' } },
                        ySpeed: { type: 'linear', position: 'left', beginAtZero: true, ticks: { color: '#22d3ee', font: { size: 9 } }, grid: { color: 'rgba(148,163,184,0.10)' }, title: { display: true, text: 'Mbps', color: '#22d3ee' } },
                        yLatency: { type: 'linear', position: 'right', beginAtZero: true, ticks: { color: '#34d399', font: { size: 9 } }, grid: { drawOnChartArea: false }, title: { display: true, text: 'ms', color: '#34d399' } }
                    }
                }
            });
        }

        function appendSpeedSample(elapsedSeconds, phase, value) {
            if (!speedChartInstance) return;
            const label = elapsedSeconds.toFixed(0);
            const datasets = speedChartInstance.data.datasets;
            speedChartInstance.data.labels.push(label);
            datasets.forEach((dataset, index) => dataset.data.push(index === phase ? value : null));
            // Fixed, monotonically increasing X labels + no shifting avoids the old edge-point artifact.
            speedChartInstance.update('none');
        }

        const SPEED_PHASES = {
            download: { label: 'Download', dataset: 0, value: 'speed-download', status: 'speed-download-status', min: 'speed-dl-min', avg: 'speed-dl-avg', max: 'speed-dl-max', decimals: 2 },
            upload: { label: 'Upload', dataset: 1, value: 'speed-upload', status: 'speed-upload-status', min: 'speed-ul-min', avg: 'speed-ul-avg', max: 'speed-ul-max', decimals: 2 },
            latency: { label: 'Latensi', dataset: 2, value: 'speed-latency', status: 'speed-latency-status', min: 'speed-lat-min', avg: 'speed-lat-avg', max: 'speed-lat-max', decimals: 1 }
        };
        const SPEED_STATE_LABELS = { idle: 'Siap', latency: 'Mengukur latensi', download: 'Download berlangsung', upload: 'Upload berlangsung', done: 'Selesai', error: 'Gagal', cancelled: 'Dibatalkan' };

        function setSpeedStateText(text, tone) {
            const el = document.getElementById('speed-state');
            el.innerText = text;
            el.className = 'text-sm font-bold ' + (tone === 'ok' ? 'text-emerald-400' : (tone === 'error' ? 'text-red-400' : 'text-cyan-300'));
        }

        // Menerapkan status terbaru dari mesin speed test. Hasil sebuah tahap ditampilkan SEGERA saat tahap itu
        // selesai (tidak menunggu tahap lain); selama berjalan, angka menampilkan kecepatan langsung.
        function applySpeedStatus(status, view) {
            const tone = status.phase === 'done' ? 'ok' : (status.phase === 'error' ? 'error' : 'info');
            setSpeedStateText(SPEED_STATE_LABELS[status.phase] || status.phase, tone);
            document.getElementById('speed-elapsed').innerText = Number(status.elapsed || 0).toFixed(1) + ' detik' + (status.server ? ' · ' + status.server : '');
            setSpeedProgress((status.progress || 0) * 100, status.message || '');
            Object.keys(SPEED_PHASES).forEach(kind => {
                const meta = SPEED_PHASES[kind];
                const samples = (status.samples && status.samples[kind]) || [];
                for (let index = view.seen[kind]; index < samples.length; index++) {
                    appendSpeedSample(samples[index][0], meta.dataset, samples[index][1]);
                }
                view.seen[kind] = samples.length;
                const result = status.results && status.results[kind];
                if (result) {
                    if (!view.done[kind]) {
                        view.done[kind] = true;
                        animateNumber(meta.value, result.avg, meta.decimals, 600);
                        animateNumber(meta.min, result.min, meta.decimals, 600);
                        animateNumber(meta.avg, result.avg, meta.decimals, 600);
                        animateNumber(meta.max, result.max, meta.decimals, 600);
                        document.getElementById(meta.status).innerText = 'Selesai · rata-rata' + (kind === 'latency' && result.jitter !== undefined ? ' · jitter ' + result.jitter + ' ms' : '') + (result.server ? ' · ' + result.server : '');
                    }
                } else if (status.phase === kind && status.current && status.current[kind] !== null && status.current[kind] !== undefined) {
                    document.getElementById(meta.value).innerText = Number(status.current[kind]).toFixed(meta.decimals);
                    document.getElementById(meta.status).innerText = 'Mengukur…';
                }
            });
        }

        // Setiap error speed test (status HTTP, header, cuplikan respons server) tersimpan di catatan error dan ikut
        // diekspor; pengguna diarahkan ke sana agar laporan masalahnya lengkap.
        function withDebugHint(text) {
            return /debug JSON/.test(text) ? text : text + ' Detail teknis ikut tersimpan di file debug JSON (Pengaturan > Ekspor Log).';
        }

        function finishSpeedTest(status) {
            if(status.phase==='done')saveSpeedBenchmark(status);
            const errors = status.phase_errors || {};
            Object.keys(SPEED_PHASES).forEach(kind => {
                if (status.results && status.results[kind]) return;
                const text = errors[kind] ? 'Gagal: ' + errors[kind] : (status.phase === 'cancelled' ? 'Dibatalkan' : 'Tidak ada hasil');
                document.getElementById(SPEED_PHASES[kind].status).innerText = text;
            });
            if (status.phase === 'done') {
                setSpeedStateText(status.error ? 'Selesai sebagian' : 'Selesai', status.error ? 'info' : 'ok');
                setSpeedProgress(100, status.error ? withDebugHint('Selesai, tetapi: ' + status.error) : 'Selesai. Hasil setiap tahap ditampilkan begitu tahap itu rampung.');
            } else if (status.phase === 'cancelled') {
                setSpeedStateText('Dibatalkan', 'info');
                setSpeedProgress((status.progress || 0) * 100, 'Speed test dibatalkan.');
            } else {
                setSpeedStateText('Gagal', 'error');
                setSpeedProgress(100, withDebugHint('Pengujian dihentikan: ' + (status.error || 'terjadi kesalahan')));
            }
        }

        async function runSpeedTest() {
            const api = window.pywebview && window.pywebview.api;
            if (speedTestRunning) {   // tombol berubah menjadi "Batalkan" saat tes berjalan
                try { await api.cancel_speed_test(); } catch (error) { console.error(error); }
                return;
            }
            if (!api || typeof api.start_speed_test !== 'function' || typeof api.get_speed_test_status !== 'function') {
                document.getElementById('speed-state').innerText = 'API tidak tersedia';
                document.getElementById('speed-message').innerText = 'API speed test belum siap. Tunggu aplikasi selesai dimuat, lalu coba lagi.';
                return;
            }

            speedTestRunning = true;
            const btn = document.getElementById('btn-speed-test');
            const view = { seen: { latency: 0, download: 0, upload: 0 }, done: {} };
            try {
                btn.innerText = '⏹ Batalkan Tes';
                setSpeedStateText('Menghubungkan…', 'info');
                document.getElementById('speed-message').innerText = 'Mencari server Ookla terdekat…';
                document.getElementById('speed-elapsed').innerText = '0.0 detik';
                ['speed-download', 'speed-upload', 'speed-latency', 'speed-dl-min', 'speed-dl-avg', 'speed-dl-max', 'speed-ul-min', 'speed-ul-avg', 'speed-ul-max', 'speed-lat-min', 'speed-lat-avg', 'speed-lat-max'].forEach(id => document.getElementById(id).innerText = '—');
                Object.keys(SPEED_PHASES).forEach(kind => { document.getElementById(SPEED_PHASES[kind].status).innerText = 'Menunggu giliran'; });
                setSpeedProgress(0);
                initSpeedChart();

                const started = await api.start_speed_test();
                if (!started || !started.success) throw new Error((started && started.error) || 'Gagal memulai speed test');
                for (;;) {
                    const status = await api.get_speed_test_status();
                    applySpeedStatus(status, view);
                    if (!status.running) {
                        finishSpeedTest(status);
                        break;
                    }
                    await sleep(250);
                }
            } catch (error) {
                setSpeedStateText('Gagal', 'error');
                setSpeedProgress(100, withDebugHint('Pengujian dihentikan: ' + (error.message || error)));
            } finally {
                speedTestRunning = false;
                btn.disabled = false;
                btn.innerText = '▶ Ulangi Speed Test';
            }
        }

        function animateButton(btn) {
            btn.style.transform = 'scale(0.9)';
            setTimeout(() => btn.style.transform = 'scale(1)', 150);
        }


        // ===== Universal .tkt Backup & Restore =======================================================
        function selectedBackupCategories() {
            return Array.from(document.querySelectorAll('[data-backup-category]:checked')).map(node => node.value);
        }
        function selectAllBackupCategories() {
            document.querySelectorAll('[data-backup-category]').forEach(node => { node.checked = true; });
        }
        function clearBackupCategories() {
            document.querySelectorAll('[data-backup-category]').forEach(node => { node.checked = false; });
        }
        function backupStatusText(text, error = false) {
            const node = document.getElementById('backup-operation-status');
            if (!node) return;
            node.textContent = String(text || '');
            node.className = 'text-[10px] min-h-[18px] ' + (error ? 'text-rose-300' : 'text-slate-400');
        }
        async function loadBackupStatus() {
            const api = window.pywebview && window.pywebview.api;
            loadTktIdentityStatus();
            if (!api || typeof api.backup_status !== 'function') return;
            const node = document.getElementById('backup-auto-status');
            if (node) node.textContent = 'Memeriksa status backup otomatis…';
            try {
                const status = await api.backup_status();
                if (!status || !status.success) throw new Error(status?.error || 'Status backup tidak tersedia.');
                const task = status.task?.success ? 'Terjadwal' : 'Belum terjadwal';
                const last = status.last_backup_at || 'Belum ada';
                const next = status.next_due_epoch ? formatWibDateTime(new Date(status.next_due_epoch * 1000)) : 'Menunggu backup pertama';
                if (node) node.textContent = 'Terakhir: ' + last + ' · Berikutnya: ' + next + ' · Tersimpan: ' + status.automatic_count + '/7 · Task Scheduler: ' + task + (status.task?.error || status.schedule_error ? ' · Jadwal: ' + (status.task?.error || status.schedule_error) : '') + (status.retention_error ? ' · Retensi: ' + status.retention_error : '') + (status.last_error ? ' · Backup error: ' + status.last_error : '');
                const location = document.getElementById('backup-auto-location');
                if (location) location.textContent = status.automatic_directory || '';
            } catch (error) {
                if (node) node.textContent = 'Status backup otomatis gagal dimuat: ' + (error.message || error);
            }
        }
        async function loadTktIdentityStatus() {
            const api = window.pywebview && window.pywebview.api;
            const node = document.getElementById('backup-identity-status');
            if (!api || !node) return;
            try {
                const result = await api.backup_identity_status();
                if (!result?.success) throw new Error(result?.error || 'Identity belum tersedia.');
                const identity = result.identity || {};
                const trusted = result.trusted || [];
                node.textContent = [
                    'Identitas aktif: ' + (identity.display_name || 'Personal'),
                    'Tipe: ' + (identity.identity_type || 'personal'),
                    'Fingerprint: ' + (identity.fingerprint || '—'),
                    result.selection_warning_message || '',
                    '',
                    'Trusted identities (' + trusted.length + '):',
                    ...trusted.map(item => (item.display_name || 'Personal') + ' · ' + item.identity_type + '\\n' + item.fingerprint + (item.pinned ? ' · PINNED' : ''))
                ].join('\\n');
            } catch (error) {
                node.textContent = 'Identity status: ' + (error.message || error);
            }
        }
        async function exportTktPublicIdentity() {
            const api = window.pywebview && window.pywebview.api;
            if (!api) return backupStatusText('Backend belum siap.', true);
            try {
                const result = await api.backup_identity_export_dialog();
                if (result?.cancelled) return backupStatusText('Ekspor public identity dibatalkan.');
                if (!result?.success) throw new Error(result?.error || 'Ekspor identity gagal.');
                backupStatusText('Public identity berhasil diekspor. Private key tidak disertakan.');
                await loadTktIdentityStatus();
            } catch (error) { backupStatusText(error.message || error, true); }
        }
        function showTktFingerprintTrustModal(identity) {
            return new Promise(resolve => {
                const overlay = document.getElementById('tktConfirmModal');
                const box = document.getElementById('tktConfirmBox');
                const heading = document.getElementById('tkt-confirm-title');
                const body = document.getElementById('tkt-confirm-message');
                const iconNode = document.getElementById('tkt-confirm-icon');
                const accept = document.getElementById('tkt-confirm-accept');
                const cancel = document.getElementById('tkt-confirm-cancel');
                const fingerprint = String(identity?.fingerprint || '').toLowerCase().replace(/:/g, '').trim();
                if (!overlay || !box || !heading || !body || !iconNode || !accept || !cancel || !/^[a-f0-9]{64}$/.test(fingerprint)) {
                    resolve(null);
                    return;
                }

                // Match the shared restore-confirmation modal: same shell, spacing,
                // amber warning treatment, and action-button proportions.
                heading.className = 'text-lg font-bold text-amber-400 text-center mb-2';
                iconNode.className = 'w-12 h-12 bg-amber-500/10 text-amber-400 rounded-xl flex items-center justify-center mx-auto mb-3 text-2xl font-bold';
                box.className = 'bg-slate-900 border-2 border-amber-500/80 p-6 rounded-2xl max-w-md w-full mx-4 max-h-[94vh] overflow-y-auto shadow-2xl shadow-amber-500/20 text-slate-100 transform scale-95 transition-transform duration-250';
                accept.className = 'bg-amber-600 hover:bg-amber-500 text-white font-semibold py-2.5 px-4 rounded-xl text-xs shadow-lg transition-all active:scale-95';
                cancel.className = 'bg-slate-800 hover:bg-slate-700 text-slate-300 font-semibold py-2.5 px-4 rounded-xl text-xs transition-all active:scale-95';
                heading.textContent = 'VERIFIKASI FINGERPRINT IDENTITY';
                iconNode.textContent = '🔐';
                accept.textContent = 'Verifikasi & Trust';
                cancel.textContent = 'Batalkan';
                body.className = 'text-xs text-slate-300 text-left leading-relaxed mb-5';
                body.replaceChildren();

                const intro = document.createElement('p');
                intro.className = 'text-center text-xs text-slate-300 leading-relaxed mb-4';
                intro.textContent = 'Pastikan fingerprint milik ' + (identity.display_name || 'identity') + ' cocok dengan sumber tepercaya melalui jalur terpisah sebelum memberikan trust.';

                const fingerprintCard = document.createElement('div');
                fingerprintCard.className = 'rounded-xl border border-amber-500/30 bg-slate-950/80 p-3';
                const fingerprintLabel = document.createElement('div');
                fingerprintLabel.className = 'flex items-center gap-2 text-[10px] font-bold uppercase tracking-wider text-amber-300 mb-2';
                fingerprintLabel.textContent = 'Fingerprint SHA-256 · 64 karakter';

                const fingerprintView = document.createElement('textarea');
                fingerprintView.readOnly = true;
                fingerprintView.rows = 3;
                fingerprintView.value = fingerprint.match(/.{1,32}/g).join('\\n');
                fingerprintView.setAttribute('aria-label', 'Fingerprint lengkap untuk disalin');
                fingerprintView.className = 'w-full rounded-lg border border-slate-700 bg-slate-900 p-3 text-[11px] leading-relaxed font-mono text-amber-100 select-text break-all resize-none focus:outline-none focus:ring-2 focus:ring-amber-500/30';

                const copyRow = document.createElement('div');
                copyRow.className = 'flex flex-wrap items-center justify-between gap-2 mt-3';
                const copyButton = document.createElement('button');
                copyButton.type = 'button';
                copyButton.className = 'inline-flex items-center justify-center gap-2 bg-slate-800 hover:bg-slate-700 border border-slate-700 text-slate-100 rounded-lg px-3 py-2 text-[10px] font-semibold transition-all active:scale-95';
                copyButton.textContent = '⧉  Copy fingerprint';
                const copyStatus = document.createElement('span');
                copyStatus.className = 'text-[10px] text-slate-400';
                copyRow.append(copyButton, copyStatus);
                fingerprintCard.append(fingerprintLabel, fingerprintView, copyRow);

                const inputSection = document.createElement('div');
                inputSection.className = 'mt-4';
                const inputLabel = document.createElement('label');
                inputLabel.className = 'block text-[10px] font-bold uppercase tracking-wider text-slate-400 mb-2';
                inputLabel.textContent = 'Konfirmasi fingerprint';
                const input = document.createElement('input');
                input.type = 'text';
                input.autocomplete = 'off';
                input.autocapitalize = 'off';
                input.spellcheck = false;
                input.maxLength = 95;
                input.placeholder = 'Tempel 64 karakter fingerprint di sini';
                input.setAttribute('aria-label', 'Konfirmasi fingerprint identity');
                input.className = 'w-full rounded-lg border border-slate-700 bg-slate-950 p-3 text-[11px] font-mono text-slate-100 select-text placeholder:text-slate-600 focus:outline-none focus:border-amber-500 focus:ring-2 focus:ring-amber-500/20';
                inputLabel.appendChild(input);
                inputSection.append(inputLabel, input);

                const hint = document.createElement('p');
                hint.className = 'text-[10px] text-slate-500 leading-relaxed mt-3';
                hint.textContent = 'Fingerprint yang disalin hanya untuk memudahkan pencocokan. Tetap verifikasi nilainya dari kanal lain; jangan langsung mempercayai fingerprint yang hanya berasal dari file identity ini.';
                body.append(intro, fingerprintCard, inputSection, hint);

                const copyFingerprint = async () => {
                    try {
                        if (navigator.clipboard?.writeText) {
                            await navigator.clipboard.writeText(fingerprint);
                        } else {
                            fingerprintView.value = fingerprint;
                            fingerprintView.focus();
                            fingerprintView.select();
                            if (!document.execCommand('copy')) throw new Error('copy command unavailable');
                            fingerprintView.value = fingerprint.match(/.{1,32}/g).join('\\n');
                        }
                        copyStatus.textContent = 'Fingerprint berhasil disalin.';
                        copyStatus.className = 'text-[10px] text-emerald-400';
                    } catch (_) {
                        fingerprintView.focus();
                        fingerprintView.select();
                        copyStatus.textContent = 'Pilih teks fingerprint lalu tekan Ctrl+C.';
                        copyStatus.className = 'text-[10px] text-amber-300';
                    }
                };
                let settled = false;
                const finish = value => {
                    if (settled) return;
                    settled = true;
                    accept.removeEventListener('click', onAccept);
                    cancel.removeEventListener('click', onCancel);
                    copyButton.removeEventListener('click', copyFingerprint);
                    overlay.removeEventListener('click', onBackdrop);
                    document.removeEventListener('keydown', onKey);
                    closeModal('tktConfirmModal', 'tktConfirmBox');
                    overlay.setAttribute('aria-hidden', 'true');
                    body.replaceChildren();
                    resolve(value);
                };
                const onAccept = () => finish(input.value.trim());
                const onCancel = () => finish(null);
                const onBackdrop = event => { if (event.target === overlay) finish(null); };
                const onKey = event => { if (event.key === 'Escape') finish(null); };
                accept.addEventListener('click', onAccept);
                cancel.addEventListener('click', onCancel);
                copyButton.addEventListener('click', copyFingerprint);
                overlay.addEventListener('click', onBackdrop);
                document.addEventListener('keydown', onKey);
                overlay.setAttribute('aria-hidden', 'false');
                openModal('tktConfirmModal', 'tktConfirmBox');
                input.focus();
            });
        }
        async function importTktPublicIdentity() {
            const api = window.pywebview && window.pywebview.api;
            if (!api) return backupStatusText('Backend belum siap.', true);
            try {
                const result = await api.backup_identity_import_dialog();
                if (result?.cancelled) return backupStatusText('Import public identity dibatalkan.');
                if (!result?.success) throw new Error(result?.error || 'Import identity gagal.');
                const identity = result.identity || {};

                // Keep the imported identity pending in the backend. A typo only
                // returns the user to this same fingerprint dialog; no file re-pick.
                while (true) {
                    const entered = await showTktFingerprintTrustModal(identity);
                    if (!entered) return backupStatusText('Trust identity dibatalkan.');
                    const trusted = await api.backup_identity_trust_pending(entered);
                    if (trusted?.success) {
                        const identityName = String(identity.display_name || identity.name || 'Personal').trim();
                        if (window.__iraReportStartup) window.__iraReportStartup('tkt_identity_trusted_ui', 'Identity berhasil dipercaya: ' + identityName);
                        await loadTktIdentityStatus();
                        await showTktConfirmModal({
                            title: 'IDENTITY BERHASIL DIPERCAYA',
                            message: 'Identity "' + identityName + '" sekarang masuk daftar trusted identities pada perangkat ini.',
                            icon: '✓', tone: 'amber', acceptLabel: 'Selesai', cancelLabel: 'Tutup'
                        });
                        backupStatusText('Identity berhasil dipercaya: ' + identityName);
                        return;
                    }
                    const trustError = String(trusted?.error || 'Trust identity gagal.');
                    if (/fingerprint.*(tidak cocok|tidak sesuai)|konfirmasi.*tidak cocok/i.test(trustError)) {
                        if (window.__iraReportStartup) window.__iraReportStartup('tkt_identity_fingerprint_mismatch', 'Fingerprint konfirmasi tidak cocok; identitas tetap pending dan dialog verifikasi diulang.');
                        const retry = await showTktConfirmModal({
                            title: 'FINGERPRINT TIDAK COCOK',
                            message: 'Fingerprint yang dimasukkan tidak sama dengan fingerprint identity yang diimpor. Identity belum dipercaya. Periksa kembali fingerprint, lalu coba lagi.',
                            icon: '⚠️', tone: 'red', acceptLabel: 'Verifikasi Ulang'
                        });
                        if (!retry) return backupStatusText('Trust identity dibatalkan.');
                        continue;
                    }
                    throw new Error(trustError);
                }
            } catch (error) { backupStatusText(error.message || error, true); }
        }
        async function revokeTktPublicIdentity() {
            const api = window.pywebview && window.pywebview.api;
            if (!api) return backupStatusText('Backend belum siap.', true);
            const fingerprint = window.prompt('Masukkan fingerprint lengkap identity personal yang ingin dicabut:');
            if (!fingerprint) return;
            const confirmed = window.prompt('Ketik ulang fingerprint untuk konfirmasi pencabutan:');
            if (!confirmed) return;
            try {
                const result = await api.backup_identity_revoke(fingerprint, confirmed);
                if (!result?.success) throw new Error(result?.error || 'Pencabutan trust gagal.');
                backupStatusText(result.revoked ? 'Trust identity berhasil dicabut.' : 'Fingerprint tidak ditemukan.');
                await loadTktIdentityStatus();
            } catch (error) { backupStatusText(error.message || error, true); }
        }
        async function exportTktBackup() {
            const api = window.pywebview && window.pywebview.api;
            if (!api) return backupStatusText('Backend belum siap.', true);
            const encrypted = document.getElementById('backup-encrypted')?.checked === true;
            const password = document.getElementById('backup-password')?.value || '';
            if (encrypted && password.length < 10) return backupStatusText('Password Encrypted Backup minimal 10 karakter.', true);
            const categories = selectedBackupCategories();
            if (!categories.length) return backupStatusText('Pilih minimal satu kategori data.', true);
            backupStatusText('Pilih lokasi penyimpanan backup .tkt…');
            let polling = true;
            const pollProgress = async () => {
                while (polling) {
                    try {
                        const progress = await api.backup_operation_status();
                        if (progress && progress.stage && !progress.done) {
                            backupStatusText('Ekspor: ' + progress.stage + ' (' + (progress.percent || 0) + '%)…');
                        }
                        if (progress?.done && progress?.error) backupStatusText(progress.error, true);
                    } catch (_) {}
                    await new Promise(resolve => setTimeout(resolve, 350));
                }
            };
            const progressTask = pollProgress();
            try {
                const result = await api.backup_export_dialog(JSON.stringify(categories), encrypted, password);
                if (result?.cancelled) return backupStatusText('Ekspor dibatalkan.');
                if (!result?.success) throw new Error(result?.error || 'Ekspor backup gagal.');
                await loadBackupStatus();
                backupStatusText('Backup .tkt berhasil dibuat dan diverifikasi.');
            } catch (error) { backupStatusText(error.message || error, true); }
            finally { polling = false; await progressTask; }
        }
        async function previewTktBackup() {
            const api = window.pywebview && window.pywebview.api;
            if (!api) return backupStatusText('Backend belum siap.', true);
            const password = document.getElementById('backup-password')?.value || '';
            backupStatusText('Memvalidasi arsip .tkt…');
            try {
                const result = await api.backup_import_dialog(password);
                if (result?.cancelled) return backupStatusText('Pemilihan backup dibatalkan.');
                if (!result?.success) throw new Error(result?.error || 'Validasi backup gagal.');
                const preview = result.preview || {};
                window.__tktBackupPreviewSignatureStatus = preview.signature?.status || 'unknown';
                const lines = [
                    'File: ' + result.path,
                    'Versi aplikasi: ' + (preview.app_version || 'unknown'),
                    'Platform sumber: ' + (preview.source_platform || 'unknown'),
                    'Waktu ekspor: ' + (preview.exported_at || 'unknown'),
                    'Schema: ' + (preview.schema_version || 'unknown'),
                    'Ukuran: ' + (preview.size_bytes || 0).toLocaleString() + ' byte',
                    'Enkripsi: ' + (preview.encrypted ? 'AES-256-GCM' : 'Tidak'),
                    'Signature: ' + ({trusted: 'Valid · Trusted', valid_untrusted: 'Valid · Belum dipercaya', unsigned: 'Unsigned / Legacy', invalid: 'Invalid'}[preview.signature?.status] || 'Tidak diketahui'),
                    ...(preview.signature?.signer_fingerprint ? ['Fingerprint: ' + preview.signature.signer_fingerprint] : []),
                    'Pembuat: ' + (preview.metadata?.author || 'Tidak dicantumkan'),
                    'Deskripsi: ' + (preview.metadata?.description || '—'),
                    'Archive ID: ' + (preview.metadata?.archive_id || '—'),
                    'Kategori: ' + (preview.files || []).map(x => x.category + ' (' + x.record_count + ' record)').join(', '),
                    ...(preview.warnings || []),
                    ...(preview.missing_optional_files || []).map(x => 'Opsional tidak tersedia: ' + x)
                ];
                const pane = document.getElementById('backup-preview');
                if (pane) { pane.textContent = lines.join('\\n'); pane.classList.remove('hidden'); }
                const restore = document.getElementById('backup-restore-button');
                if (restore) restore.disabled = false;
                backupStatusText('Backup valid. Periksa preview, pilih mode, lalu jalankan restore.');
            } catch (error) {
                window.__tktBackupPreviewSignatureStatus = 'unknown';
                const pane = document.getElementById('backup-preview');
                if (pane) { pane.textContent = ''; pane.classList.add('hidden'); }
                const restore = document.getElementById('backup-restore-button');
                if (restore) restore.disabled = true;
                backupStatusText(error.message || error, true);
            }
        }
        function showTktConfirmModal({ title, message, icon = '⚠️', tone = 'amber', acceptLabel = 'Lanjutkan', cancelLabel = 'Batalkan' }) {
            return new Promise(resolve => {
                const overlay = document.getElementById('tktConfirmModal');
                const box = document.getElementById('tktConfirmBox');
                const heading = document.getElementById('tkt-confirm-title');
                const body = document.getElementById('tkt-confirm-message');
                const iconNode = document.getElementById('tkt-confirm-icon');
                const accept = document.getElementById('tkt-confirm-accept');
                const cancel = document.getElementById('tkt-confirm-cancel');
                if (!overlay || !box || !heading || !body || !iconNode || !accept || !cancel) {
                    if (window.__iraReportStartup) window.__iraReportStartup('tkt_confirm_modal_unavailable', 'Fallback modal tidak tersedia; konfirmasi ditolak secara aman.');
                    resolve(false);
                    return;
                }
                const amber = tone !== 'red';
                heading.className = 'text-lg font-bold text-' + (amber ? 'amber' : 'orange') + '-400 text-center mb-2';
                iconNode.className = 'w-12 h-12 bg-' + (amber ? 'amber' : 'orange') + '-500/10 text-' + (amber ? 'amber' : 'orange') + '-400 rounded-xl flex items-center justify-center mx-auto mb-3 text-2xl font-bold';
                box.className = 'bg-slate-900 border-2 border-' + (amber ? 'amber' : 'orange') + '-500/80 p-6 rounded-2xl max-w-md w-full mx-4 max-h-[94vh] overflow-y-auto shadow-2xl shadow-' + (amber ? 'amber' : 'orange') + '-500/20 text-slate-100 transform scale-95 transition-transform duration-250';
                accept.className = 'bg-' + (amber ? 'amber' : 'orange') + '-600 hover:bg-' + (amber ? 'amber' : 'orange') + '-500 text-white font-semibold py-2.5 px-4 rounded-xl text-xs shadow-lg transition-all active:scale-95';
                heading.textContent = title;
                body.className = 'text-xs text-slate-300 text-center leading-relaxed whitespace-pre-line mb-5';
                body.textContent = message;
                iconNode.textContent = icon;
                accept.textContent = acceptLabel;
                cancel.textContent = cancelLabel;
                let settled = false;
                const finish = value => {
                    if (settled) return;
                    settled = true;
                    accept.removeEventListener('click', onAccept);
                    cancel.removeEventListener('click', onCancel);
                    overlay.removeEventListener('click', onBackdrop);
                    document.removeEventListener('keydown', onKey);
                    closeModal('tktConfirmModal', 'tktConfirmBox');
                    overlay.setAttribute('aria-hidden', 'true');
                    resolve(value);
                };
                const onAccept = () => finish(true);
                const onCancel = () => finish(false);
                const onBackdrop = event => { if (event.target === overlay) finish(false); };
                const onKey = event => { if (event.key === 'Escape') finish(false); };
                accept.addEventListener('click', onAccept);
                cancel.addEventListener('click', onCancel);
                overlay.addEventListener('click', onBackdrop);
                document.addEventListener('keydown', onKey);
                overlay.setAttribute('aria-hidden', 'false');
                openModal('tktConfirmModal', 'tktConfirmBox');
                cancel.focus();
                if (window.__iraReportStartup) window.__iraReportStartup('tkt_confirm_modal_opened', 'tone=' + tone + '; title=' + title);
            });
        }

        function showTktRestartCountdownModal(api, { title, message, seconds = 5 }) {
            return new Promise(resolve => {
                const overlay = document.getElementById('tktConfirmModal');
                const box = document.getElementById('tktConfirmBox');
                const heading = document.getElementById('tkt-confirm-title');
                const body = document.getElementById('tkt-confirm-message');
                const iconNode = document.getElementById('tkt-confirm-icon');
                const accept = document.getElementById('tkt-confirm-accept');
                const cancel = document.getElementById('tkt-confirm-cancel');
                if (!overlay || !box || !heading || !body || !iconNode || !accept || !cancel) {
                    resolve(false);
                    return;
                }
                heading.className = 'text-lg font-bold text-amber-400 text-center mb-2';
                iconNode.className = 'w-12 h-12 bg-amber-500/10 text-amber-400 rounded-xl flex items-center justify-center mx-auto mb-3 text-2xl font-bold';
                box.className = 'bg-slate-900 border-2 border-amber-500/80 p-6 rounded-2xl max-w-md w-full mx-4 max-h-[94vh] overflow-y-auto shadow-2xl shadow-amber-500/20 text-slate-100 transform scale-95 transition-transform duration-250';
                accept.className = 'bg-amber-600 hover:bg-amber-500 text-white font-semibold py-2.5 px-4 rounded-xl text-xs shadow-lg transition-all active:scale-95';
                cancel.className = 'bg-slate-800 hover:bg-slate-700 text-slate-300 font-semibold py-2.5 px-4 rounded-xl text-xs transition-all active:scale-95';
                heading.textContent = title;
                body.className = 'text-xs text-slate-300 text-center leading-relaxed whitespace-pre-line mb-5';
                iconNode.textContent = '↻';
                accept.textContent = 'Restart Sekarang';
                cancel.textContent = 'Tutup';
                let remaining = Math.max(1, Number(seconds) || 5);
                let settled = false;
                let intervalId = null;
                let restarting = false;
                const render = () => {
                    body.textContent = message + '\\n\\nAplikasi akan restart dalam ' + remaining + ' detik.';
                };
                const detach = () => {
                    accept.removeEventListener('click', restartNow);
                    cancel.removeEventListener('click', closeOnly);
                    overlay.removeEventListener('click', onBackdrop);
                    document.removeEventListener('keydown', onKey);
                };
                const closeOnly = () => {
                    if (settled) return;
                    closeModal('tktConfirmModal', 'tktConfirmBox');
                    overlay.setAttribute('aria-hidden', 'true');
                };
                const restartNow = async () => {
                    if (restarting || settled) return;
                    restarting = true;
                    settled = true;
                    if (intervalId) clearInterval(intervalId);
                    detach();
                    closeModal('tktConfirmModal', 'tktConfirmBox');
                    overlay.setAttribute('aria-hidden', 'true');
                    try { window.sessionStorage.removeItem('ira_splash_seen'); } catch (_) {}
                    try {
                        if (window.__iraReportStartup) window.__iraReportStartup('restore_restart_requested', 'Countdown selesai setelah restore; meminta reload HTML aplikasi agar data yang dipulihkan dimuat.');
                        const reloadResult = await api.reload_application();
                        if (!reloadResult?.success) throw new Error(reloadResult?.error || 'Restart aplikasi gagal.');
                        resolve(true);
                    } catch (error) {
                        backupStatusText('Restore berhasil, tetapi restart aplikasi gagal: ' + (error.message || error), true);
                        if (window.__iraReportStartup) window.__iraReportStartup('restore_ui_reload_failed', error?.stack || error?.message || error);
                        resolve(false);
                    }
                };
                const onBackdrop = event => { if (event.target === overlay) closeOnly(); };
                const onKey = event => { if (event.key === 'Escape') closeOnly(); };
                accept.addEventListener('click', restartNow);
                cancel.addEventListener('click', closeOnly);
                overlay.addEventListener('click', onBackdrop);
                document.addEventListener('keydown', onKey);
                overlay.setAttribute('aria-hidden', 'false');
                openModal('tktConfirmModal', 'tktConfirmBox');
                render();
                intervalId = setInterval(() => {
                    if (settled || restarting) return;
                    remaining -= 1;
                    render();
                    if (remaining <= 0) restartNow();
                }, 1000);
                if (window.__iraReportStartup) window.__iraReportStartup('restore_restart_countdown_started', 'seconds=' + remaining);
            });
        }

        async function restoreTktBackup() {
            const api = window.pywebview && window.pywebview.api;
            const mode = document.getElementById('backup-restore-mode')?.value || 'merge';
            const categories = selectedBackupCategories();
            if (!categories.length) return backupStatusText('Pilih minimal satu kategori untuk dipulihkan.', true);
            const signatureStatus = window.__tktBackupPreviewSignatureStatus || 'unknown';
            if (signatureStatus === 'unsigned') {
                const accepted = await showTktConfirmModal({
                    title: 'BACKUP TANPA SIGNATURE',
                    message: 'Arsip ini berstatus Unsigned / Legacy. Integritas file tetap diperiksa melalui SHA-256, tetapi identitas pembuat dan keaslian arsip tidak dapat diverifikasi melalui tanda tangan digital.\\n\\nLanjutkan hanya jika Anda mempercayai sumber file ini.',
                    icon: '⚠️', tone: 'red', acceptLabel: 'Tetap Pulihkan'
                });
                if (!accepted) return;
            } else if (signatureStatus === 'valid_untrusted') {
                const accepted = await showTktConfirmModal({
                    title: 'SIGNATURE BELUM DIPERCAYA',
                    message: 'Tanda tangan Ed25519 valid, tetapi fingerprint public key belum masuk daftar tepercaya. Ini membuktikan konsistensi arsip, bukan identitas pembuatnya. Lanjutkan hanya jika Anda mengenali sumbernya.',
                    icon: '🔐', tone: 'amber', acceptLabel: 'Saya Percaya, Lanjutkan'
                });
                if (!accepted) return;
            }
            if (mode === 'replace' && !await showTktConfirmModal({
                title: 'MODE REPLACE',
                message: 'Replace akan mengganti kategori data yang dipilih. Backup pemulihan otomatis dibuat terlebih dahulu. Pastikan Anda memahami dampaknya sebelum melanjutkan.',
                icon: '⚠️', tone: 'red', acceptLabel: 'Lanjutkan Replace'
            })) return;
            if (!await showTktConfirmModal({
                title: 'KONFIRMASI RESTORE',
                message: 'Pulihkan kategori terpilih menggunakan mode ' + mode.toUpperCase() + '?',
                icon: '📦', tone: 'amber', acceptLabel: 'Pulihkan Sekarang'
            })) return;
            const password = document.getElementById('backup-password')?.value || '';
            backupStatusText('Memulihkan data secara atomik…');
            try {
                const result = await api.backup_restore(mode, JSON.stringify(categories), password);
                if (!result?.success) throw new Error(result?.error || 'Restore gagal.');
                const summary = result.summary || {};
                backupStatusText('Restore berhasil: ' + (result.restored_files || []).join(', ') +
                    ' · Data ditambahkan: ' + (summary.records_added ?? 0) +
                    ' · File diperbarui: ' + (summary.files_updated ?? 0) +
                    ' · File diganti: ' + (summary.files_replaced ?? 0) +
                    ' · Duplikat dilewati: ' + (summary.duplicates_skipped ?? 0) +
                    ' · Konflik dipertahankan lokal: ' + (summary.conflicts_preserved_local ?? 0) +
                    ' · Kategori tidak tersedia: ' + (summary.files_skipped_missing_from_backup ?? 0) +
                    ' · Gagal: ' + (summary.failed ?? 0) +
                    (result.recovery_backup ? ' · Recovery: ' + result.recovery_backup : '') +
                    '. Aplikasi akan memuat ulang dengan splash screen…');
                await showTktRestartCountdownModal(api, {
                    title: 'RESTORE BERHASIL',
                    message: 'Data backup .tkt berhasil dipulihkan. Aplikasi akan restart agar seluruh data terbaru dimuat kembali.',
                    seconds: 5
                });
            } catch (error) { backupStatusText(error.message || error, true); }
        }
        async function openTktBackupFolder() {
            try {
                const result = await window.pywebview.api.backup_open_folder();
                if (!result?.success) throw new Error(result?.error || 'Folder tidak dapat dibuka.');
                backupStatusText('Folder backup otomatis dibuka.');
            } catch (error) { backupStatusText(error.message || error, true); }
        }
        async function deleteTktAutomaticBackups() {
            if (!confirm('Hapus seluruh backup otomatis? Backup manual tidak akan terpengaruh.')) return;
            try {
                const result = await window.pywebview.api.backup_delete_automatic();
                if (!result?.success) throw new Error(result?.error || 'Penghapusan gagal.');
                backupStatusText('Backup otomatis dihapus: ' + result.deleted + ' file.');
                await loadBackupStatus();
            } catch (error) { backupStatusText(error.message || error, true); }
        }

        function loadSettings() {
            const storedTheme = safeStorage.getItem('router_theme');
            const savedTheme = ['dark', 'light', 'system'].includes(storedTheme) ? storedTheme : 'dark';
            const allowedFrequencies = ['1000', '2000', '4000'];
            const storedFreq = safeStorage.getItem('router_freq') || '1000';
            const savedFreq = allowedFrequencies.includes(storedFreq) ? storedFreq : '1000';

            document.getElementById('setting-theme').value = savedTheme;
            changeTheme(savedTheme, false);
            watchSystemTheme();
            document.getElementById('setting-freq').value = savedFreq;
            currentIntervalTime = Number.parseInt(savedFreq, 10);
            document.getElementById('suppress-tower-popup').checked = safeStorage.getItem('suppress_tower_popup') === 'true';
            document.getElementById('suppress-internet-popup').checked = safeStorage.getItem('suppress_internet_popup') === 'true';
            const updateChannel = safeStorage.getItem('update_channel') === 'beta' ? 'beta' : 'stable';
            document.getElementById('setting-update-channel').value = updateChannel;
            document.getElementById('setting-auto-update-check').checked = safeStorage.getItem('auto_update_check') !== 'false';
            document.getElementById('about-app-version').innerText = APP_VERSION_JS;
            scheduleAutoUpdateChecks();
            setTimeout(loadBackupStatus, 800);
        }

        const APP_VERSION_JS = "__APP_VERSION__";
        // ===== Catatan rilis: Baru / Perbaikan / Perubahan / Lainnya =====
        const RELEASE_GROUPS = [
            { key: 'new', icon: '✨', title: 'Baru (New)', cls: 'text-emerald-300' },
            { key: 'fix', icon: '🐛', title: 'Perbaikan (Fix)', cls: 'text-orange-300' },
            { key: 'changed', icon: '🔄', title: 'Perubahan (Changed)', cls: 'text-cyan-300' },
            { key: 'other', icon: '🔧', title: 'Lainnya', cls: 'text-slate-300' }
        ];
        const RELEASE_TYPE_MAP = {
            feat: 'new', feature: 'new', add: 'new', new: 'new',
            fix: 'fix', bugfix: 'fix', hotfix: 'fix',
            perf: 'changed', refactor: 'changed', style: 'changed', update: 'changed', change: 'changed', improve: 'changed',
            docs: 'other', chore: 'other', ci: 'other', build: 'other', test: 'other', deps: 'other', revert: 'other', release: 'other', bump: 'other'
        };

        function releaseHeadingKey(title) {
            const t = String(title).toLowerCase().replace(/[^a-z\\s']/g, ' ').replace(/\\s+/g, ' ').trim();
            if (/what'?s changed|changelog|ringkasan|summary/.test(t)) return null;
            if (/\\b(new|feature|features|baru|fitur)\\b/.test(t)) return 'new';
            if (/\\b(fix|fixes|fixed|bug|bugs|perbaikan|perbaiki)\\b/.test(t)) return 'fix';
            if (/\\b(changed|change|changes|perubahan|improve|improvement|improvements|update)\\b/.test(t)) return 'changed';
            if (/\\b(other|others|lainnya|maintenance|pemeliharaan|chore|docs)\\b/.test(t)) return 'other';
            return null;
        }

        function parseReleaseNotes(body) {
            const result = { groups: { new: [], fix: [], changed: [], other: [] }, intro: [], changelogUrl: null, since: null, total: 0 };
            const lines = String(body || '').replace(/\\r\\n?/g, '\\n').split('\\n');
            let headingKey = null;

            const addItem = (rawText) => {
                let text = rawText.replace(/\\[([^\\]]+)\\]\\([^)]*\\)/g, '$1').replace(/`/g, '').replace(/\\*\\*/g, '').trim();
                let author = null, ref = null;
                const by = text.match(/^(.*?)\\s+by\\s+@([\\w-]+)\\s+in\\s+(https?:\\/\\/\\S+)\\s*$/);
                if (by) {
                    text = by[1].trim();
                    author = by[2];
                    const pr = by[3].match(/\\/pull\\/(\\d+)/);
                    if (pr) ref = '#' + pr[1];
                }
                const sha = text.match(/\\s*\\(([0-9a-f]{7,10})\\)\\s*$/);
                if (sha) {
                    text = text.slice(0, sha.index).trim();
                    if (!ref) ref = sha[1];
                }
                if (!text || /^merge\\b/i.test(text) || /stamp build version/i.test(text) || /^automated\\b/i.test(text)) return;

                let key = headingKey;
                const prefix = text.match(/^(\\w+)(?:\\([^)]*\\))?!?:\\s*(.*)$/);
                if (prefix) {
                    const typed = RELEASE_TYPE_MAP[prefix[1].toLowerCase()];
                    if (typed) {
                        if (!key) key = typed;
                        text = prefix[2].trim();
                    }
                }
                if (!key) {
                    const first = (text.split(/\\s+/)[0] || '').toLowerCase();
                    if (/^(fix|fixed|fixes|perbaiki|perbaikan|bugfix)$/.test(first)) key = 'fix';
                    else if (/^(add|added|new|tambah|tambahkan|baru)$/.test(first)) key = 'new';
                    else key = 'changed';
                }
                if (!text) return;
                text = text.charAt(0).toUpperCase() + text.slice(1);
                result.groups[key].push({ text: text, author: author, ref: ref });
                result.total++;
            };

            lines.forEach(raw => {
                const line = raw.trim();
                if (!line) return;
                const full = line.match(/Full Changelog\\*{0,2}:?\\s*(https?:\\/\\/\\S+)/i);
                if (full) { result.changelogUrl = full[1]; return; }
                const heading = line.match(/^#{1,6}\\s*(.+)$/);
                if (heading) { headingKey = releaseHeadingKey(heading[1]); return; }
                const bullet = line.match(/^[*+-]\\s+(.*)$/);
                if (bullet) { addItem(bullet[1]); return; }
                const since = line.match(/Changes since\\s+(\\S+?)\\.?$/i);
                if (since) { result.since = since[1]; return; }
                result.intro.push(line);
            });
            return result;
        }


        // Changelog Center: release notes and CI build history from the public repository.
        function renderReleaseHistory(result) {
            const root=document.getElementById('release-history'); if(!root)return; root.textContent='';
            const add=(tag,cls,value,parent=root)=>{const n=document.createElement(tag);if(cls)n.className=cls;if(value!=null)n.textContent=String(value);parent.appendChild(n);return n;};
            if(!result||!result.success){add('p','text-[10px] text-orange-300',result?.error||'Riwayat build tidak dapat dimuat.');return;}
            const releases=Array.isArray(result.releases)?result.releases:[], builds=Array.isArray(result.builds)?result.builds:[];
            add('p','text-[10px] text-slate-400',releases.length+' release · '+builds.length+' build CI tercatat');
            if(result.builds_error)add('p','text-[10px] text-orange-300','Riwayat build CI: '+result.builds_error);
            add('h4','text-[11px] font-bold text-cyan-300 mt-3','📦 Semua Release & Perubahan');
            if(!releases.length)add('p','text-[10px] text-slate-500','Belum ada release.');
            releases.forEach(info=>{
                const card=add('details','rounded-lg border border-slate-800 bg-slate-950/60 p-2 mb-2');
                const summary=add('summary','cursor-pointer flex flex-wrap justify-between gap-2');
                add('span','text-[11px] font-bold text-slate-200',info.name||info.tag_name||'Release',summary);
                add('span','text-[9px] text-cyan-300',(info.prerelease?'BETA':'STABLE')+' · '+(info.tag_name||''),summary);
                add('div','text-[9px] text-slate-500 mt-1',formatReleaseDate(info.published_at),card);
                const parsed=parseReleaseNotes(info.body||'');
                if(parsed.total){RELEASE_GROUPS.forEach(group=>{const items=parsed.groups[group.key]||[];if(!items.length)return;add('div','text-[10px] font-bold mt-2 '+group.cls,group.icon+' '+group.title+' · '+items.length,card);const ul=add('ul','list-disc pl-4 text-[10px] text-slate-300 space-y-1 mt-1','',card);items.forEach(item=>add('li','',item.text+(item.ref?' '+item.ref:''),ul));});}
                else add('p','text-[10px] text-slate-400 mt-2',String(info.body||'Rilis ini tidak mencantumkan rincian perubahan.').trim(),card);
                if(info.assets?.length)add('div','text-[9px] text-slate-500 mt-2','Artifact: '+info.assets.map(a=>a.name).join(' · '),card);
                if(info.html_url){const a=add('a','text-[10px] text-cyan-400 underline mt-2','Buka release di GitHub ↗',card);a.href=info.html_url;a.target='_blank';a.rel='noopener noreferrer';a.addEventListener('click',e=>{if(typeof openExternalLink==='function'&&!openExternalLink(a.href))e.preventDefault();});}
            });
            add('h4','text-[11px] font-bold text-cyan-300 mt-4','🧪 Riwayat Build CI');
            if(!builds.length)add('p','text-[10px] text-slate-500','Belum ada build CI yang ditemukan.');
            builds.forEach(build=>{const row=add('div','rounded-lg border border-slate-800 bg-slate-950/50 p-2 mb-1');add('div','text-[10px] font-semibold text-slate-200',(build.display_title||build.name||'Build')+' · #'+(build.run_number||'?'),row);add('div','text-[9px] text-slate-400 mt-1',(build.conclusion||build.status||'UNKNOWN').toUpperCase()+' · '+formatReleaseDate(build.created_at)+' · '+(build.event||'workflow'),row);if(build.html_url){const a=add('a','text-[9px] text-cyan-400 underline','Lihat log build ↗',row);a.href=build.html_url;a.target='_blank';a.rel='noopener noreferrer';a.addEventListener('click',e=>{if(typeof openExternalLink==='function'&&!openExternalLink(a.href))e.preventDefault();});}});
            if(result.actions_url){const a=add('a','inline-block text-[10px] text-cyan-400 underline mt-2','Buka seluruh GitHub Actions ↗');a.href=result.actions_url;a.target='_blank';a.rel='noopener noreferrer';a.addEventListener('click',e=>{if(typeof openExternalLink==='function'&&!openExternalLink(a.href))e.preventDefault();});}
        }
        window.renderReleaseHistoryFromAndroid=renderReleaseHistory;
        async function loadReleaseHistory(){
            const root=document.getElementById('release-history');if(root)root.textContent='Memuat riwayat release dan build…';
            try{if(window.AndroidBridge&&typeof window.AndroidBridge.getReleaseHistory==='function'){window.AndroidBridge.getReleaseHistory();return;}
                const api=window.pywebview&&window.pywebview.api;if(!api||typeof api.get_release_history!=='function')throw new Error('Bridge riwayat build belum tersedia.');
                renderReleaseHistory(await api.get_release_history());
            }catch(e){renderReleaseHistory({success:false,error:e?.message||String(e)});}
        }

        function openExternalLink(url) {
            // Tautan harus dibuka di peramban sistem, bukan menggantikan isi jendela aplikasi.
            try {
                if (window.AndroidBridge && typeof window.AndroidBridge.openUrl === 'function') { window.AndroidBridge.openUrl(url); return false; }
                if (window.pywebview && window.pywebview.api && typeof window.pywebview.api.open_url === 'function') { window.pywebview.api.open_url(url); return false; }
            } catch (error) { console.error('Gagal membuka tautan:', error); }
            return true;
        }

        function rnEl(tag, className, text) {
            const node = document.createElement(tag);
            if (className) node.className = className;
            if (text !== undefined && text !== null) node.textContent = text;
            return node;
        }

        function formatReleaseDate(iso) {
            if (!iso) return '';
            try {
                return formatWibDateTime(new Date(iso));
            } catch (error) { return ''; }
        }

        // Semua teks dari rilis dimasukkan lewat textContent (bukan innerHTML) agar aman dari injeksi HTML.
        function renderReleaseNotes(containerId, info) {
            const box = document.getElementById(containerId);
            if (!box) return;
            box.textContent = '';
            if (!info || !(info.tag_name || info.name)) { box.classList.add('hidden'); return; }
            box.classList.remove('hidden');
            const parsed = parseReleaseNotes(info.body);

            const wrap = rnEl('div', 'rounded-lg border border-slate-800 bg-slate-950/60 p-2 space-y-2');
            wrap.appendChild(rnEl('div', 'text-[11px] font-bold text-cyan-300', '📋 Catatan Rilis ' + (info.name || info.tag_name)));
            const meta = [];
            if (info.channel) meta.push(info.channel === 'beta' ? 'Beta' : 'Stable');
            const when = formatReleaseDate(info.published_at);
            if (when) meta.push(when);
            if (parsed.since) meta.push('perubahan sejak ' + parsed.since);
            if (meta.length) wrap.appendChild(rnEl('div', 'text-[10px] text-slate-500', meta.join(' · ')));

            if (parsed.total === 0) {
                const intro = parsed.intro.filter(line => !/^automated\\b/i.test(line)).join(' ').trim();
                wrap.appendChild(rnEl('div', 'text-[10px] text-slate-400', intro ? intro.slice(0, 400) : 'Rilis ini tidak mencantumkan rincian perubahan.'));
            } else {
                let shown = 0;
                RELEASE_GROUPS.forEach(group => {
                    const items = parsed.groups[group.key];
                    if (!items.length) return;
                    const section = rnEl('div', 'space-y-1');
                    section.appendChild(rnEl('div', 'text-[10px] font-bold uppercase tracking-wider ' + group.cls, group.icon + ' ' + group.title + ' · ' + items.length));
                    const list = rnEl('ul', 'list-disc pl-4 space-y-0.5 text-[10px] text-slate-300');
                    items.forEach(item => {
                        if (shown >= 60) return;
                        shown++;
                        const li = rnEl('li', '', item.text);
                        if (item.ref) li.appendChild(rnEl('span', 'text-slate-500', ' ' + item.ref));
                        list.appendChild(li);
                    });
                    section.appendChild(list);
                    wrap.appendChild(section);
                });
                if (parsed.total > shown) wrap.appendChild(rnEl('div', 'text-[10px] text-slate-500', '…dan ' + (parsed.total - shown) + ' perubahan lainnya.'));
            }

            const link = info.html_url || parsed.changelogUrl;
            if (link) {
                const button = rnEl('button', 'w-full bg-slate-800 hover:bg-slate-700 text-slate-200 text-[10px] font-semibold px-3 py-1.5 rounded-lg', 'Lihat selengkapnya di GitHub');
                button.onclick = () => { openExternalLink(link); };
                wrap.appendChild(button);
            }
            box.appendChild(wrap);
        }

        // ===== Modal update: Download / Lewati versi ini / Jangan tampilkan lagi =====
        // Pemeriksaan otomatis HANYA menampilkan modal (tidak pernah mengunduh sendiri).
        // Pemeriksaan manual dari Pengaturan selalu membuka modal ini, mengabaikan "lewati/sembunyikan".
        const UM_STATES = ['checking', 'available', 'downloading', 'none', 'error'];
        let umInfo = null;
        let umChecking = false;
        let umDownloading = false;
        let umRetryAction = 'check';
        let umAutoShownTag = null;

        function formatBytes(bytes) {
            if (!Number.isFinite(bytes) || bytes < 0) return '—';
            if (bytes < 1024) return bytes + ' B';
            const units = ['KB', 'MB', 'GB', 'TB'];
            let value = bytes / 1024, unit = 0;
            while (value >= 1024 && unit < units.length - 1) { value /= 1024; unit++; }
            return value.toFixed(1) + ' ' + units[unit];
        }

        function formatEta(seconds) {
            if (!Number.isFinite(seconds) || seconds < 0) return 'menghitung…';
            const s = Math.ceil(seconds);
            if (s < 60) return s + ' dtk';
            return Math.floor(s / 60) + ' m ' + (s % 60) + ' dtk';
        }

        // "1.1-dev.8" -> "1.1": menyembunyikan satu seri beta berarti update beta 1.1 berikutnya (dev.9, dev.10, ...) ikut
        // hilang. Rilis stabil 1.1 TIDAK ikut tersembunyi.
        function updateSeries(tag) {
            const match = String(tag || '').match(/^v?(\\d+)\\.(\\d+)/);
            return match ? match[1] + '.' + match[2] : String(tag || '');
        }

        // Tag prarilis/beta: "1.1-dev.8", "2.0-beta.1", "1.2-rc.1". Rilis stabil ("1.1", "2.0.3") bukan prarilis.
        function isPrereleaseTag(tag) {
            return /[-.](dev|alpha|beta|rc|pre)/i.test(String(tag || ''));
        }

        function getHiddenUpdateSeries() {
            try {
                const list = JSON.parse(safeStorage.getItem('update_hidden_series') || '[]');
                return Array.isArray(list) ? list.map(String) : [];
            } catch (error) { return []; }
        }

        function getSkippedUpdateTag() { return safeStorage.getItem('update_skipped_tag') || ''; }

        // Aturan tampil pada pemeriksaan OTOMATIS (pemeriksaan manual tidak memakai aturan ini).
        function shouldAutoShowUpdate(info) {
            if (!info || !info.tag_name) return false;
            if (info.tag_name === getSkippedUpdateTag()) return false;
            // "Jangan tampilkan lagi" hanya menyembunyikan update BETA dari seri itu; rilis stabil tetap muncul.
            if (isPrereleaseTag(info.tag_name) && getHiddenUpdateSeries().includes(updateSeries(info.tag_name))) return false;
            return true;
        }

        function setUpdateModalState(state, title, subtitle, icon) {
            UM_STATES.forEach(name => {
                const el = document.getElementById('um-' + name);
                if (el) el.classList.toggle('hidden', name !== state);
            });
            const titleEl = document.getElementById('um-title');
            if (titleEl && title) titleEl.innerText = title;
            const subEl = document.getElementById('um-subtitle');
            if (subEl) subEl.innerText = subtitle || '';
            const iconEl = document.getElementById('um-icon');
            if (iconEl && icon) iconEl.innerText = icon;
        }

        function openUpdateModal() { openModal('updateModal', 'updateBox'); }

        function closeUpdateModal() {
            if (umDownloading) return;   // unduhan berjalan: modal tidak boleh ditutup
            closeModal('updateModal', 'updateBox');
        }

        function showUpdateAvailable(info) {
            umInfo = info;
            document.getElementById('um-current').innerText = info.current_version || '-';
            document.getElementById('um-latest').innerText = info.name || info.tag_name;
            document.getElementById('um-size').innerText = info.asset_size > 0 ? formatBytes(info.asset_size) : '—';
            document.getElementById('um-channel').innerText = info.channel === 'beta' ? 'Beta' : 'Stable';
            // "Jangan tampilkan lagi" hanya tersedia untuk update beta; rilis stabil selalu diberitahukan.
            const canHide = isPrereleaseTag(info.tag_name);
            const hideButton = document.getElementById('um-btn-hide');
            const skipButton = document.getElementById('um-btn-skip');
            const hint = document.getElementById('um-hide-hint');
            if (hideButton) hideButton.classList.toggle('hidden', !canHide);
            if (skipButton) skipButton.classList.toggle('col-span-2', !canHide);
            if (hint) {
                hint.classList.toggle('hidden', !canHide);
                hint.innerText = canHide
                    ? '“Jangan tampilkan lagi” menyembunyikan update beta seri ' + updateSeries(info.tag_name) +
                      ' berikutnya. Rilis stabil tetap diberitahukan, dan Anda bisa memeriksa manual lewat Pengaturan.'
                    : '';
            }
            const notes = document.getElementById('um-notes');
            if (notes) { try { renderReleaseNotes('um-notes', info); } catch (error) { notes.classList.add('hidden'); } }
            const when = formatReleaseDate(info.published_at);
            setUpdateModalState('available', 'Update tersedia', when ? 'Dirilis ' + when : 'Versi baru siap diunduh', '🚀');
        }

        function showUpdateNone(result) {
            const channel = result && result.channel === 'beta' ? 'Beta' : 'Stable';
            const current = (result && result.current_version) || '';
            const text = (result && result.message) || 'Aplikasi sudah menggunakan versi terbaru.';
            document.getElementById('um-none-text').innerText =
                'Tidak ada update. ' + text + (current ? ' Versi terpasang: ' + current + '.' : '');
            setUpdateModalState('none', 'Tidak ada update', 'Kanal ' + (currentUpdateChannel() === 'beta' ? 'Beta' : channel), '✅');
        }

        function showUpdateError(message, action) {
            umRetryAction = action || 'check';
            document.getElementById('um-error-text').innerText = message;
            setUpdateModalState('error', 'Pembaruan gagal', '', '⚠️');
            openUpdateModal();
        }

        function retryUpdateAction() {
            if (umRetryAction === 'download' && umInfo) startUpdateDownload();
            else runUpdateCheck(true);
        }

        async function runUpdateCheck(manual) {
            if (umChecking || umDownloading) return;
            umChecking = true;
            platformSetCheckBusy(true);
            const channel = currentUpdateChannel();
            if (manual) {
                setUpdateModalState('checking', 'Memeriksa update', 'Kanal ' + (channel === 'beta' ? 'Beta' : 'Stable'), '🔎');
                openUpdateModal();
            } else {
                platformSetUpdateStatus('Memeriksa update di GitHub…');
            }
            let result;
            try {
                result = await platformCheckUpdate(channel);
            } catch (error) {
                result = { update_available: false, error: 'Gagal memeriksa update: ' + ((error && error.message) || error) };
            } finally {
                umChecking = false;
                platformSetCheckBusy(false);
            }
            result = result || { update_available: false, error: 'Tidak ada respons dari pemeriksa update.' };
            platformRenderNotes(result);

            if (result.error) {
                platformSetUpdateStatus(result.error, true);
                platformSetUpdateDetails(result.error);
                if (manual) showUpdateError(result.error, 'check');
                return;
            }
            umInfo = result;
            if (result.update_available) {
                const label = (result.name || result.tag_name) + ' (' + (result.channel === 'beta' ? 'Beta' : 'Stable') + ')';
                platformSetUpdateStatus('Update tersedia: ' + label + '.');
                platformSetUpdateDetails('Tersedia ' + label + '. ' + (result.published_at ? 'Dirilis ' + formatReleaseDate(result.published_at) : ''));
                if (manual) { showUpdateAvailable(result); return; }
                if (!shouldAutoShowUpdate(result)) {
                    platformSetUpdateStatus('Update ' + label + ' tersedia, tetapi disembunyikan. Tekan Periksa Update untuk melihatnya.');
                    return;
                }
                if (umAutoShownTag === result.tag_name) return;   // sudah ditampilkan pada sesi ini
                umAutoShownTag = result.tag_name;
                showUpdateAvailable(result);
                openUpdateModal();
            } else {
                const message = result.message || 'Aplikasi sudah menggunakan versi terbaru untuk kanal ini.';
                platformSetUpdateStatus(message);
                platformSetUpdateDetails(message);
                if (manual) showUpdateNone(result);
            }
        }

        function skipUpdateVersion() {
            if (!umInfo) return;
            safeStorage.setItem('update_skipped_tag', umInfo.tag_name);
            const message = 'Versi ' + umInfo.tag_name + ' dilewati. Update berikutnya tetap akan diberitahukan.';
            closeUpdateModal();
            platformSetUpdateStatus(message);
            if (typeof showConnectionNotice === 'function') showConnectionNotice('info', '⏭ ' + message, 6000);
        }

        function hideUpdateSeries() {
            if (!umInfo || !isPrereleaseTag(umInfo.tag_name)) return;   // rilis stabil tidak bisa disembunyikan
            const series = updateSeries(umInfo.tag_name);
            const list = getHiddenUpdateSeries();
            if (!list.includes(series)) list.push(series);
            safeStorage.setItem('update_hidden_series', JSON.stringify(list));
            const message = 'Update beta seri ' + series + ' disembunyikan. Rilis stabil tetap diberitahukan; periksa manual di Pengaturan untuk melihat beta lagi.';
            closeUpdateModal();
            platformSetUpdateStatus(message);
            if (typeof showConnectionNotice === 'function') showConnectionNotice('info', '🚫 ' + message, 7000);
        }

        function resetUpdatePreferences() {
            safeStorage.removeItem('update_skipped_tag');
            safeStorage.removeItem('update_hidden_series');
            umAutoShownTag = null;
            platformSetUpdateStatus('Pilihan lewati/sembunyikan update telah direset.');
        }

        function applyUpdateProgress(p) {
            const downloaded = Number(p.downloaded) || 0;
            const total = Number(p.total) > 0 ? Number(p.total) : ((umInfo && umInfo.asset_size) || 0);
            const percent = total > 0 ? Math.min(100, Math.max(0, downloaded * 100 / total)) : Math.min(100, Math.max(0, Number(p.percent) || 0));
            document.getElementById('um-dl-status').innerText = p.status || 'Mengunduh update…';
            document.getElementById('um-dl-percent').innerText = total > 0 || p.percent > 0 ? Math.floor(percent) + '%' : formatBytes(downloaded);
            document.getElementById('um-dl-bar').style.width = percent + '%';
            document.getElementById('um-dl-size').innerText = formatBytes(downloaded) + ' / ' + (total > 0 ? formatBytes(total) : '?');
            document.getElementById('um-dl-speed').innerText = formatBytes(Number(p.speed_bps) || 0) + '/dtk';
            document.getElementById('um-dl-eta').innerText = total > 0 && p.eta_seconds !== null && p.eta_seconds !== undefined ? formatEta(Number(p.eta_seconds)) : 'menghitung…';
        }

        async function startUpdateDownload() {
            if (!umInfo || umDownloading) return;
            umDownloading = true;
            const info = umInfo;
            document.getElementById('um-dl-version').innerText = info.name || info.tag_name;
            document.getElementById('um-dl-close').classList.add('hidden');
            document.getElementById('um-dl-note').innerText = 'Jangan tutup aplikasi selama unduhan berlangsung.';
            setUpdateModalState('downloading', 'Mengunduh update', info.name || info.tag_name, '⬇️');
            applyUpdateProgress({ downloaded: 0, total: info.asset_size || 0, percent: 0, speed_bps: 0, eta_seconds: null, status: 'Menghubungkan ke server…' });
            try {
                const message = await platformDownloadUpdate(info, currentUpdateChannel(), applyUpdateProgress);
                applyUpdateProgress({ downloaded: info.asset_size || 1, total: info.asset_size || 1, percent: 100, speed_bps: 0, eta_seconds: 0, status: message || 'Unduhan selesai.' });
                document.getElementById('um-dl-note').innerText = message || 'Unduhan selesai.';
                umDownloading = false;
                document.getElementById('um-dl-close').classList.remove('hidden');
            } catch (error) {
                umDownloading = false;
                showUpdateError(((error && error.message) || String(error)), 'download');
            }
        }

        function scheduleAutoUpdateChecks() {
            // Hanya memeriksa (dan menampilkan modal bila ada update); tidak pernah mengunduh otomatis.
            whenSplashDone(() => {
                setTimeout(() => { if (autoUpdateEnabled()) runUpdateCheck(false); }, 1800);
                setInterval(() => { if (autoUpdateEnabled()) runUpdateCheck(false); }, 6 * 60 * 60 * 1000);
            });
        }

        // ----- Adaptor desktop (pywebview) untuk modal update -----
        function currentUpdateChannel() {
            const select = document.getElementById('setting-update-channel');
            return select && select.value === 'beta' ? 'beta' : 'stable';
        }

        function autoUpdateEnabled() {
            const box = document.getElementById('setting-auto-update-check');
            return !!(box && box.checked);
        }

        function setUpdateStatus(message, isError = false) {
            const el = document.getElementById('update-status');
            if (!el) return;
            el.innerText = message;
            el.className = 'text-[10px] ' + (isError ? 'text-orange-300' : 'text-slate-400');
        }

        function platformSetUpdateStatus(message, isError) { setUpdateStatus(message, !!isError); }

        function platformSetUpdateDetails(message) {
            const el = document.getElementById('about-update-details');
            if (el) el.innerText = message;
        }

        function platformRenderNotes(result) {
            renderReleaseNotes('release-notes', result && !result.error ? result : null);
        }

        function platformSetCheckBusy(busy) {
            const btn = document.getElementById('btn-check-update');
            if (btn) { btn.disabled = !!busy; btn.innerText = busy ? 'Memeriksa…' : '🔎 Periksa Update'; }
        }

        async function platformCheckUpdate(channel) {
            if (!window.pywebview || !window.pywebview.api || typeof window.pywebview.api.check_for_updates !== 'function') {
                return { update_available: false, error: 'API updater belum siap. Coba lagi beberapa detik lagi.' };
            }
            return await window.pywebview.api.check_for_updates(channel);
        }

        async function platformDownloadUpdate(info, channel, onProgress) {
            if (!window.pywebview || !window.pywebview.api || typeof window.pywebview.api.install_update !== 'function') {
                throw new Error('API updater belum siap. Coba lagi beberapa detik lagi.');
            }
            const timer = setInterval(async () => {
                try { onProgress(await window.pywebview.api.get_update_progress()); } catch (error) { /* abaikan */ }
            }, 500);
            try {
                const result = await window.pywebview.api.install_update(info.tag_name, channel);
                if (!result || !result.success) throw new Error((result && result.error) || 'Pemasangan update gagal.');
                return 'Update terpasang. Aplikasi akan dimulai ulang…';
            } finally {
                clearInterval(timer);
            }
        }

        // ----- Jalankan saat Windows dimulai (hanya EXE hasil instalasi) -----
        let startupBusy = false;          // true saat pengguna sedang mengubah pengaturan (jangan ditimpa polling)
        let startupLastEnabled = null;    // status terakhir yang diketahui, untuk mendeteksi perubahan dari Task Manager

        async function loadStartupSetting(options) {
            const external = !!(options && options.external);
            try {
                if (!window.pywebview || !window.pywebview.api || typeof window.pywebview.api.get_startup_status !== 'function') return;
                const status = await window.pywebview.api.get_startup_status();
                const row = document.getElementById('startup-setting');
                if (!row || !status || !status.supported) return;
                const enabled = !!status.enabled;
                const changedElsewhere = external && startupLastEnabled !== null && startupLastEnabled !== enabled;
                document.getElementById('setting-startup').checked = enabled;
                startupLastEnabled = enabled;
                const note = document.getElementById('startup-status');
                if (changedElsewhere) {
                    note.innerText = (enabled ? 'Diaktifkan' : 'Dinonaktifkan') + ' lewat Task Manager: pengaturan ini ikut diperbarui.';
                    note.className = 'text-[10px] text-cyan-300 mt-1';
                } else if (!external) {
                    note.innerText = 'Tampil di Task Manager > Aplikasi startup (Aktif/Nonaktif); perubahan di sana ikut tersinkron.';
                    note.className = 'text-[10px] text-slate-500 mt-1';
                }
                row.classList.remove('hidden');
                if (typeof resizeSettingsContent === 'function') resizeSettingsContent(activeSettingsTab, false);
            } catch (error) {
                console.error('Gagal membaca pengaturan startup:', error);
            }
        }

        // Status sebenarnya ada di registry (dibaca juga oleh Task Manager). Baca ulang saat jendela aktif kembali
        // dan selama dialog Pengaturan terbuka, supaya perubahan dari Task Manager langsung tercermin di sini.
        function refreshStartupSetting() {
            if (startupBusy) return;
            const row = document.getElementById('startup-setting');
            if (!row || row.classList.contains('hidden')) return;   // belum dimuat / tidak didukung (portable)
            loadStartupSetting({ external: true });
        }
        window.addEventListener('focus', refreshStartupSetting);
        document.addEventListener('visibilitychange', () => { if (!document.hidden) refreshStartupSetting(); });
        setInterval(() => {
            const modal = document.getElementById('settingsModal');
            if (modal && !modal.classList.contains('pointer-events-none') && !document.hidden) refreshStartupSetting();
        }, 3000);

        async function changeStartup(enabled) {
            const box = document.getElementById('setting-startup');
            const note = document.getElementById('startup-status');
            startupBusy = true;
            try {
                const result = await window.pywebview.api.set_startup(!!enabled);
                if (!result || !result.success) throw new Error((result && result.error) || 'Gagal mengubah pengaturan.');
                startupLastEnabled = !!result.enabled;
                box.checked = !!result.enabled;
                note.innerText = result.enabled
                    ? 'Aplikasi akan berjalan otomatis saat Windows dimulai (Task Manager: Aktif).'
                    : 'Aplikasi tidak berjalan otomatis saat Windows dimulai (Task Manager: Nonaktif).';
                note.className = 'text-[10px] text-emerald-400 mt-1';
            } catch (error) {
                box.checked = !enabled;
                note.innerText = 'Gagal: ' + ((error && error.message) || error);
                note.className = 'text-[10px] text-orange-400 mt-1';
            } finally {
                startupBusy = false;
            }
        }


        function saveUpdatePreferences() {
            safeStorage.setItem('update_channel', document.getElementById('setting-update-channel').value);
            safeStorage.setItem('auto_update_check', String(document.getElementById('setting-auto-update-check').checked));
        }

        function openExternalUrl(url) {
            if (window.pywebview && window.pywebview.api && typeof window.pywebview.api.open_url === 'function') {
                window.pywebview.api.open_url(url);
            } else {
                window.open(url, '_blank');
            }
        }

        function savePopupPreferences() {
            safeStorage.setItem('suppress_tower_popup', String(document.getElementById('suppress-tower-popup').checked));
            safeStorage.setItem('suppress_internet_popup', String(document.getElementById('suppress-internet-popup').checked));
        }

        function resetPopupPreferences() {
            safeStorage.removeItem('suppress_tower_popup');
            safeStorage.removeItem('suppress_internet_popup');
            document.getElementById('suppress-tower-popup').checked = false;
            document.getElementById('suppress-internet-popup').checked = false;
        }

        function shouldShowIssuePopup(kind) {
            // Default: SELALU tampil. Disembunyikan hanya jika pengguna mencentang
            // "Jangan tampilkan pop-up ini lagi" (atau opsi yang sama di Pengaturan).
            const key = kind === 'tower' ? 'suppress_tower_popup' : 'suppress_internet_popup';
            return safeStorage.getItem(key) !== 'true';
        }

        let activeIssuePopupKind = null;

        // ===== Deskripsi gangguan & perkiraan penyebab =====
        // Aplikasi tidak bisa mengetahui penyebab pastinya. Perkiraan dibuat dari pola
        // sinyal sebelum gangguan (melemah bertahap vs putus mendadak) dan dari ping
        // ke Cloudflare, lalu ditampilkan sebagai "kemungkinan", bukan diagnosis.
        const TOWER_CAUSES = {
            weather: { icon: '🌧️', title: 'Cuaca ekstrem', desc: 'Hujan lebat, badai, atau petir meredam sinyal dan bisa mengganggu perangkat tower.' },
            overheat: { icon: '🌡️', title: 'Pemancar overheat', desc: 'Perangkat pemancar (BTS) terlalu panas, misalnya pendingin gagal, lalu menurunkan daya atau mati sementara.' },
            power: { icon: '⚡', title: 'Listrik atau baterai tower bermasalah', desc: 'Pemadaman listrik di lokasi tower dan baterai cadangan sudah habis.' },
            backhaul: { icon: '🔌', title: 'Kabel backhaul putus', desc: 'Jalur kabel atau fiber dari tower ke jaringan operator terputus, misalnya karena galian, pohon tumbang, atau kabel rusak.' },
            maintenance: { icon: '🛠️', title: 'Pemeliharaan atau upgrade tower', desc: 'Operator sedang maintenance atau upgrade jaringan. Biasanya sementara dan sering dilakukan dini hari.' },
            congestion: { icon: '👥', title: 'Tower terlalu padat', desc: 'Terlalu banyak pengguna di satu sel sehingga router sulit mempertahankan koneksi.' },
            handover: { icon: '🔁', title: 'Perpindahan atau perubahan sel', desc: 'Router berpindah ke sel lain atau operator mengubah konfigurasi sel sehingga koneksi sempat hilang.' },
            local: { icon: '📡', title: 'Masalah di sisi router atau antena', desc: 'Posisi router kurang baik, kabel atau konektor antena longgar, atau router perlu di-restart.' }
        };
        const INTERNET_CAUSES = {
            testserver: { icon: '🧪', title: 'Server uji tidak terjangkau (alarm palsu)', desc: 'Aplikasi menguji lewat 1.1.1.1. Jika situs lain masih bisa dibuka, internet sebenarnya normal.' },
            quota: { icon: '📶', title: 'Indikasi Diblokir', desc: 'Router masih tersambung ke tower, tetapi operator memblokir data. Silahkan kontak CS' },
            dns: { icon: '🌐', title: 'Gangguan DNS operator', desc: 'Nama situs gagal diterjemahkan ke alamat sehingga internet terasa mati padahal sinyal ada.' },
            upstream: { icon: '🔌', title: 'Jalur internet operator terganggu', desc: 'Gangguan di backbone atau gateway operator di luar tower, misalnya kabel atau perangkat jaringan inti.' },
            apn: { icon: '⚙️', title: 'Pengaturan APN atau profil data bermasalah', desc: 'Biasanya muncul setelah pengaturan router diubah atau di-reset.' },
            congestion: { icon: '👥', title: 'Jaringan padat atau sinyal lemah', desc: 'Banyak paket data hilang sehingga tes gagal meskipun tower tersambung.' }
        };
        const ISSUE_TIPS = {
            tower: [
                'Tunggu 3-5 menit; banyak gangguan tower pulih sendiri.',
                'Cek apakah HP lain di lokasi yang sama juga kehilangan sinyal.',
                'Restart router: cabut listrik 30 detik lalu nyalakan lagi.',
                'Pindahkan router atau antena ke dekat jendela atau tempat yang lebih tinggi.',
                'Jika lebih dari 30 menit, hubungi CS dan tanyakan gangguan di area Anda.'
            ],
            internet: [
                'Cek sisa masa aktif paket IRA.',
                'Coba buka situs lain; jika bisa, kemungkinan hanya server uji yang bermasalah.',
                'Restart router: cabut listrik 30 detik lalu nyalakan lagi.',
                'Jika berlangsung lama, hubungi CS.'
            ]
        };
        const signalHistory = [];

        // PR A monitoring: persistent signal samples, configurable alerts and daily uptime accounting.
        const SIGNAL_HISTORY_KEY='ira_signal_history_v1',SIGNAL_HISTORY_LIMIT=15000;
        let historyFileLoaded=false,historyFileSaveTimer=null,historyFileSaveQueue=Promise.resolve(),historyFileLoadRetryTimer=null;
        let historyFileSavePending=false;
        function readSignalHistory(){try{const v=JSON.parse(safeStorage.getItem(SIGNAL_HISTORY_KEY)||'[]');return Array.isArray(v)?v:[];}catch(_){return[];}}
        function readSmartSignalSettings(){try{return JSON.parse(safeStorage.getItem('ira_smart_signal_settings_v1')||'{}')||{};}catch(_){return{};}}
        function currentHistoryFilePayload(){let daily=[];try{daily=JSON.parse(safeStorage.getItem('ira_daily_uptime_history_v1')||'[]');if(!Array.isArray(daily))daily=[];}catch(_){}return {version:1,signal_history:persistedSignalHistory.slice(-SIGNAL_HISTORY_LIMIT),quality_score_history:persistedQualityScoreHistory.slice(-QUALITY_SCORE_HISTORY_LIMIT),smart_signal_settings:readSmartSignalSettings(),daily_uptime_history:daily.slice(0,14)};}
        const historyPersistenceDebug={last_save_at:null,last_save_ok:null,last_save_error:null,save_attempts:0};
        let historyFileDirty=false,historyFileRetryTimer=0;
        function markHistoryFileSave(ok,error){historyPersistenceDebug.last_save_at=new Date().toISOString();historyPersistenceDebug.last_save_ok=!!ok;historyPersistenceDebug.last_save_error=error?String(error).slice(0,500):null;if(!ok)console.warn('Gagal menyimpan history.json:',error||'save returned false');}
        function persistHistoryFile(immediate=false){
            // Never write a partial startup snapshot. Remember the dirty state and flush
            // immediately after the durable file has been read and merged.
            historyFileDirty=true;
            if(!historyFileLoaded){
                if(window.__iraReportStartup)window.__iraReportStartup('history_file_save_deferred',
                    'reason=file_not_loaded; immediate='+!!immediate);
                return;
            }
            clearTimeout(historyFileSaveTimer);
            const save=()=>{
                historyFileSavePending=false;
                const snapshot=currentHistoryFilePayload();
                const payload=JSON.stringify(snapshot);
                historyPersistenceDebug.save_attempts++;
                const attempt=historyPersistenceDebug.save_attempts;
                const counts='signal_records='+snapshot.signal_history.length+
                    '; quality_records='+snapshot.quality_score_history.length+
                    '; daily_records='+snapshot.daily_uptime_history.length+
                    '; payload_bytes='+new Blob([payload]).size;
                if(window.__iraReportStartup)window.__iraReportStartup('history_file_write_started',
                    'attempt='+attempt+'; '+counts);
                const write=async()=>{
                    if(!window.pywebview?.api?.save_history_json)
                        throw new Error('Desktop pywebview history bridge tidak tersedia');
                    const result=await window.pywebview.api.save_history_json(payload);
                    if(!result?.success)throw new Error(result?.error||'Backend tidak mengonfirmasi penyimpanan history.json');
                    if(result.verified!==true)
                        throw new Error('Backend belum memberikan konfirmasi verifikasi baca-ulang history.json');
                    historyFileDirty=false;
                    markHistoryFileSave(true,null);
                    if(window.__iraReportStartup)window.__iraReportStartup('history_file_write_verified',
                        'attempt='+attempt+'; '+counts+
                        '; file_path='+(result.file_path||'unknown')+
                        '; file_bytes='+(result.size_bytes??'unknown')+
                        '; modified_at='+(result.modified_at||'unknown')+
                        '; quality_file_records='+(result.quality_records??'unknown'));
                    if(historyFileRetryTimer){clearTimeout(historyFileRetryTimer);historyFileRetryTimer=0;}
                };
                // Serialize writes so an older async save can never overwrite a newer snapshot.
                historyFileSaveQueue=historyFileSaveQueue.catch(()=>{}).then(write).catch(error=>{
                    historyFileDirty=true;
                    markHistoryFileSave(false,error);
                    if(window.__iraReportStartup)window.__iraReportStartup('history_file_write_failed',
                        'attempt='+attempt+'; '+counts+'; error='+(error?.stack||error?.message||error));
                    if(!historyFileRetryTimer)historyFileRetryTimer=setTimeout(()=>{
                        historyFileRetryTimer=0;
                        if(historyFileLoaded&&historyFileDirty)persistHistoryFile(true);
                    },5000);
                });
            };
            if(immediate)save();
            else{historyFileSavePending=true;historyFileSaveTimer=setTimeout(save,180);}
        }
        // Flush the latest local working state whenever the WebView is backgrounded or exits.
        function flushHistoryFileOnExit(){if(historyFileLoaded)persistHistoryFile(true);}
        document.addEventListener('visibilitychange',()=>{if(document.visibilityState==='hidden')flushHistoryFileOnExit();});
        window.addEventListener('pagehide',flushHistoryFileOnExit);
        window.addEventListener('beforeunload',flushHistoryFileOnExit);
        async function loadPersistentHistoryFile(){let loadPhase='start';try{let stored=null;loadPhase='backend_read';if(window.pywebview?.api?.get_history_json){const result=await window.pywebview.api.get_history_json();if(!result?.success)throw new Error(result?.error||'history.json read failed');stored=result.data??{};}else if(window.AndroidBridge?.getHistoryJson){const raw=window.AndroidBridge.getHistoryJson();stored=raw?JSON.parse(raw):{};}else throw new Error('history bridge unavailable');loadPhase='validate_payload';if(typeof stored==='string')stored=JSON.parse(stored);if(!stored||typeof stored!=='object'||Array.isArray(stored))throw new Error('invalid history.json root');const merge=(file,cache,limit,normalize)=>{const map=new Map();
// Cache first, then file — file wins on the same timestamp key.
[...(Array.isArray(cache)?cache:[]),...(Array.isArray(file)?file:[])].forEach(item=>{
    const v=normalize(item);
    if(!v)return;
    const key=Math.round(Number(v.timestamp));
    if(!Number.isFinite(key)||key<=0)return;
    map.set(key,{...v,timestamp:key});
});
return [...map.values()].sort((a,b)=>a.timestamp-b.timestamp).slice(-limit);};persistedSignalHistory=merge(stored.signal_history,readSignalHistory(),SIGNAL_HISTORY_LIMIT,item=>{let timestamp=Number(item?.timestamp);if(timestamp>0&&timestamp<1e12)timestamp*=1000;timestamp=Math.round(timestamp);if(!(Number.isFinite(timestamp)&&timestamp>0))return null;const rsrp=Number(item?.rsrp);if(!Number.isFinite(rsrp))return null;return {timestamp,rsrp,rssi:item?.rssi!=null&&Number.isFinite(Number(item.rssi))?Number(item.rssi):null,rsrq:item?.rsrq!=null&&Number.isFinite(Number(item.rsrq))?Number(item.rsrq):null,sinr:item?.sinr!=null&&Number.isFinite(Number(item.sinr))?Number(item.sinr):null,pci:item?.pci!=null?String(item.pci).slice(0,40):null};});try{safeStorage.setItem(SIGNAL_HISTORY_KEY,JSON.stringify(persistedSignalHistory));}catch(e){console.warn('Signal history cache penuh; data file tetap dipakai di memori:',e);}loadPhase='restore_optional_caches';if(stored.smart_signal_settings&&typeof stored.smart_signal_settings==='object'){try{safeStorage.setItem('ira_smart_signal_settings_v1',JSON.stringify(stored.smart_signal_settings));}catch(cacheError){if(window.__iraReportStartup)window.__iraReportStartup('history_cache_restore_failed','cache=smart_signal_settings; error='+(cacheError?.stack||cacheError?.message||cacheError));}}if(Array.isArray(stored.daily_uptime_history)){dailyUptimeHistory=stored.daily_uptime_history.filter(item=>item&&/^\\d{4}-\\d{2}-\\d{2}$/.test(String(item.day||''))).slice(-DAILY_UPTIME_DAYS);try{safeStorage.setItem('ira_daily_uptime_history_v1',JSON.stringify(dailyUptimeHistory));}catch(cacheError){if(window.__iraReportStartup)window.__iraReportStartup('history_cache_restore_failed','cache=daily_uptime_history; error='+(cacheError?.stack||cacheError?.message||cacheError));}}// Merge the durable file, the legacy cache, and observations made while the file was loading.
// history.json wins on duplicate timestamps; queued live samples are retained if file loading was delayed.
loadPhase='merge_quality_history';const rawQualityRecords=stored.quality_score_history??stored.network_quality_history??stored.quality_history??[];
const qualityFileRecords=Array.isArray(rawQualityRecords)?rawQualityRecords:
    (typeof rawQualityRecords==='string'?(()=>{try{const parsed=JSON.parse(rawQualityRecords);return Array.isArray(parsed)?parsed:[];}catch(_){return[];}})():[]);
const qualityCacheRecords=readLocalHistory('ira_network_quality_history_v1');
const qualityRecordsByTimestamp=new Map();
const normalizeQualityRecord=item=>{
    if(!item||typeof item!=='object'||Array.isArray(item))return null;
    let timestamp=Number(item.timestamp);
    const score=Number(item.score);
    if(timestamp>0&&timestamp<1e12)timestamp*=1000;
    timestamp=Math.round(timestamp);
    if(!Number.isFinite(timestamp)||timestamp<=0||!Number.isFinite(score))return null;
    return {timestamp,score:Math.max(0,Math.min(100,Math.round(score))),reason:String(item.reason||'history.json')};
};
// Load cache first, pending live samples second, and history.json last so the file is
// authoritative for matching timestamps while every unique file record is retained.
[...qualityCacheRecords,...pendingQualityScoreHistory,...qualityFileRecords].forEach(item=>{
    const normalized=normalizeQualityRecord(item);
    if(normalized)qualityRecordsByTimestamp.set(normalized.timestamp,normalized);
});
persistedQualityScoreHistory=[...qualityRecordsByTimestamp.values()]
    .sort((a,b)=>a.timestamp-b.timestamp).slice(-QUALITY_SCORE_HISTORY_LIMIT);
if(window.__iraReportStartup)window.__iraReportStartup('quality_history_loaded',
    'source=history.json+cache; file_records='+qualityFileRecords.length+
    '; file_key='+String(Array.isArray(stored.quality_score_history)?'quality_score_history':typeof rawQualityRecords)+
    '; cache_records='+qualityCacheRecords.length+
    '; normalized_records='+persistedQualityScoreHistory.length+
    '; pending_live='+pendingQualityScoreHistory.length+
    '; first_timestamp='+(persistedQualityScoreHistory[0]?.timestamp||'none')+
    '; last_timestamp='+(persistedQualityScoreHistory[persistedQualityScoreHistory.length-1]?.timestamp||'none')
);
try{safeStorage.setItem('ira_network_quality_history_v1',JSON.stringify(persistedQualityScoreHistory));}catch(error){console.warn('Quality Score cache:',error);}
loadPhase='mark_loaded';historyFileLoaded=true;
if(window.__iraReportStartup)window.__iraReportStartup('history_file_load_completed','signal_records='+persistedSignalHistory.length+'; quality_records='+persistedQualityScoreHistory.length+'; pending_live='+pendingQualityScoreHistory.length);
if(historyFileLoadRetryTimer){clearTimeout(historyFileLoadRetryTimer);historyFileLoadRetryTimer=null;}
if(pendingQualityScoreHistory.length){pendingQualityScoreHistory.sort((a,b)=>a.timestamp-b.timestamp);pendingQualityScoreHistory.forEach(appendQualityScoreHistory);pendingQualityScoreHistory=[];}
// Flush immediately after the file/cache merge, before chart rendering. A rendering
// exception must never prevent the durable history snapshot from being written.
if(window.__iraReportStartup)window.__iraReportStartup('history_file_save_queued',
    'reason=initial_load_complete; signal_records='+persistedSignalHistory.length+
    '; quality_records='+persistedQualityScoreHistory.length);
persistHistoryFile(true);
 // Keep renderer failures separate from durable file loading. A missing optional
 // renderer must never mark a successfully read history.json as unavailable.
 const renderHistoryStep=(name,renderer)=>{try{renderer();}catch(renderError){
     if(window.__iraReportStartup)window.__iraReportStartup('history_file_render_failed',
         'renderer='+name+'; error='+(renderError?.stack||renderError?.message||renderError));
     console.warn('Gagal merender histori '+name+':',renderError);
 }};
 renderHistoryStep('smart_signal_settings',loadSmartSignalSettings);
 renderHistoryStep('signal',renderSignalHistory);
 if(typeof renderDailyUptimeHistory==='function')renderHistoryStep('daily_uptime',renderDailyUptimeHistory);
 renderHistoryStep('quality',renderNetworkQualityHistory);
 }catch(error){historyFileLoaded=false;if(window.__iraReportStartup)window.__iraReportStartup('history_file_load_failed','phase='+loadPhase+'; error='+(error?.stack||error?.message||error));console.warn('Gagal memuat history.json pada fase '+loadPhase+'; histori lama tidak akan ditimpa:',error);if(!historyFileLoadRetryTimer){historyFileLoadRetryTimer=setTimeout(()=>{historyFileLoadRetryTimer=null;loadPersistentHistoryFile();},30000);}}}
        function saveSignalHistory(v){persistedSignalHistory=v.slice(-SIGNAL_HISTORY_LIMIT);try{safeStorage.setItem(SIGNAL_HISTORY_KEY,JSON.stringify(persistedSignalHistory));}catch(e){console.warn('Signal history cache:',e);}persistHistoryFile();}
        let persistedSignalHistory=readSignalHistory(),smartSignalStreak=0,lastSmartSignalAlertAt=0;
        function saveSmartSignalSettings(){const v={enabled:!!document.getElementById('smart-signal-enabled')?.checked,rsrp:Number(document.getElementById('smart-rsrp-threshold')?.value??-110),rsrq:Number(document.getElementById('smart-rsrq-threshold')?.value??-18),snr:Number(document.getElementById('smart-snr-threshold')?.value??3)};try{safeStorage.setItem('ira_smart_signal_settings_v1',JSON.stringify(v));}catch(_){}persistHistoryFile();}
        function loadSmartSignalSettings(){const v=readSmartSignalSettings();for(const [id,value] of [['smart-signal-enabled',v.enabled??true],['smart-rsrp-threshold',v.rsrp??-110],['smart-rsrq-threshold',v.rsrq??-18],['smart-snr-threshold',v.snr??3]]){const e=document.getElementById(id);if(e)e.type==='checkbox'?e.checked=!!value:e.value=String(value);}}
        function evaluateSmartSignal(s){const enabled=document.getElementById('smart-signal-enabled')?.checked??true;if(!enabled){smartSignalStreak=0;return;}const r=Number(s.rsrp),q=Number(s.rsrq),n=Number(s.sinr),bad=(Number.isFinite(r)&&r<Number(document.getElementById('smart-rsrp-threshold')?.value??-110))||(Number.isFinite(q)&&q<Number(document.getElementById('smart-rsrq-threshold')?.value??-18))||(Number.isFinite(n)&&n<Number(document.getElementById('smart-snr-threshold')?.value??3));smartSignalStreak=bad?smartSignalStreak+1:0;const status=document.getElementById('smart-signal-status');if(status)status.textContent=bad?'Sinyal di bawah ambang ('+smartSignalStreak+'/3 sampel).':'Sinyal berada di atas ambang.';if(smartSignalStreak>=3&&Date.now()-lastSmartSignalAlertAt>=600000){lastSmartSignalAlertAt=Date.now();const details=[];if(Number.isFinite(r)&&r<Number(document.getElementById('smart-rsrp-threshold')?.value??-110))details.push('RSRP '+r+' dBm');if(Number.isFinite(q)&&q<Number(document.getElementById('smart-rsrq-threshold')?.value??-18))details.push('RSRQ '+q+' dB');if(Number.isFinite(n)&&n<Number(document.getElementById('smart-snr-threshold')?.value??3))details.push('SNR '+n+' dB');showConnectionNotice('issue','⚠️ Smart Signal Alert: '+details.join(', ')+'. Terdeteksi selama 3 sampel.');}}
        let signalHistoryCharts = {};
        const CHART_ANIMATION_CYCLE=20000;
        // Shared animation epochs so all charts in a group start/pause/resume together.
        const chartAnimEpoch = { signal: null, quality: null, usage: null };
        function chartAnimPhaseKey(group){
            return group === 'quality' ? 'quality_history_paused_phase'
                : group === 'usage' ? 'usage_history_paused_phase'
                : 'signal_history_paused_phase';
        }
        function storedChartAnimPhase(group){
            const value=Number(safeStorage.getItem(chartAnimPhaseKey(group)));
            return Number.isFinite(value)?((value%CHART_ANIMATION_CYCLE)+CHART_ANIMATION_CYCLE)%CHART_ANIMATION_CYCLE:0;
        }
        function ensureChartAnimEpoch(group){
            if (chartAnimEpoch[group] != null) return chartAnimEpoch[group];
            const stored = storedChartAnimPhase(group);
            chartAnimEpoch[group] = performance.now() - stored;
            return chartAnimEpoch[group];
        }
        function currentChartAnimPhase(group, paused){
            if (paused) return storedChartAnimPhase(group);
            return (performance.now() - ensureChartAnimEpoch(group)) % CHART_ANIMATION_CYCLE;
        }
        function setChartAnimationPhase(group, paused, charts){
            const key = group === 'quality' ? 'quality_history_paused'
                : group === 'usage' ? 'usage_history_paused'
                : 'signal_history_paused';
            const phaseKey = chartAnimPhaseKey(group);
            const list = (Array.isArray(charts) ? charts : [charts]).filter(Boolean);
            let phase;
            if (paused) {
                phase = currentChartAnimPhase(group, false);
            } else {
                phase = storedChartAnimPhase(group);
            }
            safeStorage.setItem(phaseKey, String(phase));
            safeStorage.setItem(key, String(!!paused));
            try {
                window.AndroidBridge?.setChartPreference?.(key, String(!!paused));
                window.AndroidBridge?.setChartPreference?.(phaseKey, String(phase));
            } catch (_) {}
            chartAnimEpoch[group] = performance.now() - phase;
            list.forEach(chart => {
                chart.$signalHistoryStartedAt = chartAnimEpoch[group];
                chart.$usageStartedAt = chartAnimEpoch[group];
            });
            return phase;
        }
        let signalHistoryAnimationPaused = safeStorage.getItem("signal_history_paused")==="true",qualityScoreAnimationPaused=safeStorage.getItem("quality_history_paused")==="true",usageHistoryAnimationPaused=safeStorage.getItem('usage_history_paused')==='true',historyPointerDetailsHidden=safeStorage.getItem("history_pointer_details_hidden")==="true";
        function persistChartAnimationPhases(){
            const groups=[
                ['signal',signalHistoryAnimationPaused],
                ['quality',qualityScoreAnimationPaused],
                ['usage',usageHistoryAnimationPaused]
            ];
            groups.forEach(([group,paused])=>{
                const phase=currentChartAnimPhase(group,paused);
                const key=chartAnimPhaseKey(group);
                safeStorage.setItem(key,String(phase));
                try{window.AndroidBridge?.setChartPreference?.(key,String(phase));}catch(_){}
            });
        }
        // Capture the live phase when the WebView is hidden/closed, not only when Pause/Play is clicked.
        window.addEventListener('pagehide',persistChartAnimationPhases);
        document.addEventListener('visibilitychange',()=>{if(document.visibilityState==='hidden')persistChartAnimationPhases();});
        let historyPointerDetailsBySection=(()=>{try{const migrated=safeStorage.getItem("history_pointer_defaults_v2")==="true",value=JSON.parse(safeStorage.getItem("history_pointer_details_by_section")||"null");if(migrated&&value&&typeof value==="object")return {usage:value.usage===true,quality:value.quality===true,signal:value.signal===true};}catch(_){}const defaults={usage:false,quality:false,signal:false};try{safeStorage.setItem("history_pointer_details_by_section",JSON.stringify(defaults));safeStorage.setItem("history_pointer_defaults_v2","true");}catch(_){}return defaults;})();
        const historyPointerOpacity={usage:historyPointerDetailsBySection.usage?1:0,quality:historyPointerDetailsBySection.quality?1:0,signal:historyPointerDetailsBySection.signal?1:0};
        function formatHistoryPointerDate(sample,fallback='—'){
            const ts=Number(sample?.timestamp);
            if(Number.isFinite(ts)&&ts>0)return new Date(ts).toLocaleString('id-ID',{day:'2-digit',month:'short',year:'numeric',hour:'2-digit',minute:'2-digit',second:'2-digit'});
            const date=String(sample?.date||sample?.month||'').trim();
            return date||String(fallback||'—');
        }
        const signalHistoryTracePlugin={
            id:'signalHistoryTrace',
            afterDatasetsDraw(chart){
                const meta=chart.getDatasetMeta(0),points=(meta?.data||[]).filter(point=>point&&!point.skip);
                if(!points.length)return;
                const reducedMotion=window.matchMedia?.('(prefers-reduced-motion: reduce)')?.matches,now=performance.now();
                const animGroup=chart.$animationGroup==='quality'?'quality':'signal';
                const isPaused=animGroup==='quality'?qualityScoreAnimationPaused:signalHistoryAnimationPaused;
                const phase=isPaused?currentChartAnimPhase(animGroup,true):(reducedMotion?20000:currentChartAnimPhase(animGroup,false));
                chart.$signalHistoryStartedAt=ensureChartAnimEpoch(animGroup);
                let progress=1,alpha=1,visible=true;
                if(!reducedMotion){if(phase<1500){progress=0;alpha=phase/1500;}else if(phase<16500){progress=(phase-1500)/15000;}else if(phase<18000){progress=1;}else if(phase<19500){progress=1;alpha=1-(phase-18000)/1500;}else visible=false;}
                if(visible&&alpha>0){
                    const scaled=progress*Math.max(0,points.length-1),index=Math.min(points.length-1,Math.floor(scaled)),fraction=scaled-index;
                    const p0=points[index].getProps(['x','y','cp2x','cp2y'],true),p1=points[Math.min(index+1,points.length-1)].getProps(['x','y','cp1x','cp1y'],true),t=fraction,u=1-t;
                    const curve=[p0.cp2x,p0.cp2y,p1.cp1x,p1.cp1y].every(Number.isFinite);
                    const x=curve?(u*u*u*p0.x+3*u*u*t*p0.cp2x+3*u*t*t*p1.cp1x+t*t*t*p1.x):(p0.x+(p1.x-p0.x)*t);
                    const y=curve?(u*u*u*p0.y+3*u*u*t*p0.cp2y+3*u*t*t*p1.cp1y+t*t*t*p1.y):(p0.y+(p1.y-p0.y)*t);
                    const color=chart.data.datasets[0]?.borderColor||'#22d3ee',ctx=chart.ctx;
                    ctx.save();ctx.globalAlpha=alpha;ctx.beginPath();ctx.arc(x,y,5,0,Math.PI*2);ctx.fillStyle=color;ctx.shadowColor=color;ctx.shadowBlur=14;ctx.fill();ctx.shadowBlur=0;ctx.beginPath();ctx.arc(x,y,2,0,Math.PI*2);ctx.fillStyle='#fff';ctx.fill();
                    const sampleIndex=Math.min(points.length-1,index+(fraction>=.5?1:0)),dataset=chart.data.datasets[0],metric=dataset.label||'Signal',v0=Number(dataset.data[index]),v1=Number(dataset.data[Math.min(index+1,dataset.data.length-1)]),sampleValue=Number.isFinite(v0)&&Number.isFinite(v1)?Number((v0+(v1-v0)*fraction).toFixed(2)):dataset.data[sampleIndex],timeLabel=String(chart.data.labels[sampleIndex]??'—');
                    const sample=chart.$historySamples?.[sampleIndex],timeLabelFull=formatHistoryPointerDate(sample,timeLabel),valueLabel=metric==='Quality Score'?'Quality Score '+sampleValue+'/100':metric+' '+sampleValue+(metric==='RSRP'||metric==='RSSI'?' dBm':' dB');
                    const pointerOpacity=Number(historyPointerOpacity[chart.$historyPointerGroup||"signal"])||0;if(pointerOpacity>0){ctx.globalAlpha=alpha*pointerOpacity;ctx.font='600 10px system-ui, sans-serif';const width=Math.min(Math.max(150,Math.max(ctx.measureText(timeLabelFull).width,ctx.measureText(valueLabel).width)+16),Math.max(150,(chart.chartArea?.right||chart.width)-(chart.chartArea?.left||0)-4)),height=38;
                    const area=chart.chartArea||{left:0,right:chart.width,top:0,bottom:chart.height};
                    const boxX=Math.max(area.left+2,Math.min(area.right-width-2,x-width/2)),boxY=y-height-13>=area.top?y-height-13:Math.min(area.bottom-height-2,y+13);
                    ctx.fillStyle='rgba(2,6,23,.92)';ctx.strokeStyle=color;ctx.lineWidth=1;ctx.beginPath();ctx.rect(boxX,boxY,width,height);ctx.fill();ctx.stroke();
                    ctx.fillStyle='#cbd5e1';ctx.textAlign='left';ctx.textBaseline='top';ctx.fillText(timeLabelFull,boxX+8,boxY+5);
                    ctx.fillStyle='#fff';ctx.fillText(valueLabel,boxX+8,boxY+19);}ctx.restore();
                }
                if(!(chart.$animationGroup==='quality'?qualityScoreAnimationPaused:signalHistoryAnimationPaused)&&!reducedMotion&&!chart.$signalHistoryFrame){chart.$signalHistoryFrame=requestAnimationFrame(()=>{chart.$signalHistoryFrame=0;const paused=chart.$animationGroup==='quality'?qualityScoreAnimationPaused:signalHistoryAnimationPaused;if(chart.canvas?.isConnected&&!paused)chart.draw();});}
            }
        };
        function createSignalHistoryChart(canvasId, color, metric, unit, animationGroup='signal') {
            const canvas = document.getElementById(canvasId);
            if (!canvas || typeof Chart === 'undefined') return null;
            const chart=new Chart(canvas.getContext('2d'), {
                type: 'line',
                data: { labels: [], datasets: [{ label: metric, data: [], borderColor: color, backgroundColor: color + '22', borderWidth: 2, fill: true, tension: 0.35, cubicInterpolationMode: 'monotone', pointRadius: 0, pointHitRadius: 8 }] },
                plugins: [signalHistoryTracePlugin],
                options: {
                    responsive: true, maintainAspectRatio: false,
                    animation: { duration: 1800, easing: 'easeOutCubic' },
                    interaction: { intersect: false, mode: 'index' },
                    plugins: { legend: { display: false }, tooltip: { callbacks: { title: context => { const sample=chart.$historySamples?.[context[0]?.dataIndex]; return formatHistoryPointerDate(sample,context[0]?.label||''); }, label: context => metric + ': ' + context.parsed.y + ' ' + unit } } },
                    scales: {
                        x: { display: false },
                        y: { grid: { color: 'rgba(100,116,139,.18)' }, ticks: { color: '#94a3b8', font: { size: 9 }, maxTicksLimit: 4 } }
                    }
                }
            });
            chart.$animationGroup=animationGroup;
            chart.$historyPointerGroup=animationGroup==="quality"?"quality":"signal";
            return chart;
        }
        function ensureSignalHistoryCharts() {
            // A partially initialized object containing null references must remain retryable.
            const definitions = {
                rsrp: ['signal-history-chart-rsrp', '#22d3ee', 'RSRP', 'dBm'],
                rssi: ['signal-history-chart-rssi', '#60a5fa', 'RSSI', 'dBm'],
                rsrq: ['signal-history-chart-rsrq', '#fb923c', 'RSRQ', 'dB'],
                snr: ['signal-history-chart-snr', '#34d399', 'SNR', 'dB']
            };
            if (typeof Chart !== 'function') {
                if (window.__iraReportStartup) window.__iraReportStartup('signal_history_chart_deferred',
                    'Chart.js belum siap; pembuatan grafik Signal History ditunda.');
                return false;
            }
            Object.entries(definitions).forEach(([key, args]) => {
                if (!signalHistoryCharts[key]) signalHistoryCharts[key] = createSignalHistoryChart(...args);
            });
            return Object.values(signalHistoryCharts).some(chart => !!chart);
        }
        function updateSignalHistoryChart(chart, items, key) {
            if (!chart) return;
            const source = items.filter(sample => sample[key] !== null && sample[key] !== undefined && sample[key] !== '' && Number.isFinite(Number(sample[key])));
            const stride = Math.max(1, Math.ceil(source.length / 500));
            const visible = source.filter((sample, index) => index % stride === 0);
            if (source.length && visible[visible.length - 1] !== source[source.length - 1]) visible.push(source[source.length - 1]);
            chart.$historySamples=visible;
            chart.data.labels = visible.map(sample => new Date(sample.timestamp).toLocaleTimeString('id-ID', {hour:'2-digit',minute:'2-digit'}));
            chart.data.datasets[0].data = visible.map(sample => Number(sample[key]));
            chart.update();
        }
        function toggleSignalHistoryAnimation() {
            signalHistoryAnimationPaused = !signalHistoryAnimationPaused;
            setChartAnimationPhase('signal', signalHistoryAnimationPaused, Object.values(signalHistoryCharts));
            const button = document.getElementById('signal-history-animation-toggle');
            if (button) button.textContent = signalHistoryAnimationPaused ? 'Play animasi' : 'Pause animasi';
            Object.values(signalHistoryCharts).forEach(chart=>{if(chart)chart.draw();});
        }
        function toggleQualityScoreAnimation(){
            qualityScoreAnimationPaused=!qualityScoreAnimationPaused;
            setChartAnimationPhase('quality', qualityScoreAnimationPaused, [qualityScoreHistoryChart]);
            const button=document.getElementById('quality-score-animation-toggle');
            if(button)button.textContent=qualityScoreAnimationPaused?'Play animasi':'Pause animasi';
            if(qualityScoreHistoryChart)qualityScoreHistoryChart.draw();
        }
        function toggleHistoryPointerDetails(section){
            const key=["usage","quality","signal"].includes(section)?section:"signal";
            historyPointerDetailsBySection[key]=!historyPointerDetailsBySection[key];
            safeStorage.setItem("history_pointer_details_by_section",JSON.stringify(historyPointerDetailsBySection));
            updateHistoryPointerButtons();
            const charts=key==="usage"?Object.values(usageHistoryCharts):key==="quality"?[qualityScoreHistoryChart]:Object.values(signalHistoryCharts);
            const from=Number(historyPointerOpacity[key])||0,target=historyPointerDetailsBySection[key]?1:0,start=performance.now(),duration=180;
            const tick=now=>{
                const progress=Math.min(1,(now-start)/duration),eased=.5-Math.cos(Math.PI*progress)/2;
                historyPointerOpacity[key]=from+(target-from)*eased;
                charts.forEach(chart=>{if(chart)chart.draw();});
                if(progress<1)requestAnimationFrame(tick);
            };
            requestAnimationFrame(tick);
        }
        function updateHistoryPointerButtons(){document.querySelectorAll(".history-pointer-toggle").forEach(button=>{const key=button.dataset.pointerGroup||"signal",enabled=historyPointerDetailsBySection[key]===true;button.textContent=enabled?"Detail pointer: ON":"Detail pointer: OFF";button.setAttribute("aria-pressed",String(enabled));});}
        function loadChartPreferences(){try{if(window.AndroidBridge?.getChartPreference){['signal_history_paused','quality_history_paused','usage_history_paused','signal_history_paused_phase','quality_history_paused_phase','usage_history_paused_phase'].forEach(key=>{const value=window.AndroidBridge.getChartPreference(key);if(value!==null&&value!==undefined&&value!=='')safeStorage.restore(key,String(value));});}}catch(error){console.warn('Gagal memuat preferensi grafik:',error);}signalHistoryAnimationPaused=safeStorage.getItem('signal_history_paused')==='true';qualityScoreAnimationPaused=safeStorage.getItem('quality_history_paused')==='true';usageHistoryAnimationPaused=safeStorage.getItem('usage_history_paused')==='true';historyPointerDetailsHidden=true;updateHistoryPointerButtons();const a=document.getElementById('signal-history-animation-toggle'),b=document.getElementById('quality-score-animation-toggle'),u=document.getElementById('usage-history-animation-toggle');if(a)a.textContent=signalHistoryAnimationPaused?'Play animasi':'Pause animasi';if(b)b.textContent=qualityScoreAnimationPaused?'Play animasi':'Pause animasi';if(u)u.textContent=usageHistoryAnimationPaused?'Play animasi':'Pause animasi';}
        function toggleUsageHistoryAnimation(){usageHistoryAnimationPaused=!usageHistoryAnimationPaused;setChartAnimationPhase('usage',usageHistoryAnimationPaused,Object.values(usageHistoryCharts));const button=document.getElementById('usage-history-animation-toggle');if(button)button.textContent=usageHistoryAnimationPaused?'Play animasi':'Pause animasi';Object.values(usageHistoryCharts).forEach(chart=>{if(chart)chart.draw();});}
        function renderSignalHistory() {
            const period = document.getElementById('signal-history-period')?.value || '86400000';
            const cutoff = period === 'all' ? 0 : Date.now() - Number(period);
            const items = persistedSignalHistory.filter(sample => sample.timestamp >= cutoff);
            const last = items[items.length - 1];
            const set = (id, value) => { const element = document.getElementById(id); if (element) element.textContent = value ?? '—'; };
            set('signal-history-rsrp', last ? last.rsrp + ' dBm' : null);
            set('signal-history-rssi', last?.rssi !== null && last?.rssi !== undefined ? last.rssi + ' dBm' : null);
            set('signal-history-rsrq', last?.rsrq !== null && last?.rsrq !== undefined ? last.rsrq + ' dB' : null);
            set('signal-history-snr', last?.sinr !== null && last?.sinr !== undefined ? last.sinr + ' dB' : null);
 const setStats=(idKey,dataKey,unit)=>{const values=items.map(sample=>sample[dataKey]).filter(value=>value!==null&&value!==undefined&&value!==''&&Number.isFinite(Number(value))).map(Number),fmt=value=>Number(value).toFixed(1),min=values.length?fmt(Math.min(...values))+' '+unit:'—',max=values.length?fmt(Math.max(...values))+' '+unit:'—',avg=values.length?fmt(values.reduce((sum,value)=>sum+value,0)/values.length)+' '+unit:'—';for(const [kind,value] of [['min',min],['max',max],['avg',avg]]){const target=document.getElementById('signal-history-'+idKey+'-'+kind);if(target)target.textContent=value;}};
 setStats('rsrp','rsrp','dBm');setStats('rssi','rssi','dBm');setStats('rsrq','rsrq','dB');setStats('snr','sinr','dB');
            ensureSignalHistoryCharts();
            updateSignalHistoryChart(signalHistoryCharts.rsrp, items, 'rsrp');
            updateSignalHistoryChart(signalHistoryCharts.rssi, items, 'rssi');
            updateSignalHistoryChart(signalHistoryCharts.rsrq, items, 'rsrq');
            updateSignalHistoryChart(signalHistoryCharts.snr, items, 'sinr');
            const list = document.getElementById('signal-history-list');
            if (list) list.textContent = items.slice(-15).reverse().map(sample => new Date(sample.timestamp).toLocaleString('id-ID') + ' · RSRP ' + sample.rsrp + ' · RSSI ' + (sample.rssi ?? '—') + ' · RSRQ ' + (sample.rsrq ?? '—') + ' · SNR ' + (sample.sinr ?? '—')).join('\\n') || 'Belum ada sampel pada periode ini.';
        }
        try { loadSmartSignalSettings(); renderSignalHistory(); }
        catch (error) {
            console.error('Gagal menyiapkan Signal History saat startup:', error);
            if (window.__iraReportStartup) window.__iraReportStartup('signal_history_init_error', error?.stack || error?.message || error);
        }

        let lastPingOkAt = 0;
        const issueStartedAt = { tower: null, internet: null };
        const issueDiagnosis = { tower: null, internet: null };

        function recordSignalSample(data) {
            const rsrp = parseFloat(data.nr5g_rsrp);
            if (!Number.isFinite(rsrp) || rsrp === 0) return;
            const sinr = parseFloat(data.nr5g_snr);
            const rssi = parseFloat(data.nr5g_rssi);
            const rsrq = parseFloat(data.nr5g_rsrq);
            const sample={timestamp:Date.now(),rsrp:rsrp,rssi:Number.isFinite(rssi)?rssi:null,sinr:Number.isFinite(sinr)?sinr:null,rsrq:Number.isFinite(rsrq)?rsrq:null,pci:data.nr5g_pci||null};
            signalHistory.push(sample);if(signalHistory.length>15)signalHistory.shift();
            const previous=persistedSignalHistory[persistedSignalHistory.length-1];if(!previous||Date.now()-previous.timestamp>=10000||Math.abs(previous.rsrp-rsrp)>=2||Math.abs((previous.rssi??0)-(sample.rssi??0))>=2||Math.abs((previous.rsrq??0)-(sample.rsrq??0))>=2||Math.abs((previous.sinr??0)-(sample.sinr??0))>=3){persistedSignalHistory.push(sample);saveSignalHistory(persistedSignalHistory);renderSignalHistory();}evaluateSmartSignal(sample);
        }

        function rankCauses(causeMap, score, summary, note) {
            const keys = Object.keys(score).filter(k => score[k] > 0).sort((a, b) => score[b] - score[a]).slice(0, 5);
            const causes = keys.map((k, i) => Object.assign({ key: k, likely: i < 2 && score[k] >= 3 }, causeMap[k]));
            return { summary: summary, note: note, causes: causes };
        }

        function diagnoseTower() {
            const n = signalHistory.length;
            const last = n ? signalHistory[n - 1] : null;
            const first = n ? signalHistory[0] : null;
            const score = { weather: 1, overheat: 0, power: 0, backhaul: 1, maintenance: 0, congestion: 0, handover: 0, local: 1 };
            let summary, note = '';
            if (!last) {
                summary = 'Tidak ada data sinyal sebelum terputus, jadi penyebab tidak bisa diperkirakan. Berikut kemungkinan yang umum terjadi.';
            } else {
                const weak = last.rsrp <= -105 || (last.sinr !== null && last.sinr <= 3) || (last.rsrq !== null && last.rsrq <= -16);
                const falling = n >= 4 && (first.rsrp - last.rsrp) >= 8;
                const detail = 'RSRP ' + last.rsrp + ' dBm' + (last.sinr !== null ? ', SINR ' + last.sinr + ' dB' : '');
                if (weak || falling) {
                    score.weather += 3;
                    score.local += last.rsrp <= -115 ? 2 : 1;
                    if (last.sinr !== null && last.sinr <= 5) score.congestion += 2;
                    summary = 'Sinyal sudah melemah sebelum terputus (' + detail + '). Pola ini lebih sering terjadi karena cuaca, halangan, atau tower padat.';
                    note = 'Perkiraan: sinyal melemah sebelum putus (cuaca, halangan, atau tower padat).';
                } else {
                    score.backhaul += 3;
                    score.power += 2;
                    score.overheat += 2;
                    score.maintenance += 1;
                    summary = 'Sinyal masih kuat sebelum terputus (' + detail + '). Putus mendadak seperti ini biasanya masalah di sisi tower atau operator.';
                    note = 'Perkiraan: putus mendadak saat sinyal kuat (sisi tower atau operator).';
                }
                const pcis = new Set(signalHistory.map(x => x.pci).filter(Boolean));
                if (pcis.size > 1) score.handover += 2;
            }
            const hour = Number(new Intl.DateTimeFormat('en-US', {hour:'2-digit', hourCycle:'h23'}).format(new Date()));
            if (hour < 5) score.maintenance += 2;
            if (hour >= 11 && hour < 16) score.overheat += 1;
            return rankCauses(TOWER_CAUSES, score, summary, note);
        }

        function diagnoseInternet() {
            const score = { quota: 2, dns: 2, upstream: 2, apn: 1, congestion: 0, testserver: 0 };
            const last = signalHistory.length ? signalHistory[signalHistory.length - 1] : null;
            let summary, note;
            if (Date.now() - lastPingOkAt < 10000) {
                score.testserver += 5;
                summary = 'Tes ke 1.1.1.1 gagal, tetapi ping ke Cloudflare masih berhasil. Kemungkinan ini alarm palsu karena 1.1.1.1 terblokir, bukan internet mati.';
                note = 'Perkiraan: ping Cloudflare masih berhasil (kemungkinan alarm palsu).';
            } else {
                score.upstream += 1;
                summary = 'Tower tersambung, tetapi data internet tidak mengalir.';
                note = 'Perkiraan: data tidak mengalir meski tower tersambung.';
            }
            if (last && (last.rsrp <= -105 || (last.sinr !== null && last.sinr <= 5))) {
                score.congestion += 3;
                summary += ' Kualitas sinyal sedang lemah sehingga banyak paket gagal.';
            }
            return rankCauses(INTERNET_CAUSES, score, summary, note);
        }

        function getIssueDiagnosis(kind) {
            if (!issueDiagnosis[kind]) issueDiagnosis[kind] = kind === 'tower' ? diagnoseTower() : diagnoseInternet();
            return issueDiagnosis[kind];
        }

        function issueNote(kind) {
            issueDiagnosis[kind] = null;
            return getIssueDiagnosis(kind).note;
        }

        function renderIssueDetails(kind) {
            const box = document.getElementById('disc-details');
            if (!box) return;
            const diag = getIssueDiagnosis(kind);
            const parts = [];
            parts.push('<div class="text-[11px] text-slate-300 bg-slate-950/60 border border-slate-800 rounded-lg p-2 mb-2">' + diag.summary + '</div>');
            parts.push('<div class="text-[10px] font-bold text-orange-300 uppercase tracking-wider mb-1">Kemungkinan penyebab</div>');
            diag.causes.forEach(c => {
                parts.push('<div class="flex gap-2 py-1.5 border-b border-slate-800/60 last:border-0">'
                    + '<div class="text-base leading-none">' + c.icon + '</div>'
                    + '<div class="min-w-0"><div class="text-[11px] font-semibold text-slate-100">' + c.title
                    + (c.likely ? ' <span class="ml-1 text-[9px] font-bold text-orange-300 bg-orange-500/15 border border-orange-500/40 rounded px-1">Paling mungkin</span>' : '')
                    + '</div><div class="text-[10px] text-slate-400">' + c.desc + '</div></div></div>');
            });
            parts.push('<div class="text-[10px] font-bold text-cyan-300 uppercase tracking-wider mt-2 mb-1">Yang bisa dicoba</div>');
            parts.push('<ul class="text-[10px] text-slate-300 list-disc pl-4 space-y-0.5">' + ISSUE_TIPS[kind].map(t => '<li>' + t + '</li>').join('') + '</ul>');
            parts.push('<p class="text-[9px] text-slate-500 mt-2">Perkiraan otomatis dari pola sinyal sebelum gangguan, bukan diagnosis pasti. Hanya operator yang bisa memastikan penyebabnya.</p>');
            box.innerHTML = parts.join('');
            box.scrollTop = 0;
        }

        function refreshIssueElapsed() {
            const kind = activeIssuePopupKind;
            const el = document.getElementById('disc-elapsed');
            if (!kind || !el || !issueStartedAt[kind]) return;
            const sec = Math.max(0, Math.floor((Date.now() - issueStartedAt[kind]) / 1000));
            const mm = Math.floor(sec / 60);
            el.innerText = 'Berlangsung: ' + (mm > 0 ? mm + ' mnt ' : '') + (sec % 60) + ' dtk'
                + (sec >= 600 ? ' - sudah cukup lama, sebaiknya hubungi operator.' : '');
        }

        function showIssuePopup(kind) {
            activeIssuePopupKind = kind;
            const isTower = kind === 'tower';
            document.getElementById('modal-title-disc').innerText = isTower ? 'KONEKSI TOWER TERPUTUS!' : 'INTERNET BERMASALAH!';
            document.getElementById('modal-desc-disc').innerText = isTower
                ? 'Sinyal tower tidak terdeteksi atau terputus dari jaringan utama.'
                : 'Tower tersambung, tetapi akses internet gagal.';
            const checkbox = document.getElementById('disc-suppress-checkbox');
            if (checkbox) checkbox.checked = false;
            renderIssueDetails(kind);
            refreshIssueElapsed();
            openModal('disconnectModal', 'disconnectBox');
        }

        function onIssuePopupSuppressChange(checked) {
            if (!activeIssuePopupKind) return;
            const isTower = activeIssuePopupKind === 'tower';
            safeStorage.setItem(isTower ? 'suppress_tower_popup' : 'suppress_internet_popup', String(checked));
            // Sinkronkan dengan checkbox di Pengaturan.
            const settingCheckbox = document.getElementById(isTower ? 'suppress-tower-popup' : 'suppress-internet-popup');
            if (settingCheckbox) settingCheckbox.checked = checked;
        }

        function closeIssuePopup(kind) {
            // Dipanggil saat koneksi pulih: tutup pop-up dan reset data diagnosis.
            if (activeIssuePopupKind === kind) closeDisconnectModal();
            issueStartedAt[kind] = null;
            issueDiagnosis[kind] = null;
            if (kind === 'tower') signalHistory.length = 0;
        }

        // Alur gangguan disamakan dengan alur "kembali normal": banner SELALU tampil
        // (tidak bergantung preferensi), ditambah pop-up kecuali disembunyikan pengguna.
        function notifyIssue(kind, message) {
            issueStartedAt[kind] = Date.now();
            playAlertSound(kind === 'tower' ? 'tower_issue' : 'internet_issue');
            showConnectionNotice('issue', message);
            if (shouldShowIssuePopup(kind)) showIssuePopup(kind);
        }

        function openModal(modalId, boxId) {
            let modal = document.getElementById(modalId);
            let box = document.getElementById(boxId);
            modal.classList.remove('opacity-0', 'pointer-events-none');
            box.classList.remove('scale-95');
            box.classList.add('scale-100');
        }

        function closeModal(modalId, boxId) {
            let modal = document.getElementById(modalId);
            let box = document.getElementById(boxId);
            modal.classList.add('opacity-0', 'pointer-events-none');
            box.classList.remove('scale-100');
            box.classList.add('scale-95');
        }

        function clearPingToolHistory() {
            const output = document.getElementById('ping-output');
            if (output) {
                output.innerText = 'Riwayat ping dibersihkan.';
                output.scrollTop = 0;
                output.classList.remove('animate-pulse');
            }
        }

        function openSettingsModal() {
            const modal = document.getElementById('settingsModal');
            if (!modal || !modal.classList.contains('pointer-events-none')) return;
            resizeSettingsContent(activeSettingsTab, false);
            modal.setAttribute('aria-hidden', 'false');
            try { modal.inert = false; } catch (_) {}
            openModal('settingsModal', 'settingsBox');
        }
        function closeSettingsModal() {
            const modal = document.getElementById('settingsModal');
            if (!modal || modal.classList.contains('pointer-events-none')) return;
            clearPingToolHistory();
            closeModal('settingsModal', 'settingsBox');
            modal.setAttribute('aria-hidden', 'true');
            try { modal.inert = true; } catch (_) {}
            // Blur any focused control that belonged to the closed modal.
            if (modal.contains(document.activeElement)) {
                try { document.activeElement.blur(); } catch (_) {}
            }
        }

        function toggleHistoryModal() {
            let modal = document.getElementById('historyModal');
            if (modal.classList.contains('pointer-events-none')) {
                openModal('historyModal', 'historyBox');
                unreadCount = 0;
                let badge = document.getElementById('bell-badge');
                badge.innerText = '0';
                badge.classList.add('hidden');
            } else {
                closeModal('historyModal', 'historyBox');
            }
        }

        // ===== Klik di luar dialog (pada latar gelap) menutupnya dan kembali ke dashboard =====
        // Dialog pengaturan awal alamat router sengaja TIDAK ada di sini: harus diselesaikan dulu.
        const BACKDROP_DISMISS = {
            settingsModal: () => closeSettingsModal(),
            historyModal: () => toggleHistoryModal(),
            disconnectModal: () => closeDisconnectModal(),
            reconnectModal: () => closeReconnectModal(),
            routerSessionModal: () => closeRouterSessionModal(),
            updateModal: () => closeUpdateModal()   // menolak sendiri bila unduhan sedang berjalan
        };

        function bindBackdropDismiss() {
            Object.keys(BACKDROP_DISMISS).forEach(modalId => {
                const overlay = document.getElementById(modalId);
                const box = document.getElementById(modalId.replace('Modal', 'Box'));
                if (!overlay || !box) return;
                const outsideBox = target => !box.contains(target);
                let pressedOutside = false;
                // Menyeret seleksi teks dari dalam kotak sampai ke luar tidak boleh menutup dialog:
                // tekan DAN lepas harus sama-sama di luar kotak.
                overlay.addEventListener('pointerdown', event => { pressedOutside = outsideBox(event.target); });
                overlay.addEventListener('click', event => {
                    const startedOutside = pressedOutside;
                    pressedOutside = false;
                    if (!startedOutside || !outsideBox(event.target)) return;
                    if (overlay.classList.contains('pointer-events-none')) return;   // sedang tertutup
                    BACKDROP_DISMISS[modalId]();
                });
            });
        }

        function closeDisconnectModal() {
            closeModal('disconnectModal', 'disconnectBox');
        }

        function closeReconnectModal() {
            closeModal('reconnectModal', 'reconnectBox');
        }

        // ===== Pergantian tema dengan animasi halus =====
        // Utama: View Transitions API (lingkaran yang meluas dari pemilih tema, dianimasikan
        // di GPU). Cadangan: transisi warna CSS. Dilewati jika pengguna memilih mengurangi gerakan.
        let themeTransitionTimer = null;

        function applyThemeClasses(theme) {
            const body = document.getElementById('app-body');
            if (theme === 'light') {
                body.className = body.className.replace('bg-slate-950 text-slate-100', 'bg-slate-100 text-slate-900');
            } else {
                body.className = body.className.replace('bg-slate-100 text-slate-900', 'bg-slate-950 text-slate-100');
            }
            body.classList.toggle('theme-light', theme === 'light');
        }

        // ===== Mode tampilan: Gelap / Terang / Ikuti sistem =====
        let themeSetting = 'dark';   // pilihan pengguna: 'dark' | 'light' | 'system'
        let systemThemeWatched = false;

        function systemPrefersDark() {
            if (!window.matchMedia) return true;   // tidak bisa ditentukan: pakai tampilan bawaan (gelap)
            return !!window.matchMedia('(prefers-color-scheme: dark)').matches;
        }

        function resolveTheme(setting) {
            return setting === 'system' ? (systemPrefersDark() ? 'dark' : 'light') : setting;
        }

        // Dipanggil saat mode gelap/terang sistem berubah: hanya berpengaruh bila pengguna memilih "Ikuti sistem".
        // Tanpa animasi dan tanpa menyimpan (pilihan tersimpan tetap "system").
        function onSystemThemeChange() {
            if (themeSetting === 'system') changeTheme('system', false);
        }

        function watchSystemTheme() {
            if (systemThemeWatched) return;
            systemThemeWatched = true;
            if (window.matchMedia) {
                const query = window.matchMedia('(prefers-color-scheme: dark)');
                if (query && query.addEventListener) query.addEventListener('change', onSystemThemeChange);
                else if (query && query.addListener) query.addListener(onSystemThemeChange);
            }
            // Cadangan: periksa ulang saat jendela aktif kembali (untuk platform yang tidak mengirim event perubahan).
            window.addEventListener('focus', onSystemThemeChange);
        }

        function changeTheme(setting, save = true) {
            themeSetting = (setting === 'light' || setting === 'system') ? setting : 'dark';
            if (save) {
                safeStorage.setItem('router_theme', themeSetting);
            }
            const theme = resolveTheme(themeSetting);   // tema efektif (gelap/terang) yang dipakai sekarang
            const root = document.documentElement;
            const body = document.getElementById('app-body');
            const reduceMotion = !!(window.matchMedia && window.matchMedia('(prefers-reduced-motion: reduce)').matches);
            const unchanged = body.classList.contains('theme-light') === (theme === 'light');
            // Tanpa animasi saat memuat pengaturan, tema sama, atau gerakan dikurangi.
            if (!save || unchanged || reduceMotion) {
                applyThemeClasses(theme);
                return;
            }

            if (typeof document.startViewTransition === 'function') {
                const select = document.getElementById('setting-theme');
                const rect = select ? select.getBoundingClientRect() : null;
                const hasRect = !!rect && Number.isFinite(rect.left) && Number.isFinite(rect.top);
                const x = hasRect ? rect.left + (rect.width || 0) / 2 : window.innerWidth / 2;
                const y = hasRect ? rect.top + (rect.height || 0) / 2 : window.innerHeight / 2;
                const radius = Math.hypot(Math.max(x, window.innerWidth - x), Math.max(y, window.innerHeight - y));
                const cleanup = () => root.classList.remove('theme-vt');
                root.classList.add('theme-vt');
                try {
                    const transition = document.startViewTransition(() => applyThemeClasses(theme));
                    transition.ready.then(() => {
                        root.animate(
                            { clipPath: ['circle(0px at ' + x + 'px ' + y + 'px)', 'circle(' + radius + 'px at ' + x + 'px ' + y + 'px)'] },
                            { duration: 800, easing: 'cubic-bezier(0.4, 0, 0.2, 1)', pseudoElement: '::view-transition-new(root)' }
                        );
                    }).catch(() => {});
                    transition.finished.then(cleanup, cleanup);
                } catch (error) {
                    cleanup();
                    applyThemeClasses(theme);
                }
                return;
            }

            // Cadangan: transisi warna CSS untuk seluruh elemen selama pergantian.
            root.classList.add('theme-animating');
            void root.offsetWidth;
            applyThemeClasses(theme);
            clearTimeout(themeTransitionTimer);
            themeTransitionTimer = setTimeout(() => root.classList.remove('theme-animating'), 900);
        }

        function changeFrequency(val) {
            currentIntervalTime = parseInt(val, 10) || 1000;
            safeStorage.setItem('router_freq', String(currentIntervalTime));
            if (window.pywebview && window.pywebview.api) startPolling();
            updatePingMonitorFrequency();
        }

        function addHistoryLog(status, timeStr, note = '', typeOverride = null) {
            const isConn = status.includes('Tersambung') || status.includes('Normal');
            const type = typeOverride || (isConn ? 'connect' : 'disconnect');
            const logItem = { status: status, time: timeStr, type: type, note: note || '' };
            connectionHistory.unshift(logItem);

            // Informational events (for example a successful silent session renewal) are
            // not connection outages and must not increment the unread-disruption badge.
            let modal = document.getElementById('historyModal');
            if (type !== 'info' && modal.classList.contains('pointer-events-none')) {
                unreadCount++;
                let badge = document.getElementById('bell-badge');
                badge.innerText = unreadCount;
                badge.classList.remove('hidden');
            }
            renderHistoryList();
        }

        function renderHistoryList() {
            let container = document.getElementById('history-list');
            if (connectionHistory.length === 0) {
                container.innerHTML = '<div class="text-center text-slate-500 py-6">Belum ada riwayat tercatat dalam sesi ini.</div>';
                return;
            }
            let html = '';
            connectionHistory.forEach(item => {
                let badgeColor = item.type === 'connect' ? 'bg-emerald-950/50 text-emerald-400 border-emerald-500/30' : (item.type === 'info' ? 'bg-sky-950/50 text-sky-300 border-sky-500/30' : 'bg-orange-950/50 text-orange-400 border-orange-500/30');
                let icon = item.type === 'connect' ? '🟢' : (item.type === 'info' ? '🔐' : '🟠');
                html += `
                    <div class="bg-slate-950/60 border border-slate-800/80 p-2.5 rounded-xl flex items-center justify-between">
                        <div class="flex items-center gap-2">
                            <span>${icon}</span>
                            <div>
                                <div class="font-semibold text-slate-200">${item.status}</div>
                                <div class="text-[10px] text-slate-400">Pukul ${item.time}</div>
                                ${item.note ? '<div class="text-[10px] text-slate-500 mt-0.5">' + item.note + '</div>' : ''}
                            </div>
                        </div>
                        <span class="text-[10px] px-2 py-0.5 rounded-full border ${badgeColor}">${item.type === 'connect' ? 'Normal' : (item.type === 'info' ? 'Info' : 'Gangguan')}</span>
                    </div>
                `;
            });
            container.innerHTML = html;
        }

        function clearHistory() {
            connectionHistory = [];
            unreadCount = 0;
            document.getElementById('bell-badge').classList.add('hidden');
            renderHistoryList();
        }

        // Animated Smooth Line Charts with Chart.js
        function safeApplyDynamicYAxis(chart) {
            try { applyDynamicYAxis(chart); }
            catch (error) { console.error("Gagal mengatur skala grafik:", error); }
        }

        function applyDynamicYAxis(chart) {
            const values = chart.data.datasets.flatMap(dataset => dataset.data)
                .map(Number).filter(value => Number.isFinite(value));
            if (!values.length) return;
            const minValue = Math.min(...values);
            const maxValue = Math.max(...values);
            const span = maxValue - minValue;
            // Center the newest sample vertically: use a symmetric Y range around
            // the latest reading while retaining a sensible scale for the history.
            const latestValue = Number(chart.data.datasets[0].data.slice(-1)[0]);
            if (Number.isFinite(latestValue)) {
                const deviation = Math.max(
                    Math.abs(latestValue - minValue),
                    Math.abs(maxValue - latestValue)
                );
                const centeredSpan = Math.max(deviation * 1.25, 1);
                let centeredStep;
                if (centeredSpan <= 2) centeredStep = 1;
                else {
                    const rawStep = (centeredSpan * 2) / 4;
                    const magnitude = Math.pow(10, Math.floor(Math.log10(rawStep)));
                    const normalized = rawStep / magnitude;
                    centeredStep = (normalized <= 1 ? 1 : normalized <= 2 ? 2 : normalized <= 5 ? 5 : 10) * magnitude;
                }
                const halfRange = Math.max(centeredStep * 2, Math.ceil(centeredSpan / centeredStep) * centeredStep);
                chart.options.scales.y.min = Number((latestValue - halfRange).toFixed(6));
                chart.options.scales.y.max = Number((latestValue + halfRange).toFixed(6));
                chart.options.scales.y.ticks.stepSize = centeredStep;
                return;
            }
            let step;
            if (span <= 3) {
                step = 1;
            } else {
                const rawStep = span / 3;
                const magnitude = Math.pow(10, Math.floor(Math.log10(rawStep)));
                const normalized = rawStep / magnitude;
                step = (normalized <= 1 ? 1 : normalized <= 2 ? 2 : normalized <= 5 ? 5 : 10) * magnitude;
            }
            if (!Number.isFinite(step) || step <= 0) step = 1;
            let axisMin = Math.floor(minValue / step) * step;
            let axisMax = Math.ceil(maxValue / step) * step;
            if (axisMin === axisMax) axisMin -= step;
            // Add one tick above the strongest reading so labels remain readable
            // when values fall between integer ticks (e.g. -21.5).
            axisMax += step;
            chart.options.scales.y.min = Number(axisMin.toFixed(6));
            chart.options.scales.y.max = Number(axisMax.toFixed(6));
            chart.options.scales.y.ticks.stepSize = step;
        }

        function createChart(ctx, color) {
            // Keep the dashboard usable when a WebView fails to execute the optional chart bundle.
            if (!window.Chart || typeof window.Chart !== 'function') {
                return {
                    data: { labels: [], datasets: [{ data: [] }] },
                    options: { scales: { y: { min: undefined, max: undefined, ticks: { stepSize: 1 } } } },
                    update() {},
                    destroy() {}
                };
            }
            return new window.Chart(ctx, {
                type: 'line',
                data: {
                    labels: [],
                    datasets: [{
                        data: [],
                        borderColor: color,
                        backgroundColor: color + '15',
                        borderWidth: 2,
                        fill: true,
                        tension: 0.35,
                        cubicInterpolationMode: 'monotone',   // kurva tidak melampaui nilai data
                        pointRadius: 2,
                        pointBackgroundColor: '#ffffff',
                        pointBorderColor: color,
                        pointBorderWidth: 1
                    }]
                },
                options: {
                    responsive: true,
                    maintainAspectRatio: false,
                    layout: { padding: { left: 4, right: 10, top: 6, bottom: 4 } },
                    animation: { duration: 260, easing: 'easeOutQuart' },
                    plugins: { legend: { display: false } },
                    scales: {
                        x: { display: false },
                        y: { 
                            grid: { color: 'rgba(51, 65, 85, 0.15)' },
                            ticks: { font: { size: 9 }, color: '#94a3b8', maxTicksLimit: 5, stepSize: 1 }
                        }
                    }
                }
            });
        }

        const chartRsrp = createChart(document.getElementById('chartRsrp').getContext('2d'), '#06b6d4');
        const chartRssi = createChart(document.getElementById('chartRssi').getContext('2d'), '#3b82f6');
        const chartRsrq = createChart(document.getElementById('chartRsrq').getContext('2d'), '#f97316');
        const chartSinr = createChart(document.getElementById('chartSinr').getContext('2d'), '#10b981');
        const chartPing = createChart(document.getElementById('chartPing').getContext('2d'), '#e879f9');
        function getStatusInfo(type, val, isConnected) {
            if (!isConnected) {
                return { text: 'Koneksi Terputus', color: 'bg-orange-600', textCol: 'text-orange-400' };
            }
            if (val === null || val === undefined || isNaN(val)) return { text: 'N/A', color: 'bg-slate-500', textCol: 'text-slate-400' };
            
            if (type === 'rsrp') {
                if (val >= -80) return { text: 'Mantap', color: 'bg-purple-700', textCol: 'text-purple-400' };
                if (val >= -95) return { text: 'Bagus', color: 'bg-emerald-500', textCol: 'text-emerald-400' };
                if (val >= -110) return { text: 'Cukup', color: 'bg-amber-500', textCol: 'text-amber-400' };
                return { text: 'Buruk', color: 'bg-red-500', textCol: 'text-red-400' };
            } else if (type === 'rssi') {
                if (val >= -70) return { text: 'Mantap', color: 'bg-purple-700', textCol: 'text-purple-400' };
                if (val >= -85) return { text: 'Bagus', color: 'bg-emerald-500', textCol: 'text-emerald-400' };
                if (val >= -100) return { text: 'Cukup', color: 'bg-amber-500', textCol: 'text-amber-400' };
                return { text: 'Buruk', color: 'bg-red-500', textCol: 'text-red-400' };
            } else if (type === 'rsrq') {
                if (val >= -10) return { text: 'Mantap', color: 'bg-purple-700', textCol: 'text-purple-400' };
                if (val >= -15) return { text: 'Bagus', color: 'bg-emerald-500', textCol: 'text-emerald-400' };
                if (val >= -20) return { text: 'Cukup', color: 'bg-amber-500', textCol: 'text-amber-400' };
                return { text: 'Buruk', color: 'bg-red-500', textCol: 'text-red-400' };
            } else if (type === 'sinr') {
                if (val >= 20) return { text: 'Mantap', color: 'bg-purple-700', textCol: 'text-purple-400' };
                if (val >= 10) return { text: 'Bagus', color: 'bg-emerald-500', textCol: 'text-emerald-400' };
                if (val >= 0) return { text: 'Cukup', color: 'bg-amber-500', textCol: 'text-amber-400' };
                return { text: 'Buruk', color: 'bg-red-500', textCol: 'text-red-400' };
            }
            return { text: '-', color: 'bg-slate-500', textCol: 'text-slate-400' };
        }

        function startPingMonitor() {
            if (pingMonitorTimer) clearInterval(pingMonitorTimer);
            const samplePing = async () => {
                if (pingMonitorBusy || !window.pywebview || !window.pywebview.api || !window.pywebview.api.get_ping_latency) return;
                pingMonitorBusy = true;
                try {
                    const result = await window.pywebview.api.get_ping_latency();
                    const valueEl = document.getElementById('val-ping');
                    const textEl = document.getElementById('text-ping');
                    const dotEl = document.getElementById('dot-ping');
                    if (result && result.success && Number.isFinite(Number(result.value))) {
                        const value = Number(result.value);
                        lastPingOkAt = Date.now();
                        valueEl.innerText = value.toFixed(1) + ' ms';
                        textEl.innerText = value < 80 ? 'Bagus' : value < 150 ? 'Sedang' : 'Tinggi';
                        textEl.className = 'font-semibold ' + (value < 80 ? 'text-emerald-400' : value < 150 ? 'text-amber-400' : 'text-orange-400');
                        dotEl.className = 'h-1.5 w-1.5 rounded-full ' + (value < 80 ? 'bg-emerald-400' : value < 150 ? 'bg-amber-400' : 'bg-orange-400');
                        while (chartPing.data.labels.length >= maxDataPoints) {
                            chartPing.data.labels.shift();
                            chartPing.data.datasets[0].data.shift();
                        }
                        chartPing.data.labels.push(new Date().toLocaleTimeString('id-ID'));
                        chartPing.data.datasets[0].data.push(value);
                        applyPingYAxis(chartPing);
                        refreshChart(chartPing);
                    } else {
                        valueEl.innerText = '— ms';
                        textEl.innerText = 'Tidak tersedia';
                        textEl.className = 'font-semibold text-orange-400';
                        dotEl.className = 'h-1.5 w-1.5 rounded-full bg-orange-400';
                    }
                } catch (error) {
                    document.getElementById('val-ping').innerText = '— ms';
                    document.getElementById('text-ping').innerText = 'Tidak tersedia';
                    document.getElementById('text-ping').className = 'font-semibold text-orange-400';
                    document.getElementById('dot-ping').className = 'h-1.5 w-1.5 rounded-full bg-orange-400';
                } finally {
                    pingMonitorBusy = false;
                }
            };
            samplePing();
            pingMonitorTimer = setInterval(samplePing, pingMonitorInterval);
        }

        function updatePingMonitorFrequency(restart = true) {
            const select = document.getElementById('setting-ping-freq');
            if (select && select.value === 'auto') {
                pingMonitorInterval = Math.min(3600000, Math.max(1000, currentIntervalTime * 2));
                const title = document.getElementById('ping-chart-title');
                if (title) title.textContent = '📈 Ping Latency — setiap ' + (pingMonitorInterval / 1000) + ' detik (update ×2)';
                if (restart && window.pywebview && window.pywebview.api) startPingMonitor();
            }
        }

        function changePingFrequency(val) {
            const select = document.getElementById('setting-ping-freq');
            const customInput = document.getElementById('setting-ping-freq-custom');
            let interval;
            if (val === 'custom') {
                customInput.classList.remove('hidden');
                interval = Math.round(Number(customInput.value) * 1000);
                if (!Number.isFinite(interval) || interval < 1000 || interval > 3600000) return;
                pingMonitorInterval = interval;
                safeStorage.setItem('router_ping_freq', String(interval));
                const title = document.getElementById('ping-chart-title');
                if (title) title.textContent = '📈 Ping Latency — setiap ' + (interval / 1000) + ' detik';
                if (window.pywebview && window.pywebview.api) startPingMonitor();
                return;
            }
            customInput.classList.add('hidden');
            if (val === 'auto') {
                safeStorage.setItem('router_ping_freq', 'auto');
                updatePingMonitorFrequency();
            }
        }

        function showConnectionNotice(kind, message, autoHideMs = 0) {
            const banner = document.getElementById('floating-alert');
            const text = document.getElementById('floating-alert-text');
            if (!banner || !text) return;

            if (noticeTimer) {
                clearTimeout(noticeTimer);
                noticeTimer = null;
            }
            banner.classList.remove(
                'bg-orange-600/90', 'border-orange-400',
                'bg-emerald-600/90', 'border-emerald-400',
                'bg-cyan-600/90', 'border-cyan-400',
                'hidden', 'animate-bounce'
            );
            if (kind === 'recovered') {
                banner.classList.add('bg-emerald-600/90', 'border-emerald-400');
            } else if (kind === 'info') {
                banner.classList.add('bg-cyan-600/90', 'border-cyan-400');
            } else {
                banner.classList.add('bg-orange-600/90', 'border-orange-400');
            }
            banner.classList.add('flex');
            text.innerText = message;
            if (autoHideMs > 0) {
                noticeTimer = setTimeout(() => {
                    banner.classList.add('hidden');
                    noticeTimer = null;
                }, autoHideMs);
            }
        }

        // ===== NR-ARFCN -> frekuensi (3GPP TS 38.104, tabel 5.4.2.1-1) =====
        // Contoh: NR-ARFCN 288270 = 288270 x 5 kHz = 1441,35 MHz = 1,441 GHz.
        function nrArfcnToMHz(arfcn) {
            const n = Number(arfcn);
            if (!Number.isInteger(n) || n < 0 || n > 3279165) return null;
            if (n < 600000) return n * 0.005;                          // 0 - 3000 MHz, langkah 5 kHz
            if (n < 2016667) return 3000 + (n - 600000) * 0.015;       // 3000 - 24250 MHz, langkah 15 kHz
            return 24250.08 + (n - 2016667) * 0.06;                    // 24250 - 100000 MHz, langkah 60 kHz
        }

        function describeNrArfcn(raw) {
            const text = String(raw === undefined || raw === null ? '' : raw).trim();
            if (!/^\\d+$/.test(text)) return { channel: '-', freq: '-' };
            const mhz = nrArfcnToMHz(Number(text));
            if (mhz === null) return { channel: text, freq: 'di luar rentang NR-ARFCN' };
            return { channel: text, freq: mhz.toFixed(2) + ' MHz / ' + (mhz / 1000).toFixed(3) + ' GHz' };
        }

        function updateArfcnInfo(raw) {
            const info = describeNrArfcn(raw);
            const channelEl = document.getElementById('info-arfcn');
            const freqEl = document.getElementById('info-arfcn-freq');
            if (channelEl) channelEl.innerText = info.channel;
            if (freqEl) freqEl.innerText = info.freq;
        }

        const routerFieldManifest = [{"label": "Response sample ID 23", "keys": ["current_wan_status", "opms_wan_mode", "opms_wan_auto_mode", "current_wan_interface", "ipv6_link_local_addr", "mwan_wanlan1_link_state", "mwan_wanlan1_link_mode", "mwan_wanlan1_status", "mwan_wanlan1_wan_ifname", "mwan_wanlan1_wan_ipaddr", "mwan_wanlan1_wan_netmask", "mwan_wanlan1_wan_gateway", "mwan_wanlan1_prefer_dns_auto", "mwan_wanlan1_standby_dns_auto", "mwan_wanlan1_ipv6_wan_ipaddr", "mwan_wanlan1_ipv6_wan_gateway", "mwan_wanlan1_ipv6_prefer_dns_auto", "mwan_wanlan1_ipv6_standby_dns_auto", "mwan_wanlan1_linkup_speed", "mwan_wanlan1_linkdown_speed", "mwan_wanlan1_cable_wan_connected_time", "tar_keylog_result", "tar_keylog_name", "tcpdump_running", "modem_log_running", "get_keylog_type_result"]}, {"label": "Response sample ID 24", "keys": ["cid", "enable", "type", "value", "ratio", "overflow"]}, {"label": "Response sample ID 25", "keys": ["cid", "real_time", "real_tx_bytes", "real_rx_bytes", "real_tx_packets", "real_rx_packets", "real_tx_drop_packets", "real_rx_drop_packets", "real_tx_error_packets", "real_rx_error_packets", "real_tx_speed", "real_rx_speed", "real_max_tx_speed", "real_max_rx_speed", "month_time", "month_tx_bytes", "month_rx_bytes", "month_tx_packets", "month_rx_packets", "month_tx_drop_packets", "month_rx_drop_packets", "month_tx_error_packets", "month_rx_error_packets", "total_time", "total_tx_bytes", "total_rx_bytes", "total_tx_packets", "total_rx_packets", "total_tx_drop_packets", "total_rx_drop_packets", "total_tx_error_packets", "total_rx_error_packets", "day_time", "day_tx_bytes", "day_rx_bytes", "day_tx_packets", "day_rx_packets", "day_tx_drop_packets", "day_rx_drop_packets", "day_tx_error_packets", "day_rx_error_packets"]}, {"label": "Response sample ID 26", "keys": ["pin_status", "pinnumber", "puknumber", "pin_puk_at_wait", "pin_manage_result", "pin_manage_at_wait", "pin_save_flag", "devui_get_sim_info", "sim_states", "sim_iccid", "sim_gid1", "sim_gid1_string", "sim_imsi", "msisdn", "mdm_mcc", "mdm_mnc", "spn_name_data", "spn_b1_flag", "spn_b2_flag", "Language", "modem_main_state", "wlan_mac_address", "Operator", "switch_card_status", "current_sim_slot", "seecom_card_carrier_type", "seecom_card_flag"]}, {"label": "Response sample ID 27", "keys": ["net_select", "net_select_mode", "network_type", "domain_stat", "signalbar", "simcard_roam", "wan_active_band", "rmcc", "rmnc", "network_provider", "network_provider_fullname", "nr5g_cell_id", "nr5g_pci", "nr5g_action_channel", "lac_code", "nr5g_action_band", "nr5g_bandwidth", "ltecasig", "lteca", "nrca", "lteca_state", "lte_neighbor_cell", "nr_neighbor_cell", "lock_lte_cell", "lock_nr_cell", "lte_band_lock", "gw_band_lock", "lte_band", "nr5g_nsa_band_lock", "nr5g_sa_band_lock", "nr5g_nrdc_band_lock", "nitz_sync_flag", "nitz_timezone", "nr5g_rsrp", "nr5g_rsrq", "nr5g_snr", "nr5g_rssi", "lte_rsrp", "lte_rsrq", "lte_rssi", "lte_snr", "rscp", "rssi", "ecio", "nitz_long_name", "nitz_short_name"]}, {"label": "Response sample ID 30", "keys": ["access_total_num", "lan_num", "wireless_num", "offline_num", "guest_num_24g", "guest_num_5g", "guest_num_6g", "total_num_5g", "total_num_24g"]}, {"label": "Response sample ID 31", "keys": ["switch", "starttime", "endtime", "is_nightmode"]}, {"label": "Response sample ID 32", "keys": ["new_version_state", "current_upgrade_state", "dm_pkg_total_size", "dm_download_pkg_size", "DM_REMIND_TIMES", "dm_new_version", "dm_description", "dm_update_successful_time", "dm_print_mode", "dm_last_remind_time"]}, {"label": "Response sample ID 33", "keys": ["dfs_status", "load_status", "mesh_deployed", "mesh_deploying_status", "mesh_set_status", "wifi_onoff", "lbd_enable", "mlo_enable", "main2g_ssid", "main2g_authmode", "main5g_ssid", "main5g_authmode", "wifi_start_mode", "radio2", "radio5", "radio2_disabled", "radio5_disabled"]}, {"label": "Response sample ID 34", "keys": ["privacy_read_flag"]}, {"label": "Response sample ID 35", "keys": ["cid", "connect_mode", "enable", "roam_enable", "roll_connect_status", "connect_status", "connect_fail_count", "ipv4_dev_name", "ipv4_address", "ipv4_gateway", "ipv4_netmask", "ipv4_dns_prefer", "ipv4_dns_standby", "ipv6_dev_name", "ipv6_address", "ipv6_gateway", "ipv6_dns_prefer", "ipv6_dns_standby"]}, {"label": "Response sample ID 36", "keys": ["values"]}, {"label": "Response sample ID 66", "keys": ["opms_wan_mode", "error_code", "pppoe_wan_mode_info", "static_wan_mode_info", "pppoe_move_info", "bridge_wan_mode_info"]}, {"label": "Response sample ID 67", "keys": ["current_wan_status", "opms_wan_mode", "opms_wan_auto_mode", "current_wan_interface", "ipv6_link_local_addr", "mwan_wanlan1_link_state", "mwan_wanlan1_link_mode", "mwan_wanlan1_status", "mwan_wanlan1_wan_ifname", "mwan_wanlan1_wan_ipaddr", "mwan_wanlan1_wan_netmask", "mwan_wanlan1_wan_gateway", "mwan_wanlan1_prefer_dns_auto", "mwan_wanlan1_standby_dns_auto", "mwan_wanlan1_ipv6_wan_ipaddr", "mwan_wanlan1_ipv6_wan_gateway", "mwan_wanlan1_ipv6_prefer_dns_auto", "mwan_wanlan1_ipv6_standby_dns_auto", "mwan_wanlan1_linkup_speed", "mwan_wanlan1_linkdown_speed", "mwan_wanlan1_cable_wan_connected_time", "tar_keylog_result", "tar_keylog_name", "tcpdump_running", "modem_log_running", "get_keylog_type_result"]}, {"label": "Response sample ID 69", "keys": ["net_select", "net_select_mode", "network_type", "domain_stat", "signalbar", "simcard_roam", "wan_active_band", "rmcc", "rmnc", "network_provider", "network_provider_fullname", "nr5g_cell_id", "nr5g_pci", "nr5g_action_channel", "lac_code", "nr5g_action_band", "nr5g_bandwidth", "ltecasig", "lteca", "nrca", "lteca_state", "lte_neighbor_cell", "nr_neighbor_cell", "lock_lte_cell", "lock_nr_cell", "lte_band_lock", "gw_band_lock", "lte_band", "nr5g_nsa_band_lock", "nr5g_sa_band_lock", "nr5g_nrdc_band_lock", "nitz_sync_flag", "nitz_timezone", "nr5g_rsrp", "nr5g_rsrq", "nr5g_snr", "nr5g_rssi", "lte_rsrp", "lte_rsrq", "lte_rssi", "lte_snr", "rscp", "rssi", "ecio", "nitz_long_name", "nitz_short_name"]}, {"label": "WAN mode response (sample ID 633)", "keys": ["opms_wan_mode", "error_code", "pppoe_wan_mode_info.username", "pppoe_wan_mode_info.password", "pppoe_wan_mode_info.pppoe_vlan_switch", "pppoe_wan_mode_info.pppoe_vlan_id", "pppoe_wan_mode_info.pppoe_vlan_mode", "pppoe_wan_mode_info.pppoe_multi_vlan_switch", "pppoe_wan_mode_info.pppoe_multi_tr069_vlan_id", "pppoe_wan_mode_info.pppoe_multi_internet_vlan_id", "pppoe_wan_mode_info.pppoe_multi_vlan_type", "pppoe_wan_mode_info.keepalive", "static_wan_mode_info.ipaddr", "static_wan_mode_info.netmask", "static_wan_mode_info.gateway", "static_wan_mode_info.predns", "static_wan_mode_info.stbdns", "pppoe_move_info.pppoe_move_status", "pppoe_move_info.pppoe_move_username", "pppoe_move_info.pppoe_move_password", "bridge_wan_mode_info.wan_ippass_device_type", "bridge_wan_mode_info.wan_ippass_device_mac"]}, {"label": "WAN status response (sample ID 634)", "keys": ["current_wan_status", "opms_wan_mode", "opms_wan_auto_mode", "current_wan_interface", "ipv6_link_local_addr", "mwan_wanlan1_link_state", "mwan_wanlan1_link_mode", "mwan_wanlan1_status", "mwan_wanlan1_wan_ifname", "mwan_wanlan1_wan_ipaddr", "mwan_wanlan1_wan_netmask", "mwan_wanlan1_wan_gateway", "mwan_wanlan1_prefer_dns_auto", "mwan_wanlan1_standby_dns_auto", "mwan_wanlan1_ipv6_wan_ipaddr", "mwan_wanlan1_ipv6_wan_gateway", "mwan_wanlan1_ipv6_prefer_dns_auto", "mwan_wanlan1_ipv6_standby_dns_auto", "mwan_wanlan1_linkup_speed", "mwan_wanlan1_linkdown_speed", "mwan_wanlan1_cable_wan_connected_time", "tar_keylog_result", "tar_keylog_name", "tcpdump_running", "modem_log_running", "get_keylog_type_result"]}];
        const sensitiveRouterFields = new Set(['sim_iccid', 'sim_imsi', 'msisdn', 'wlan_mac_address', 'pppoe_wan_mode_info.password', 'pppoe_move_info.pppoe_move_password']);
        let latestRouterData = {};
        function redactRouterDebugValue(value) {
            if (Array.isArray(value)) return value.map(redactRouterDebugValue);
            if (!value || typeof value !== 'object') return value;
            const result = {};
            for (const [key, child] of Object.entries(value)) {
                const privateKey = sensitiveRouterFields.has(key) || /(^|\\.)(password|sim_iccid|sim_imsi|msisdn|wlan_mac_address)$/i.test(key);
                result[key] = privateKey ? '[REDACTED]' : redactRouterDebugValue(child);
            }
            return result;
        }
        function buildRouterManifestDebugSnapshot() {
            const groups = [];
            let availableCount = 0;
            let missingCount = 0;
            for (const group of routerFieldManifest) {
                const fields = [];
                for (const name of group.keys) {
                    const available = hasNestedKey(latestRouterData, name);
                    const rawValue = available ? getNestedValue(latestRouterData, name) : null;
                    const isSensitive = sensitiveRouterFields.has(name) || /(^|\\.)(password|sim_iccid|sim_imsi|msisdn|wlan_mac_address)$/i.test(name);
                    const redacted = Boolean(available && isSensitive);
                    const empty = available && (rawValue === '' || rawValue === null);
                    fields.push({
                        name,
                        available,
                        status: !available ? 'not_in_current_response' : (empty ? 'present_but_empty' : 'present'),
                        value: !available ? null : (redacted ? '[REDACTED]' : rawValue),
                        redacted
                    });
                    if (available) availableCount++; else missingCount++;
                }
                groups.push({ label: group.label, fields });
            }
            return {
                source_requests: ['zwrt_router.api / router_get_status_no_auth', 'zwrt_zte_mdm.api / get_sim_info_before', 'zte_nwinfo_api / nwinfo_get_netinfo', 'zwrt_wlan / report'],
                explanation: 'Fields absent from all current responses are listed with value=null and status=not_in_current_response; this does not prove router firmware lacks the endpoint.',
                summary: { available_fields: availableCount, not_in_current_response: missingCount },
                groups,
                endpoint_responses: redactRouterDebugValue(latestRouterData._ubus_responses || {})
            };
        }
        function getNestedValue(obj, path) {
            return path.split('.').reduce((value, key) => value && typeof value === 'object' ? value[key] : undefined, obj);
        }
        function hasNestedKey(obj, path) {
            const parts = path.split('.');
            let current = obj;
            for (const key of parts) {
                if (!current || typeof current !== 'object' || !Object.prototype.hasOwnProperty.call(current, key)) return false;
                current = current[key];
            }
            return true;
        }
        const routerFieldsAlreadyShown = new Set([
            'signalbar', 'nr5g_pci', 'nr5g_action_channel', 'nr5g_cell_id', 'network_type',
            'wan_active_band', 'nr5g_rsrp', 'nr5g_rsrq', 'nr5g_snr', 'nr5g_rssi',
            'lte_rsrp', 'lte_rsrq', 'lte_rssi', 'lte_snr', 'rssi', 'rscp', 'ecio'
        ]);
        const routerAdditionalLabels = {
            current_wan_status: 'Status WAN', current_wan_interface: 'Interface WAN',
            mwan_wanlan1_wan_ipaddr: 'IP WAN', ipv4_address: 'IP WAN IPv4',
            ipv4_gateway: 'Gateway WAN', ipv4_netmask: 'Subnet WAN',
            main2g_ssid: 'Nama Wi-Fi 2.4 GHz', main5g_ssid: 'Nama Wi-Fi 5 GHz',
            access_total_num: 'Total perangkat terhubung', wireless_num: 'Perangkat Wi-Fi terhubung',
            day_rx_bytes: 'Pemakaian harian — download (byte)', day_tx_bytes: 'Pemakaian harian — upload (byte)',
            month_rx_bytes: 'Pemakaian bulanan — download (byte)', month_tx_bytes: 'Pemakaian bulanan — upload (byte)',
            total_rx_bytes: 'Total download (byte)', total_tx_bytes: 'Total upload (byte)',
            real_rx_speed: 'Kecepatan download saat ini (B/s)', real_tx_speed: 'Kecepatan upload saat ini (B/s)',
            guest_num_24g: 'Tamu Wi-Fi 2.4 GHz', guest_num_5g: 'Tamu Wi-Fi 5 GHz'
        };
        const routerAdditionalAuthGroups = new Set([
            'Response sample ID 24', 'Response sample ID 25', 'Response sample ID 30',
            'Response sample ID 33', 'Response sample ID 35', 'Response sample ID 66',
            'Response sample ID 67'
        ]);
        function classifyRouterAdditionalField(key, manifestLabel) {
            if (/wan|ipv4|ipv6|gateway|netmask|dns|pppoe/i.test(key)) return 'WAN & Internet';
            if (/wifi|wlan|ssid|radio|wireless|guest|total_num|access_total|lan_num/i.test(key)) return 'Wi-Fi & pengguna';
            if (/day_|week_|month_|total_(rx|tx)|real_(rx|tx)|usage|limit|traffic/i.test(key)) return 'Pemakaian data';
            if (/sim|imsi|iccid|msisdn|pin|puk|carrier|operator/i.test(key)) return 'SIM';
            if (/signal|rsrp|rsrq|snr|rssi|band|cell|pci|arfcn|network|neighbor|nr5g|lte/i.test(key)) return 'Jaringan seluler';
            return (manifestLabel || 'Lainnya').replace(/Response sample ID /, 'Data router ');
        }
        // Persistent usage archive v3: calendar boundaries follow the device timezone.
        let dataUsageState={version:3,timezone:Intl.DateTimeFormat().resolvedOptions().timeZone||'local',locale:'id-ID',updated_at:null,last_snapshot:null,counter_offsets:{day:{rx:0,tx:0},month:{rx:0,tx:0},total:{rx:0,tx:0}},daily:{latest:null,last:null},monthly:{latest:null,last:null},total:{latest:null,last:null},rollover:{day:null,month:null},unallocated:[],recovery:{last_sync:null,missed_days:0,missed_months:0,counter_reset:false,data_gap:false},history:{speed:[],daily:[],monthly:[],total:[]}};
        let dataUsageFileLoaded=false,dataUsageSaveTimer=0,pendingUsageSnapshot=null;
        const usageAnimations={day:null,month:null},usageRenderers={};
        const USAGE_HISTORY_LIMITS={speed:30,daily:10080,monthly:24,total:10080},usageHistoryCharts={};
        const usageTracePlugin={id:'usageHistoryTrace',afterDatasetsDraw(chart){
            const datasets=chart.data.datasets||[],ctx=chart.ctx,now=performance.now();if(!chart.$usageStartedAt)chart.$usageStartedAt=now;
            const reduced=window.matchMedia?.('(prefers-reduced-motion: reduce)')?.matches,paused=usageHistoryAnimationPaused;
            const phase=paused?currentChartAnimPhase('usage',true):(reduced?20000:currentChartAnimPhase('usage',false));
            chart.$usageStartedAt=ensureChartAnimEpoch('usage');
            let progress=1,alpha=1,visible=true;
            if(!reduced){if(phase<1500){progress=0;alpha=phase/1500;}else if(phase<16500)progress=(phase-1500)/15000;else if(phase<18000)progress=1;else if(phase<19500){progress=1;alpha=1-(phase-18000)/1500;}else visible=false;}
            if(visible&&alpha>0)datasets.forEach((ds,index)=>{const points=(chart.getDatasetMeta(index)?.data||[]).filter(p=>p&&!p.skip);if(!points.length)return;const scaled=progress*Math.max(0,points.length-1),i=Math.min(points.length-1,Math.floor(scaled)),f=scaled-i,p0=points[i].getProps(['x','y','cp2x','cp2y'],true),p1=points[Math.min(i+1,points.length-1)].getProps(['x','y','cp1x','cp1y'],true),u=1-f,curve=[p0.cp2x,p0.cp2y,p1.cp1x,p1.cp1y].every(Number.isFinite),x=curve?u*u*u*p0.x+3*u*u*f*p0.cp2x+3*u*f*f*p1.cp1x+f*f*f*p1.x:p0.x+(p1.x-p0.x)*f,y=curve?u*u*u*p0.y+3*u*u*f*p0.cp2y+3*u*f*f*p1.cp1y+f*f*f*p1.y:p0.y+(p1.y-p0.y)*f,color=ds.borderColor||'#22d3ee',si=Math.min(points.length-1,i+(f>=.5?1:0));ctx.save();ctx.globalAlpha=alpha;ctx.beginPath();ctx.arc(x,y,4.5,0,Math.PI*2);ctx.fillStyle=color;ctx.shadowColor=color;ctx.shadowBlur=12;ctx.fill();ctx.shadowBlur=0;ctx.beginPath();ctx.arc(x,y,1.8,0,Math.PI*2);ctx.fillStyle='#fff';ctx.fill();const pointerOpacity=Number(historyPointerOpacity.usage)||0;if(pointerOpacity>0){ctx.globalAlpha=alpha*pointerOpacity;const raw0=Number(ds.data[i]),raw1=Number(ds.data[Math.min(i+1,ds.data.length-1)]),smoothValue=Number.isFinite(raw0)&&Number.isFinite(raw1)?raw0+(raw1-raw0)*f:ds.data[si],label=formatHistoryPointerDate(chart.$historySamples?.[si],String(chart.data.labels[si]||'—')),value=ds.$format?ds.$format(smoothValue):String(smoothValue),vl=(ds.label||'')+' '+value;ctx.font='600 9px system-ui,sans-serif';const w=Math.max(ctx.measureText(label).width,ctx.measureText(vl).width)+14,h=34,area=chart.chartArea||{left:0,right:chart.width,top:0,bottom:chart.height},bx=Math.max(area.left+2,Math.min(area.right-w-2,x-w/2)),by=y-h-10>=area.top?y-h-10:Math.min(area.bottom-h-2,y+10+index*h);ctx.fillStyle='rgba(2,6,23,.94)';ctx.strokeStyle=color;ctx.lineWidth=1;ctx.beginPath();ctx.rect(bx,by,w,h);ctx.fill();ctx.stroke();ctx.textAlign='left';ctx.textBaseline='top';ctx.fillStyle='#cbd5e1';ctx.fillText(label,bx+7,by+4);ctx.fillStyle='#fff';ctx.fillText(vl,bx+7,by+18);}ctx.restore();});
            if(!paused&&!reduced&&!chart.$usageFrame)chart.$usageFrame=requestAnimationFrame(()=>{chart.$usageFrame=0;if(chart.canvas?.isConnected&&!usageHistoryAnimationPaused)chart.draw();});
        }};

        function formatUsageBytes(v){let n=Math.max(0,Number(v)||0);if(n<1024)return Math.round(n)+' B';const u=['KB','MB','GB','TB','PB'];let i=-1;while(n>=1024&&i<u.length-1){n/=1024;i++;}return n.toFixed(2)+' '+u[i];}
        function usageDateKey(ts=Date.now()){const d=new Date(Number(ts)+7*3600000);return d.getUTCFullYear()+'-'+String(d.getUTCMonth()+1).padStart(2,'0')+'-'+String(d.getUTCDate()).padStart(2,'0');}
        function usageIsoWib(ts=Date.now()){return new Date(Number(ts)+7*3600000).toISOString().replace('Z','+07:00');}
        function usageDayDiff(a,b){if(!a||!b)return 0;return Math.round((Date.parse(a+'T00:00:00Z')-Date.parse(b+'T00:00:00Z'))/86400000);}
        function usageMonthDiff(a,b){if(!a||!b)return 0;const [ay,am]=a.split('-').map(Number),[by,bm]=b.split('-').map(Number);return (ay-by)*12+(am-bm);}
        function localUsageDateKey(){return usageDateKey();}
        function createUsageHistoryChart(id,kind,direction){const canvas=document.getElementById(id);if(!canvas||typeof Chart==='undefined')return null;const speed=kind==='speed',download=direction==='Download',fmt=speed?(v=>Number(v||0).toFixed(2)+' Mbps'):formatUsageBytes,color=download?'#38bdf8':'#a78bfa',chart=new Chart(canvas.getContext('2d'),{type:'line',data:{labels:[],datasets:[{label:direction,data:[],borderColor:color,backgroundColor:color+'22',borderWidth:2,fill:false,tension:.35,cubicInterpolationMode:'monotone',pointRadius:0,pointHitRadius:8}]},plugins:[usageTracePlugin],options:{responsive:true,maintainAspectRatio:false,animation:{duration:1800,easing:'easeOutCubic'},interaction:{intersect:false,mode:'index'},plugins:{legend:{display:false},tooltip:{callbacks:{title:c=>formatHistoryPointerDate(chart.$historySamples?.[c[0]?.dataIndex],c[0]?.label||''),label:c=>direction+': '+fmt(c.parsed.y)}}},scales:{x:{display:false},y:{grid:{color:'rgba(100,116,139,.18)'},ticks:{color:'#94a3b8',font:{size:8},maxTicksLimit:4,callback:v=>speed?Number(v).toFixed(1):formatUsageBytes(v)}}}}});chart.data.datasets[0].$format=fmt;chart.$historyPointerGroup="usage";return chart;}
 function ensureUsageHistoryCharts(){if(Object.keys(usageHistoryCharts).length)return;['speed','monthly','daily','total'].forEach(kind=>{usageHistoryCharts[kind+'Download']=createUsageHistoryChart('usage-chart-'+kind+'-download',kind,'Download');usageHistoryCharts[kind+'Upload']=createUsageHistoryChart('usage-chart-'+kind+'-upload',kind,'Upload');});}
 function usageSeries(kind){const h=dataUsageState.history||{},today=localUsageDateKey();let a=Array.isArray(h[kind])?h[kind]:[];if(kind==='speed')a=a.slice(-30);if(kind==='daily')a=a.filter(x=>x.date===today);if(kind==='monthly')a=a.slice(-12);if(kind==='total')a=a.slice(-500);return a;}
 function renderUsageHistoryCharts(){const root=document.getElementById('data-usage-history');if(!root||!root.isConnected||typeof Chart==='undefined')return;ensureUsageHistoryCharts();const kinds={speed:{items:usageSeries('speed'),x:x=>new Date(x.timestamp).toLocaleTimeString('id-ID',{timeZone:'Asia/Jakarta',hour:'2-digit',minute:'2-digit'}),d:'download_mbps',u:'upload_mbps'},monthly:{items:usageSeries('monthly'),x:x=>x.month||x.date,d:'download_bytes',u:'upload_bytes'},daily:{items:usageSeries('daily'),x:x=>new Date(x.timestamp).toLocaleTimeString('id-ID',{timeZone:'Asia/Jakarta',hour:'2-digit',minute:'2-digit'}),d:'download_bytes',u:'upload_bytes'},total:{items:usageSeries('total'),x:x=>new Date(x.timestamp).toLocaleDateString('id-ID',{timeZone:'Asia/Jakarta',day:'2-digit',month:'2-digit'})+' '+new Date(x.timestamp).toLocaleTimeString('id-ID',{timeZone:'Asia/Jakarta',hour:'2-digit',minute:'2-digit'}),d:'download_bytes',u:'upload_bytes'}};Object.entries(kinds).forEach(([kind,v])=>{const stride=Math.max(1,Math.ceil(v.items.length/500)),a=v.items.filter((x,i)=>i%stride===0);if(v.items.length&&a[a.length-1]!==v.items[v.items.length-1])a.push(v.items[v.items.length-1]);const labels=a.map(v.x);[['Download',v.d],['Upload',v.u]].forEach(([direction,key])=>{const chart=usageHistoryCharts[kind+direction];if(!chart)return;chart.$historySamples=a;chart.data.labels=labels;chart.data.datasets[0].data=a.map(x=>Number(x[key])||0);chart.update('none');});});const n=Object.values(kinds).reduce((sum,v)=>sum+v.items.length,0),status=document.getElementById('usage-history-status');if(status){const warning=(dataUsageState.unallocated||[]).length?' · Ada periode belum teralokasi':'',zone=' · WIB';status.textContent=(n?'Tersimpan lokal · '+n.toLocaleString('id-ID')+' sampel':'Menunggu data router…')+zone+warning;}}
 function appendUsageHistory(kind,sample,interval){if(!dataUsageState.history)dataUsageState.history={speed:[],daily:[],monthly:[],total:[]};const a=dataUsageState.history[kind]||(dataUsageState.history[kind]=[]),last=a[a.length-1],now=Number(sample.timestamp)||Date.now();if(last&&now-Number(last.timestamp)<interval)return;a.push(sample);const limit=USAGE_HISTORY_LIMITS[kind]||1000;if(a.length>limit)a.splice(0,a.length-limit);}
        function upsertUsageMonth(sample){const a=dataUsageState.history.monthly||(dataUsageState.history.monthly=[]),i=a.findIndex(x=>(x.month||x.date)===sample.date),entry={...sample,month:sample.date};if(i>=0)a[i]=entry;else a.push(entry);a.sort((x,y)=>String(x.month||x.date).localeCompare(String(y.month||y.date)));if(a.length>USAGE_HISTORY_LIMITS.monthly)a.splice(0,a.length-USAGE_HISTORY_LIMITS.monthly);}
        function markUsagePeriodIncomplete(period,date){const group=period==='day'?'daily':'monthly',bucket=dataUsageState[group];if(bucket?.latest?.date===date)bucket.latest.status='incomplete';if(bucket?.last?.date===date)bucket.last.status='incomplete';const a=dataUsageState.history?.[group]||[];a.forEach(x=>{if(x.date===date||x.month===date)x.status='incomplete';});}
        function addUsageGap(from,to,rx,tx,reason){if(!dataUsageState.unallocated)dataUsageState.unallocated=[];dataUsageState.unallocated.push({from,to,timestamp:Date.now(),download_bytes:Math.max(0,Number(rx)||0),upload_bytes:Math.max(0,Number(tx)||0),reason,status:'incomplete'});if(dataUsageState.unallocated.length>120)dataUsageState.unallocated.splice(0,dataUsageState.unallocated.length-120);dataUsageState.recovery.data_gap=true;}
        function recordUsageSpeed(down,up){if(!dataUsageFileLoaded)return;const now=Date.now(),sample={timestamp:now,download_mbps:Math.max(0,Number(down)||0)*8/1000000,upload_mbps:Math.max(0,Number(up)||0)*8/1000000};appendUsageHistory('speed',sample,1000);const speed=dataUsageState.history.speed;if(speed.length>30)speed.splice(0,speed.length-30);saveDataUsageFile();renderUsageHistoryCharts();}
        function updateUsagePeriod(period,date,rx,tx,now){const group=period==='day'?'daily':'monthly',bucket=dataUsageState[group],stamp={date,timestamp:now,download_bytes:rx,upload_bytes:tx,total_bytes:rx+tx,source:'router',status:'actual'};const previous=bucket.latest;if(previous&&previous.date!==date){if(!bucket.last||bucket.last.date!==previous.date||bucket.last.status!=='recovered')bucket.last=previous;dataUsageState.rollover[period]={pending:true,from_date:previous.date,to_date:date,from_total:Number(previous.total_bytes)||0,target_total:stamp.total_bytes};}else if(dataUsageState.rollover[period]?.pending)dataUsageState.rollover[period].target_total=stamp.total_bytes;bucket.latest=stamp;if(period==='month')upsertUsageMonth(stamp);else appendUsageHistory('daily',stamp,60000);}
        function reconcileUsageCounters(input){
            if(!dataUsageFileLoaded){pendingUsageSnapshot=input;return;}
            const fields=['dayRx','dayTx','monthRx','monthTx','totalRx','totalTx'];
            const vals=fields.map(key=>{const raw=input?.[key];if(raw===null||raw===undefined||raw===''||typeof raw==='boolean')return NaN;return Number(raw);});
            if(vals.some(value=>!Number.isFinite(value)||value<0))return;
            const [dayRx,dayTx,monthRx,monthTx,totalRx,totalTx]=vals;
            const now=Date.now(),date=usageDateKey(now),month=date.slice(0,7);
            const prev=dataUsageState.last_snapshot&&typeof dataUsageState.last_snapshot==='object'?dataUsageState.last_snapshot:null;
            const offsets=dataUsageState.counter_offsets||(dataUsageState.counter_offsets={});
            for(const group of ['day','month','total']){
                if(!offsets[group]||typeof offsets[group]!=='object')offsets[group]={rx:0,tx:0};
                for(const direction of ['rx','tx']){
                    const n=Number(offsets[group][direction]);
                    offsets[group][direction]=Number.isFinite(n)&&n>=0?n:0;
                }
            }
            const sameDay=!!prev&&prev.dayKey===date,sameMonth=!!prev&&prev.monthKey===month;
            const raw={day:{rx:dayRx,tx:dayTx},month:{rx:monthRx,tx:monthTx},total:{rx:totalRx,tx:totalTx}};
            const effective={day:{},month:{},total:{}},resetReasons=[];
            const previousEffective={day:{},month:{},total:{}};
            for(const group of ['day','month','total']){
                for(const direction of ['rx','tx']){
                    const saved=Number(prev?.effective?.[group]?.[direction]),oldRaw=Number(prev?.[group]?.[direction]);
                    previousEffective[group][direction]=Number.isFinite(saved)?saved:
                        Number.isFinite(oldRaw)?oldRaw+Number(offsets[group][direction]||0):0;
                }
            }
            const prevEffective=(group,direction)=>previousEffective[group][direction];
            for(const group of ['day','month','total']){
                const samePeriod=group==='day'?sameDay:group==='month'?sameMonth:!!prev;
                for(const direction of ['rx','tx']){
                    const current=raw[group][direction],oldRaw=Number(prev?.[group]?.[direction]);
                    let offset=samePeriod?Number(offsets[group][direction])||0:0;
                    if(samePeriod&&Number.isFinite(oldRaw)&&current<oldRaw){
                        offset=Math.max(offset,Math.max(0,prevEffective(group,direction)));
                        resetReasons.push(group.toUpperCase()+' '+direction.toUpperCase());
                    }
                    offsets[group][direction]=offset;
                    effective[group][direction]=current+offset;
                }
            }
            const counterReset=resetReasons.length>0;
            if(counterReset){
                dataUsageState.recovery.counter_reset=true;
                addUsageGap(prev?.dayKey||date,date,0,0,'Counter router turun pada '+[...new Set(resetReasons)].join(', ')+
                    '; offset lokal diterapkan agar total periode tidak mundur. Detail selama reset tetap tidak dapat dipastikan.');
                if(prev?.dayKey)markUsagePeriodIncomplete('day',prev.dayKey);
                if(prev?.monthKey)markUsagePeriodIncomplete('month',prev.monthKey);
            }
            if(prev&&!counterReset){
                const totalDeltaRx=Math.max(0,effective.total.rx-prevEffective('total','rx'));
                const totalDeltaTx=Math.max(0,effective.total.tx-prevEffective('total','tx'));
                const dayGap=usageDayDiff(date,prev.dayKey),monthGap=usageMonthDiff(month,prev.monthKey);
                if(monthGap===0&&dayGap>0){
                    const mdRx=effective.month.rx-prevEffective('month','rx'),mdTx=effective.month.tx-prevEffective('month','tx');
                    const missRx=mdRx-effective.day.rx,missTx=mdTx-effective.day.tx;
                    if(mdRx>=0&&mdTx>=0&&missRx>=0&&missTx>=0){
                        if(dayGap===1){
                            const rx=prevEffective('day','rx')+missRx,tx=prevEffective('day','tx')+missTx;
                            const recovered={date:prev.dayKey,timestamp:prev.timestamp,download_bytes:rx,upload_bytes:tx,total_bytes:rx+tx,source:'reconciled',status:'recovered'};
                            dataUsageState.daily.last=recovered;
                            const archive=dataUsageState.history.daily||(dataUsageState.history.daily=[]);
                            const index=archive.findIndex(item=>item.date===recovered.date);
                            if(index>=0)archive[index]=recovered;else archive.push(recovered);
                            if(archive.length>USAGE_HISTORY_LIMITS.daily)archive.splice(0,archive.length-USAGE_HISTORY_LIMITS.daily);
                        }else{
                            markUsagePeriodIncomplete('day',prev.dayKey);
                            addUsageGap(prev.dayKey,date,missRx,missTx,'Lebih dari satu pergantian hari; counter bulanan hanya memberi total gabungan.');
                        }
                    }else addUsageGap(prev.dayKey,date,Math.max(0,missRx),Math.max(0,missTx),'Counter bulanan tidak konsisten dengan counter harian.');
                }
                if(monthGap>0){
                    const tailRx=totalDeltaRx-effective.month.rx,tailTx=totalDeltaTx-effective.month.tx;
                    if(monthGap===1&&tailRx>=0&&tailTx>=0){
                        const rx=prevEffective('month','rx')+tailRx,tx=prevEffective('month','tx')+tailTx;
                        const recovered={date:prev.monthKey,timestamp:prev.timestamp,download_bytes:rx,upload_bytes:tx,total_bytes:rx+tx,source:'reconciled',status:'recovered'};
                        dataUsageState.monthly.last=recovered;upsertUsageMonth(recovered);
                    }else if(monthGap>1){
                        markUsagePeriodIncomplete('month',prev.monthKey);
                        addUsageGap(prev.monthKey,month,Math.max(0,tailRx),Math.max(0,tailTx),'Lebih dari satu pergantian bulan; total tidak dapat dibagi per bulan.');
                    }else addUsageGap(prev.monthKey,month,0,0,'Counter total/bulanan tidak konsisten; pemakaian bulan sebelumnya tidak dapat dipulihkan.');
                    if(dayGap>0){markUsagePeriodIncomplete('day',prev.dayKey);addUsageGap(prev.dayKey,date,0,0,'Rincian harian selama pergantian bulan tidak tersedia.');}
                }
            }
            updateUsagePeriod('day',date,effective.day.rx,effective.day.tx,now);
            updateUsagePeriod('month',month,effective.month.rx,effective.month.tx,now);
            const totalStamp={date:'lifetime',timestamp:now,download_bytes:effective.total.rx,upload_bytes:effective.total.tx,
                total_bytes:effective.total.rx+effective.total.tx,source:counterReset?'router · offset lokal':'router',
                status:counterReset?'adjusted':'actual'};
            if(dataUsageState.total.latest)dataUsageState.total.last=dataUsageState.total.latest;
            dataUsageState.total.latest=totalStamp;appendUsageHistory('total',totalStamp,300000);
            dataUsageState.last_snapshot={timestamp:now,iso:usageIsoWib(now),dayKey:date,monthKey:month,
                day:raw.day,month:raw.month,total:raw.total,effective};
            dataUsageState.recovery.last_sync=usageIsoWib(now);
            dataUsageState.recovery.missed_days=prev?Math.max(0,usageDayDiff(date,prev.dayKey)-1):0;
            dataUsageState.recovery.missed_months=prev?Math.max(0,usageMonthDiff(month,prev.monthKey)-1):0;
            saveDataUsageFile();renderUsageHistoryCharts();
        }
        function flushDataUsageFile(){if(!dataUsageFileLoaded)return;clearTimeout(dataUsageSaveTimer);dataUsageSaveTimer=0;dataUsageState.updated_at=usageIsoWib();const payload=JSON.stringify(dataUsageState);try{if(window.pywebview?.api?.save_data_usage_json)Promise.resolve(window.pywebview.api.save_data_usage_json(payload)).catch(e=>console.warn('data_usage.json:',e));else if(window.AndroidBridge?.saveDataUsageJson&&!window.AndroidBridge.saveDataUsageJson(payload))console.warn('Gagal menyimpan data_usage.json');}catch(e){console.warn('data_usage.json:',e);}}
        function saveDataUsageFile(){if(!dataUsageFileLoaded)return;clearTimeout(dataUsageSaveTimer);dataUsageSaveTimer=setTimeout(flushDataUsageFile,180);}
        window.addEventListener('pagehide',flushDataUsageFile);
        function isUsageValueVisible(el){if(!el||!el.isConnected||document.visibilityState==='hidden')return false;const r=el.getBoundingClientRect();return r.width>0&&r.height>0&&r.bottom>0&&r.top<innerHeight&&r.right>0&&r.left<innerWidth;}
        function animateUsageRollover(period){const roll=dataUsageState.rollover[period],renderer=usageRenderers[period];if(!roll?.pending||!renderer||!isUsageValueVisible(renderer.el)||usageAnimations[period])return;const anim={from:Math.max(0,Number(roll.from_total)||0),target:Math.max(0,Number(roll.target_total)||0),startedAt:0};usageAnimations[period]=anim;const tick=ts=>{if(!isUsageValueVisible(renderer.el)){usageAnimations[period]=null;return;}if(!anim.startedAt)anim.startedAt=ts;const p=Math.min(1,(ts-anim.startedAt)/3000),e=.5-Math.cos(Math.PI*p)/2;renderer.el.textContent=renderer.format(anim.from+(anim.target-anim.from)*e);if(p<1)requestAnimationFrame(tick);else{renderer.el.textContent=renderer.format(anim.target);dataUsageState.rollover[period].pending=false;usageAnimations[period]=null;saveDataUsageFile();}};renderer.el.textContent=renderer.format(anim.from);requestAnimationFrame(tick);}
        function renderUsagePeriodValue(period,el,total,fmt){if(!el)return;usageRenderers[period]={el,format:fmt};const roll=dataUsageState.rollover[period],target=Math.max(0,Number(total)||0);if(roll?.pending){roll.target_total=target;if(usageAnimations[period])usageAnimations[period].target=target;else animateUsageRollover(period);if(!usageAnimations[period])el.textContent=fmt(target);saveDataUsageFile();}else el.textContent=fmt(target);}
        async function loadDataUsageFile(){if(dataUsageFileLoaded)return;try{let stored={};if(window.pywebview?.api?.get_data_usage_json){const r=await window.pywebview.api.get_data_usage_json();if(!r?.success){const status=document.getElementById('usage-history-status');if(status)status.textContent='data_usage.json gagal dibaca; arsip lama dipertahankan.';console.warn('data_usage.json tidak dapat dibaca; arsip lama dipertahankan dan penulisan ditunda:',r?.error||'unknown error');return;}stored=r.data||{};}else if(window.AndroidBridge?.getDataUsageJson){stored=JSON.parse(window.AndroidBridge.getDataUsageJson()||'{}');}if(stored&&typeof stored==='object')dataUsageState={...dataUsageState,...stored,daily:{...dataUsageState.daily,...(stored.daily||{})},monthly:{...dataUsageState.monthly,...(stored.monthly||{})},total:{...dataUsageState.total,...(stored.total||{})},rollover:{...dataUsageState.rollover,...(stored.rollover||{})},recovery:{...dataUsageState.recovery,...(stored.recovery||{})},history:{...dataUsageState.history,...(stored.history||{}),speed:Array.isArray(stored.history?.speed)?stored.history.speed:[],daily:Array.isArray(stored.history?.daily)?stored.history.daily:[],monthly:Array.isArray(stored.history?.monthly)?stored.history.monthly:[],total:Array.isArray(stored.history?.total)?stored.history.total:[]}};if(!dataUsageState.daily.latest){const old=JSON.parse(safeStorage.getItem('ira_daily_usage_rollover_v1')||'null');if(old?.date&&Number.isFinite(Number(old.total)))dataUsageState.daily.latest={date:old.date,timestamp:Date.now(),download_bytes:0,upload_bytes:0,total_bytes:Number(old.total)};}}catch(e){const status=document.getElementById('usage-history-status');if(status)status.textContent='Gagal membaca data_usage.json; penulisan ditunda.';console.warn('Gagal memuat data_usage.json; penulisan ditunda agar arsip tidak tertimpa:',e);return;}if(!dataUsageState.history)dataUsageState.history={speed:[],daily:[],monthly:[],total:[]};if(!dataUsageState.unallocated)dataUsageState.unallocated=[];if(!dataUsageState.recovery)dataUsageState.recovery={last_sync:null,missed_days:0,missed_months:0,counter_reset:false,data_gap:false};if(!dataUsageState.counter_offsets||typeof dataUsageState.counter_offsets!=='object')dataUsageState.counter_offsets={day:{rx:0,tx:0},month:{rx:0,tx:0},total:{rx:0,tx:0}};for(const group of ['day','month','total']){if(!dataUsageState.counter_offsets[group]||typeof dataUsageState.counter_offsets[group]!=='object')dataUsageState.counter_offsets[group]={rx:0,tx:0};for(const direction of ['rx','tx']){const n=Number(dataUsageState.counter_offsets[group][direction]);dataUsageState.counter_offsets[group][direction]=Number.isFinite(n)&&n>=0?n:0;}}if(!dataUsageState.last_snapshot&&dataUsageState.total.latest&&dataUsageState.daily.latest&&dataUsageState.monthly.latest){const d=dataUsageState.daily.latest,m=dataUsageState.monthly.latest,t=dataUsageState.total.latest;dataUsageState.last_snapshot={timestamp:Number(t.timestamp)||Date.now(),iso:usageIsoWib(Number(t.timestamp)||Date.now()),dayKey:d.date,monthKey:m.date,day:{rx:Number(d.download_bytes)||0,tx:Number(d.upload_bytes)||0},month:{rx:Number(m.download_bytes)||0,tx:Number(m.upload_bytes)||0},total:{rx:Number(t.download_bytes)||0,tx:Number(t.upload_bytes)||0}};}const seed=(kind,items,key)=>{const list=dataUsageState.history[kind];items.filter(Boolean).forEach(item=>{const id=key(item);if(!list.some(x=>key(x)===id))list.push(item);});};seed('monthly',[dataUsageState.monthly.last,dataUsageState.monthly.latest].map(x=>x?{...x,month:x.date}:null),x=>x.month);seed('daily',[dataUsageState.daily.latest],x=>String(x.timestamp));seed('total',[dataUsageState.total.latest],x=>String(x.timestamp));dataUsageState.history.monthly.sort((a,b)=>String(a.month).localeCompare(String(b.month)));dataUsageState.version=3;dataUsageState.timezone='Asia/Jakarta';dataUsageState.locale='id-ID';dataUsageFileLoaded=true;if(pendingUsageSnapshot){const queued=pendingUsageSnapshot;pendingUsageSnapshot=null;reconcileUsageCounters(queued);}try{safeStorage.removeItem('ira_daily_usage_rollover_v1');}catch(_){}if('IntersectionObserver'in window){const observer=new IntersectionObserver(entries=>entries.forEach(e=>{if(e.isIntersecting)animateUsageRollover(e.target.id==='extra-day-usage'?'day':'month');}),{threshold:.25});['extra-day-usage','extra-month-usage'].forEach(id=>{const el=document.getElementById(id);if(el)observer.observe(el);});}saveDataUsageFile();}
        document.addEventListener('visibilitychange',()=>{if(document.visibilityState==='visible'){animateUsageRollover('day');animateUsageRollover('month');}});
        function renderRouterAdditionalData(data) {
            const loginNotice = document.getElementById('router-additional-login');
            const authenticated = data?._authenticated === true;
            let loginNeeded = false;
            const pick = (keys) => {
                for (const key of keys) {
                    if (!hasNestedKey(data || {}, key)) continue;
                    const value = getNestedValue(data || {}, key);
                    if (value !== null && value !== undefined && String(value).trim() !== '') return { value, key };
                }
                return null;
            };
            const setCard = (id, found, detailText, protectedData = true) => {
                const valueEl = document.getElementById(id);
                const detailEl = document.getElementById(id + '-detail');
                if (!valueEl) return;
                if (found) {
                    valueEl.textContent = String(found.value);
                    if (detailEl && detailText) detailEl.textContent = detailText;
                    return;
                }
                valueEl.textContent = protectedData && !authenticated ? 'Login untuk melihat' : 'Belum tersedia';
                if (detailEl) detailEl.textContent = protectedData && !authenticated
                    ? 'Login router diperlukan untuk meminta data ini'
                    : 'Router/firmware belum mengirimkan data ini';
                if (protectedData && !authenticated) loginNeeded = true;
            };
            setCard('extra-wan-ip', pick(['mwan_wanlan1_wan_ipaddr', 'ipv4_address']), 'Alamat IP dari jaringan operator');
            const gateway = pick(['mwan_wanlan1_wan_gateway']);
            const wanIpDetail = document.getElementById('extra-wan-ip-detail');
            if (gateway) {
                if (wanIpDetail) wanIpDetail.textContent = `Gateway: ${gateway.value}`;
            } else {
                if (wanIpDetail) wanIpDetail.textContent = authenticated ? 'Gateway belum tersedia' : 'Login router diperlukan untuk melihat gateway';
                if (!authenticated) loginNeeded = true;
            }
            const preferredDns = pick(['mwan_wanlan1_prefer_dns_auto']);
            const standbyDns = pick(['mwan_wanlan1_standby_dns_auto']);
            const selectedDns = preferredDns || standbyDns;
            setCard('extra-wan-dns', selectedDns,
                preferredDns
                    ? `DNS cadangan: ${standbyDns ? standbyDns.value : 'Belum tersedia'}`
                    : standbyDns
                        ? 'DNS utama kosong; menggunakan DNS cadangan'
                        : 'DNS utama dan cadangan router',
                true);
            const wifiField = key => pick([key])?.value;
            const wifiOn = wifiField('wifi_onoff');
            const wifiGlobal = wifiOn === undefined ? 'Status tidak tersedia' : (String(wifiOn) === '1' ? 'ON' : 'OFF');
            const bandStatus = key => {
                if (wifiOn !== undefined && String(wifiOn) !== '1') return 'OFF';
                const disabled = wifiField(key);
                if (disabled === undefined) return wifiGlobal;
                return String(disabled) === '1' ? 'OFF' : 'ON';
            };
            const authLabel = value => value === undefined ? '—' : String(value);
            const renderWifiBand = (band, ssidKey, authKey, disabledKey) => {
                const ssid = wifiField(ssidKey), auth = wifiField(authKey);
                const nameEl = document.getElementById('extra-wifi-' + band);
                const detailEl = document.getElementById('extra-wifi-' + band + '-detail');
                const statusEl = document.getElementById('extra-wifi-' + band + '-status');
                if (nameEl) nameEl.textContent = ssid === undefined ? (auth ? 'SSID tidak tersedia' : 'Menunggu…') : String(ssid);
                const status = bandStatus(disabledKey);
                if (statusEl) { const isOn = status === 'ON', isOff = status === 'OFF'; statusEl.className = 'wifi-status-pill ' + (isOn ? 'wifi-status-on' : isOff ? 'wifi-status-off' : 'wifi-status-unknown'); statusEl.textContent = isOn ? '✓ ON' : isOff ? '✕ OFF' : '—'; }
                const channel = wifiField('wifi_radio' + (band === '24' ? '2' : '5') + '_channel');
                const maxassoc = wifiField('wifi_radio' + (band === '24' ? '2' : '5') + '_maxassoc');
                if (detailEl) detailEl.textContent = 'Auth: ' + authLabel(auth) + '\\nChannel: ' + (channel ?? '—') + ' · Max. Association: ' + (maxassoc ?? '—');
            };
            renderWifiBand('24','main2g_ssid','main2g_authmode','radio2_disabled');
            renderWifiBand('5','main5g_ssid','main5g_authmode','radio5_disabled');
            const total = wifiField('access_total_num'), wireless = wifiField('wireless_num'), lan = wifiField('lan_num'), offline = wifiField('offline_num');
            const users = document.getElementById('extra-wifi-users'), usersDetail = document.getElementById('extra-wifi-users-detail');
            if (users) users.textContent = total === undefined ? '—' : String(total) + ' perangkat';
            if (usersDetail) usersDetail.textContent = 'Wi-Fi: ' + (wireless ?? '—') + ' · LAN: ' + (lan ?? '—') + ' · Offline: ' + (offline ?? '—');

            const formatBytes = (raw) => {
                const n = Number(raw);
                if (!Number.isFinite(n)) return String(raw);
                if (n < 1024) return `${Math.round(n)} B`;
                const units = ['KB', 'MB', 'GB', 'TB'];
                let amount = n, unit = -1;
                while (amount >= 1024 && unit < units.length - 1) { amount /= 1024; unit++; }
                return `${amount.toFixed(2)} ${units[unit]}`;
            };
            const setDirectionalDetail = (element, downloadText, uploadText) => {
                if (!element) return;
                element.replaceChildren();
                const download = document.createElement('span');
                download.className = 'text-sky-300';
                download.textContent = `↓ ${downloadText} download`;
                const separator = document.createTextNode('  ·  ');
                const upload = document.createElement('span');
                upload.className = 'text-violet-300';
                upload.textContent = `↑ ${uploadText} upload`;
                element.append(download, separator, upload);
            };
            const renderPeriod = (period, rxKey, txKey) => {
                const rx=pick([rxKey]),tx=pick([txKey]),valueEl=document.getElementById(`extra-${period}-usage`),detailEl=document.getElementById(`extra-${period}-detail`);
                if(rx||tx){const down=Math.max(0,Number(rx?.value||0)),up=Math.max(0,Number(tx?.value||0)),total=down+up;if(valueEl){if(period==='day'||period==='month')renderUsagePeriodValue(period,valueEl,total,formatBytes);else valueEl.textContent=formatBytes(total);}setDirectionalDetail(detailEl,rx?formatBytes(rx.value):'—',tx?formatBytes(tx.value):'—');}
                else{if(valueEl)valueEl.textContent=authenticated?'Belum tersedia':'Login untuk melihat';if(detailEl)detailEl.textContent=authenticated?'Data periode ini tidak dikirim router/firmware':'Login router diperlukan untuk meminta statistik';if(!authenticated)loginNeeded=true;}
            };
            const realRxSpeed = pick(['real_rx_speed']);
            const realTxSpeed = pick(['real_tx_speed']);
            const speedDownloadEl = document.getElementById('extra-realtime-download');
            const speedUploadEl = document.getElementById('extra-realtime-upload');
            const speedDetailEl = document.getElementById('extra-realtime-speed-detail');
            const toMbps = (bytesPerSecond) => {
                const value = Number(bytesPerSecond);
                return Number.isFinite(value) ? (value * 8 / 1000000).toFixed(2) : String(bytesPerSecond);
            };
            if (realRxSpeed || realTxSpeed) {
                recordUsageSpeed(realRxSpeed?.value || 0, realTxSpeed?.value || 0);
                if (speedDownloadEl) speedDownloadEl.textContent = realRxSpeed ? toMbps(realRxSpeed.value) : '—';
                if (speedUploadEl) speedUploadEl.textContent = realTxSpeed ? toMbps(realTxSpeed.value) : '—';
                if (speedDetailEl) speedDetailEl.textContent = `Mbps${!realRxSpeed || !realTxSpeed ? ' · sebagian nilai belum tersedia' : ''}`;
            } else {
                const unavailable = authenticated ? 'Belum tersedia' : 'Login untuk melihat';
                if (speedDownloadEl) speedDownloadEl.textContent = unavailable;
                if (speedUploadEl) speedUploadEl.textContent = unavailable;
                if (speedDetailEl) speedDetailEl.textContent = authenticated ? 'Router belum mengirim kecepatan realtime' : 'Login router diperlukan untuk meminta data';
                if (!authenticated) loginNeeded = true;
            }
reconcileUsageCounters({
                dayRx:pick(['day_rx_bytes'])?.value,dayTx:pick(['day_tx_bytes'])?.value,
                monthRx:pick(['month_rx_bytes'])?.value,monthTx:pick(['month_tx_bytes'])?.value,
                totalRx:pick(['total_rx_bytes'])?.value,totalTx:pick(['total_tx_bytes'])?.value
            });
                        renderPeriod('total', 'total_rx_bytes', 'total_tx_bytes');
            renderPeriod('day', 'day_rx_bytes', 'day_tx_bytes');
            renderPeriod('month', 'month_rx_bytes', 'month_tx_bytes');
            if (loginNotice) loginNotice.classList.toggle('hidden', !loginNeeded);
            renderUsageHistoryCharts();
            renderRouterInsights(data);
        }
        let persistedDeviceHistory = {};
        let persistedLanDevices = [];
        let persistedKeylogEvents = [];
        // Keep write permission independent: a failed keylog read must not block
        // a valid device archive (and vice versa), nor allow overwriting bad data.
        let monitoringFileWritable = {device:false,keylog:false};
        function saveMonitoringFile(kind, payload) {
            if (!monitoringFileWritable[kind]) return;
            const json = JSON.stringify(payload);
            try {
                if (window.pywebview?.api) {
                    const fn = kind === 'device' ? window.pywebview.api.save_device_json : window.pywebview.api.save_keylog_json;
                    if (typeof fn === 'function') Promise.resolve(fn(json))
                        .then(result => { if (result?.success === false) console.warn('Gagal menyimpan ' + kind + '.json:', result.error || 'backend menolak penyimpanan'); })
                        .catch(error => console.warn('Gagal menyimpan ' + kind + '.json:', error));
                } else if (window.AndroidBridge) {
                    const fn = kind === 'device' ? window.AndroidBridge.saveDeviceJson : window.AndroidBridge.saveKeylogJson;
                    if (typeof fn === 'function' && fn.call(window.AndroidBridge, json) === false) console.warn('Gagal menyimpan ' + kind + '.json');
                }
            } catch (error) { console.warn('Gagal menyimpan ' + kind + '.json:', error); }
        }
        async function loadMonitoringFiles() {
            let devices = {}, keylog = {};
            let deviceReadOk = false, keylogReadOk = false;
            try {
                if (window.pywebview?.api) {
                    const [d, k] = await Promise.all([
                        window.pywebview.api.get_device_json?.(),
                        window.pywebview.api.get_keylog_json?.()
                    ]);
                    deviceReadOk = d?.success === true && !!d.data && typeof d.data === 'object' && !Array.isArray(d.data);
                    keylogReadOk = k?.success === true && !!k.data && typeof k.data === 'object' && !Array.isArray(k.data);
                    if (deviceReadOk) devices = d.data;
                    else console.warn('device.json tidak dapat dibaca; penulisan file ini ditunda:', d?.error || 'hasil baca tidak valid');
                    if (keylogReadOk) keylog = k.data;
                    else console.warn('keylog.json tidak dapat dibaca; penulisan file ini ditunda:', k?.error || 'hasil baca tidak valid');
                } else if (window.AndroidBridge) {
                    try {
                        const raw = window.AndroidBridge.getDeviceJson?.();
                        if (typeof raw === 'string') { devices = JSON.parse(raw || '{}'); deviceReadOk = !!devices && typeof devices === 'object' && !Array.isArray(devices); }
                    } catch (error) { console.warn('device.json tidak dapat dibaca:', error); }
                    try {
                        const raw = window.AndroidBridge.getKeylogJson?.();
                        if (typeof raw === 'string') { keylog = JSON.parse(raw || '{}'); keylogReadOk = !!keylog && typeof keylog === 'object' && !Array.isArray(keylog); }
                    } catch (error) { console.warn('keylog.json tidak dapat dibaca:', error); }
                } else {
                    monitoringFileWritable = {device:false,keylog:false};
                    return false;
                }
                monitoringFileWritable = {device:deviceReadOk,keylog:keylogReadOk};
                if (deviceReadOk) {
                    persistedDeviceHistory = devices.devices && typeof devices.devices === 'object' && !Array.isArray(devices.devices) ? devices.devices : {};
                    persistedLanDevices = Array.isArray(devices.lan_devices) ? devices.lan_devices : [];
                }
                if (keylogReadOk) persistedKeylogEvents = Array.isArray(keylog.events) ? keylog.events.slice(-200) : [];
                if (!deviceReadOk || !keylogReadOk) {
                    console.warn('Histori monitoring yang berhasil dibaca tetap aktif; penulisan hanya diizinkan untuk file yang valid.', {deviceReadOk,keylogReadOk});
                    const status = document.getElementById('insight-device-count');
                    if (status) status.textContent = 'Sebagian histori monitoring tidak dapat dibaca; file terkait dilindungi dari penimpaan.';
                }
                return deviceReadOk && keylogReadOk;
            } catch (error) {
                monitoringFileWritable = {device:deviceReadOk,keylog:keylogReadOk};
                console.warn('Gagal memuat device.json/keylog.json; penulisan file yang belum tervalidasi ditunda:', error);
                return false;
            }
        }


        function renderRouterInsights(data){
            const el=id=>document.getElementById(id);
            const uptime=Number(data?.real_time);
            if(el('insight-wan-uptime')){
                if(Number.isFinite(uptime)&&uptime>=0){
                    let seconds=Math.floor(uptime);const days=Math.floor(seconds/86400);seconds%=86400;
                    const hours=Math.floor(seconds/3600);seconds%=3600;const minutes=Math.floor(seconds/60);seconds%=60;
                    el('insight-wan-uptime').textContent=(days?days+'h ':'')+hours+'j '+minutes+'m '+seconds+'d';
                }else el('insight-wan-uptime').textContent='—';
            }
            const routerValue=value=>value&&typeof value==='object'?(value.value??value.address??value.status??''):value;
            const wanRaw=String(routerValue(data?.current_wan_status)||'').trim();
            const wanState=normalizeWanConnectivity(wanRaw);
            const wanConnected=wanState===true;
            const towerAvailable=Number(data?.signalbar)>0;
            const internetAvailable=data?.internet_ok===true;
            const wanIp=String(routerValue(data?.mwan_wanlan1_wan_ipaddr)||routerValue(data?.ipv4_address)||'—');
            const dnsPrimary=String(routerValue(data?.mwan_wanlan1_prefer_dns_auto)||'');
            const dnsBackup=String(routerValue(data?.mwan_wanlan1_standby_dns_auto)||'');
            const interfaceName=String(routerValue(data?.current_wan_interface)||routerValue(data?.mwan_wanlan1_wan_ifname)||'—');
            const setWanText=(id,value)=>{const node=el(id);if(node)node.textContent=value||'—';};
            setWanText('insight-wan-diagnostic-status',wanRaw?(wanConnected?'Tersambung · '+wanRaw:'Tidak tersambung · '+wanRaw):'Status WAN tidak tersedia');
            setWanText('insight-wan-diagnostic-path',(towerAvailable?'Tower terdeteksi':'Tower tidak terdeteksi')+' · '+(internetAvailable?'Internet terjangkau':'Internet gagal/tidak terjangkau'));
            setWanText('insight-wan-diagnostic-session',data?._authenticated===true?'Sesi terautentikasi':'Login tambahan belum aktif');
            setWanText('insight-wan-diagnostic-ip',wanIp);
            setWanText('insight-wan-diagnostic-dns',(dnsPrimary||'—')+' / '+(dnsBackup||'—'));
            setWanText('insight-wan-diagnostic-interface',interfaceName);
            const diagnosis=wanState===null?'Status WAN tidak tersedia atau tidak dikenali; outage WAN tidak dapat divalidasi.':
                wanState===false?(towerAvailable?'Router melaporkan WAN terputus sementara tower masih terdeteksi.':'WAN dan telemetry tower sama-sama tidak tersedia; penyebab utama belum dapat dipisahkan.') :
                !towerAvailable?'Router melaporkan WAN tersambung, tetapi telemetry tower kosong; periksa konsistensi data radio.':
                !internetAvailable?'WAN dan tower tersedia, tetapi pemeriksaan internet gagal; kemungkinan gangguan berada di jalur upstream/DNS.':
                'WAN, tower, dan pemeriksaan internet terpantau normal.';
            setWanText('insight-wan-diagnostic-reason',diagnosis);
            setWanText('insight-wan-diagnostic-observed','Waktu observasi aplikasi: '+new Date().toLocaleString('id-ID'));
            const outageHistory=readLocalHistory('ira_auto_reconnect_history_v1');
            const latestOutage=outageHistory[0];
            const outageText=wanOutageStartedAt
                ?'Sedang berlangsung sejak '+new Date(wanOutageStartedAt).toLocaleString('id-ID')+' · '+(wanOutageReason||'Gangguan koneksi')
                :latestOutage
                    ?new Date(latestOutage.ended_at).toLocaleString('id-ID')+' · '+(latestOutage.reason||'Gangguan koneksi')+' · pulih setelah '+formatDurationMs(latestOutage.duration_ms)
                    :'Belum ada event outage yang tercatat selama aplikasi berjalan.';
            setWanText('insight-wan-diagnostic-outage',outageText);

            const r=data?._ubus_responses||{};
            const log=data?._router_log_insights||{};
            if(el('insight-log-status'))el('insight-log-status').textContent=log.available?'Key log terbaca':'Log tidak tersedia';
            if(el('insight-log-note'))el('insight-log-note').textContent=log.note||log.error||'Login router diperlukan.';
            const liveEvents=Array.isArray(log.events)?log.events.slice(-200):[];
            if(liveEvents.length){persistedKeylogEvents=liveEvents;saveMonitoringFile('keylog',{version:1,events:persistedKeylogEvents});}
            const events=(liveEvents.length?liveEvents:persistedKeylogEvents).slice(-200).reverse();
            if(el('insight-log-events'))el('insight-log-events').textContent=events.map(e=>(e.timestamp||'')+'\\n'+(e.type==='explicit_boot_marker'?'Boot marker':'Inisialisasi layanan')+'\\n'+(e.description||'')).join('\\n\\n')||'Tidak ada event yang dapat diklasifikasikan.';
            const onlineRoot=r['zwrt_router.api.router_wireless_access_list']||{};
            const offlineRoot=r['zwrt_router.api.router_offline_list']||{};
            const lanRoot=r['zwrt_router.api.router_get_modified_lan_hostname']||{};
            const rows=(value,keys)=>{
                const visited=new Set();
                const walk=(node,depth=0)=>{
                    if(node===null||node===undefined||depth>7)return [];
                    if(Array.isArray(node)){
                        const objects=node.filter(v=>v&&typeof v==='object'&&!Array.isArray(v));
                        // Some firmware wraps the client array in a one-item response array.
                        for(const child of objects){
                            if(keys.some(name=>Object.prototype.hasOwnProperty.call(child,name))){
                                const found=walk(child,depth+1);
                                if(found.length)return found;
                            }
                        }
                        if(objects.length)return objects;
                        for(const child of node){const found=walk(child,depth+1);if(found.length)return found;}
                        return [];
                    }
                    if(typeof node!=='object'||visited.has(node))return [];
                    visited.add(node);
                    for(const name of keys){
                        if(Object.prototype.hasOwnProperty.call(node,name)){
                            const found=walk(node[name],depth+1);
                            if(found.length)return found;
                        }
                    }
                    // Firmware revisions wrap the same list under result/data/response/payload.
                    for(const name of ['result','data','response','payload','list','info','value']){
                        if(Object.prototype.hasOwnProperty.call(node,name)){
                            const found=walk(node[name],depth+1);
                            if(found.length)return found;
                        }
                    }
                    return [];
                };
                return walk(value);
            };
            const online=rows(onlineRoot.wireless_access_list_info||onlineRoot,['wireless_access_list_info','devices','list','clients']);
            const offline=rows(offlineRoot.offline_list_info||offlineRoot,['offline_list_info','devices','list','clients']);
            const lan=rows(lanRoot.devices||lanRoot,['devices','list','clients']);
            const pick=(v,names)=>{for(const name of names){let value=v?.[name];if(value!==undefined&&value!==null&&typeof value==='object'&&!Array.isArray(value))value=value.value??value.address??value.name??value.mac??value.ip??'';if(value!==undefined&&value!==null&&String(value).trim()!=='')return value;}return '';};
            const macOf=v=>{
                const raw=String(pick(v,['mac_address','mac','macaddr','mac_addr','device_mac','station_mac'])||'').trim().toUpperCase();
                const compact=raw.replace(/[.:-]/g,'');
                if(!/^[0-9A-F]{12}$/.test(compact))return '';
                if(compact==='000000000000'||compact==='FFFFFFFFFFFF')return '';
                return compact.match(/.{2}/g).join(':');
            };
            const ipOf=v=>String(pick(v,['ip_address','ip','ipv4','ipaddr','address'])||'').trim();
            const nameOf=v=>String(pick(v,['hostname','host_name','device_name','name','client_name'])||'').trim();
            const key=v=>{
                const mac=macOf(v),ip=ipOf(v),name=nameOf(v).toLowerCase();
                return mac?'mac:'+mac:ip?'ip:'+ip:name?'host:'+name:'';
            };
            const storageKey='ira_router_connected_device_history_v1';let history={...persistedDeviceHistory};
            try{const legacy=JSON.parse(safeStorage.getItem(storageKey)||'{}');if(legacy&&typeof legacy==='object'&&!Array.isArray(legacy))history={...legacy,...history};}catch(_){}
            // Migrate legacy IP/hostname keys to stable MAC keys and merge duplicate records.
            const normalizedHistory={};
            for(const [oldId,old] of Object.entries(history)){
                if(!old||typeof old!=='object'||Array.isArray(old))continue;
                const mac=macOf(old),ip=ipOf(old),canonical=mac?'mac:'+mac:(oldId.startsWith('mac:')?oldId:ip?'ip:'+ip:oldId);
                const prior=normalizedHistory[canonical];
                if(!prior){normalizedHistory[canonical]=old;continue;}
                const first=[prior.first_seen,old.first_seen].filter(Boolean).sort()[0]||'';
                const last=[prior.last_seen,old.last_seen].filter(Boolean).sort().slice(-1)[0]||'';
                const names=[...(Array.isArray(prior.name_history)?prior.name_history:[]),...(Array.isArray(old.name_history)?old.name_history:[])];
                const uniqueNames=names.filter((item,index)=>item&&names.findIndex(x=>x?.name===item.name&&x?.changed_at===item.changed_at)===index).slice(-20);
                normalizedHistory[canonical]={...prior,...old,first_seen:first,last_seen:last,name_history:uniqueNames};
            }
            history=normalizedHistory;
            const current=new Map();
            const mergeCurrent=(v,status,source)=>{
                const mac=macOf(v),ip=ipOf(v);
                let id=mac?'mac:'+mac:key(v);if(!id)return;
                let previous=current.get(id),previousId=id;
                // IP is only a fallback bridge when at least one side has no MAC.
                // Two different valid MACs must never collapse just because DHCP reused an IP.
                if(!previous&&ip){
                    for(const [candidateId,candidate] of current){
                        const candidateMac=macOf(candidate);
                        if(ipOf(candidate)===ip&&(!mac||!candidateMac)){
                            previous=candidate;previousId=candidateId;break;
                        }
                    }
                }
                if(previous&&previousId!==id)current.delete(previousId);
                if(previous&&!mac)id=previousId;
                current.set(id,{...previous,...v,
                    mac_address:mac||previous?.mac_address||'',
                    ip_address:ip||previous?.ip_address||'',
                    hostname:nameOf(v)||previous?.hostname||'',
                    _status:status==='online'||previous?._status!=='online'?status:previous._status,
                    _source:source});
            };
            offline.forEach(v=>mergeCurrent(v,'offline','ZTE Wi-Fi offline list'));
            online.forEach(v=>mergeCurrent(v,'online','ZTE Wi-Fi connected list'));
            const lanByMac=new Map();
            lan.forEach(v=>{const mac=macOf(v);if(mac)lanByMac.set(mac,v);});
            // Endpoint ini berisi registry hostname LAN, bukan bukti bahwa client sedang online.
            // Gunakan hanya untuk memperkaya record Wi-Fi dengan MAC yang sama.
            for(const value of current.values()){
                const lanMatch=value.mac_address?lanByMac.get(value.mac_address):null;
                if(lanMatch){
                    const lanName=nameOf(lanMatch);
                    if((!value.hostname||value.hostname==='--')&&lanName)value.hostname=lanName;
                    value.lan_hostname=lanName||value.lan_hostname||'';
                    value.lan_registered=true;
                }
            }
            const nowMs=Date.now(),now=new Date(nowMs).toISOString();
            for(const [id,v] of current){
                const mac=macOf(v),ip=ipOf(v);
                let oldEntry=history[id]? [id,history[id]] : null;
                if(!oldEntry&&mac)oldEntry=Object.entries(history).find(([,item])=>macOf(item)===mac)||null;
                if(!oldEntry&&ip)oldEntry=Object.entries(history).find(([,item])=>ipOf(item)===ip&&(!mac||!macOf(item)))||null;
                const old=oldEntry?.[1]||{};
                const canonicalId=mac?'mac:'+mac:(macOf(old)?'mac:'+macOf(old):id);
                if(oldEntry&&oldEntry[0]!==canonicalId)delete history[oldEntry[0]];
                const access=String(pick(v,['access_time','last_access_time','connect_time'])||'');
                const validTime=access&&!access.startsWith('2000-01-01')&&!access.startsWith('1970-01-01');
                const hostname=(v.hostname&&v.hostname!=='--'?v.hostname:old.hostname)||'Unknown Device';
                const names=Array.isArray(old.name_history)?old.name_history.slice(-19):[];
                if(old.hostname&&hostname!=='Unknown Device'&&old.hostname!==hostname)names.push({name:hostname,changed_at:now});
                const previousObserved=Date.parse(old.last_observed||'');
                const observedGap=Number.isFinite(previousObserved)?nowMs-previousObserved:0;
                const measuredOnline=Number(old.detected_duration_ms)||0;
                const detectedDuration=measuredOnline+(old.status==='online'&&v._status==='online'&&observedGap>0&&observedGap<=15000?observedGap:0);
                const becameOffline=v._status==='offline'&&old.status==='online';
                history[canonicalId]={...old,mac_address:v.mac_address||old.mac_address||'',hostname,
                    ip_address:v.ip_address||old.ip_address||'',
                    interface_type:pick(v,['interface_type','connection_type','network_type','type'])||old.interface_type||'Wi-Fi',
                    band:pick(v,['band','wifi_band','frequency_band','radio'])||old.band||'',
                    address_source:pick(v,['address_source','ip_source'])||old.address_source||'',
                    first_seen:old.first_seen||(validTime?access:now),
                    last_seen:v._status==='online'?(validTime?access:now):(old.last_seen||''),
                    router_access_time:validTime?access:(old.router_access_time||''),
                    last_offline:pick(v,['offline_time','disconnect_time'])||(becameOffline?now:old.last_offline||''),
                    last_status_change:old.status!==v._status?now:(old.last_status_change||now),
                    status:v._status,last_observed:now,detected_duration_ms:detectedDuration,
                    name_history:names,lan_hostname:v.lan_hostname||old.lan_hostname||'',
                    lan_registered:!!(v.lan_registered||old.lan_registered),
                    source:v._source||old.source||'ZTE Wi-Fi'};
            }
            persistedDeviceHistory=history;
            if(lan.length)persistedLanDevices=lan.slice(0,128);
            try{safeStorage.setItem(storageKey,JSON.stringify(history));}catch(_){}
            saveMonitoringFile('device',{version:2,devices:history,lan_devices:persistedLanDevices});
            const entries=Object.entries(history).map(([id,v])=>({id,...v})).sort((a,b)=>(a.status==='online'?-1:0)-(b.status==='online'?-1:0)||(b.last_seen||'').localeCompare(a.last_seen||''));
            const lines=entries.slice(0,64).map(v=>{
                const state=v.status==='online'?'ONLINE':v.status==='offline'?'OFFLINE':'LAST KNOWN';
                const names=Array.isArray(v.name_history)&&v.name_history.length?'\\nNama sebelumnya: '+v.name_history.slice(-3).map(item=>item.name).join(' → '):'';
                return state+' · '+(v.hostname||'Unknown Device')+'\\nIP: '+(v.ip_address||'IP tidak tersedia')+'\\nMAC: '+(v.mac_address||'MAC tidak valid')+' · '+(v.band||v.interface_type||'Interface tidak diketahui')+'\\nFirst seen: '+(v.first_seen||'Tidak diketahui')+' · Last seen: '+(v.last_seen||'Tidak diketahui')+'\\nDurasi terdeteksi: '+formatDurationMs(v.detected_duration_ms||0)+(v.last_offline?'\\nOffline sejak: '+v.last_offline:'')+names;
            });
            const liveValues=[...current.values()];
            const onlineCount=liveValues.filter(v=>v._status==='online').length;
            const offlineCount=liveValues.filter(v=>v._status==='offline').length;
            const noLive=liveValues.length===0;
            if(el('insight-device-count'))el('insight-device-count').textContent=entries.length+' tersimpan · '+onlineCount+' online · '+offlineCount+' offline'+(noLive?' · tidak ada data live':'');
            const lanDisplay=lan.length?lan:persistedLanDevices;
            if(el('insight-device-list'))el('insight-device-list').textContent=(lines.join('\\n\\n')||'Belum ada histori perangkat Wi-Fi.')+(lanDisplay.length?'\\n\\nHostname LAN terdaftar (bukan daftar client aktif):\\n'+lanDisplay.map(v=>(nameOf(v)||'Unknown')+'\\nMAC: '+(macOf(v)||'MAC tidak tersedia')).join('\\n\\n'):'');
            // Ignore absent/blank router fields: Number(null) and Number('') are 0,
            // which previously produced false Quality Scores (often 100/100) for missing metrics.
            const scores=[];
            const add=(raw,min,max)=>{
                if(raw===null||raw===undefined||String(raw).trim()==='')return;
                const value=Number(raw);
                if(!Number.isFinite(value))return;
                const normalized=Math.max(0,Math.min(1,(value-min)/(max-min)));
                scores.push(Math.round(normalized*100));
            };
            add(data?.signalbar,0,5);
            add(data?.nr5g_rsrp,-120,-80);
            add(data?.nr5g_rsrq,-20,-8);
            add(data?.nr5g_snr,0,30);
            const q=scores.length?Math.max(0,Math.min(100,Math.round(scores.reduce((a,b)=>a+b,0)/scores.length))):null;
            const category=q===null?'Belum tersedia':q>=80?'Sangat Baik':q>=65?'Baik':q>=45?'Cukup':'Buruk';
            if(el('insight-quality-score'))el('insight-quality-score').textContent=q===null?'—':q+'/100';
            if(el('insight-quality-detail'))el('insight-quality-detail').textContent=scores.length+' metrik · '+category+' · estimasi aplikasi (bukan metrik resmi operator)';
            recordNetworkQualityHistory(q);renderAutoReconnectHistory();renderSpeedBenchmarkHistory();
        }
        function escapeRouterHtml(value){return String(value).replace(/[&<>"']/g,c=>({'&':'&amp;','<':'&lt;','>':'&gt;','"':'&quot;',"'":'&#39;'}[c]));}
        function renderRouterFieldInventory(data) {
            latestRouterData = (data && typeof data === 'object') ? data : {};
            renderRouterAdditionalData(latestRouterData);
        }

        function normalizeWanConnectivity(value) {
            const raw=value&&typeof value==='object'?(value.value??value.address??value.status??value.state??''):value;
            const text=String(raw??'').trim().toLowerCase().replace(/[\s-]+/g,'_');
            if(!text)return null;
            if(/^(0|false|down|offline|disconnected|not_connected)$/.test(text)||
                /disconnect|offline|no_connection|not_connected|wan_down|link_down/.test(text))return false;
            if(/^(1|true|up|online|connected|wan_up)$/.test(text)||
                /(connected|online|wan_up|link_up)/.test(text))return true;
            return null;
        }

        // Daily Uptime is accumulated only across consecutive, successful telemetry polls.
        // Gaps over two minutes are left unclassified instead of being guessed as uptime/downtime.
        const DAILY_UPTIME_KEY='ira_daily_uptime_history_v1',DAILY_UPTIME_DAYS=14,DAILY_UPTIME_MAX_GAP_MS=120000;
        let dailyUptimeLastSampleAt=0;
        let dailyUptimeHistory=readLocalHistory(DAILY_UPTIME_KEY).filter(item=>item&&/^\\d{4}-\\d{2}-\\d{2}$/.test(String(item.day||''))).slice(0,DAILY_UPTIME_DAYS);
        let dailyUptimeSaveTimer=0;
        function dailyUptimeDateParts(timestamp){
            const parts=new Intl.DateTimeFormat('en-CA',{year:'numeric',month:'2-digit',day:'2-digit'}).formatToParts(new Date(timestamp));
            const values=Object.fromEntries(parts.map(part=>[part.type,part.value]));
            return {key:values.year+'-'+values.month+'-'+values.day,
                nextMidnight:new Date(Number(values.year),Number(values.month)-1,Number(values.day)+1).getTime()};
        }
        function recordDailyUptimeSample(towerConnected,internetConnected,now=Date.now()){
            if(typeof towerConnected!=='boolean'||typeof internetConnected!=='boolean'||!Number.isFinite(now))return;
            if(!dailyUptimeLastSampleAt){dailyUptimeLastSampleAt=now;return;}
            const elapsed=now-dailyUptimeLastSampleAt;
            const start=dailyUptimeLastSampleAt;
            dailyUptimeLastSampleAt=now;
            if(elapsed<=0||elapsed>DAILY_UPTIME_MAX_GAP_MS)return;
            const isUp=towerConnected&&internetConnected;
            let cursor=start;
            while(cursor<now){
                const day=dailyUptimeDateParts(cursor);
                const segment=Math.max(0,Math.min(now,day.nextMidnight)-cursor);
                if(!segment)break;
                let record=dailyUptimeHistory.find(item=>item.day===day.key);
                if(!record){record={day:day.key,up_ms:0,down_ms:0,samples:0};dailyUptimeHistory.push(record);}
                record[isUp?'up_ms':'down_ms']+=segment;
                record.samples++;
                cursor+=segment;
            }
            dailyUptimeHistory.sort((a,b)=>a.day.localeCompare(b.day));
            dailyUptimeHistory=dailyUptimeHistory.slice(-DAILY_UPTIME_DAYS);
            try{safeStorage.setItem(DAILY_UPTIME_KEY,JSON.stringify(dailyUptimeHistory));}catch(error){
                if(window.__iraReportStartup)window.__iraReportStartup('daily_uptime_cache_write_failed','error='+(error?.message||error));
            }
            if(!dailyUptimeSaveTimer)dailyUptimeSaveTimer=setTimeout(()=>{
                dailyUptimeSaveTimer=0;
                if(historyFileLoaded)persistHistoryFile();
            },60000);
            if(window.__iraReportStartup)window.__iraReportStartup('daily_uptime_sampled',
                'day='+dailyUptimeDateParts(now).key+'; state='+(isUp?'up':'down')+
                '; interval_ms='+elapsed+'; days='+dailyUptimeHistory.length);
        }

        function updateUI(data) {
            const wanSafeRawKeys=['current_wan_status','wan_active_band','wan_active_channel','wan_active_cell','mwan_wanlan1_wan_ifname','mwan_wanlan1_wan_ipaddr','mwan_wanlan1_wan_netmask','mwan_wanlan1_wan_gateway','mwan_wanlan1_prefer_dns_auto','mwan_wanlan1_standby_dns_auto','mwan_wanlan1_status','mwan_wanlan1_link_mode','network_type','signalbar','nr5g_rsrp','nr5g_rssi','nr5g_rsrq','nr5g_snr','nr5g_pci','nr5g_cell_id'];
            latestWanDiagnosticRaw={};
            for(const key of wanSafeRawKeys){const value=data?.[key];if(['string','number','boolean'].includes(typeof value))latestWanDiagnosticRaw[key]=typeof value==='string'?value.slice(0,180):value;}
            const now = new Date();
            const clockParts = new Intl.DateTimeFormat('en-GB', {
                hour: '2-digit', minute: '2-digit',
                second: '2-digit', hourCycle: 'h23'
            }).formatToParts(now);
            const clock = Object.fromEntries(clockParts.map(part => [part.type, part.value]));
            const nowTime = `${clock.hour}:${clock.minute}:${clock.second}`;

            const parsedSignalBar = Number.parseInt(data.signalbar, 10);
            const rawTowerConnected = Number.isFinite(parsedSignalBar) && parsedSignalBar > 0;
            const rawInternetOk = data.internet_ok === true;
            const rawWanConnected = normalizeWanConnectivity(data.current_wan_status);
            if (rawTowerConnected) recordSignalSample(data);

            // WAN status is router-reported telemetry. Treat explicit WAN-down as its own
            // failure class; never infer it from a failed internet probe alone.
            if(rawWanConnected!==null){
                if(wasWanConnected===null){
                    wasWanConnected=rawWanConnected;
                    wanSuccessCount=rawWanConnected?1:0;
                    wanFailCount=rawWanConnected?0:1;
                    if(!rawWanConnected&&rawTowerConnected){
                        recordWanOutageStart('WAN dilaporkan terputus oleh router');
                        addHistoryLog('WAN Terputus',nowTime,'Tower masih terdeteksi; current_wan_status melaporkan WAN down.');
                    }
                }else if(rawWanConnected){
                    wanSuccessCount++;wanFailCount=0;
                    if(!wasWanConnected&&wanSuccessCount>=3){
                        wasWanConnected=true;
                        addHistoryLog('WAN Kembali Normal',nowTime);
                        if(rawInternetOk&&wasInternetOk===true&&wanOutageStartedAt)recordWanReconnect();
                    }
                }else{
                    wanFailCount++;wanSuccessCount=0;
                    if(wasWanConnected&&wanFailCount>=3){
                        wasWanConnected=false;
                        if(rawTowerConnected){
                            recordWanOutageStart('WAN terputus menurut telemetry router');
                            addHistoryLog('WAN Terputus',nowTime,'Tower masih terdeteksi; router melaporkan WAN disconnected.');
                        }
                    }
                }
            }

            const towerStatusEl = document.getElementById('tower-status-val');
            const internetStatusEl = document.getElementById('internet-status-val');
            const floatingAlert = document.getElementById('floating-alert');

            // First sample establishes baseline without a false "recovered" alert.
            if (wasConnected === null) {
                wasConnected = rawTowerConnected;
                wasInternetOk = rawTowerConnected && rawInternetOk;
                towerSuccessCount = rawTowerConnected ? 1 : 0;
                towerFailCount = rawTowerConnected ? 0 : 1;
                internetSuccessCount = wasInternetOk ? 1 : 0;
                internetFailCount = wasInternetOk ? 0 : 1;
                if (wasConnected && wasInternetOk && wanOutageStartedAt) {
                    // Menutup outage yang sebelumnya tersimpan bila koneksi sudah pulih saat aplikasi dibuka lagi.
                    recordWanReconnect();
                    addHistoryLog('Internet Kembali Normal', nowTime, 'Koneksi sudah pulih saat aplikasi kembali dijalankan.');
                    playAlertSound('internet_normal');
                    showConnectionNotice('recovered', '✅ INTERNET KEMBALI NORMAL.', 9000);
                }
                if (!wasConnected) {
                    towerIssueNotified = true; recordWanOutageStart('Tower tidak terdeteksi');
                    notifyIssue('tower', '⚠️ GANGGUAN TOWER: sinyal tower tidak terdeteksi.');
                } else if (!wasInternetOk && rawWanConnected !== false) {
                    internetIssueNotified = true; recordWanOutageStart('Tower tersambung, internet gagal');
                    notifyIssue('internet', '🌐 GANGGUAN INTERNET: tower tersambung, akses internet gagal.');
                }
            } else {
                // Require repeated readings before changing state; this prevents transient request
                // failures from alternating between "gangguan" and "kembali normal".
                if (rawTowerConnected) {
                    towerSuccessCount++;
                    towerFailCount = 0;
                    if (!wasConnected && towerSuccessCount >= 3) {
                        wasConnected = true;
                        closeIssuePopup('tower');
                        addHistoryLog('Tower Kembali Normal', nowTime);
                        playAlertSound('tower_normal');
                        if (towerIssueNotified) {
                            showConnectionNotice('recovered', '✅ TOWER KEMBALI NORMAL.', 9000);
                        }
                        towerIssueNotified = false;
                    }
                } else {
                    towerFailCount++;
                    towerSuccessCount = 0;
                    if (wasConnected && towerFailCount >= 3) {
                        wasConnected = false;
                        wasInternetOk = false;
                        addHistoryLog('Tower Terputus', nowTime, issueNote('tower'));
                        recordWanOutageStart('Tower terputus');
                        towerIssueNotified = true;
                        notifyIssue('tower', '⚠️ GANGGUAN TOWER: koneksi tower terputus.');
                    }
                }

                if (!wasConnected) {
                    wasInternetOk = false;
                    // Start a fresh internet-failure debounce after the tower is back.
                    internetFailCount = 0;
                    internetSuccessCount = 0;
                } else if (rawWanConnected === false) {
                    // WAN-down is the primary cause; do not emit a second generic internet outage.
                    internetFailCount = 0;
                    internetSuccessCount = 0;
                } else if (rawInternetOk) {
                    internetSuccessCount++;
                    internetFailCount = 0;
                    if (!wasInternetOk && internetSuccessCount >= 3) {
                        wasInternetOk = true;
                        closeIssuePopup('internet');
                        const hadWanOutage = !!wanOutageStartedAt;
                        recordWanReconnect();
                        if (internetIssueNotified || hadWanOutage) {
                            addHistoryLog('Internet Kembali Normal', nowTime);
                            playAlertSound('internet_normal');
                            showConnectionNotice('recovered', '✅ INTERNET KEMBALI NORMAL.', 9000);
                        }
                        internetIssueNotified = false;
                    }
                } else {
                    internetFailCount++;
                    internetSuccessCount = 0;
                    if (internetFailCount >= 3 && !internetIssueNotified) {
                        wasInternetOk = false;
                        internetIssueNotified = true;
                        addHistoryLog('Internet Bermasalah', nowTime, issueNote('internet'));
                        recordWanOutageStart('Internet bermasalah');
                        notifyIssue('internet', '🌐 GANGGUAN INTERNET: tower aktif, tetapi akses internet gagal.');
                    }
                }
            }

            // Keep the visible state tied to the debounced state, not one transient request.
            const isConnected = wasConnected === true;
            const internetOk = isConnected && wasInternetOk === true;
            recordDailyUptimeSample(wasConnected===null?null:isConnected,wasConnected===null?null:internetOk);
            const wanStatusSignature=JSON.stringify([isConnected,wasWanConnected,internetOk]);
            if(wanStatusSignature!==lastWanDiagnosticStatusSignature){lastWanDiagnosticStatusSignature=wanStatusSignature;recordWanDiagnosticEvent('status_changed',{status:wanStatusSignature,reason:'debounced_telemetry_transition'});}

            if (!isConnected) {
                towerStatusEl.innerText = 'Terputus';
                towerStatusEl.className = 'text-[11px] font-bold text-orange-500 mt-0.5 truncate';
                internetStatusEl.innerText = 'Tidak tersedia';
                internetStatusEl.className = 'text-[11px] font-bold text-orange-500 mt-0.5 truncate';
            } else {
                towerStatusEl.innerText = 'Tersambung';
                towerStatusEl.className = 'text-[11px] font-bold text-emerald-400 mt-0.5 truncate';
                if (internetOk) {
                    internetStatusEl.innerText = 'Normal';
                    internetStatusEl.className = 'text-[11px] font-bold text-emerald-400 mt-0.5 truncate';
                } else {
                    internetStatusEl.innerText = 'Bermasalah';
                    internetStatusEl.className = 'text-[11px] font-bold text-orange-500 mt-0.5 truncate';
                }
            }

            // This card reports the router's own WAN status, not a ping-derived status.
            const routerWanValue = data.current_wan_status && typeof data.current_wan_status === 'object'
                ? (data.current_wan_status.value ?? data.current_wan_status.address ?? data.current_wan_status.status ?? data.current_wan_status.state ?? '')
                : data.current_wan_status;
            const routerWanRaw = String(routerWanValue || '').trim();
            const routerWanState = normalizeWanConnectivity(data.current_wan_status);
            const routerWanCode = routerWanRaw.toLowerCase();
            towerStatusEl.title = routerWanRaw ? `current_wan_status: ${routerWanRaw}` : 'Menunggu current_wan_status dari router';
            if (routerWanState === true) {
                towerStatusEl.innerText = routerWanCode.includes('ipv4') ? 'Tersambung (IPv4)' :
                    (routerWanCode.includes('ipv6') ? 'Tersambung (IPv6)' : 'Tersambung');
                towerStatusEl.className = 'text-[11px] font-bold text-emerald-400 mt-0.5 truncate';
            } else if (routerWanState === false) {
                towerStatusEl.innerText = 'WAN Terputus';
                towerStatusEl.className = 'text-[11px] font-bold text-orange-500 mt-0.5 truncate';
            } else {
                towerStatusEl.innerText = routerWanRaw || 'Status WAN belum tersedia';
                towerStatusEl.className = 'text-[11px] font-bold text-amber-300 mt-0.5 truncate';
            }

            let rsrp, rssi, rsrq, sinr;
            if (!isConnected) {
                rsrp = -120;
                rssi = -120;
                rsrq = -120;
                sinr = 0;
            } else {
                rsrp = parseFloat(data.nr5g_rsrp) || 0;
                rssi = parseFloat(data.nr5g_rssi) || 0;
                rsrq = parseFloat(data.nr5g_rsrq) || 0;
                sinr = parseFloat(data.nr5g_snr) || 0;
            }

            document.getElementById('val-rsrp').innerText = rsrp + ' dBm';
            document.getElementById('val-rssi').innerText = rssi + ' dBm';
            document.getElementById('val-rsrq').innerText = rsrq + ' dB';
            document.getElementById('val-sinr').innerText = sinr + ' dB';

            function applyStatus(prefix, type, val) {
                let status = getStatusInfo(type, val, isConnected);
                document.getElementById(`text-${prefix}`).innerText = status.text;
                document.getElementById(`text-${prefix}`).className = `font-semibold ${status.textCol}`;
                document.getElementById(`dot-${prefix}`).className = `h-1.5 w-1.5 rounded-full ${status.color}`;
            }

            applyStatus('rsrp', 'rsrp', rsrp);
            applyStatus('rssi', 'rssi', rssi);
            applyStatus('rsrq', 'rsrq', rsrq);
            applyStatus('sinr', 'sinr', sinr);

            // Smooth chart animation update
            function updateChartData(chart, val) {
                while (chart.data.labels.length >= maxDataPoints) {
                    chart.data.labels.shift();
                    chart.data.datasets[0].data.shift();
                }
                chart.data.labels.push(nowTime);
                chart.data.datasets[0].data.push(val);
                applyDynamicYAxis(chart);
                refreshChart(chart);
            }

            updateChartData(chartRsrp, rsrp);
            updateChartData(chartRssi, rssi);
            updateChartData(chartRsrq, rsrq);
            updateChartData(chartSinr, sinr);

            // Static info without animations
            document.getElementById('info-pci').innerText = data.nr5g_pci || '-';
            updateArfcnInfo(data.nr5g_action_channel);
            document.getElementById('info-cellid').innerText = data.nr5g_cell_id || '-';
            document.getElementById('info-nettype').innerText = data.network_type || '-';
            document.getElementById('info-signalbar').innerText = (data.signalbar || '0') + ' / 3';
            document.getElementById('info-band').innerText = data.wan_active_band || '-';
            renderRouterFieldInventory(data);

            let connEl = document.getElementById('status-conn');
            refreshIssueElapsed();
            connEl.innerText = `Terakhir: ${nowTime}`;
            connEl.className = "text-[11px] font-medium bg-emerald-950/40 border border-emerald-500/30 text-emerald-400 px-3 py-1 rounded-xl shadow-inner";
        }

        function formatWibDateTime(value = new Date()) {
            const date = value instanceof Date ? value : new Date(value);
            if (Number.isNaN(date.getTime())) return '';
            const zone = Intl.DateTimeFormat().resolvedOptions().timeZone || 'UTC';
            const localParts = new Intl.DateTimeFormat('id-ID', {
                day:'2-digit', month:'short', year:'numeric', hour:'2-digit',
                minute:'2-digit', second:'2-digit', hourCycle:'h23'
            }).format(date).replace(',', '');
            let label = zone;
            if (zone === 'Asia/Jakarta') label = 'WIB';
            else if (zone === 'Asia/Makassar' || zone === 'Asia/Ujung_Pandang') label = 'WITA';
            else if (zone === 'Asia/Jayapura') label = 'WIT';
            else label = new Intl.DateTimeFormat('en-US', {timeZoneName:'short'}).formatToParts(date).find(x => x.type === 'timeZoneName')?.value || zone;
            const local = localParts + ' ' + label;
            if (label === 'WIB') return local;
            const wib = new Intl.DateTimeFormat('id-ID', {
                timeZone:'Asia/Jakarta', day:'2-digit', month:'short', year:'numeric',
                hour:'2-digit', minute:'2-digit', second:'2-digit', hourCycle:'h23'
            }).format(date).replace(',', '') + ' WIB';
            return local + ' | ' + wib;
        }

        const diagnosticErrors = [];
        function sanitizeDiagnosticText(value) {
            return String(value ?? '').slice(0, 2000)
                .replace(/(password|token|cookie|authorization|secret|api[_-]?key)(\\s*[=:]\\s*)["']?[^,\\s"'&}]+/gi, '$1$2[REDACTED]')
                .replace(/Bearer\\s+[A-Za-z0-9._~+/-]+=*/gi, 'Bearer [REDACTED]');
        }
        window.addEventListener('error', event => {
            diagnosticErrors.push({ time: formatWibDateTime(), type: 'error', message: sanitizeDiagnosticText(event.message || 'Unknown JS error'), source: sanitizeDiagnosticText(event.filename || ''), line: event.lineno || 0 });
            if (diagnosticErrors.length > 200) diagnosticErrors.shift();
        });
        window.addEventListener('unhandledrejection', event => {
            diagnosticErrors.push({ time: formatWibDateTime(), type: 'unhandledrejection', message: sanitizeDiagnosticText(event.reason || 'Unknown rejection') });
            if (diagnosticErrors.length > 200) diagnosticErrors.shift();
        });
        // console.error juga ikut tercatat: banyak kegagalan API/jaringan hanya dilaporkan lewat console.error.
        const nativeConsoleError = console.error.bind(console);
        console.error = function(...args) {
            try {
                const text = args.map(item => {
                    if (item && item.stack) return String(item.stack);
                    if (item !== null && typeof item === 'object') { try { return JSON.stringify(item); } catch (error) { return String(item); } }
                    return String(item);
                }).join(' ');
                diagnosticErrors.push({ time: formatWibDateTime(), type: 'console.error', message: sanitizeDiagnosticText(text).slice(0, 800) });
                if (diagnosticErrors.length > 200) diagnosticErrors.shift();
            } catch (error) { /* pencatatan tidak boleh mengganggu aplikasi */ }
            nativeConsoleError(...args);
        };
        function setExportStatus(message, isError = false) {
            // Banner tertutup oleh jendela Pengaturan, jadi hasil juga ditulis di dekat tombol.
            const el = document.getElementById('export-status');
            if (el) {
                el.innerText = message;
                el.className = 'text-[10px] min-h-[14px] break-all ' + (isError ? 'text-orange-400' : 'text-emerald-400');
            }
        }

        async function exportDiagnosticLogs() {
            const report = {
                app: 'IRA ZTE MC8501 5G Live Signal Charts',
                version: typeof APP_VERSION_JS !== 'undefined' ? APP_VERSION_JS : 'unknown',
                exported_at: formatWibDateTime(),
                platform: navigator.userAgent,
                page_url: location.href,
                status: {
                    connection: document.getElementById('status-conn')?.innerText || 'unknown',
                    tower: document.getElementById('tower-status-val')?.innerText || 'unknown',
                    internet: document.getElementById('internet-status-val')?.innerText || 'unknown'
                },
                router_field_manifest: buildRouterManifestDebugSnapshot(),
                telemetry: {
                    signalbar: document.getElementById('info-signalbar')?.innerText || 'unknown',
                    network_type: document.getElementById('info-nettype')?.innerText || 'unknown',
                    pci: document.getElementById('info-pci')?.innerText || 'unknown',
                    cell_id: document.getElementById('info-cellid')?.innerText || 'unknown',
                    nr_arfcn: (document.getElementById('info-arfcn')?.innerText || 'unknown') + ' | ' + (document.getElementById('info-arfcn-freq')?.innerText || 'unknown')
                },
                connection_history: Array.isArray(connectionHistory) ? connectionHistory.slice(0, 300) : [],
                signal_history: signalHistory.slice(-15),
                popup_preferences: {
                    suppress_tower_popup: safeStorage.getItem('suppress_tower_popup') === 'true',
                    suppress_internet_popup: safeStorage.getItem('suppress_internet_popup') === 'true'
                },
                javascript_errors: diagnosticErrors.slice(-200),
                settings: {
                    router_poll_interval_ms: safeStorage.getItem('router_freq') || 'default',
                    ping_interval_ms: safeStorage.getItem('router_ping_freq') || 'auto',
                    theme: safeStorage.getItem('router_theme') || 'default'
                },
                client_diagnostic_state: {
                    wan_outage_started_at: wanOutageStartedAt || null,
                    wan_outage_reason: wanOutageReason || null,
                    wan_reconnect_history: readLocalHistory('ira_auto_reconnect_history_v1').slice(0, 100),
                    history_persistence: typeof historyPersistenceDebug !== 'undefined' ? historyPersistenceDebug : null,
                    startup_events: Array.isArray(window.__iraStartupDiagnostics) ? window.__iraStartupDiagnostics.slice(-300) : []
                },
                note: 'Router field manifest includes every known field and its availability from the WAN, SIM, signal, and WLAN requests; sensitive identifiers/credentials are redacted. Values absent from all current responses are exported as null.'
            };
            try {
                if (window.pywebview?.api?.get_wan_diagnostics) {
                    const stored = await window.pywebview.api.get_wan_diagnostics();
                    report.wan_diagnostics = stored?.data || {schema_version:1,events:[]};
                    report.wan_diagnostics_status = {success:!!stored?.success,error:stored?.error||null};
                } else if (window.AndroidBridge?.getWanDiagnosticsJson) {
                    report.wan_diagnostics = JSON.parse(window.AndroidBridge.getWanDiagnosticsJson() || '{"schema_version":1,"events":[]}');
                    report.wan_diagnostics_status = {success:!report.wan_diagnostics.read_error,error:report.wan_diagnostics.read_error||null};
                } else {
                    report.wan_diagnostics = {schema_version:1,events:[]};
                    report.wan_diagnostics_status = {success:false,error:'Native WAN diagnostics bridge unavailable'};
                }
            } catch(error) {
                report.wan_diagnostics_status = {success:false,error:String(error?.message||error)};
            }
            const json = JSON.stringify(report, null, 2);
            try {
                if (window.pywebview && window.pywebview.api) {
                    if (typeof window.pywebview.api.export_diagnostic_logs !== 'function') {
                        setExportStatus('Fitur ekspor belum siap. Coba lagi beberapa detik lagi.', true);
                        return;
                    }
                    setExportStatus('Memilih lokasi penyimpanan…');
                    const result = await window.pywebview.api.export_diagnostic_logs(json);
                    if (result && result.success) {
                        const where = result.path || '';
                        setExportStatus((result.fallback ? 'Dialog simpan tidak tersedia, log disimpan otomatis di: ' : 'Log disimpan di: ') + where);
                        showConnectionNotice('info', '📄 Log debug disimpan.', 6000);
                    } else if (result && result.cancelled) {
                        setExportStatus('Ekspor dibatalkan.');
                    } else {
                        setExportStatus('Gagal ekspor log: ' + ((result && result.error) || 'penyebab tidak diketahui'), true);
                        showConnectionNotice('issue', 'Gagal ekspor log.', 6000);
                    }
                    return;
                }
                if (window.AndroidBridge?.exportDiagnosticLogs) {
                    window.AndroidBridge.exportDiagnosticLogs(json);
                    return;
                }
                const blob = new Blob([json], {type: 'application/json;charset=utf-8'});
                const url = URL.createObjectURL(blob);
                const link = document.createElement('a');
                link.href = url;
                link.download = 'ira-zte-diagnostic-' + new Date().toLocaleString('sv-SE').replace(/[ :]/g, '-') + '.json';
                link.click();
                setTimeout(() => URL.revokeObjectURL(url), 1000);
            } catch (error) {
                setExportStatus('Gagal ekspor log: ' + String(error), true);
                showConnectionNotice('issue', 'Gagal ekspor log: ' + String(error), 8000);
            }
        }

        async function fetchTelemetry() {
            const connEl = document.getElementById('status-conn');
            const setConnectionStatus = (message, failed = false) => {
                connEl.innerText = message;
                connEl.className = failed
                    ? "text-[11px] font-medium bg-red-950/40 border border-red-500/30 text-red-400 px-3 py-1 rounded-xl shadow-inner"
                    : "text-[11px] font-medium bg-slate-900 border border-slate-800 px-3 py-1 rounded-xl text-slate-400 shadow-inner";
            };
            try {
                if (!window.pywebview || !window.pywebview.api || typeof window.pywebview.api.get_router_data !== 'function') {
                    throw new Error('Bridge pywebview belum siap / API get_router_data tidak tersedia');
                }
                // A broken WebView bridge can leave a Promise pending forever. Race it against
                // a timeout so the UI reports the failure and polling can retry on the next tick.
                const res = await Promise.race([
                    window.pywebview.api.get_router_data(),
                    new Promise((_, reject) => setTimeout(
                        () => reject(new Error('Timeout menunggu respons API desktop (15 detik)')),
                        15000
                    ))
                ]);
                if (res && typeof res === 'object' && Object.keys(res).length > 0) {
                    updateUI(res);
                } else {
                    updateUI({ signalbar: "0", internet_ok: false });
                    setConnectionStatus('Router tidak merespons', true);
                }
            } catch (err) {
                console.error("Gagal ambil data:", err);
                updateUI({ signalbar: "0", internet_ok: false });
                setConnectionStatus('Gagal membaca telemetry: ' + String(err?.message || err), true);
            }
        }
    
/* PR D — Windows-first dashboard and UX controls. */
(function(){
 const PREFIX='ira_pr_d_';
 const DEFAULTS={compact:false,widgets:[],notifications:[],accordions:{signalCharts:true,internetPing:true,routerAdditional:false,signalCriteria:false}};
 let uxState={...DEFAULTS};
 const safeJson=(v,f)=>{try{return JSON.parse(v)}catch(_){return f}};
 function logUx(event,details){
   try{if(typeof window.__iraReportStartup==='function')window.__iraReportStartup('pr_d_'+event,details||'');}catch(_){}
 }
 async function loadUxState(){
   try{
     const api=window.pywebview&&window.pywebview.api;
     if(api&&typeof api.get_ui_settings==='function'){
       const all=await api.get_ui_settings();
       uxState.compact=all.pr_d_compact==='1';
       uxState.widgets=safeJson(all.pr_d_dashboard_layout||'[]',[]);
       uxState.notifications=safeJson(all.pr_d_notifications||'[]',[]);
       uxState.accordions={...DEFAULTS.accordions,...safeJson(all.pr_d_dashboard_accordions||'{}',{})};
       return;
     }
   }catch(e){logUx('settings_load_failed',String(e&&e.message||e));}
   uxState.compact=safeStorage.getItem(PREFIX+'compact')==='1';
   uxState.widgets=safeJson(safeStorage.getItem(PREFIX+'widgets')||'[]',[]);
   uxState.notifications=safeJson(safeStorage.getItem(PREFIX+'notifications')||'[]',[]);
   uxState.accordions={...DEFAULTS.accordions,...safeJson(safeStorage.getItem(PREFIX+'accordions')||'{}',{})};
 }
 async function saveUx(key,value){
   const text=typeof value==='string'?value:JSON.stringify(value);
   try{
     const api=window.pywebview&&window.pywebview.api;
     if(api&&typeof api.set_ui_setting==='function'){
       const r=await api.set_ui_setting(key,text);
       if(!r||!r.success)throw new Error(r&&r.error||'Penyimpanan ditolak');
     }else safeStorage.setItem(PREFIX+key.replace('pr_d_',''),text);
     logUx('setting_saved',key);
     return true;
   }catch(e){logUx('setting_save_failed',key+': '+String(e&&e.message||e));return false;}
 }
 function widgetNodes(){
   const root=document.getElementById('dashboard-main');if(!root)return [];
   return Array.from(root.children).filter(el=>el.nodeType===1&&!el.matches('[data-pr-d-ui]'));
 }
 function widgetLabel(el,i){
   if(el.querySelector&&el.querySelector('#chartRsrp'))return '5G Signal Charts';
   if(el.querySelector&&el.querySelector('#chartPing'))return 'Internet Ping';
   const text=(el.innerText||el.textContent||'').replace(/\s+/g,' ').trim();
   const title=el.querySelector('h2,h3,h4,[class*="font-bold"],[class*="font-semibold"]');
   return (title&&title.textContent||text||('Bagian '+(i+1))).trim().slice(0,64);
 }
 function applyLayout(){
   const nodes=widgetNodes();if(!nodes.length)return;
   const stored=Array.isArray(uxState.widgets)?uxState.widgets:[];
   const byId=new Map(nodes.map((el,i)=>[el.dataset.prDUxId||('widget-'+i),el]));
   nodes.forEach((el,i)=>{el.dataset.prDUxId=el.dataset.prDUxId||('widget-'+i);});
   const ordered=[];
   stored.forEach(item=>{const el=byId.get(item.id);if(el&&!ordered.includes(el))ordered.push(el);});
   nodes.forEach(el=>{if(!ordered.includes(el))ordered.push(el);});
   ordered.forEach(el=>el.parentElement&&el.parentElement.appendChild(el));
   ordered.forEach(el=>{
     const saved=stored.find(x=>x.id===el.dataset.prDUxId);
     const shouldHide=!!(saved&&saved.visible===false);
     el.dataset.uxHidden='0';
     if(shouldHide){el.dataset.uxHidden='1';el.classList.add('ux-widget-leave');setTimeout(()=>{el.classList.remove('ux-widget-leave');},180);}
     else{el.dataset.uxHidden='0';el.classList.remove('ux-widget-leave');el.classList.add('ux-widget-enter');setTimeout(()=>el.classList.remove('ux-widget-enter'),280);}
   });
   document.getElementById('dashboard-main').classList.toggle('ux-compact',!!uxState.compact);
 }
 function setupAccordionWidgets(){
   const root=document.getElementById('dashboard-main');if(!root)return;
   /* Signal charts and Internet Ping get independent, persistent dropdowns without changing their contents. */
   const nodes=widgetNodes();
   const charts=nodes.find(el=>el.querySelector&&el.querySelector('#chartRsrp'));
   const ping=nodes.find(el=>el.querySelector&&el.querySelector('#chartPing'));
   const makeHeader=(widget,key,label)=>{
     if(!widget)return;
     widget.dataset.uxAccordionWidget=key;
     let content=widget.querySelector(':scope > [data-ux-accordion-content]');
     let button=widget.querySelector(':scope > [data-ux-accordion-toggle]');
     if(!content){
       content=document.createElement('div');
       content.id='pr-d-'+key+'-content';
       content.dataset.uxAccordionContent='1';
       while(widget.firstChild)content.appendChild(widget.firstChild);
       widget.appendChild(content);
     }
     if(!button){
       button=document.createElement('button');
       button.type='button';
       button.className='ux-accordion-header';
       button.dataset.uxAccordionToggle=key;
       const title=document.createElement('span');title.textContent=label;
       const arrow=document.createElement('span');arrow.className='ux-accordion-arrow';arrow.id='pr-d-'+key+'-arrow';arrow.textContent='▼';
       button.append(title,arrow);
       widget.insertBefore(button,content);
     }
     button.addEventListener('click',()=>setAccordionState(key,!uxState.accordions[key],true));
   };
   makeHeader(charts,'signalCharts','5G SIGNAL CHARTS');
   makeHeader(ping,'internetPing','INTERNET PING');
   /* Tower keeps its original title and card background; it is never an accordion. */
   const tower=nodes.find(el=>(el.innerText||'').includes('TOWER & NETWORK INFORMATION'));
   if(tower){
     delete tower.dataset.uxAccordionWidget;
     tower.classList.remove('ux-is-expanded','ux-is-collapsed');
     const generated=tower.querySelector(':scope > [data-ux-accordion-toggle]');
     if(generated)generated.remove();
     const wrapped=tower.querySelector(':scope > [data-ux-accordion-content]');
     if(wrapped){while(wrapped.firstChild) tower.insertBefore(wrapped.firstChild,wrapped);wrapped.remove();}
   }
   const router=document.getElementById('router-additional-data');
   if(router){
     router.dataset.uxAccordionWidget='routerAdditional';
     const button=router.querySelector('#router-additional-toggle');
     if(button){button.removeAttribute('onclick');button.addEventListener('click',()=>setAccordionState('routerAdditional',!uxState.accordions.routerAdditional,true));}
   }
   const criteriaContent=document.getElementById('accordion-content');
   const criteria=criteriaContent&&criteriaContent.parentElement;
   if(criteria){
     criteria.dataset.uxAccordionWidget='signalCriteria';
     const button=criteria.querySelector('button[onclick="toggleAccordion()"],button#signal-criteria-toggle');
     if(button){
       button.id='signal-criteria-toggle';button.dataset.uxAccordionToggle='signalCriteria';
       button.removeAttribute('onclick');
       button.addEventListener('click',()=>setAccordionState('signalCriteria',!uxState.accordions.signalCriteria,true));
     }
   }
 }
 function setAccordionState(key,expanded,persist=true){
   const config={
     signalCharts:{widget:'signalCharts',content:'#pr-d-signalCharts-content',toggle:'[data-ux-accordion-toggle="signalCharts"]',arrow:'#pr-d-signalCharts-arrow'},
     internetPing:{widget:'internetPing',content:'#pr-d-internetPing-content',toggle:'[data-ux-accordion-toggle="internetPing"]',arrow:'#pr-d-internetPing-arrow'},
     routerAdditional:{widget:'routerAdditional',content:'#router-additional-content',toggle:'#router-additional-toggle',arrow:'#router-additional-arrow'},
     signalCriteria:{widget:'signalCriteria',content:'#accordion-content',toggle:'#signal-criteria-toggle',arrow:'#accordion-arrow'}
   }[key];
   if(!config)return;
   const widget=document.querySelector('[data-ux-accordion-widget="'+config.widget+'"]');
   const content=widget&&widget.querySelector(config.content);
   const toggle=widget&&widget.querySelector(config.toggle);
   const arrow=widget&&widget.querySelector(config.arrow);
   if(!widget||!content||!toggle){logUx('accordion_missing_elements',key);return;}
   const next=!!expanded;
   uxState.accordions[key]=next;
   widget.classList.remove('ux-is-expanded','ux-is-collapsed');
   widget.classList.add(next?'ux-is-expanded':'ux-is-collapsed');
   toggle.setAttribute('aria-expanded',String(next));
   if(arrow)arrow.style.transform=next?'rotate(180deg)':'rotate(0deg)';
   content.classList.remove('ux-dashboard-expanded','ux-dashboard-collapsed');
   if(next){
     content.style.maxHeight='0px';
     content.style.opacity='0';
     content.setAttribute('aria-hidden','false');
     requestAnimationFrame(()=>{
       content.classList.add('ux-dashboard-expanded');
       content.style.maxHeight=content.scrollHeight+'px';
       content.style.opacity='1';
     });
     setTimeout(()=>{if(uxState.accordions[key])content.style.maxHeight='';},950);
   }else{
     /* Keep the header/title mounted; only animate its content closed. */
     content.style.maxHeight=content.scrollHeight+'px';
     content.style.opacity='1';
     content.setAttribute('aria-hidden','true');
     requestAnimationFrame(()=>{
       content.classList.add('ux-dashboard-collapsed');
       content.style.maxHeight='0px';
       content.style.opacity='0';
     });
   }
   if(persist)saveUx('pr_d_dashboard_accordions',uxState.accordions);
   setTimeout(()=>window.dispatchEvent(new Event('resize')),next?980:980);
   logUx('dashboard_accordion_'+key,next?'expanded':'collapsed');
 }
 function applyAccordionLayout(){
   ['signalCharts','internetPing','routerAdditional','signalCriteria'].forEach(key=>{
     const expanded=uxState.accordions[key]!==false;
     const config={
       signalCharts:{widget:'signalCharts',content:'#pr-d-signalCharts-content',toggle:'[data-ux-accordion-toggle="signalCharts"]',arrow:'#pr-d-signalCharts-arrow'},
       internetPing:{widget:'internetPing',content:'#pr-d-internetPing-content',toggle:'[data-ux-accordion-toggle="internetPing"]',arrow:'#pr-d-internetPing-arrow'},
       routerAdditional:{widget:'routerAdditional',content:'#router-additional-content',toggle:'#router-additional-toggle',arrow:'#router-additional-arrow'},
       signalCriteria:{widget:'signalCriteria',content:'#accordion-content',toggle:'#signal-criteria-toggle',arrow:'#accordion-arrow'}
     }[key];
     const widget=document.querySelector('[data-ux-accordion-widget="'+config.widget+'"]');
     const content=widget&&widget.querySelector(config.content);
     const toggle=widget&&widget.querySelector(config.toggle);
     const arrow=widget&&widget.querySelector(config.arrow);
     if(!widget||!content||!toggle)return;
     widget.classList.toggle('ux-is-expanded',expanded);
     widget.classList.toggle('ux-is-collapsed',!expanded);
     content.classList.toggle('ux-dashboard-expanded',expanded);
     content.classList.toggle('ux-dashboard-collapsed',!expanded);
     content.setAttribute('aria-hidden',String(!expanded));
     content.style.maxHeight=expanded?'':'0px';
     toggle.setAttribute('aria-expanded',String(expanded));
     if(arrow)arrow.style.transform=expanded?'rotate(180deg)':'rotate(0deg)';
   });
 }
 function collectLayout(){
   return widgetNodes().map((el,i)=>({id:el.dataset.prDUxId||('widget-'+i),label:widgetLabel(el,i),visible:el.dataset.uxHidden!=='1'}));
 }
 function openDashboardEditor(){
   const panel=document.getElementById('pr-d-dashboard-panel');if(!panel)return;
   const list=panel.querySelector('[data-widget-list]');list.textContent='';
   const items=collectLayout();
   items.forEach((item,index)=>{
     const row=document.createElement('div');row.className='ux-widget-row';
     const check=document.createElement('input');check.type='checkbox';check.checked=item.visible;check.setAttribute('aria-label','Tampilkan '+item.label);
     check.addEventListener('change',()=>{
       const el=widgetNodes().find(n=>n.dataset.prDUxId===item.id);if(!el)return;
       if(check.checked){el.dataset.uxHidden='0';el.classList.remove('ux-widget-leave');el.classList.add('ux-widget-enter');setTimeout(()=>el.classList.remove('ux-widget-enter'),280);}
       else{el.dataset.uxHidden='1';el.classList.remove('ux-widget-enter');el.classList.add('ux-widget-leave');setTimeout(()=>{el.classList.remove('ux-widget-leave');},180);}
     });
     const label=document.createElement('label');label.textContent=item.label;
     const up=document.createElement('button');up.className='ux-action';up.textContent='↑';up.disabled=index===0;up.title='Pindah ke atas';
     const down=document.createElement('button');down.className='ux-action';down.textContent='↓';down.disabled=index===items.length-1;down.title='Pindah ke bawah';
     up.addEventListener('click',()=>moveWidget(item.id,-1));down.addEventListener('click',()=>moveWidget(item.id,1));
     row.append(check,label,up,down);list.appendChild(row);
   });
   const accordionList=panel.querySelector('[data-accordion-list]');
   if(accordionList){accordionList.textContent='';[
     {key:'signalCharts',label:'5G Signal Charts'},
     {key:'internetPing',label:'Internet Ping'},
     {key:'routerAdditional',label:'Data Router Tambahan'},
     {key:'signalCriteria',label:'Kriteria Penilaian Kualitas Sinyal 5G'}
   ].forEach(item=>{
     const row=document.createElement('div');row.className='ux-widget-row';
     const check=document.createElement('input');check.type='checkbox';check.checked=!!uxState.accordions[item.key];check.setAttribute('aria-label','Lebarkan '+item.label);
     check.addEventListener('change',()=>setAccordionState(item.key,check.checked,true));
     const label=document.createElement('label');label.textContent='Lebarkan: '+item.label;
     row.append(check,label);accordionList.appendChild(row);
   });}
   panel.hidden=false;panel.classList.remove('ux-open');requestAnimationFrame(()=>panel.classList.add('ux-open'));
 }
 function moveWidget(id,delta){
   const nodes=widgetNodes(),i=nodes.findIndex(el=>el.dataset.prDUxId===id),j=i+delta;
   if(i<0||j<0||j>=nodes.length)return;
   const before=new Map(nodes.map(el=>[el,el.getBoundingClientRect()]));
   const a=nodes[i],b=nodes[j],parent=a.parentElement;
   if(delta<0)parent.insertBefore(a,b);else parent.insertBefore(b,a);
   nodes.forEach(el=>{
     const from=before.get(el),to=el.getBoundingClientRect();
     const dx=from.left-to.left,dy=from.top-to.top;
     if(typeof el.animate==='function'&&(dx||dy)){
       const isMoved=el===a;
       const start='translate('+dx+'px,'+dy+'px) scale('+(isMoved?'.92':'1')+')';
       const mid='translate('+(isMoved?dx*.45:dx*.5)+'px,'+(isMoved?dy*.45:dy*.5)+'px) scale('+(isMoved?'.92':'1')+')';
       el.animate([{transform:start,offset:0},{transform:mid,offset:.42},{transform:'translate(0,0) scale(1)',offset:1}],{duration:isMoved?340:300,easing:'cubic-bezier(.2,.75,.25,1)',fill:'none'});
     }else if(el===a&&typeof el.animate==='function')el.animate([{transform:'scale(.92)'},{transform:'scale(1)'}],{duration:260,easing:'cubic-bezier(.2,.75,.25,1)'});
   });
   openDashboardEditor();
 }
 async function saveDashboard(){
   const layout=collectLayout();uxState.widgets=layout;
   const ok=await saveUx('pr_d_dashboard_layout',layout);
   const accordionOk=await saveUx('pr_d_dashboard_accordions',uxState.accordions);
   const editor=document.getElementById('pr-d-dashboard-panel');editor.classList.remove('ux-open');setTimeout(()=>{editor.hidden=true;},250);
   logUx('dashboard_layout_applied',layout.length+' widgets');
   if(!ok||!accordionOk)alert('Layout diterapkan untuk sesi ini, tetapi sebagian pengaturan gagal disimpan permanen. Periksa Debug Log.');
 }
 function resetDashboard(){
   uxState.widgets=[];uxState.accordions={...DEFAULTS.accordions};widgetNodes().forEach(el=>el.dataset.uxHidden='0');
   applyAccordionLayout();
   const root=document.getElementById('dashboard-main');
   if(root)Array.from(root.children).filter(el=>el.nodeType===1&&!el.matches('[data-pr-d-ui]')).sort((a,b)=>Number(a.dataset.prDUxOriginal||0)-Number(b.dataset.prDUxOriginal||0)).forEach(el=>root.appendChild(el));
   saveUx('pr_d_dashboard_layout',[]);saveUx('pr_d_dashboard_accordions',uxState.accordions);openDashboardEditor();logUx('dashboard_reset','Layout default dipulihkan.');
 }
 async function toggleCompact(){
   uxState.compact=!uxState.compact;
   const root=document.getElementById('dashboard-main');if(root){root.classList.toggle('ux-compact',uxState.compact);root.classList.add('ux-mode-transition');setTimeout(()=>root.classList.remove('ux-mode-transition'),300);}
   const btn=document.getElementById('pr-d-compact');if(btn)btn.textContent=uxState.compact?'↔ Normal':'▤ Compact';
   const ok=await saveUx('pr_d_compact',uxState.compact?'1':'0');
   window.dispatchEvent(new Event('resize'));
   logUx('compact_'+(uxState.compact?'enabled':'disabled'),ok?'saved':'session_only');
 }
 let nativeFullscreen=false;
 async function toggleFullscreen(){
   const api=window.pywebview&&window.pywebview.api;
   try{
     if(!api||typeof api.set_fullscreen!=='function')throw new Error('Native fullscreen API belum tersedia.');
     const result=await api.set_fullscreen(!nativeFullscreen);
     if(!result||!result.success)throw new Error(result&&result.error||'Native fullscreen gagal.');
     nativeFullscreen=!nativeFullscreen;
     document.body.classList.toggle('ux-fullscreen',nativeFullscreen);
     const b=document.getElementById('pr-d-fullscreen');if(b)b.textContent=nativeFullscreen?'⛶ Keluar':'⛶';
     window.dispatchEvent(new Event('resize'));
     logUx(nativeFullscreen?'fullscreen_entered':'fullscreen_exited','Native Windows fullscreen');
   }catch(err){logUx('fullscreen_failed',String(err&&err.message||err));alert('Gagal mengubah fullscreen Windows: '+String(err&&err.message||err));}
 }
 function renderNotices(filter){
   const list=document.getElementById('pr-d-notification-list');if(!list)return;list.textContent='';
   const items=uxState.notifications.filter(n=>!filter||filter==='all'||n.category===filter);
   if(!items.length){const p=document.createElement('p');p.className='text-xs text-slate-500 py-4';p.textContent='Belum ada notifikasi pada kategori ini.';list.appendChild(p);return;}
   items.slice().reverse().forEach(n=>{
     const row=document.createElement('article');row.className='ux-notice-row';
     const body=document.createElement('div');body.style.flex='1';
     const title=document.createElement('div');title.className='text-xs font-semibold '+(n.read?'text-slate-400':'text-cyan-200');title.textContent=n.title||'Notifikasi';
     const detail=document.createElement('p');detail.className='text-[11px] text-slate-400 mt-1';detail.textContent=n.message||'';
     const meta=document.createElement('p');meta.className='text-[10px] text-slate-600 mt-1';meta.textContent=(n.category||'system').toUpperCase()+' · '+new Date(n.timestamp).toLocaleString();
     body.append(title,detail,meta);row.appendChild(body);
     if(!n.read){const read=document.createElement('button');read.className='ux-action';read.textContent='Tandai dibaca';read.addEventListener('click',()=>{n.read=true;persistNotices();renderNotices(document.getElementById('pr-d-notification-filter').value);});row.appendChild(read);}
     list.appendChild(row);
   });
 }
 async function persistNotices(){uxState.notifications=uxState.notifications.slice(-200);await saveUx('pr_d_notifications',uxState.notifications);updateNoticeBadge();}
 async function hydrateUxFromBridge(){
   await loadUxState();
   applyLayout();
   applyAccordionLayout();
   const compactButton=document.getElementById('pr-d-compact');
   if(compactButton)compactButton.textContent=uxState.compact?'↔ Normal':'▤ Compact';
   updateNoticeBadge();
   renderNotices(document.getElementById('pr-d-notification-filter')?.value||'all');
   logUx('preferences_hydrated','Preferensi PR D dimuat dari penyimpanan aplikasi.');
 }
 function updateNoticeBadge(){
   const count=uxState.notifications.filter(n=>!n.read).length, badge=document.getElementById('bell-badge');
   if(badge){badge.textContent=String(count);badge.classList.toggle('hidden',count===0);}
 }
 async function addNotice(category,title,message){
   const key=[category,title,message].join('|');
   const last=uxState.notifications[uxState.notifications.length-1];
   if(last&&last.key===key&&Date.now()-last.timestamp<60000)return;
   uxState.notifications.push({key,category,title,message:String(message||'').slice(0,500),timestamp:Date.now(),read:false});
   await persistNotices();logUx('notification_recorded',category+': '+title);
 }
 function openNoticeCenter(){
   const panel=document.getElementById('pr-d-notification-panel');panel.hidden=false;panel.classList.remove('ux-open');requestAnimationFrame(()=>panel.classList.add('ux-open'));
   uxState.notifications.forEach(n=>n.read=true);persistNotices();renderNotices(document.getElementById('pr-d-notification-filter').value);
 }
 function closeNoticeCenter(){const panel=document.getElementById('pr-d-notification-panel');panel.classList.remove('ux-open');setTimeout(()=>{panel.hidden=true;},250);}
 function installControls(){
   const header=document.querySelector('header > div:last-child');if(!header)return;
   const make=(id,label,title,fn)=>{const b=document.createElement('button');b.id=id;b.className='ux-toolbar-btn';b.textContent=label;b.title=title;b.addEventListener('click',fn);return b;};
   header.insertBefore(make('pr-d-dashboard','▦ Layout','Atur widget dashboard',openDashboardEditor),header.firstChild);
   header.insertBefore(make('pr-d-compact',uxState.compact?'↔ Normal':'▤ Compact','Compact Mode',toggleCompact),header.firstChild);
   header.insertBefore(make('pr-d-fullscreen','⛶','Fullscreen',toggleFullscreen),header.firstChild);
   const bell=header.querySelector('button[onclick*="toggleHistoryModal"]');
   if(bell){bell.removeAttribute('onclick');bell.addEventListener('click',openNoticeCenter);bell.title='Notification Center';}
   const panel=document.createElement('div');panel.id='pr-d-dashboard-panel';panel.dataset.prDUi='1';panel.hidden=true;
   panel.innerHTML='<section class="ux-dialog"><div class="flex items-center justify-between gap-3"><div><h2 class="text-sm font-bold text-cyan-300">Custom Dashboard</h2><p class="text-[11px] text-slate-400">Atur visibilitas, urutan, dan lebar panel.</p></div><button class="ux-action" data-close>✕</button></div><div data-widget-list class="mt-3"></div><h3 class="text-[11px] font-bold text-cyan-300 mt-4">Lebar panel dropdown</h3><p class="text-[10px] text-slate-500">Centang untuk membuka panel selebar kontennya; hilangkan centang untuk menjadikannya dropdown.</p><div data-accordion-list class="mt-2"></div><div class="flex justify-between gap-2 mt-4"><button class="ux-action" data-reset>Reset default</button><button class="ux-action" data-save>Simpan layout</button></div></section>';
   panel.querySelector('[data-close]').onclick=()=>{panel.classList.remove('ux-open');setTimeout(()=>{panel.hidden=true;},250);};panel.querySelector('[data-save]').onclick=saveDashboard;panel.querySelector('[data-reset]').onclick=resetDashboard;panel.addEventListener('click',e=>{if(e.target===panel){panel.classList.remove('ux-open');setTimeout(()=>{panel.hidden=true;},250);}});document.body.appendChild(panel);
   const notices=document.createElement('div');notices.id='pr-d-notification-panel';notices.dataset.prDUi='1';notices.hidden=true;
   notices.innerHTML='<section class="ux-dialog"><div class="flex items-center justify-between gap-3"><div><h2 class="text-sm font-bold text-cyan-300">Notification Center</h2><p class="text-[11px] text-slate-400">Riwayat notifikasi tersimpan lokal.</p></div><button class="ux-action" data-close>✕</button></div><div class="flex flex-wrap gap-2 mt-3"><select id="pr-d-notification-filter"><option value="all">Semua kategori</option><option value="tower">Tower</option><option value="internet">Internet</option><option value="wan">WAN</option><option value="router">Router / Session</option><option value="devices">Devices</option><option value="system">System</option></select><button class="ux-action" data-read-all>Tandai semua dibaca</button><button class="ux-action" data-clear>Hapus riwayat</button></div><div id="pr-d-notification-list" class="mt-3"></div></section>';
   notices.querySelector('[data-close]').onclick=closeNoticeCenter;notices.querySelector('[data-read-all]').onclick=()=>{uxState.notifications.forEach(n=>n.read=true);persistNotices();renderNotices(notices.querySelector('select').value);};notices.querySelector('[data-clear]').onclick=()=>{if(confirm('Hapus seluruh riwayat notifikasi?')){uxState.notifications=[];persistNotices();renderNotices(notices.querySelector('select').value);logUx('notifications_cleared','Riwayat dihapus pengguna.');}};notices.querySelector('select').onchange=e=>renderNotices(e.target.value);notices.addEventListener('click',e=>{if(e.target===notices)closeNoticeCenter();});document.body.appendChild(notices);
   document.addEventListener('keydown',e=>{if(e.key==='Escape'&&nativeFullscreen){e.preventDefault();toggleFullscreen();}});
   document.addEventListener('fullscreenchange',()=>{window.dispatchEvent(new Event('resize'));});
   window.addEventListener('resize',()=>{if(window.Chart)Object.values(window).filter(v=>v&&typeof v.resize==='function'&&v.canvas).forEach(c=>{try{c.resize()}catch(_){}});});
 }
 const originalNotifyIssue=window.notifyIssue;
 window.notifyIssue=function(kind,message){addNotice(kind==='tower'?'tower':'internet','Gangguan '+(kind==='tower'?'tower':'internet'),message);if(typeof originalNotifyIssue==='function')return originalNotifyIssue.apply(this,arguments);};
 window.addEventListener('pywebviewready',()=>{hydrateUxFromBridge().catch(e=>logUx('hydrate_failed',String(e&&e.message||e)));});
 window.addEventListener('DOMContentLoaded',async()=>{
   await loadUxState();
   const root=document.getElementById('dashboard-main');
   if(root)Array.from(root.children).forEach((el,i)=>{if(!el.dataset.prDUxId){el.dataset.prDUxId='widget-'+i;el.dataset.prDUxOriginal=String(i);}});
   installControls();applyLayout();setupAccordionWidgets();applyAccordionLayout();
   updateNoticeBadge();
   logUx('initialized','D1–D4 Windows UX controls initialized.');
   if(window.pywebview&&window.pywebview.api)hydrateUxFromBridge().catch(e=>logUx('hydrate_failed',String(e&&e.message||e)));
 });
 window.addEventListener('unhandledrejection',e=>{if(e&&e.reason)addNotice('system','Kesalahan aplikasi',String(e.reason.message||e.reason).slice(0,300));});
})();

    </script>
</body>
</html>
"""
 
# Runtime bundles are checksum-pinned, embedded before WebView creation, and independent of CDN availability.

def _load_frontend_runtime_asset(filename):
    """Load a pinned frontend runtime from source checkout or PyInstaller's one-file bundle."""
    roots = []
    frozen_root = getattr(sys, "_MEIPASS", None)
    if frozen_root:
        roots.append(Path(frozen_root) / "frontend")
    source_root = Path(__file__).resolve().parent
    roots.extend((source_root / "build-assets" / "frontend", source_root / "frontend"))
    for root in roots:
        candidate = root / filename
        if candidate.is_file():
            content = candidate.read_text(encoding="utf-8")
            if content.strip():
                return content
    searched = ", ".join(str(root / filename) for root in roots)
    raise FileNotFoundError(f"Frontend runtime asset '{filename}' tidak ditemukan. Lokasi diperiksa: {searched}")


def _embed_frontend_css(html, marker, filename):
    """Embed local Tailwind CSS and keep a CDN stylesheet fallback for missing/broken local assets."""
    if html.count(marker) != 1:
        raise RuntimeError(f"Placeholder frontend {marker!r} tidak ditemukan tepat satu kali.")
    fallback = (
        "<script>(function(){"
        "window.__iraFrontendRuntimeStatus=window.__iraFrontendRuntimeStatus||{};"
        "window.__iraLoadTailwindCssFallback=function(reason){"
        "var st=window.__iraFrontendRuntimeStatus;"
        "if(st.tailwindCssFallbackStarted)return;st.tailwindCssFallbackStarted=true;"
        "var link=document.createElement('link');link.rel='stylesheet';link.id='ira-tailwind-css-cdn-fallback';"
        "link.href='https://cdn.jsdelivr.net/gh/TheKingTermux/ira-zte-live-signal-charts@main/build-assets/frontend/tailwind.min.css';"
        "link.onload=function(){st.tailwindCssSource='CDN';st.tailwindCssFallbackLoaded=true;"
        "if(window.__iraReportStartup)window.__iraReportStartup('tailwind_cdn_fallback_loaded',String(reason||'Local Tailwind CSS tidak aktif'));};"
        "link.onerror=function(){st.tailwindCssFallbackLoaded=false;"
        "if(window.__iraReportStartup)window.__iraReportStartup('tailwind_cdn_fallback_failed','Gagal memuat CSS Tailwind lokal dan CDN: '+String(reason||''));};"
        "document.head.appendChild(link);};"
        "window.__iraFrontendRuntimeStatus.tailwindCssEmbedded=false;"
        "window.__iraLoadTailwindCssFallback('Aset Tailwind CSS lokal tidak tersedia saat startup');"
        "})();</script>"
    )
    try:
        source = _load_frontend_runtime_asset(filename)
        if not source.strip():
            raise RuntimeError("Aset Tailwind CSS lokal kosong.")
        replacement = (
            "<style>" + source + "</style>"
            "<script>window.__iraFrontendRuntimeStatus=window.__iraFrontendRuntimeStatus||{};"
            "window.__iraFrontendRuntimeStatus.tailwindCssEmbedded=true;"
            "window.__iraFrontendRuntimeStatus.tailwindCssSource='local';"
            "window.__iraLoadTailwindCssFallback=window.__iraLoadTailwindCssFallback||function(reason){"
            "var st=window.__iraFrontendRuntimeStatus;if(st.tailwindCssFallbackStarted)return;"
            "st.tailwindCssFallbackStarted=true;var link=document.createElement('link');link.rel='stylesheet';"
            "link.id='ira-tailwind-css-cdn-fallback';"
            "link.href='https://cdn.jsdelivr.net/gh/TheKingTermux/ira-zte-live-signal-charts@main/build-assets/frontend/tailwind.min.css';"
            "link.onload=function(){st.tailwindCssSource='CDN';st.tailwindCssFallbackLoaded=true;"
            "if(window.__iraReportStartup)window.__iraReportStartup('tailwind_cdn_fallback_loaded',String(reason||''));};"
            "link.onerror=function(){st.tailwindCssFallbackLoaded=false;"
            "if(window.__iraReportStartup)window.__iraReportStartup('tailwind_cdn_fallback_failed',String(reason||'CDN CSS gagal dimuat'));};"
            "document.head.appendChild(link);};</script>"
        )
    except Exception as error:
        replacement = fallback.replace(
            "Aset Tailwind CSS lokal tidak tersedia saat startup",
            "Aset Tailwind CSS lokal gagal dibaca: " + str(error).replace("\\", "\\\\").replace("'", "\\'")
        )
    return html.replace(marker, replacement, 1)


def _embed_frontend_runtime(html, marker, filename):
    """Embed local Chart.js first; block parsing for CDN fallback before app code executes."""
    if html.count(marker) != 1:
        raise RuntimeError(f"Placeholder frontend {marker!r} tidak ditemukan tepat satu kali.")
    runtime_name = "tailwind" if "TAILWIND" in marker.upper() else "chart"
    try:
        source = _load_frontend_runtime_asset(filename)
        if not source.strip():
            raise RuntimeError(f"Aset {runtime_name} lokal kosong.")
    except Exception:
        if runtime_name != "chart":
            raise
        replacement = (
            "<script>window.__iraFrontendRuntimeStatus=window.__iraFrontendRuntimeStatus||{};"
            "window.__iraFrontendRuntimeErrors=window.__iraFrontendRuntimeErrors||[];"
            "window.__iraFrontendRuntimeStatus.chartSource='CDN';"
            "document.write(\"<script src='https://cdn.jsdelivr.net/npm/chart.js@4.6.3/dist/chart.umd.min.js' "
            "onload='window.__iraFrontendRuntimeStatus.chartGlobalAvailable=!!window.Chart;"
            "window.__iraFrontendRuntimeStatus.chartFallbackLoaded=!!window.Chart;'><\\/script>\");"
            "</script>"
        )
        return html.replace(marker, replacement, 1)

    if runtime_name == "chart":
        error_capture = (
            "<script>window.__iraFrontendRuntimeErrors=window.__iraFrontendRuntimeErrors||[];"
            "window.addEventListener('error',function(event){window.__iraFrontendRuntimeErrors.push(String(event.message||'JavaScript error'));});"
            "window.__iraFrontendRuntimeStatus=window.__iraFrontendRuntimeStatus||{};"
            "window.__iraLoadChartFallback=function(reason){var st=window.__iraFrontendRuntimeStatus;"
            "if(st.chartFallbackStarted)return;st.chartFallbackStarted=true;st.chartFallbackReason=String(reason||'');"
            "st.chartSource='CDN';"
            "document.write(\"<script src='https://cdn.jsdelivr.net/npm/chart.js@4.6.3/dist/chart.umd.min.js' "
            "onload='window.__iraFrontendRuntimeStatus.chartGlobalAvailable=!!window.Chart;"
            "window.__iraFrontendRuntimeStatus.chartFallbackLoaded=!!window.Chart;'><\\/script>\");};</script>"
        )
        bundle_script = (
            "<script>(function(exports, module, define){\n" + source +
            "\n}).call(window, undefined, undefined, undefined);"
            "if(typeof window.Chart!=='function'&&typeof globalThis.Chart==='function')window.Chart=globalThis.Chart;"
            "</script>"
        )
        status_check = (
            "<script>window.__iraFrontendRuntimeStatus=window.__iraFrontendRuntimeStatus||{};"
            "window.__iraFrontendRuntimeStatus.chartBundleExecuted=typeof window.Chart==='function';"
            "window.__iraFrontendRuntimeStatus.chartGlobalAvailable=typeof window.Chart==='function';"
            "if(window.__iraFrontendRuntimeStatus.chartGlobalAvailable)window.__iraFrontendRuntimeStatus.chartSource='local';"
            "else window.__iraLoadChartFallback('Bundle Chart.js lokal gagal menghasilkan window.Chart.');</script>"
        )
        replacement = error_capture + bundle_script + status_check
    else:
        replacement = (
            "<script>\n" + source + "\n</script>"
            "<script>window.__iraFrontendRuntimeStatus=window.__iraFrontendRuntimeStatus||{};"
            "window.__iraFrontendRuntimeStatus.tailwindBundleExecuted=true;"
            "window.__iraFrontendRuntimeStatus.tailwindRuntimeSource='local';</script>"
        )
    return html.replace(marker, replacement, 1)


APP_DATA_DIR_NAME = "IRA ZTE Live Signal Charts"
_LEGACY_APP_DATA_DIR_NAME = "IRA_ZTE_Live_Signal_Charts"


def _app_data_dir(base):
    """Use the readable app-data folder and migrate existing underscore-named data once."""
    root = Path(base)
    current = root / APP_DATA_DIR_NAME
    legacy = root / _LEGACY_APP_DATA_DIR_NAME
    if not current.exists() and legacy.is_dir():
        try:
            legacy.rename(current)
        except OSError:
            # Keep existing settings/logs usable if migration is blocked by another process.
            return legacy
    return current


def _write_startup_log(event, detail=""):
    """Write startup diagnostics to the per-user folder (windowed EXE has no console)."""
    try:
        base = os.environ.get("LOCALAPPDATA") or os.environ.get("APPDATA") or str(Path.home())
        log_path = _app_data_dir(base) / "logs" / "startup.log"
        log_path.parent.mkdir(parents=True, exist_ok=True)
        safe_detail = str(detail or "").replace("\r", " ").replace("\n", " | ")[:1800]
        with log_path.open("a", encoding="utf-8") as stream:
            stream.write(f"{datetime.now(timezone(timedelta(hours=7))).isoformat(timespec='seconds')} | {str(event)[:100]} | {safe_detail}\n")
    except Exception:
        pass


HTML_CONTENT = _embed_frontend_css(HTML_CONTENT, "/* LOCAL_TAILWIND_CSS */", "tailwind.min.css")
HTML_CONTENT = _embed_frontend_runtime(HTML_CONTENT, "/* LOCAL_CHART_RUNTIME */", "chart.umd.min.js")

HTML_CONTENT = HTML_CONTENT.replace("__APP_VERSION__", APP_VERSION)

def _merge_legacy_config_dir(source, destination):
    """Merge the former Roaming folder into LocalAppData without overwriting newer files."""
    if not source.is_dir() or source.resolve() == destination.resolve():
        return
    import shutil
    backup_root = destination / "migration-backup"
    for item in source.rglob("*"):
        if not item.is_file():
            continue
        relative = item.relative_to(source)
        target = destination / relative
        target.parent.mkdir(parents=True, exist_ok=True)
        if target.exists():
            try:
                if target.read_bytes() == item.read_bytes():
                    item.unlink()
                    continue
            except OSError:
                pass
            backup = backup_root / relative
            backup.parent.mkdir(parents=True, exist_ok=True)
            if backup.exists():
                backup = backup.with_name(backup.name + ".roaming-legacy")
            shutil.copy2(item, backup)
            item.unlink()
        else:
            shutil.move(str(item), str(target))
    for folder in sorted((p for p in source.rglob("*") if p.is_dir()), key=lambda p: len(p.parts), reverse=True):
        try: folder.rmdir()
        except OSError: pass
    try: source.rmdir()
    except OSError: pass


def _user_config_dir():
    """Use one LocalAppData folder for configuration, history, device data, and logs."""
    if os.name == "nt":
        local_base = Path(os.environ.get("LOCALAPPDATA") or (Path.home() / "AppData" / "Local"))
        destination = _app_data_dir(local_base)
        roaming_base = Path(os.environ.get("APPDATA") or (Path.home() / "AppData" / "Roaming"))
        legacy = roaming_base / APP_DATA_DIR_NAME
        _merge_legacy_config_dir(legacy, destination)
        legacy_underscore = roaming_base / _LEGACY_APP_DATA_DIR_NAME
        _merge_legacy_config_dir(legacy_underscore, destination)
        return destination
    base = os.environ.get("XDG_CONFIG_HOME") or str(Path.home() / ".config")
    return _app_data_dir(base)


def _format_wib_datetime(value=None):
    """Legacy name: format local time and append WIB outside the WIB zone."""
    return local_display(value)


class ErrorLog:
    """Catatan error aplikasi (ring buffer) yang ikut diekspor ke debug JSON.

    Tiap entri memuat waktu, sumber, operasi, pesan, dan parameter lengkap saat error terjadi (mis. URL, status HTTP,
    header permintaan/respons, cuplikan isi respons). Error yang sama berulang digabung (hitungan `count`) agar
    catatan tetap ringkas tetapi detail kejadian pertamanya terjaga. Nama berisi authorization/cookie/token/
    password/secret/api-key disamarkan.
    """

    MAX_ENTRIES = 200
    _SECRET = re.compile(r"authorization|cookie|token|password|secret|api[-_]?key", re.IGNORECASE)

    def __init__(self):
        self._lock = threading.Lock()
        self._entries = []
        self._index = {}
        self._sequence = 0

    @classmethod
    def _clean(cls, value, depth=0):
        if depth > 4:
            return "…"
        if value is None or isinstance(value, (bool, int, float)):
            return value
        if isinstance(value, bytes):
            value = value.decode("utf-8", "replace")
        if isinstance(value, str):
            return value if len(value) <= 600 else value[:600] + "…"
        if isinstance(value, dict):
            cleaned = {}
            for key, item in list(value.items())[:60]:
                name = str(key)
                cleaned[name] = "[disembunyikan]" if cls._SECRET.search(name) else cls._clean(item, depth + 1)
            return cleaned
        if isinstance(value, (list, tuple, set)):
            return [cls._clean(item, depth + 1) for item in list(value)[:50]]
        return str(value)[:600]

    def add(self, source, operation, message, dedupe_key=None, level="error", **details):
        now = _format_wib_datetime()
        with self._lock:
            if dedupe_key is not None:
                existing = self._index.get(dedupe_key)
                if existing is not None:
                    existing["count"] += 1
                    existing["last_seen"] = now
                    return existing["id"]
            self._sequence += 1
            entry = {
                "id": self._sequence, "time": now, "last_seen": now, "count": 1, "level": level,
                "source": str(source), "operation": str(operation), "message": self._clean(str(message)),
                "details": self._clean(details),
            }
            self._entries.append(entry)
            if dedupe_key is not None:
                self._index[dedupe_key] = entry
            while len(self._entries) > self.MAX_ENTRIES:
                dropped = self._entries.pop(0)
                for key in [k for k, v in self._index.items() if v is dropped]:
                    del self._index[key]
            return entry["id"]

    def snapshot(self):
        with self._lock:
            return copy.deepcopy(self._entries)

    def clear(self):
        with self._lock:
            self._entries.clear()
            self._index.clear()

    def summary(self):
        entries = self.snapshot()
        by_source, by_status = {}, {}
        for entry in entries:
            by_source[entry["source"]] = by_source.get(entry["source"], 0) + entry["count"]
            status = (entry.get("details") or {}).get("status")
            if status is not None:
                key = f'{entry["source"]}:{status}'
                by_status[key] = by_status.get(key, 0) + entry["count"]
        return {
            "distinct": len(entries), "occurrences": sum(e["count"] for e in entries),
            "by_source": by_source, "by_status": by_status,
        }


def _record_failures(source, skip_params=()):
    """Dekorator metode Api: catat ke ErrorLog bila metode melempar error atau mengembalikan success=False."""

    def decorate(func):
        signature = inspect.signature(func)

        @functools.wraps(func)
        def wrapper(self, *args, **kwargs):
            def params():
                try:
                    bound = signature.bind(self, *args, **kwargs)
                    bound.apply_defaults()
                    return {k: v for k, v in list(bound.arguments.items())[1:] if k not in skip_params}
                except TypeError:
                    return {}

            try:
                result = func(self, *args, **kwargs)
            except Exception as e:
                self._errors.add(source, func.__name__, f"{type(e).__name__}: {e}",
                                 dedupe_key=(source, func.__name__, type(e).__name__, str(e)[:100]),
                                 params=params(), traceback=traceback.format_exc()[-1500:])
                raise
            if isinstance(result, dict) and result.get("success") is False and not result.get("cancelled"):
                message = str(result.get("error") or result.get("message") or "gagal")
                self._errors.add(source, func.__name__, message, dedupe_key=(source, func.__name__, message[:120]),
                                 params=params(), result={k: v for k, v in result.items() if k != "success"})
            return result

        wrapper.__signature__ = signature   # pywebview membaca nama parameter lewat signature
        return wrapper

    return decorate


BROWSER_USER_AGENT = (
    "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/158.0.0.0 YaBrowser/26.11.0.2030 Yowser/2.5 Safari/537.36"
)


class _SpeedTestCancelled(Exception):
    """Pengguna membatalkan speed test."""


class _PhaseFailed(Exception):
    """Satu tahap (latensi/download/upload) gagal; rate_limited=True bila semua penolakan berupa HTTP 429."""

    def __init__(self, message, rate_limited=False, details=None):
        super().__init__(message)
        self.rate_limited = rate_limited
        self.details = details or {}


class _TargetRejected(Exception):
    """Sebuah target (server + profil) menolak atau gagal; tahap boleh mencoba target berikutnya."""

    def __init__(self, summary, status=None):
        super().__init__(summary)
        self.summary = summary
        self.status = status


class _PhaseControl:
    """Penghitung byte bersama, sinyal berhenti, dan 'tangga' target untuk koneksi-koneksi paralel satu tahap."""

    def __init__(self, targets):
        self.stop = threading.Event()
        self.lock = threading.Lock()
        self.targets = targets
        self.bytes = 0
        self.bytes_by_target = {}
        self.errors = []
        self.attempts = []
        self.rate_limited = 0
        self.resume_at = 0.0
        self.target_index = 0
        self.changed_at = time.perf_counter()

    def add_bytes(self, amount, target_index=0):
        with self.lock:
            self.bytes += amount
            self.bytes_by_target[target_index] = self.bytes_by_target.get(target_index, 0) + amount

    def total(self):
        with self.lock:
            return self.bytes

    def current(self):
        with self.lock:
            index = self.target_index
            return index, (self.targets[index] if index < len(self.targets) else None)

    def advance(self, from_index, summary):
        """Pindah ke target berikutnya (hanya sekali per target walau banyak koneksi melapor bersamaan)."""
        with self.lock:
            if self.target_index != from_index:
                return False
            self.target_index += 1
            self.attempts.append(summary)
            self.rate_limited = 0
            self.resume_at = 0.0
            self.changed_at = time.perf_counter()
            return True

    def has_next(self):
        with self.lock:
            return self.target_index + 1 < len(self.targets)

    def exhausted(self):
        with self.lock:
            return self.target_index >= len(self.targets)

    def note_error(self, error):
        with self.lock:
            self.errors.append(f"{type(error).__name__}: {error}")

    def note_rate_limit(self, retry_after):
        with self.lock:
            self.rate_limited += 1
            self.resume_at = max(self.resume_at, time.monotonic() + retry_after)

    def wait_if_limited(self):
        delay = self.resume_at - time.monotonic()
        if delay > 0:
            self.stop.wait(min(delay, 10.0))

    def used_label(self):
        with self.lock:
            if not self.bytes_by_target:
                return None
            best = max(self.bytes_by_target, key=self.bytes_by_target.get)
            return self.targets[best]["label"] if best < len(self.targets) else None


class SpeedTestEngine:
    """Speed test bergaya Ookla: koneksi paralel yang mengalir terus selama durasi tertentu (tanpa batch).

    Urutan: latensi -> download -> upload. Setiap tahap membuka beberapa koneksi yang terus mengalirkan data;
    kecepatan dihitung dari jumlah byte yang benar-benar lewat (jendela geser 1 detik) dan hasil akhir dihitung
    setelah masa pemanasan TCP. Hasil tiap tahap tersedia segera setelah tahap itu selesai.

    Penolakan server (mis. HTTP 403 dari pemeriksaan bot Cloudflare) ditangani dengan "tangga" target: profil header
    mirip browser -> profil polos (ukuran lebih kecil) -> server cadangan (download/latensi). Setiap penolakan dan
    error dicatat lengkap (URL, status, header, cuplikan isi respons) di ErrorLog untuk diekspor ke debug JSON.
    """

    DOWNLOAD_BYTES = 100_000_000   # ukuran permintaan profil "browser"
    PLAIN_DOWNLOAD_BYTES = 25_000_000
    UPLOAD_CLAIM_BYTES = 50_000_000
    CONNECTIONS = 4
    PHASE_SECONDS = 12.0
    WARMUP_SECONDS = 2.0
    SAMPLE_INTERVAL = 0.2
    WINDOW_SECONDS = 1.0
    LATENCY_SAMPLES = 10
    CHUNK_SIZE = 64 * 1024
    NO_DATA_SECONDS = 5.0           # tanpa satu byte pun selama ini pada satu target -> pindah/ gagal
    RATE_LIMIT_GRACE_SECONDS = 3.0  # HTTP 429 berulang tanpa data selama ini pada satu target -> pindah/ gagal
    # Server cadangan (download & latensi) di Singapura bila Cloudflare menolak; upload tetap ke endpoint utama.
    FALLBACK_DOWNLOADS = (
        "http://speedtest.singapore.linode.com/100MB-singapore.bin",
        "https://sgp-ping.vultr.com/vultr.com.100MB.bin",
    )
    # Server Ookla (speedtest.net): daftar server terdekat -> ukur latensi -> pakai yang tercepat. Protokol HTTP publik
    # yang dipakai klien pihak ketiga: latency.txt, random4000x4000.jpg (download), upload.php, HANYA lewat HTTPS.
    USE_OOKLA = True
    OOKLA_SERVER_LIST_URL = "https://www.speedtest.net/api/js/servers?engine=js&https_functional=true&limit=10"
    OOKLA_SCHEME = "https"
    OOKLA_CONNECTIONS = 16          # Ookla memakai banyak koneksi paralel agar jalur dengan RTT besar tetap penuh
    OOKLA_UPLOAD_BYTES = 8 * 1024 * 1024
    OOKLA_CANDIDATES = 3            # jumlah server terdekat yang diukur latensinya
    OOKLA_KEEP = 2                  # server Ookla yang dimasukkan ke tangga (terbaik + cadangannya)
    OOKLA_CACHE_SECONDS = 600
    # Bobot progres keseluruhan per tahap: (awal, lebar)
    PHASE_SPAN = {"latency": (0.0, 0.1), "download": (0.1, 0.45), "upload": (0.55, 0.45)}

    def __init__(self, endpoint_provider=None, error_log=None):
        self._endpoint_provider = endpoint_provider or (lambda: SPEED_TEST_ENDPOINT)
        self._errors = error_log if error_log is not None else ErrorLog()
        self._lock = threading.Lock()
        self._thread = None
        self._cancel = threading.Event()
        self._run_id = 0
        self._ssl_context = None
        self._upload_chunk = os.urandom(self.CHUNK_SIZE)
        self._ookla_targets = []
        self._ookla_cache = None
        self._nonce = 0
        self._state = self._blank_state(0)

    # ------------------------------------------------------------------ status
    @staticmethod
    def _blank_state(run_id, running=False):
        return {
            "run_id": run_id, "running": running, "phase": "idle", "message": "", "error": None,
            "elapsed": 0.0, "progress": 0.0, "server": "",
            "servers": {"latency": None, "download": None, "upload": None},
            "current": {"latency": None, "download": None, "upload": None},
            "samples": {"latency": [], "download": [], "upload": []},
            "results": {"latency": None, "download": None, "upload": None},
            "phase_errors": {},
        }

    def status(self):
        with self._lock:
            return copy.deepcopy(self._state)

    def diagnostic_snapshot(self):
        """Ringkasan status terakhir untuk debug JSON (tanpa deret sampel yang panjang)."""
        state = self.status()
        return {
            "phase": state["phase"], "running": state["running"], "message": state["message"], "error": state["error"],
            "servers": state["servers"], "results": state["results"], "phase_errors": state["phase_errors"],
            "ookla_servers": [t["label"] for t in self._ookla_targets],
            "sample_counts": {k: len(v) for k, v in state["samples"].items()}, "elapsed": state["elapsed"],
        }

    def _update(self, **fields):
        with self._lock:
            self._state.update(fields)

    def _set_server(self, kind, label):
        with self._lock:
            self._state["servers"][kind] = label

    def _add_sample(self, kind, t, value, phase_fraction):
        start, span = self.PHASE_SPAN[kind]
        with self._lock:
            samples = self._state["samples"][kind]
            samples.append([round(t, 2), round(value, 2)])
            if len(samples) > 400:
                del samples[0]
            self._state["current"][kind] = round(value, 2)
            self._state["elapsed"] = round(t, 2)
            self._state["progress"] = round(min(1.0, start + span * min(1.0, phase_fraction)), 3)

    def _set_result(self, kind, result):
        start, span = self.PHASE_SPAN[kind]
        with self._lock:
            self._state["results"][kind] = result
            self._state["current"][kind] = result.get("avg")
            self._state["progress"] = round(start + span, 3)

    def _record_phase_error(self, kind, message):
        with self._lock:
            self._state["phase_errors"][kind] = message

    def _finish(self, phase, message, error=None):
        with self._lock:
            self._state.update(running=False, phase=phase, message=message, error=error)
            if phase == "done":
                self._state["progress"] = 1.0

    # --------------------------------------------------------------- kendali
    def start(self):
        with self._lock:
            if self._thread is not None and self._thread.is_alive():
                return {"success": False, "error": "Speed test sedang berjalan."}
            self._run_id += 1
            run_id = self._run_id
            self._cancel.clear()
            self._state = self._blank_state(run_id, running=True)
            self._state["message"] = "Menghubungkan ke server speed test…"
            self._thread = threading.Thread(target=self._run, args=(run_id,), daemon=True)
            self._thread.start()
        return {"success": True, "run_id": run_id}

    def cancel(self):
        self._cancel.set()
        return {"success": True}

    def _check_cancel(self):
        if self._cancel.is_set():
            raise _SpeedTestCancelled()

    # ------------------------------------------------------------- target & permintaan
    def _parts(self):
        return urlsplit(self._endpoint_provider())

    def _cloudflare_targets(self):
        label = self._parts().hostname or "server"
        return [
            {"kind": "cloudflare", "profile": "browser", "label": label, "bytes": self.DOWNLOAD_BYTES},
            {"kind": "cloudflare", "profile": "plain", "label": label, "bytes": self.PLAIN_DOWNLOAD_BYTES},
        ]

    def _file_targets(self):
        targets = []
        for url in self.FALLBACK_DOWNLOADS:
            parts = urlsplit(url)
            targets.append({"kind": "file", "profile": "plain", "label": parts.hostname or url, "url": url})
        return targets

    def _resolve(self, target, operation):
        """Mengembalikan (urlsplit, path permintaan) untuk target dan operasi (latency/download/upload)."""
        if target["kind"] == "file":
            parts = urlsplit(target["url"])
            path = (parts.path or "/") + (("?" + parts.query) if parts.query else "")
            return parts, path
        if target["kind"] == "ookla":
            parts = urlsplit(target["base"])
            self._nonce += 1
            nonce = f"x={int(time.time() * 1000)}.{self._nonce}"
            name = {"download": "random4000x4000.jpg", "latency": "latency.txt", "upload": "upload.php"}[operation]
            return parts, f"{parts.path}{name}?{nonce}"
        parts = self._parts()
        base = parts.path.rstrip("/")
        if operation == "download":
            return parts, f"{base}/__down?bytes={target['bytes']}"
        if operation == "latency":
            return parts, f"{base}/__down?bytes=0"
        return parts, f"{base}/__up"

    @staticmethod
    def _request_headers(target, parts):
        if target["profile"] == "browser":
            origin = "https://www.speedtest.net" if target["kind"] == "ookla" else f"{parts.scheme}://{parts.netloc}"
            return {
                "User-Agent": BROWSER_USER_AGENT, "Accept": "*/*", "Accept-Language": "en-US,en;q=0.9",
                "Origin": origin, "Referer": origin + "/", "Sec-Fetch-Dest": "empty", "Sec-Fetch-Mode": "cors",
                "Sec-Fetch-Site": "same-origin", "Cache-Control": "no-cache",
            }
        return {"User-Agent": "curl/8.5.0", "Accept": "*/*"}

    @staticmethod
    def _describe(target):
        return f"{target['label']} ({target['profile']})"

    def _connect(self, parts, timeout=8):
        if parts.scheme == "https":
            if self._ssl_context is None:
                self._ssl_context = ssl.create_default_context()
            return http.client.HTTPSConnection(parts.hostname, parts.port or 443, timeout=timeout, context=self._ssl_context)
        return http.client.HTTPConnection(parts.hostname, parts.port or 80, timeout=timeout)

    @staticmethod
    def _retry_after(response):
        try:
            value = float(response.getheader("Retry-After") or 2)
        except ValueError:
            value = 2.0
        return min(max(value, 1.0), 10.0)

    @staticmethod
    def _readable(sock):
        try:
            if hasattr(sock, "pending") and sock.pending() > 0:
                return True
            return bool(select.select([sock], [], [], 0)[0])
        except (OSError, ValueError):
            return False

    # ------------------------------------------------------------- pencatatan error
    def _record_http(self, kind, worker, target, method, parts, path, headers, response):
        """Catat penolakan HTTP lengkap (parameter permintaan, header respons, cuplikan isi). Mengembalikan ringkasan."""
        try:
            snippet = response.read(512).decode("utf-8", "replace")
        except Exception:
            snippet = ""
        status = response.status
        self._errors.add(
            "speed_test", kind, f"HTTP {status} {response.reason} dari {target['label']}",
            dedupe_key=("speed", kind, target["label"], target["profile"], status),
            phase=kind, server=target["label"], profile=target["profile"], target_kind=target["kind"], method=method,
            url=f"{parts.scheme}://{parts.netloc}{path}", status=status, reason=response.reason,
            request_headers=headers, response_headers={k.lower(): v for k, v in response.getheaders()},
            body_snippet=snippet, connection=worker,
        )
        return f"{self._describe(target)} HTTP {status}"

    def _record_exception(self, kind, worker, target, parts, path, error):
        self._errors.add(
            "speed_test", kind, f"{type(error).__name__}: {error}",
            dedupe_key=("speed", kind, target["label"], target["profile"], type(error).__name__, str(error)[:80]),
            phase=kind, server=target["label"], profile=target["profile"], target_kind=target["kind"],
            url=f"{parts.scheme}://{parts.netloc}{path}" if parts is not None else None,
            exception=type(error).__name__, error=str(error), connection=worker,
        )

    def _all_targets(self, operation):
        """Tangga target per tahap: server Ookla terdekat -> Cloudflare -> server berkas cadangan (bukan untuk upload)."""
        targets = list(self._ookla_targets) + self._cloudflare_targets()
        if operation != "upload":
            targets += self._file_targets()
        return targets

    def _ookla_target(self, server):
        label = f"Ookla · {server['sponsor']} — {server['name']}" if server.get("sponsor") else f"Ookla · {server['host']}"
        return {"kind": "ookla", "profile": "browser", "label": label, "host": server["host"],
                "base": f"{self.OOKLA_SCHEME}://{server['host']}/speedtest/", "connections": self.OOKLA_CONNECTIONS,
                "upload_bytes": self.OOKLA_UPLOAD_BYTES, "server_id": server.get("id")}

    def _ookla_probe_ms(self, target):
        """Median 3 permintaan latency.txt (koneksi baru, sampel pertama dibuang) untuk memilih server tercepat."""
        parts, _ = self._resolve(target, "latency")
        headers = self._request_headers(target, parts)
        values = []
        conn = None
        try:
            conn = self._connect(parts, timeout=3)
            for index in range(4):
                _, path = self._resolve(target, "latency")
                started = time.perf_counter()
                conn.request("GET", path, headers=headers)
                response = conn.getresponse()
                response.read()
                if response.status >= 400:
                    return None
                if index:
                    values.append((time.perf_counter() - started) * 1000)
        except Exception:
            return None
        finally:
            if conn is not None:
                try:
                    conn.close()
                except Exception:
                    pass
        return sorted(values)[len(values) // 2] if values else None

    def _discover_ookla(self):
        """Cari server Ookla terdekat dan pilih yang latensinya terendah. Gagal -> tangga lanjut ke Cloudflare."""
        self._ookla_targets = []
        if not self.USE_OOKLA:
            return
        cached = self._ookla_cache
        if cached is not None and time.monotonic() - cached[0] < self.OOKLA_CACHE_SECONDS:
            self._ookla_targets = list(cached[1])
            return
        self._update(message="Mencari server Ookla terdekat…")
        conn = None
        try:
            parts = urlsplit(self.OOKLA_SERVER_LIST_URL)
            headers = {"User-Agent": BROWSER_USER_AGENT, "Accept": "application/json, text/plain, */*", "Accept-Language": "en-US,en;q=0.9",
                       "Referer": "https://www.speedtest.net/"}
            conn = self._connect(parts, timeout=8)
            path = parts.path + (("?" + parts.query) if parts.query else "")
            conn.request("GET", path, headers=headers)
            response = conn.getresponse()
            body = response.read()
            if response.status != 200:
                self._record_http("ookla_discovery", 0, {"kind": "ookla", "profile": "browser", "label": parts.hostname or "speedtest.net"},
                                  "GET", parts, path, headers, types.SimpleNamespace(
                                      status=response.status, reason=response.reason, getheaders=response.getheaders,
                                      read=lambda n=0, _b=body: _b[:n]))
                return
            servers = []
            for item in json.loads(body.decode("utf-8", "replace")):
                if isinstance(item, dict) and item.get("host"):
                    servers.append({"host": str(item["host"]), "name": str(item.get("name", "")), "sponsor": str(item.get("sponsor", "")),
                                    "id": item.get("id"), "distance": item.get("distance")})
        except Exception as e:
            self._errors.add("speed_test", "ookla_discovery", f"{type(e).__name__}: {e}",
                             dedupe_key=("ookla_discovery", type(e).__name__, str(e)[:80]), url=self.OOKLA_SERVER_LIST_URL,
                             exception=type(e).__name__, error=str(e))
            return
        finally:
            if conn is not None:
                try:
                    conn.close()
                except Exception:
                    pass
        scored = []
        for server in servers[:self.OOKLA_CANDIDATES]:
            self._check_cancel()
            target = self._ookla_target(server)
            latency = self._ookla_probe_ms(target)
            if latency is not None:
                scored.append((latency, target))
        scored.sort(key=lambda item: item[0])
        self._ookla_targets = [target for _, target in scored[:self.OOKLA_KEEP]]
        if not self._ookla_targets:
            self._errors.add("speed_test", "ookla_no_server", "Tidak ada server Ookla yang merespons latency.txt",
                             dedupe_key=("ookla_no_server",), candidates=[t["host"] for t in map(self._ookla_target, servers[:self.OOKLA_CANDIDATES])])
        else:
            self._ookla_cache = (time.monotonic(), list(self._ookla_targets))

    # ------------------------------------------------------------- orkestrasi
    def _run(self, run_id):
        t0 = time.perf_counter()
        try:
            self._update(server=self._parts().hostname or "")
            self._discover_ookla()
            phases = (
                ("latency", lambda: self._phase_latency(t0)),
                ("download", lambda: self._phase_stream("download", t0, self._download_worker, self._all_targets("download"))),
                ("upload", lambda: self._phase_stream("upload", t0, self._upload_worker, self._all_targets("upload"))),
            )
            for kind, runner in phases:
                self._check_cancel()
                try:
                    runner()
                except _PhaseFailed as failure:
                    self._record_phase_error(kind, str(failure))
                    self._errors.add("speed_test", f"{kind}_failed", str(failure),
                                     dedupe_key=("speed_failed", kind, str(failure)[:160]), phase=kind,
                                     rate_limited=failure.rate_limited, **failure.details)
                    if failure.rate_limited:
                        raise
            state = self.status()
            errors = state["phase_errors"]
            if errors and not any(state["results"].values()):
                self._finish("error", "Speed test gagal.", "; ".join(errors.values()))
            elif errors:
                self._finish("done", "Selesai (sebagian tahap gagal).", "; ".join(errors.values()))
            else:
                self._finish("done", "Selesai.")
        except _SpeedTestCancelled:
            self._finish("cancelled", "Dibatalkan.")
        except _PhaseFailed as failure:
            self._finish("error", "Speed test dihentikan.", str(failure))
        except Exception as e:
            self._errors.add("speed_test", "run", f"{type(e).__name__}: {e}",
                             dedupe_key=("speed_run", type(e).__name__, str(e)[:100]), traceback=traceback.format_exc()[-1500:])
            self._finish("error", "Speed test gagal.", f"{type(e).__name__}: {e}")

    # ---------------------------------------------------------------- latensi
    def _phase_latency(self, t0):
        self._update(phase="latency", message="Mengukur latensi…")
        failures = []
        for target in self._all_targets("latency"):
            self._check_cancel()
            try:
                values = self._measure_latency(target, t0)
            except _TargetRejected as rejected:
                failures.append((rejected.summary, rejected.status))
                continue
            jitter = sum(abs(a - b) for a, b in zip(values[1:], values[:-1])) / (len(values) - 1) if len(values) > 1 else 0.0
            self._set_server("latency", target["label"])
            self._set_result("latency", {
                "avg": round(sum(values) / len(values), 1), "min": round(min(values), 1), "max": round(max(values), 1),
                "jitter": round(jitter, 1), "count": len(values), "server": target["label"],
            })
            return
        rate_limited = bool(failures) and all(status == 429 for _, status in failures)
        summaries = [summary for summary, _ in failures]
        raise _PhaseFailed("Gagal mengukur latensi: " + "; ".join(summaries) + ". Detail teknis ikut tersimpan di debug JSON.",
                           rate_limited=rate_limited, details={"attempts": summaries})

    def _measure_latency(self, target, t0):
        parts, path = self._resolve(target, "latency")
        method = "HEAD" if target["kind"] == "file" else "GET"
        headers = self._request_headers(target, parts)
        values = []
        conn = None
        try:
            conn = self._connect(parts, timeout=4)
            for index in range(self.LATENCY_SAMPLES + 1):
                self._check_cancel()
                started = time.perf_counter()
                conn.request(method, path, headers=headers)
                response = conn.getresponse()
                if response.status >= 400:
                    summary = self._record_http("latency", 0, target, method, parts, path, headers, response)
                    raise _TargetRejected(summary, response.status)
                response.read()
                elapsed_ms = (time.perf_counter() - started) * 1000
                if response.will_close:
                    conn.close()
                    conn = self._connect(parts, timeout=4)
                if index == 0:
                    continue   # sampel pertama (jabat tangan TLS) dibuang
                values.append(elapsed_ms)
                self._add_sample("latency", time.perf_counter() - t0, elapsed_ms, index / self.LATENCY_SAMPLES)
                time.sleep(0.12)
        except (_TargetRejected, _SpeedTestCancelled):
            raise
        except Exception as e:
            self._record_exception("latency", 0, target, parts, path, e)
            if not values:
                raise _TargetRejected(f"{self._describe(target)} {type(e).__name__}: {e}")
        finally:
            if conn is not None:
                try:
                    conn.close()
                except Exception:
                    pass
        return values

    # ------------------------------------------------------- download / upload
    def _download_worker(self, ctl, index):
        time.sleep(min(0.15 * index, 0.6))   # koneksi dibuka bergiliran agar tidak memicu pembatasan laju
        failures = 0
        while not ctl.stop.is_set():
            ctl.wait_if_limited()
            if ctl.stop.is_set():
                break
            target_index, target = ctl.current()
            if target is None:
                break
            if index >= target.get("connections", self.CONNECTIONS):
                ctl.stop.wait(0.3)   # pekerja ekstra hanya dipakai target yang butuh lebih banyak koneksi (Ookla)
                continue
            conn = None
            parts, path = None, ""
            try:
                parts, path = self._resolve(target, "download")
                headers = self._request_headers(target, parts)
                conn = self._connect(parts)
                conn.request("GET", path, headers=headers)
                response = conn.getresponse()
                if response.status == 429:
                    self._record_http("download", index, target, "GET", parts, path, headers, response)
                    ctl.note_rate_limit(self._retry_after(response))
                    continue
                if response.status >= 400:
                    summary = self._record_http("download", index, target, "GET", parts, path, headers, response)
                    ctl.advance(target_index, summary)   # coba profil/server berikutnya
                    continue
                failures = 0
                while not ctl.stop.is_set():
                    chunk = response.read(131072)
                    if not chunk:
                        break
                    ctl.add_bytes(len(chunk), target_index)
            except Exception as e:
                if ctl.stop.is_set():
                    break
                failures += 1
                ctl.note_error(e)
                self._record_exception("download", index, target, parts, path, e)
                if failures >= 8:
                    ctl.advance(target_index, f"{self._describe(target)} {type(e).__name__}")
                    failures = 0
                else:
                    ctl.stop.wait(0.4)
            finally:
                if conn is not None:
                    try:
                        conn.close()
                    except Exception:
                        pass

    def _upload_worker(self, ctl, index):
        chunk = self._upload_chunk
        size = len(chunk)
        time.sleep(min(0.15 * index, 0.6))
        failures = 0

        def rejected(answered, target_index, target, parts, path, headers):
            """Proses balasan server. True bila permintaan ditolak (429 / 4xx / 5xx) sehingga siklus diulang."""
            status = answered.status
            if status == 429:
                self._record_http("upload", index, target, "POST", parts, path, headers, answered)
                ctl.note_rate_limit(self._retry_after(answered))
                return True
            if status >= 400:
                summary = self._record_http("upload", index, target, "POST", parts, path, headers, answered)
                ctl.advance(target_index, summary)   # coba profil/server berikutnya
                return True
            try:
                answered.read()
            except Exception:
                pass
            return False

        while not ctl.stop.is_set():
            ctl.wait_if_limited()
            if ctl.stop.is_set():
                break
            target_index, target = ctl.current()
            if target is None:
                break
            if index >= target.get("connections", self.CONNECTIONS):
                ctl.stop.wait(0.3)   # pekerja ekstra hanya dipakai target yang butuh lebih banyak koneksi (Ookla)
                continue
            conn = None
            parts, path, headers = None, "", {}
            try:
                parts, path = self._resolve(target, "upload")
                headers = self._request_headers(target, parts)
                claim = target.get("upload_bytes", self.UPLOAD_CLAIM_BYTES)
                headers = dict(headers, **{"Content-Type": "application/octet-stream", "Content-Length": str(claim)})
                conn = self._connect(parts)
                # Byte upload dihitung saat diserahkan ke kernel. Buffer kirim yang membesar (autotuning) ikut terhitung
                # dan menggelembungkan hasil, jadi dibatasi 512 KB per koneksi (cukup untuk >1 Gbps pada RTT 50 ms).
                conn.connect()
                try:
                    conn.sock.setsockopt(socket.SOL_SOCKET, socket.SO_SNDBUF, 512 * 1024)
                except OSError:
                    pass
                conn.putrequest("POST", path, skip_accept_encoding=True)
                for name, value in headers.items():
                    conn.putheader(name, value)
                conn.endheaders()
                sock = conn.sock
                sent = 0
                answered = None
                while sent < claim and not ctl.stop.is_set():
                    conn.send(chunk)   # memblokir sampai data diterima kernel: laju = kecepatan jalur sebenarnya
                    ctl.add_bytes(size, target_index)
                    sent += size
                    if self._readable(sock):
                        answered = conn.getresponse()   # server menjawab sebelum selesai (mis. 429/403)
                        break
                if answered is None and not ctl.stop.is_set():
                    answered = conn.getresponse()
                if answered is not None and rejected(answered, target_index, target, parts, path, headers):
                    continue
                failures = 0
            except Exception as e:
                if ctl.stop.is_set():
                    break
                # Server sering menjawab (mis. 403) lalu menutup koneksi: pengiriman berikutnya gagal, tetapi
                # jawabannya mungkin masih bisa dibaca. Utamakan mencatat penolakan HTTP yang sebenarnya.
                early = None
                if conn is not None and getattr(conn, "sock", None) is not None:
                    try:
                        early = conn.getresponse()
                    except Exception:
                        early = None
                if early is not None and early.status >= 400:
                    rejected(early, target_index, target, parts, path, headers)
                    continue
                failures += 1
                ctl.note_error(e)
                self._record_exception("upload", index, target, parts, path, e)
                if failures >= 8:
                    ctl.advance(target_index, f"{self._describe(target)} {type(e).__name__}")
                    failures = 0
                else:
                    ctl.stop.wait(0.4)
            finally:
                if conn is not None:
                    try:
                        conn.close()
                    except Exception:
                        pass

    def _ladder_failure(self, kind, ctl, label):
        attempts = list(ctl.attempts)
        rate_limited = bool(attempts) and all("HTTP 429" in item for item in attempts)
        message = (f"Semua server/profil gagal pada tahap {label.lower()}: " + "; ".join(attempts)
                   + ". Detail teknis ikut tersimpan di debug JSON.")
        return _PhaseFailed(message, rate_limited=rate_limited, details={"attempts": attempts, "errors": ctl.errors[:5]})

    def _phase_stream(self, kind, t0, worker, targets):
        label = "Download" if kind == "download" else "Upload"
        self._update(phase=kind, message=f"{label} berlangsung…")
        ctl = _PhaseControl(targets)
        threads = [threading.Thread(target=worker, args=(ctl, i), daemon=True)
                   for i in range(max(t.get("connections", self.CONNECTIONS) for t in targets))]
        for thread in threads:
            thread.start()
        phase_start = time.perf_counter()
        history = deque([(0.0, 0)])
        window_speeds = []
        warm = None
        rel = 0.0
        total = 0
        try:
            while True:
                time.sleep(self.SAMPLE_INTERVAL)
                self._check_cancel()
                rel = time.perf_counter() - phase_start
                total = ctl.total()
                history.append((rel, total))
                while len(history) > 2 and rel - history[0][0] > self.WINDOW_SECONDS:
                    history.popleft()
                t_old, b_old = history[0]
                speed = ((total - b_old) * 8 / max(rel - t_old, 1e-6)) / 1e6
                if warm is None and rel >= self.WARMUP_SECONDS:
                    warm = (rel, total)
                if warm is not None and rel - warm[0] >= self.WINDOW_SECONDS - 1e-9:
                    window_speeds.append(speed)   # jendela penuh setelah masa pemanasan
                self._add_sample(kind, time.perf_counter() - t0, speed, rel / self.PHASE_SECONDS)
                if ctl.exhausted():
                    # Semua target sudah menolak. Byte yang sempat terkirim sebelum penolakan (terutama upload) bukan
                    # trafik yang diterima server, jadi jangan dianggap hasil.
                    raise self._ladder_failure(kind, ctl, label)
                if total == 0:
                    idle = time.perf_counter() - ctl.changed_at
                    target_index, target = ctl.current()
                    if ctl.rate_limited >= 3 and idle > self.RATE_LIMIT_GRACE_SECONDS:
                        reason = f"{self._describe(target)} HTTP 429 berulang"
                    elif idle > self.NO_DATA_SECONDS:
                        detail = ctl.errors[0] if ctl.errors else "tidak ada respons dari server"
                        reason = f"{self._describe(target)} tanpa data ({detail})"
                    else:
                        reason = None
                    if reason is not None:
                        if ctl.has_next():
                            ctl.advance(target_index, reason)
                        else:
                            ctl.attempts.append(reason)
                            raise self._ladder_failure(kind, ctl, label)
                if rel >= self.PHASE_SECONDS:
                    break
        finally:
            ctl.stop.set()
            for thread in threads:
                thread.join(timeout=1.0)
        if warm is not None and window_speeds and rel - warm[0] > 0:
            average = (total - warm[1]) * 8 / (rel - warm[0]) / 1e6
        else:
            average = total * 8 / max(rel, 1e-6) / 1e6
        pool = window_speeds or [average]
        used = ctl.used_label()
        self._set_server(kind, used)
        self._set_result(kind, {
            "avg": round(average, 2), "max": round(max(pool), 2), "min": round(min(pool), 2),
            "bytes": total, "seconds": round(rel, 2), "server": used,
        })


def _classify_ubus_method_error(error):
    """Classify stable firmware capability/auth errors so polling does not spam retries."""
    if not isinstance(error, dict):
        return None
    code = error.get("code")
    message = str(error.get("message") or "").strip().lower()
    if code == -32601 or (code == -32000 and ("object not found" in message or "method not found" in message)):
        return "unsupported"
    if code == -32002 and any(term in message for term in ("access denied", "permission denied", "not permitted")):
        return "denied"
    return None


class Api:
    def __init__(self):
        self._update_progress = {
            "active": False, "percent": 0, "downloaded": 0, "total": 0,
            "speed_bps": 0, "eta_seconds": None, "status": "Siap", "error": None,
        }
        self._update_progress_lock = threading.Lock()
        # Cek internet di-cache & diperbarui di thread latar (lihat _internet_state).
        self._internet_lock = threading.Lock()
        self._internet_session = requests.Session()
        self._internet_ok = False
        self._internet_fail_streak = 0
        self._internet_checked_at = 0.0
        self._internet_checking = False
        self._internet_probed = False
        # Ping dashboard: sesi HTTPS dipertahankan (keep-alive) untuk cadangan bila ICMP tidak tersedia.
        self._ping_session = requests.Session()
        self._ping_warm = False
        # Ping Tools: stream output per baris agar balasan tampil segera seperti CLI.
        self._ping_tool_lock = threading.Lock()
        self._ping_tool_jobs = {}
        self._ping_tool_next_id = 0
        # Konfigurasi pengguna (alamat router) disimpan di berkas JSON.
        self._config_file = _user_config_dir() / "config.json"
        self._history_file = self._config_file.with_name("history.json")
        self._device_file = self._config_file.with_name("device.json")
        self._keylog_file = self._config_file.with_name("keylog.json")
        self._data_usage_file = self._config_file.with_name("data_usage.json")
        self._backup_manager = TktBackupManager(_user_config_dir(), app_version=APP_VERSION)
        self._pending_backup_import = None
        self._pending_tkt_public_identity = None
        self._wan_diagnostics_file = self._config_file.with_name("wan_diagnostics.json")
        self._wan_diagnostics_lock = threading.RLock()
        self._history_lock = threading.Lock()
        self._aux_json_lock = threading.Lock()
        self._config = None
        self._config_lock = threading.Lock()
        self._config_write_lock = threading.Lock()   # menyerialkan baca-ubah-tulis berkas konfigurasi antar-thread
        self._errors = ErrorLog()          # catatan error yang ikut diekspor ke debug JSON
        if os.name == "nt":
            handler_ok = bool(SHELL_HANDLER_STATUS.get("registered"))
            handler_disabled = SHELL_HANDLER_STATUS.get("reason") == "disabled_internal_metadata_only"
            self._errors.add("artifact_metadata", "windows_shell_handler_registration",
                "Windows Explorer integration intentionally disabled; TKT metadata remains embedded." if handler_disabled else ("Windows Explorer property handler registered." if handler_ok else "Windows Explorer property handler registration unavailable."),
                level="info" if handler_ok or handler_disabled else "warning", **SHELL_HANDLER_STATUS)
        self._backup_manager.event_logger = self._log_backup_event
        # Catat lokasi absolut file persisten sejak startup agar folder aktif EXE jelas.
        self._log_storage_file_locations()
        # Router login state is memory-only: never persisted to config or diagnostic files.
        self._router_session_token = None
        self._router_session_expiry = 0.0
        self._router_refresh_password = None  # RAM-only; never persisted or exported.
        self._router_session_lock = threading.Lock()
        self._router_refresh_lock = threading.Lock()
        self._router_method_lock = threading.Lock()
        self._unsupported_router_methods = set()
        # WebUI keylog authentication cookie; volatile in-memory only.
        self._router_webtoken = None
        self._router_webtoken_lock = threading.Lock()
        self._last_icmp = None
        self._speed_engine = SpeedTestEngine(error_log=self._errors)
        threading.Thread(target=self._backup_startup_maintenance, name="tkt-backup-startup", daemon=True).start()


    # --- Universal .tkt backup & restore (Windows-first) --------------------------------------------
    def _log_backup_event(self, source, operation, message, level="info", **details):
        """Route backup lifecycle events into the same sanitized ErrorLog exported as debug JSON."""
        self._errors.add(source, operation, message,
                         level=level, **details)

    def _backup_startup_maintenance(self):
        try:
            schedule = self._backup_manager.ensure_windows_task()
            if schedule.get("success"):
                self._backup_manager._write_state(schedule_error=None)
            elif schedule.get("supported"):
                self._backup_manager._write_state(schedule_error=schedule.get("error", "Penjadwalan tidak tersedia."))
                _write_startup_log("backup_schedule_warning", schedule.get("error", "Penjadwalan tidak tersedia."))
            result = self._backup_manager.run_auto_backup()
            _write_startup_log("backup_startup_check", json.dumps(result, ensure_ascii=False))
            # Keep a low-frequency in-process check as a permission-independent fallback.
            def periodic_backup_check():
                while True:
                    time.sleep(3600)
                    try:
                        outcome = self._backup_manager.run_auto_backup()
                        _write_startup_log("backup_periodic_check", json.dumps(outcome, ensure_ascii=False))
                    except Exception:
                        _write_startup_log("backup_periodic_check_error", traceback.format_exc())
            threading.Thread(target=periodic_backup_check, name="tkt-backup-periodic", daemon=True).start()
        except Exception:
            _write_startup_log("backup_startup_error", traceback.format_exc())

    @staticmethod
    def _backup_categories(payload):
        try:
            values = json.loads(payload) if isinstance(payload, str) else payload
            if not isinstance(values, list):
                raise ValueError
            allowed = {"configuration", "preferences", "monitoring", "devices", "events", "data_usage", "wan_diagnostics"}
            selected = {str(value) for value in values if str(value) in allowed}
            if not selected:
                raise ValueError
            return selected
        except Exception:
            raise ValueError("Kategori backup tidak valid atau belum dipilih.")

    def backup_export_dialog(self, categories_json="[]", encrypted=False, password=""):
        try:
            categories = self._backup_categories(categories_json)
            filename = "IRA-ZTE-Backup-" + datetime.now().astimezone().strftime("%Y-%m-%d-%H%M%S") + "-" + _timezone_label(datetime.now().astimezone()) + ".tkt"
            windows = getattr(webview, "windows", None) or []
            if not windows:
                return {"success": False, "error": "Jendela aplikasi belum siap."}
            dialog_type = webview.FileDialog.SAVE if hasattr(webview, "FileDialog") else webview.SAVE_DIALOG
            result = windows[0].create_file_dialog(
                dialog_type, directory=str(self._default_export_dir()), save_filename=filename,
                file_types=("IRA ZTE Backup (*.tkt)", "Semua file (*.*)"),
            )
            if not result:
                return {"success": False, "cancelled": True}
            chosen = Path(result if isinstance(result, (str, os.PathLike)) else result[0])
            if chosen.suffix.lower() != ".tkt":
                chosen = chosen.with_suffix(".tkt")
            outcome = self._backup_manager.export(chosen, categories=categories,
                                                   password=str(password) if encrypted else None)
            return outcome
        except Exception as exc:
            self._errors.add("backup", "export_dialog_failed", f"{type(exc).__name__}: {exc}",
                             level="error", encrypted=bool(encrypted))
            return {"success": False, "error": f"{type(exc).__name__}: {exc}"}

    def backup_import_dialog(self, password=""):
        try:
            windows = getattr(webview, "windows", None) or []
            if not windows:
                return {"success": False, "error": "Jendela aplikasi belum siap."}
            dialog_type = webview.FileDialog.OPEN if hasattr(webview, "FileDialog") else webview.OPEN_DIALOG
            result = windows[0].create_file_dialog(
                dialog_type, directory=str(self._default_export_dir()),
                file_types=("IRA ZTE Backup (*.tkt)",),
            )
            if not result:
                return {"success": False, "cancelled": True}
            chosen = Path(result if isinstance(result, (str, os.PathLike)) else result[0]).resolve()
            preview = self._backup_manager.inspect(chosen, password=str(password or "") or None)
            self._pending_backup_import = str(chosen)
            return {"success": True, "path": chosen.name, "preview": preview}
        except Exception as exc:
            self._pending_backup_import = None
            self._errors.add("backup", "import_dialog_failed", f"{type(exc).__name__}: {exc}",
                             level="error", encrypted=bool(password))
            return {"success": False, "error": f"{type(exc).__name__}: {exc}"}

    def backup_restore(self, mode="merge", categories_json="[]", password=""):
        try:
            if not self._pending_backup_import:
                return {"success": False, "error": "Pilih dan validasi file backup terlebih dahulu."}
            categories = self._backup_categories(categories_json)
            # Freeze all active JSON writers while the staged restore/rollback runs.
            with self._history_lock, self._aux_json_lock, self._config_write_lock:
                result = self._backup_manager.restore(
                    self._pending_backup_import, mode=str(mode),
                    categories=categories, password=str(password or "") or None,
                )
                if result.get("success"):
                    with self._config_lock:
                        self._config = None
                    self._load_config()
            self._pending_backup_import = None
            return result
        except Exception as exc:
            self._errors.add("backup", "restore_api_failed", f"{type(exc).__name__}: {exc}",
                             level="error", mode=str(mode))
            return {"success": False, "error": f"{type(exc).__name__}: {exc}"}

    def reload_application(self):
        """Reload the embedded HTML through pywebview, preserving the native window."""
        try:
            windows = getattr(webview, "windows", None) or []
            if not windows:
                raise RuntimeError("Jendela WebView tidak tersedia untuk memuat ulang aplikasi.")

            window = windows[0]

            def reload_window():
                try:
                    window.load_html(HTML_CONTENT)
                    self._errors.add(
                        "backup", "restore_ui_reload_scheduled",
                        "HTML aplikasi dimuat ulang melalui WebView setelah restore.",
                        level="info",
                    )
                    _write_startup_log("restore_ui_reload", "HTML_CONTENT dimuat ulang melalui Window.load_html.")
                except Exception as exc:
                    self._errors.add(
                        "backup", "restore_ui_reload_failed",
                        f"{type(exc).__name__}: {exc}", level="error",
                    )
                    _write_startup_log("restore_ui_reload_failed", traceback.format_exc())

            # Jangan mengganti dokumen sebelum bridge API sempat mengirim respons ke JavaScript.
            timer = threading.Timer(0.35, reload_window)
            timer.daemon = True
            timer.start()
            self._errors.add(
                "backup", "restore_ui_reload_requested",
                "Permintaan reload aplikasi dijadwalkan melalui pywebview Window.load_html.",
                level="info",
            )
            return {"success": True, "scheduled": True}
        except Exception as exc:
            self._errors.add("backup", "restore_ui_reload_request_failed",
                             f"{type(exc).__name__}: {exc}", level="error")
            return {"success": False, "error": f"{type(exc).__name__}: {exc}"}

    def backup_status(self):
        try:
            return self._backup_manager.status()
        except Exception as exc:
            self._errors.add("backup", "status_failed", f"{type(exc).__name__}: {exc}", level="warning")
            return {"success": False, "error": f"{type(exc).__name__}: {exc}"}

    def backup_identity_status(self):
        """Return the current public identity and trusted-key list, never private material."""
        try:
            _, identity = get_default_signing_identity()
            trusted = list_trusted_identities()
            warning = identity.get("_selection_warning")
            if warning:
                self._errors.add("backup_identity", "official_identity_unavailable_personal_selected",
                                 "Kunci official tidak tersedia atau fingerprint tidak cocok; identitas personal sedang aktif.",
                                 level="warning", identity_type=identity.get("identity_type"),
                                 fingerprint=identity.get("fingerprint"), reason=warning)
            self._errors.add("backup_identity", "identity_status_loaded",
                             "Status signing identity berhasil dibaca.",
                             level="info", identity_type=identity.get("identity_type"),
                             fingerprint=identity.get("fingerprint"),
                             trusted_count=len(trusted), selection_warning=bool(warning))
            return {"success": True, "identity": export_public_identity(identity), "trusted": trusted,
                    "selection_warning": warning,
                    "selection_warning_message": (
                        "Kunci official TheKingTermux tidak tersedia atau tidak cocok. Backup akan ditandatangani dengan identitas personal; periksa fingerprint sebelum melanjutkan."
                        if warning else None
                    )}
        except Exception as exc:
            self._errors.add("backup_identity", "identity_status_failed",
                             f"{type(exc).__name__}: {exc}", level="warning")
            try:
                trusted = list_trusted_identities()
            except Exception:
                trusted = []
            return {"success": False, "error": f"{type(exc).__name__}: {exc}",
                    "trusted": trusted}

    def backup_identity_export_dialog(self):
        try:
            _, identity = get_default_signing_identity()
            windows = getattr(webview, "windows", None) or []
            if not windows:
                return {"success": False, "error": "Jendela aplikasi belum siap."}
            filename = "IRA-ZTE-Identity-" + str(identity.get("fingerprint", "")[:12]) + ".tkt-identity.json"
            dialog_type = webview.FileDialog.SAVE if hasattr(webview, "FileDialog") else webview.SAVE_DIALOG
            result = windows[0].create_file_dialog(
                dialog_type, directory=str(self._default_export_dir()), save_filename=filename,
                file_types=("TKT Public Identity (*.json)",),
            )
            if not result:
                return {"success": False, "cancelled": True}
            chosen = Path(result if isinstance(result, (str, os.PathLike)) else result[0])
            if chosen.suffix.lower() != ".json":
                chosen = chosen.with_suffix(".tkt-identity.json")
            export_public_identity(identity, chosen)
            self._errors.add("backup_identity", "public_identity_exported",
                             "Public identity berhasil diekspor; private key tidak disertakan.",
                             level="success", fingerprint=identity.get("fingerprint"))
            return {"success": True, "path": str(chosen), "fingerprint": identity.get("fingerprint")}
        except Exception as exc:
            self._errors.add("backup_identity", "public_identity_export_failed",
                             f"{type(exc).__name__}: {exc}", level="error")
            return {"success": False, "error": f"{type(exc).__name__}: {exc}"}

    def backup_identity_import_dialog(self):
        try:
            windows = getattr(webview, "windows", None) or []
            if not windows:
                return {"success": False, "error": "Jendela aplikasi belum siap."}
            dialog_type = webview.FileDialog.OPEN if hasattr(webview, "FileDialog") else webview.OPEN_DIALOG
            result = windows[0].create_file_dialog(
                dialog_type, directory=str(self._default_export_dir()),
                file_types=("TKT Public Identity (*.json)",),
            )
            if not result:
                return {"success": False, "cancelled": True}
            chosen = Path(result if isinstance(result, (str, os.PathLike)) else result[0]).resolve()
            identity = import_public_identity(chosen)
            self._pending_tkt_public_identity = identity
            self._errors.add("backup_identity", "public_identity_import_preview",
                             "Public identity dibaca; belum dipercaya sampai fingerprint dikonfirmasi.",
                             level="info", fingerprint=identity.get("fingerprint"))
            return {"success": True, "identity": identity,
                    "message": "Identity belum dipercaya. Cocokkan fingerprint melalui jalur terpisah."}
        except Exception as exc:
            self._pending_tkt_public_identity = None
            self._errors.add("backup_identity", "public_identity_import_failed",
                             f"{type(exc).__name__}: {exc}", level="error")
            return {"success": False, "error": f"{type(exc).__name__}: {exc}"}

    def backup_identity_trust_pending(self, confirmed_fingerprint=""):
        try:
            identity = self._pending_tkt_public_identity
            if not identity:
                return {"success": False, "error": "Impor public identity terlebih dahulu."}
            expected = str(identity.get("fingerprint") or "").lower()
            supplied = str(confirmed_fingerprint or "").lower().replace(":", "").strip()
            if not supplied or supplied != expected:
                return {"success": False, "error": "Fingerprint konfirmasi tidak cocok."}
            add_trusted_publisher(expected, identity.get("display_name") or "Personal")
            self._pending_tkt_public_identity = None
            self._errors.add("backup_identity", "personal_identity_trusted",
                             "Personal identity dipercaya setelah fingerprint dikonfirmasi.",
                             level="success", fingerprint=expected)
            return {"success": True, "trusted": list_trusted_identities()}
        except Exception as exc:
            self._errors.add("backup_identity", "personal_identity_trust_failed",
                             f"{type(exc).__name__}: {exc}", level="error")
            return {"success": False, "error": f"{type(exc).__name__}: {exc}"}

    def backup_identity_revoke(self, fingerprint="", confirmed_fingerprint=""):
        try:
            target = str(fingerprint or "").lower().replace(":", "").strip()
            confirmed = str(confirmed_fingerprint or "").lower().replace(":", "").strip()
            if not target or target != confirmed:
                return {"success": False, "error": "Ketik fingerprint lengkap untuk mengonfirmasi pencabutan."}
            changed = revoke_trusted_publisher(target)
            self._errors.add("backup_identity", "personal_identity_revoked",
                             "Trust personal identity dicabut." if changed else "Fingerprint tidak ditemukan di trust store.",
                             level="warning", fingerprint=target, changed=changed)
            return {"success": True, "revoked": changed, "trusted": list_trusted_identities()}
        except Exception as exc:
            self._errors.add("backup_identity", "personal_identity_revoke_failed",
                             f"{type(exc).__name__}: {exc}", level="error")
            return {"success": False, "error": f"{type(exc).__name__}: {exc}"}

    def backup_operation_status(self):
        try:
            return self._backup_manager.operation_status()
        except Exception as exc:
            return {"stage": "Gagal membaca progres", "percent": 0, "done": True,
                    "error": f"{type(exc).__name__}: {exc}"}

    def backup_open_folder(self):
        try:
            folder = self._backup_manager.auto_dir
            folder.mkdir(parents=True, exist_ok=True)
            if os.name == "nt":
                os.startfile(str(folder))
            else:
                import webbrowser
                webbrowser.open(folder.as_uri())
            return {"success": True, "path": str(folder)}
        except Exception as exc:
            return {"success": False, "error": f"{type(exc).__name__}: {exc}"}

    def backup_delete_automatic(self):
        try:
            return self._backup_manager.delete_automatic()
        except Exception as exc:
            return {"success": False, "error": f"{type(exc).__name__}: {exc}"}

    def _storage_file_paths(self):
        paths = {
            "config.json": str(self._config_file.resolve()),
            "history.json": str(self._history_file.resolve()),
            "device.json": str(self._device_file.resolve()),
            "keylog.json": str(self._keylog_file.resolve()),
            "data_usage.json": str(self._data_usage_file.resolve()),
            "wan_diagnostics.json": str(self._wan_diagnostics_file.resolve()),
            "startup.log": str((_app_data_dir(os.environ.get("LOCALAPPDATA") or os.environ.get("APPDATA") or str(Path.home())) / "logs" / "startup.log").resolve()),
        }
        identity_root = Path(os.environ.get("LOCALAPPDATA") or Path.home()) / "IRA ZTE Live Signal Charts"
        paths["tkt_signing_key.dpapi"] = str((identity_root / "tkt_signing_key.dpapi").resolve())
        paths["tkt_personal_identity.dpapi"] = str((identity_root / "tkt_personal_identity.dpapi").resolve())
        paths["tkt_personal_identity.json"] = str((identity_root / "tkt_personal_identity.json").resolve())
        paths["trusted_publishers.json"] = str((identity_root / "trusted_publishers.json").resolve())
        return paths

    def _log_storage_file_locations(self):
        paths = self._storage_file_paths()
        for name, file_path in paths.items():
            path = Path(file_path)
            try:
                exists = path.is_file()
                stat = path.stat() if exists else None
                size = stat.st_size if stat else None
                modified = datetime.fromtimestamp(stat.st_mtime, timezone(timedelta(hours=7))).isoformat(timespec="seconds") if stat else None
            except OSError:
                exists, size, modified = False, None, None
            self._errors.add(
                "storage_paths", "resolved", f"Lokasi file {name}",
                dedupe_key=("storage_paths", name, file_path), level="info",
                file=name, file_path=file_path, exists=exists, size_bytes=size, modified_at=modified,
            )
        _write_startup_log("storage_paths", json.dumps(paths, ensure_ascii=False))

    def log_startup_event(self, event, detail=""):
        _write_startup_log(str(event)[:100], str(detail)[:1800])
        return {"success": True}

    def get_update_progress(self):
        with self._update_progress_lock:
            return dict(self._update_progress)

    def _set_update_progress(self, **values):
        with self._update_progress_lock:
            self._update_progress.update(values)

    @staticmethod
    def _default_export_dir():
        home = Path.home()
        for name in ("Downloads", "Documents"):
            candidate = home / name
            if candidate.is_dir():
                return candidate
        return home

    def get_error_log(self):
        """Catatan error backend (untuk ditampilkan/diekspor)."""
        return {"summary": self._errors.summary(), "errors": self._errors.snapshot()}

    def clear_error_log(self):
        self._errors.clear()
        return {"success": True}

    @staticmethod
    def _json_data_summary(data):
        """Ringkasan struktur JSON tanpa mengekspor nilai sensitif atau isi lengkap file."""
        if isinstance(data, dict):
            arrays = {str(key): len(value) for key, value in data.items() if isinstance(value, list)}
            return {
                "root_type": "object",
                "key_count": len(data),
                "keys": sorted(str(key) for key in data.keys())[:40],
                "array_counts": arrays,
            }
        if isinstance(data, list):
            return {"root_type": "array", "item_count": len(data)}
        return {"root_type": type(data).__name__}

    def _record_json_io(self, path, operation, status, data=None, error=None, **details):
        """Masukkan hasil aktual baca/tulis JSON ke Debug Log; nilai file tidak dicatat."""
        file_name = Path(path).name
        level = "error" if error is not None or status == "error" else "info"
        message = f"{file_name} {operation}: {status}"
        if error is not None:
            message += f" ({type(error).__name__}: {error})"
        summary = self._json_data_summary(data) if data is not None else {}
        summary.update(details)
        dedupe_key = (
            "json", file_name, operation, status,
            type(error).__name__ if error is not None else "",
            str(error)[:120] if error is not None else "",
        )
        self._errors.add(
            "json", f"{file_name}:{operation}", message,
            dedupe_key=dedupe_key, level=level,
            file=file_name, file_path=str(Path(path).resolve()), file_operation=operation, status=status, **summary,
        )

    def get_history_json(self):
        """Read non-sensitive signal history and alert preferences from beside config.json."""
        with self._history_lock:
            try:
                if not self._history_file.is_file():
                    data = {}
                    self._record_json_io(self._history_file, "read", "missing", data=data, default_initialized=True)
                else:
                    raw_text = self._history_file.read_text(encoding="utf-8")
                    recovered = False
                    try:
                        data = json.loads(raw_text)
                    except json.JSONDecodeError:
                        # Recover only the unambiguous JSON trailing-comma case.
                        # Keep the original bytes in a timestamped backup before replacing it.
                        repaired_text = re.sub(r",(\s*[}\]])", r"\1", raw_text)
                        if repaired_text == raw_text:
                            raise
                        data = json.loads(repaired_text)
                        backup_path = self._history_file.with_name(
                            self._history_file.name + f".corrupt-{time.time_ns()}.bak"
                        )
                        backup_path.write_text(raw_text, encoding="utf-8")
                        temp_path = self._history_file.with_name(self._history_file.name + ".recovered.tmp")
                        try:
                            temp_path.write_text(repaired_text, encoding="utf-8")
                            os.replace(temp_path, self._history_file)
                        finally:
                            try:
                                temp_path.unlink(missing_ok=True)
                            except OSError:
                                pass
                        raw_text = repaired_text
                        recovered = True
                    if not isinstance(data, dict):
                        raise ValueError("Root history.json harus berupa objek JSON.")
                    self._record_json_io(
                        self._history_file, "read", "recovered" if recovered else "loaded",
                        data=data, size_bytes=len(raw_text.encode("utf-8")),
                        backup=backup_path.name if recovered else None,
                    )
            except (OSError, ValueError) as e:
                self._record_json_io(self._history_file, "read", "error", error=e)
                return {"success": False, "error": f"{type(e).__name__}: {e}"}
        return {"success": True, "data": data}

    def save_history_json(self, payload):
        """Atomically persist history.json and verify the exact file that was written."""
        temp = None
        try:
            data = json.loads(payload) if isinstance(payload, str) else payload
            if not isinstance(data, dict):
                raise ValueError("Format history harus berupa objek JSON.")
            samples = data.get("signal_history", [])
            daily = data.get("daily_uptime_history", [])
            settings = data.get("smart_signal_settings", {})
            quality_history = data.get("quality_score_history", [])
            if not isinstance(samples, list) or not isinstance(daily, list) or not isinstance(settings, dict) or not isinstance(quality_history, list):
                raise ValueError("Struktur history.json tidak valid.")

            clean_samples = []
            for item in samples[-15000:]:
                if not isinstance(item, dict):
                    continue
                stamp = item.get("timestamp")
                if isinstance(stamp, (int, float)) and stamp > 0:
                    clean_samples.append({
                        "timestamp": stamp, "rsrp": item.get("rsrp"), "rssi": item.get("rssi"),
                        "rsrq": item.get("rsrq"), "sinr": item.get("sinr"),
                        "pci": str(item.get("pci") or "")[:40],
                    })

            clean_daily = []
            for item in daily[:14]:
                if isinstance(item, dict) and re.fullmatch("[0-9]{4}-[0-9]{2}-[0-9]{2}", str(item.get("day", ""))):
                    clean_daily.append({
                        "day": str(item["day"]),
                        "up_ms": max(0, int(item.get("up_ms", 0) or 0)),
                        "down_ms": max(0, int(item.get("down_ms", 0) or 0)),
                        "samples": max(0, int(item.get("samples", 0) or 0)),
                    })

            clean_quality_history = []
            for item in quality_history[-10080:]:
                if not isinstance(item, dict):
                    continue
                stamp, score = item.get("timestamp"), item.get("score")
                try:
                    stamp, score = float(stamp), float(score)
                    if 0 < stamp < 1000000000000:
                        stamp *= 1000
                except (TypeError, ValueError):
                    stamp, score = 0, -1
                if stamp > 0 and 0 <= score <= 100:
                    clean_quality_history.append({
                        "timestamp": int(stamp) if stamp == int(stamp) else stamp,
                        "score": int(round(score)),
                    })

            clean_settings = {
                "enabled": bool(settings.get("enabled", True)),
                "rsrp": max(-150, min(-50, float(settings.get("rsrp", -110)))),
                "rsrq": max(-40, min(0, float(settings.get("rsrq", -18)))),
                "snr": max(-20, min(50, float(settings.get("snr", 3)))),
            }

            # Cap history.json at 5 MB by dropping oldest samples first.
            history_max_bytes = 5 * 1024 * 1024

            def encode_history(sig, qual):
                result = {
                    "version": 1,
                    "signal_history": sig,
                    "quality_score_history": qual,
                    "smart_signal_settings": clean_settings,
                    "daily_uptime_history": clean_daily,
                }
                encoded_text = json.dumps(result, ensure_ascii=False, indent=2)
                return encoded_text, result

            encoded, clean = encode_history(clean_samples, clean_quality_history)
            while len(encoded.encode("utf-8")) > history_max_bytes and (clean_samples or clean_quality_history):
                if len(clean_samples) >= len(clean_quality_history) and clean_samples:
                    clean_samples = clean_samples[max(1, len(clean_samples) // 20):]
                elif clean_quality_history:
                    clean_quality_history = clean_quality_history[max(1, len(clean_quality_history) // 20):]
                encoded, clean = encode_history(clean_samples, clean_quality_history)
            encoded_bytes = encoded.encode("utf-8")
            if len(encoded_bytes) > history_max_bytes:
                raise ValueError("Ukuran history.json melebihi batas 5 MB setelah pemangkasan.")

            with self._history_lock:
                self._history_file.parent.mkdir(parents=True, exist_ok=True)
                temp = self._history_file.with_name(
                    f"{self._history_file.name}.{os.getpid()}.{threading.get_ident()}.{time.time_ns()}.tmp"
                )
                # Flush bytes to disk before replacing the destination. A unique temporary
                # filename also prevents stale temp-file collisions between app instances.
                with temp.open("wb") as stream:
                    stream.write(encoded_bytes)
                    stream.flush()
                    os.fsync(stream.fileno())
                os.replace(temp, self._history_file)
                temp = None

                # Verify the destination, not merely the temporary file or API return value.
                verified_text = self._history_file.read_text(encoding="utf-8")
                verified_data = json.loads(verified_text)
                if verified_data != clean:
                    raise IOError("Verifikasi history.json gagal: isi file berbeda dari payload yang ditulis.")
                stat = self._history_file.stat()
                size_bytes = stat.st_size
                modified_at = datetime.fromtimestamp(
                    stat.st_mtime, timezone.utc
                ).astimezone(timezone(timedelta(hours=7))).isoformat(timespec="seconds")
                verified_quality_count = len(verified_data.get("quality_score_history", []))
                verified_signal_count = len(verified_data.get("signal_history", []))

            details = {
                "size_bytes": size_bytes,
                "verified": True,
                "quality_records": verified_quality_count,
                "signal_records": verified_signal_count,
                "modified_at": modified_at,
            }
            self._record_json_io(self._history_file, "write", "saved", data=clean, **details)
            return {
                "success": True, "verified": True,
                "file_path": str(self._history_file.resolve()),
                "size_bytes": size_bytes, "modified_at": modified_at,
                "quality_records": verified_quality_count,
                "signal_records": verified_signal_count,
            }
        except Exception as e:
            self._record_json_io(self._history_file, "write", "error", error=e)
            return {"success": False, "verified": False, "error": f"{type(e).__name__}: {e}"}
        finally:
            if temp is not None:
                try:
                    temp.unlink(missing_ok=True)
                except OSError:
                    pass

    def _read_aux_json(self, path):
        with self._aux_json_lock:
            try:
                if not path.is_file():
                    data = {}
                    self._record_json_io(path, "read", "missing", data=data, default_initialized=True)
                    return {"success": True, "data": data, "missing": True}
                raw_text = path.read_text(encoding="utf-8")
                data = json.loads(raw_text)
                if not isinstance(data, (dict, list)):
                    raise ValueError("Root JSON harus berupa objek atau array.")
                self._record_json_io(path, "read", "loaded", data=data, size_bytes=len(raw_text.encode("utf-8")))
                return {"success": True, "data": data, "missing": False}
            except (OSError, ValueError) as e:
                self._record_json_io(path, "read", "error", error=e)
                return {"success": False, "data": {}, "missing": False, "error": f"{type(e).__name__}: {e}"}

    def _save_aux_json(self, path, payload):
        try:
            data = json.loads(payload) if isinstance(payload, str) else payload
            if not isinstance(data, dict):
                raise ValueError("Struktur JSON tidak valid.")
            encoded = json.dumps(data, ensure_ascii=False, indent=2)
            if len(encoded.encode("utf-8")) > 4 * 1024 * 1024:
                raise ValueError("Ukuran file melebihi batas 4 MB.")
            with self._aux_json_lock:
                path.parent.mkdir(parents=True, exist_ok=True)
                temp = path.with_suffix(".tmp")
                temp.write_text(encoded, encoding="utf-8")
                os.replace(temp, path)
            self._record_json_io(path, "write", "saved", data=data, size_bytes=len(encoded.encode("utf-8")))
            return {"success": True}
        except Exception as e:
            self._record_json_io(path, "write", "error", error=e)
            return {"success": False, "error": f"{type(e).__name__}: {e}"}

    def get_device_json(self):
        return self._read_aux_json(self._device_file)

    def save_device_json(self, payload):
        return self._save_aux_json(self._device_file, payload)

    def get_keylog_json(self):
        return self._read_aux_json(self._keylog_file)

    def save_keylog_json(self, payload):
        return self._save_aux_json(self._keylog_file, payload)

    def get_data_usage_json(self):
        # A corrupted/unreadable archive must never be treated as an empty archive:
        # the frontend would otherwise overwrite the existing file with a blank snapshot.
        with self._aux_json_lock:
            try:
                if not self._data_usage_file.is_file():
                    self._record_json_io(self._data_usage_file, "read", "missing", data={}, default_initialized=True)
                    return {"success": True, "data": {}, "missing": True}
                raw_text = self._data_usage_file.read_text(encoding="utf-8")
                data = json.loads(raw_text)
                if not isinstance(data, dict):
                    raise ValueError("Root data_usage.json harus berupa objek.")
                self._record_json_io(self._data_usage_file, "read", "loaded", data=data, size_bytes=len(raw_text.encode("utf-8")))
                return {"success": True, "data": data}
            except (OSError, ValueError) as e:
                self._record_json_io(self._data_usage_file, "read", "error", error=e)
                return {"success": False, "error": f"{type(e).__name__}: {e}"}

    def save_data_usage_json(self, payload):
        return self._save_aux_json(self._data_usage_file, payload)

    def _sanitize_wan_diagnostic_event(self, event):
        """Whitelist safe WAN telemetry fields; credentials and arbitrary payloads are never persisted."""
        if not isinstance(event, dict):
            raise ValueError("Event WAN harus berupa objek.")
        allowed = {"event", "timestamp", "reason", "trigger", "result", "status", "snapshot", "duration_ms", "started_at", "ended_at", "platform", "app_version", "session_state", "failure", "sequence"}
        clean = {key: event[key] for key in allowed if key in event}
        clean["event"] = str(clean.get("event") or "unknown")[:80]
        clean["timestamp"] = int(clean.get("timestamp") or time.time() * 1000)
        for key in ("reason", "trigger", "result", "platform", "app_version", "session_state", "failure"):
            if key in clean and clean[key] is not None:
                value = str(clean[key])[:500]
                value = re.sub(r"(?i)(password|token|cookie|authorization|secret|api[_-]?key)(\s*[=:]\s*)[^,\s&}]+", r"\1\2[REDACTED]", value)
                value = re.sub(r"(?i)Bearer\s+[A-Za-z0-9._~+/-]+=*", "Bearer [REDACTED]", value)
                clean[key] = value
        if isinstance(clean.get("snapshot"), dict):
            snapshot = clean["snapshot"]
            safe_keys = {"tower_connected", "wan_connected", "internet_ok", "connection", "tower", "internet", "network_type", "signalbar", "rsrp", "rssi", "rsrq", "sinr", "pci", "band", "interface", "wan_ip", "ipv4", "dns_reachable", "probe_status", "router_ip", "current_wan_status", "wan_active_band", "wan_active_channel", "wan_active_cell", "mwan_wanlan1_wan_ifname", "mwan_wanlan1_wan_ipaddr", "mwan_wanlan1_wan_netmask", "mwan_wanlan1_wan_gateway", "mwan_wanlan1_prefer_dns_auto", "mwan_wanlan1_standby_dns_auto", "mwan_wanlan1_status", "mwan_wanlan1_link_mode", "nr5g_rsrp", "nr5g_rssi", "nr5g_rsrq", "nr5g_snr", "nr5g_pci", "nr5g_cell_id"}
            clean["snapshot"] = {str(k): v for k, v in snapshot.items() if k in safe_keys and isinstance(v, (str, int, float, bool, type(None)))}
        for key in ("duration_ms", "started_at", "ended_at", "sequence"):
            if key in clean:
                try: clean[key] = max(0, int(clean[key]))
                except (TypeError, ValueError): clean.pop(key, None)
        return clean

    def get_wan_diagnostics(self):
        with self._wan_diagnostics_lock:
            try:
                if not self._wan_diagnostics_file.is_file():
                    data = {"schema_version": 1, "events": []}
                    self._record_json_io(self._wan_diagnostics_file, "read", "missing", data=data, default_initialized=True)
                    return {"success": True, "data": data}
                raw = self._wan_diagnostics_file.read_text(encoding="utf-8")
                data = json.loads(raw)
                if not isinstance(data, dict) or data.get("schema_version") != 1 or not isinstance(data.get("events"), list):
                    raise ValueError("Skema wan_diagnostics.json tidak valid.")
                data["events"] = data["events"][-2000:]
                self._record_json_io(self._wan_diagnostics_file, "read", "loaded", data=data, size_bytes=len(raw.encode("utf-8")), event_count=len(data["events"]))
                return {"success": True, "data": data}
            except (OSError, ValueError) as e:
                self._record_json_io(self._wan_diagnostics_file, "read", "error", error=e)
                return {"success": False, "error": f"{type(e).__name__}: {e}", "data": {"schema_version": 1, "events": []}}

    def append_wan_diagnostic_event(self, payload):
        temp = None
        with self._wan_diagnostics_lock:
            try:
                event = json.loads(payload) if isinstance(payload, str) else payload
                clean = self._sanitize_wan_diagnostic_event(event)
                current = self.get_wan_diagnostics()
                if not current.get("success"):
                    raise ValueError("Riwayat WAN tidak dapat dibaca; file lama dipertahankan.")
                data = current["data"]
                events = (data.get("events") or []) + [clean]
                data = {"schema_version": 1, "updated_at": int(time.time() * 1000), "events": events[-2000:]}
                encoded = json.dumps(data, ensure_ascii=False, indent=2)
                if len(encoded.encode("utf-8")) > 5 * 1024 * 1024:
                    raise ValueError("Ukuran wan_diagnostics.json melewati batas 5 MiB.")
                self._wan_diagnostics_file.parent.mkdir(parents=True, exist_ok=True)
                temp = self._wan_diagnostics_file.with_name(self._wan_diagnostics_file.name + ".tmp")
                temp.write_text(encoded, encoding="utf-8")
                with temp.open("r+b") as stream:
                    stream.flush()
                    os.fsync(stream.fileno())
                os.replace(temp, self._wan_diagnostics_file)
                verified = json.loads(self._wan_diagnostics_file.read_text(encoding="utf-8"))
                if verified != data: raise ValueError("Verifikasi baca-ulang wan_diagnostics.json gagal.")
                self._record_json_io(self._wan_diagnostics_file, "write", "verified", data=data, event_count=len(events[-2000:]), size_bytes=len(encoded.encode("utf-8")))
                return {"success": True, "verified": True, "event_count": len(data["events"]), "file_path": str(self._wan_diagnostics_file.resolve())}
            except Exception as e:
                self._record_json_io(self._wan_diagnostics_file, "write", "error", error=e)
                return {"success": False, "error": f"{type(e).__name__}: {e}"}
            finally:
                if temp is not None:
                    try: temp.unlink(missing_ok=True)
                    except OSError: pass

    def _diagnostic_environment(self):
        return {
            "app_version": APP_VERSION, "python": sys.version.split()[0], "platform": platform.platform(),
            "frozen": bool(getattr(sys, "frozen", False)), "router_ip": self._router_ip(),
            "speed_test_endpoint": SPEED_TEST_ENDPOINT,
            "speed_test_fallbacks": list(SpeedTestEngine.FALLBACK_DOWNLOADS),
            "data_file_paths": self._storage_file_paths(),
        }

    @_record_failures("export", skip_params=("payload",))
    def export_diagnostic_logs(self, payload):
        """Save a user-requested, sanitized diagnostic report as a JSON file.

        Uses pywebview's own save dialog, which is safe to call from the JS API thread
        (a separate tkinter root is not). If the dialog is unavailable or fails, the report
        is written to the Downloads/Documents folder so the export never fails silently.
        """
        import json
        try:
            report = json.loads(payload)
            if isinstance(report, dict):
                # Semua error yang terjadi selama aplikasi dipakai (mis. HTTP 403 pada speed test) ikut diekspor.
                wan_result = self.get_wan_diagnostics()
                all_backend_logs = self._errors.snapshot()
                report["backend_errors"] = all_backend_logs
                report["json_file_diagnostics"] = [entry for entry in all_backend_logs if entry.get("source") == "json"]
                report["error_summary"] = self._errors.summary()
                report["speed_test_last"] = self._speed_engine.diagnostic_snapshot()
                report["backend_environment"] = self._diagnostic_environment()
                report["wan_diagnostics"] = wan_result.get("data", {"schema_version": 1, "events": []})
                report["wan_diagnostics_status"] = {"success": bool(wan_result.get("success")), "error": wan_result.get("error")}
                startup_log = self._storage_file_paths().get("startup.log")
                try:
                    startup_path = Path(startup_log) if startup_log else None
                    report["startup_log_tail"] = startup_path.read_text(encoding="utf-8", errors="replace").splitlines()[-500:] if startup_path and startup_path.is_file() else []
                    report["startup_log_status"] = {"success": bool(startup_path and startup_path.is_file()), "path": str(startup_path) if startup_path else None}
                except OSError as startup_error:
                    report["startup_log_tail"] = []
                    report["startup_log_status"] = {"success": False, "error": f"{type(startup_error).__name__}: {startup_error}"}
                report["diagnostic_coverage"] = {
                    "backend_errors_included": True, "json_file_io_included": True,
                    "storage_paths_included": True, "speed_test_snapshot_included": True,
                    "wan_event_history_included": True,
                    "note": "Only allowlisted non-secret diagnostics are exported; credentials, tokens, cookies and passwords are excluded."
                }
            text = json.dumps(report, ensure_ascii=False, indent=2)
        except Exception as e:
            return {"success": False, "error": f"Data log tidak valid: {type(e).__name__}: {e}"}

        filename = f"ira-zte-diagnostic-{datetime.now(timezone(timedelta(hours=7))).strftime('%Y%m%d-%H%M%S')}.json"
        chosen = None
        try:
            windows = getattr(webview, "windows", None) or []
            if not windows:
                raise RuntimeError("Jendela aplikasi belum siap")
            dialog_type = webview.FileDialog.SAVE if hasattr(webview, "FileDialog") else webview.SAVE_DIALOG
            result = windows[0].create_file_dialog(
                dialog_type,
                directory=str(self._default_export_dir()),
                save_filename=filename,
                file_types=("JSON (*.json)", "Semua file (*.*)"),
            )
            if not result:
                return {"success": False, "cancelled": True}
            chosen = Path(result if isinstance(result, (str, os.PathLike)) else result[0])
            if not chosen.suffix:
                chosen = chosen.with_suffix(".json")
        except Exception as e:
            print(f"[ERROR EXPORT LOG] dialog: {type(e).__name__}: {e}")
            chosen = None

        used_fallback = chosen is None
        if used_fallback:
            chosen = self._default_export_dir() / filename
        try:
            chosen.parent.mkdir(parents=True, exist_ok=True)
            chosen.write_text(text, encoding="utf-8")
        except Exception as e:
            print(f"[ERROR EXPORT LOG] write: {type(e).__name__}: {e}")
            return {"success": False, "error": f"Tidak bisa menulis file: {type(e).__name__}: {e}"}
        return {"success": True, "path": str(chosen), "fallback": used_fallback}

    # --- Cek internet di latar belakang -------------------------------------------------------------
    # Probe HTTPS ke internet butuh 0,5-7 detik (apalagi saat gagal). Bila dilakukan di SETIAP polling,
    # periode update dashboard menjadi tidak beraturan sehingga grafik terasa tersendat. Hasilnya kini
    # di-cache dan diperbarui di thread latar; polling telemetri langsung kembali.
    _INTERNET_PROBES = (
        "https://www.cloudflare.com/cdn-cgi/trace",
        "https://www.google.com/generate_204",
    )
    _INTERNET_TTL = 2.0            # detik sebelum hasil dianggap basi dan diperiksa ulang
    _INTERNET_FAILS_TO_DOWN = 2    # gagal berturut-turut sebelum internet dinyatakan putus (anti alarm palsu)

    def _probe_internet(self):
        ok = False
        try:
            # Dua endpoint HTTPS independen: gangguan sementara pada satu penyedia tidak dianggap internet putus.
            for probe_url in self._INTERNET_PROBES:
                try:
                    response = self._internet_session.get(
                        probe_url, headers={"Cache-Control": "no-cache"}, timeout=(1.5, 2.0),
                    )
                    response.raise_for_status()
                    ok = True
                    break
                except requests.exceptions.RequestException:
                    continue
        finally:
            with self._internet_lock:
                if ok:
                    self._internet_fail_streak = 0
                    self._internet_ok = True
                else:
                    self._internet_fail_streak += 1
                    if self._internet_fail_streak >= self._INTERNET_FAILS_TO_DOWN or not self._internet_probed:
                        self._internet_ok = False
                self._internet_probed = True
                self._internet_checked_at = time.monotonic()
                self._internet_checking = False

    def _internet_state(self):
        """Status internet terakhir (cache). Pemeriksaan pertama sinkron; setelahnya di thread latar."""
        with self._internet_lock:
            stale = time.monotonic() - self._internet_checked_at >= self._INTERNET_TTL
            start = stale and not self._internet_checking
            first = not self._internet_probed
            if start:
                self._internet_checking = True
            current = self._internet_ok
        if start:
            if first:
                self._probe_internet()
                with self._internet_lock:
                    current = self._internet_ok
            else:
                threading.Thread(target=self._probe_internet, daemon=True).start()
        return current

    def _reset_internet_cache(self):
        """Tower putus: anggap internet putus & periksa ulang segera begitu sinyal kembali."""
        with self._internet_lock:
            self._internet_ok = False
            self._internet_fail_streak = 0
            self._internet_checked_at = 0.0

    # --- Konfigurasi alamat router (cukup IP; jalur /ubus tetap) --------------------------------------
    @staticmethod
    def _normalize_router_ip(value):
        """Terima hanya IPv4. Mengembalikan (ip, pesan_error)."""
        text = str(value or "").strip()
        text = re.sub(r"^[a-zA-Z][a-zA-Z0-9+.-]*://", "", text)   # buang http:// atau https://
        text = text.split("/", 1)[0].strip()                      # buang path: /ubus sudah tetap
        if not text:
            return None, "Alamat IP tidak boleh kosong."
        if ":" in text:
            return None, "Cukup alamat IP saja, tanpa port (jalur /ubus sudah tetap)."
        try:
            ip = ipaddress.IPv4Address(text)
        except ValueError:
            return None, "Format IP tidak valid. Contoh: 192.168.0.1"
        if ip.is_unspecified or ip.is_multicast or ip == ipaddress.IPv4Address("255.255.255.255"):
            return None, "Alamat IP ini tidak bisa dipakai sebagai alamat router."
        return str(ip), None

    def _load_config(self):
        with self._config_lock:
            if self._config is None:
                data = {}
                try:
                    if not self._config_file.is_file():
                        self._record_json_io(self._config_file, "read", "missing", data={}, default_initialized=True)
                    else:
                        raw_text = self._config_file.read_text(encoding="utf-8")
                        raw = json.loads(raw_text)
                        if not isinstance(raw, dict):
                            raise ValueError("Root config.json harus berupa objek JSON.")
                        data = raw
                        self._record_json_io(self._config_file, "read", "loaded", data=data, size_bytes=len(raw_text.encode("utf-8")))
                except (OSError, ValueError) as e:
                    self._record_json_io(self._config_file, "read", "error", error=e)
                    data = {}
                ip, _ = self._normalize_router_ip(data.get("router_ip") or DEFAULT_ROUTER_IP)
                ui = data.get("ui_settings")
                ui = {str(k): str(v) for k, v in ui.items()} if isinstance(ui, dict) else {}
                protected = data.get("router_password_protected")
                self._config = {"router_ip": ip or DEFAULT_ROUTER_IP, "router_ip_confirmed": bool(data.get("router_ip_confirmed", False)),
                                "ui_settings": ui,
                                "router_password_protected": protected if isinstance(protected, str) else None,
                                "router_remember_password": bool(data.get("router_remember_password", False)) and isinstance(protected, str),
                                "router_auto_login": bool(data.get("router_auto_login", False)) and bool(data.get("router_remember_password", False)) and isinstance(protected, str)}
            return dict(self._config)

    def _save_config(self, **changes):
        """Simpan perubahan secara atomik. Mengembalikan pesan error atau None bila berhasil."""
        current = self._load_config()
        current.update(changes)
        try:
            path = Path(self._config_file)
            path.parent.mkdir(parents=True, exist_ok=True)
            temp = path.with_suffix(".tmp")
            encoded = json.dumps(current, indent=2)
            temp.write_text(encoded, encoding="utf-8")
            os.replace(temp, path)
            self._record_json_io(path, "write", "saved", data=current, size_bytes=len(encoded.encode("utf-8")))
        except OSError as e:
            self._record_json_io(path, "write", "error", error=e)
            return f"Tidak bisa menyimpan pengaturan: {type(e).__name__}: {e}"
        with self._config_lock:
            self._config = current
        return None

    def _router_ip(self):
        return self._load_config()["router_ip"]

    # --- Pengaturan UI yang bertahan antar-sesi ---------------------------------------------------------
    # WebView (mode privat) tidak menyimpan localStorage antar-sesi, sehingga pengaturan seperti kanal pembaruan kembali
    # ke bawaan saat aplikasi dibuka lagi. Nilainya disimpan di berkas konfigurasi pengguna dan dipulihkan saat mulai.
    _UI_SETTING_KEY = re.compile(r"^[a-z0-9_]{1,64}$")

    def get_ui_settings(self):
        return dict(self._load_config().get("ui_settings", {}))

    def _update_ui_settings(self, mutate):
        with self._config_write_lock:
            settings = dict(self._load_config().get("ui_settings", {}))
            mutate(settings)
            error = self._save_config(ui_settings=settings)
        return {"success": False, "error": error} if error else {"success": True}

    @_record_failures("ui_settings")
    def set_ui_setting(self, key, value):
        if not isinstance(key, str) or not self._UI_SETTING_KEY.match(key):
            return {"success": False, "error": "Nama pengaturan tidak valid."}
        text = "" if value is None else str(value)
        if len(text) > 4000:
            return {"success": False, "error": "Nilai pengaturan terlalu panjang."}
        return self._update_ui_settings(lambda settings: settings.__setitem__(key, text))

    @_record_failures("ui_settings")
    def remove_ui_setting(self, key):
        if not isinstance(key, str) or not self._UI_SETTING_KEY.match(key):
            return {"success": False, "error": "Nama pengaturan tidak valid."}
        return self._update_ui_settings(lambda settings: settings.pop(key, None))

    @_record_failures("ui_settings")
    def set_fullscreen(self, enabled):
        """Set actual native pywebview fullscreen (outside the WebView content area)."""
        try:
            target = bool(enabled)
            windows = getattr(webview, "windows", None) or []
            if not windows:
                return {"success": False, "error": "Jendela aplikasi belum tersedia."}
            window = windows[0]
            current = bool(getattr(self, "_pr_d_fullscreen", False))
            if target != current:
                window.toggle_fullscreen()
                self._pr_d_fullscreen = target
            self._errors.add("ui_settings", "fullscreen_native_set",
                             f"Native fullscreen {'enabled' if target else 'disabled'}.", level="info")
            return {"success": True, "fullscreen": target}
        except Exception as error:
            message = f"{type(error).__name__}: {error}"
            self._errors.add("ui_settings", "fullscreen_native_failed", message, level="warning")
            return {"success": False, "error": message}

    @_record_failures("storage")
    def get_storage_diagnostics(self):
        """Return file metadata and validate config structure without exposing secrets."""
        files = []
        for name, path in (
            ("config.json", self._config_file),
            ("history.json", self._history_file),
            ("data_usage.json", self._data_usage_file),
            ("device.json", self._device_file),
            ("keylog.json", self._keylog_file),
            ("wan_diagnostics.json", self._wan_diagnostics_file),
        ):
            try:
                file_path = Path(path)
                exists = file_path.is_file()
                size = file_path.stat().st_size if exists else 0
                files.append({"name": name, "path": str(file_path.resolve()), "exists": exists, "size_bytes": size})
                self._record_json_io(path, "stat", "available" if exists else "missing",
                                     size_bytes=size, metadata_only=True)
            except OSError as exc:
                files.append({"name": name, "path": str(path), "exists": False, "size_bytes": 0,
                              "error": type(exc).__name__})
                self._record_json_io(path, "stat", "error", error=exc, metadata_only=True)
        config_issues = []
        try:
            if self._config_file.is_file():
                raw_config = json.loads(self._config_file.read_text(encoding="utf-8"))
                if not isinstance(raw_config, dict):
                    config_issues.append("Root config.json bukan objek JSON.")
                else:
                    _, ip_error = self._normalize_router_ip(raw_config.get("router_ip") or DEFAULT_ROUTER_IP)
                    if ip_error:
                        config_issues.append("Alamat IP router tidak valid.")
                    if "ui_settings" in raw_config and not isinstance(raw_config.get("ui_settings"), dict):
                        config_issues.append("Struktur ui_settings tidak valid.")
                    protected = raw_config.get("router_password_protected")
                    remember = bool(raw_config.get("router_remember_password", False))
                    auto_login = bool(raw_config.get("router_auto_login", False))
                    if remember and not isinstance(protected, str):
                        config_issues.append("Remember Password tidak memiliki kredensial terenkripsi.")
                    if auto_login and not remember:
                        config_issues.append("Auto Login aktif tanpa Remember Password.")
        except (OSError, ValueError, TypeError):
            config_issues.append("config.json tidak dapat dibaca atau JSON-nya rusak.")
        configuration = {"valid": not config_issues, "issues": config_issues}
        self._errors.add("settings", "configuration_validation", "Validasi struktur konfigurasi selesai.",
                         level="success" if not config_issues else "warning",
                         valid=not config_issues, issue_count=len(config_issues))
        return {"success": True, "files": files, "configuration": configuration}

    @_record_failures("settings")
    def reset_all_settings(self):
        """Restore preferences and router credentials without touching user history or backups."""
        with self._config_write_lock:
            error = self._save_config(
                router_ip=DEFAULT_ROUTER_IP,
                router_ip_confirmed=False,
                ui_settings={},
                router_password_protected=None,
                router_remember_password=False,
                router_auto_login=False,
            )
        if error:
            self._errors.add("settings", "reset_all_failed", "Reset pengaturan gagal disimpan.",
                             level="error", error=error)
            return {"success": False, "error": error}
        startup_warning = None
        if os.name == "nt" and self._installed_exe_path() is not None:
            startup_result = self.set_startup(False)
            if not startup_result.get("success"):
                startup_warning = startup_result.get("error") or "Status startup Windows tidak dapat direset."
        with self._router_session_lock:
            self._router_session_token = None
            self._router_session_expiry = 0.0
            self._router_refresh_password = None
        with self._router_method_lock:
            self._unsupported_router_methods.clear()
        with self._router_webtoken_lock:
            self._router_webtoken = None
        self._errors.add("settings", "reset_all_succeeded",
                         "Preferensi dan konfigurasi router dikembalikan ke nilai bawaan; data historis dan backup dipertahankan.",
                         level="success", startup_reset=not bool(startup_warning),
                         preserved_files=["history.json", "data_usage.json", "device.json",
                         "keylog.json", "wan_diagnostics.json", "backups"])
        result = {"success": True, "router_ip": DEFAULT_ROUTER_IP, "preserved": True}
        if startup_warning:
            result["warning"] = startup_warning
        return result

    def get_router_config(self):
        config = self._load_config()
        return {"ip": config["router_ip"], "configured": config["router_ip_confirmed"], "default": DEFAULT_ROUTER_IP}

    @_record_failures("router_config")
    def set_router_config(self, ip):
        normalized, error = self._normalize_router_ip(ip)
        if error:
            return {"success": False, "error": error}
        previous_ip = self._router_ip()
        with self._config_write_lock:
            error = self._save_config(router_ip=normalized, router_ip_confirmed=True)
        if error:
            return {"success": False, "error": error}
        if normalized != previous_ip:
            with self._router_session_lock:
                self._router_session_token = None
                self._router_session_expiry = 0.0
                self._router_refresh_password = None
            with self._router_method_lock:
                self._unsupported_router_methods.clear()
            with self._router_webtoken_lock:
                self._router_webtoken = None
        return {"success": True, "ip": normalized, "configured": True}

    @_record_failures("router_config")
    def test_router_connection(self, ip=None):
        if ip:
            target, error = self._normalize_router_ip(ip)
            if error:
                return {"success": False, "ip": None, "error": error}
        else:
            target = self._router_ip()
        started = time.perf_counter()
        try:
            data = self._router_request(target, timeout=3)
        except requests.exceptions.RequestException:
            return {"success": False, "ip": target,
                    "error": f"Router tidak bisa dihubungi di {target}. Periksa alamat IP dan koneksi ke router."}
        except Exception as e:
            return {"success": False, "ip": target, "error": f"{type(e).__name__}: {e}"}
        elapsed = (time.perf_counter() - started) * 1000
        if data:
            return {"success": True, "ip": target, "message": f"Router terhubung ({target}, {elapsed:.0f} ms)."}
        return {"success": False, "ip": target, "reachable": True,
                "error": f"{target} dapat dihubungi, tetapi balasannya bukan dari router ZTE yang didukung."}

    def _capture_router_webtoken(self, response):
        """Capture the latest WebUI webtoken cookie without exposing it in logs."""
        value = response.cookies.get("webtoken") if getattr(response, "cookies", None) is not None else None
        if not value:
            set_cookie = response.headers.get("Set-Cookie", "")
            match = re.search(r'(?:^|[,;]\s*)webtoken=(?:"([^";]+)"|([^;,\s]+))', set_cookie, re.IGNORECASE)
            if match:
                value = match.group(1) or match.group(2)
        if value:
            with self._router_webtoken_lock:
                self._router_webtoken = str(value).strip().strip('"')

    def _current_router_webtoken(self):
        with self._router_webtoken_lock:
            return self._router_webtoken

    def _ubus_headers(self, ip, tag):
        headers = {
            "Content-Type": "application/json",
            "Referer": f"http://{ip}/index.html",
            "Origin": f"http://{ip}",
            "User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 Chrome/158.0.0.0 Safari/537.36",
            "z-mode": "0", "z-tag": tag, "X-Requested-With": "XMLHttpRequest",
        }
        webtoken = self._current_router_webtoken()
        if webtoken:
            headers["Cookie"] = f'webtoken="{webtoken}"'
        return headers

    @staticmethod
    def _ubus_result_object(item):
        result = item.get("result") if isinstance(item, dict) else None
        if isinstance(result, list) and len(result) > 1 and isinstance(result[1], dict):
            return result[1]
        return None

    @_record_failures("router_login", skip_params=("password",))
    def login_router(self, password):
        """Authenticate as admin; the password is used for this local router request only."""
        username = "admin"
        password = str(password or "")
        if not password:
            return {"success": False, "error": "Password wajib diisi."}
        ip = self._router_ip()
        url = f"http://{ip}/ubus/?t={int(time.time() * 1000)}"
        zero_session = "00000000000000000000000000000000"
        try:
            salt_payload = [{"jsonrpc": "2.0", "id": 1, "method": "call",
                "params": [zero_session, "zwrt_web", "web_login_info", {}]}]
            salt_resp = requests.post(url, json=salt_payload,
                headers=self._ubus_headers(ip, "web_login_info"), timeout=8, verify=False)
            salt_resp.raise_for_status()
            self._capture_router_webtoken(salt_resp)
            salt_items = salt_resp.json()
            salt_obj = self._ubus_result_object(salt_items[0] if isinstance(salt_items, list) and salt_items else salt_items)
            salt = (salt_obj or {}).get("zte_web_sault")
            if not salt:
                return {"success": False, "error": "Router tidak mengembalikan salt login (zte_web_sault)."}
            first_hash = hashlib.sha256(password.encode("utf-8")).hexdigest().upper()
            password_hash = hashlib.sha256((first_hash + str(salt)).encode("utf-8")).hexdigest().upper()
            login_payload = [{"jsonrpc": "2.0", "id": 2, "method": "call",
                "params": [zero_session, "zwrt_web", "web_login", {"username": username, "password": password_hash}]}]
            login_resp = requests.post(url, json=login_payload,
                headers=self._ubus_headers(ip, "web_login"), timeout=8, verify=False)
            login_resp.raise_for_status()
            self._capture_router_webtoken(login_resp)
            login_items = login_resp.json()
            login_obj = self._ubus_result_object(login_items[0] if isinstance(login_items, list) and login_items else login_items)
            if not login_obj or int(login_obj.get("result", -1)) != 0 or not login_obj.get("ubus_rpc_session"):
                return {"success": False, "error": "Login ditolak router. Cek username/password atau status akun.",
                        "lock_left": (salt_obj or {}).get("login_fail_lock_lefttime", 0)}
            session_token = str(login_obj["ubus_rpc_session"])
            try:
                reported_timeout = int(login_obj.get("timeout", 300))
            except (TypeError, ValueError, OverflowError):
                reported_timeout = 300
            # Session timeout is a duration in seconds, never an epoch timestamp.
            timeout_s = reported_timeout if 60 <= reported_timeout <= 86400 else 300
            with self._router_session_lock:
                self._router_session_token = session_token
                self._router_session_expiry = time.monotonic() + timeout_s
                self._router_refresh_password = password
            return {"success": True, "timeout": timeout_s}
        except Exception as e:
            self._errors.add("router", "login_router", f"{type(e).__name__}: {e}",
                dedupe_key=("router", "login_router", type(e).__name__, str(e)[:100]), router_ip=ip)
            return {"success": False, "error": f"{type(e).__name__}: {e}"}

    def refresh_router_session(self):
        """Coalesce overlapping refresh requests into one successful renewal."""
        with self._router_refresh_lock:
            with self._router_session_lock:
                password = self._router_refresh_password
                remaining = int(self._router_session_expiry - time.monotonic())
                if self._router_session_token and remaining > 30:
                    return {"success": True, "timeout": remaining}
            if not password:
                return {"success": False, "error": "Password sesi sementara tidak tersedia. Login ulang diperlukan."}
            return self.login_router(password)

    def clear_router_refresh_password(self):
        with self._router_session_lock:
            self._router_refresh_password = None
        return {"success": True}

    def log_router_session_event(self, event, timeout_seconds=0, trigger=""):
        """Record allowlisted router-session lifecycle metadata; never accept credentials or tokens."""
        allowed = {"login_success", "auto_login_success", "auto_login_failed", "auto_login_skipped",
                   "refresh_started", "refresh_success", "refresh_failed", "session_expired"}
        event = str(event or "")
        if event not in allowed:
            return {"success": False, "error": "Jenis peristiwa sesi tidak valid."}
        details = {}
        if event in ("login_success", "auto_login_success", "refresh_success"):
            try:
                timeout = max(0, min(86400, int(timeout_seconds or 0)))
            except (TypeError, ValueError):
                timeout = 0
            if timeout:
                details["timeout_seconds"] = timeout
                details["expires_at"] = _format_wib_datetime(
                    datetime.fromtimestamp(time.time() + timeout, timezone.utc)
                )
        if trigger in ("manual", "auto", "active"):
            details["trigger"] = trigger
        level = "warning" if event in ("refresh_failed", "session_expired") else "info"
        self._errors.add("router_session", event, "Router session lifecycle event.",
                         level=level, **details)
        return {"success": True}

    # Password storage uses Windows DPAPI: ciphertext is bound to the current Windows user profile.
    # No plaintext password or ubus session token is written to the configuration file.
    def _protect_router_password(self, password):
        if os.name != "nt":
            return None, "Penyimpanan password terenkripsi hanya tersedia pada Windows."
        import base64
        import ctypes
        from ctypes import wintypes
        class DATA_BLOB(ctypes.Structure):
            _fields_ = [("cbData", wintypes.DWORD), ("pbData", ctypes.POINTER(ctypes.c_byte))]
        raw = password.encode("utf-8")
        buffer = ctypes.create_string_buffer(raw)
        source = DATA_BLOB(len(raw), ctypes.cast(buffer, ctypes.POINTER(ctypes.c_byte)))
        output = DATA_BLOB()
        crypt32 = ctypes.WinDLL("crypt32", use_last_error=True)
        kernel32 = ctypes.WinDLL("kernel32", use_last_error=True)
        crypt32.CryptProtectData.argtypes = [ctypes.POINTER(DATA_BLOB), wintypes.LPCWSTR,
            ctypes.POINTER(DATA_BLOB), wintypes.LPVOID, wintypes.LPVOID, wintypes.DWORD, ctypes.POINTER(DATA_BLOB)]
        crypt32.CryptProtectData.restype = wintypes.BOOL
        kernel32.LocalFree.argtypes = [wintypes.HLOCAL]
        kernel32.LocalFree.restype = wintypes.HLOCAL
        if not crypt32.CryptProtectData(ctypes.byref(source), "IRA ZTE router credential", None, None, None, 0, ctypes.byref(output)):
            return None, f"Windows DPAPI gagal melindungi password (kode {ctypes.get_last_error()})."
        try:
            encrypted = ctypes.string_at(output.pbData, output.cbData)
            return base64.b64encode(encrypted).decode("ascii"), None
        finally:
            kernel32.LocalFree(ctypes.cast(output.pbData, wintypes.HLOCAL))

    def _unprotect_router_password(self, protected):
        if os.name != "nt" or not protected:
            return None
        import base64
        import ctypes
        from ctypes import wintypes
        class DATA_BLOB(ctypes.Structure):
            _fields_ = [("cbData", wintypes.DWORD), ("pbData", ctypes.POINTER(ctypes.c_byte))]
        raw = base64.b64decode(protected, validate=True)
        buffer = ctypes.create_string_buffer(raw)
        source = DATA_BLOB(len(raw), ctypes.cast(buffer, ctypes.POINTER(ctypes.c_byte)))
        output = DATA_BLOB()
        crypt32 = ctypes.WinDLL("crypt32", use_last_error=True)
        kernel32 = ctypes.WinDLL("kernel32", use_last_error=True)
        crypt32.CryptUnprotectData.argtypes = [ctypes.POINTER(DATA_BLOB), ctypes.POINTER(wintypes.LPWSTR),
            ctypes.POINTER(DATA_BLOB), wintypes.LPVOID, wintypes.LPVOID, wintypes.DWORD, ctypes.POINTER(DATA_BLOB)]
        crypt32.CryptUnprotectData.restype = wintypes.BOOL
        kernel32.LocalFree.argtypes = [wintypes.HLOCAL]
        kernel32.LocalFree.restype = wintypes.HLOCAL
        if not crypt32.CryptUnprotectData(ctypes.byref(source), None, None, None, None, 0, ctypes.byref(output)):
            return None
        try:
            return ctypes.string_at(output.pbData, output.cbData).decode("utf-8")
        finally:
            kernel32.LocalFree(ctypes.cast(output.pbData, wintypes.HLOCAL))

    def get_router_credential_options(self):
        config = self._load_config()
        return {"remember_password": bool(config.get("router_remember_password")),
                "auto_login": bool(config.get("router_auto_login"))}

    @_record_failures("router_credentials", skip_params=("password",))
    def set_router_credentials(self, password, remember=False, auto_login=False):
        remember, auto_login = bool(remember), bool(auto_login)
        if auto_login and not remember:
            return {"success": False, "error": "Auto Login memerlukan Remember Password."}
        protected = None
        if remember:
            protected, error = self._protect_router_password(str(password or ""))
            if error:
                return {"success": False, "error": error}
        with self._config_write_lock:
            error = self._save_config(router_password_protected=protected,
                router_remember_password=remember, router_auto_login=auto_login)
        return {"success": not error, "error": error}

    def set_router_credential_options(self, remember=False, auto_login=False):
        remember, auto_login = bool(remember), bool(auto_login)
        config = self._load_config()
        if auto_login and not remember:
            return {"success": False, "remember_password": False, "auto_login": False,
                    "error": "Auto Login memerlukan Remember Password."}
        if remember and not config.get("router_password_protected"):
            return {"success": False, "remember_password": False, "auto_login": False,
                    "error": "Login ulang dan aktifkan Remember Password untuk menyimpan password."}
        if not remember:
            return self.clear_router_credentials()
        with self._config_write_lock:
            error = self._save_config(router_remember_password=True, router_auto_login=auto_login)
        return {"success": not error, "remember_password": True, "auto_login": auto_login, "error": error}

    @_record_failures("router_login")
    def auto_login_router(self):
        config = self._load_config()
        if not config.get("router_auto_login") or not config.get("router_password_protected"):
            return {"success": False, "skipped": True}
        try:
            password = self._unprotect_router_password(config["router_password_protected"])
        except Exception as e:
            password = None
            self._errors.add("router", "decrypt_saved_password", f"{type(e).__name__}: {e}")
        if not password:
            return {"success": False, "error": "Password tersimpan tidak dapat dibuka. Login ulang diperlukan."}
        return self.login_router(password)

    def clear_router_credentials(self):
        with self._config_write_lock:
            error = self._save_config(router_password_protected=None,
                router_remember_password=False, router_auto_login=False)
        return {"success": not error, "error": error}

    @staticmethod
    def _parse_router_keylog(raw_text):
        """Extract conservative restart evidence without treating Wi-Fi reloads as device reboots."""
        lines = str(raw_text or "").splitlines()
        explicit_terms = ("system reboot", "rebooting system", "kernel boot", "boot completed",
                          "starting kernel", "system startup complete")
        service_terms = ("notifydaemonready", "load_wireless_config_to_current",
                         "handle_wlan_config_init", "reload_wireless_and_diff_config")
        explicit, service_events = [], []
        for line in lines:
            match = re.match(r"^(\d{4}-\d{2}-\d{2} \d{2}:\d{2}:\d{2})\s*:\s*(.*)$", line.strip())
            if not match:
                continue
            stamp, message = match.groups()
            if stamp.startswith("2000-01-01") or stamp.startswith("1970-01-01"):
                continue
            lower = message.lower()
            if any(term in lower for term in explicit_terms):
                explicit.append({"timestamp": stamp, "type": "explicit_boot_marker",
                                 "confidence": "high", "description": message[:180]})
            elif any(term in lower for term in service_terms):
                service_events.append({"timestamp": stamp, "type": "service_initialization",
                                       "confidence": "low", "description": message[:180]})
        # Keep both explicit boot markers and service initializations. Service events remain
        # low-confidence observations and are never treated as proof of a device reboot.
        events = sorted(explicit + service_events, key=lambda item: item["timestamp"])[-200:]
        return {
            "available": True,
            "line_count": len(lines),
            "explicit_boot_detected": bool(explicit),
            "system_uptime_available": False,
            "events": events,
            "last_event": events[-1] if events else None,
            "note": ("Penanda boot eksplisit ditemukan di key log." if explicit else
                     "Tidak ada penanda boot eksplisit. Inisialisasi Wi-Fi/layanan tidak dihitung sebagai reboot perangkat.")
        }

    @staticmethod
    def _is_invalid_router_session_error(error):
        """Only explicit session/token failures invalidate the login; method ACL errors do not."""
        if not isinstance(error, dict):
            return False
        message = str(error.get("message", "")).strip().lower()
        invalid_phrases = (
            "invalid session", "session expired", "session is expired",
            "session not found", "invalid token", "token expired",
            "authentication required", "not authenticated",
        )
        return any(phrase in message for phrase in invalid_phrases)


    def _router_request(self, ip, timeout=3):
        """Read public telemetry and, when logged in, the protected router/WAN/data endpoints."""
        url = f"http://{ip}/ubus/?t={int(time.time() * 1000)}"
        zero_session = "00000000000000000000000000000000"
        responses, merged, field_sources = {}, {}, {}
        def absorb(reply_items, id_to_method, http_status=None, latency_ms=0):
            if isinstance(reply_items, dict): reply_items = [reply_items]
            if not isinstance(reply_items, list): return
            for item in reply_items:
                if not isinstance(item, dict): continue
                call_id = item.get("id")
                service, method = id_to_method.get(call_id, ("unknown", f"id_{call_id}"))
                label = f"{service}.{method}"
                obj = self._ubus_result_object(item)
                if obj is not None:
                    responses[label] = obj
                    for key, value in obj.items():
                        merged[key] = value
                        field_sources[key] = label
                elif "error" in item:
                    error = item.get("error")
                    responses[label] = {"_error": error}
                    capability = _classify_ubus_method_error(error)
                    if capability in ("unsupported", "denied"):
                        with self._router_method_lock:
                            self._unsupported_router_methods.add(label)
                        operation = "ubus_method_unavailable"
                        level = "warning"
                        message = f"{label} ditandai tidak tersedia untuk sesi router ini ({capability})."
                    else:
                        operation = "ubus_method_error"
                        level = "error"
                        message = f"{label}: {error}"
                    if isinstance(error, dict) and self._is_invalid_router_session_error(error):
                        with self._router_session_lock:
                            self._router_session_token = None
                            self._router_session_expiry = 0.0
                    self._errors.add("router", operation, message, level=level,
                        dedupe_key=("router", operation, label, str(error)[:100]), router_ip=ip,
                        error_code=error.get("code") if isinstance(error, dict) else None)

        public_calls = {
            1: ("zwrt_router.api", "router_get_status_no_auth"),
            2: ("zwrt_zte_mdm.api", "get_sim_info_before"),
            3: ("zte_nwinfo_api", "nwinfo_get_netinfo"),
        }
        with self._router_method_lock:
            unsupported_methods = set(self._unsupported_router_methods)
        public_calls = {call_id: call for call_id, call in public_calls.items()
            if f"{call[0]}.{call[1]}" not in unsupported_methods}
        if public_calls:
            try:
                public_payload = [{"jsonrpc": "2.0", "id": call_id, "method": "call",
                    "params": [zero_session, service, method, {}]}
                    for call_id, (service, method) in public_calls.items()]
                request_started = time.perf_counter()
                resp = requests.post(url, json=public_payload,
                    headers=self._ubus_headers(ip, "nwinfo_get_netinfo"), timeout=timeout, verify=False)
                resp.raise_for_status()
                self._capture_router_webtoken(resp)
                absorb(resp.json(), public_calls, resp.status_code, (time.perf_counter() - request_started) * 1000)
            except Exception as e:
                elapsed = (time.perf_counter() - request_started) * 1000 if "request_started" in locals() else 0
                self._errors.add("router", "ubus_public_batch", f"{type(e).__name__}: {e}",
                    dedupe_key=("router", "ubus_public_batch", type(e).__name__, str(e)[:100]), router_ip=ip, timeout_s=timeout)

        with self._router_session_lock:
            token = self._router_session_token if time.monotonic() < self._router_session_expiry else None
            if not token:
                self._router_session_token = None
                self._router_session_expiry = 0.0
        if token:
            authenticated_calls = {
                101: ("zwrt_router.api", "router_get_wan_mode_para", {}),
                102: ("zwrt_router.api", "router_get_status", {}),
                103: ("zwrt_data", "get_wwandst_monthlimit", {"source_module": "web", "cid": 1}),
                104: ("zwrt_data", "get_wwandst", {"source_module": "web", "cid": 1, "type": 4}),
                105: ("zwrt_zte_mdm.api", "get_sim_info", {}),
                106: ("zte_nwinfo_api", "nwinfo_get_netinfo", {}),
                107: ("zwrt_wms", "zwrt_get_wms_nvitems", {}),
                108: ("zwrt_wms", "zwrt_wms_get_wms_capacity", {}),
                109: ("zwrt_router.api", "router_get_user_list_num", {}),
                110: ("zwrt_led", "get_nightmode_state", {}),
                111: ("zwrt_zte_dm", "get_update_info", {}),
                112: ("zwrt_wlan", "report", {}),
                113: ("zwrt_web", "web_privacy_read_flag_get", {}),
                114: ("zwrt_data", "get_wwaniface", {"source_module": "web", "cid": 1, "connect_status": ""}),
                115: ("uci", "get", {"config": "zte_nwinfo", "section": "ant_ext_inter_state"}),
                116: ("zwrt_router.api", "router_wireless_access_list", {"start_id": 1, "end_id": 64}),
                117: ("zwrt_router.api", "router_get_modified_lan_hostname", {}),
                118: ("zwrt_router.api", "router_offline_list", {"start_id": 1, "end_id": 64}),
                119: ("system", "info", {}),
            }
            with self._router_method_lock:
                unsupported_methods = set(self._unsupported_router_methods)
            authenticated_calls = {
                call_id: call for call_id, call in authenticated_calls.items()
                if f"{call[0]}.{call[1]}" not in unsupported_methods
            }
            try:
                auth_payload = [{"jsonrpc": "2.0", "id": call_id, "method": "call",
                    "params": [token, service, method, params]}
                    for call_id, (service, method, params) in authenticated_calls.items()]
                request_started = time.perf_counter()
                resp = requests.post(url, json=auth_payload,
                    headers=self._ubus_headers(ip, "router_get_status"), timeout=max(timeout, 8), verify=False)
                resp.raise_for_status()
                self._capture_router_webtoken(resp)
                absorb(resp.json(), {call_id: (service, method) for call_id, (service, method, _) in authenticated_calls.items()},
                       resp.status_code, (time.perf_counter() - request_started) * 1000)
            except Exception as e:
                elapsed = (time.perf_counter() - request_started) * 1000 if "request_started" in locals() else 0
                self._errors.add("router", "ubus_authenticated_batch", f"{type(e).__name__}: {e}",
                    dedupe_key=("router", "ubus_authenticated_batch", type(e).__name__, str(e)[:100]),
                    router_ip=ip, timeout_s=max(timeout, 8))

            # Read radio-specific UCI settings separately so duplicate keys (channel/maxassoc)
            # remain distinct between 2.4 GHz and 5 GHz.
            radio_calls = {
                120: ("radio2", "zwrt_wlan", "wlan_uci_get_section", {"section": "radio2"}),
                121: ("radio5", "zwrt_wlan", "wlan_uci_get_section", {"section": "radio5"}),
            }
            with self._router_method_lock:
                unsupported_methods = set(self._unsupported_router_methods)
            radio_calls = {call_id: call for call_id, call in radio_calls.items()
                if f"{call[1]}.{call[2]}:{call[0]}" not in unsupported_methods}
            if radio_calls:
                try:
                    radio_payload = [{"jsonrpc": "2.0", "id": call_id, "method": "call",
                        "params": [token, service, method, params]}
                        for call_id, (_, service, method, params) in radio_calls.items()]
                    radio_started = time.perf_counter()
                    radio_resp = requests.post(url, json=radio_payload,
                        headers=self._ubus_headers(ip, "router_get_status"), timeout=max(timeout, 8), verify=False)
                    radio_resp.raise_for_status()
                    self._capture_router_webtoken(radio_resp)
                    radio_items = radio_resp.json()
                    radio_elapsed = (time.perf_counter() - radio_started) * 1000
                    for item in radio_items if isinstance(radio_items, list) else [radio_items]:
                        if not isinstance(item, dict):
                            continue
                        radio_id = item.get("id")
                        radio_info = radio_calls.get(radio_id)
                        if not radio_info:
                            continue
                        radio_name, radio_service, radio_method, _ = radio_info
                        radio_error = item.get("error")
                        if isinstance(radio_error, dict):
                            error_message = str(radio_error.get("message") or "").lower()
                            if radio_error.get("code") in (-32000, -32601) and (
                                "object not found" in error_message or "method not found" in error_message or radio_error.get("code") == -32601
                            ):
                                with self._router_method_lock:
                                    self._unsupported_router_methods.add(f"{radio_service}.{radio_method}:{radio_name}")
                    for item in radio_items if isinstance(radio_items, list) else [radio_items]:
                        if not isinstance(item, dict):
                            continue
                        radio = radio_calls.get(item.get("id"), (None,))[0]
                        obj = self._ubus_result_object(item)
                        if radio and isinstance(obj, dict):
                            for field in ("channel", "maxassoc"):
                                if field in obj:
                                    key = "wifi_" + radio + "_" + field
                                    merged[key] = obj[field]
                                    field_sources[key] = "zwrt_wlan.wlan_uci_get_section:" + radio
                except Exception as e:
                    elapsed = (time.perf_counter() - radio_started) * 1000 if "radio_started" in locals() else 0
                    self._errors.add("router", "ubus_wifi_radio_settings", f"{type(e).__name__}: {e}",
                        dedupe_key=("router", "wifi_radio_settings", type(e).__name__, str(e)[:100]),
                        router_ip=ip, timeout_s=max(timeout, 8))

            # Key log is served by the WebUI and authenticates with its rotating webtoken cookie.
            webtoken = self._current_router_webtoken()
            with self._router_method_lock:
                keylog_unsupported = "GET /log/keylog/keylog.type" in self._unsupported_router_methods
            if webtoken and not keylog_unsupported:
                try:
                    log_headers = {
                        "Accept": "text/plain, */*",
                        "Cookie": f'webtoken="{webtoken}"',
                        "Referer": f"http://{ip}/index.html",
                        "X-Requested-With": "XMLHttpRequest",
                    }
                    log_started = time.perf_counter()
                    log_response = requests.get(
                        f"http://{ip}/log/keylog/keylog.type?_={int(time.time() * 1000)}",
                        headers=log_headers, timeout=max(timeout, 8), verify=False)
                    log_response.raise_for_status()
                    if len(log_response.content) <= 2 * 1024 * 1024:
                        merged["_router_log_insights"] = self._parse_router_keylog(log_response.text)
                    else:
                        merged["_router_log_insights"] = {"available": False, "error": "Ukuran key log melebihi batas 2 MiB."}
                except Exception as e:
                    elapsed = (time.perf_counter() - log_started) * 1000 if "log_started" in locals() else 0
                    keylog_status = getattr(getattr(e, "response", None), "status_code", None)
                    if keylog_status == 405:
                        with self._router_method_lock:
                            self._unsupported_router_methods.add("GET /log/keylog/keylog.type")
                    merged["_router_log_insights"] = {"available": False, "error": f"{type(e).__name__}: {e}"}
                    self._errors.add("router", "keylog_fetch", f"{type(e).__name__}: {e}",
                        dedupe_key=("router", "keylog_fetch", type(e).__name__, str(e)[:100]), router_ip=ip, timeout_s=max(timeout, 8))
            elif token:
                merged["_router_log_insights"] = {"available": False, "error": "Cookie WebUI webtoken belum diterima dari response /ubus/."}

        if not any(key in responses for key in (
            "zte_nwinfo_api.nwinfo_get_netinfo", "zwrt_router.api.router_get_status_no_auth",
            "zwrt_zte_mdm.api.get_sim_info_before", "zwrt_wlan.report")):
            self._errors.add("router", "unrecognized_response", "Tidak ada response ubus yang dikenali",
                dedupe_key=("router", "unrecognized", ip), router_ip=ip)
        merged["_ubus_responses"] = responses
        merged["_field_sources"] = field_sources
        merged["_authenticated"] = bool(token)
        return merged

    @staticmethod
    def _classify_wan_status(value):
        """Normalize explicit WAN state strings; transitional/unknown values stay unknown."""
        if value is None:
            return "unknown"
        text = str(value).strip().lower().replace("-", "_").replace(" ", "_")
        connected = {"connected", "ipv4_connected", "ipv6_connected", "up", "wan_up", "online"}
        disconnected = {"disconnected", "wan_down", "down", "offline", "not_connected"}
        if text in connected or text.endswith("_connected"):
            return "connected"
        if text in disconnected or text.endswith("_disconnected") or text.endswith("_down"):
            return "disconnected"
        return "unknown"

    def get_router_data(self):
        data = {}
        try:
            data = self._router_request(self._router_ip())
            if not isinstance(data, dict):
                data = {}
        except Exception as e:
            print(f"[ERROR TOWER] {e}")
            self._errors.add("router", "get_router_data", f"{type(e).__name__}: {e}",
                             dedupe_key=("router", type(e).__name__, str(e)[:100]), router_ip=self._router_ip(), timeout_s=3)

        wan_value = data.get("current_wan_status", data.get("wan_status", data.get("wanstate")))
        wan_state = self._classify_wan_status(wan_value)
        signal_keys = ("signalbar", "rsrp", "rsrq", "sinr", "rssi")
        signal_available = any(key in data and data.get(key) is not None and str(data.get(key)).strip() != ""
                               for key in signal_keys)
        data["_signal_telemetry_available"] = signal_available
        data["_wan_state"] = wan_state

        signal_bar = None
        if "signalbar" in data and data.get("signalbar") is not None:
            try:
                signal_bar = int(str(data.get("signalbar")).strip())
            except (TypeError, ValueError):
                signal_bar = None

        # No signal telemetry is not evidence of a tower outage. Avoid probing/resetting
        # internet state from an absent field, while preserving explicit signalbar=0.
        if not signal_available:
            internet_ok = None
        elif signal_bar == 0:
            internet_ok = False
            self._reset_internet_cache()
        else:
            internet_ok = self._internet_state()

        data["internet_ok"] = internet_ok
        return data

    @staticmethod
    def _valid_ping_host(host):
        """Accept only IP addresses or conventional DNS hostnames."""
        import ipaddress
        import re

        if not isinstance(host, str):
            return False
        host = host.strip()
        if not host or len(host) > 253 or host.startswith('-'):
            return False
        try:
            ipaddress.ip_address(host)
            return True
        except ValueError:
            if re.fullmatch(r"[0-9.]+", host):
                return False

        # DNS labels: 1-63 chars, alphanumeric ends, hyphens only internally.
        hostname_pattern = re.compile(
            r"(?=.{1,253}$)(?:[A-Za-z0-9](?:[A-Za-z0-9-]{0,61}[A-Za-z0-9])?)"
            r"(?:\.(?:[A-Za-z0-9](?:[A-Za-z0-9-]{0,61}[A-Za-z0-9])?))*\.?$"
        )
        return bool(hostname_pattern.fullmatch(host))

    @_record_failures("ping")
    def start_ping(self, host="1.1.1.1"):
        """Mulai ping empat paket dan kembalikan ID sesi tanpa menunggu proses selesai."""
        if not self._valid_ping_host(host):
            return {"success": False, "error": "Host/IP tidak valid. Gunakan alamat IP atau nama host DNS yang valid (maksimal 253 karakter)."}
        host = host.strip()
        windows = platform.system().lower() == "windows"
        command = ["ping", "-n" if windows else "-c", "4", host]
        options = {
            "stdout": subprocess.PIPE, "stderr": subprocess.STDOUT,
            "text": True, "errors": "replace", "bufsize": 1, "shell": False,
        }
        if windows:
            options["creationflags"] = getattr(subprocess, "CREATE_NO_WINDOW", 0)
            startupinfo = subprocess.STARTUPINFO()
            startupinfo.dwFlags |= subprocess.STARTF_USESHOWWINDOW
            startupinfo.wShowWindow = 0
            options["startupinfo"] = startupinfo
        try:
            process = subprocess.Popen(command, **options)
            with self._ping_tool_lock:
                self._ping_tool_next_id += 1
                job_id = self._ping_tool_next_id
                self._ping_tool_jobs[job_id] = {
                    "output": "", "done": False, "success": None,
                    "returncode": None, "error": None,
                }
            threading.Thread(
                target=self._collect_ping_output, args=(job_id, process),
                name=f"PingTools-{job_id}", daemon=True,
            ).start()
            return {"success": True, "job_id": job_id}
        except Exception as e:
            return {"success": False, "error": f"{type(e).__name__}: {e}"}

    def _collect_ping_output(self, job_id, process):
        """Baca stdout per baris dan publikasikan setiap balasan tanpa menunggu ping selesai."""
        try:
            if process.stdout is not None:
                for line in iter(process.stdout.readline, ""):
                    with self._ping_tool_lock:
                        job = self._ping_tool_jobs.get(job_id)
                        if job is not None:
                            job["output"] += line
                process.stdout.close()
            returncode = process.wait(timeout=60)
            with self._ping_tool_lock:
                job = self._ping_tool_jobs.get(job_id)
                if job is not None:
                    job["done"] = True
                    job["returncode"] = returncode
                    job["success"] = returncode == 0
        except Exception as e:
            with self._ping_tool_lock:
                job = self._ping_tool_jobs.get(job_id)
                if job is not None:
                    job["done"] = True
                    job["success"] = False
                    job["error"] = f"{type(e).__name__}: {e}"
        finally:
            with self._ping_tool_lock:
                for old_id in sorted(self._ping_tool_jobs)[:-20]:
                    old = self._ping_tool_jobs[old_id]
                    if old.get("done"):
                        self._ping_tool_jobs.pop(old_id, None)

    def get_ping_status(self, job_id, offset=0):
        """Ambil hanya teks baru sejak offset terakhir, beserta status proses."""
        try:
            job_id = int(job_id)
            offset = max(0, int(offset))
        except (TypeError, ValueError):
            return {"success": False, "error": "ID sesi ping tidak valid."}
        with self._ping_tool_lock:
            job = self._ping_tool_jobs.get(job_id)
            if job is None:
                return {"success": False, "error": "Sesi ping tidak ditemukan atau sudah kedaluwarsa."}
            output = job["output"]
            return {
                "success": True, "output": output[offset:],
                "next_offset": len(output), "done": job["done"],
                "ping_success": job["success"], "returncode": job["returncode"],
                "error": job["error"],
            }

    _PING_TIME = re.compile(r"([=<])\s*(\d+(?:[.,]\d+)?)\s*ms", re.IGNORECASE)

    def _icmp_ping_ms(self, host="1.1.1.1", timeout_s=2):
        """Ping ICMP satu paket memakai perintah ping sistem. None bila gagal/tidak ada balasan."""
        windows = platform.system().lower() == "windows"
        command = ["ping", "-n", "1", "-w", str(timeout_s * 1000), host] if windows else ["ping", "-c", "1", "-W", str(timeout_s), host]
        options = {"stdout": subprocess.PIPE, "stderr": subprocess.STDOUT, "text": True,
                   "timeout": timeout_s + 2, "check": False, "shell": False}
        if windows:
            options["creationflags"] = getattr(subprocess, "CREATE_NO_WINDOW", 0)
        completed = subprocess.run(command, **options)
        if completed.returncode != 0:
            self._last_icmp = {"command": " ".join(command), "returncode": completed.returncode, "output": (completed.stdout or "")[:300]}
            return None
        found = self._PING_TIME.findall(completed.stdout or "")
        if not found:
            self._last_icmp = {"command": " ".join(command), "returncode": completed.returncode, "output": (completed.stdout or "")[:300],
                               "note": "balasan tanpa nilai waktu (mis. host tidak terjangkau)"}
            return None
        self._last_icmp = None
        sign, number = found[-1]
        value = float(number.replace(",", "."))
        if sign == "<":
            value = min(value, 1.0) / 2 if value <= 1 else value   # "time<1ms"
        return round(value, 1)

    def _https_ping(self):
        """Cadangan bila ICMP tidak tersedia: latensi HTTPS pada sesi keep-alive (tanpa jabat tangan TLS)."""
        url = "https://www.cloudflare.com/cdn-cgi/trace"
        try:
            if not self._ping_warm:
                self._ping_session.get(url, timeout=(1.5, 2.0)).raise_for_status()   # membuka koneksi; tidak dihitung
                self._ping_warm = True
            started = time.perf_counter()
            self._ping_session.get(url, timeout=(1.5, 2.0)).raise_for_status()
            return {"success": True, "value": round((time.perf_counter() - started) * 1000, 1), "method": "https"}
        except Exception as e:
            self._ping_warm = False
            return {"success": False, "error": f"{type(e).__name__}: {e}"}

    @_record_failures("ping")
    def get_ping_latency(self):
        """Latensi internet untuk dashboard: ICMP ke 1.1.1.1 (sama dengan Ping Tools dan aplikasi Android).

        Sebelumnya memakai HTTPS ke Cloudflare dengan koneksi baru tiap kali (DNS + TCP + TLS), sehingga nilainya
        beberapa kali lipat dari ping sebenarnya (mis. 267 ms vs 30 ms).
        """
        try:
            value = self._icmp_ping_ms()
        except Exception as e:
            self._last_icmp = {"exception": f"{type(e).__name__}: {e}"}
            value = None
        if value is not None:
            return {"success": True, "value": value, "method": "icmp"}
        result = self._https_ping()
        if result.get("success"):
            self._errors.add("ping", "icmp_unavailable", "Ping ICMP gagal; memakai cadangan HTTPS (nilai bisa lebih tinggi)",
                             dedupe_key=("ping", "icmp_unavailable"), level="warning", icmp=self._last_icmp)
        else:
            result = dict(result, icmp=self._last_icmp)   # ikut tercatat oleh pencatat kegagalan
        return result

    @staticmethod
    def _release_version_key(tag):
        """Kunci urutan versi: (mayor, minor, patch, peringkat, nomor prarilis).

        Rilis stabil berada di atas semua prarilis dengan basis yang sama:
        1.1-dev.8 < 1.1-dev.10 < 1.1-rc.1 < 1.1 < 1.1.1 < 1.2-dev.1
        """
        import re
        text = str(tag or "").strip()
        text = text[1:] if text[:1] in ("v", "V") else text
        pre = re.search(r"[-.]?(dev|alpha|beta|rc|pre)[.-]?(\d+)?", text, re.IGNORECASE)
        base = text[:pre.start()] if pre else text
        numbers = [int(n) for n in re.findall(r"\d+", base)]
        numbers = (numbers + [0, 0, 0])[:3]
        ranks = {"dev": 0, "alpha": 1, "beta": 2, "pre": 2, "rc": 3}
        rank = ranks.get(pre.group(1).lower(), 0) if pre else 4
        pre_number = int(pre.group(2)) if pre and pre.group(2) else 0
        return (numbers[0], numbers[1], numbers[2], rank, pre_number)

    def _get_release(self, channel):
        channel = "beta" if channel == "beta" else "stable"
        response = requests.get(
            GITHUB_RELEASES_API,
            headers={"Accept": "application/vnd.github+json", "User-Agent": "IRA-ZTE-Live-Signal-Charts"},
            timeout=(3, 8),
        )
        response.raise_for_status()
        releases = response.json()
        if not isinstance(releases, list):
            raise RuntimeError("Respons GitHub Releases tidak valid.")
        # Kanal Stable: hanya rilis resmi. Kanal Beta: prarilis DAN rilis resmi (versi tertinggi menang).
        candidates = [
            release for release in releases
            if isinstance(release, dict) and not release.get("draft", False)
            and (channel == "beta" or not bool(release.get("prerelease")))
        ]
        if not candidates:
            return None
        # Urutkan menurut NOMOR VERSI, bukan tanggal: GitHub mengurutkan menurut tanggal sehingga dev.10 bisa
        # tampil di bawah dev.9. Tanggal hanya dipakai sebagai pemutus seri bila versinya sama persis.
        candidates.sort(
            key=lambda r: (
                self._release_version_key(r.get("tag_name") or r.get("name")),
                str(r.get("published_at") or r.get("created_at") or ""),
            ),
            reverse=True,
        )
        return candidates[0]

    @_record_failures("changelog")
    def get_release_history(self):
        """Return public release notes and /build workflow history; never includes private data."""
        headers = {"Accept": "application/vnd.github+json", "User-Agent": "IRA-ZTE-Live-Signal-Charts"}
        result = {"success": True, "releases": [], "builds": [], "builds_error": None,
                  "actions_url": f"https://github.com/{GITHUB_REPOSITORY}/actions"}
        self._errors.add("changelog", "load_release_history_started", "Memulai pemuatan riwayat release dan build.",
                         dedupe_key=("changelog", "load_release_history_started"), level="info")
        try:
            for page in range(1, 21):
                response = requests.get(f"https://api.github.com/repos/{GITHUB_REPOSITORY}/releases?per_page=100&page={page}", headers=headers, timeout=(3, 10))
                response.raise_for_status()
                batch = response.json()
                if not isinstance(batch, list): raise RuntimeError("Respons GitHub Releases tidak valid.")
                for item in batch:
                    if not isinstance(item, dict) or item.get("draft"): continue
                    result["releases"].append({
                        "tag_name": str(item.get("tag_name") or ""), "name": str(item.get("name") or ""),
                        "body": str(item.get("body") or ""), "published_at": item.get("published_at") or item.get("created_at"),
                        "html_url": str(item.get("html_url") or ""), "prerelease": bool(item.get("prerelease")),
                        "assets": [{"name": str(a.get("name") or ""), "size": int(a.get("size") or 0),
                                    "download_count": int(a.get("download_count") or 0)}
                                   for a in (item.get("assets") or []) if isinstance(a, dict)]})
                if len(batch) < 100: break
            for page in range(1, 21):
                try:
                    response = requests.get(f"https://api.github.com/repos/{GITHUB_REPOSITORY}/actions/workflows/release-command.yml/runs?per_page=100&page={page}", headers=headers, timeout=(3, 10))
                    response.raise_for_status()
                    payload = response.json()
                    batch = payload.get("workflow_runs", []) if isinstance(payload, dict) else []
                    if not isinstance(batch, list): raise RuntimeError("Respons riwayat workflow tidak valid.")
                    for run in batch:
                        if not isinstance(run, dict) or run.get("conclusion") == "skipped": continue
                        result["builds"].append({
                            "name": str(run.get("name") or ""), "display_title": str(run.get("display_title") or run.get("name") or ""),
                            "run_number": run.get("run_number"), "event": str(run.get("event") or ""),
                            "status": str(run.get("status") or ""), "conclusion": run.get("conclusion"),
                            "created_at": run.get("created_at"), "html_url": str(run.get("html_url") or ""),
                            "head_sha": str(run.get("head_sha") or "")[:12]})
                    if len(batch) < 100: break
                except Exception as error:
                    result["builds_error"] = f"{type(error).__name__}: {error}"
                    self._errors.add("changelog", "load_build_history_failed", result["builds_error"],
                                     dedupe_key=("changelog", "load_build_history_failed", type(error).__name__),
                                     level="warning", release_count=len(result["releases"]))
                    break
        except Exception as error:
            message = f"{type(error).__name__}: {error}"
            self._errors.add("changelog", "load_release_history_failed", message,
                             dedupe_key=("changelog", "load_release_history_failed", type(error).__name__),
                             level="error")
            return {"success": False, "error": message}
        result["total"] = len(result["releases"])
        self._errors.add("changelog", "load_release_history_succeeded", "Riwayat release dan build berhasil dimuat.",
                         dedupe_key=("changelog", "load_release_history_succeeded", result["total"], len(result["builds"])),
                         level="info", release_count=result["total"], build_count=len(result["builds"]),
                         build_history_warning=bool(result["builds_error"]))
        return result

    @staticmethod
    def _running_app_kind():
        """Return the release asset type for this installed desktop app."""
        return "exe" if getattr(sys, "frozen", False) else "python"

    @staticmethod
    def _release_asset_for_kind(assets, kind):
        """Select only the exact asset type supported by the current app."""
        if not isinstance(assets, list):
            return None

        def name_of(asset):
            return str(asset.get("name") or "").strip()

        if kind == "exe":
            # The EXE workflow publishes BOTH a Portable EXE and a Setup installer.
            # Only the portable EXE can be swapped in place by the updater; the
            # installer must never replace the running executable.
            matches = [
                asset for asset in assets
                if isinstance(asset, dict)
                and name_of(asset).lower().endswith(".exe")
                and "ira zte live signal charts" in name_of(asset).lower().replace('_', ' ').replace('-', ' ')
                and "setup" not in name_of(asset).lower()
                and "installer" not in name_of(asset).lower()
            ]
            # Prefer the explicit "-Portable-" asset, then legacy single-EXE naming.
            matches.sort(key=lambda asset: 0 if "portable" in name_of(asset).lower() else 1)
        elif kind == "python":
            allowed = {
                "router_app.py",
                "ira_zte_speed_test_stable.py",
                "ira-zte-live-signal-charts.py",
                "app.py",
            }
            matches = [
                asset for asset in assets
                if isinstance(asset, dict) and name_of(asset).lower() in allowed
            ]
        elif kind == "apk":
            matches = [
                asset for asset in assets
                if isinstance(asset, dict)
                and name_of(asset).lower().endswith(".apk")
                and "ira zte live signal charts" in name_of(asset).lower().replace('_', ' ').replace('-', ' ')
            ]
        else:
            return None

        return matches[0] if matches else None

    # --- Unduhan update: beberapa koneksi paralel (HTTP Range) -----------------------------
    # CDN GitHub sering membatasi kecepatan per koneksi; memakai beberapa koneksi sekaligus
    # biasanya jauh lebih cepat. Jika server tidak mendukung Range atau unduhan paralel gagal,
    # otomatis kembali ke unduhan satu koneksi.
    _UPDATE_CONNECTIONS = 4
    _UPDATE_BLOCK_SIZE = 4 * 1024 * 1024
    _UPDATE_PARALLEL_MIN_SIZE = 2 * 1024 * 1024

    @staticmethod
    def _probe_download(url, headers):
        """Return (total_bytes, final_url, supports_range) without downloading the body."""
        with requests.get(url, headers={**headers, "Range": "bytes=0-0"}, stream=True, timeout=(5, 15)) as response:
            response.raise_for_status()
            final_url = response.url
            if response.status_code == 206:
                tail = response.headers.get("Content-Range", "").rsplit("/", 1)[-1]
                total = int(tail) if tail.isdigit() else 0
                return total, final_url, total > 0
            return int(response.headers.get("Content-Length") or 0), final_url, False

    def _report_download(self, downloaded, total, started_at):
        elapsed = max(time.monotonic() - started_at, 0.001)
        speed = downloaded / elapsed
        eta = max((total - downloaded) / speed, 0) if total > 0 and speed > 0 else None
        percent = min(downloaded * 100 / total, 100) if total > 0 else 0
        self._set_update_progress(
            downloaded=downloaded, total=total, speed_bps=round(speed),
            eta_seconds=round(eta) if eta is not None else None,
            percent=round(percent, 1), status="Mengunduh update…",
        )

    def _download_single(self, url, headers, started_at):
        downloaded = 0
        chunks = []
        with requests.get(url, headers=headers, timeout=(5, 60), stream=True) as response:
            response.raise_for_status()
            total = int(response.headers.get("Content-Length") or 0)
            self._set_update_progress(total=total, status="Mengunduh update…")
            for chunk in response.iter_content(chunk_size=256 * 1024):
                if not chunk:
                    continue
                chunks.append(chunk)
                downloaded += len(chunk)
                self._report_download(downloaded, total, started_at)
        return b"".join(chunks)

    def _download_parallel(self, url, total, headers, started_at):
        import threading
        from collections import deque

        block = self._UPDATE_BLOCK_SIZE
        pending = deque((start, min(start + block, total) - 1) for start in range(0, total, block))
        buffer = bytearray(total)
        view = memoryview(buffer)
        lock = threading.Lock()
        state = {"downloaded": 0, "error": None}
        self._set_update_progress(total=total, status="Mengunduh update…")

        def worker():
            session = requests.Session()
            try:
                while True:
                    with lock:
                        if state["error"] is not None or not pending:
                            return
                        start, end = pending.popleft()
                    for attempt in range(3):
                        counted = 0
                        try:
                            with session.get(url, headers={**headers, "Range": f"bytes={start}-{end}"},
                                             stream=True, timeout=(5, 20)) as response:
                                if response.status_code != 206:
                                    raise RuntimeError(f"Server tidak mendukung Range (HTTP {response.status_code})")
                                position = start
                                for chunk in response.iter_content(chunk_size=64 * 1024):
                                    if not chunk:
                                        continue
                                    if position + len(chunk) > end + 1:
                                        raise RuntimeError("Server mengirim data melebihi rentang yang diminta")
                                    view[position:position + len(chunk)] = chunk
                                    position += len(chunk)
                                    counted += len(chunk)
                                    with lock:
                                        state["downloaded"] += len(chunk)
                                if position != end + 1:
                                    raise RuntimeError("Rentang data tidak lengkap")
                            break
                        except Exception as e:
                            with lock:
                                state["downloaded"] -= counted
                                if attempt == 2:
                                    if state["error"] is None:
                                        state["error"] = e
                                    return
                            time.sleep(0.5 * (attempt + 1))
            finally:
                session.close()

        workers = [threading.Thread(target=worker, daemon=True)
                   for _ in range(max(1, min(self._UPDATE_CONNECTIONS, len(pending))))]
        for thread in workers:
            thread.start()
        while any(thread.is_alive() for thread in workers):
            with lock:
                done = state["downloaded"]
            self._report_download(done, total, started_at)
            time.sleep(0.25)
        for thread in workers:
            thread.join()
        if state["error"] is not None:
            raise state["error"]
        if state["downloaded"] != total:
            raise RuntimeError(f"Ukuran unduhan tidak sesuai ({state['downloaded']} dari {total} byte)")
        self._report_download(total, total, started_at)
        return bytes(buffer)

    def _download_asset(self, url):
        headers = {"User-Agent": "IRA-ZTE-Live-Signal-Charts", "Accept-Encoding": "identity"}
        started_at = time.monotonic()
        try:
            total, final_url, ranged = self._probe_download(url, headers)
        except Exception as e:
            print(f"[UPDATE] probe unduhan gagal, memakai unduhan standar: {type(e).__name__}: {e}")
            total, final_url, ranged = 0, url, False
        if ranged and total >= self._UPDATE_PARALLEL_MIN_SIZE:
            try:
                return self._download_parallel(final_url, total, headers, started_at)
            except Exception as e:
                print(f"[UPDATE] unduhan paralel gagal, memakai unduhan standar: {type(e).__name__}: {e}")
                self._set_update_progress(downloaded=0, percent=0, status="Mencoba unduhan standar…")
                started_at = time.monotonic()
        return self._download_single(url, headers, started_at)

    # --- Jalankan saat Windows dimulai (khusus EXE hasil instalasi) --------------------
    _STARTUP_KEY = r"Software\Microsoft\Windows\CurrentVersion\Run"
    _STARTUP_VALUE = "IRA ZTE Live Signal Charts"
    # Status Aktif/Nonaktif yang dibaca Task Manager > Aplikasi startup (nilai biner 12 byte per entri Run).
    _STARTUP_APPROVED_KEY = r"Software\Microsoft\Windows\CurrentVersion\Explorer\StartupApproved\Run"

    @staticmethod
    def _installed_exe_path():
        """Path EXE hasil instalasi (folder berisi unins000.exe milik Inno Setup).

        Mengembalikan None untuk versi portable atau saat dijalankan dari kode sumber (.py),
        sehingga opsi startup tidak muncul di sana.
        """
        if platform.system().lower() != "windows" or not getattr(sys, "frozen", False):
            return None
        exe = Path(sys.executable)
        return exe if (exe.parent / "unins000.exe").is_file() else None

    @staticmethod
    def _startup_blob(enabled):
        """Nilai StartupApproved\\Run (12 byte): aktif = 02 00 00 00 + nol; nonaktif = 03 00 00 00 + FILETIME."""
        if enabled:
            return b"\x02\x00\x00\x00" + b"\x00" * 8
        filetime = int((time.time() + 11644473600) * 10_000_000)
        return b"\x03\x00\x00\x00" + struct.pack("<Q", filetime)

    @staticmethod
    def _startup_blob_enabled(blob):
        """Bit terendah byte pertama = 1 berarti dinonaktifkan (03/07); 02/06 atau tanpa nilai berarti aktif."""
        if not isinstance(blob, (bytes, bytearray)) or not blob:
            return True
        return (blob[0] & 1) == 0

    def _startup_read(self, winreg):
        run_value = approved = None
        try:
            with winreg.OpenKey(winreg.HKEY_CURRENT_USER, self._STARTUP_KEY, 0, winreg.KEY_READ) as key:
                run_value, _ = winreg.QueryValueEx(key, self._STARTUP_VALUE)
        except FileNotFoundError:
            pass
        try:
            with winreg.OpenKey(winreg.HKEY_CURRENT_USER, self._STARTUP_APPROVED_KEY, 0, winreg.KEY_READ) as key:
                approved, _ = winreg.QueryValueEx(key, self._STARTUP_VALUE)
        except FileNotFoundError:
            pass
        return run_value, approved

    def _startup_write(self, winreg, exe, enabled=None):
        """Tulis entri Run (agar tampil di Task Manager) dan, bila enabled diberikan, status Aktif/Nonaktif-nya."""
        with winreg.CreateKey(winreg.HKEY_CURRENT_USER, self._STARTUP_KEY) as key:
            winreg.SetValueEx(key, self._STARTUP_VALUE, 0, winreg.REG_SZ, f'"{exe}"')
        if enabled is not None:
            with winreg.CreateKey(winreg.HKEY_CURRENT_USER, self._STARTUP_APPROVED_KEY) as key:
                winreg.SetValueEx(key, self._STARTUP_VALUE, 0, winreg.REG_BINARY, self._startup_blob(bool(enabled)))

    @staticmethod
    def _startup_path_key(value):
        """Bentuk baku untuk membandingkan jalur EXE: tanpa tanda kutip, pemisah seragam, huruf kecil (path Windows tidak peka huruf)."""
        return str(value).strip().strip('"').replace("/", "\\").lower()

    def _ensure_startup_entry(self, winreg, exe):
        """Pastikan aplikasi terdaftar di Task Manager > Aplikasi startup dan menunjuk ke EXE yang sedang berjalan."""
        run_value, _ = self._startup_read(winreg)
        if run_value is None:
            self._startup_write(winreg, exe, enabled=False)   # entri baru: terdaftar tetapi NONAKTIF
        elif self._startup_path_key(run_value) != self._startup_path_key(exe):
            self._startup_write(winreg, exe)                  # lokasi EXE berubah: perbarui jalur, status dipertahankan

    def get_startup_status(self):
        exe = self._installed_exe_path()
        if exe is None:
            return {"supported": False, "enabled": False,
                    "reason": "Opsi ini hanya tersedia pada aplikasi hasil instalasi (installer)."}
        try:
            import winreg
            self._ensure_startup_entry(winreg, exe)
            _, approved = self._startup_read(winreg)
            enabled = self._startup_blob_enabled(approved)   # sumber kebenaran: sama dengan yang dibaca Task Manager
        except Exception as e:
            self._errors.add("startup", "get_startup_status", f"{type(e).__name__}: {e}",
                             dedupe_key=("startup", "get", type(e).__name__, str(e)[:100]))
            return {"supported": True, "enabled": False, "error": f"{type(e).__name__}: {e}"}
        return {"supported": True, "enabled": enabled, "path": str(exe)}

    @_record_failures("startup")
    def set_startup(self, enabled):
        exe = self._installed_exe_path()
        if exe is None:
            return {"success": False, "error": "Opsi ini hanya tersedia pada aplikasi hasil instalasi."}
        try:
            import winreg
            # Entri Run TIDAK dihapus saat dinonaktifkan: aplikasi tetap tampil di Task Manager dengan status Nonaktif.
            self._startup_write(winreg, exe, enabled=bool(enabled))
            _, approved = self._startup_read(winreg)
        except Exception as e:
            return {"success": False, "error": f"{type(e).__name__}: {e}"}
        return {"success": True, "enabled": self._startup_blob_enabled(approved)}

    @_record_failures("update")
    def check_for_updates(self, channel="stable"):
        try:
            release = self._get_release(channel)
            if release is None:
                kind = "beta/pre-release" if channel == "beta" else "stable"
                return {"update_available": False, "message": f"Belum ada release {kind} yang dipublikasikan di GitHub."}
            tag = str(release.get("tag_name") or "").strip()
            if not tag:
                return {"update_available": False, "error": "Release ditemukan tetapi tidak memiliki tag versi."}

            app_kind = self._running_app_kind()
            asset = self._release_asset_for_kind(release.get("assets") or [], app_kind)
            current_key = self._release_version_key(APP_VERSION)
            remote_key = self._release_version_key(tag)
            same_label = tag.strip().lstrip("vV").lower() == APP_VERSION.strip().lstrip("vV").lower()
            is_newer = remote_key > current_key or (remote_key == current_key and not same_label)
            can_install = bool(is_newer and asset and asset.get("browser_download_url"))
            kind_label = {"exe": "EXE", "python": "Python", "apk": "APK"}[app_kind]
            return {
                "update_available": can_install,
                "current_version": APP_VERSION,
                "tag_name": tag,
                "name": release.get("name") or tag,
                "body": release.get("body") or "",
                "published_at": release.get("published_at"),
                "html_url": release.get("html_url"),
                "channel": "beta" if release.get("prerelease") else "stable",
                "app_kind": app_kind,
                "asset_name": asset.get("name") if asset else None,
                "asset_url": asset.get("browser_download_url") if asset else None,
                "asset_size": int(asset.get("size") or 0) if asset else 0,
                "message": (
                    f"Update tersedia ({kind_label})." if can_install else
                    f"Release terbaru tidak memiliki aset {kind_label} yang cocok; aset jenis lain tidak akan diunduh."
                    if is_newer and not asset else
                    "Aplikasi sudah menggunakan versi terbaru untuk kanal ini."
                ),
            }
        except requests.exceptions.RequestException as e:
            return {"update_available": False, "error": f"Tidak dapat menghubungi GitHub: {type(e).__name__}: {e}"}
        except Exception as e:
            return {"update_available": False, "error": f"Gagal memeriksa release: {type(e).__name__}: {e}"}

    @_record_failures("update")
    def install_update(self, tag_name, channel="stable"):
        """Install only the release asset matching the current desktop app type."""
        try:
            release = self._get_release(channel)
            if not release or str(release.get("tag_name")) != str(tag_name):
                return {"success": False, "error": "Release berubah sejak pemeriksaan. Periksa update kembali."}

            app_kind = self._running_app_kind()
            asset = self._release_asset_for_kind(release.get("assets") or [], app_kind)
            if not asset or not asset.get("browser_download_url"):
                kind_label = "EXE" if app_kind == "exe" else "Python"
                return {"success": False, "error": f"Release ini tidak memiliki aset {kind_label} yang cocok; aplikasi tidak diubah."}

            self._set_update_progress(active=True, percent=0, downloaded=0, total=0,
                                      speed_bps=0, eta_seconds=None, status="Menghubungkan ke server…", error=None)
            try:
                payload = self._download_asset(asset["browser_download_url"])
                self._set_update_progress(active=False, percent=100, downloaded=len(payload), total=len(payload),
                                          status="Unduhan selesai, memvalidasi file…")
            except Exception:
                self._set_update_progress(active=False, status="Unduhan gagal.")
                raise

            if app_kind == "python":
                if len(payload) < 1000 or b"class Api" not in payload or b"HTML_CONTENT" not in payload:
                    return {"success": False, "error": "File release tidak tampak seperti source Python aplikasi yang valid; file tidak diganti."}
                import re
                current_script = Path(__file__).resolve()
                decoded_source = payload.decode("utf-8-sig")
                decoded_source, replacements = re.subn(
                    r'^APP_VERSION\s*=\s*["\'][^"\']*["\']',
                    f'APP_VERSION = "{tag_name}"',
                    decoded_source, count=1, flags=re.MULTILINE,
                )
                decoded_source, js_replacements = re.subn(
                    r"""^\s*const APP_VERSION_JS = ['"][^'"]*['"];""",
                    f"        const APP_VERSION_JS = '{tag_name}';",
                    decoded_source, count=1, flags=re.MULTILINE,
                )
                if replacements != 1 or js_replacements != 1:
                    return {"success": False, "error": "Source release tidak memiliki penanda versi yang didukung; file tidak diganti."}
                compile(decoded_source, str(current_script), "exec")
                temp_path = current_script.with_suffix(current_script.suffix + ".update")
                temp_path.write_text(decoded_source, encoding="utf-8")
                os.replace(temp_path, current_script)
                threading.Timer(1.2, self._restart_after_update, args=(str(current_script),)).start()
                return {"success": True, "version": tag_name, "message": "Update Python terpasang; aplikasi akan dimulai ulang."}

            # Windows cannot overwrite a running executable. Download and validate the
            # matching EXE first, then use a short-lived batch file to replace it after exit.
            if len(payload) < 100_000 or not payload.startswith(b"MZ"):
                return {"success": False, "error": "File release bukan executable Windows yang valid; file tidak diganti."}
            current_exe = Path(sys.executable).resolve()
            if not getattr(sys, "frozen", False):
                return {"success": False, "error": "Updater EXE hanya dapat dijalankan dari aplikasi EXE."}
            # Berkas sementara dan skrip pemasang ditaruh di folder TEMP pengguna (selalu bisa ditulis), bukan di
            # folder instalasi. Bila folder instalasi tidak bisa ditulis oleh pengguna biasa (mis. dipasang ke
            # Program Files, atau ke drive lain dengan hak administrator), skrip dijalankan dengan izin
            # administrator (UAC) sehingga update tetap bisa dipasang.
            stage_dir = Path(tempfile.gettempdir()) / "IRA ZTE Update"
            stage_dir.mkdir(parents=True, exist_ok=True)
            temp_exe = stage_dir / (current_exe.stem + ".update.exe")
            temp_exe.write_bytes(payload)
            signature_ok, signature_error = self._verify_update_signature(current_exe, temp_exe)
            if not signature_ok:
                try:
                    temp_exe.unlink()
                except OSError:
                    pass
                self._set_update_progress(active=False, status="Pembaruan dibatalkan.", error=signature_error)
                return {"success": False, "error": signature_error}
            elevated = not self._can_replace_exe(current_exe)
            if elevated:
                self._set_update_progress(status="Meminta izin administrator untuk memasang update…")
            batch_path = self._write_update_batch(stage_dir, temp_exe, current_exe, elevated)
            try:
                self._start_update_batch(batch_path, stage_dir, elevated)
            except RuntimeError as e:
                # Izin ditolak / skrip gagal dijalankan: aplikasi TIDAK ditutup dan tidak diubah.
                for leftover in (temp_exe, batch_path):
                    try:
                        leftover.unlink()
                    except OSError:
                        pass
                self._set_update_progress(active=False, status="Pembaruan dibatalkan.", error=str(e))
                return {"success": False, "error": str(e)}
            os._exit(0)
        except Exception as e:
            self._set_update_progress(active=False, status="Pembaruan gagal.", error=f"{type(e).__name__}: {e}")
            return {"success": False, "error": f"Pembaruan gagal: {type(e).__name__}: {e}"}

    @staticmethod
    def _authenticode_thumbprint(path):
        """Thumbprint (SHA-1) sertifikat penanda tangan Authenticode, atau None bila tidak bertanda tangan/tak terbaca."""
        if platform.system().lower() != "windows":
            return None
        escaped = str(path).replace("'", "''")
        script = (f"$s = Get-AuthenticodeSignature -LiteralPath '{escaped}'; "
                  "if ($s.SignerCertificate) { $s.SignerCertificate.Thumbprint }")
        try:
            completed = subprocess.run(
                ["powershell", "-NoProfile", "-NonInteractive", "-ExecutionPolicy", "Bypass", "-Command", script],
                stdout=subprocess.PIPE, stderr=subprocess.DEVNULL, text=True, timeout=25, check=False,
                creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0),
            )
        except Exception:
            return None
        value = (completed.stdout or "").strip().upper()
        return value if re.fullmatch(r"[0-9A-F]{40}", value) else None

    def _verify_update_signature(self, current_exe, staged_exe):
        """Seperti kunci tanda tangan APK: bila EXE terpasang bertanda tangan, update harus ditandatangani
        sertifikat yang sama. EXE lama yang belum bertanda tangan tetap bisa diperbarui (masa transisi)."""
        current = self._authenticode_thumbprint(current_exe)
        if not current:
            return True, ""
        staged = self._authenticode_thumbprint(staged_exe)
        if staged == current:
            return True, ""
        reason = "tidak bertanda tangan" if not staged else "ditandatangani sertifikat yang berbeda"
        return False, ("Tanda tangan digital update tidak cocok (" + reason + "). "
                       "Pembaruan dibatalkan demi keamanan dan aplikasi tidak diubah.")

    @staticmethod
    def _dir_is_writable(directory):
        """True bila pengguna saat ini bisa membuat (dan menghapus) berkas di folder ini."""
        try:
            probe = Path(directory) / f".ira_write_test_{os.getpid()}.tmp"
            probe.write_bytes(b"ok")
            probe.unlink()
            return True
        except OSError:
            return False

    def _can_replace_exe(self, exe_path):
        """False bila mengganti EXE ini butuh hak administrator (folder/berkas tidak bisa ditulis)."""
        exe_path = Path(exe_path)
        return self._dir_is_writable(exe_path.parent) and os.access(str(exe_path), os.W_OK)

    @staticmethod
    def _write_update_batch(stage_dir, temp_exe, current_exe, elevated):
        """Tulis skrip .bat yang menunggu aplikasi tertutup, mengganti EXE, lalu membukanya lagi.

        Harus memakai baris baru CRLF asli (bukan teks literal backslash-r-backslash-n). Bila penggantian gagal setelah
        beberapa kali mencoba, EXE lama dibuka kembali agar pengguna tidak kehilangan aplikasinya.
        Pada mode administrator, aplikasi dibuka lewat explorer.exe supaya berjalan sebagai pengguna biasa
        (bukan ikut ber-hak admin).
        """
        relaunch = f'explorer.exe "{current_exe}"' if elevated else f'start "" "{current_exe}"'
        batch_path = Path(stage_dir) / (Path(current_exe).stem + "_update.bat")
        lines = [
            "@echo off",
            "set TRIES=0",
            ":retry",
            "ping 127.0.0.1 -n 3 >nul",
            f'move /y "{temp_exe}" "{current_exe}" >nul 2>&1',
            "if not errorlevel 1 goto launch",
            "set /a TRIES+=1",
            "if %TRIES% lss 20 goto retry",
            f'del "{temp_exe}" >nul 2>&1',
            ":launch",
            "set PYINSTALLER_RESET_ENVIRONMENT=1",
            "set _MEIPASS2=",
            relaunch,
            'del "%~f0"',
        ]
        batch_path.write_text("\r\n".join(lines) + "\r\n", encoding="utf-8")
        return batch_path

    @staticmethod
    def _start_update_batch(batch_path, stage_dir, elevated):
        """Jalankan skrip pemasang. Melempar RuntimeError bila izin administrator ditolak."""
        import subprocess
        if elevated:
            import ctypes
            shell = ctypes.windll.shell32
            shell.ShellExecuteW.restype = ctypes.c_void_p
            result = shell.ShellExecuteW(None, "runas", "cmd.exe", f'/c ""{batch_path}""', str(stage_dir), 0)
            code = int(result or 0)
            if code <= 32:
                raise RuntimeError(
                    f"Izin administrator ditolak atau tidak tersedia (kode {code}). "
                    "Update dibatalkan dan aplikasi tidak diubah."
                )
            return
        # Jangan bocorkan variabel folder sementara PyInstaller ke aplikasi yang dibuka ulang.
        child_env = {k: v for k, v in os.environ.items() if not k.startswith(("_MEI", "_PYI"))}
        child_env["PYINSTALLER_RESET_ENVIRONMENT"] = "1"
        subprocess.Popen(
            ["cmd.exe", "/c", str(batch_path)],
            cwd=str(stage_dir),
            creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0),
            close_fds=True,
            env=child_env,
        )

    @staticmethod
    def _restart_after_update(script_path):
        try:
            subprocess.Popen([sys.executable, script_path], cwd=str(Path(script_path).parent))
            os._exit(0)
        except Exception as e:
            print(f"[UPDATE RESTART ERROR] {e}")

    def open_url(self, url):
        from urllib.parse import urlparse
        import webbrowser
        parsed = urlparse(str(url))
        if parsed.scheme not in {"https"} or parsed.netloc not in {"github.com", "www.github.com"}:
            return {"success": False, "error": "URL eksternal tidak diizinkan."}
        webbrowser.open(url)
        return {"success": True}

    # --- Speed test bergaya Ookla (lihat SpeedTestEngine) -----------------------------------------
    def start_speed_test(self):
        return self._speed_engine.start()

    def get_speed_test_status(self):
        return self._speed_engine.status()

    def cancel_speed_test(self):
        return self._speed_engine.cancel()


if __name__ == '__main__':
    if "--self-test-crypto" in sys.argv:
        try:
            import cryptography
            from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PrivateKey
            probe = Ed25519PrivateKey.generate()
            payload = b"IRA-ZTE-TKT-PORTABLE-CRYPTO-SMOKE-TEST"
            signature = probe.sign(payload)
            probe.public_key().verify(signature, payload)
            result = {"success": True, "cryptography_version": cryptography.__version__,
                      "algorithm": "Ed25519", "signature_round_trip": True}
            # PyInstaller --windowed sets sys.stdout to None; never let reporting fail the crypto test.
            if sys.stdout is not None:
                print(json.dumps(result, ensure_ascii=False))
            _write_startup_log("crypto_runtime_self_test_succeeded", json.dumps(result, ensure_ascii=False))
            raise SystemExit(0)
        except SystemExit:
            raise
        except BaseException:
            _write_startup_log("crypto_runtime_self_test_failed", traceback.format_exc())
            raise SystemExit(1)
    if "--auto-backup" in sys.argv:
        try:
            _write_startup_log("auto_backup_entry", f"frozen={bool(getattr(sys, 'frozen', False))}; executable={sys.executable}")
            manager = TktBackupManager(_user_config_dir(), app_version=APP_VERSION)
            result = manager.run_auto_backup()
            _write_startup_log("auto_backup_result", json.dumps(result, ensure_ascii=False))
            raise SystemExit(0 if result.get("success") else 1)
        except SystemExit:
            raise
        except BaseException:
            _write_startup_log("auto_backup_fatal", traceback.format_exc())
            raise SystemExit(1)
    try:
        _write_startup_log('python_entry', f'frozen={bool(getattr(sys, "frozen", False))}; executable={sys.executable}')
        api = Api()
        _write_startup_log('api_initialized', 'Backend API berhasil dibuat.')
        window = webview.create_window(
            'IRA ZTE MC8501 5G LIVE SIGNAL CHARTS',
            html=HTML_CONTENT,
            js_api=api,
            width=1100,
            height=800,
            resizable=True
        )
        _write_startup_log('webview_window_created', 'Window WebView berhasil dibuat.')
        webview.start()
        _write_startup_log('webview_stopped', 'Event loop WebView berhenti normal.')
    except BaseException:
        _write_startup_log('fatal_startup_error', traceback.format_exc())
        raise
