"""Light and dark theme tokens and CSS matching the UI Design Flow."""

LIGHT_TOKENS = {
    "ground": "#F4F6FD",
    "surface": "#FFFFFF",
    "surface_alt": "#EEF1FB",
    "border": "#D8DFF2",
    "ink": "#172046",
    "muted": "#525C82",
    "action": "#3340C4",
    "action_hover": "#2733A8",
    "action_ink": "#FFFFFF",
    "waiting_bg": "#FFE7B0",
    "waiting_ink": "#5A3E00",
    "high": "#0B6B4B",
    "high_bg": "#DFF5EC",
    "medium": "#8A5200",
    "medium_bg": "#FFF1D6",
    "low": "#A52A2A",
    "low_bg": "#FDE4E4",
}

DARK_TOKENS = {
    "ground": "#0E1328",
    "surface": "#161D3B",
    "surface_alt": "#1E274D",
    "border": "#2C3768",
    "ink": "#EDF0FF",
    "muted": "#A6B0D8",
    "action": "#A9B2FF",
    "action_hover": "#C2C9FF",
    "action_ink": "#0E1328",
    "waiting_bg": "#4A3608",
    "waiting_ink": "#FFE7B0",
    "high": "#6FD3AC",
    "high_bg": "#113A2D",
    "medium": "#F2BC66",
    "medium_bg": "#3D2B0D",
    "low": "#FF9C94",
    "low_bg": "#471D1D",
}


