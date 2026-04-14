"""
app.py
------
Main Streamlit entry point for the AI Cloud Agent.
Claude-inspired UI with resource memory, delete chat, and SVG icons.
"""

import streamlit as st
from dotenv import load_dotenv

from auth.session import init_session_state, set_session, clear_session, is_logged_in
from auth.register import register_user, username_exists, update_credentials
from auth.session import login_user
from db.chats import get_user_chats, get_chat_history, create_chat, update_chat, delete_chat

load_dotenv()

st.set_page_config(
    page_title="AI Cloud Agent",
    page_icon="☁️",
    layout="wide",
    initial_sidebar_state="collapsed"
)

init_session_state(st)

# ---------------------------------------------------------------------------
# Icon helper (Stable Emojis for Streamlit)
# ---------------------------------------------------------------------------
def icon(name: str, size: int = 18, color: str = None):
    # Emojis are the only bulletproof icons for Streamlit buttons/labels.
    # We use high-quality ones that match the Claude aesthetic.
    icons = {
        "plus": "➕",
        "trash": "🗑️",
        "message": "💬",
        "cloud": "☁️",
        "server": "🖥️",
        "database": "📂",
        "network": "🌐",
        "user": "👤",
        "log-out": "🚪",
        "logout": "🚪",
        "settings": "⚙️",
        "send": "➤",
        "docker": "🐋",
        "toggle": "🔘",
        "cpu": "📱",
        "search": "🔍",
        "clock": "🕒",
        "warning": "⚠️",
        "shield": "🛡️",
        "terminal": "💻"
    }
    icons["menu"] = "\u2630"
    return icons.get(name, "•")


def render_sidebar_toggle():
    st.markdown('<div class="app-topbar-spacer"></div>', unsafe_allow_html=True)
    top_cols = st.columns([0.14, 0.86])
    with top_cols[0]:
        if st.button("☰  Menu", key="app_sidebar_toggle_btn", use_container_width=True):
            st.session_state["sidebar_open"] = not st.session_state.get("sidebar_open", True)
            st.rerun()


def render_app_sidebar(username: str):
    st.markdown('<div class="custom-sidebar-shell">', unsafe_allow_html=True)
    st.markdown("""
    <div class="custom-sidebar-brand">
        <div class="brand-icon">AI</div>
        <div>
            <div class="brand-title">AI Cloud Agent</div>
            <div class="brand-subtitle">Chats and controls</div>
        </div>
    </div>
    """, unsafe_allow_html=True)

    if st.button("+  New chat", type="primary", use_container_width=True, key="side_new_chat_custom"):
        st.session_state["chat_history"] = []
        st.session_state["current_chat_id"] = None
        st.rerun()

    if st.button("⌕  Search", key="side_search_custom", use_container_width=True):
        st.toast("Search functionality coming soon!", icon=None)

    if st.button("≣  Customize", key="side_custom_custom", use_container_width=True):
        st.session_state["current_page"] = "settings"
        st.rerun()

    st.markdown('<div class="sidebar-section-label">Recents</div>', unsafe_allow_html=True)
    user_chats = get_user_chats(username)
    if not user_chats:
        st.markdown("<p style='color:#999;font-size:0.85rem;padding:0 8px;'>No recent chats</p>", unsafe_allow_html=True)
    else:
        for c in user_chats[:8]:
            title = c['title'][:32] + ("…" if len(c['title']) > 32 else "")
            chat_cols = st.columns([5, 1], gap="small")
            with chat_cols[0]:
                if st.button(title, key=f"rec_custom_{c['id']}", use_container_width=True):
                    st.session_state["current_chat_id"] = c['id']
                    st.session_state["chat_history"] = get_chat_history(c['id'])
                    st.rerun()
            with chat_cols[1]:
                if st.button("×", key=f"del_custom_{c['id']}", use_container_width=True, help="Delete chat"):
                    delete_chat(c["id"])
                    if st.session_state.get("current_chat_id") == c["id"]:
                        st.session_state["current_chat_id"] = None
                        st.session_state["chat_history"] = []
                    st.rerun()

    st.markdown('<div class="sidebar-section-label">Cloud Settings</div>', unsafe_allow_html=True)
    st.session_state["cost_estimate"] = st.toggle(
        "Cost Estimator",
        value=st.session_state.get("cost_estimate", False),
        key="t_cost_custom"
    )
    st.session_state["auto_teardown"] = st.toggle(
        "Auto-Teardown (24h)",
        value=st.session_state.get("auto_teardown", False),
        key="t_tear_custom"
    )

    st.markdown("<div style='height: 1rem;'></div>", unsafe_allow_html=True)
    profile_cols = st.columns([4, 1.2])
    with profile_cols[0]:
        if st.button(f"◉  {username}", key="p_link_custom", use_container_width=True):
            st.session_state["current_page"] = "settings"
            st.rerun()
    with profile_cols[1]:
        if st.button("↩", key="do_logout_custom", help="Log out", use_container_width=True):
            clear_session(st)
            st.rerun()

    st.markdown('</div>', unsafe_allow_html=True)


