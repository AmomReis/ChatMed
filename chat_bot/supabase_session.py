import os
import streamlit as st
from supabase import create_client
from dotenv import load_dotenv

load_dotenv()

def get_supabase_authed():
    url = os.getenv("SUPABASE_URL")

    # aceita os dois nomes
    key = os.getenv("SUPABASE_ANON_KEY") or os.getenv("SUPABASE_KEY")

    if not url or not key:
        st.error("SUPABASE_URL ou SUPABASE_ANON_KEY não encontrados no .env")
        st.stop()

    client = create_client(url, key)

    # usa JWT do usuário logado (para RLS funcionar)
    token = st.session_state.get("access_token")
    if token:
        client.postgrest.auth(token)

    return client