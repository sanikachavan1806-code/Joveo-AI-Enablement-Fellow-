"""Vercel Python serverless entrypoint for the Market Scout web app."""
import json
import os
import sys
from http.server import BaseHTTPRequestHandler
from urllib.parse import urlparse

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
if ROOT not in sys.path:
    sys.path.insert(0, ROOT)

from src.resume_builder import SAMPLE_RESUME, enhance_resume_with_jd, scan_resume_against_jd
from src.ui_data import (
    HOME_METRICS,
    HOW_IT_WORKS,
    SAMPLE_CITY_BATTLE,
    SAMPLE_HIRING_FUNNEL,
    SAMPLE_MONTHLY_ADS,
    SAMPLE_REVIEWS,
    SAMPLE_SALARY_VALUES_INR,
    analyze_job_ad,
    ask_scout_answer,
    build_boolean_query,
    load_sample_result,
    make_synthetic_sample_result,
    salary_what_if,
)


def _get_brief_payload(name: str = "clear_data_analyst_bangalore") -> dict:
    res = load_sample_result(name)
    if res:
        return res
    return make_synthetic_sample_result("Data Analyst, Bangalore", "Competitive")


HTML_PAGE = r"""<!DOCTYPE html>
<html lang="en">
<head>
<meta charset="UTF-8" />
<meta name="viewport" content="width=device-width, initial-scale=1.0" />
<title>Market Scout — Talent Market Scout Agent</title>
<style>
:root {
  --ground: #F4F6FD; --surface: #FFFFFF; --surface-alt: #EEF1FB; --border: #D8DFF2;
  --ink: #172046; --muted: #525C82; --action: #3340C4; --action-ink: #FFFFFF;
  --waiting-bg: #FFE7B0; --waiting-ink: #5A3E00;
  --high: #0B6B4B; --high-bg: #DFF5EC;
  --medium: #8A5200; --medium-bg: #FFF1D6;
  --low: #A52A2A; --low-bg: #FDE4E4;
}
body.dark {
  --ground: #0E1328; --surface: #161D3B; --surface-alt: #1E274D; --border: #2C3768;
  --ink: #EDF0FF; --muted: #A6B0D8; --action: #A9B2FF; --action-ink: #0E1328;
  --waiting-bg: #4A3608; --waiting-ink: #FFE7B0;
  --high: #6FD3AC; --high-bg: #113A2D;
  --medium: #F2BC66; --medium-bg: #3D2B0D;
  --low: #FF9C94; --low-bg: #471D1D;
}
* { box-sizing: border-box; }
body {
  margin: 0; font-family: -apple-system, BlinkMacSystemFont, "Segoe UI", system-ui, sans-serif;
  background: var(--ground); color: var(--ink); line-height: 1.5;
}
.wrap { max-width: 1200px; margin: 0 auto; padding: 18px 20px 60px; }
.topbar {
  display: flex; justify-content: space-between; align-items: center; flex-wrap: wrap; gap: 10px;
  background: var(--surface); border: 1px solid var(--border); border-radius: 14px; padding: 10px 16px; margin-bottom: 12px;
}
.brand { font-weight: 800; font-size: 1.15rem; display: flex; align-items: center; gap: 8px; }
.badge { background: var(--waiting-bg); color: var(--waiting-ink); font-size: 0.75rem; font-weight: 700; padding: 3px 10px; border-radius: 999px; }
.nav { display: flex; gap: 8px; flex-wrap: wrap; margin-bottom: 18px; }
.nav button {
  background: var(--surface); color: var(--ink); border: 1px solid var(--border); border-radius: 10px;
  padding: 8px 13px; font-weight: 600; font-size: 0.86rem; cursor: pointer; white-space: nowrap;
}
.nav button.active, .btn-primary {
  background: var(--action) !important; color: var(--action-ink) !important; border-color: var(--action) !important;
}
.btn {
  background: var(--surface); color: var(--ink); border: 1px solid var(--border); border-radius: 10px;
  padding: 9px 14px; font-weight: 600; font-size: 0.88rem; cursor: pointer; text-decoration: none; display: inline-flex; align-items: center; gap: 6px;
}
.hero {
  background: var(--surface); border: 1px solid var(--border); border-left: 6px solid var(--action);
  border-radius: 16px; padding: 24px 28px; margin-bottom: 16px;
}
.hero h1 { margin: 6px 0; font-size: 1.9rem; }
.kicker { color: var(--action); font-weight: 700; font-size: 0.85rem; }
.muted { color: var(--muted); font-size: 0.88rem; }
.search-row { display: flex; gap: 10px; margin-bottom: 12px; flex-wrap: wrap; }
input[type=text], textarea, select {
  width: 100%; padding: 10px 12px; border-radius: 10px; border: 1px solid var(--border);
  background: var(--surface); color: var(--ink); font-size: 0.94rem; font-family: inherit;
}
.grid-4 { display: grid; grid-template-columns: repeat(4, minmax(0, 1fr)); gap: 14px; margin-bottom: 16px; }
.grid-3 { display: grid; grid-template-columns: repeat(3, minmax(0, 1fr)); gap: 14px; margin-bottom: 16px; }
.grid-2 { display: grid; grid-template-columns: repeat(2, minmax(0, 1fr)); gap: 14px; margin-bottom: 16px; }
@media (max-width: 900px) { .grid-4, .grid-3 { grid-template-columns: repeat(2, 1fr); } }
@media (max-width: 600px) { .grid-4, .grid-3, .grid-2 { grid-template-columns: 1fr; } }
.card {
  background: var(--surface); border: 1px solid var(--border); border-radius: 14px; padding: 16px 18px;
  display: flex; flex-direction: column; justify-content: space-between;
}
.card .lbl { color: var(--muted); font-size: 0.75rem; font-weight: 700; text-transform: uppercase; letter-spacing: 0.05em; }
.card .val { font-size: 1.6rem; font-weight: 800; margin: 6px 0; }
.pill { display: inline-block; padding: 3px 10px; border-radius: 999px; font-size: 0.76rem; font-weight: 700; }
.pill.high, .pill.favourable { background: var(--high-bg); color: var(--high); }
.pill.medium, .pill.competitive { background: var(--medium-bg); color: var(--medium); }
.pill.low, .pill.hardtofill { background: var(--low-bg); color: var(--low); }
.waiting { background: var(--waiting-bg); color: var(--waiting-ink); padding: 12px 16px; border-radius: 12px; font-weight: 700; margin-bottom: 14px; }
.bar-bg { background: var(--surface-alt); height: 9px; border-radius: 999px; overflow: hidden; margin: 4px 0 10px; }
.bar-fill { background: var(--action); height: 100%; border-radius: 999px; }
.job-row {
  background: var(--surface); border: 1px solid var(--border); border-radius: 12px; padding: 14px 16px; margin-bottom: 10px;
}
.job-top { display: flex; justify-content: space-between; align-items: center; gap: 10px; flex-wrap: wrap; }
pre.code {
  background: var(--surface-alt); border: 1px solid var(--border); border-radius: 10px; padding: 12px;
  white-space: pre-wrap; font-size: 0.85rem; overflow-x: auto;
}
.hidden { display: none; }
</style>
</head>
<body>
<div class="wrap">
  <div class="topbar">
    <div class="brand">🧭 Market Scout <span id="modeBadge" class="badge">Sample data</span></div>
    <div style="display:flex;gap:8px;align-items:center;">
      <span class="muted" id="activeRoleTag">Data Analyst, Bangalore</span>
      <button class="btn" onclick="toggleTheme()">🌓 Theme</button>
    </div>
  </div>

  <div class="nav" id="navBar">
    <button class="active" onclick="showTab('home', this)">🏠 Home</button>
    <button onclick="showTab('assistant', this)">🤖 Assistant</button>
    <button onclick="showTab('jobs', this)">💼 Jobs</button>
    <button onclick="showTab('brief', this)">📊 Brief</button>
    <button onclick="showTab('insights', this)">📈 Insights</button>
    <button onclick="showTab('labs', this)">✨ Labs</button>
    <button onclick="showTab('resume', this)">📄 Resume</button>
    <button onclick="showTab('history', this)">🕓 History</button>
  </div>

  <!-- HOME -->
  <section id="tab-home">
    <div class="hero">
      <div class="kicker">✨ Hiring intelligence with proof</div>
      <h1>Know the market before you post the job</h1>
      <p class="muted">See pay, skills and demand, linked to real job ads.</p>
    </div>
    <div class="search-row">
      <input id="homeQuery" type="text" style="flex:1;min-width:240px" placeholder="e.g. Data Analyst, Bangalore or Engineer, Texas" value="Data Analyst, Bangalore" />
      <button class="btn btn-primary" onclick="runScout()">Scout market 🚀</button>
    </div>
    <div style="display:flex;gap:8px;align-items:center;flex-wrap:wrap;margin-bottom:18px;">
      <b>Try:</b>
      <button class="btn" onclick="quickTry('Data Analyst, Bangalore')">Data Analyst, Bangalore</button>
      <button class="btn" onclick="quickTry('Engineer, Texas')">Engineer, Texas (Clarify Pause)</button>
    </div>
    <div class="grid-4" id="homeKpis"></div>
    <h3>How it works</h3>
    <div class="grid-4" id="howItWorks"></div>
    <h3>💬 What users could say</h3>
    <div class="grid-3" id="homeReviews"></div>
  </section>

  <!-- ASSISTANT -->
  <section id="tab-assistant" class="hidden">
    <h2>🤖 Scout assistant</h2>
    <div id="clarifyBox" class="hidden">
      <div class="waiting">⏸️ Waiting for you</div>
      <div class="card" style="margin-bottom:16px;">
        <h3 style="margin-top:0">👋 You asked for “Engineer, Texas”. Which kind of engineer?</h3>
        <div style="display:flex;gap:8px;flex-wrap:wrap;margin-bottom:12px;">
          <button class="btn btn-primary" onclick="resumeClarify('Software Engineer, Texas')">💻 Software</button>
          <button class="btn" onclick="resumeClarify('Civil Engineer, Texas')">🏗️ Civil</button>
          <button class="btn" onclick="resumeClarify('Mechanical Engineer, Texas')">🔧 Mechanical</button>
        </div>
        <div class="search-row">
          <input id="customClarify" type="text" style="flex:1" placeholder="Or type a custom answer..." />
          <button class="btn btn-primary" onclick="resumeClarify(document.getElementById('customClarify').value || 'Software Engineer, Texas')">Continue</button>
        </div>
      </div>
    </div>
    <div class="card">
      <h3 style="margin-top:0">💬 Ask Scout about the active brief</h3>
      <div class="search-row">
        <input id="askInput" type="text" style="flex:1" placeholder="Ask about salary band, top skills, outlook, or evidence..." />
        <button class="btn btn-primary" onclick="askScout()">Ask Scout</button>
      </div>
      <div id="askAnswer" class="muted"></div>
    </div>
  </section>

  <!-- JOBS -->
  <section id="tab-jobs" class="hidden">
    <h2>💼 Job postings behind the brief</h2>
    <div class="search-row">
      <input id="jobSearch" type="text" style="flex:1" placeholder="Search title or company..." oninput="renderJobs()" />
    </div>
    <div id="jobsList"></div>
  </section>

  <!-- BRIEF -->
  <section id="tab-brief" class="hidden">
    <h2 id="briefTitle">Data Analyst, Bangalore</h2>
    <div id="briefOutlook" class="card" style="border-left:6px solid var(--medium);margin-bottom:14px;"></div>
    <div class="grid-3" id="briefCards"></div>
    <div class="card" id="briefRec" style="margin-bottom:14px;"></div>
    <div style="display:flex;gap:10px;flex-wrap:wrap;">
      <button class="btn btn-primary" onclick="showTab('jobs')">🔗 See evidence</button>
      <button class="btn" onclick="downloadBrief('json')">⬇️ Export JSON</button>
      <button class="btn" onclick="downloadBrief('md')">⬇️ Export Markdown</button>
    </div>
  </section>

  <!-- INSIGHTS -->
  <section id="tab-insights" class="hidden">
    <h2>📈 Insights</h2>
    <div class="grid-3" id="insightsMetrics"></div>
    <div class="grid-2" id="insightsCharts"></div>
  </section>

  <!-- LABS -->
  <section id="tab-labs" class="hidden">
    <h2>✨ Labs: tools that set us apart</h2>
    <div class="grid-2">
      <div class="card">
        <h3 style="margin-top:0">🩺 Job ad health check</h3>
        <textarea id="adCheckInput" rows="4" placeholder="Paste a job ad here..."></textarea>
        <div style="margin-top:8px;display:flex;gap:8px;">
          <button class="btn btn-primary" onclick="runAdCheck()">Check ad</button>
          <button class="btn" onclick="loadSampleAd()">Load sample</button>
        </div>
        <div id="adCheckOut" style="margin-top:10px;" class="muted"></div>
      </div>
      <div class="card">
        <h3 style="margin-top:0">🎛️ Salary what-if &amp; 🔎 Boolean builder</h3>
        <label class="muted">Proposed annual offer: <b id="whatIfLbl">₹8.0L</b></label>
        <input type="range" min="4" max="15" step="0.5" value="8" oninput="updateWhatIf(this.value)" />
        <div id="whatIfOut" style="margin:8px 0 14px;"></div>
        <div class="lbl">Boolean search string</div>
        <pre class="code" id="booleanOut"></pre>
      </div>
    </div>
  </section>

  <!-- RESUME -->
  <section id="tab-resume" class="hidden">
    <h2>📄 Resume Builder &amp; JD Scanner (Rexume Mode)</h2>
    <div id="tailorBanner" class="waiting hidden"></div>
    <div class="grid-2">
      <div class="card">
        <h3 style="margin-top:0">1. Your Resume</h3>
        <input type="file" id="resumeFile" accept=".txt,.md" onchange="loadResumeFile(event)" style="margin-bottom:8px;" />
        <textarea id="resumeText" rows="10"></textarea>
      </div>
      <div class="card">
        <h3 style="margin-top:0">2. Target Job Description</h3>
        <input id="targetRoleInput" type="text" value="Data Analyst" style="margin-bottom:8px;" />
        <textarea id="jdText" rows="8"></textarea>
      </div>
    </div>
    <div style="margin-bottom:14px;">
      <button class="btn btn-primary" onclick="scanAndEnhanceResume()">✨ Scan JD, Add Missing Skills &amp; Build Resume</button>
    </div>
    <div class="grid-4" id="resumeMetrics"></div>
    <div class="card">
      <h3 style="margin-top:0">Tailored Resume Preview</h3>
      <pre class="code" id="tailoredOut"></pre>
      <div style="display:flex;gap:10px;flex-wrap:wrap;margin-top:10px;">
        <button class="btn btn-primary" onclick="downloadTailored('md')">⬇️ Download (.md)</button>
        <button class="btn" onclick="downloadTailored('txt')">⬇️ Download (.txt)</button>
        <a id="applyNowLink" class="btn hidden" target="_blank" rel="noopener">🚀 Apply Now on Posting ↗</a>
      </div>
    </div>
  </section>

  <!-- HISTORY -->
  <section id="tab-history" class="hidden">
    <h2>🕓 Past briefs</h2>
    <div class="card" style="margin-bottom:10px;">
      <div class="job-top">
        <div><b>📊 Data Analyst, Bangalore</b> · <span class="pill competitive">Competitive</span></div>
        <button class="btn btn-primary" onclick="loadSample('clear_data_analyst_bangalore')">Open brief</button>
      </div>
    </div>
    <div class="card" style="margin-bottom:10px;">
      <div class="job-top">
        <div><b>💻 Software Engineer, Texas</b> · <span class="pill competitive">Competitive</span></div>
        <button class="btn btn-primary" onclick="loadSample('ambiguous_engineer_texas')">Open brief</button>
      </div>
    </div>
  </section>
</div>

<script>
let STATE = null;
let TAILOR_JOB = null;

async function init() {
  const r = await fetch('/api/sample?name=clear_data_analyst_bangalore');
  STATE = await r.json();
  document.getElementById('resumeText').value = STATE.sample_resume || '';
  syncResumeJdFromBrief();
  renderAll();
  scanAndEnhanceResume();
}

function toggleTheme() { document.body.classList.toggle('dark'); }

function showTab(name, btn) {
  document.querySelectorAll('section[id^="tab-"]').forEach(s => s.classList.add('hidden'));
  document.getElementById('tab-' + name).classList.remove('hidden');
  document.querySelectorAll('#navBar button').forEach(b => b.classList.remove('active'));
  if (btn) btn.classList.add('active');
}

function quickTry(q) {
  document.getElementById('homeQuery').value = q;
  runScout();
}

async function runScout() {
  const q = document.getElementById('homeQuery').value.trim();
  if (!q) return;
  if (q.toLowerCase() === 'engineer, texas') {
    document.getElementById('clarifyBox').classList.remove('hidden');
    showTab('assistant', document.querySelectorAll('#navBar button')[1]);
    return;
  }
  const sampleName = q.toLowerCase().includes('engineer') ? 'ambiguous_engineer_texas' : 'clear_data_analyst_bangalore';
  await loadSample(sampleName);
}

async function resumeClarify(choice) {
  document.getElementById('clarifyBox').classList.add('hidden');
  await loadSample('ambiguous_engineer_texas');
}

async function loadSample(name) {
  const r = await fetch('/api/sample?name=' + encodeURIComponent(name));
  STATE = await r.json();
  syncResumeJdFromBrief();
  renderAll();
  showTab('brief', document.querySelectorAll('#navBar button')[3]);
}

function renderAll() {
  if (!STATE) return;
  const b = STATE.brief;
  const n = b.run_notes || {};
  const rec = b.recommendations || {};
  const out = b.outlook || {};
  document.getElementById('activeRoleTag').textContent = b.role + ', ' + (b.location || b.country);

  document.getElementById('homeKpis').innerHTML = STATE.home_metrics.map(m =>
    `<div class="card"><div class="lbl">${m[1]}</div><div class="val">${m[0]}</div><div class="muted">${m[2]}</div></div>`
  ).join('');
  document.getElementById('howItWorks').innerHTML = STATE.how_it_works.map(h =>
    `<div class="card"><div class="lbl">${h[0]}</div><div class="muted" style="margin-top:8px">${h[1]}</div></div>`
  ).join('');
  document.getElementById('homeReviews').innerHTML = STATE.reviews.map(r =>
    `<div class="card"><div class="lbl">${'⭐'.repeat(r.stars)}</div><div style="margin-top:8px"><b>${r.quote}</b><br><span class="muted">${r.author}</span></div></div>`
  ).join('');

  document.getElementById('briefTitle').textContent = b.role + ', ' + (b.location || b.country);
  document.getElementById('briefOutlook').innerHTML = `<div style="font-size:1.2rem;font-weight:800">⚡ ${out.label || 'Competitive'}</div><div class="muted">${out.reason || ''}</div>`;
  const band = rec.salary_band;
  const bandTxt = band ? `${band.currency} ${Math.round(band.p25).toLocaleString()} – ${Math.round(band.p75).toLocaleString()}` : 'Not enough data';
  const ranked = (STATE.stats.skills && STATE.stats.skills.ranked) || [];
  const analysed = Math.max((STATE.stats.skills && STATE.stats.skills.analysed) || 1, 1);
  const bars = ranked.slice(0, 4).map(([sk, cnt]) => {
    const pct = Math.min(100, Math.round(100 * cnt / analysed));
    return `<div style="display:flex;justify-content:space-between;font-size:.85rem;font-weight:600"><span>${sk}</span><span>${pct}%</span></div><div class="bar-bg"><div class="bar-fill" style="width:${pct}%"></div></div>`;
  }).join('');
  document.getElementById('briefCards').innerHTML =
    `<div class="card"><div class="lbl">📦 Demand</div><div class="val">${n.postings_relevant || 0}</div><span class="pill high">High confidence</span></div>` +
    `<div class="card"><div class="lbl">💰 Stated salary / year</div><div class="val" style="font-size:1.2rem">${bandTxt}</div><span class="pill medium">Medium confidence</span></div>` +
    `<div class="card"><div class="lbl">🛠️ Top skills</div><div style="margin-top:8px">${bars}</div></div>`;
  document.getElementById('briefRec').innerHTML =
    `<div class="lbl">✅ Recommendation</div><div style="margin-top:6px"><b>Title:</b> ${rec.suggested_title || b.role} · <b>Lead with:</b> ${(rec.top_skills || []).join(', ')}</div><pre class="code">${rec.job_ad_opening || ''}</pre>`;

  document.getElementById('insightsMetrics').innerHTML =
    `<div class="card"><div class="lbl">Relevant openings</div><div class="val">${n.postings_relevant || 167}</div></div>` +
    `<div class="card"><div class="lbl">Employers hiring</div><div class="val">${(STATE.stats.demand && STATE.stats.demand.distinct_employers) || 58}</div></div>` +
    `<div class="card"><div class="lbl">Median ad age</div><div class="val">${(STATE.stats.demand && STATE.stats.demand.median_age_days) || 4} days</div></div>`;
  document.getElementById('insightsCharts').innerHTML =
    `<div class="card"><div class="lbl">📈 Job ads per month</div><div style="margin-top:10px">${STATE.monthly_ads.map(m => `<div style="display:flex;justify-content:space-between"><span>${m.Month}</span><b>${m.Postings}</b></div>`).join('')}</div></div>` +
    `<div class="card"><div class="lbl">🎯 Sample hiring funnel</div><div style="margin-top:10px">${STATE.funnel.map(f => `<div style="display:flex;justify-content:space-between"><span>${f.Stage}</span><b>${f.Count}</b></div>`).join('')}</div></div>`;

  document.getElementById('booleanOut').textContent = `"${b.role}" AND (${(rec.top_skills || ['SQL']).slice(0,4).map(s => `"${s}"`).join(' OR ')})`;
  updateWhatIf(8);
  renderJobs();
}

function renderJobs() {
  if (!STATE) return;
  const ev = STATE.brief.evidence || {};
  const q = (document.getElementById('jobSearch').value || '').toLowerCase();
  const entries = Object.entries(ev).filter(([, v]) =>
    !q || (v.title || '').toLowerCase().includes(q) || (v.company || '').toLowerCase().includes(q)
  );
  document.getElementById('jobsList').innerHTML = entries.map(([id, v]) => `
    <div class="job-row">
      <div class="job-top">
        <div><b>💼 ${v.title}</b><br><span class="muted">${v.company} · ${STATE.brief.location || 'Remote'}</span></div>
        <div style="display:flex;gap:8px;flex-wrap:wrap;">
          <button class="btn btn-primary" onclick='tailorForJob(${JSON.stringify({id, title: v.title, company: v.company, url: v.url})})'>✨ Tailor Resume &amp; Apply</button>
          <a class="btn" href="${v.url}" target="_blank" rel="noopener">Open job posting ↗</a>
        </div>
      </div>
    </div>
  `).join('');
}

function tailorForJob(job) {
  TAILOR_JOB = job;
  const skills = (STATE.brief.recommendations && STATE.brief.recommendations.top_skills) || ['SQL', 'Power BI'];
  document.getElementById('targetRoleInput').value = job.title;
  document.getElementById('jdText').value = `Role: ${job.title}\nCompany: ${job.company}\nRequired skills: ${skills.join(', ')}`;
  const banner = document.getElementById('tailorBanner');
  banner.textContent = `🎯 Tailoring resume for ${job.title} at ${job.company}`;
  banner.classList.remove('hidden');
  const applyLink = document.getElementById('applyNowLink');
  applyLink.href = job.url;
  applyLink.classList.remove('hidden');
  showTab('resume', document.querySelectorAll('#navBar button')[6]);
  scanAndEnhanceResume();
}

function syncResumeJdFromBrief() {
  if (!STATE) return;
  const b = STATE.brief;
  const rec = b.recommendations || {};
  document.getElementById('targetRoleInput').value = rec.suggested_title || b.role;
  document.getElementById('jdText').value = `Role: ${b.role}\n${rec.job_ad_opening || b.summary || ''}\nRequired skills: ${(rec.top_skills || []).join(', ')}`;
}

async function scanAndEnhanceResume() {
  const res = await fetch('/api/resume_scan', {
    method: 'POST',
    headers: {'Content-Type': 'application/json'},
    body: JSON.stringify({
      resume_text: document.getElementById('resumeText').value,
      jd_text: document.getElementById('jdText').value,
      target_role: document.getElementById('targetRoleInput').value,
      extra_skills: (STATE && STATE.brief.recommendations && STATE.brief.recommendations.top_skills) || []
    })
  });
  const data = await res.json();
  document.getElementById('resumeMetrics').innerHTML =
    `<div class="card"><div class="lbl">ATS Match (Before)</div><div class="val">${data.before.ats_score}%</div></div>` +
    `<div class="card"><div class="lbl">ATS Match (After)</div><div class="val" style="color:var(--high)">${data.after.ats_score}%</div></div>` +
    `<div class="card"><div class="lbl">Matched Skills</div><div class="muted">${data.before.matched_skills.join(', ') || 'None'}</div></div>` +
    `<div class="card"><div class="lbl">Added JD Skills</div><div class="muted">${data.before.missing_skills.join(', ') || 'All matched!'}</div></div>`;
  document.getElementById('tailoredOut').textContent = data.tailored;
}

function loadResumeFile(e) {
  const file = e.target.files[0];
  if (!file) return;
  const reader = new FileReader();
  reader.onload = ev => { document.getElementById('resumeText').value = ev.target.result; scanAndEnhanceResume(); };
  reader.readAsText(file);
}

function downloadTailored(ext) {
  const txt = document.getElementById('tailoredOut').textContent || '';
  const a = document.createElement('a');
  a.href = URL.createObjectURL(new Blob([txt], {type: 'text/plain'}));
  a.download = 'tailored_resume.' + ext;
  a.click();
}

function downloadBrief(ext) {
  if (!STATE) return;
  const content = ext === 'json' ? JSON.stringify(STATE.brief, null, 2) : STATE.brief_md;
  const a = document.createElement('a');
  a.href = URL.createObjectURL(new Blob([content], {type: 'text/plain'}));
  a.download = 'brief.' + ext;
  a.click();
}

function loadSampleAd() {
  document.getElementById('adCheckInput').value = 'Hiring a Data Analyst skilled in SQL and Power BI. Compensation ₹8L–₹10L per year.';
  runAdCheck();
}

async function runAdCheck() {
  const res = await fetch('/api/ad_check', {
    method: 'POST', headers: {'Content-Type': 'application/json'},
    body: JSON.stringify({ad_text: document.getElementById('adCheckInput').value, skills: (STATE.brief.recommendations && STATE.brief.recommendations.top_skills) || []})
  });
  const d = await res.json();
  document.getElementById('adCheckOut').innerHTML = `<b>Score: ${d.score}/100</b> · Matched: ${d.matched.join(', ') || 'None'}<br>${d.notes.join(' ')}`;
}

function updateWhatIf(lakhs) {
  document.getElementById('whatIfLbl').textContent = `₹${lakhs}L`;
  const vals = (STATE && STATE.salary_values) || [];
  const beaten = vals.filter(v => Number(lakhs) * 100000 >= v).length;
  document.getElementById('whatIfOut').innerHTML = `<b>At or above ${beaten} of ${vals.length} sample salaries</b>`;
}

async function askScout() {
  const q = document.getElementById('askInput').value;
  const res = await fetch('/api/ask', {
    method: 'POST', headers: {'Content-Type': 'application/json'},
    body: JSON.stringify({question: q, brief_name: STATE.brief.role.toLowerCase().includes('engineer') ? 'ambiguous_engineer_texas' : 'clear_data_analyst_bangalore'})
  });
  const d = await res.json();
  document.getElementById('askAnswer').innerHTML = `<p><b>Scout:</b> ${d.answer}</p>`;
}

init();
</script>
</body>
</html>
"""