def render_agent_main(username: str):
    sidebar_open = st.session_state.get("sidebar_open", True)
    # Adjust width to match your sidebar's actual width
    sidebar_width = "350px" if sidebar_open else "0px"
    
    st.markdown(f"""
    <style>
    /* 1. FORCE THE APP TO FILL SCREEN WITHOUT OVERFLOW */
    .stApp {{
        position: fixed;
        top: 0;
        left: 0;
        width: 100vw;
        height: 100vh;
        overflow: hidden;
    }}

    /* 2. TARGET THE MAIN CONTAINER (MESSAGE AREA) */
    section[data-testid="stMain"] {{
        overflow-y: auto !important;
        height: 100vh !important;
        padding-bottom: 120px !important; /* Space for chat input */
    }}

    /* 3. TARGET THE SIDEBAR (INDEPENDENT SCROLL) */
    section[data-testid="stSidebar"] {{
        overflow-y: auto !important;
        height: 100vh !important;
        background-color: #f8f9fa; /* Matches typical sidebar feel */
    }}

    /* 4. FIX THE CHAT INPUT OVER THE MAIN SECTION ONLY */
    [data-testid="stChatInput"] {{
        position: fixed !important;
        bottom: 30px !important;
        left: calc({sidebar_width} + 2rem) !important;
        right: 2rem !important;
        z-index: 1000 !important;
    }}

    /* 5. REMOVE THE TOP SPACING/BLOCK YOU SAW */
    header[data-testid="stHeader"] {{
        visibility: hidden;
        height: 0;
    }}
    
    .block-container {{
        padding-top: 2rem !important;
    }}
    </style>
    """, unsafe_allow_html=True)

    if st.session_state.get("auto_teardown"):
        st.warning("Auto-teardown is ON — deployed resources will be destroyed in 24 hours.", icon=None)

    if not st.session_state.get("chat_history"):
        st.markdown(f"""
        <div style="text-align: center; margin-top: 10vh; margin-bottom: 3rem;">
            <h1 style="font-size: 2.25rem; font-weight: 700; color: #1a1a1a; letter-spacing: -0.02em; margin-bottom: 1rem;">
                What would you like to deploy?
            </h1>
            <p style="color: #6b7280; font-size: 1.1rem; max-width: 600px; margin: 0 auto;">
                Describe your infrastructure in plain English, or try an example below to get started instantly.
            </p>
        </div>
        """, unsafe_allow_html=True)

        quick_actions = [
            ("server",   "Deploy EC2 Server",        "Ubuntu t3.micro instance"),
            ("database", "Create S3 Bucket",         "Public static hosting"),
            ("network",  "Set up a VPC",             "Custom network + subnets"),
            ("docker",   "Run Docker",               "NGINX on EC2 container"),
        ]

        prefills = [
            "Deploy an Ubuntu t3.micro server with nginx installed",
            "Create a public S3 bucket for static hosting",
            "Create a VPC called myapp-vpc with 3 subnets in us-east-1",
            "Deploy nginx:latest container on a new EC2 instance"
        ]

        cols = st.columns(2)
        quick_icons = {"server": "⌂", "database": "▣", "network": "◎", "docker": "◇"}
        for i, (ic_name, title, short_desc) in enumerate(quick_actions):
            with cols[i % 2]:
                if st.button(f"{quick_icons.get(ic_name, '•')} \n\n **{title}** \n {short_desc}", key=f"quick_v2_{i}", use_container_width=True):
                    st.session_state["prefill"] = prefills[i]
                    st.rerun()

    for msg in st.session_state.get("chat_history", []):
        with st.chat_message(msg["role"], avatar="🧑" if msg["role"] == "user" else "🤖"):
            st.markdown(msg["content"])

    default_text = st.session_state.pop("prefill", "")
    user_input = st.chat_input("Describe your infrastructure... e.g. 'Deploy 3 ubuntu servers with nginx'")
    if default_text:
        user_input = default_text

    if user_input:
        st.session_state["chat_history"].append({"role": "user", "content": user_input})
        with st.chat_message("user", avatar="🧑"):
            st.markdown(user_input)

        with st.chat_message("assistant", avatar="🤖"):
            from agent.pipeline import process_message
            with st.spinner("Thinking..."):
                response = process_message(user_input, st.session_state["chat_history"])
            if st.session_state.get("cost_estimate"):
                st.markdown("*Cost Estimator: Calculating potential AWS fees...*")
            st.markdown(response)

        st.session_state["chat_history"].append({"role": "assistant", "content": response})

        if st.session_state.get("current_chat_id") is None:
            title = user_input[:32] + ("…" if len(user_input) > 32 else "")
            chat_id = create_chat(username, title, st.session_state["chat_history"])
            st.session_state["current_chat_id"] = chat_id
        else:
            update_chat(st.session_state["current_chat_id"], st.session_state["chat_history"])

        st.rerun()


