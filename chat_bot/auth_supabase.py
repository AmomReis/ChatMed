import os
from pathlib import Path

import streamlit as st
from dotenv import load_dotenv
from supabase import create_client, Client

load_dotenv(dotenv_path=Path(__file__).resolve().parent.parent / ".env", override=True)

SUPABASE_URL = os.getenv("SUPABASE_URL")
SUPABASE_ANON_KEY = os.getenv("SUPABASE_ANON_KEY")
SUPABASE_SERVICE_ROLE_KEY = os.getenv("SUPABASE_SERVICE_ROLE_KEY")


@st.cache_resource
def sb() -> Client:
    if not SUPABASE_URL or not SUPABASE_ANON_KEY:
        raise RuntimeError("SUPABASE_URL / SUPABASE_ANON_KEY não encontradas no .env")
    return create_client(SUPABASE_URL, SUPABASE_ANON_KEY)


@st.cache_resource
def sb_admin() -> Client:
    if not SUPABASE_URL or not SUPABASE_SERVICE_ROLE_KEY:
        raise RuntimeError("SUPABASE_URL / SUPABASE_SERVICE_ROLE_KEY não encontradas no .env")
    return create_client(SUPABASE_URL, SUPABASE_SERVICE_ROLE_KEY)


def login(email: str, password: str) -> bool:
    try:
        client = sb()
        res = client.auth.sign_in_with_password(
            {"email": email.strip(), "password": password}
        )

        user = res.user
        if not user:
            return False

        prof = (
            client.table("profiles")
            .select("role")
            .eq("id", user.id)
            .single()
            .execute()
        )

        role = prof.data.get("role") if prof.data else None
        if not role:
            return False

        st.session_state["user"] = {
            "id": user.id,
            "email": user.email,
            "role": role,
        }
        st.session_state["role"] = role
        st.session_state["authenticated"] = True
        return True

    except Exception as e:
        st.error(f"Erro no login: {e}")
        return False


def require_login(required_role: str | None = None):
    user = st.session_state.get("user")
    role = st.session_state.get("role")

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


def criar_usuario_completo(
    nome: str,
    email: str,
    senha: str,
    role: str,
    telegram_chat_id: int | None = None,
):
    nome = nome.strip()
    email = email.strip().lower()
    senha = senha.strip()
    role = role.strip().lower()

    if role not in ["admin", "patient"]:
        raise ValueError("O tipo de usuário deve ser 'admin' ou 'patient'.")

    admin_client = sb_admin()

    auth_response = admin_client.auth.admin.create_user(
        {
            "email": email,
            "password": senha,
            "email_confirm": True,
            "user_metadata": {
                "nome": nome,
                "role": role,
            },
        }
    )

    user = auth_response.user
    if not user:
        raise ValueError("Erro ao criar usuário no Auth.")

    user_id = user.id

    admin_client.table("profiles").upsert(
        {
            "id": user_id,
            "role": role,
            "nome": nome,
        }
    ).execute()

    if role == "patient":
        dados_paciente = {
            "user_id": user_id,
            "nome_paciente": nome,
            "ativo": True,
        }

        if telegram_chat_id is not None:
            dados_paciente["telegram_chat_id"] = telegram_chat_id

        admin_client.table("pacientes").insert(dados_paciente).execute()

    return user_id