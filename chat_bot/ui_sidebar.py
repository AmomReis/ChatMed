# chat_bot/ui_sidebar.py
import streamlit as st
import os

def _load_css(css_relative_path: str = "styles.css"):
    """
    Carrega CSS uma vez, para o app inteiro.
    Você pode ajustar o caminho caso o CSS esteja em outro lugar.
    """
    if st.session_state.get("_css_loaded"):
        return

    base_dir = os.path.abspath(os.path.dirname(__file__))
    css_path = os.path.join(base_dir, css_relative_path)

    if os.path.exists(css_path):
        with open(css_path, "r", encoding="utf-8") as f:
            st.markdown(f"<style>{f.read()}</style>", unsafe_allow_html=True)

    st.session_state["_css_loaded"] = True


def render_sidebar(
    *,
    user: dict | None,
    authenticated: bool,
    role: str | None = None,
    show_nav: bool = True,
    show_logout: bool = True,
    logout_callback=None,
):
    """
    Sidebar compartilhado.

    Parâmetros:
    - user: dict com dados do usuário (ex: {"label": "...", "role": "admin"})
    - authenticated: bool
    - role: role atual (pode vir do user ou do session_state)
    - show_nav: mostra botões de navegação
    - show_logout: mostra botão sair
    - logout_callback: função pra deslogar (ex: logout do Supabase)
    """
    
    with st.sidebar:
        st.markdown("### 🧭 Navegação")

        if authenticated and user:
            st.write(f"Logado como: **{user.get('label', 'Usuário')}**")
            st.write(f"Perfil: **{user.get('role', role or '-') }**")
        else:
            st.write("Você não está logado.")

        if show_nav:
            st.markdown("---")

            # Regras simples:
            # - admin vê Dashboard Admin e pode ver Área do Paciente (se você quiser)
            # - paciente vê Área do Paciente
            current_role = (user or {}).get("role") or role

            if current_role == "admin":
                if st.button("📊 Dashboard (Admin)", use_container_width=True):
                    st.switch_page("pages/admin.py")

                if st.button("🩺 Área do Paciente", use_container_width=True):
                    st.switch_page("pages/patient.py")

            elif current_role == "patient":
                if st.button("🩺 Área do Paciente", use_container_width=True):
                    st.switch_page("pages/patient.py")

            # Se quiser um “Home”
            if st.button("🏠 Início", use_container_width=True):
                st.switch_page("app.py")

        if show_logout and authenticated:
            st.markdown("---")
            if st.button("🚪 Sair", use_container_width=True):
                if logout_callback:
                    logout_callback()
                # limpa session_state básico (ajuste ao seu projeto)
                st.session_state.authenticated = False
                st.session_state.user = None
                st.rerun()