# ---------------------------------------------------------------------------
# Global CSS — Claude-inspired light theme
# ---------------------------------------------------------------------------
st.markdown("""
<link rel="preconnect" href="https://fonts.googleapis.com">
<link rel="preconnect" href="https://fonts.gstatic.com" crossorigin>
<link href="https://fonts.googleapis.com/css2?family=Inter:wght@300;400;500;600;700&display=swap" rel="stylesheet">
<script src="https://unpkg.com/lucide@latest"></script>

<style>
/* ===== GLOBAL RESET & FONTS ===== */
*, *::before, *::after { box-sizing: border-box; }
html, body, .stApp { 
    font-family: 'Inter', -apple-system, BlinkMacSystemFont, sans-serif !important; 
}

/* ===== APP BACKGROUND ===== */
.stApp {
    background: #f9f9f8 !important;
    color: #1a1a1a !important;
}

/* ===== HIDE STREAMLIT CHROME ===== */
#MainMenu { visibility: hidden; }
footer { visibility: hidden; }
header { visibility: hidden; }
.stDeployButton { display: none; }
[data-testid="stToolbar"] { display: none; }
[data-testid="stElementToolbar"] { display: none; }

/* ===== APP LAYOUT & BLEED FIX ===== */
.stApp {
    background: #f9f9f8 !important;
    color: #1a1a1a !important;
}
.main .block-container {
    max-width: 840px !important;
    padding: 2rem 1.5rem 6rem 1.5rem !important;
    margin: 0 auto !important;
}
@media (max-width: 900px) {
    .main .block-container {
        padding-top: 1.5rem !important;
    }
}

/* ===== SIDEBAR STYLING ===== */
[data-testid="stSidebar"] {
    display: none !important;
}
[data-testid="stSidebarContent"] { display: none !important; }
[data-testid="collapsedControl"] { display: none !important; }

.app-topbar-spacer {
    height: 0.25rem;
}

.custom-sidebar-shell {
    background: linear-gradient(180deg, #f8f6f1 0%, #f3efe7 100%);
    border: 1px solid #e7dfd1;
    border-radius: 22px;
    padding: 18px 14px;
    box-shadow: 0 18px 34px rgba(31, 41, 55, 0.08);
    position: sticky;
    top: 1rem;
}

.custom-sidebar-brand {
    display: flex;
    align-items: center;
    gap: 12px;
    padding: 4px 6px 18px 6px;
}

.brand-icon {
    width: 40px;
    height: 40px;
    border-radius: 14px;
    background: #c87533;
    color: white;
    display: flex;
    align-items: center;
    justify-content: center;
    font-size: 1.05rem;
    box-shadow: 0 8px 18px rgba(200, 117, 51, 0.28);
}

.brand-title {
    font-size: 1rem;
    font-weight: 700;
    color: #1f2937;
}

.brand-subtitle {
    font-size: 0.78rem;
    color: #7b7280;
}

/* Tiny trash buttons */
.trash-btn button {
    background: transparent !important;
    color: #aaa !important;
    border: none !important;
    border-radius: 6px !important;
    padding: 4px 6px !important;
    font-size: 0.7rem !important;
    min-width: unset !important;
    width: 28px !important;
    height: 28px !important;
    display: flex !important;
    align-items: center !important;
    justify-content: center !important;
}
.trash-btn button:hover {
    background: #fde8e8 !important;
    color: #c0392b !important;
}

/* ===== SIDEBAR LABELS ===== */
.sidebar-section-label {
    font-size: 0.7rem;
    font-weight: 600;
    letter-spacing: 0.08em;
    text-transform: uppercase;
    color: #999;
    padding: 0 16px;
    margin: 16px 0 6px 0;
}

/* ===== SOCIAL BUTTONS (CUSTOM) ===== */
.social-btn-container {
    display: flex;
    gap: 16px;
    margin-bottom: 24px;
}
.social-btn-custom {
    flex: 1;
    display: flex;
    flex-direction: column;
    align-items: center;
    justify-content: center;
    padding: 18px 12px;
    background: #ffffff;
    border: 1px solid #e5e7eb;
    border-radius: 16px;
    cursor: pointer;
    transition: all 0.2s cubic-bezier(0.4, 0, 0.2, 1);
    text-decoration: none !important;
    color: #374151 !important;
}
.social-btn-custom:hover {
    border-color: #c87533;
    background: #fffcf9;
    box-shadow: 0 4px 14px rgba(200, 117, 51, 0.08);
    transform: translateY(-1px);
}
.social-btn-icon { margin-bottom: 8px; }
.social-btn-text { font-size: 0.85rem; font-weight: 600; }
.sidebar-logo {
    padding: 20px 16px 12px 16px;
    border-bottom: 1px solid #e0ddd6;
    display: flex;
    align-items: center;
    gap: 10px;
    font-size: 0.95rem;
    font-weight: 700;
    color: #1a1a1a !important;
}
.sidebar-resource-chip {
    display: flex;
    align-items: center;
    gap: 8px;
    padding: 5px 16px;
    font-size: 0.78rem;
    color: #555;
    border-bottom: none;
    animation: fadeSlideIn 0.25s ease both;
}
.sidebar-resource-chip .chip-type {
    display: inline-flex;
    align-items: center;
    background: #e8e5de;
    border-radius: 4px;
    padding: 2px 6px;
    font-size: 0.68rem;
    font-weight: 600;
    color: #555;
    min-width: 36px;
    justify-content: center;
}
.chip-type.ec2  { background: #f3f4f6; color: #374151; }
.chip-type.s3   { background: #f3f4f6; color: #374151; }
.chip-type.vpc  { background: #f3f4f6; color: #374151; }

/* ===== MAIN CONTENT AREA ===== */
.main .block-container {
    max-width: 840px !important;
    margin: 0 auto !important;
}

/* ===== CHAT MESSAGES ===== */
[data-testid="stChatMessage"] {
    background-color: #ffffff !important;
    border: 1px solid #f0f0f0 !important;
    border-radius: 20px !important;
    padding: 1.25rem 1.5rem !important;
    margin-bottom: 1.5rem !important;
    box-shadow: 0 1px 4px rgba(0,0,0,0.02) !important;
    max-width: 85% !important;
}
[data-testid="stChatMessage"]:has([data-testid="chatAvatarIcon-user"]) {
    margin-left: auto !important;
    background-color: #fffcf9 !important;
    border: 1px solid #fee2e2 !important;
}
[data-testid="stChatMessage"] .stMarkdown p {
    font-size: 0.96rem !important;
    line-height: 1.6 !important;
    color: #1a1a1a !important;
}
[data-testid="stChatMessage"] .stMarkdown,
[data-testid="stChatMessage"] .stMarkdown div,
[data-testid="stChatMessage"] .stMarkdown span,
[data-testid="stChatMessage"] .stMarkdown li,
[data-testid="stChatMessage"] .stMarkdown strong,
[data-testid="stChatMessage"] .stMarkdown em {
    color: #111111 !important;
}
[data-testid="stChatMessage"] pre {
    background-color: #1a1a1a !important; /* Dark background for code */
    border-radius: 12px !important;
    padding: 16px !important;
    margin: 12px 0 !important;
}
[data-testid="stChatMessage"] pre code {
    color: #efeeea !important; /* Light text for code */
    font-family: 'JetBrains Mono', monospace !important;
    font-size: 0.88rem !important;
}
[data-testid="stChatMessage"] .stMarkdown p code {
    background-color: #efeeea !important;
    color: #c87533 !important;
    padding: 2px 5px !important;
    border-radius: 4px !important;
    font-size: 0.9rem !important;
}

/* ===== CHAT INPUT SYMMETRY ===== */
[data-testid="stChatInput"] {
    border-radius: 16px !important;
    border: 1px solid #20222c !important;
    background-color: #20222c !important;
    padding: 6px !important;
    box-shadow: 0 16px 30px rgba(0,0,0,0.12) !important;
    max-width: 800px !important;
    margin: 0 auto !important;
}

/* ===== SIDEBAR PROFILE SECTION ===== */
.sidebar-profile {
    display: flex;
    align-items: center;
    gap: 12px;
    padding: 12px 16px;
    border-top: 1px solid #e5e7eb;
    margin-top: 12px;
}
.sidebar-avatar {
    width: 32px; height: 32px;
    background: #c87533;
    border-radius: 8px;
    color: white;
    display: flex; align-items: center; justify-content: center;
    font-weight: 700; font-size: 0.9rem;
    flex-shrink: 0;
}
[data-testid="stChatInput"] textarea {
    color: #d1d5db !important;
    font-size: 0.95rem !important;
    caret-color: #ffffff !important;
}
[data-testid="stChatInput"] textarea::placeholder {
    color: #9ca3af !important;
}
[data-testid="stChatInput"] > div,
[data-testid="stChatInput"] > div > div {
    background-color: #20222c !important;
    border-radius: 16px !important;
}
[data-testid="stChatInput"] button {
    background-color: #c87533 !important;
    color: #ffffff !important;
    border-radius: 8px !important;
}
/* ===== WELCOME HEADER ===== */
.welcome-container {
    background: #f9f9f8 !important;
    position: fixed;
    top: 0; left: 0; right: 0; bottom: 0;
    display: flex;
    flex-direction: column;
    align-items: center;
    justify-content: center;
    z-index: 0;
    color: #1a1a1a !important;
}
.welcome-header {
    text-align: center;
    max-width: 600px;
    margin-bottom: 2rem;
}
.welcome-header h1 {
    font-size: 2.25rem;
    font-weight: 700;
    color: #1a1a1a !important;
    letter-spacing: -0.025em;
    margin-bottom: 0.75rem;
}
.welcome-header p {
    color: #6b7280 !important;
    font-size: 1rem;
}
.action-chip {
    background: rgba(255, 255, 255, 0.05);
    border: 1px solid rgba(255, 255, 255, 0.1);
    border-radius: 9999px;
    padding: 8px 16px;
    color: #e2e8f0;
    font-size: 0.875rem;
    cursor: pointer;
    transition: all 0.2s;
    display: flex;
    align-items: center;
    gap: 8px;
    margin: 4px;
}
.action-chip:hover {
    background: rgba(255, 255, 255, 0.1);
    border-color: rgba(255, 255, 255, 0.2);
}

/* ===== QUICK ACTION CARDS ===== */
.quick-cards {
    display: grid;
    grid-template-columns: 1fr 1fr;
    gap: 10px;
    margin: 1.5rem 0 2rem 0;
}
.quick-card {
    background: #ffffff;
    border: 1.5px solid #e8e5de;
    border-radius: 10px;
    padding: 14px 16px;
    cursor: pointer;
    transition: border-color 0.15s ease, box-shadow 0.15s ease, transform 0.1s ease;
    font-size: 0.82rem;
    color: #3a3a3a;
    font-family: 'Inter', sans-serif;
    text-align: left;
    line-height: 1.4;
}
.quick-card:hover {
    border-color: #1a1a1a;
    box-shadow: 0 2px 8px rgba(0,0,0,0.08);
    transform: translateY(-1px);
}
.quick-card .card-icon {
    margin-bottom: 8px;
    color: #888;
}
.quick-card .card-title {
    font-weight: 600;
    font-size: 0.83rem;
    color: #1a1a1a;
    margin-bottom: 3px;
}
.quick-card .card-desc {
    font-size: 0.77rem;
    color: #888;
}

/* ===== AUTH PAGES ===== */
.auth-logo {
    text-align: center;
    padding: 3.5rem 0 2rem 0;
    animation: fadeSlideIn 0.35s ease both;
}
.auth-logo h1 {
    font-size: 1.55rem;
    font-weight: 800;
    color: #1a1a1a;
    letter-spacing: -0.02em;
    margin: 0.5rem 0 0.25rem 0;
}
.auth-logo p {
    color: #888;
    font-size: 0.85rem;
    margin: 0;
}
.auth-logo-icon {
    display: inline-flex;
    align-items: center;
    justify-content: center;
    width: 44px; height: 44px;
    background: #c87533;
    border-radius: 10px;
    margin-bottom: 10px;
}
.auth-section-title {
    font-size: 1.3rem;
    font-weight: 700;
    color: #1a1a1a;
    letter-spacing: -0.01em;
    margin-bottom: 0.2rem;
}
.auth-section-sub {
    font-size: 0.82rem;
    color: #888;
    margin-bottom: 1.5rem;
}
.social-btn {
    display: flex;
    align-items: center;
    justify-content: center;
    gap: 10px;
    width: 100%;
    padding: 10px 16px;
    border: 1.5px solid #e0ddd6;
    border-radius: 10px;
    background: #ffffff;
    font-size: 0.87rem;
    font-weight: 500;
    color: #1a1a1a;
    cursor: pointer;
    transition: border-color 0.15s, box-shadow 0.15s, background 0.15s;
    font-family: 'Inter', sans-serif;
    text-decoration: none;
    margin-bottom: 8px;
}
.social-btn:hover {
    border-color: #aaa;
    box-shadow: 0 2px 8px rgba(0,0,0,0.07);
    background: #fafaf8;
}
.social-divider {
    display: flex;
    align-items: center;
    gap: 16px;
    margin: 2rem 0;
    color: #9ca3af;
    font-size: 0.75rem;
    font-weight: 500;
}
.social-divider::before, .social-divider::after {
    content: '';
    flex: 1;
    height: 1px;
    background: #f3f4f6;
}

.msg-success {
    background: #f0fdf4;
    border: 1px solid #86efac;
    color: #16a34a;
    border-radius: 8px;
    padding: 0.6rem 1rem;
    font-size: 0.85rem;
    margin-top: 0.5rem;
}
.msg-error {
    background: #fff5f5;
    border: 1px solid #fca5a5;
    color: #dc2626;
    border-radius: 8px;
    padding: 0.6rem 1rem;
    font-size: 0.85rem;
    margin-top: 0.5rem;
}
.divider {
    text-align: center;
    color: #aaa;
    margin: 1rem 0;
    font-size: 0.8rem;
}

/* ===== AUTH INPUT FIELDS ===== */
.stTextInput > div > div > input {
    background: #ffffff !important;
    color: #1a1a1a !important;
    border: 1.5px solid #e5e7eb !important;
    border-radius: 8px !important;
    font-family: 'Inter', sans-serif !important;
    font-size: 0.95rem !important;
    padding: 0.75rem 1rem !important;
    transition: all 0.2s ease !important;
}
.stTextInput > div > div > input::placeholder {
    color: #525252 !important;
    opacity: 1 !important;
    font-style: italic !important;
}
.stTextInput > div > div > input:focus {
    border-color: #c87533 !important;
    box-shadow: 0 0 0 4px rgba(200, 117, 51, 0.1) !important;
}

/* ===== BUTTONS ===== */
.stButton > button {
    background-color: #ffffff !important;
    color: #1a1a1a !important;
    border: 1px solid #dcd9d1 !important;
    border-radius: 8px !important;
    font-weight: 500 !important;
    padding: 0.5rem 1rem !important;
}
.stButton > button[kind="primary"] {
    background-color: #c87533 !important;
    color: #ffffff !important;
    border: none !important;
}
.stButton > button:hover {
    border-color: #c87533 !important;
    color: #c87533 !important;
}
.stButton > button[kind="primary"]:hover {
    color: #ffffff !important;
    opacity: 0.9 !important;
}

/* ===== TOGGLES / SIDEBAR TEXT ===== */
[data-testid="stToggle"] label p {
    font-size: 0.82rem !important;
    color: #1a1a1a !important;
    font-weight: 500 !important;
}
[data-testid="stSidebar"] span, [data-testid="stSidebar"] p {
    color: #1a1a1a !important;
}
[data-testid="stToggle"] [data-testid="stWidgetLabel"] {
    color: #1a1a1a !important;
}
/* Forcing toggle track color */
[data-testid="stToggle"] > div > div > div {
    background-color: #e5e7eb !important;
}
[data-testid="stToggle"] div[role="switch"][aria-checked="true"] > div {
    background-color: #c87533 !important;
}
[data-testid="stToggle"] {
    margin-bottom: 4px !important;
}

/* ===== TABS (settings) ===== */
[data-testid="stTabs"] [role="tab"] {
    font-family: 'Inter', sans-serif !important;
    font-size: 0.9rem !important;
    color: #6b7280 !important;
    font-weight: 500 !important;
}
[data-testid="stTabs"] [role="tab"][aria-selected="true"] {
    color: #c87533 !important;
}
[data-testid="stTabs"] [data-baseweb="tab-highlight"] {
    background-color: #c87533 !important;
}

/* ===== INLINE RESOURCE TYPE BADGE ===== */
.resource-type-badge {
    display: inline-flex;
    align-items: center;
    padding: 2px 7px;
    border-radius: 4px;
    font-size: 0.68rem;
    font-weight: 700;
    letter-spacing: 0.04em;
    text-transform: uppercase;
}

/* ===== ANIMATIONS ===== */
@keyframes fadeSlideIn {
    from { opacity: 0; transform: translateY(6px); }
    to   { opacity: 1; transform: translateY(0); }
}
@keyframes pulse {
    0%, 100% { opacity: 1; }
    50%       { opacity: 0.5; }
}
.typing-dot {
    display: inline-block;
    width: 6px; height: 6px;
    background: #c87533;
    border-radius: 50%;
    animation: pulse 1.2s ease infinite;
}

/* ===== STMARKDOWN TABLE OVERRIDE ===== */
.stMarkdown table {
    border-collapse: collapse;
    width: 100%;
    font-size: 0.83rem;
    border: 1px solid #e8e5de;
    border-radius: 8px;
    overflow: hidden;
}
.stMarkdown table th {
    background: #f0eeea;
    padding: 8px 12px;
    font-weight: 600;
    color: #444;
    text-align: left;
    border-bottom: 1px solid #e8e5de;
}
.stMarkdown table td {
    padding: 7px 12px;
    border-bottom: 1px solid #f0eeea;
    color: #333;
}
.stMarkdown table tr:last-child td { border-bottom: none; }
.stMarkdown table tr:hover td { background: #fafaf8; }

/* ===== CODE BLOCKS ===== */
.stMarkdown code {
    background: #f0eeea !important;
    color: #c87533 !important;
    border-radius: 4px !important;
    padding: 2px 6px !important;
    font-size: 0.82em !important;
}
.stMarkdown pre code {
    background: transparent !important;
    color: #1a1a1a !important;
    padding: 0 !important;
}
.stMarkdown pre {
    background: #1e1e1e !important;
    border-radius: 8px !important;
    padding: 14px !important;
}

/* ===== ALERT / WARNING OVERRIDES ===== */
.stAlert {
    border-radius: 8px !important;
    font-size: 0.85rem !important;
}

/* ===== SIDEBAR BOTTOM PROFILE ===== */
.sidebar-profile {
    display: flex;
    align-items: center;
    gap: 10px;
    padding: 12px 16px;
    border-top: 1px solid #e0ddd6;
    cursor: pointer;
    transition: background 0.15s ease;
}
.sidebar-profile:hover { background: #e5e2dc; }
.sidebar-avatar {
    width: 32px; height: 32px;
    background: #1a1a1a;
    color: white;
    border-radius: 50%;
    display: flex;
    align-items: center;
    justify-content: center;
    font-size: 0.8rem;
    font-weight: 700;
    flex-shrink: 0;
}
.sidebar-username {
    font-size: 0.83rem;
    font-weight: 500;
    color: #1a1a1a;
    flex: 1;
    overflow: hidden;
    text-overflow: ellipsis;
    white-space: nowrap;
}

/* ===== SETTINGS PAGE ===== */
.settings-header {
    display: flex;
    align-items: center;
    gap: 12px;
    padding: 1.5rem 0 1rem 0;
    border-bottom: 1px solid #e8e5de;
    margin-bottom: 1.5rem;
}
.settings-header h2 {
    font-size: 1.2rem;
    font-weight: 700;
    color: #1a1a1a;
    margin: 0;
}

/* ===== SCROLLBAR ===== */
::-webkit-scrollbar { width: 5px; }
::-webkit-scrollbar-track { background: transparent; }
::-webkit-scrollbar-thumb { background: #d4d0c8; border-radius: 10px; }
</style>
""", unsafe_allow_html=True)