def build_css(dark: bool = False) -> str:
    t = DARK_TOKENS if dark else LIGHT_TOKENS
    return f"""
<style>
:root {{
  --ms-ground: {t['ground']};
  --ms-surface: {t['surface']};
  --ms-surface-alt: {t['surface_alt']};
  --ms-border: {t['border']};
  --ms-ink: {t['ink']};
  --ms-muted: {t['muted']};
  --ms-action: {t['action']};
  --ms-action-hover: {t['action_hover']};
  --ms-action-ink: {t['action_ink']};
  --ms-waiting-bg: {t['waiting_bg']};
  --ms-waiting-ink: {t['waiting_ink']};
  --ms-high: {t['high']};
  --ms-high-bg: {t['high_bg']};
  --ms-medium: {t['medium']};
  --ms-medium-bg: {t['medium_bg']};
  --ms-low: {t['low']};
  --ms-low-bg: {t['low_bg']};
}}

.stApp {{
  background-color: var(--ms-ground);
  color: var(--ms-ink);
}}

[data-testid="stHeader"] {{
  background-color: transparent;
}}

.block-container {{
  padding-top: 1rem;
  padding-bottom: 3rem;
  max-width: 1240px;
}}

h1, h2, h3, h4, p, li, label {{
  color: var(--ms-ink);
}}

/* Top bar */
.ms-topbar {{
  display: flex;
  align-items: center;
  justify-content: space-between;
  background: var(--ms-surface);
  border: 1px solid var(--ms-border);
  border-radius: 14px;
  padding: 10px 18px;
  margin-bottom: 10px;
}}

.ms-brand {{
  font-weight: 800;
  font-size: 1.15rem;
  color: var(--ms-ink);
  display: flex;
  align-items: center;
  gap: 10px;
}}

.ms-sample-badge {{
  display: inline-block;
  background: var(--ms-waiting-bg);
  color: var(--ms-waiting-ink);
  font-size: 0.75rem;
  font-weight: 700;
  padding: 3px 10px;
  border-radius: 999px;
}}

/* Hero */
.ms-hero {{
  background: var(--ms-surface);
  border: 1px solid var(--ms-border);
  border-left: 6px solid var(--ms-action);
  border-radius: 16px;
  padding: 24px 28px;
  margin-bottom: 16px;
}}

.ms-hero-kicker {{
  font-size: 0.85rem;
  font-weight: 700;
  color: var(--ms-action);
  letter-spacing: 0.03em;
  margin-bottom: 6px;
}}

.ms-hero h1 {{
  margin: 0 0 6px 0;
  font-size: 1.95rem;
  line-height: 1.2;
  color: var(--ms-ink);
}}

.ms-hero p {{
  margin: 0;
  color: var(--ms-muted);
  font-size: 1rem;
}}

/* Equal-height CSS grids */
.ms-grid-4 {{
  display: grid;
  grid-template-columns: repeat(4, minmax(0, 1fr));
  gap: 14px;
  align-items: stretch;
}}

.ms-grid-3 {{
  display: grid;
  grid-template-columns: repeat(3, minmax(0, 1fr));
  gap: 14px;
  align-items: stretch;
}}

.ms-grid-2 {{
  display: grid;
  grid-template-columns: repeat(2, minmax(0, 1fr));
  gap: 14px;
  align-items: stretch;
}}

@media (max-width: 900px) {{
  .ms-grid-4, .ms-grid-3 {{ grid-template-columns: repeat(2, minmax(0, 1fr)); }}
}}

@media (max-width: 600px) {{
  .ms-grid-4, .ms-grid-3, .ms-grid-2 {{ grid-template-columns: 1fr; }}
}}

/* Cards */
.ms-card {{
  background: var(--ms-surface);
  border: 1px solid var(--ms-border);
  border-radius: 14px;
  padding: 16px 18px;
  display: flex;
  flex-direction: column;
  justify-content: space-between;
  min-height: 108px;
  box-sizing: border-box;
}}

.ms-card .label {{
  color: var(--ms-muted);
  font-size: 0.76rem;
  text-transform: uppercase;
  letter-spacing: 0.05em;
  font-weight: 700;
}}

.ms-card .value {{
  font-size: 1.65rem;
  font-weight: 800;
  color: var(--ms-ink);
  line-height: 1.25;
  margin-top: 6px;
}}

.ms-card .sub {{
  color: var(--ms-muted);
  font-size: 0.85rem;
  margin-top: 6px;
  line-height: 1.4;
}}

/* Pills */
.ms-pill {{
  display: inline-block;
  padding: 3px 11px;
  border-radius: 999px;
  font-size: 0.76rem;
  font-weight: 700;
  white-space: nowrap;
}}

.ms-pill.high, .ms-pill.favourable {{
  background: var(--ms-high-bg);
  color: var(--ms-high);
}}

.ms-pill.medium, .ms-pill.competitive {{
  background: var(--ms-medium-bg);
  color: var(--ms-medium);
}}

.ms-pill.low, .ms-pill.hardtofill {{
  background: var(--ms-low-bg);
  color: var(--ms-low);
}}

.ms-pill.waiting {{
  background: var(--ms-waiting-bg);
  color: var(--ms-waiting-ink);
}}

.ms-waiting-box {{
  background: var(--ms-waiting-bg);
  color: var(--ms-waiting-ink);
  border-radius: 14px;
  padding: 14px 18px;
  font-weight: 700;
  margin-bottom: 14px;
}}

.ms-outlook {{
  background: var(--ms-surface);
  border: 1px solid var(--ms-border);
  border-radius: 16px;
  padding: 18px 22px;
  margin: 8px 0 16px 0;
}}

.ms-outlook.favourable {{ border-left: 6px solid var(--ms-high); }}
.ms-outlook.competitive {{ border-left: 6px solid var(--ms-medium); }}
.ms-outlook.hardtofill {{ border-left: 6px solid var(--ms-low); }}

/* Skill progress bars */
.ms-skill-row {{
  margin-bottom: 10px;
}}

.ms-skill-head {{
  display: flex;
  justify-content: space-between;
  font-size: 0.88rem;
  font-weight: 600;
  margin-bottom: 4px;
  color: var(--ms-ink);
}}

.ms-skill-bar-bg {{
  background: var(--ms-surface-alt);
  border-radius: 999px;
  height: 9px;
  overflow: hidden;
}}

.ms-skill-bar-fill {{
  background: var(--ms-action);
  height: 100%;
  border-radius: 999px;
}}

/* Salary range slider bar */
.ms-range-wrap {{
  margin: 14px 0 6px 0;
}}
.ms-range-track {{
  background: var(--ms-surface-alt);
  border-radius: 999px;
  height: 12px;
  position: relative;
}}
.ms-range-marker {{
  position: absolute;
  top: -4px;
  width: 6px;
  height: 20px;
  background: var(--ms-action);
  border-radius: 3px;
}}
.ms-range-labels {{
  display: flex;
  justify-content: space-between;
  font-size: 0.8rem;
  color: var(--ms-muted);
  margin-top: 6px;
}}

.ms-login-box {{
  max-width: 440px;
  margin: 2.5rem auto 1rem auto;
  background: var(--ms-surface);
  border: 1px solid var(--ms-border);
  border-radius: 18px;
  padding: 28px 30px;
}}

.ms-muted {{
  color: var(--ms-muted);
  font-size: 0.86rem;
}}

/* Button alignment & contrast fixes */
.stButton > button, .stDownloadButton > button, .stLinkButton > a {{
  border-radius: 10px !important;
  font-weight: 600 !important;
  min-height: 42px !important;
  height: 42px !important;
  padding: 0 12px !important;
  white-space: nowrap !important;
  display: flex !important;
  align-items: center !important;
  justify-content: center !important;
  font-size: 0.86rem !important;
  box-sizing: border-box !important;
}}

.stButton > button[kind="secondary"],
.stDownloadButton > button,
.stLinkButton > a {{
  background-color: var(--ms-surface) !important;
  color: var(--ms-ink) !important;
  border: 1px solid var(--ms-border) !important;
}}

.stButton > button[kind="secondary"]:hover {{
  border-color: var(--ms-action) !important;
  background-color: var(--ms-surface-alt) !important;
}}

.stButton > button[kind="primary"] {{
  background-color: var(--ms-action) !important;
  color: var(--ms-action-ink) !important;
  border: 1px solid var(--ms-action) !important;
}}

.stButton > button[kind="primary"] *,
.stButton > button[kind="primary"] p,
.stButton > button[kind="primary"] span,
.stButton > button[kind="primary"] div {{
  color: var(--ms-action-ink) !important;
}}

.stButton > button[kind="primary"]:hover {{
  background-color: var(--ms-action-hover) !important;
}}

/* Align text inputs with adjacent buttons */
div[data-testid="stTextInput"] input {{
  min-height: 42px !important;
  border-radius: 10px !important;
}}
</style>
"""