class handler(BaseHTTPRequestHandler):
    def _send_json(self, data: dict, status: int = 200) -> None:
        body = json.dumps(data).encode("utf-8")
        self.send_response(status)
        self.send_header("Content-Type", "application/json; charset=utf-8")
        self.send_header("Content-Length", str(len(body)))
        self.end_headers()
        self.wfile.write(body)

    def do_GET(self) -> None:
        parsed = urlparse(self.path)
        if parsed.path == "/api/sample":
            name = "clear_data_analyst_bangalore"
            if "ambiguous_engineer_texas" in (parsed.query or ""):
                name = "ambiguous_engineer_texas"
            res = _get_brief_payload(name)
            self._send_json({
                "brief": res["brief"],
                "brief_md": res["brief_md"],
                "stats": res["stats"],
                "home_metrics": HOME_METRICS,
                "how_it_works": HOW_IT_WORKS,
                "reviews": SAMPLE_REVIEWS,
                "monthly_ads": SAMPLE_MONTHLY_ADS,
                "funnel": SAMPLE_HIRING_FUNNEL,
                "city_battle": SAMPLE_CITY_BATTLE,
                "salary_values": SAMPLE_SALARY_VALUES_INR,
                "sample_resume": SAMPLE_RESUME,
            })
            return

        body = HTML_PAGE.encode("utf-8")
        self.send_response(200)
        self.send_header("Content-Type", "text/html; charset=utf-8")
        self.send_header("Content-Length", str(len(body)))
        self.end_headers()
        self.wfile.write(body)

    def do_POST(self) -> None:
        length = int(self.headers.get("Content-Length", "0"))
        raw = self.rfile.read(length) if length > 0 else b"{}"
        payload = json.loads(raw.decode("utf-8") or "{}")
        parsed = urlparse(self.path)

        if parsed.path == "/api/resume_scan":
            resume_text = payload.get("resume_text", "")
            jd_text = payload.get("jd_text", "")
            target_role = payload.get("target_role", "Data Analyst")
            extra_skills = payload.get("extra_skills", [])
            before = scan_resume_against_jd(resume_text, jd_text, extra_skills)
            tailored = enhance_resume_with_jd(resume_text, target_role, before["missing_skills"])
            after = scan_resume_against_jd(tailored, jd_text, extra_skills)
            self._send_json({"before": before, "after": after, "tailored": tailored})
            return

        if parsed.path == "/api/ad_check":
            res = analyze_job_ad(payload.get("ad_text", ""), payload.get("skills", []))
            self._send_json(res)
            return

        if parsed.path == "/api/ask":
            res = _get_brief_payload(payload.get("brief_name", "clear_data_analyst_bangalore"))
            ans = ask_scout_answer(payload.get("question", ""), res)
            self._send_json({"answer": ans})
            return

        self._send_json({"error": "Not found"}, status=404)