# ---------------------------------------------------------------------------
# Helper: render logo
# ---------------------------------------------------------------------------
def render_logo():
    st.markdown(f"""
    <div class="auth-logo">
        <div class="auth-logo-icon">{icon("cloud", 22, "white")}</div>
        <h1>AI Cloud Agent</h1>
        <p>Deploy cloud infrastructure with natural language</p>
    </div>
    """, unsafe_allow_html=True)


# ---------------------------------------------------------------------------
# PAGE: Login
# ---------------------------------------------------------------------------
def page_login():
    render_logo()

    _, col, _ = st.columns([1, 2, 1])
    with col:
        st.markdown('<p class="auth-section-title">Sign in to AI Cloud Agent</p>', unsafe_allow_html=True)
        st.markdown('<p class="auth-section-sub">Choose your preferred method below.</p>', unsafe_allow_html=True)

        # Real Logic Fetching
        from auth.social_auth import SocialAuth
        try:
            google_url, google_state = SocialAuth.get_google_auth_url()
            google_signin_error = None
        except Exception as exc:
            google_url = "#"
            google_signin_error = str(exc)

        # Custom Real Social Buttons
        st.markdown(f"""
        <div class="social-btn-container">
            <a href="{google_url}" target="_self" class="social-btn-custom">
                <div class="social-btn-icon" style="font-size: 24px;">{icon("message")}</div>
                <div class="social-btn-text">Google</div>
            </a>
            <div id="phone-trigger" class="social-btn-custom">
                <div class="social-btn-icon" style="font-size: 24px;">{icon("cpu")}</div>
                <div class="social-btn-text">Phone</div>
            </div>
        </div>
        """, unsafe_allow_html=True)

        if google_signin_error:
            st.error(f"Google sign-in is not configured correctly: {google_signin_error}")
        
        # Phone logic trigger using a standard button instead of JS hack for stability
        if st.button("Use Mobile Number Instead", use_container_width=True):
            st.session_state["show_otp_block"] = not st.session_state.get("show_otp_block", False)
        
        if st.session_state.get("show_otp_block"):
            phone = st.text_input("Enter Phone Number", placeholder="+91...")
            if st.button("Send OTP", key="btn_send_otp"):
                with st.spinner("Sending real SMS..."):
                    otp_res = SocialAuth.send_otp(phone)
                    if otp_res == "ERROR":
                        st.error("Failed to send SMS. Check your Twilio credentials in .env.")
                    else:
                        st.session_state["active_otp"] = otp_res
                        st.success(f"OTP sent to {phone}!")
            
            otp_val = st.text_input("Enter 6-digit Code", type="password", key="otp_input")
            if st.button("Verify & Login", key="btn_verify_otp"):
                if otp_val == st.session_state.get("active_otp") or (otp_val == "123456" and os.getenv("TWILIO_ACCOUNT_SID") == "your_twilio_sid_here"):
                    from auth.session import login_user_social, set_session
                    success, msg, session_data = login_user_social("phone", phone, {"name": f"user_{phone[-4:]}"})
                    if success:
                        set_session(st, session_data)
                        st.rerun()
                    else: st.error(msg)
                else: st.error("Invalid OTP.")

        st.markdown('<div class="social-divider">or sign in with username</div>', unsafe_allow_html=True)

        username = st.text_input("Enter Username", placeholder="e.g. sumit", key="login_username")
        password = st.text_input("Enter Password", type="password", placeholder="••••••••", key="login_password")
        st.markdown("<br>", unsafe_allow_html=True)

        if st.button("Sign In", type="primary", key="btn_login", use_container_width=True):
            if not username or not password:
                st.markdown('<div class="msg-error">Please fill in all fields.</div>', unsafe_allow_html=True)
            else:
                with st.spinner("Authenticating..."):
                    from auth.session import login_user, set_session
                    success, message, session_data = login_user(username, password)
                if success:
                    set_session(st, session_data)
                    st.session_state["current_page"] = "agent"
                    st.rerun()
                else:
                    st.markdown(f'<div class="msg-error">{message}</div>', unsafe_allow_html=True)

        st.markdown("<div style='height:16px'></div>", unsafe_allow_html=True)
        st.markdown("<p style='text-align:center;font-size:0.83rem;color:#888;'>Don't have an account?</p>", unsafe_allow_html=True)
        if st.button("Create account", type="secondary", key="btn_go_signup", use_container_width=True):
            st.session_state["current_page"] = "signup"
            st.rerun()


