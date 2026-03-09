import os
import streamlit as st
from dotenv import load_dotenv
from supabase import create_client, Client

load_dotenv()

SUPABASE_URL = os.getenv("SUPABASE_URL")
SUPABASE_ANON_KEY = os.getenv("SUPABASE_ANON_KEY")

@st.cache_resource
def sb() -> Client:
    if not SUPABASE_URL or not SUPABASE_ANON_KEY:
        raise RuntimeError("SUPABASE_URL / SUPABASE_ANON_KEY não encontradas no .env")
    return create_client(SUPABASE_URL, SUPABASE_ANON_KEY)

def login(email: str, password: str) -> bool:
    try:
        client = sb()
        res = client.auth.sign_in_with_password({"email": email, "password": password})
        user = res.user
        if not user:
            return False

        # buscar role na tabela profiles
        prof = client.table("profiles").select("role").eq("id", user.id).single().execute()
        role = prof.data.get("role") if prof.data else None
        if not role:
            return False

        st.session_state["user"] = {"id": user.id, "email": user.email}
        st.session_state["role"] = role
        return True
    except Exception:
        return False

def require_login(required_role: str | None = None):
    user = st.session_state.get("user")
    role = st.session_state.get("role")

    # compat: se role não existir separado, tenta pegar de dentro do user
    if user and not role and isinstance(user, dict):
        role = user.get("role")

    if not user or not role:
        st.error("Faça login para continuar.")
        st.stop()

    if required_role and role != required_role:
        st.error("Acesso negado para seu perfil.")
        st.stop()

def logout():
    st.session_state.pop("user", None)
    st.session_state.pop("role", None)
    st.session_state.pop("authenticated", None)
    st.success("Você saiu.")
    st.rerun()