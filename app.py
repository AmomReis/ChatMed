import os
import streamlit as st
from dotenv import load_dotenv
from supabase import create_client
from chat_bot.ui_sidebar import render_sidebar
from datetime import datetime

# ==========================================================
# Config inicial (TEM que ser a primeira coisa do streamlit)
# ==========================================================
st.set_page_config(page_title="Início", page_icon="🏠", layout="wide")
load_dotenv()

# ==========================================================
# CSS
# ==========================================================
def load_css(path: str = "styles.css"):
    if os.path.exists(path):
        with open(path, "r", encoding="utf-8") as f:
            st.markdown(f"<style>{f.read()}</style>", unsafe_allow_html=True)

load_css("styles.css")

# ==========================================================
# Helpers (env + supabase)
# ==========================================================
def normalize_env(v: str | None) -> str | None:
    if v is None:
        return None
    return v.strip().strip('"').strip("'")


SUPABASE_URL = normalize_env(os.getenv("SUPABASE_URL"))
SUPABASE_ANON_KEY = normalize_env(os.getenv("SUPABASE_ANON_KEY"))

if not SUPABASE_URL or not SUPABASE_ANON_KEY:
    st.error("Faltam variáveis no .env: SUPABASE_URL e/ou SUPABASE_ANON_KEY")
    st.stop()


@st.cache_resource
def sb():
    # client “base” (anon). A sessão do usuário é aplicada por token quando loga.
    return create_client(SUPABASE_URL, SUPABASE_ANON_KEY)


def authenticate(email: str, password: str):
    """
    Faz login no Supabase e busca a role em profiles.
    Retorna também access_token (pra usar nas outras páginas e RLS).
    """
    client = sb()
    res = client.auth.sign_in_with_password({"email": email, "password": password})

    sb_user = res.user
    session = res.session

    if not sb_user or not session:
        return None

    access_token = session.access_token

    # garante que o PostgREST vai usar o JWT do usuário logado (RLS)
    client.postgrest.auth(access_token)

    prof = (
        client.table("profiles")
        .select("role")
        .eq("id", sb_user.id)
        .single()
        .execute()
    )

    role = prof.data.get("role") if prof.data else None
    if not role:
        return None

    label = "Administrador" if role == "admin" else "Paciente"

    return {
        "id": sb_user.id,
        "username": sb_user.email,
        "role": role,
        "label": label,
        "access_token": access_token,  # ✅ essencial
    }

# ==========================================================
# Estado da sessão
# ==========================================================
if "authenticated" not in st.session_state:
    st.session_state.authenticated = False

if "user" not in st.session_state:
    st.session_state.user = None

if "access_token" not in st.session_state:
    st.session_state.access_token = None

if "role" not in st.session_state:
    st.session_state.role = None


def logout():
    st.session_state.authenticated = False
    st.session_state.user = None
    st.session_state.role = None
    st.session_state.access_token = None
    st.session_state.show_help = False
    st.success("Você saiu da conta.")
    st.rerun()

# ==========================================================
# UI
# ==========================================================
def login_screen():
    # Centraliza o card usando o layout do Streamlit
    col_esq, col_meio, col_dir = st.columns([1.2, 1, 1.2])

    with col_meio:
        # Um único card (sem duplicar div)
        st.markdown('<div class="login-wrap"><div class="login-card">', unsafe_allow_html=True)

        st.markdown("## 🔐 Acesso ao Sistema")
        st.caption("Entre com suas credenciais")

        with st.form("login_form", clear_on_submit=False):
            email = st.text_input("Email", placeholder="seuemail@exemplo.com")
            password = st.text_input("Senha", placeholder="Digite sua senha", type="password")
            remember = st.checkbox("Lembrar nesta sessão", value=True)
            submitted = st.form_submit_button("Entrar", use_container_width=True)

        if submitted:
            if not email or not password:
                st.error("Preencha email e senha.")
            else:
                auth_data = authenticate(email.strip(), password)

                if not auth_data:
                    st.error("Login inválido ou perfil não encontrado.")
                else:
                    # 👇 SALVA A SESSÃO AQUI
                    st.session_state.authenticated = True

                    st.session_state.user = {
                        "id": auth_data["id"],
                        "username": auth_data["username"],
                        "role": auth_data["role"],
                        "label": auth_data["label"],
                    }

                    # ✅ É AQUI QUE ENTRA
                    st.session_state.access_token = auth_data["access_token"]

                    st.session_state.role = auth_data["role"]

                    # Redireciona
                    if auth_data["role"] == "admin":
                        st.switch_page("pages/admin.py")
                    else:
                        st.switch_page("pages/patient.py")

        st.markdown("</div></div>", unsafe_allow_html=True)


def home_screen():
    user = st.session_state.get("user") or {}
    role = user.get("role", "—")
    label = user.get("label", "Usuário")

    st.title("🏠 Início")
    st.caption("Bem-vindo ao painel. Aqui você encontra atalhos e informações rápidas.")

    col1, col2, col3 = st.columns([2, 1, 1])
    with col1:
        st.subheader(f"Olá, {label} 👋")
        st.write(f"**Perfil:** `{role}`")
    with col2:
        st.metric("Sessão", "Ativa")
    with col3:
        st.metric("Último acesso", datetime.now().strftime("%d/%m/%Y %H:%M"))

    st.markdown("---")

    st.subheader("🚀 Atalhos rápidos")
    c1, c2, c3 = st.columns(3)

    with c1:
        st.info("📊 **Dashboard (Admin)**\n\nGerencie pacientes, sessões e indicadores.")
        if st.button("Abrir Admin", use_container_width=True):
            st.switch_page("pages/admin.py")

    with c2:
        st.info("🩺 **Área do Paciente**\n\nVisualize sessões e relatórios do paciente.")
        if st.button("Abrir Paciente", use_container_width=True):
            st.switch_page("pages/patient.py")

    with c3:
        st.info("🛟 **Ajuda rápida**\n\nVeja o que fazer em cada tela e como usar.")
        if st.button("Ver Ajuda", use_container_width=True):
            st.session_state["show_help"] = True

    if st.session_state.get("show_help"):
        with st.expander("📌 Ajuda rápida", expanded=True):
            st.markdown("""
            **Admin**
            - Escolha o paciente no sidebar
            - Selecione uma sessão
            - Filtre por condição para ver gráficos e indicadores

            **Paciente**
            - Selecione a sessão no sidebar
            - Visualize indicadores e respostas
            """)
        if st.button("Fechar ajuda"):
            st.session_state["show_help"] = False

    st.markdown("---")

    st.subheader("🧩 Status do sistema")
    s1, s2, s3 = st.columns(3)
    with s1:
        st.success("✅ App online")
    with s2:
        st.info("ℹ️ Banco: Supabase")
    with s3:
        ok = bool(st.session_state.get("access_token"))
        st.success("✅ Auth ok" if ok else "⚠️ Sem token")

# ==========================================================
# Render (sidebar + tela)
# ==========================================================
render_sidebar(
    user=st.session_state.get("user"),
    authenticated=st.session_state.get("authenticated", False),
    role=(st.session_state.get("user") or {}).get("role"),
    logout_callback=logout,
)

if not st.session_state.get("authenticated", False):
    login_screen()
else:
    home_screen()