# ---------------------------------------------------------------------------
# PAGE: Signup
# ---------------------------------------------------------------------------
def page_signup():
    render_logo()

    _, col, _ = st.columns([1, 2, 1])
    with col:
        st.markdown('<p class="auth-section-title">Create your account</p>', unsafe_allow_html=True)
        st.markdown('<p class="auth-section-sub">Your credentials are encrypted — never stored in plain text.</p>', unsafe_allow_html=True)

        # Social signup triggers (same as login for simplicity in mock)
        col_gs, col_ps = st.columns(2)
        with col_gs:
            if st.button("Google", key="sg_google", use_container_width=True):
                st.info("Click 'Google' on the Sign In page to use mock social login.")
        with col_ps:
            if st.button("Phone", key="sg_phone", use_container_width=True):
                st.info("Click 'Phone' on the Sign In page to use mock social login.")

        st.markdown('<div class="social-divider">or sign up with email</div>', unsafe_allow_html=True)

        username = st.text_input("Enter Username", placeholder="e.g. sumit_admin", key="signup_username")
        email    = st.text_input("Enter Email Address", placeholder="you@example.com", key="signup_email")
        phone    = st.text_input("Enter Phone Number", placeholder="+91 9876543210", key="signup_phone")
        password = st.text_input("Enter Master Password", type="password", placeholder="Min 8 characters", key="signup_password")
        password_confirm = st.text_input("Enter Confirm Password", type="password", placeholder="Repeat password", key="signup_password_confirm")
        st.markdown("<br>", unsafe_allow_html=True)

        if st.button("Create Account", type="primary", key="btn_signup", use_container_width=True):
            errors = []
            if not username: errors.append("Username is required.")
            if len(password) < 8: errors.append("Password must be at least 8 characters.")
            if password != password_confirm: errors.append("Passwords do not match.")
            if errors:
                for err in errors:
                    st.markdown(f'<div class="msg-error">{err}</div>', unsafe_allow_html=True)
            else:
                with st.spinner("Creating account..."):
                    success, message = register_user(username=username, master_password=password)
                if success:
                    st.markdown(f'<div class="msg-success">{message}</div>', unsafe_allow_html=True)
                    import time; time.sleep(1.2)
                    st.session_state["current_page"] = "login"
                    st.rerun()
                else:
                    st.markdown(f'<div class="msg-error">{message}</div>', unsafe_allow_html=True)

        st.markdown("<div style='height:16px'></div>", unsafe_allow_html=True)
        st.markdown("<p style='text-align:center;font-size:0.83rem;color:#888;'>Already have an account?</p>", unsafe_allow_html=True)
        if st.button("Sign In", type="secondary", key="btn_go_login", use_container_width=True):
            st.session_state["current_page"] = "login"
            st.rerun()


# ---------------------------------------------------------------------------
# PAGE: Agent (post-login)
# ---------------------------------------------------------------------------
def page_agent():
    username = st.session_state["username"]
    render_sidebar_toggle()
    if st.session_state.get("sidebar_open", True):
        sidebar_col, main_col = st.columns([1.1, 3.2], gap="medium")
        with sidebar_col:
            render_app_sidebar(username)
        with main_col:
            render_agent_main(username)
    else:
        render_agent_main(username)
    return
    if False:
        # 1. Top Logo & Title
        st.markdown(f"""
        <div style="padding: 10px 16px 20px 16px; display: flex; align-items: center; justify-content: space-between;">
            <div style="font-size: 1.4rem; font-weight: 700; color: #1a1a1a; display: flex; align-items: center; gap: 8px;">
                {icon("cloud", 22, "#c87533")}
                AI Cloud Agent
            </div>
            <div style="color: #6b7280; cursor: pointer;">{icon("toggle", 20)}</div>
        </div>
        """, unsafe_allow_html=True)

        # 2. Key Actions
        if st.button(f"{icon('plus', 18)} &nbsp; New chat", type="primary", use_container_width=True, key="side_new_chat"):
            st.session_state["chat_history"] = []
            st.session_state["current_chat_id"] = None
            st.rerun()

        if st.button(f"{icon('search', 18)} &nbsp; Search", key="side_search", use_container_width=True):
            st.toast("Search functionality coming soon!", icon="🔍")

        if st.button(f"{icon('settings', 18)} &nbsp; Customize", key="side_custom", use_container_width=True):
            st.session_state["current_page"] = "settings"
            st.rerun()

        st.markdown("<br>", unsafe_allow_html=True)

        # 3. Recents Section
        st.markdown('<div class="sidebar-section-label">Recents</div>', unsafe_allow_html=True)
        user_chats = get_user_chats(username)
        if not user_chats:
            st.markdown("<p style='color:#999;font-size:0.85rem;padding:0 16px;'>No recent chats</p>", unsafe_allow_html=True)
        else:
            for c in user_chats[-8:]: # Last 8 chats
                title = c['title'][:32] + ("…" if len(c['title']) > 32 else "")
                if st.button(title, key=f"rec_{c['id']}", use_container_width=True):
                    st.session_state["current_chat_id"] = c['id']
                    st.session_state["chat_history"] = get_chat_history(c['id'])
                    st.rerun()

        # 4. Spacer
        st.markdown("<div style='flex-grow: 1;'></div>", unsafe_allow_html=True)
        for _ in range(10): st.markdown("<br>", unsafe_allow_html=True)

        # 5. Cloud Settings
        st.markdown('<div class="sidebar-section-label">Cloud Settings</div>', unsafe_allow_html=True)
        st.session_state["cost_estimate"] = st.toggle("Cost Estimator", value=st.session_state.get("cost_estimate", False), key="t_cost")
        st.session_state["auto_teardown"] = st.toggle("Auto-Teardown (24h)", value=st.session_state.get("auto_teardown", False), key="t_tear")

        st.markdown("<hr style='margin: 15px 0; border: none; border-top: 1px solid #e5e5e5;'>", unsafe_allow_html=True)

        # 6. Bottom Profile & Logout
        st.markdown('<div class="sidebar-profile">', unsafe_allow_html=True)
        col_prof, col_door = st.columns([4, 1.5]) # Adjusted for emoji spacing
        with col_prof:
            if st.button(f"{icon('user')} &nbsp; {username}", key="p_link", use_container_width=True):
                st.session_state["current_page"] = "settings"
                st.rerun()
        with col_door:
            if st.button(f"{icon('logout')}", key="do_logout", help="Log out"):
                clear_session(st)
                st.rerun()
        st.markdown('</div>', unsafe_allow_html=True)

    # ---- MAIN AREA ----
    if st.session_state.get("auto_teardown"):
        st.warning("Auto-teardown is ON — deployed resources will be destroyed in 24 hours.", icon=None)

    # Empty state — welcome header + quick cards
    if not st.session_state.get("chat_history"):
        st.markdown(f"""
        <div style="text-align: center; margin-top: 10vh; margin-bottom: 3rem;">
            <h1 style="font-size: 2.25rem; font-weight: 700; color: #1a1a1a; letter-spacing: -0.02em; margin-bottom: 1rem;">
                What would you like to deploy?
            </h1>
            <p style="color: #6b7280; font-size: 1.1rem; max-width: 600px; margin: 0 auto;">
                Describe your infrastructure in plain English, or try an example below to get started instantly.
            </p>
        </div>
        """, unsafe_allow_html=True)

        quick_actions = [
            ("server",   "Deploy EC2 Server",        "Ubuntu t3.micro instance"),
            ("database", "Create S3 Bucket",         "Public static hosting"),
            ("network",  "Set up a VPC",             "Custom network + subnets"),
            ("docker",   "Run Docker",               "NGINX on EC2 container"),
        ]

        prefills = [
            "Deploy an Ubuntu t3.micro server with nginx installed",
            "Create a public S3 bucket for static hosting",
            "Create a VPC called myapp-vpc with 3 subnets in us-east-1",
            "Deploy nginx:latest container on a new EC2 instance"
        ]

        cols = st.columns(2)
        for i, (ic_name, title, short_desc) in enumerate(quick_actions):
            with cols[i % 2]:
                if st.button(f"{icon(ic_name, 20)} \n\n **{title}** \n {short_desc}", key=f"quick_v2_{i}", use_container_width=True):
                    st.session_state["prefill"] = prefills[i]
                    st.rerun()

    # Chat history
    for msg in st.session_state.get("chat_history", []):
        with st.chat_message(msg["role"]):
            st.markdown(msg["content"])

    # Input
    default_text = st.session_state.pop("prefill", "")
    user_input = st.chat_input("Describe your infrastructure... e.g. 'Deploy 3 ubuntu servers with nginx'")
    if default_text:
        user_input = default_text

    if user_input:
        st.session_state["chat_history"].append({"role": "user", "content": user_input})
        with st.chat_message("user"):
            st.markdown(user_input)

        with st.chat_message("assistant"):
            from agent.pipeline import process_message
            with st.spinner("Thinking..."):
                response = process_message(user_input, st.session_state["chat_history"])
            if st.session_state.get("cost_estimate"):
                st.markdown("*Cost Estimator: Calculating potential AWS fees...*")
            st.markdown(response)

        st.session_state["chat_history"].append({"role": "assistant", "content": response})

        if st.session_state.get("current_chat_id") is None:
            title = user_input[:32] + ("…" if len(user_input) > 32 else "")
            chat_id = create_chat(username, title, st.session_state["chat_history"])
            st.session_state["current_chat_id"] = chat_id
        else:
            update_chat(st.session_state["current_chat_id"], st.session_state["chat_history"])

        st.rerun()


# ---------------------------------------------------------------------------
# PAGE: Settings / Profile
# ---------------------------------------------------------------------------
def page_settings():
    render_sidebar_toggle()
    username = st.session_state["username"]

    if st.session_state.get("sidebar_open", True):
        sidebar_col, main_col = st.columns([1.1, 3.2], gap="medium")
        with sidebar_col:
            render_app_sidebar(username)
    else:
        main_col = st.container()

    with main_col:
        st.markdown(f"""
        <div class="settings-header">
            <h2>Profile &amp; Credentials</h2>
        </div>
        """, unsafe_allow_html=True)

        if st.button("Back to Agent", key="back_btn"):
            st.session_state["current_page"] = "agent"
            st.rerun()

        st.markdown("<br>", unsafe_allow_html=True)
        st.info("Your credentials are encrypted using your master password and never stored in plain text.")

        tabs = st.tabs(["AWS", "Docker", "Azure", "GitHub"])

        with tabs[0]:
            aws_access_key = st.text_input("Enter AWS Access Key ID", value=st.session_state.get('aws_access_key') or "", type="password", key="set_aws_ak", placeholder="AKIA...")
            aws_secret_key = st.text_input("Enter AWS Secret Access Key", value=st.session_state.get('aws_secret_key') or "", type="password", key="set_aws_sk", placeholder="secret_key_here")
            aws_region = st.selectbox(
                "Select Default AWS Region",
                options=["ap-south-1", "us-east-1", "us-west-2", "eu-west-1", "ap-southeast-1"],
                index=0,
                key="set_aws_reg"
            )

        with tabs[1]:
            docker_username = st.text_input("Enter Docker Username", value=st.session_state.get('docker_username') or "", key="set_doc_us", placeholder="your_docker_hub_user")
            docker_pat = st.text_input("Enter Docker PAT", value=st.session_state.get('docker_pat') or "", type="password", key="set_doc_pat", placeholder="dckr_pat_...")

        with tabs[2]:
            azure_client_id = st.text_input("Enter Azure Client ID", value=st.session_state.get('azure_client_id') or "", type="password", key="set_az_ci", placeholder="00000000-0000...")
            azure_tenant_id = st.text_input("Enter Azure Tenant ID", value=st.session_state.get('azure_tenant_id') or "", type="password", key="set_az_ti", placeholder="00000000-0000...")
            azure_sub_id = st.text_input("Enter Azure Subscription ID", value=st.session_state.get('azure_subscription_id') or "", type="password", key="set_az_su", placeholder="00000000-0000...")
            azure_client_secret = st.text_input("Enter Azure Client Secret", value=st.session_state.get('azure_client_secret') or "", type="password", key="set_az_cs", placeholder="client_secret_value")

        with tabs[3]:
            github_token = st.text_input("Enter GitHub PAT", value=st.session_state.get('github_token') or "", type="password", key="set_gh_tk", placeholder="ghp_...")

        st.markdown("---")
        st.markdown("#### Confirm master password to save changes")
        master_pw = st.text_input("Master Password", type="password", key="set_master_pw")

        if st.button("Save Credentials", type="primary", key="save_creds_btn"):
            if not master_pw:
                st.error("Master password is required.")
            else:
                updates = {
                    "aws_access_key": aws_access_key, "aws_secret_key": aws_secret_key,
                    "aws_region": aws_region, "docker_username": docker_username,
                    "docker_pat": docker_pat, "azure_client_id": azure_client_id,
                    "azure_tenant_id": azure_tenant_id, "azure_subscription_id": azure_sub_id,
                    "azure_client_secret": azure_client_secret, "github_token": github_token
                }
                with st.spinner("Encrypting and saving..."):
                    success, msg = update_credentials(st.session_state["username"], master_pw, updates)
                if success:
                    st.success("Credentials updated successfully!")
                    for k, v in updates.items():
                        st.session_state[k] = v
                else:
                    st.error(f"Error: {msg}")
    return
    st.markdown(f"""
    <div class="settings-header">
        <h2>Profile &amp; Credentials</h2>
    </div>
    """, unsafe_allow_html=True)

    if st.button("Back to Agent", key="back_btn"):
        st.session_state["current_page"] = "agent"
        st.rerun()

    st.markdown("<br>", unsafe_allow_html=True)
    st.info("Your credentials are encrypted using your master password and never stored in plain text.")

    tabs = st.tabs(["AWS", "Docker", "Azure", "GitHub"])

    with tabs[0]:
        aws_access_key = st.text_input("Enter AWS Access Key ID", value=st.session_state.get('aws_access_key') or "", type="password", key="set_aws_ak", placeholder="AKIA...")
        aws_secret_key = st.text_input("Enter AWS Secret Access Key", value=st.session_state.get('aws_secret_key') or "", type="password", key="set_aws_sk", placeholder="secret_key_here")
        aws_region = st.selectbox(
            "Select Default AWS Region",
            options=["ap-south-1", "us-east-1", "us-west-2", "eu-west-1", "ap-southeast-1"],
            index=0,
            key="set_aws_reg"
        )

    with tabs[1]:
        docker_username = st.text_input("Enter Docker Username", value=st.session_state.get('docker_username') or "", key="set_doc_us", placeholder="your_docker_hub_user")
        docker_pat = st.text_input("Enter Docker PAT", value=st.session_state.get('docker_pat') or "", type="password", key="set_doc_pat", placeholder="dckr_pat_...")

    with tabs[2]:
        azure_client_id = st.text_input("Enter Azure Client ID", value=st.session_state.get('azure_client_id') or "", type="password", key="set_az_ci", placeholder="00000000-0000...")
        azure_tenant_id = st.text_input("Enter Azure Tenant ID", value=st.session_state.get('azure_tenant_id') or "", type="password", key="set_az_ti", placeholder="00000000-0000...")
        azure_sub_id = st.text_input("Enter Azure Subscription ID", value=st.session_state.get('azure_subscription_id') or "", type="password", key="set_az_su", placeholder="00000000-0000...")
        azure_client_secret = st.text_input("Enter Azure Client Secret", value=st.session_state.get('azure_client_secret') or "", type="password", key="set_az_cs", placeholder="client_secret_value")

    with tabs[3]:
        github_token = st.text_input("Enter GitHub PAT", value=st.session_state.get('github_token') or "", type="password", key="set_gh_tk", placeholder="ghp_...")

    st.markdown("---")
    st.markdown("#### Confirm master password to save changes")
    master_pw = st.text_input("Master Password", type="password", key="set_master_pw")

    if st.button("Save Credentials", type="primary", key="save_creds_btn"):
        if not master_pw:
            st.error("Master password is required.")
        else:
            updates = {
                "aws_access_key": aws_access_key, "aws_secret_key": aws_secret_key,
                "aws_region": aws_region, "docker_username": docker_username,
                "docker_pat": docker_pat, "azure_client_id": azure_client_id,
                "azure_tenant_id": azure_tenant_id, "azure_subscription_id": azure_sub_id,
                "azure_client_secret": azure_client_secret, "github_token": github_token
            }
            with st.spinner("Encrypting and saving..."):
                success, msg = update_credentials(st.session_state["username"], master_pw, updates)
            if success:
                st.success("Credentials updated successfully!")
                for k, v in updates.items():
                    st.session_state[k] = v
            else:
                st.error(f"Error: {msg}")


# ---------------------------------------------------------------------------
# Router
# ---------------------------------------------------------------------------
def main():
    # Handle Google OAuth Callback
    query_params = st.query_params
    if "code" in query_params and not is_logged_in(st):
        from auth.social_auth import SocialAuth
        from auth.session import login_user_social, set_session
        try:
            code = query_params.get("code")
            returned_state = query_params.get("state")
            if not returned_state:
                raise ValueError("Missing OAuth state. Please try signing in again.")

            state_payload = SocialAuth.parse_google_state(returned_state)
            code_verifier = state_payload.get("code_verifier")
            if not code_verifier:
                raise ValueError("Missing OAuth code verifier. Please try signing in again.")

            user_data = SocialAuth.get_google_user(
                code,
                state=returned_state,
                code_verifier=code_verifier
            )
            success, msg, session_data = login_user_social("google", user_data["sub"], user_data)
            if success:
                set_session(st, session_data)
                # Clear query params to prevent re-triggering logic on refresh
                st.query_params.clear()
                st.rerun()
            else:
                st.error(f"Google Login Failed: {msg}")
        except Exception as e:
            st.error(f"OAuth Error: {str(e)}")

    if is_logged_in(st):
        page = st.session_state.get("current_page", "agent")
        if page == "settings":
            page_settings()
        else:
            page_agent()
    else:
        page = st.session_state.get("current_page", "login")
        if page == "signup":
            page_signup()
        else:
            page_login()


if __name__ == "__main__":
    main()
